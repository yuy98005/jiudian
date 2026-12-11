#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""业务迁移演练：sim state.json 账户树 → Go PostgreSQL。

幂等：按 member_id upsert；余额写 migration_opening 流水（仅首次）。
对账：导入后对比账户数、层级计数、余额合计、别名唯一性。

默认只预检；写入需显式指定 --apply --db daxin_rehearsal_<name>。
"""
import argparse
import json, subprocess, sys
import re
from decimal import Decimal
from pathlib import Path

ROOT = Path('/opt/workspaces/other-project')
STATE = ROOT / 'shared/state.json'


def psql_command(db):
    return ['sudo', '-u', 'postgres', 'psql', '-X', '-h', '/var/run/postgresql',
            '-p', '5432', '-d', db, '-v', 'ON_ERROR_STOP=1']


def psql(db, sql):
    r = subprocess.run(psql_command(db) + ['-t', '-A', '-F', '\t', '-c', sql],
                       capture_output=True, text=True, timeout=30)
    if r.returncode != 0:
        raise RuntimeError('migration reconciliation query failed')
    return r.stdout.strip()


def sql_lit(v):
    if v is None:
        return 'NULL'
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if isinstance(v, (int, Decimal)):
        return str(v)
    return "'" + str(v).replace("'", "''") + "'"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--dry-run', action='store_true', help='preview only (default)')
    mode.add_argument('--apply', action='store_true', help='write to an existing local rehearsal database')
    parser.add_argument('--db')
    parser.add_argument('--state', type=Path)
    args = parser.parse_args()
    db = args.db
    if args.apply and (not db or re.fullmatch(r'daxin_rehearsal_[a-z0-9_]{1,47}', db) is None):
        parser.error('--apply requires a local database named daxin_rehearsal_<name>')
    if args.apply and args.state is None:
        parser.error('--apply requires an explicit --state snapshot')
    if args.apply and psql(db, 'SELECT current_database();') != db:
        parser.error('connected database does not match the requested rehearsal database')

    st = json.loads((args.state or STATE).read_text(encoding='utf-8'), parse_float=Decimal)
    rows = st.get('agent_accounts') or []
    if not rows:
        print('no agent_accounts in state.json')
        return 1
    print('source accounts:', len(rows))

    # 1. upsert accounts
    stmts = []
    opening_stmts = []
    seen_ids = set()
    for r in rows:
        mid = int(r.get('MemberId') or 0)
        if mid <= 0 or mid in seen_ids:
            print('source contains an invalid or duplicate member ID')
            return 1
        seen_ids.add(mid)
        balance = Decimal(str(r.get('Balance') or 0))
        credit = r.get('Credit')
        if credit is None:
            credit = r.get('Amount') or 0
        credit = Decimal(str(credit))
        hold_rate = Decimal(str(r.get('TotalHoldRate') or 0))
        if not all(value.is_finite() for value in (balance, credit, hold_rate)):
            print('source contains a non-finite numeric value')
            return 1
        stmts.append(
            "INSERT INTO accounts (member_id, account, password_hash, safe_code_hash, nickname, "
            "parent_id, parent_level, member_level, money_type, balance, credit, total_hold_rate, "
            "is_disabled, is_locked, is_paused, custom_account, is_custom_account, migrated_from) VALUES ("
            "%d, %s, '', '', %s, %d, %d, %d, %d, %s, %s, %s, %s, %s, %s, %s, %s, 'sim_migration') "
            "ON CONFLICT (member_id) DO UPDATE SET "
            "account=EXCLUDED.account, nickname=EXCLUDED.nickname, "
            "parent_id=EXCLUDED.parent_id, parent_level=EXCLUDED.parent_level, member_level=EXCLUDED.member_level, "
            "money_type=EXCLUDED.money_type, credit=EXCLUDED.credit, total_hold_rate=EXCLUDED.total_hold_rate, "
            "is_disabled=EXCLUDED.is_disabled, is_locked=EXCLUDED.is_locked, is_paused=EXCLUDED.is_paused, "
            "custom_account=EXCLUDED.custom_account, is_custom_account=EXCLUDED.is_custom_account, "
            "migrated_from='sim_migration', updated_at=now();" % (
                mid,
                sql_lit(r.get('Account') or ('m%d' % mid)),
                sql_lit(r.get('Nickname') or ''),
                int(r.get('ParentId') or 0),
                int(r.get('ParentLevel') or 0),
                int(r.get('MemberLevel') or 0),
                int(r.get('MoneyType') or 1),
                balance,
                credit,
                hold_rate,
                bool(r.get('IsDisabled')),
                bool(r.get('IsLocked')),
                bool(r.get('IsPaused')),
                sql_lit(r.get('CustomAccount') or ''),
                bool(r.get('IsCustomAccount')),
            ))
        opening_stmts.append(
            "INSERT INTO balance_logs (member_id, change_type, amount, balance_after, ref_id, remark) "
            "SELECT %d, 'migration_opening', %s, %s, 'sim_migration', 'sim 迁移期初余额' "
            "WHERE NOT EXISTS (SELECT 1 FROM balance_logs "
            "WHERE member_id=%d AND change_type='migration_opening');" % (mid, balance, balance, mid))

    if not args.apply:
        print('dry-run: %d upsert statements prepared' % len(stmts))
        return 0

    # Keep account and opening-ledger writes atomic, including concurrent reruns.
    script = ('BEGIN;\nLOCK TABLE accounts, balance_logs IN SHARE ROW EXCLUSIVE MODE;\n'
              + '\n'.join(stmts + opening_stmts) + '\nCOMMIT;\n')
    r = subprocess.run(psql_command(db),
                       input=script, capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        print('account and opening-ledger transaction failed')
        return 1
    print('upserted:', len(stmts))

    print('opening logs written:', sum(line == 'INSERT 0 1' for line in r.stdout.splitlines()[-len(rows)-1:]))

    # 4. 对账
    src_count = len(rows)
    dst_count = int(psql(db, "SELECT count(*) FROM accounts WHERE migrated_from='sim_migration';") or 0)
    src_bal = sum(Decimal(str(r.get('Balance') or 0)) for r in rows)
    dst_bal = Decimal(psql(db, "SELECT coalesce(sum(balance),0) FROM accounts WHERE migrated_from='sim_migration';") or '0')
    # 层级计数
    src_levels = {}
    for r in rows:
        lv = int(r.get('MemberLevel') or 0)
        src_levels[lv] = src_levels.get(lv, 0) + 1
    dst_levels_raw = psql(db, "SELECT member_level || '=' || count(*) FROM accounts WHERE migrated_from='sim_migration' GROUP BY member_level;")
    dst_levels = {}
    for line in dst_levels_raw.splitlines():
        if '=' in line:
            k, v = line.split('=', 1)
            dst_levels[int(k)] = int(v)
    # 别名唯一性
    alias_dup = psql(db, "SELECT count(*) FROM (SELECT custom_account FROM accounts WHERE custom_account<>'' GROUP BY custom_account HAVING count(*)>1) t;")

    report = {
        'source_count': src_count,
        'imported_count': dst_count,
        'count_match': src_count == dst_count,
        'source_balance_sum': str(src_bal),
        'imported_balance_sum': str(dst_bal),
        'balance_match': src_bal == dst_bal,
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
