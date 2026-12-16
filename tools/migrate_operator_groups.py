#!/usr/bin/env python3
"""Preserve explicit sim group catalogs in a local PostgreSQL rehearsal.

Companion to migrate_sim_to_go.py, not an operator/account/permission importer.
No fallback to mock seeds, group-name matching, or source-number generation.
"""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess


CATALOGS = {'admin': 'company_operator_groups', 'agent': 'operator_groups'}


def source_rows(state, ends):
    if (not isinstance(state, dict) or not ends or len(ends) != len(set(ends))
            or any(end not in CATALOGS for end in ends)):
        raise ValueError('invalid snapshot or end selection')
    result = []
    for end in ends:
        rows = state.get(CATALOGS[end])
        if not isinstance(rows, list) or not rows:
            raise ValueError('selected catalog is missing, empty, or malformed')
        seen = set()
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError('invalid group row')
            code = row.get('GroupId')
            if type(code) is str and re.fullmatch(r'[1-9][0-9]{0,18}', code):
                code = int(code)
            if type(code) is not int or not 0 < code < 2**63:
                raise ValueError('invalid source group number')
            if code in seen:
                raise ValueError('duplicate source group number in selected end')
            seen.add(code)
            name = row.get('GroupName')
            if not isinstance(name, str) or len(name) > 64 or '\x00' in name:
                raise ValueError('invalid group name')
            result.append((end, code, name))
    return sorted(result)


def literal(value):
    return "'" + str(value).replace("'", "''") + "'"


def migration_sql(rows, db):
    values = ',\n'.join('(%s,%d,%s)' % (literal(end), code, literal(name))
                        for end, code, name in rows)
    # Reconcile inside the same lock/transaction so mismatches cannot commit.
    return """
BEGIN;
SET LOCAL standard_conforming_strings = on;
DO $$ BEGIN
    IF current_database() <> %s THEN
        RAISE EXCEPTION 'wrong rehearsal database';
    END IF;
END $$;
LOCK TABLE operator_groups IN SHARE ROW EXCLUSIVE MODE;
CREATE TEMP TABLE expected_operator_groups (
    source_end TEXT NOT NULL, source_group_id BIGINT NOT NULL, name TEXT NOT NULL,
    PRIMARY KEY (source_end, source_group_id)
) ON COMMIT DROP;
INSERT INTO expected_operator_groups VALUES %s;
INSERT INTO operator_groups (source_end, source_group_id, name)
SELECT source_end, source_group_id, name FROM expected_operator_groups
ON CONFLICT (source_end, source_group_id) DO UPDATE SET name=EXCLUDED.name
WHERE operator_groups.name IS DISTINCT FROM EXCLUDED.name;
DO $$ BEGIN
    IF EXISTS (
        SELECT source_end, source_group_id, name FROM expected_operator_groups
        EXCEPT
        SELECT source_end, source_group_id, name FROM operator_groups
    ) OR EXISTS (
        SELECT source_end, source_group_id, name FROM operator_groups
        WHERE source_end IN (SELECT source_end FROM expected_operator_groups)
        EXCEPT
        SELECT source_end, source_group_id, name FROM expected_operator_groups
    ) THEN
        RAISE EXCEPTION 'operator group reconciliation failed';
    END IF;
END $$;
COMMIT;
""" % (literal(db), values)


def execute(db, socket_dir, port, script):
    command = [
        '/usr/sbin/runuser', '-u', 'postgres', '--', '/usr/bin/psql',
        '-X', '-q', '-w', '-h', str(socket_dir), '-p', str(port),
        '-d', db, '-v', 'ON_ERROR_STOP=1',
    ]
    environment = {key: value for key, value in os.environ.items()
                   if not key.startswith('PG')}
    try:
        result = subprocess.run(command, input=script, text=True, capture_output=True,
                                timeout=60, env=environment)
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state', type=Path, required=True)
    parser.add_argument('--end', choices=tuple(CATALOGS), action='append', required=True)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--db')
    parser.add_argument('--socket-dir', type=Path)
    parser.add_argument('--port', type=int, default=55432)
    args = parser.parse_args()
    if args.apply:
        if not args.db or not re.fullmatch(r'daxin_rehearsal_[a-z0-9_]{1,47}', args.db):
            parser.error('--apply requires --db daxin_rehearsal_<name>')
        if (args.socket_dir is None or not args.socket_dir.is_absolute()
                or not args.socket_dir.is_dir()
                or args.socket_dir.resolve() == Path('/run/postgresql')
                or args.socket_dir.resolve() == Path('/var/run/postgresql').resolve()
                or not 1 <= args.port <= 65535):
            parser.error('--apply requires an explicit private Unix socket directory and valid port')
    try:
        state = json.loads(args.state.read_text(encoding='utf-8'))
        rows = source_rows(state, args.end)
    except (OSError, ValueError, UnicodeError):
        print(json.dumps({'passed': False, 'stage': 'source_validation'}))
        return 1
    report = {
        'passed': True, 'mode': 'apply' if args.apply else 'dry-run',
        'source_counts': {end: sum(row[0] == end for row in rows) for end in args.end},
        'scope': 'group numbers and names only; no operators, credentials, or privileges',
    }
    if args.apply:
        report['passed'] = execute(
            args.db, args.socket_dir.resolve(), args.port, migration_sql(rows, args.db))
        report['stage'] = 'committed_and_reconciled' if report['passed'] else 'apply_failed'
    print(json.dumps(report, sort_keys=True))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
