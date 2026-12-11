#!/usr/bin/env python3
"""Exercise the native agent report against Go and an isolated PostgreSQL fixture."""
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import ExitStack
from datetime import date, timedelta
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import urlopen

from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import sync_playwright

from verify_agent_report_native_1336 import ARCHIVE, GAME, verify_hierarchy
from verify_agent_u05_control_profit_settings_2001 import GROUP2, ROOT, login

OUT = ROOT / 'capture-evidence/local-verification/agent-report-go-1336'


def ready(url, process):
    for _ in range(100):
        if process.poll() is not None:
            raise RuntimeError('isolated process exited before readiness')
        try:
            with urlopen(url, timeout=1) as response:
                return response.read()
        except URLError:
            time.sleep(.1)
    raise RuntimeError('isolated process did not become ready')


def run(work, out, source, result):
    pg = Path(subprocess.check_output(['pg_config', '--bindir'], text=True).strip())
    db = work / 'pg'
    db.mkdir(mode=0o700)
    work.chmod(0o711)
    owner = 'postgres' if os.getuid() == 0 else subprocess.check_output(['id', '-un'], text=True).strip()
    as_owner = ['runuser', '-u', owner, '--'] if os.getuid() == 0 else []
    if as_owner:
        shutil.chown(db, user=owner)

    # Start only private processes, ignoring any inherited service configuration.
    env = {'PATH': os.environ['PATH'], 'HOME': str(Path.home()), 'NO_PROXY': '*'}

    def pg_run(tool, *args, **kwargs):
        return subprocess.run([*as_owner, str(pg / tool), *args], env=env, check=True, **kwargs)

    def sql(*args, **kwargs):
        pg_run('psql', '-X', '-q', '-v', 'ON_ERROR_STOP=1', '-h', str(db), '-p', '55432',
               '-d', 'postgres', *args, **kwargs)

    def start(args, **variables):
        log = resources.enter_context((work / f'{Path(args[0]).name}-{len(variables)}.log').open('wb'))
        process = subprocess.Popen(args, env={**env, **variables}, cwd=ROOT, stdout=log, stderr=log)

        def stop():
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()

        resources.callback(stop)
        return process

    state, bets = work / 'state.json', work / 'bets.json'
    state.write_bytes(source['state.json'])
    state.chmod(0o600)
    bets.write_text('[]')
    accounts = {a['Account']: a for a in json.loads(source['state.json'])['agent_accounts']}
    root_id, agent_id, member_id = (int(accounts[name]['MemberId']) for name in ('zzk688', 'dxqa02', 'hyqa02'))
    day = result['day']
    bridge = secrets.token_hex(32)
    with ExitStack() as resources:
        pg_run('initdb', '-D', str(db / 'data'), '-A', 'trust', '--no-locale', '-E', 'UTF8',
               stdout=subprocess.DEVNULL)
        pg_run('pg_ctl', '-D', str(db / 'data'), '-l', str(db / 'server.log'), '-w', 'start',
               '-o', f"-c listen_addresses='' -c unix_socket_directories='{db}' -p 55432",
               stdout=subprocess.DEVNULL)
        resources.callback(pg_run, 'pg_ctl', '-D', str(db / 'data'), '-m', 'fast', 'stop',
                           stdout=subprocess.DEVNULL)
        for migration in sorted((ROOT / 'daxin-server/migrations').glob('*.sql')):
            sql(input=migration.read_bytes())
        catalog = work / 'catalog.sql'
        subprocess.run([sys.executable, str(ROOT / 'tools/import_catalog.py'), '--sql-only', str(catalog)],
                       check=True, cwd=ROOT, env=env)
        sql(input=catalog.read_bytes())
        sql(input=f"""
INSERT INTO accounts (member_id, account, member_level, parent_id)
VALUES ({root_id}, 'zzk688', 2, 0), ({agent_id}, 'dxqa02', 3, {root_id}),
       ({member_id}, 'hyqa02', 11, {agent_id});
-- A synthetic settled report row, never submitted through a betting endpoint.
INSERT INTO bets (id, member_id, game_id, period_no, bet_no, market_type_id,
                  odds, bet_money, total_money, settle_status, created_at)
VALUES ({910000 + GAME}, {member_id}, {GAME}, '{day.replace('-', '')}001',
        203401, 2034, 2, 0, 0, 1, '{day} 10:00:00+08');
""".encode('ascii'))
        binary = work / 'daxin-go'
        subprocess.run(['/usr/local/go/bin/go', 'build', '-o', str(binary), './cmd/server'],
                       check=True, cwd=ROOT / 'daxin-server',
                       env={**env, 'GOPROXY': 'off', 'GOSUMDB': 'off', 'GOTOOLCHAIN': 'local'})
        start(['redis-server', '--bind', '127.0.0.1', '--port', '19552',
               '--save', '', '--appendonly', 'no', '--dir', str(work)])
        go = start([str(binary)], DAXIN_ENV='dev', DAXIN_DRAW_SOURCE='local',
                   DAXIN_PORT='19551', DAXIN_REDIS_ADDR='127.0.0.1:19552',
                   DAXIN_DATABASE_URL=f'host={db} port=55432 user={owner} dbname=postgres sslmode=disable',
                   DAXIN_SESSION_BRIDGE_SECRET=bridge, DAXIN_BRIDGE_STATE_FILE=str(state))
        result['go_ready'] = json.loads(ready('http://127.0.0.1:19551/readyz', go))
        assert result['go_ready']['postgres'] and result['go_ready']['redis']
        sim = start([sys.executable, str(ROOT / 'daxin-agent/server.py')], PORT='19553',
                    DAXIN_STATE_FILE=str(state), DAXIN_BETS_FILE=str(bets),
                    DAXIN_STATE_ISOLATION_DIR=str(work), DAXIN_ISOLATE_STATE='1',
                    DAXIN_GO_CONTROL_SYNC='0', DAXIN_GO_ODDS_SYNC='0', DAXIN_SESSION_BRIDGE_SECRET=bridge)
        ready('http://127.0.0.1:19553/', sim)
        config = work / 'nginx.conf'
        config.write_text(r"""
pid nginx.pid;
error_log stderr;
daemon off;
events {}
http {
    access_log off;
    server {
        listen 127.0.0.1:19554;
        proxy_set_header Host $http_host;
        location ~ ^/(?:\(S\([^)]+\)\)/)?Report/ {
            rewrite ^/\(S\([^)]+\)\)(/Report/.*)$ $1 break;
            add_header X-QA-Report-Source go always;
            proxy_pass http://127.0.0.1:19551;
        }
        location / { proxy_pass http://127.0.0.1:19553; }
    }
}
""")
        base = 'http://127.0.0.1:19554'
        proxy = start(['nginx', '-p', f'{work}/', '-c', str(config)])
        ready(base + '/', proxy)

        def record(response):
            path = re.sub(r'^/\(S\([^)]+\)\)', '', urlsplit(response.url).path)
            if path.startswith('/Report/'):
                result['report_http'].append({
                    'path': path, 'status': response.status,
                    'source': response.headers.get('x-qa-report-source'),
                })

        def daily_rows(data):
            return [{key: row.get(key) for key in ('ReportDay', 'ChildType', 'BetCount')}
                    for row in data['DataList']]

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(args=['--no-sandbox'])
            page = browser.new_page(viewport={'width': 1560, 'height': 950})
            page.set_default_timeout(7000)
            page.route('**/*', lambda r: r.continue_() if r.request.url.startswith(base + '/') else r.abort())
            page.on('response', record)
            login(page, base, 'zzkk688888')
            result['bridge_cookie_present'] = any(c['name'] == 'daxin_go_session' for c in page.context.cookies())
            assert result['bridge_cookie_present']
            daily_responses = []
            page.on('response', lambda r: daily_responses.append(r)
                    if urlsplit(r.url).path.endswith('/Report/GetReportMemberSummary') else None)
            try:
                result['clicks']['passed'] = verify_hierarchy(page, day, agent_id, member_id, out, result['clicks'])
            except (AssertionError, PlaywrightTimeout) as exc:
                result['clicks'].update(passed=False, error=str(exc).split('\n', 1)[0])
                page.screenshot(path=str(out / 'blocked.png'))
                if daily_responses and 'detail' not in result['clicks']:
                    panel = page.locator('#report tbody')
                    data = daily_responses[-1].json()['Data']
                    archive = json.loads((ARCHIVE / 'member-summary.json').read_text())['resp']['Data']
                    result['member_summary_comparison'] = {
                        'go_rows': daily_rows(data),
                        'archive_rows': daily_rows(archive),
                        'rendered_date_rows': panel.get_by_text(day, exact=True).count(),
                        'rendered_detail_links': panel.locator('a.fn-view-report').count(),
                    }
            browser.close()


def main():
    if {name for _, name in socket.if_nameindex()} != {'lo'}:
        raise SystemExit("Run with: unshare --net sh -c 'ip link set lo up && python3 tools/verify_agent_report_go_1336.py'")
    paths = ('daxin-server', 'daxin-agent', 'shared', 'tools/verify_agent_report_native_1336.py')
    subprocess.run(['git', 'diff', '--quiet', 'HEAD', '--', *paths], cwd=ROOT, check=True)
    source = {name: (GROUP2 / name).read_bytes() for name in ('state.json', 'bets.json')}
    OUT.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix='run-', dir=OUT))
    result = {'source': 'Go + private PostgreSQL through loopback proxy',
              'revision': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
              'game': GAME, 'day': (date.today() - timedelta(days=1)).isoformat(),
              'clicks': {}, 'report_http': []}
    try:
        with tempfile.TemporaryDirectory(prefix='daxin-riz1336-go-') as directory:
            run(Path(directory), out, source, result)
    finally:
        result['group2_source_unchanged'] = all((GROUP2 / name).read_bytes() == data for name, data in source.items())
        result['passed'] = (result['group2_source_unchanged'] and result['clicks'].get('passed') is True
                            and bool(result['report_http'])
                            and all(r['source'] == 'go' and r['status'] == 200 for r in result['report_http']))
        path = out / 'result.json'
        path.write_text(json.dumps(result, indent=2) + '\n')
        print(path)
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
