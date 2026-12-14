#!/usr/bin/env python3
"""RIZ-1313: member logout revokes the Go bridge session end to end."""
import argparse
import http.client
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PORT = '55432'
MEMBER_ID = 991330
TARGET = 'daxin_rehearsal_bridge'


def main():
    if {name for _, name in socket.if_nameindex()} != {'lo'}:
        raise SystemExit('requires a private loopback-only network namespace')
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix='daxin-1313-', dir='/tmp'))
    shutil.chown(work, user='postgres')
    pg = Path(subprocess.check_output(['pg_config', '--bindir'], text=True).strip())

    def command(executable, *rest):
        return ['runuser', '-u', 'postgres', '--', str(pg / executable), *map(str, rest)]

    def run(executable, *rest):
        result = subprocess.run(command(executable, *rest), cwd='/tmp', timeout=90,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if result.returncode != 0:
            raise RuntimeError('%s failed: %s' % (executable, (result.stderr or result.stdout)[-800:]))
        return result.stdout

    def sql(db, statement):
        return run('psql', '-h', work, '-p', PORT, '-d', db, '-XAtq', '-v', 'ON_ERROR_STOP=1',
                   '-c', statement).strip()

    state_path = work / 'sim-state.json'
    bets_path = work / 'sim-bets.json'
    secret = secrets.token_hex(32)
    os.environ.update(DAXIN_STATE_FILE=str(state_path), DAXIN_BETS_FILE=str(bets_path),
                      DAXIN_SESSION_BRIDGE_SECRET=secret)
    sys.path.insert(0, str(ROOT / 'shared'))
    import sim  # noqa: E402
    import entry_security  # noqa: E402

    state = sim._state()
    state.update(open=True, paused=False, balance=100, credit=100, agent_notices=[], member_sessions={})
    state['agent_accounts'] = [{
        'MemberId': MEMBER_ID, 'MemberLevel': 11, 'Account': 'riz1330fixture',
        'CustomAccount': 'riz1330fixture', 'IsCustomAccount': True, 'Balance': 100, 'Credit': 100,
        'Amount': 100, 'ReturnWaterDone': True, 'OtpDone': True, 'CustomDone': True, 'AgreementDone': True,
    }]
    Path(sim.STATE_FILE).write_text(json.dumps(state, ensure_ascii=False), encoding='utf-8')
    Path(sim.BETS_FILE).write_text('[]\n', encoding='utf-8')
    sid = sim.session_create(MEMBER_ID, 'member')
    member_cookie = entry_security.issue_member_session(MEMBER_ID, sid)
    bridge_cookie = entry_security.issue_bridge_session(MEMBER_ID, sid, 'member', 'riz1330fixture')

    cluster = work / 'pgdata'
    run('initdb', '-D', cluster, '-A', 'trust', '--no-locale')
    member_proc = go_proc = None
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
        sql(TARGET, """INSERT INTO accounts (member_id, account, nickname, member_level, balance, credit, money_type)
            VALUES (%d, 'riz1330fixture', 'riz1330fixture', 11, 100, 100, 1)""" % MEMBER_ID)

        member_port = free_port()
        member_env = dict(os.environ, PORT=str(member_port), DAXIN_SESSION_BRIDGE_SECRET=secret)
        member_proc = subprocess.Popen(['python3', str(ROOT / 'daxin-member/server.py')],
                                       env=member_env, cwd='/tmp',
                                       stdout=open(work / 'member.log', 'wb'), stderr=subprocess.STDOUT)
        wait_http('http://127.0.0.1:%d/' % member_port)

        go = '/usr/local/go/bin/go'
        binary = work / 'server'
        build_env = dict(os.environ, GOPROXY='off', GOSUMDB='off', GOTOOLCHAIN='local')
        subprocess.run([go, 'build', '-o', str(binary), './cmd/server'], cwd=ROOT / 'daxin-server',
                       env=build_env, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=180)
        go_port = free_port()
        go_env = dict(os.environ,
                      DAXIN_ENV='dev', DAXIN_DRAW_SOURCE='local',
                      DAXIN_DATABASE_URL='host=%s port=%s user=postgres dbname=%s sslmode=disable' % (work, PORT, TARGET),
                      DAXIN_REDIS_ADDR='127.0.0.1:1', DAXIN_PORT=str(go_port),
                      DAXIN_ADMIN_TOKEN='qa-token', DAXIN_AUTH_ALLOW_EMPTY_PASSWORD='false',
                      DAXIN_SESSION_BRIDGE_SECRET=secret, DAXIN_BRIDGE_STATE_FILE=str(sim.STATE_FILE))
        go_proc = subprocess.Popen([str(binary)], env=go_env, cwd='/tmp',
                                   stdout=open(work / 'go.log', 'wb'), stderr=subprocess.STDOUT)
        wait_http('http://127.0.0.1:%d/healthz' % go_port)

        def go_history(cookie):
            conn = http.client.HTTPConnection('127.0.0.1', go_port, timeout=5)
            try:
                conn.request('GET', '/api/bet/history', headers={'Cookie': 'daxin_go_session=' + cookie})
                response = conn.getresponse()
                payload = json.loads(response.read() or b'{}')
                return response.status, payload
            finally:
                conn.close()

        before_status, before_payload = go_history(bridge_cookie)
        logout = http.client.HTTPConnection('127.0.0.1', member_port, timeout=5)
        logout.request('POST', '/Member/Logout', headers={'Cookie': 'daxin_agent_memberid=' + member_cookie})
        logout_response = logout.getresponse()
        logout_payload = json.loads(logout_response.read() or b'{}')
        logout.close()
        after_status, after_payload = go_history(bridge_cookie)
        revoked = not sim.session_active(sid, MEMBER_ID)

        new_sid = sim.session_create(MEMBER_ID, 'member')
        new_bridge = entry_security.issue_bridge_session(MEMBER_ID, new_sid, 'member', 'riz1330fixture')
        new_status, new_payload = go_history(new_bridge)
        old_again_status, _ = go_history(bridge_cookie)

        checks = {
            'bridge_valid_before_logout': before_status == 200 and before_payload.get('Status') == 1,
            'logout_succeeded': logout_response.status == 200 and logout_payload.get('Status') == 1,
            'session_revoked_in_sim': revoked,
            'old_bridge_rejected_after_logout': after_status == 401,
            'new_session_bridge_accepted': new_status == 200 and new_payload.get('Status') == 1,
            'old_bridge_still_rejected': old_again_status == 401,
        }
        report = {'ticket': 'RIZ-1313', 'passed': all(checks.values()), 'checks': checks,
                  'scope': 'private PostgreSQL + private Go + isolated member sim sharing one bridge state'}
        (out / 'result.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report['passed'] else 1
    finally:
        for proc in (go_proc, member_proc):
            if proc is not None:
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=10)
        subprocess.run(command('pg_ctl', '-D', cluster, '-m', 'fast', '-w', 'stop'),
                       cwd='/tmp', stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
        shutil.rmtree(work, ignore_errors=True)


def free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def wait_http(url, timeout=15):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1) as response:
                if response.status < 500:
                    return
        except Exception:
            time.sleep(0.1)
    raise RuntimeError('service did not become ready: ' + url)


if __name__ == '__main__':
    raise SystemExit(main())
