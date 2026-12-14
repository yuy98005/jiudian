#!/usr/bin/env python3
"""RIZ-1314 account-tree migration and restore rehearsal in a private PostgreSQL."""
import argparse
import contextlib
import importlib.util
import io
import json
import shutil
import socket
import subprocess
import tempfile
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
PORT = '55432'
TARGET = 'daxin_rehearsal_import'
RESTORE = 'daxin_rehearsal_restore'


def main():
    if {name for _, name in socket.if_nameindex()} != {'lo'}:
        raise SystemExit('requires a private loopback-only network namespace')
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix='daxin-1314-', dir='/tmp'))
    shutil.chown(work, user='postgres')
    pg = Path(subprocess.check_output(['pg_config', '--bindir'], text=True).strip())

    def command(executable, *rest):
        return ['runuser', '-u', 'postgres', '--', str(pg / executable), *map(str, rest)]

    def run(executable, *rest, input=None):
        result = subprocess.run(command(executable, *rest), input=input, cwd='/tmp', timeout=90,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if result.returncode != 0:
            raise RuntimeError('%s failed: %s' % (executable, (result.stderr or result.stdout)[-800:]))
        return result.stdout

    def sql(db, statement):
        return run('psql', '-h', work, '-p', PORT, '-d', db, '-XAtq', '-v', 'ON_ERROR_STOP=1',
                   '-c', statement).strip()

    def snapshot(db):
        return (
            sql(db, "SELECT (row_to_json(a)::jsonb - 'updated_at')::text FROM accounts a ORDER BY member_id"),
            sql(db, "SELECT row_to_json(l) FROM balance_logs l ORDER BY id"),
        )

    state = work / 'synthetic.json'
    state.write_text(json.dumps({'agent_accounts': [
        {'MemberId': 901, 'Account': 'qa_root', 'MemberLevel': 2, 'Balance': '1.000000',
         'Credit': '20.000001', 'TotalHoldRate': '95',
         'HoldSetting': [{'GameId': 2001, 'HoldRate': '5', 'InterceptHoldRate': '0', 'IsInterceptHold': False}]},
        {'MemberId': 902, 'Account': 'qa_branch', 'ParentId': 901, 'ParentLevel': 2,
         'MemberLevel': 3, 'Balance': '4.000001', 'Credit': '10.000002', 'TotalHoldRate': '90'},
        {'MemberId': 903, 'Account': 'qa_leaf', 'CustomAccount': 'qa_alias', 'IsCustomAccount': True,
         'ParentId': 902, 'ParentLevel': 3, 'MemberLevel': 11, 'Balance': '5.000002',
         'Credit': '0', 'TotalHoldRate': '0'},
    ]}, ensure_ascii=False, indent=2), encoding='utf-8')

    cluster = work / 'pgdata'
    run('initdb', '-D', cluster, '-A', 'trust', '--no-locale')
    try:
        run('pg_ctl', '-D', cluster, '-l', work / 'postgres.log', '-o',
            "-c listen_addresses='' -c unix_socket_directories='%s' -p %s" % (work, PORT), '-w', 'start')
        run('createdb', '-h', work, '-p', PORT, TARGET)
        run('psql', '-h', work, '-p', PORT, '-d', TARGET, '-Xq', '-v', 'ON_ERROR_STOP=1',
            '-c', 'CREATE ROLE daxin LOGIN')
        migrations = work / 'migrations'
        shutil.copytree(ROOT / 'daxin-server/migrations', migrations)
        for path in [migrations, *migrations.rglob('*')]:
            shutil.chown(path, user='postgres')
        for migration in sorted(migrations.glob('*.sql')):
            run('psql', '-h', work, '-p', PORT, '-d', TARGET, '-Xq', '-v', 'ON_ERROR_STOP=1',
                '-f', migration)

        spec = importlib.util.spec_from_file_location('migration_1314', ROOT / 'tools/migrate_sim_to_go.py')
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        migration.ROOT = ROOT

        def psql_command(db):
            return command('psql', '-h', work, '-p', PORT, '-d', db, '-X', '-v', 'ON_ERROR_STOP=1')

        migration.psql_command = psql_command

        def psql_json(db, statement):
            raw = run('psql', '-h', work, '-p', PORT, '-d', db, '-X', '-q', '-v', 'ON_ERROR_STOP=1',
                      '-t', '-A', '-c', statement).strip()
            if not raw:
                return []
            return json.loads(raw.splitlines()[-1], parse_float=Decimal)

        migration.recon.psql_json = psql_json

        def apply():
            with patch('sys.argv', ['migrate_sim_to_go.py', '--apply', '--db', TARGET,
                                    '--state', str(state), '--report-out', str(out / 'apply-report.json')]):
                with contextlib.redirect_stdout(io.StringIO()):
                    return migration.main()

        first = apply()
        accounts_first, ledger_first = snapshot(TARGET)
        second = apply()
        accounts_second, ledger_second = snapshot(TARGET)
        tree = sql(TARGET, """
            SELECT string_agg(account || '|' || member_level || '|' || parent_id || '|' ||
                   custom_account || '|' || is_custom_account::int || '|' || balance || '|' || credit,
                   E'\\n' ORDER BY account)
            FROM accounts WHERE migrated_from='sim_migration'
        """)
        opening = sql(TARGET, """
            SELECT string_agg(account || '|' || change_type || '|' || amount || '|' || balance_after,
                   E'\\n' ORDER BY account)
            FROM balance_logs l JOIN accounts a ON a.member_id=l.member_id
            WHERE l.change_type='migration_opening'
        """)
        parent_map = sql(TARGET, """
            SELECT string_agg(child.account || '>' || parent.account, E'\\n' ORDER BY child.account)
            FROM accounts child JOIN accounts parent ON parent.member_id=child.parent_id
            WHERE child.migrated_from='sim_migration'
        """)
        expected_tree = (
            'qa_branch|3|1||0|4.000001|10.000002\n'
            'qa_leaf|11|2|qa_alias|1|5.000002|0.000000\n'
            'qa_root|2|0||0|1.000000|20.000001'
        )
        expected_opening = (
            'qa_branch|migration_opening|4.000001|4.000001\n'
            'qa_leaf|migration_opening|5.000002|5.000002\n'
            'qa_root|migration_opening|1.000000|1.000000'
        )
        expected_parents = 'qa_branch>qa_root\nqa_leaf>qa_branch'

        backup = work / 'before-restore.dump'
        run('pg_dump', '-h', work, '-p', PORT, '-d', TARGET, '-Fc', '-f', backup)
        run('createdb', '-h', work, '-p', PORT, RESTORE)
        run('pg_restore', '-h', work, '-p', PORT, '-d', RESTORE,
            '--single-transaction', '--exit-on-error', backup)
        restored_accounts, restored_ledger = snapshot(RESTORE)
        migrated_after_restore = snapshot(TARGET)

        checks = {
            'first_apply_committed': first == 0,
            'second_apply_idempotent': second == 0,
            'tree_parent_alias_and_money_exact': tree == expected_tree,
            'parent_ids_rewritten_to_go_ids': parent_map == expected_parents,
            'one_exact_opening_row_per_account': opening == expected_opening,
            'rerun_preserves_accounts': accounts_second == accounts_first,
            'rerun_adds_no_ledger_rows': ledger_second == ledger_first,
            'restore_accounts_exact': restored_accounts == accounts_second,
            'restore_ledger_exact': restored_ledger == ledger_first,
            'restore_does_not_change_source': migrated_after_restore == (accounts_second, ledger_second),
        }
        report = {'ticket': 'RIZ-1314', 'passed': all(checks.values()), 'checks': checks,
                  'scope': 'synthetic three-level account tree; private PostgreSQL; apply twice; backup/restore'}
        (out / 'result.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report['passed'] else 1
    finally:
        subprocess.run(command('pg_ctl', '-D', cluster, '-m', 'fast', '-w', 'stop'),
                       cwd='/tmp', stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
        shutil.rmtree(work, ignore_errors=True)


if __name__ == '__main__':
    raise SystemExit(main())
