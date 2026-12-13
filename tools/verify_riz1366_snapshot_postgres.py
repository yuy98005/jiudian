#!/usr/bin/env python3
"""Check the RIZ-1366 audit SQL on synthetic data in a private PostgreSQL cluster."""
import csv
import hashlib
import json
import os
from pathlib import Path
import pwd
import secrets
import subprocess
import tempfile

from verify_riz1366_snapshot_sql import ROOT, sqlite_classification, synthetic_fixture


TABLES = (
    ('accounts', 'accounts',
     'member_id text PRIMARY KEY, member_level int, money_type int, '
     'credit numeric(18,6), balance numeric(18,6), credit_reset_day date'),
    ('account_credit', 'snapshots',
     'member_id text, balance_group int, amount numeric(18,6), balance numeric(18,6), '
     'credit_reset_day date, created_at timestamptz, updated_at timestamptz'),
    ('balance_logs', 'balance_logs', 'member_id text, amount numeric(18,6), created_at timestamptz'),
)
ROW_FIELDS = ('member_key', 'member_level', 'money_type', 'result', 'zero_credit',
              'credit_diff', 'balance_diff', 'reset_diff')
SEPARATOR = '\n--- per-account ---\n'


def fixture_sql(fixture):
    statements = []
    for table, key, columns in TABLES:
        rows = []
        for entry in fixture[key]:
            row = dict(entry)
            row['member_id'] = row.pop('member_key')
            rows.append(row)
        statements.append(f'CREATE TEMP TABLE {table} ({columns});')
        statements.append(
            f'INSERT INTO {table} SELECT * FROM '
            f'json_populate_recordset(NULL::{table}, $fixture${json.dumps(rows)}$fixture$);'
        )
    return '\n'.join(statements)


def account_query(audit):
    # Reuse the native comparison CTE; only expose the synthetic ID and project rows.
    comparison, marker, _ = audit.rpartition('\nSELECT member_level,')
    if not marker or comparison.count('SELECT a.member_level,') != 1:
        raise ValueError('Unexpected audit SQL projection')
    comparison = comparison.replace('SELECT a.member_level,', 'SELECT a.member_id, a.member_level,', 1)
    return comparison + '''
SELECT member_id AS member_key, member_level, money_type, result,
       (credit = 0)::int AS zero_credit,
       (has_snapshot AND credit <> amount)::int AS credit_diff,
       (has_snapshot AND balance <> opening)::int AS balance_diff,
       (has_snapshot AND reset_diff)::int AS reset_diff
FROM comparison ORDER BY member_id;
'''


def run_postgres(sql):
    bindir = Path(subprocess.check_output(['pg_config', '--bindir'], text=True, timeout=10).strip())
    with tempfile.TemporaryDirectory(prefix='riz1366-pg-', dir='/var/tmp') as directory:
        root = Path(directory)
        data = root / 'data'
        log = root / 'postgres.log'
        port = str(49152 + secrets.randbelow(16384))
        identity = {}
        if os.geteuid() == 0:
            account = pwd.getpwnam('postgres')
            # Hand over the private 0700 directory itself, not a child of a root-only directory.
            os.chown(root, account.pw_uid, account.pw_gid)
            identity = dict(user=account.pw_uid, group=account.pw_gid, extra_groups=[])

        def run(program, *args, **kwargs):
            return subprocess.run(
                [bindir / program, *args], check=True, text=True, cwd=root,
                env={'PATH': os.defpath, 'HOME': directory, 'LC_ALL': 'C'},
                timeout=45, **identity, **kwargs,
            ).stdout

        run('initdb', '-D', data, '-U', 'fixture_owner', '-A', 'trust', '--no-locale',
            stdout=subprocess.DEVNULL)
        try:
            run('pg_ctl', '-D', data, '-l', log, '-w', '-t', '30', '-o',
                f"-c listen_addresses='' -k {root} -p {port}", 'start', stdout=subprocess.DEVNULL)
            return [
                run('psql', '-X', '--csv', '-q', '-v', 'ON_ERROR_STOP=1',
                    '-h', root, '-p', port, '-U', 'fixture_owner', '-d', 'postgres',
                    input=sql, stdout=subprocess.PIPE)
                for _ in range(2)
            ]
        finally:
            if (data / 'postmaster.pid').exists():
                run('pg_ctl', '-D', data, '-m', 'fast', '-w', '-t', '30', 'stop',
                    stdout=subprocess.DEVNULL)


def csv_rows(output, text_fields):
    return [
        {key: value if key in text_fields else int(value) for key, value in row.items()}
        for row in csv.DictReader(output.splitlines())
    ]


def main():
    audit = (ROOT / 'tools' / 'audit_credit_snapshot.sql').read_text()
    fixture = synthetic_fixture()
    rows, aggregate = sqlite_classification(fixture)
    expected_rows = [{key: row[key] for key in ROW_FIELDS} for row in rows]
    sql = (fixture_sql(fixture) + '\nBEGIN READ ONLY;\n' + audit
           + "\n\\echo '--- per-account ---'\n" + account_query(audit) + '\nROLLBACK;\n')
    first, second = run_postgres(sql)
    if first != second:
        raise SystemExit('Native PostgreSQL results differed across two sessions')
    aggregates_csv, accounts_csv = first.split(SEPARATOR)
    if csv_rows(aggregates_csv, {'result'}) != aggregate:
        raise SystemExit('Native PostgreSQL aggregate does not match the synthetic oracle')
    if csv_rows(accounts_csv, {'member_key', 'result'}) != expected_rows:
        raise SystemExit('Native PostgreSQL account classifications do not match the synthetic oracle')
    digest = hashlib.sha256(first.encode('utf-8')).hexdigest()
    print(f'PASS: {len(rows)} accounts, {len(aggregate)} aggregate rows, two identical runs; sha256={digest}')


if __name__ == '__main__':
    main()
