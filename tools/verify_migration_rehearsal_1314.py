#!/usr/bin/env python3
"""RIZ-1314 account-tree migration and restore rehearsal in a private PostgreSQL."""
import argparse
import contextlib
import importlib.util
import io
import json
import os
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.request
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

        def psql_scalar(db, statement):
            return run('psql', '-h', work, '-p', PORT, '-d', db, '-X', '-q', '-v', 'ON_ERROR_STOP=1',
                       '-t', '-A', '-F', '\t', '-c', statement).strip()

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

        catalog_sql = work / 'catalog.sql'
        subprocess.run(['python3', 'tools/import_catalog.py', '--sql-only', str(catalog_sql)],
                       cwd=ROOT, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        shutil.chown(catalog_sql, user='postgres')
        run('psql', '-h', work, '-p', PORT, '-d', TARGET, '-Xq', '-v', 'ON_ERROR_STOP=1',
            '-f', catalog_sql)

        go = '/usr/local/go/bin/go'
        server_bin = work / 'server'
        build_env = dict(os.environ, GOPROXY='off', GOSUMDB='off', GOTOOLCHAIN='local')
        subprocess.run([go, 'build', '-o', str(server_bin), './cmd/server'], cwd=ROOT / 'daxin-server',
                       env=build_env, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=180)
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            http_port = sock.getsockname()[1]
        server_log = work / 'server.log'
        server_env = dict(os.environ,
                          DAXIN_ENV='dev', DAXIN_DRAW_SOURCE='local',
                          DAXIN_DATABASE_URL='host=%s port=%s user=postgres dbname=%s sslmode=disable' % (work, PORT, TARGET),
                          DAXIN_REDIS_ADDR='127.0.0.1:1', DAXIN_PORT=str(http_port),
                          DAXIN_ADMIN_TOKEN='qa-token', DAXIN_AUTH_ALLOW_EMPTY_PASSWORD='false')
        server = subprocess.Popen([str(server_bin)], env=server_env, cwd='/tmp',
                                  stdout=server_log.open('wb'), stderr=subprocess.STDOUT)
        healthy = False
        for _ in range(80):
            if server.poll() is not None:
                break
            try:
                with urllib.request.urlopen('http://127.0.0.1:%d/healthz' % http_port, timeout=1) as resp:
                    healthy = resp.status == 200
                    if healthy:
                        break
            except Exception:
                time.sleep(0.1)
        if not healthy:
            raise RuntimeError('private Go server did not become healthy')

        bets_path = work / 'bets.json'
        serial = 13140001
        bets_path.write_text(json.dumps({'Bets': [{
            'SerialNo': serial, 'Account': 'qa_alias', 'GameId': 2001, 'PeriodNo': '20200101001',
            'BetNo': 201201, 'BetNoName': '冠军 小', 'Odds': 1.9827, 'BetMoney': 55,
            'UnitCount': 1, 'TotalMoney': 55, 'HandicapId': 1, 'BetTime': '2020-01-01 10:00:00',
        }]}, ensure_ascii=False, indent=2), encoding='utf-8')
        migration.load_admin_token = lambda: 'qa-token'
        migration.psql_scalar = psql_scalar
        bet_args = argparse.Namespace(import_bets=bets_path, go_url='http://127.0.0.1:%d' % http_port,
                                      db=TARGET, report_out=out / 'bets-report.json')
        with contextlib.redirect_stdout(io.StringIO()):
            bet_first = migration.import_bets_mode(bet_args)
        first_bet_report = json.loads((out / 'bets-report.json').read_text())
        with contextlib.redirect_stdout(io.StringIO()):
            bet_second = migration.import_bets_mode(bet_args)
        second_bet_report = json.loads((out / 'bets-report.json').read_text())
        bet_count = int(sql(TARGET, 'SELECT count(*) FROM bets WHERE serial_no=%d' % serial))
        share_count = int(sql(TARGET, "SELECT count(*) FROM bet_shares WHERE bet_id=(SELECT id FROM bets WHERE serial_no=%d)" % serial))
        bet_logs = int(sql(TARGET, "SELECT count(*) FROM balance_logs l JOIN accounts a ON a.member_id=l.member_id WHERE a.account='qa_leaf' AND l.change_type='bet'"))
        member_balance = sql(TARGET, "SELECT balance FROM accounts WHERE account='qa_leaf'")
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait(timeout=10)
        server = None

        def full_snapshot(db):
            return (
                sql(db, "SELECT row_to_json(a) FROM accounts a ORDER BY member_id"),
                sql(db, "SELECT row_to_json(l) FROM balance_logs l ORDER BY id"),
                sql(db, "SELECT row_to_json(b) FROM bets b ORDER BY id"),
                sql(db, "SELECT row_to_json(s) FROM bet_shares s ORDER BY bet_id, level"),
                sql(db, "SELECT row_to_json(e) FROM item_exposure e ORDER BY game_id, period_no, bet_no, member_id"),
            )

        backup = work / 'before-restore.dump'
        source_full = full_snapshot(TARGET)
        run('pg_dump', '-h', work, '-p', PORT, '-d', TARGET, '-Fc', '-f', backup)
        run('createdb', '-h', work, '-p', PORT, RESTORE)
        run('pg_restore', '-h', work, '-p', PORT, '-d', RESTORE,
            '--single-transaction', '--exit-on-error', backup)
        restored_full = full_snapshot(RESTORE)
        migrated_after_restore = full_snapshot(TARGET)

        checks = {
            'first_apply_committed': first == 0,
            'second_apply_idempotent': second == 0,
            'tree_parent_alias_and_money_exact': tree == expected_tree,
            'parent_ids_rewritten_to_go_ids': parent_map == expected_parents,
            'one_exact_opening_row_per_account': opening == expected_opening,
            'rerun_preserves_accounts': accounts_second == accounts_first,
            'rerun_adds_no_ledger_rows': ledger_second == ledger_first,
            'go_server_healthy': healthy,
            'first_bet_import_passed': bet_first == 0 and first_bet_report.get('passed') is True,
            'second_bet_import_duplicate': bet_second == 0 and second_bet_report.get('summary', {}).get('duplicate') == 1,
            'one_bet_and_share_rows': bet_count == 1 and share_count >= 3,
            'bet_import_no_balance_or_bet_log': bet_logs == 0 and member_balance == '5.000002',
            'restore_accounts_exact': restored_full[0] == source_full[0],
            'restore_ledger_exact': restored_full[1] == source_full[1],
            'restore_bets_exact': restored_full[2] == source_full[2],
            'restore_bet_shares_exact': restored_full[3] == source_full[3],
            'restore_item_exposure_exact': restored_full[4] == source_full[4],
            'restore_does_not_change_source': migrated_after_restore == source_full,
        }
        report = {'ticket': 'RIZ-1314', 'passed': all(checks.values()), 'checks': checks,
                  'scope': 'synthetic three-level account tree + one unsettled bet; private PostgreSQL and real Go HTTP; apply twice; backup/restore'}
        (out / 'result.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report['passed'] else 1
    finally:
        server_proc = locals().get('server')
        if server_proc is not None:
            server_proc.terminate()
            try:
                server_proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server_proc.kill()
                server_proc.wait(timeout=10)
        subprocess.run(command('pg_ctl', '-D', cluster, '-m', 'fast', '-w', 'stop'),
                       cwd='/tmp', stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
        shutil.rmtree(work, ignore_errors=True)


if __name__ == '__main__':
    raise SystemExit(main())
