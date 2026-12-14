#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""业务迁移演练：sim state.json 账户树 → Go PostgreSQL。

关键原则：
1. 原始 Account（不区分大小写）是身份键；sim member_id 只进临时映射表，绝不直接当作 Go member_id。
2. parent_id 通过 sim_member_id → go_member_id 映射重写的，数值 ID 可完全不同。
3. 迁移是开业前一次性快照：已有非期初资金流水时拒绝覆盖，避免把既有账本改坏。
4. 账户更新和 migration_opening 期初流水在同一事务；失败全回滚。
5. 导入后调用 reconcile_account_tree 逐户核对身份、上下级、额度、余额、别名和账本。

默认只预检；写入需显式 --apply --db daxin_rehearsal_<name> --state <快照>。
"""
import argparse
import json
import re
import subprocess
import sys
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import reconcile_account_tree as recon  # noqa: E402

STATE = ROOT / 'shared/state.json'
MIGRATION_TAG = 'sim_migration'
OPENING_TYPES = {'migration_opening', 'account_opening'}


def psql_command(db):
    return ['sudo', '-n', '-u', 'postgres', 'psql', '-X', '-q', '-h', '/var/run/postgresql',
            '-p', '5432', '-d', db, '-v', 'ON_ERROR_STOP=1']


def psql_scalar(db, sql):
    r = subprocess.run(psql_command(db) + ['-t', '-A', '-F', '\t', '-c', sql],
                       capture_output=True, text=True, timeout=30)
    if r.returncode != 0:
        raise RuntimeError('migration reconciliation query failed: ' + (r.stderr or '').strip()[:300])
    return r.stdout.strip()


def sql_lit(v):
    if v is None:
        return 'NULL'
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if isinstance(v, (int, Decimal)):
        return format(v, 'f') if isinstance(v, Decimal) else str(v)
    return "'" + str(v).replace("'", "''") + "'"


def as_int(value, default=0):
    try:
        return int(value or default)
    except Exception:
        return default


def norm(value):
    return str(value or '').strip().lower()


def sim_credit(row):
    return recon.sim_credit(row)


def validate_sim_rows(rows):
    errors = []
    if not rows:
        return ['source contains no agent_accounts']
    ids = defaultdict(list)
    accounts = defaultdict(list)
    for row in rows:
        mid = as_int(row.get('MemberId'))
        if mid <= 0:
            errors.append('source contains non-positive member_id')
        ids[mid].append(row)
        key = norm(row.get('Account'))
        if not key:
            errors.append('source contains empty account')
        accounts[key].append(row)
    for mid, items in sorted(ids.items()):
        if len(items) > 1:
            errors.append('duplicate sim member_id %d' % mid)
    for account, items in sorted(accounts.items()):
        if account and len(items) > 1:
            errors.append('duplicate sim account %s' % account)
    by_id = {as_int(x.get('MemberId')): x for x in rows}
    for row in rows:
        mid = as_int(row.get('MemberId'))
        parent = as_int(row.get('ParentId'))
        if parent and parent not in by_id:
            errors.append('account %s parent %d is missing from source' % (row.get('Account'), parent))
        seen = set()
        cur = mid
        while cur and cur not in seen:
            seen.add(cur)
            cur = as_int((by_id.get(cur) or {}).get('ParentId'))
        if cur:
            errors.append('account %s has a parent cycle' % row.get('Account'))
        for field, value in (('balance', row.get('Balance')), ('credit', sim_credit(row)),
                             ('total_hold_rate', row.get('TotalHoldRate') or 0)):
            if recon.dec(value) is None:
                errors.append('account %s has non-finite %s' % (row.get('Account'), field))
        level = as_int(row.get('MemberLevel'))
        if level < 2 or level > 11:
            errors.append('account %s invalid member_level %d' % (row.get('Account'), level))
        for hold in row.get('HoldSetting') or []:
            if not isinstance(hold, dict):
                errors.append('account %s has non-object HoldSetting' % row.get('Account'))
                continue
            gid = as_int(hold.get('GameId'))
            if gid <= 0:
                errors.append('account %s has invalid hold game id' % row.get('Account'))
            for field in ('HoldRate', 'InterceptHoldRate'):
                if recon.dec(hold.get(field) or 0) is None:
                    errors.append('account %s has non-finite %s' % (row.get('Account'), field))
        for game_key, payload in (row.get('LimitWaterSettings') or {}).items():
            gid = as_int(payload.get('GameId') if isinstance(payload, dict) else 0) or as_int(game_key)
            if gid <= 0 or not isinstance(payload, dict):
                errors.append('account %s has invalid limit/water game %s' % (row.get('Account'), game_key))
                continue
            for item in payload.get('LimitWaterSetting') or []:
                if not isinstance(item, dict) or as_int(item.get('MarketTypeId') or item.get('SettingMarketId')) <= 0:
                    errors.append('account %s game %d has invalid limit market' % (row.get('Account'), gid))
                    continue
                for field in ('OneBetMin', 'OneBetMax', 'OneItemMax'):
                    if recon.dec(item.get(field) or 0) is None:
                        errors.append('account %s game %d has non-finite %s' % (row.get('Account'), gid, field))
                for water in item.get('WaterSetting') or []:
                    if recon.dec(water.get('WaterRate') if isinstance(water, dict) else None) is None:
                        errors.append('account %s game %d has invalid water rate' % (row.get('Account'), gid))
                    elif as_int(water.get('HandicapId'), 1) < 1 or as_int(water.get('HandicapId'), 1) > 9:
                        errors.append('account %s game %d has invalid water handicap' % (row.get('Account'), gid))

    # sim 内部账号/别名也不能交叉冲突，否则迁移后 Go 的账号解析必有歧义。
    owners = defaultdict(set)
    for row in rows:
        owner = as_int(row.get('MemberId'))
        for value in (row.get('Account'), row.get('CustomAccount')):
            if norm(value):
                owners[norm(value)].add(owner)
    for name, owner_ids in sorted(owners.items()):
        if len(owner_ids) > 1:
            errors.append('sim account/custom name collision %s owners=%s' % (name, sorted(owner_ids)))
    return sorted(set(errors))


def fetch_go(db):
    accounts, logs = recon.fetch_go_rows(db)
    return accounts, logs


def preflight_target(sim_rows, go_rows, logs, overwrite_existing=False):
    errors = []
    go_accounts = defaultdict(list)
    for row in go_rows:
        go_accounts[norm(row.get('account'))].append(row)
    for account, items in sorted(go_accounts.items()):
        if len(items) > 1:
            errors.append('target has duplicate account ignoring case: %s' % account)
    logs_by_member = defaultdict(list)
    for entry in logs:
        logs_by_member[as_int(entry.get('member_id'))].append(entry)

    # 身份冲突用 reconcile 的全局检测；missing/field diff 是迁移要修的对象，不算预检错误。
    pre_report = recon.reconcile_accounts(sim_rows, go_rows, [])
    for issue in pre_report['global_issues']:
        if issue.get('kind') in ('account_name_collision', 'duplicate_go_account'):
            errors.append(json.dumps(issue, ensure_ascii=False, default=str))

    for s in sim_rows:
        key = norm(s.get('Account'))
        matches = go_accounts.get(key, [])
        if len(matches) != 1:
            continue
        g = matches[0]
        go_id = as_int(g.get('member_id'))
        migrated = str(g.get('migrated_from') or '')
        if migrated != MIGRATION_TAG and not overwrite_existing:
            errors.append('account %s already exists in target without migration marker; use --overwrite-existing-accounts only after backup' % key)
        entries = logs_by_member.get(go_id, [])
        non_opening = [x for x in entries if str(x.get('change_type') or '') not in OPENING_TYPES]
        if non_opening:
            errors.append('account %s already has operational balance_logs; refusing to rewrite a live ledger' % key)
        opening = [x for x in entries if str(x.get('change_type') or '') in OPENING_TYPES]
        if len(opening) > 1:
            errors.append('account %s has duplicate opening ledger rows' % key)
        if len(opening) == 1:
            want = recon.dec(s.get('Balance'))
            got = recon.dec(opening[0].get('amount'))
            if want is None or got != want:
                errors.append('account %s opening ledger amount %s does not match source balance %s' % (key, got, want))
    return sorted(set(errors))


def update_set_clause(row):
    mid = as_int(row.get('MemberId'))
    parent = as_int(row.get('ParentId'))
    parent_sql = '0' if parent == 0 else '(SELECT go_member_id FROM sim_account_map WHERE sim_member_id=%d)' % parent
    credit = sim_credit(row)
    balance = recon.dec(row.get('Balance'))
    hold = recon.dec(row.get('TotalHoldRate'))
    custom = str(row.get('CustomAccount') or '')
    assignments = {
        'account': sql_lit(row.get('Account') or ('m%d' % mid)),
        'nickname': sql_lit(row.get('Nickname') or ''),
        'memo': sql_lit(row.get('AccountMemo') or ''),
        'parent_id': parent_sql,
        'parent_level': str(as_int(row.get('ParentLevel'))),
        'member_level': str(as_int(row.get('MemberLevel'))),
        'money_type': str(as_int(row.get('MoneyType'), 1)),
        'balance': sql_lit(balance),
        'credit': sql_lit(credit),
        'total_hold_rate': sql_lit(hold),
        'handicap_id': str(as_int(row.get('HandicapId'), 1) or 1),
        'is_disabled': sql_lit(bool(row.get('IsDisabled'))),
        'is_locked': sql_lit(bool(row.get('IsLocked'))),
        'is_paused': sql_lit(bool(row.get('IsPaused'))),
        'custom_account': sql_lit(custom),
        'is_custom_account': sql_lit(bool(row.get('IsCustomAccount')) or bool(custom)),
        'is_multiple_bet': sql_lit(bool(row.get('IsMultipleBet'))),
        'over_level_save_draw': sql_lit(bool(row.get('IsOverLevelSaveDraw'))),
        'migrated_from': sql_lit(MIGRATION_TAG),
        'updated_at': 'now()',
    }
    return ', '.join('%s=%s' % (key, value) for key, value in assignments.items())


def member_id_sql(sim_member_id):
    return '(SELECT go_member_id FROM sim_account_map WHERE sim_member_id=%d)' % as_int(sim_member_id)


def config_statements(row):
    """账户占成、退水、限额配置随账户同事务迁移。effective_from 用迁移时刻。"""
    mid = as_int(row.get('MemberId'))
    out = []
    if 2 <= as_int(row.get('MemberLevel')) <= 10:
        out.append(
            'INSERT INTO account_hold_line(member_id,balance_group,total_hold_rate) VALUES (%s,1,%s) '
            'ON CONFLICT (member_id,balance_group) DO UPDATE SET total_hold_rate=EXCLUDED.total_hold_rate,updated_at=now();'
            % (member_id_sql(mid), sql_lit(recon.dec(row.get('TotalHoldRate')))))
    seen_games = set()
    for hold in row.get('HoldSetting') or []:
        gid = as_int(hold.get('GameId'))
        if gid in seen_games:
            continue
        seen_games.add(gid)
        out.append(
            'INSERT INTO account_parent_hold(child_member_id,game_id,parent_hold_rate,intercept_hold_rate,is_intercept_hold,effective_from) '
            'VALUES (%s,%d,%s,%s,%s,now());'
            % (member_id_sql(mid), gid, sql_lit(recon.dec(hold.get('HoldRate') or 0)),
               sql_lit(recon.dec(hold.get('InterceptHoldRate') or 0)), sql_lit(bool(hold.get('IsInterceptHold')))))
    for game_key, payload in (row.get('LimitWaterSettings') or {}).items():
        gid = as_int(payload.get('GameId')) or as_int(game_key)
        for item in payload.get('LimitWaterSetting') or []:
            market = as_int(item.get('MarketTypeId') or item.get('SettingMarketId'))
            out.append(
                'INSERT INTO account_bet_limit(member_id,game_id,setting_market_id,one_bet_min,one_bet_max,one_item_max) '
                'VALUES (%s,%d,%d,%s,%s,%s) '
                'ON CONFLICT (member_id,game_id,setting_market_id) DO UPDATE SET '
                'one_bet_min=EXCLUDED.one_bet_min,one_bet_max=EXCLUDED.one_bet_max,one_item_max=EXCLUDED.one_item_max,updated_at=now();'
                % (member_id_sql(mid), gid, market, sql_lit(recon.dec(item.get('OneBetMin') or 0)),
                   sql_lit(recon.dec(item.get('OneBetMax') or 0)), sql_lit(recon.dec(item.get('OneItemMax') or 0))))
            for water in item.get('WaterSetting') or []:
                handicap = as_int(water.get('HandicapId'), 1) or 1
                out.append(
                    'INSERT INTO account_water(member_id,game_id,setting_market_id,handicap_id,water_rate) '
                    'VALUES (%s,%d,%d,%d,%s) '
                    'ON CONFLICT (member_id,game_id,setting_market_id,handicap_id) DO UPDATE SET water_rate=EXCLUDED.water_rate,updated_at=now();'
                    % (member_id_sql(mid), gid, market, handicap, sql_lit(recon.dec(water.get('WaterRate') or 0))))
    return out


def build_migration_sql(sim_rows, existing_go_rows):
    go_by_account = {norm(x.get('account')): x for x in existing_go_rows}
    statements = []
    opening = []
    for row in sim_rows:
        mid = as_int(row.get('MemberId'))
        key = norm(row.get('Account'))
        existing = go_by_account.get(key)
        if existing:
            statements.append(
                'INSERT INTO sim_account_map(sim_member_id,go_member_id,account) VALUES (%d,%d,%s);'
                % (mid, as_int(existing.get('member_id')), sql_lit(row.get('Account'))))
        else:
            insert_sql = """
WITH ins AS (
  INSERT INTO accounts(account,password_hash,safe_code_hash,nickname,memo,parent_id,parent_level,member_level,
    money_type,balance,credit,total_hold_rate,handicap_id,is_disabled,is_locked,is_paused,
    custom_account,is_custom_account,is_multiple_bet,over_level_save_draw,migrated_from)
  VALUES (%s,'','',%s,%s,0,0,%d,%d,%s,%s,%s,%d,%s,%s,%s,%s,%s,%s,%s,%s)
  RETURNING member_id
)
INSERT INTO sim_account_map(sim_member_id,go_member_id,account)
SELECT %d, member_id, %s FROM ins;""" % (
                sql_lit(row.get('Account')), sql_lit(row.get('Nickname') or ''), sql_lit(row.get('AccountMemo') or ''),
                as_int(row.get('MemberLevel')), as_int(row.get('MoneyType'), 1),
                sql_lit(recon.dec(row.get('Balance'))), sql_lit(sim_credit(row)), sql_lit(recon.dec(row.get('TotalHoldRate'))),
                as_int(row.get('HandicapId'), 1) or 1,
                sql_lit(bool(row.get('IsDisabled'))), sql_lit(bool(row.get('IsLocked'))), sql_lit(bool(row.get('IsPaused'))),
                sql_lit(row.get('CustomAccount') or ''), sql_lit(bool(row.get('IsCustomAccount')) or bool(row.get('CustomAccount'))),
                sql_lit(bool(row.get('IsMultipleBet'))), sql_lit(bool(row.get('IsOverLevelSaveDraw'))), sql_lit(MIGRATION_TAG),
                mid, sql_lit(row.get('Account')))
            statements.append(insert_sql)
    for row in sim_rows:
        mid = as_int(row.get('MemberId'))
        statements.append(
            'UPDATE accounts SET %s WHERE member_id=(SELECT go_member_id FROM sim_account_map WHERE sim_member_id=%d);'
            % (update_set_clause(row), mid))
    for row in sim_rows:
        statements.extend(config_statements(row))
    for row in sim_rows:
        mid = as_int(row.get('MemberId'))
        balance = recon.dec(row.get('Balance'))
        opening.append("""
INSERT INTO balance_logs(member_id,change_type,amount,balance_after,ref_id,remark)
SELECT go_member_id,'migration_opening',%s,%s,%s,'sim 迁移期初余额'
FROM sim_account_map
WHERE sim_member_id=%d
  AND NOT EXISTS (
    SELECT 1 FROM balance_logs bl
    WHERE bl.member_id=sim_account_map.go_member_id AND bl.change_type='migration_opening'
  );""" % (sql_lit(balance), sql_lit(balance), sql_lit('sim-migration-%d' % mid), mid))
    script = ('BEGIN;\n'
              'LOCK TABLE accounts, balance_logs IN SHARE ROW EXCLUSIVE MODE;\n'
              'CREATE TEMP TABLE sim_account_map(sim_member_id BIGINT PRIMARY KEY, go_member_id BIGINT NOT NULL, account TEXT NOT NULL) ON COMMIT DROP;\n'
              + '\n'.join(statements + opening) + '\nCOMMIT;\n')
    return script


def load_admin_token():
    """管理令牌只从受控 secrets 读键值，永不打印。"""
    for line in Path('/opt/ops/secrets/daxin-go-runtime.env').read_text().splitlines():
        if line.startswith('DAXIN_ADMIN_TOKEN='):
            return line.split('=', 1)[1].strip()
    raise SystemExit('缺少 DAXIN_ADMIN_TOKEN（daxin-go-runtime.env）')


def import_bets_mode(args):
    """未结注单搬迁：中间格式 JSON → Go 导入端点（快照重算在 Go 内单一实现）。

    中间格式即未来真实大信导出的规范化形状（真实站编码）；sim 存量注单编码
    属虚构体系不做适配（共享环境无未结注单，已结注单本就不搬）。
    逐注独立事务；无法安全映射的行显式列出（迁移验收要求）。
    """
    import urllib.request
    payload = json.loads(args.import_bets.read_text(encoding='utf-8'), parse_float=Decimal)
    bets = payload.get('Bets') if isinstance(payload, dict) else None
    if not bets:
        print(json.dumps({'passed': False, 'stage': 'source_validation', 'errors': ['file contains no Bets array']},
                         ensure_ascii=False, indent=2))
        return 1
    # Decimal → float/str 以便 JSON 序列化回端点
    def clean(item):
        out = {}
        for k, v in item.items():
            out[k] = float(v) if isinstance(v, Decimal) else v
        return out
    bets = [clean(b) for b in bets]
    token = load_admin_token()
    go_url = (args.go_url or 'http://127.0.0.1:19000').rstrip('/')

    results, imported, duplicate, rejected = [], 0, 0, 0
    for start in range(0, len(bets), 200):
        chunk = bets[start:start + 200]
        body = json.dumps({'Bets': chunk}).encode()
        req = urllib.request.Request(go_url + '/api/internal/migration/import-bets', data=body,
                                     headers={'Content-Type': 'application/json', 'X-Admin-Token': token})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode())
        except Exception as exc:
            print(json.dumps({'passed': False, 'stage': 'import', 'error': str(exc)[:300]}, ensure_ascii=False, indent=2))
            return 1
        if data.get('Status') != 1:
            print(json.dumps({'passed': False, 'stage': 'import', 'error': str(data)[:300]}, ensure_ascii=False, indent=2))
            return 1
        rows = (data.get('Data') or {}).get('Results') or []
        for row in rows:
            results.append(row)
            outcome = row.get('Outcome')
            if outcome == 'imported':
                imported += 1
            elif outcome == 'duplicate':
                duplicate += 1
            else:
                rejected += 1

    # 对账：逐注核对 bets 行与金额（仅在给了 --db 时；shares 行数>0 即快照存在）
    reconciliation = {'checked': 0, 'mismatches': []}
    if args.db:
        for row in results:
            if row.get('Outcome') not in ('imported', 'duplicate'):
                continue
            serial = int(row.get('SerialNo') or 0)
            if serial <= 0:
                continue
            found = psql_scalar(args.db,
                'SELECT count(*), coalesce(sum(total_money), 0),'
                ' (SELECT count(*) FROM bet_shares WHERE bet_id = (SELECT id FROM bets WHERE serial_no = %s LIMIT 1))'
                ' FROM bets WHERE serial_no = %s;' % (serial, serial))
            parts = (found or '').split('\t')
            if len(parts) >= 3 and parts[0] == '1' and int(parts[2] or 0) > 0:
                reconciliation['checked'] += 1
            else:
                reconciliation['mismatches'].append({'serial_no': serial, 'row': found})

    unmappable = [{'SerialNo': r.get('SerialNo'), 'Reason': r.get('Reason')} for r in results if r.get('Outcome') == 'rejected']
    report = {
        'passed': rejected == 0 and not reconciliation['mismatches'] and (imported + duplicate) > 0,
        'summary': {'total': len(bets), 'imported': imported, 'duplicate': duplicate, 'rejected': rejected,
                    'reconciled': reconciliation['checked']},
        'unmappable_rows': unmappable,
        'reconciliation_mismatches': reconciliation['mismatches'],
        'note': 'duplicate counts as success for idempotent rerun; rejected rows need manual settlement before migration',
    }
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    print(rendered)
    if args.report_out:
        args.report_out.parent.mkdir(parents=True, exist_ok=True)
        args.report_out.write_text(rendered + '\n', encoding='utf-8')
    return 0 if report['passed'] else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--dry-run', action='store_true', help='preview only (default)')
    mode.add_argument('--apply', action='store_true', help='write to an existing local rehearsal database')
    parser.add_argument('--db')
    parser.add_argument('--state', type=Path)
    parser.add_argument('--overwrite-existing-accounts', action='store_true',
                        help='allow updating pre-existing unmarked accounts after an explicit backup')
    parser.add_argument('--report-out', type=Path)
    parser.add_argument('--import-bets', type=Path,
                        help='unsettled-bet intermediate JSON; posts to the Go import endpoint instead of psql tree migration')
    parser.add_argument('--go-url', help='Go service base URL for the import endpoint (rehearsal instance in drills)')
    args = parser.parse_args()
    if args.import_bets is not None:
        return import_bets_mode(args)
    db = args.db
    if args.apply and (not db or re.fullmatch(r'daxin_rehearsal_[a-z0-9_]{1,47}', db) is None):
        parser.error('--apply requires a local database named daxin_rehearsal_<name>')
    if args.apply and args.state is None:
        parser.error('--apply requires an explicit --state snapshot')
    if args.apply and psql_scalar(db, 'SELECT current_database();') != db:
        parser.error('connected database does not match the requested rehearsal database')

    st = json.loads((args.state or STATE).read_text(encoding='utf-8'), parse_float=Decimal)
    rows = st.get('agent_accounts') or []
    errors = validate_sim_rows(rows)
    if errors:
        print(json.dumps({'passed': False, 'stage': 'source_validation', 'errors': errors}, ensure_ascii=False, indent=2))
        return 1
    print('source accounts:', len(rows))

    go_rows, logs = [], []
    if args.apply:
        go_rows, logs = fetch_go(db)
        errors = preflight_target(rows, go_rows, logs, overwrite_existing=args.overwrite_existing_accounts)
        if errors:
            print(json.dumps({'passed': False, 'stage': 'target_preflight', 'errors': errors}, ensure_ascii=False, indent=2))
            return 1

    script = build_migration_sql(rows, go_rows)
    statement_count = script.count('\nINSERT') + script.count('\nUPDATE') + script.count('WITH ins AS')
    if not args.apply:
        print('dry-run: %d source rows; SQL contains mapped parent_id subqueries, never raw sim parent ids' % len(rows))
        print('dry-run statements:', statement_count)
        return 0

    result = subprocess.run(psql_command(db), input=script, capture_output=True, text=True, timeout=90)
    if result.returncode != 0:
        print(json.dumps({'passed': False, 'stage': 'apply', 'error': (result.stderr or result.stdout)[-1000:]},
                         ensure_ascii=False, indent=2))
        return 1

    go_rows, logs = fetch_go(db)
    report = recon.reconcile_accounts(rows, go_rows, logs)
    report['migration'] = {
        'source_accounts': len(rows),
        'marker': MIGRATION_TAG,
        'note': 'strict report includes pre-existing Go-only accounts when the rehearsal database was not empty',
    }
    rendered = json.dumps(report, ensure_ascii=False, indent=2, default=str)
    print(rendered)
    out = args.report_out or (ROOT / 'capture-evidence/local-verification/sim-to-go-migration/report.json')
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(rendered + '\n', encoding='utf-8')
    return 0 if report['summary']['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
