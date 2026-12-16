#!/usr/bin/env python3
"""Synthetic group-number migration, rollback, and restore in a private PG cluster."""

import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
DATABASE = 'daxin_rehearsal_groups'
PORT = '55432'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if {name for _, name in socket.if_nameindex()} != {'lo'}:
        parser.error('requires the run_loopback.py private network namespace')
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    checks = {}
    report = {'passed': False, 'checks': checks, 'scope': 'synthetic private PostgreSQL only'}
    pg = Path(subprocess.check_output(['/usr/bin/pg_config', '--bindir'], text=True).strip())
    environment = {key: value for key, value in os.environ.items() if not key.startswith('PG')}
    environment['PATH'] = '/usr/local/go/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin'

    def check(name, condition):
        checks[name] = bool(condition)
        if not condition:
            raise AssertionError(name)

    with tempfile.TemporaryDirectory(prefix='daxin-group-1497-') as directory:
        work = Path(directory)
        shutil.chown(work, user='postgres')

        def run(executable, *args, ok=True, input=None):
            command = ['/usr/sbin/runuser', '-u', 'postgres', '--',
                       str(pg / executable), *map(str, args)]
            result = subprocess.run(command, cwd='/tmp', input=input, text=True,
                                    capture_output=True, timeout=90, env=environment)
            if ok and result.returncode:
                codes = re.findall(r'(?:ERROR|FATAL):\s+([0-9A-Z]{5})\b', result.stderr)
                report['failure'] = {
                    'executable': executable, 'returncode': result.returncode,
                    'sqlstate': codes[-1] if codes else None,
                }
                raise RuntimeError('private PostgreSQL command failed: ' + executable)
            return result

        def sql(statement, db=DATABASE, ok=True):
            return run('psql', '-XAtq', '-h', work, '-p', PORT, '-d', db,
                       '-v', 'ON_ERROR_STOP=1', '-v', 'VERBOSITY=sqlstate',
                       '-c', statement, ok=ok)

        def catalog(db=DATABASE):
            return sql('SELECT row_to_json(g) FROM operator_groups g ORDER BY id', db).stdout

        def protected():
            return tuple(sql('SELECT row_to_json(t) FROM %s t ORDER BY row_to_json(t)::text'
                             % table).stdout
                         for table in ('operators', 'operator_group_privileges', 'accounts',
                                       'balance_logs'))

        state = work / 'synthetic.json'
        source = {
            'company_operator_groups': [
                {'GroupId': 91001, 'GroupName': '0'},
                {'GroupId': 91003, 'GroupName': '1'},
                {'GroupId': 91007, 'GroupName': '2'},
                {'GroupId': 91009, 'GroupName': 'same'},
                {'GroupId': 91011, 'GroupName': 'same'},
                {'GroupId': 91017, 'GroupName': "quote'\\slash\n$$"},
            ],
            'operator_groups': [{'GroupId': 91001, 'GroupName': '0'}],
            'Password': 'synthetic-sensitive-sentinel',
        }

        def apply(payload, tag, *ends):
            state.write_text(json.dumps(payload), encoding='utf-8')
            before = state.read_bytes()
            command = [sys.executable, str(ROOT / 'tools/migrate_operator_groups.py'),
                       '--state', str(state), '--apply', '--db', DATABASE,
                       '--socket-dir', str(work), '--port', PORT]
            for end in ends or ('admin', 'agent'):
                command.extend(['--end', end])
            result = subprocess.run(command, cwd=ROOT, text=True, capture_output=True,
                                    timeout=90, env=environment)
            (out / (tag + '.log')).write_text(result.stdout + result.stderr)
            check(tag + '_source_unchanged', state.read_bytes() == before)
            check(tag + '_no_payload_in_output',
                  all(value not in result.stdout + result.stderr
                      for value in ('synthetic-sensitive-sentinel', "quote'", '91001')))
            return result

        started = False
        try:
            run('initdb', '-D', work / 'pgdata', '-A', 'trust', '--no-locale')
            run('pg_ctl', '-D', work / 'pgdata', '-l', work / 'postgres.log', '-o',
                "-c listen_addresses='' -c unix_socket_directories='%s' -p %s" % (work, PORT),
                '-w', 'start')
            started = True
            run('createdb', '-h', work, '-p', PORT, DATABASE)
            sql('CREATE ROLE daxin LOGIN')
            schemas = sorted((ROOT / 'daxin-server/migrations').glob('*.sql'))
            for schema in schemas:
                if schema.name.startswith('0020_'):
                    continue
                result = sql(schema.read_text())
                (out / (schema.stem + '.log')).write_text(result.stdout + result.stderr)
            # Source code deliberately collides with an existing unrelated local PK.
            sql("""
                INSERT INTO operator_groups(id,name) VALUES (91001,'native');
                INSERT INTO operators(account,group_id) VALUES ('synthetic_operator',91001);
                INSERT INTO operator_group_privileges VALUES (91001,'synthetic_permission');
                INSERT INTO accounts(account) VALUES ('synthetic_account');
                INSERT INTO balance_logs(member_id,change_type,amount,balance_after)
                    VALUES (1,'synthetic_baseline',0,0);
            """)
            native = catalog()
            guard = protected()
            missing = sql('SELECT source_group_id FROM operator_groups', ok=False)
            check('baseline_missing_source_number_column', missing.returncode != 0)
            (out / 'baseline-missing-column.log').write_text(missing.stderr)
            schema = ROOT / 'daxin-server/migrations/0020_operator_group_source_code.sql'
            sql(schema.read_text())
            check('additive_schema_preserves_native_fields',
                  json.loads(catalog()) == {**json.loads(native),
                                           'source_end': None, 'source_group_id': None})

            result = apply(source, 'first-apply')
            check('first_apply_commits_and_reconciles',
                  result.returncode == 0 and json.loads(result.stdout)['passed'])
            expected = sorted([
                ('admin', 91001, '0'), ('admin', 91003, '1'), ('admin', 91007, '2'),
                ('admin', 91009, 'same'), ('admin', 91011, 'same'),
                ('admin', 91017, "quote'\\slash\n$$"), ('agent', 91001, '0'),
            ])
            imported = sql("""
                SELECT json_build_array(source_end,source_group_id,name) FROM operator_groups
                WHERE source_end IS NOT NULL ORDER BY source_end,source_group_id
            """).stdout
            check('seven_exact_end_code_name_tuples',
                  [tuple(json.loads(line)) for line in imported.splitlines()] == expected)
            check('local_primary_key_not_source_number', sql("""
                SELECT count(*) FROM operator_groups
                WHERE source_group_id IS NOT NULL AND id=source_group_id
            """).stdout.strip() == '0')
            check('same_code_separate_ends', sql("""
                SELECT count(DISTINCT id) FROM operator_groups WHERE source_group_id=91001
            """).stdout.strip() == '2')
            check('same_name_different_codes_not_collapsed', sql("""
                SELECT count(*) FROM operator_groups WHERE name='same'
            """).stdout.strip() == '2')
            first = catalog()
            result = apply(source, 'second-apply')
            check('rerun_preserves_all_rows_ids_and_timestamps',
                  result.returncode == 0 and catalog() == first)
            reordered = copy.deepcopy(source)
            reordered['company_operator_groups'].reverse()
            check('reorder_does_not_reallocate',
                  apply(reordered, 'reordered').returncode == 0 and catalog() == first)
            renamed = copy.deepcopy(source)
            renamed['company_operator_groups'][0]['GroupName'] = 'renamed'
            before_ids = sql('SELECT id FROM operator_groups ORDER BY id').stdout
            check('name_update_preserves_source_and_local_ids',
                  apply(renamed, 'rename').returncode == 0
                  and sql('SELECT id FROM operator_groups ORDER BY id').stdout == before_ids
                  and sql("SELECT name FROM operator_groups WHERE source_end='admin' "
                          "AND source_group_id=91001").stdout.strip() == 'renamed')
            before_failure = catalog()
            partial = copy.deepcopy(renamed)
            partial['company_operator_groups'][0]['GroupName'] = 'must-rollback'
            partial['company_operator_groups'].pop()
            check('incomplete_snapshot_rejected_and_updates_rolled_back',
                  apply(partial, 'incomplete').returncode == 1
                  and catalog() == before_failure)
            invalid = copy.deepcopy(renamed)
            invalid['company_operator_groups'].append(
                {'GroupId': 91001, 'GroupName': 'duplicate'})
            check('duplicate_source_rejected_without_db_changes',
                  apply(invalid, 'duplicate').returncode == 1
                  and catalog() == before_failure)
            # A late write failure must also roll back earlier updates in the batch.
            sql("""
                CREATE FUNCTION reject_synthetic_group() RETURNS trigger LANGUAGE plpgsql AS $$
                BEGIN IF NEW.source_group_id=91999 THEN
                    RAISE EXCEPTION 'synthetic late failure';
                END IF; RETURN NEW; END $$;
                CREATE TRIGGER reject_synthetic BEFORE INSERT ON operator_groups
                    FOR EACH ROW EXECUTE FUNCTION reject_synthetic_group();
            """)
            late = copy.deepcopy(renamed)
            late['company_operator_groups'][0]['GroupName'] = 'must-also-rollback'
            late['company_operator_groups'].append({'GroupId': 91999, 'GroupName': 'reject'})
            check('late_sql_failure_atomic',
                  apply(late, 'late-failure').returncode == 1 and catalog() == before_failure)
            check('unselected_admin_catalog_untouched',
                  apply({'operator_groups': renamed['operator_groups']},
                        'agent-only', 'agent').returncode == 0
                  and catalog() == before_failure)
            check('native_operators_privileges_accounts_ledger_unchanged', protected() == guard)
            check('database_constraints_reject_partial_source_identity', sql(
                "INSERT INTO operator_groups(name,source_end) VALUES ('bad','admin')",
                ok=False).returncode != 0)
            check('database_constraints_reject_duplicate_source_identity', sql(
                "INSERT INTO operator_groups(name,source_end,source_group_id)"
                " VALUES ('bad','admin',91001)", ok=False).returncode != 0)
            backup = work / 'groups.dump'
            run('pg_dump', '-h', work, '-p', PORT, '-d', DATABASE, '-Fc', '-f', backup)
            restored = 'daxin_rehearsal_groups_restore'
            run('createdb', '-h', work, '-p', PORT, restored)
            run('pg_restore', '-h', work, '-p', PORT, '-d', restored,
                '--single-transaction', '--exit-on-error', backup)
            check('backup_restore_preserves_exact_group_rows', catalog(restored) == before_failure)
            report['schema_files'] = len(schemas)
            report['imported_counts'] = {'admin': 6, 'agent': 1}
            report['passed'] = all(checks.values())
        except Exception as exc:
            report['error_type'] = type(exc).__name__
            report['passed'] = False
            raise
        finally:
            if started:
                stopped = run('pg_ctl', '-D', work / 'pgdata', '-m', 'fast', '-w', 'stop',
                              ok=False)
                checks['private_pg_stopped'] = stopped.returncode == 0
                report['passed'] = report['passed'] and checks['private_pg_stopped']
            report['artifact_sha256'] = {
                path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                for path in sorted(out.glob('*.log'))}
            (out / 'result.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, sort_keys=True))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
