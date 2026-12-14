#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""逐户核对 sim agent_accounts 与 Go PostgreSQL accounts/balance_logs。

身份匹配只使用不可变原始 Account（不区分大小写）；member_id 差异本身不是错误，
但 sim 显式保存的 GoMemberId 必须指向同一个 Go 账户。上下级按“父账号”对账，
避免过渡期 sim/Go 数字 ID 不同导致误配。默认严格模式：任何账户字段、别名冲突
或账本 running balance 不一致都会返回 1；--no-fail 只输出报告。
"""
import argparse
import json
import re
import subprocess
import sys
import time
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OPENING_TYPES = {'migration_opening', 'account_opening'}


def dec(value, default='0'):
    if value in (None, ''):
        value = default
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    return result if result.is_finite() else None


def norm(value):
    return str(value or '').strip().lower()


def as_int(value, default=0):
    try:
        return int(value or default)
    except Exception:
        return default


def sim_credit(row):
    value = row.get('Credit')
    if value in (None, ''):
        value = row.get('Amount')
    return dec(value)


def duplicate_keys(rows, key_func):
    seen = defaultdict(list)
    for row in rows:
        key = key_func(row)
        if key:
            seen[key].append(row)
    return {key: items for key, items in seen.items() if len(items) > 1}


def account_key_sim(row):
    return norm(row.get('Account'))


def account_key_go(row):
    return norm(row.get('account'))


def compare_field(diffs, name, left, right):
    if left != right:
        diffs[name] = {'sim': str(left), 'go': str(right)}


def check_ledger(balance, entries):
    """核对单账户 balance_logs：从 0 起逐条累加 amount，必须等于 balance_after，最终等于当前余额。"""
    issues = []
    running = Decimal('0')
    opening_count = 0
    for entry in sorted(entries or [], key=lambda x: as_int(x.get('id'))):
        amount = dec(entry.get('amount'))
        after = dec(entry.get('balance_after'))
        if amount is None or after is None:
            issues.append({'kind': 'invalid_numeric', 'id': as_int(entry.get('id'))})
            continue
        if str(entry.get('change_type') or '') in OPENING_TYPES:
            opening_count += 1
        running += amount
        if after != running:
            issues.append({
                'kind': 'running_balance_break', 'id': as_int(entry.get('id')),
                'expected_after': str(running), 'actual_after': str(after),
            })
    if opening_count == 0 and balance != 0:
        issues.append({'kind': 'missing_opening_ledger'})
    if opening_count > 1:
        issues.append({'kind': 'duplicate_opening_ledger', 'count': opening_count})
    if running != balance:
        issues.append({'kind': 'ledger_balance_mismatch', 'ledger_sum': str(running), 'balance': str(balance)})
    return issues


def reconcile_accounts(sim_rows, go_rows, balance_logs):
    sim_rows = list(sim_rows or [])
    go_rows = list(go_rows or [])
    balance_logs = list(balance_logs or [])
    global_issues = []

    sim_dupes = duplicate_keys(sim_rows, account_key_sim)
    go_dupes = duplicate_keys(go_rows, account_key_go)
    for key, rows in sorted(sim_dupes.items()):
        global_issues.append({'kind': 'duplicate_sim_account', 'account': key,
                              'member_ids': [as_int(x.get('MemberId')) for x in rows]})
    for key, rows in sorted(go_dupes.items()):
        global_issues.append({'kind': 'duplicate_go_account', 'account': key,
                              'member_ids': [as_int(x.get('member_id')) for x in rows]})

    sim_by_account = {account_key_sim(x): x for x in sim_rows if account_key_sim(x) and account_key_sim(x) not in sim_dupes}
    go_by_account = {account_key_go(x): x for x in go_rows if account_key_go(x) and account_key_go(x) not in go_dupes}
    sim_by_id = {as_int(x.get('MemberId')): x for x in sim_rows}
    go_by_id = {as_int(x.get('member_id')): x for x in go_rows}

    accounts = []
    matched = {}
    for key in sorted(set(sim_by_account) | set(go_by_account)):
        s = sim_by_account.get(key)
        g = go_by_account.get(key)
        if s is None:
            accounts.append({'account': key, 'status': 'missing_in_sim', 'go_member_id': as_int(g.get('member_id'))})
            continue
        if g is None:
            accounts.append({'account': key, 'status': 'missing_in_go', 'sim_member_id': as_int(s.get('MemberId'))})
            continue
        sim_id = as_int(s.get('MemberId'))
        go_id = as_int(g.get('member_id'))
        matched[sim_id] = go_id
        diffs = {}
        explicit_go_id = as_int(s.get('GoMemberId'))
        if explicit_go_id and explicit_go_id != go_id:
            compare_field(diffs, 'go_member_id_mapping', explicit_go_id, go_id)

        compare_field(diffs, 'member_level', as_int(s.get('MemberLevel')), as_int(g.get('member_level')))
        compare_field(diffs, 'money_type', as_int(s.get('MoneyType'), 1), as_int(g.get('money_type'), 1))
        compare_field(diffs, 'credit', sim_credit(s), dec(g.get('credit')))
        compare_field(diffs, 'balance', dec(s.get('Balance')), dec(g.get('balance')))
        compare_field(diffs, 'total_hold_rate', dec(s.get('TotalHoldRate')), dec(g.get('total_hold_rate')))
        compare_field(diffs, 'custom_account', norm(s.get('CustomAccount')), norm(g.get('custom_account')))
        compare_field(diffs, 'parent_level', as_int(s.get('ParentLevel')), as_int(g.get('parent_level')))
        for sim_name, go_name, label in (
                ('IsDisabled', 'is_disabled', 'is_disabled'),
                ('IsLocked', 'is_locked', 'is_locked'),
                ('IsPaused', 'is_paused', 'is_paused')):
            compare_field(diffs, label, bool(s.get(sim_name)), bool(g.get(go_name)))

        sim_parent = sim_by_id.get(as_int(s.get('ParentId')))
        go_parent = go_by_id.get(as_int(g.get('parent_id')))
        sim_parent_account = account_key_sim(sim_parent or {})
        go_parent_account = account_key_go(go_parent or {})
        compare_field(diffs, 'parent_account', sim_parent_account, go_parent_account)

        accounts.append({
            'account': key, 'status': 'mismatch' if diffs else 'ok',
            'sim_member_id': sim_id, 'go_member_id': go_id,
            'explicit_go_mapping': bool(explicit_go_id),
            'diffs': diffs,
        })

    # 跨源别名/账号名冲突：同一显示名若属于两个不同逻辑账户，Go 的账号兜底解析会有歧义。
    name_owners = defaultdict(set)
    logical_sim = {as_int(s.get('MemberId')): ('go:%d' % matched[as_int(s.get('MemberId'))]
                   if as_int(s.get('MemberId')) in matched else 'sim:%d' % as_int(s.get('MemberId')))
                   for s in sim_rows}
    for s in sim_rows:
        owner = logical_sim.get(as_int(s.get('MemberId')), 'sim:unknown')
        for value in (s.get('Account'), s.get('CustomAccount')):
            if norm(value):
                name_owners[norm(value)].add(owner)
    for g in go_rows:
        owner = 'go:%d' % as_int(g.get('member_id'))
        for value in (g.get('account'), g.get('custom_account')):
            if norm(value):
                name_owners[norm(value)].add(owner)
    for name, owners in sorted(name_owners.items()):
        if len(owners) > 1:
            global_issues.append({'kind': 'account_name_collision', 'name': name, 'owners': sorted(owners)})

    logs_by_member = defaultdict(list)
    for entry in balance_logs:
        logs_by_member[as_int(entry.get('member_id'))].append(entry)
    ledger = {}
    ledger_bad = 0
    for g in sorted(go_rows, key=lambda x: as_int(x.get('member_id'))):
        go_id = as_int(g.get('member_id'))
        bal = dec(g.get('balance'))
        if bal is None:
            issues = [{'kind': 'invalid_account_balance'}]
        else:
            issues = check_ledger(bal, logs_by_member.get(go_id, []))
        if issues:
            ledger_bad += 1
        ledger[account_key_go(g)] = {
            'go_member_id': go_id, 'log_count': len(logs_by_member.get(go_id, [])),
            'status': 'mismatch' if issues else 'ok', 'issues': issues,
        }

    mismatched_accounts = sum(1 for row in accounts if row.get('status') == 'mismatch')
    missing_in_go = sum(1 for row in accounts if row.get('status') == 'missing_in_go')
    missing_in_sim = sum(1 for row in accounts if row.get('status') == 'missing_in_sim')
    summary = {
        'sim_count': len(sim_rows), 'go_count': len(go_rows), 'matched_count': len(matched),
        'ok_accounts': sum(1 for row in accounts if row.get('status') == 'ok'),
        'mismatched_accounts': mismatched_accounts,
        'missing_in_go': missing_in_go, 'missing_in_sim': missing_in_sim,
        'ledger_accounts': len(ledger), 'ledger_mismatch_accounts': ledger_bad,
        'global_issue_count': len(global_issues),
    }
    summary['passed'] = (not global_issues and mismatched_accounts == 0 and missing_in_go == 0
                         and missing_in_sim == 0 and ledger_bad == 0)
    return {'generated_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
            'summary': summary, 'accounts': accounts, 'ledger': ledger, 'global_issues': global_issues}


def psql_json(db, sql):
    if re.fullmatch(r'[A-Za-z0-9_]{1,63}', db or '') is None:
        raise RuntimeError('invalid database name')
    cmd = ['sudo', '-n', '-u', 'postgres', 'psql', '-X', '-q', '-h', '/var/run/postgresql',
           '-d', db, '-v', 'ON_ERROR_STOP=1', '-t', '-A', '-c', sql]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if result.returncode != 0:
        raise RuntimeError('psql query failed: ' + (result.stderr or '').strip()[:300])
    raw = result.stdout.strip()
    if not raw:
        return []
    return json.loads(raw.splitlines()[-1], parse_float=Decimal)


def fetch_go_rows(db):
    accounts_sql = """
      SELECT COALESCE(json_agg(row_to_json(t) ORDER BY t.member_id), '[]'::json) FROM (
        SELECT member_id,account,custom_account,nickname,memo,parent_id,parent_level,member_level,
               money_type,balance,credit,total_hold_rate,is_disabled,is_locked,is_paused,migrated_from
        FROM accounts ORDER BY member_id
      ) t
    """
    logs_sql = """
      SELECT COALESCE(json_agg(row_to_json(t) ORDER BY t.member_id,t.id), '[]'::json) FROM (
        SELECT id,member_id,change_type,amount,balance_after,ref_id,remark,created_at
        FROM balance_logs ORDER BY member_id,id
      ) t
    """
    return psql_json(db, accounts_sql), psql_json(db, logs_sql)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state', type=Path, default=ROOT / 'shared/state.json')
    parser.add_argument('--db', default='daxin')
    parser.add_argument('--out', type=Path)
    parser.add_argument('--no-fail', action='store_true', help='always exit 0 after writing the report')
    args = parser.parse_args()

    state = json.loads(args.state.read_text(encoding='utf-8'), parse_float=Decimal)
    sim_rows = state.get('agent_accounts') or []
    go_rows, logs = fetch_go_rows(args.db)
    report = reconcile_accounts(sim_rows, go_rows, logs)
    rendered = json.dumps(report, ensure_ascii=False, indent=2, default=str)
    print(rendered)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered + '\n', encoding='utf-8')
    return 1 if not report['summary']['passed'] and not args.no_fail else 0


if __name__ == '__main__':
    sys.exit(main())
