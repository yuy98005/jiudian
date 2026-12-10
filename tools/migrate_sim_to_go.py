#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""业务迁移演练：sim state.json 账户树 → Go PostgreSQL。

幂等：按 member_id upsert；余额写 migration_opening 流水（仅首次）。
对账：导入后对比账户数、层级计数、余额合计、别名唯一性。

用法: python3 tools/migrate_sim_to_go.py [--dry-run]
"""
import json, subprocess, sys
from pathlib import Path

ROOT = Path('/opt/workspaces/other-project')
STATE = ROOT / 'shared/state.json'
DRY = '--dry-run' in sys.argv
DB = 'daxin'
for i, a in enumerate(sys.argv):
    if a == '--db' and i + 1 < len(sys.argv):
        DB = sys.argv[i + 1]


def psql(sql):
    r = subprocess.run(['sudo', '-u', 'postgres', 'psql', '-d', DB, '-t', '-A', '-F', '\t', '-c', sql],
                       capture_output=True, text=True, timeout=30)
    if r.returncode != 0:
        raise RuntimeError('psql: %s' % r.stderr.strip()[:300])
    return r.stdout.strip()


def sql_lit(v):
    if v is None:
        return 'NULL'
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if isinstance(v, (int, float)):
        return str(v)
    return "'" + str(v).replace("'", "''") + "'"


def main():
    st = json.loads(STATE.read_text(encoding='utf-8'))
    rows = st.get('agent_accounts') or []
    if not rows:
        print('no agent_accounts in state.json')
        return 1
    print('source accounts:', len(rows))

    # 1. upsert accounts
    stmts = []
    for r in rows:
        mid = int(r.get('MemberId') or 0)
        if mid <= 0:
            continue
        stmts.append(
            "INSERT INTO accounts (member_id, account, password_hash, safe_code_hash, nickname, "
            "parent_id, parent_level, member_level, money_type, balance, credit, total_hold_rate, "
            "is_disabled, is_locked, is_paused, custom_account, is_custom_account, migrated_from) VALUES ("
            "%d, %s, %s, '', %s, %d, %d, %d, %d, %s, %s, %s, %s, %s, %s, %s, %s, 'sim_migration') "
            "ON CONFLICT (member_id) DO UPDATE SET "
            "account=EXCLUDED.account, password_hash=EXCLUDED.password_hash, nickname=EXCLUDED.nickname, "
            "parent_id=EXCLUDED.parent_id, parent_level=EXCLUDED.parent_level, member_level=EXCLUDED.member_level, "
            "money_type=EXCLUDED.money_type, credit=EXCLUDED.credit, total_hold_rate=EXCLUDED.total_hold_rate, "
            "is_disabled=EXCLUDED.is_disabled, is_locked=EXCLUDED.is_locked, is_paused=EXCLUDED.is_paused, "
            "custom_account=EXCLUDED.custom_account, is_custom_account=EXCLUDED.is_custom_account, "
            "migrated_from='sim_migration', updated_at=now();" % (
                mid,
                sql_lit(r.get('Account') or ('m%d' % mid)),
                sql_lit(r.get('PasswordHash') or ''),
                sql_lit(r.get('Nickname') or ''),
                int(r.get('ParentId') or 0),
                int(r.get('ParentLevel') or 0),
                int(r.get('MemberLevel') or 0),
                int(r.get('MoneyType') or 1),
                float(r.get('Balance') or 0),
                float(r.get('Credit') or r.get('Amount') or 0),
                float(r.get('TotalHoldRate') or 0),
                bool(r.get('IsDisabled')),
                bool(r.get('IsLocked')),
                bool(r.get('IsPaused')),
                sql_lit(r.get('CustomAccount') or ''),
                bool(r.get('IsCustomAccount')),
            ))

    if DRY:
        print('dry-run: %d upsert statements prepared' % len(stmts))
        for s in stmts[:2]:
            print(' ', s[:160])
        return 0

    # 2. 执行 upsert（单事务）
    script = 'BEGIN;\n' + '\n'.join(stmts) + '\nCOMMIT;\n'
    r = subprocess.run(['sudo', '-u', 'postgres', 'psql', '-d', DB, '-v', 'ON_ERROR_STOP=1'],
                       input=script, capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        print('upsert failed:', r.stderr.strip()[:400])
        return 1
    print('upserted:', len(stmts))

    # 3. 期初余额流水（仅首次：该账户无 migration_opening 时写一条）
    log_stmts = []
    for r in rows:
        mid = int(r.get('MemberId') or 0)
        bal = float(r.get('Balance') or 0)
        if mid <= 0:
            continue
        exists = psql("SELECT count(*) FROM balance_logs WHERE member_id=%d AND change_type='migration_opening';" % mid)
        if exists.strip() == '0':
            log_stmts.append(
                "INSERT INTO balance_logs (member_id, change_type, amount, balance_after, ref_id, remark) VALUES "
                "(%d, 'migration_opening', %s, %s, 'sim_migration', 'sim 迁移期初余额');" % (mid, bal, bal))
    if log_stmts:
        script = 'BEGIN;\n' + '\n'.join(log_stmts) + '\nCOMMIT;\n'
        r = subprocess.run(['sudo', '-u', 'postgres', 'psql', '-d', DB, '-v', 'ON_ERROR_STOP=1'],
                           input=script, capture_output=True, text=True, timeout=60)
        if r.returncode != 0:
            print('opening logs failed:', r.stderr.strip()[:400])
            return 1
    print('opening logs written:', len(log_stmts))

    # 4. 对账
    src_count = len(rows)
    dst_count = int(psql("SELECT count(*) FROM accounts WHERE migrated_from='sim_migration';") or 0)
    src_bal = round(sum(float(r.get('Balance') or 0) for r in rows), 2)
    dst_bal = round(float(psql("SELECT coalesce(sum(balance),0) FROM accounts WHERE migrated_from='sim_migration';") or 0), 2)
    # 层级计数
    src_levels = {}
    for r in rows:
        lv = int(r.get('MemberLevel') or 0)
        src_levels[lv] = src_levels.get(lv, 0) + 1
    dst_levels_raw = psql("SELECT member_level || '=' || count(*) FROM accounts WHERE migrated_from='sim_migration' GROUP BY member_level;")
    dst_levels = {}
    for line in dst_levels_raw.splitlines():
        if '=' in line:
            k, v = line.split('=', 1)
            dst_levels[int(k)] = int(v)
    # 别名唯一性
    alias_dup = psql("SELECT count(*) FROM (SELECT custom_account FROM accounts WHERE custom_account<>'' GROUP BY custom_account HAVING count(*)>1) t;")

    report = {
        'source_count': src_count,
        'imported_count': dst_count,
        'count_match': src_count == dst_count,
        'source_balance_sum': src_bal,
        'imported_balance_sum': dst_bal,
        'balance_match': abs(src_bal - dst_bal) < 0.01,
        'level_counts_match': src_levels == dst_levels,
        'source_levels': src_levels,
        'imported_levels': dst_levels,
        'alias_duplicates': int(alias_dup or 0),
    }
    report['passed'] = (report['count_match'] and report['balance_match']
                        and report['level_counts_match'] and report['alias_duplicates'] == 0)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    out = ROOT / 'capture-evidence/local-verification/sim-to-go-migration/report.json'
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
