#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""RIZ-1366 / DATA-01 offline audit-SQL cross-check for the dc59052 baseline.

The check is deliberately isolated: synthetic rows live only in an in-memory
SQLite database; no PostgreSQL service, network, shared state, or real account is
used.  The SQLite query is a documented transliteration of the PostgreSQL
preflight in tools/audit_credit_snapshot.sql, while an independent Python
classifier provides a second implementation for row-by-row comparison.
"""
import argparse
import hashlib
import json
import re
import sqlite3
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
T0 = '2026-01-02T06:30:00Z'
T1 = '2026-01-03T08:00:00Z'
EXPECTED_CASE_ORDER = [
    'missing_group_1',
    'multiple_groups',
    'modified_snapshot',
    'ambiguous_timestamp',
    'unexplained',
    'explained_by_logs',
    'matched',
]

SQLITE_COMPARISON_CTE = r'''
WITH snapshots AS (
    SELECT c.*, count(*) OVER (PARTITION BY member_key) AS groups
    FROM account_credit c
), comparison AS (
    SELECT a.member_key, a.member_level, a.money_type, a.credit, a.balance,
           c.amount, c.balance AS opening,
           c.member_key IS NOT NULL AS has_snapshot,
           CASE WHEN c.member_key IS NOT NULL AND a.credit_reset_day IS NOT c.credit_reset_day
                THEN 1 ELSE 0 END AS reset_diff,
           COALESCE((SELECT sum(b.amount) FROM balance_logs b
                     WHERE b.member_key = c.member_key AND b.created_at > c.created_at), 0) AS delta,
           COALESCE((SELECT count(*) FROM balance_logs b
                     WHERE b.member_key = c.member_key AND b.created_at = c.created_at), 0) <> 0 AS same_time,
           CASE
               WHEN c.member_key IS NULL THEN 'missing_group_1'
               WHEN c.groups > 1 THEN 'multiple_groups'
               WHEN c.updated_at <> c.created_at THEN 'modified_snapshot'
               WHEN COALESCE((SELECT count(*) FROM balance_logs b
                              WHERE b.member_key = c.member_key AND b.created_at = c.created_at), 0) <> 0
                    THEN 'ambiguous_timestamp'
               WHEN c.balance + COALESCE((SELECT sum(b.amount) FROM balance_logs b
                                          WHERE b.member_key = c.member_key AND b.created_at > c.created_at), 0) <> a.balance
                    THEN 'unexplained'
               WHEN c.balance <> a.balance THEN 'explained_by_logs'
               ELSE 'matched'
           END AS result
    FROM accounts a
    LEFT JOIN snapshots c ON c.member_key = a.member_key AND c.balance_group = 1
)
'''

SQLITE_ROW_QUERY = SQLITE_COMPARISON_CTE + r'''
SELECT member_key, member_level, money_type, result,
       CASE WHEN credit = 0 THEN 1 ELSE 0 END AS zero_credit,
       CASE WHEN has_snapshot AND credit <> amount THEN 1 ELSE 0 END AS credit_diff,
       CASE WHEN has_snapshot AND balance <> opening THEN 1 ELSE 0 END AS balance_diff,
       CASE WHEN has_snapshot AND reset_diff THEN 1 ELSE 0 END AS reset_diff_flag,
       opening, balance AS current_balance, delta, same_time
FROM comparison
ORDER BY member_key;
'''

SQLITE_AGGREGATE_QUERY = SQLITE_COMPARISON_CTE + r'''
SELECT member_level, money_type, result, count(*) AS accounts,
       count(*) FILTER (WHERE credit = 0) AS zero_credit,
       count(*) FILTER (WHERE has_snapshot AND credit <> amount) AS credit_diffs,
       count(*) FILTER (WHERE has_snapshot AND balance <> opening) AS balance_diffs,
       count(*) FILTER (WHERE has_snapshot AND reset_diff) AS reset_diffs
FROM comparison
GROUP BY member_level, money_type, result
ORDER BY member_level, money_type, result;
'''


def sha256_text(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def line_no(text, needle):
    pos = text.find(needle)
    if pos < 0:
        return None
    return text.count('\n', 0, pos) + 1


def add_check(checks, check_id, path, ok, line, detail):
    checks.append({
        'id': check_id,
        'path': path,
        'status': 'pass' if ok else 'fail',
        'line': line,
        'detail': detail,
    })


def strip_sql_comments(sql):
    return '\n'.join(line.split('--', 1)[0] for line in sql.splitlines())


def audit_case_order(sql):
    start = sql.find('CASE')
    end = sql.find('END AS result', start)
    block = sql[start:end]
    order = re.findall(r"THEN\s+'([^']+)'", block)
    if re.search(r"ELSE\s+'matched'", block):
        order.append('matched')
    return order


def load_sources(root):
    paths = {
        'audit_sql': 'tools/audit_credit_snapshot.sql',
        'migration_0012': 'daxin-server/migrations/0012_w1_data_model.sql',
        'seed_accounts': 'tools/seed_test_accounts.py',
        'migrate_import': 'tools/migrate_sim_to_go.py',
        'reconcile': 'tools/reconcile_account_tree.py',
        'daily_reset': 'daxin-server/internal/store/credit_reset.go',
        'ledger_http': 'daxin-server/internal/bet/ledger_http.go',
        'ledger_model': 'daxin-server/internal/bet/model.go',
    }
    return paths, {name: (root / path).read_text(encoding='utf-8') for name, path in paths.items()}


def static_checks(paths, texts):
    checks = []
    audit = texts['audit_sql']
    uncommented = strip_sql_comments(audit)
    dangerous = r'\b(?:INSERT|UPDATE|DELETE|CREATE|ALTER|DROP|TRUNCATE|REPLACE|MERGE|GRANT|REVOKE)\b'
    add_check(
        checks, 'audit_is_read_only_select', paths['audit_sql'],
        uncommented.lstrip().upper().startswith('WITH') and re.search(dangerous, uncommented, re.I) is None,
        1, '预检只包含只读 WITH/SELECT，无 DDL/DML 关键字')
    add_check(
        checks, 'audit_case_precedence_matches_expected', paths['audit_sql'],
        audit_case_order(audit) == EXPECTED_CASE_ORDER,
        line_no(audit, 'CASE'),
        'CASE 顺序：缺组行→多组→快照已改→同时间戳→不可解释→流水解释→相符')
    add_check(
        checks, 'audit_timestamp_boundaries_explicit', paths['audit_sql'],
        'b.created_at = c.created_at' in audit and
        'b.created_at > c.created_at' in audit and
        'b.created_at >= c.created_at' in audit,
        line_no(audit, 'LEFT JOIN LATERAL'),
        '等于快照时间只触发歧义；流水解释只统计严格晚于快照的变动')
    add_check(
        checks, 'audit_reset_diff_uses_distinct_semantics', paths['audit_sql'],
        'a.credit_reset_day IS DISTINCT FROM c.credit_reset_day' in audit,
        line_no(audit, 'IS DISTINCT FROM'),
        '重置日使用含 NULL 语义的 IS DISTINCT FROM，不把 NULL 当普通相等')
    final_select = '''SELECT member_level, money_type, result, count(*) AS accounts,
       count(*) FILTER (WHERE credit = 0) AS zero_credit,
       count(*) FILTER (WHERE has_snapshot AND credit <> amount) AS credit_diffs,
       count(*) FILTER (WHERE has_snapshot AND balance <> opening) AS balance_diffs,
       count(*) FILTER (WHERE has_snapshot AND reset_diff) AS reset_diffs
FROM comparison
GROUP BY member_level, money_type, result
ORDER BY member_level, money_type, result;'''
    add_check(
        checks, 'audit_final_output_is_aggregate_only', paths['audit_sql'],
        final_select in audit,
        line_no(audit, 'SELECT member_level, money_type, result'),
        '最终输出仅层级/类型/结果计数及差异计数，不输出账户身份或原始金额')

    mig = texts['migration_0012']
    copy_needle = 'INSERT INTO account_credit (member_id, balance_group, amount, balance, credit_reset_day)'
    add_check(
        checks, '0012_one_time_group_snapshot_copy', paths['migration_0012'],
        copy_needle in mig and
        'SELECT member_id, 1, credit, balance, credit_reset_day FROM accounts' in mig and
        'ON CONFLICT (member_id, balance_group) DO NOTHING' in mig,
        line_no(mig, copy_needle),
        '0012 仅把迁移当时 accounts 三列复制到组 1')
    upper_mig = mig.upper()
    add_check(
        checks, '0012_has_no_later_group_row_update', paths['migration_0012'],
        'UPDATE ACCOUNT_CREDIT' not in upper_mig and upper_mig.count('INSERT INTO ACCOUNT_CREDIT') == 1,
        line_no(mig, copy_needle),
        '0012 内没有后续更新组快照行的路径')

    seed = texts['seed_accounts']
    seed_insert = 'insert into accounts (account,nickname,parent_id,parent_level,member_level,balance,credit,handicap_id,memo)'
    add_check(
        checks, 'seed_insert_writes_accounts_not_group_snapshot', paths['seed_accounts'],
        seed_insert in seed and 'account_credit' not in seed and 'credit_reset_day' not in seed,
        line_no(seed, seed_insert),
        '开户只插入 accounts 当前额度/余额，不建组快照、不写重置日')

    migrate = texts['migrate_import']
    reconcile = texts['reconcile']
    add_check(
        checks, 'migration_credit_zero_is_explicit_not_missing', paths['migrate_import'],
        'sim_credit(row)' in migrate and "value = row.get('Credit')" in reconcile and
        "if value in (None, ''):" in reconcile and "value = row.get('Amount')" in reconcile,
        line_no(migrate, 'sim_credit(row)'),
        '迁移导入保留显式 Credit=0；只有缺失/空 Credit 才回退 Amount')
    add_check(
        checks, 'migration_rerun_requires_marker_and_refuses_live_ledger', paths['migrate_import'],
        'migrated != MIGRATION_TAG and not overwrite_existing' in migrate and
        "non_opening = [x for x in entries if str(x.get('change_type') or '') not in OPENING_TYPES]" in migrate and
        'refusing to rewrite a live ledger' in migrate and
        "'balance': sql_lit(balance)" in migrate and "'credit': sql_lit(credit)" in migrate,
        line_no(migrate, 'refusing to rewrite a live ledger'),
        '重跑仅更新带迁移标记且无经营流水的账户；余额/额度按显式源快照同事务更新')
    add_check(
        checks, 'migration_opening_log_is_not_group_snapshot', paths['migrate_import'],
        "'migration_opening'" in migrate and 'NOT EXISTS (' in migrate and
        'account_credit' not in migrate and 'credit_reset_day' not in migrate,
        line_no(migrate, "'migration_opening'"),
        '迁移期初流水只补一次，不建组快照也不写重置日')

    reset = texts['daily_reset']
    add_check(
        checks, 'reset_uses_accounts_current_row', paths['daily_reset'],
        'func (creditAccountRow) TableName() string { return "accounts" }' in reset and
        'clause.Locking{Strength: "UPDATE"}' in reset,
        line_no(reset, 'func (creditAccountRow) TableName() string'),
        '日重置锁定并读取 accounts 当前行')
    nil_start = reset.find('if row.CreditResetDay == nil')
    nil_end = reset.find('last := localDay', nil_start)
    nil_block = reset[nil_start:nil_end]
    add_check(
        checks, 'reset_null_day_only_sets_anchor', paths['daily_reset'],
        nil_start >= 0 and '"credit_reset_day": today' in nil_block and '"balance"' not in nil_block,
        line_no(reset, 'if row.CreditResetDay == nil'),
        '首次 NULL 只建立账户级日期锚点，不清改既有余额')
    add_check(
        checks, 'reset_crossday_writes_account_not_group', paths['daily_reset'],
        'resetTarget := row.Credit.Sub(childCredit)' in reset and '"balance": resetTarget' in reset and
        '"credit_reset_day": today' in reset and 'credit_daily_reset' in reset and
        'account_credit' not in reset,
        line_no(reset, 'resetTarget := row.Credit.Sub(childCredit)'),
        '跨日重置写 accounts.balance/credit_reset_day（保留直属下级额度），并按非零差额记流水；不写组快照')

    ledger = texts['ledger_http']
    model = texts['ledger_model']
    add_check(
        checks, 'ledger_model_maps_money_row_to_accounts', paths['ledger_model'],
        'func (accountMoneyRow) TableName() string { return "accounts" }' in model,
        line_no(model, 'func (accountMoneyRow) TableName() string'),
        '账本 money row 映射 accounts 表')
    add_check(
        checks, 'ledger_returns_current_account_money_fields', paths['ledger_http'],
        'Where("account = ? OR custom_account = ?", name, name)' in ledger and
        'Balance: account.Balance' in ledger and 'Credit: account.Credit' in ledger and
        'MoneyType: account.MoneyType' in ledger,
        line_no(ledger, 'Balance: account.Balance'),
        '账本按原始账号/别名查 accounts 当前行并返回当前 Balance/Credit/MoneyType')
    upper_ledger = ledger.upper()
    add_check(
        checks, 'ledger_does_not_read_or_write_group_snapshot', paths['ledger_http'],
        'account_credit' not in ledger and '.Update' not in ledger and 'UPDATE ACCOUNTS' not in upper_ledger,
        line_no(ledger, 'Balance: account.Balance'),
        '账本读取不查 account_credit，也不回写账户金额')
    return checks


def synthetic_fixture():
    def acc(key, level, money_type, credit, balance, reset_day):
        return {'member_key': key, 'member_level': level, 'money_type': money_type,
                'credit': credit, 'balance': balance, 'credit_reset_day': reset_day}

    def snap(key, group, amount, balance, reset_day, created=T0, updated=T0):
        return {'member_key': key, 'balance_group': group, 'amount': amount, 'balance': balance,
                'credit_reset_day': reset_day, 'created_at': created, 'updated_at': updated}

    def log(key, amount, created, change_type='synthetic_bet'):
        return {'member_key': key, 'change_type': change_type, 'amount': amount, 'created_at': created}

    return {
        'accounts': [
            acc('S01_MATCHED', 1, 1, 100, 100, '2026-01-02'),
            acc('S02_EXPLAINED', 2, 1, 100, 74, '2026-01-11'),
            acc('S03_NEW_SEED', 11, 1, 100000, 100000, None),
            acc('S04_NEW_MIGRATION', 11, 1, 100, 55, None),
            acc('S05_ZERO_CREDIT', 11, 1, 0, 0, '2026-01-02'),
            acc('S06_RESET_DAY_ONLY', 3, 1, 100, 100, '2026-01-11'),
            acc('S07_UNEXPLAINED_DOWN', 11, 1, 100, 90, '2026-01-02'),
            acc('S08_UNEXPLAINED_UP', 11, 1, 100, 110, '2026-01-02'),
            acc('S09_AMBIGUOUS_TS', 11, 1, 100, 90, '2026-01-02'),
            acc('S10_MULTIPLE_GROUPS', 11, 1, 100, 100, '2026-01-02'),
            acc('S11_MODIFIED_SNAPSHOT', 11, 1, 100, 100, '2026-01-02'),
            acc('S12_RESET_LOG_EXPLAINED', 11, 1, 100, 100, '2026-01-11'),
            acc('S13_BEFORE_LOG_UNEXPLAINED', 11, 1, 100, 90, '2026-01-02'),
            acc('S14_NULL_RESET_DISTINCT', 11, 1, 100, 100, None),
        ],
        'snapshots': [
            snap('S01_MATCHED', 1, 100, 100, '2026-01-02'),
            snap('S02_EXPLAINED', 1, 100, 100, '2026-01-02'),
            snap('S05_ZERO_CREDIT', 1, 0, 0, '2026-01-02'),
            snap('S06_RESET_DAY_ONLY', 1, 100, 100, '2026-01-02'),
            snap('S07_UNEXPLAINED_DOWN', 1, 100, 100, '2026-01-02'),
            snap('S08_UNEXPLAINED_UP', 1, 100, 100, '2026-01-02'),
            snap('S09_AMBIGUOUS_TS', 1, 100, 100, '2026-01-02'),
            snap('S10_MULTIPLE_GROUPS', 1, 60, 60, '2026-01-02'),
            snap('S10_MULTIPLE_GROUPS', 2, 40, 40, '2026-01-02'),
            snap('S11_MODIFIED_SNAPSHOT', 1, 100, 100, '2026-01-02', updated=T1),
            snap('S12_RESET_LOG_EXPLAINED', 1, 100, 80, '2026-01-10'),
            snap('S13_BEFORE_LOG_UNEXPLAINED', 1, 100, 100, '2026-01-02'),
            snap('S14_NULL_RESET_DISTINCT', 1, 100, 100, '2026-01-02'),
        ],
        'balance_logs': [
            log('S02_EXPLAINED', -20, '2026-01-03T10:00:00Z'),
            log('S02_EXPLAINED', -6, '2026-01-04T10:00:00Z'),
            log('S04_NEW_MIGRATION', 55, '2026-01-03T09:00:00Z', 'migration_opening'),
            log('S09_AMBIGUOUS_TS', -10, T0),
            log('S12_RESET_LOG_EXPLAINED', 20, '2026-01-11T00:01:00Z', 'credit_daily_reset'),
            log('S13_BEFORE_LOG_UNEXPLAINED', -10, '2026-01-01T23:00:00Z'),
        ],
    }


def python_classifier(fixture):
    snapshots = {}
    for row in fixture['snapshots']:
        snapshots.setdefault(row['member_key'], []).append(row)
    logs = {}
    for row in fixture['balance_logs']:
        logs.setdefault(row['member_key'], []).append(row)
    output = []
    for account in sorted(fixture['accounts'], key=lambda row: row['member_key']):
        key = account['member_key']
        all_snaps = snapshots.get(key, [])
        group1 = [row for row in all_snaps if row['balance_group'] == 1]
        snap = group1[0] if group1 else None
        entries = logs.get(key, [])
        same_time = False
        delta = Decimal('0')
        if snap is not None:
            same_time = any(row['created_at'] == snap['created_at'] for row in entries)
            delta = sum((Decimal(str(row['amount'])) for row in entries
                         if row['created_at'] > snap['created_at']), Decimal('0'))
        if snap is None:
            result = 'missing_group_1'
        elif len(all_snaps) > 1:
            result = 'multiple_groups'
        elif snap['updated_at'] != snap['created_at']:
            result = 'modified_snapshot'
        elif same_time:
            result = 'ambiguous_timestamp'
        elif Decimal(str(snap['balance'])) + delta != Decimal(str(account['balance'])):
            result = 'unexplained'
        elif Decimal(str(snap['balance'])) != Decimal(str(account['balance'])):
            result = 'explained_by_logs'
        else:
            result = 'matched'
        output.append({
            'member_key': key,
            'result': result,
            'zero_credit': account['credit'] == 0,
            'credit_diff': bool(snap and account['credit'] != snap['amount']),
            'balance_diff': bool(snap and account['balance'] != snap['balance']),
            'reset_diff': bool(snap and account['credit_reset_day'] != snap['credit_reset_day']),
            'opening_balance': snap['balance'] if snap else None,
            'current_balance': account['balance'],
            'log_delta_after_opening': int(delta),
            'same_time': same_time,
        })
    return output


def open_fixture_db(fixture):
    db = sqlite3.connect(':memory:')
    db.executescript('''
CREATE TABLE accounts(member_key TEXT PRIMARY KEY, member_level INTEGER, money_type INTEGER,
                      credit NUMERIC, balance NUMERIC, credit_reset_day TEXT);
CREATE TABLE account_credit(member_key TEXT, balance_group INTEGER, amount NUMERIC, balance NUMERIC,
                            credit_reset_day TEXT, created_at TEXT, updated_at TEXT);
CREATE TABLE balance_logs(member_key TEXT, change_type TEXT, amount NUMERIC, created_at TEXT);
''')
    db.executemany('INSERT INTO accounts VALUES (:member_key,:member_level,:money_type,:credit,:balance,:credit_reset_day)',
                   fixture['accounts'])
    db.executemany('INSERT INTO account_credit VALUES (:member_key,:balance_group,:amount,:balance,:credit_reset_day,:created_at,:updated_at)',
                   fixture['snapshots'])
    db.executemany('INSERT INTO balance_logs VALUES (:member_key,:change_type,:amount,:created_at)',
                   fixture['balance_logs'])
    return db


def sqlite_classification(fixture):
    db = open_fixture_db(fixture)
    try:
        rows = []
        for row in db.execute(SQLITE_ROW_QUERY):
            (key, level, money_type, result, zero_credit, credit_diff, balance_diff, reset_diff,
             opening, current, delta, same_time) = row
            rows.append({
                'member_key': key,
                'member_level': level,
                'money_type': money_type,
                'result': result,
                'zero_credit': bool(zero_credit),
                'credit_diff': bool(credit_diff),
                'balance_diff': bool(balance_diff),
                'reset_diff': bool(reset_diff),
                'opening_balance': opening,
                'current_balance': current,
                'log_delta_after_opening': delta,
                'same_time': bool(same_time),
            })
        aggregate = []
        for row in db.execute(SQLITE_AGGREGATE_QUERY):
            (level, money_type, result, accounts, zero_credit, credit_diffs, balance_diffs, reset_diffs) = row
            aggregate.append({
                'member_level': level,
                'money_type': money_type,
                'result': result,
                'accounts': accounts,
                'zero_credit': zero_credit,
                'credit_diffs': credit_diffs,
                'balance_diffs': balance_diffs,
                'reset_diffs': reset_diffs,
            })
        return rows, aggregate
    finally:
        db.close()


def sqlite_classifier(fixture):
    return sqlite_classification(fixture)[0]


def sqlite_aggregate(fixture):
    return sqlite_classification(fixture)[1]


def aggregate_from_rows(rows):
    grouped = {}
    for row in rows:
        key = (row['member_level'], row['money_type'], row['result'])
        item = grouped.setdefault(key, {
            'member_level': row['member_level'],
            'money_type': row['money_type'],
            'result': row['result'],
            'accounts': 0,
            'zero_credit': 0,
            'credit_diffs': 0,
            'balance_diffs': 0,
            'reset_diffs': 0,
        })
        item['accounts'] += 1
        item['zero_credit'] += int(row['zero_credit'])
        item['credit_diffs'] += int(row['credit_diff'])
        item['balance_diffs'] += int(row['balance_diff'])
        item['reset_diffs'] += int(row['reset_diff'])
    return [grouped[key] for key in sorted(grouped)]


def comparable(rows):
    return [{key: value for key, value in row.items() if key not in ('member_level', 'money_type')}
            for row in rows]


def ownership_matrix():
    return [
        {'field': 'accounts.credit', 'source_of_current_value': 'accounts 当前行',
         'update_responsibility': '开户/迁移写入；迁移重跑可更新；日重置只读作目标；账本只读',
         'group_snapshot_relation': '0012 一次性复制为 account_credit.amount'},
        {'field': 'accounts.balance', 'source_of_current_value': 'accounts 当前行',
         'update_responsibility': '开户/迁移首次写入；迁移重跑不覆盖；日重置跨日写 credit 并记流水；账本只读',
         'group_snapshot_relation': '0012 一次性复制为 account_credit.balance'},
        {'field': 'accounts.credit_reset_day', 'source_of_current_value': 'accounts 当前行',
         'update_responsibility': '开户/迁移不写；日重置 NULL 建锚、跨日推进；账本不返回',
         'group_snapshot_relation': '0012 一次性复制为 account_credit.credit_reset_day'},
        {'field': 'account_credit.amount/balance/credit_reset_day', 'source_of_current_value': '组级迁移时点快照',
         'update_responsibility': '被对照的开户、迁移导入、日重置、账本读取均不写',
         'group_snapshot_relation': '不得直接覆盖 accounts 当前值'},
        {'field': 'balance_logs.amount/balance_after', 'source_of_current_value': '账户级流水',
         'update_responsibility': '迁移期初仅补一次；日重置仅非零差额写入；账本不用它重算余额',
         'group_snapshot_relation': '只在严格前提下解释快照后差异'},
    ]


def build_verification(root):
    paths, texts = load_sources(root)
    checks = static_checks(paths, texts)
    fixture = synthetic_fixture()
    python_first = python_classifier(fixture)
    python_second = python_classifier(fixture)
    sqlite_rows, sqlite_aggregate_rows = sqlite_classification(fixture)
    sqlite_repeat, sqlite_aggregate_repeat = sqlite_classification(fixture)
    comparable_python = comparable(python_first)
    comparable_sqlite = comparable(sqlite_rows)
    mismatches = []
    for left, right in zip(comparable_python, comparable_sqlite):
        if left != right:
            mismatches.append({'python': left, 'sqlite': right})
    counts = {}
    for row in sqlite_rows:
        counts[row['result']] = counts.get(row['result'], 0) + 1
    aggregate_matches_rows = sqlite_aggregate_rows == aggregate_from_rows(sqlite_rows)

    inputs = [{'name': name, 'path': path, 'sha256': sha256_text(texts[name])}
              for name, path in paths.items()]
    tool_text = (root / 'tools' / 'verify_riz1366_snapshot_sql.py').read_text(encoding='utf-8')
    inputs.append({'name': 'verifier_tool', 'path': 'tools/verify_riz1366_snapshot_sql.py',
                   'sha256': sha256_text(tool_text)})

    payload = {
        'schema': 'riz1366-audit-sql-crosscheck-v1',
        'scope': 'native dc59052 source static ownership plus synthetic row-level SQL cross-check; no real account data',
        'semantic_mapping': [
            'PostgreSQL bool_or(b.created_at = c.created_at) → SQLite count(*)<>0 with the same equality predicate',
            'PostgreSQL sum FILTER (WHERE b.created_at > c.created_at) → SQLite scalar sum with the same strict inequality',
            'the lateral outer >= predicate is covered by the union of equality (ambiguity) and strict-after (replay) predicates',
            'PostgreSQL IS DISTINCT FROM → SQLite IS NOT for NULL-aware reset-date comparison in synthetic text dates',
        ],
        'inputs': inputs,
        'static_checks': checks,
        'audit_case_order': audit_case_order(texts['audit_sql']),
        'field_matrix': ownership_matrix(),
        'synthetic_population': {
            'kind': 'fully synthetic labels in memory',
            'account_count': len(fixture['accounts']),
            'snapshot_row_count': len(fixture['snapshots']),
            'balance_log_count': len(fixture['balance_logs']),
            'incremental_boundary_cases': ['S13_BEFORE_LOG_UNEXPLAINED', 'S14_NULL_RESET_DISTINCT'],
        },
        'classification_counts': counts,
        'count_matrix': sqlite_aggregate_rows,
        'accounts': sqlite_rows,
        'crosscheck': {
            'sqlite_version': sqlite3.sqlite_version,
            'python_rows': len(python_first),
            'sqlite_rows': len(sqlite_rows),
            'mismatches': mismatches,
            'aggregate_matches_rows': aggregate_matches_rows,
            'python_repeat_consistent': python_first == python_second,
            'sqlite_repeat_consistent': sqlite_rows == sqlite_repeat and sqlite_aggregate_rows == sqlite_aggregate_repeat,
        },
        'repeat': {
            'runs': 2,
            'consistent': (python_first == python_second and sqlite_rows == sqlite_repeat and
                           sqlite_aggregate_rows == sqlite_aggregate_repeat),
            'sha256': sha256_text(json.dumps({'rows': sqlite_rows, 'count_matrix': sqlite_aggregate_rows},
                                             ensure_ascii=False, sort_keys=True, separators=(',', ':'))),
        },
        'uncovered': [
            '未连接 PostgreSQL；SQLite 交叉核对不验证 PostgreSQL 执行计划、类型精度、索引、时区或并发',
            '未核对真实账户身份、现金户或迁移全量；DATA-02/RIZ-1314 与 1315 仍独立',
            '流水重放吻合只适用于单组且未修改快照，不证明历史交易完整性',
            '本轮不重复上一轮写路径内存模型；只补原生账本与 audit SQL 口径核对',
        ],
    }
    failed = [check['id'] for check in checks if check['status'] == 'fail']
    ok = (not failed and not mismatches and aggregate_matches_rows and python_first == python_second and
          sqlite_rows == sqlite_repeat and sqlite_aggregate_rows == sqlite_aggregate_repeat and
          len(sqlite_rows) == len(fixture['accounts']))
    payload['overall'] = {'status': 'pass' if ok else 'fail', 'failed_checks': failed}
    return payload


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, help='write canonical JSON evidence')
    args = parser.parse_args(argv)
    payload = build_verification(ROOT)
    out = json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + '\n'
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(out, encoding='utf-8')
    else:
        sys.stdout.write(out)
    return 0 if payload['overall']['status'] == 'pass' else 1


if __name__ == '__main__':
    sys.exit(main())
