#!/usr/bin/env python3
"""Verify native return from an empty game tab against isolated Go and PostgreSQL.

Loopback-only regression: private PostgreSQL/Redis/Go plus the agent sim
shell, never shared services. Synthetic settled rows are inserted directly into
the private database; no betting endpoint is exercised.
"""
import hashlib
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
import traceback
from contextlib import ExitStack
from datetime import date
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.error import URLError
from urllib.parse import parse_qs, unquote, urlsplit
from urllib.request import urlopen

from playwright.sync_api import Error, expect, sync_playwright

from verify_agent_u05_control_profit_settings_2001 import ROOT, endpoint, login

OUT = ROOT / 'capture-evidence/local-verification/agent-report-go-empty-1336'
GAME = 2001
EMPTY_GAME = 2300
BET_NO = 203401
GAMES = '2001,2300'
FILTERS = {'gameIds': GAMES, 'settleStatus': '1', 'reportType': '0'}

SIM_LAUNCHER = """
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, sys.argv[1])
from server import Handler

# Keep HTTP error responses, but bypass the server's shared 404 log.
Handler.send_error = SimpleHTTPRequestHandler.send_error
with ThreadingHTTPServer(('127.0.0.1', int(sys.argv[2])), Handler) as server:
    server.serve_forever()
"""


def local_ports():
    with ExitStack() as sockets:
        listeners = [sockets.enter_context(socket.socket()) for _ in range(3)]
        for listener in listeners:
            listener.bind(('127.0.0.1', 0))
        return [listener.getsockname()[1] for listener in listeners]


def recent_period_day(today):
    if today.day > 9:
        return date(today.year, today.month, 9)
    year, month = today.year, today.month - 1
    if month == 0:
        year, month = year - 1, 12
    return date(year, month, 9)


def report_proxy(stack, go_port, sim_port):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def forward(self):
            report_path = re.sub(r'^/\(S\([^)]+\)\)(?=/Report/)', '', self.path)
            is_report = report_path.startswith('/Report/')
            headers = {name: value for name, value in self.headers.items()
                       if name.lower() != 'connection'}
            body = self.rfile.read(int(self.headers.get('Content-Length', '0'))) or None
            upstream = HTTPConnection('127.0.0.1', go_port if is_report else sim_port, timeout=10)
            try:
                upstream.request(self.command, report_path if is_report else self.path, body, headers)
                response = upstream.getresponse()
                payload = response.read()
                self.send_response_only(response.status)
                for name, value in response.getheaders():
                    if name.lower() not in ('connection', 'transfer-encoding', 'x-qa-report-source'):
                        self.send_header(name, value)
                if is_report:
                    self.send_header('X-QA-Report-Source', 'go')
                self.end_headers()
                if self.command != 'HEAD':
                    self.wfile.write(payload)
            finally:
                upstream.close()

        do_GET = do_HEAD = do_POST = forward

    server = stack.enter_context(ThreadingHTTPServer(('127.0.0.1', 0), Handler))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    stack.callback(thread.join)
    stack.callback(server.shutdown)
    return f'http://127.0.0.1:{server.server_port}'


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


def fixture_server(work):
    # A fresh checkout has no development key. Build a disposable, matching
    # client/server fixture without touching the checkout or shared secrets.
    shared = work / 'shared'
    shared.mkdir(mode=0o700)
    for module in (ROOT / 'shared').glob('*.py'):
        shutil.copyfile(module, shared / module.name)
    tools = work / 'tools'
    tools.mkdir()
    generator = tools / 'ensure_local_rsa_key.py'
    shutil.copyfile(ROOT / 'tools' / generator.name, generator)
    subprocess.run([sys.executable, str(generator)], check=True, stdout=subprocess.DEVNULL)
    agent = work / 'daxin-agent'
    shutil.copytree(ROOT / 'daxin-agent', agent, ignore=shutil.ignore_patterns('__pycache__'))
    script = agent / 'webroot/Scripts/app.js'
    modulus = (shared / 'local_rsa_public.hex').read_bytes().strip()
    body, count = re.subn(rb'(RSAKeyPair\([^)]*?)[0-9a-fA-F]{512}', lambda m: m[1] + modulus, script.read_bytes())
    if count != 1:
        raise ValueError('unexpected fixture public key count')
    script.write_bytes(body)
    return agent


def boot(work, password, result, stack):
    redis_port, go_port, sim_port = local_ports()
    pg = Path(subprocess.check_output(['pg_config', '--bindir'], text=True).strip())
    db = work / 'pg'
    db.mkdir(mode=0o700)
    work.chmod(0o711)
    owner = 'postgres' if os.getuid() == 0 else subprocess.check_output(['id', '-un'], text=True).strip()
    as_owner = ['runuser', '-u', owner, '--'] if os.getuid() == 0 else []
    if as_owner:
        shutil.chown(db, user=owner)
    env_path = os.environ['PATH'] + ':' + ':'.join(
        p for p in ('/usr/local/sbin', '/usr/sbin', '/sbin') if p not in os.environ['PATH'])
    env = {'PATH': env_path, 'HOME': str(Path.home()), 'NO_PROXY': '*'}

    def pg_run(tool, *args, **kwargs):
        return subprocess.run([*as_owner, str(pg / tool), *args], cwd=db, env=env, check=True, **kwargs)

    def sql(*args, **kwargs):
        pg_run('psql', '-X', '-q', '-v', 'ON_ERROR_STOP=1', '-h', str(db), '-p', '55432',
               '-d', 'postgres', *args, **kwargs)

    def start(args, **variables):
        log = stack.enter_context((work / f'{Path(args[0]).name}-{len(variables)}.log').open('wb'))
        process = subprocess.Popen(args, env={**env, **variables}, cwd=ROOT, stdout=log, stderr=log)

        def stop():
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()

        stack.callback(stop)
        return process

    state, bets = work / 'state.json', work / 'bets.json'
    root_id, agent_id, member_id = 880001, 880002, 880003
    state.write_text(json.dumps({'agent_accounts': [
        dict(MemberId=root_id, MemberLevel=2, ParentId=0, ParentLevel=1, Account='qa_report', CustomAccount='qa_report',
             MoneyType=1, ReturnWaterDone=True, OtpDone=True, CustomDone=True, AgreementDone=True,
             PasswordHash=hashlib.sha256(('daxin-local:' + password).encode()).hexdigest()),
        dict(MemberId=agent_id, MemberLevel=3, ParentId=root_id, ParentLevel=2, Account='dxqa02', MoneyType=1),
        dict(MemberId=member_id, MemberLevel=11, ParentId=agent_id, ParentLevel=3, Account='hyqa02', MoneyType=1),
    ]}))
    state.chmod(0o600)
    bets.write_text('[]')
    day = result['day']
    bridge = secrets.token_hex(32)
    pg_run('initdb', '-D', str(db / 'data'), '-A', 'trust', '--no-locale', '-E', 'UTF8',
           stdout=subprocess.DEVNULL)
    pg_run('pg_ctl', '-D', str(db / 'data'), '-l', str(db / 'server.log'), '-w', 'start',
           '-o', f"-c listen_addresses='' -c unix_socket_directories='{db}' -p 55432",
           stdout=subprocess.DEVNULL)
    stack.callback(pg_run, 'pg_ctl', '-D', str(db / 'data'), '-m', 'fast', 'stop',
                   stdout=subprocess.DEVNULL)
    # Migrations may assign ownership to the daxin role (shared-database requirement).
    sql(input=b'CREATE ROLE daxin LOGIN')
    for migration in sorted((ROOT / 'daxin-server/migrations').glob('*.sql')):
        sql(input=migration.read_bytes())
    catalog = work / 'catalog.sql'
    subprocess.run([sys.executable, str(ROOT / 'tools/import_catalog.py'), '--sql-only', str(catalog)],
                   check=True, cwd=ROOT, env=env)
    sql(input=catalog.read_bytes())
    sql(input=f"""
INSERT INTO accounts (member_id, account, member_level, parent_id)
VALUES ({root_id}, 'qa_report', 2, 0), ({agent_id}, 'dxqa02', 3, {root_id}),
       ({member_id}, 'hyqa02', 11, {agent_id});
-- Three synthetic settled rows in distinct periods of one day; game 2300 stays empty.
INSERT INTO bets (id, member_id, game_id, period_no, bet_no, market_type_id,
                  odds, bet_money, total_money, settle_status, created_at)
VALUES ({910000 + GAME}, {member_id}, {GAME}, '{day.replace('-', '')}0685',
        {BET_NO}, {BET_NO // 100}, 2, 2, 2, 1, '{day} 10:00:00+08'),
       ({910001 + GAME}, {member_id}, {GAME}, '{day.replace('-', '')}0686',
        {BET_NO}, {BET_NO // 100}, 2, 2, 2, 1, '{day} 10:01:00+08'),
       ({910002 + GAME}, {member_id}, {GAME}, '{day.replace('-', '')}0687',
        {BET_NO}, {BET_NO // 100}, 2, 2, 2, 1, '{day} 10:02:00+08');
""".encode('ascii'))
    binary = work / 'daxin-go'
    subprocess.run(['/usr/local/go/bin/go', 'build', '-o', str(binary), './cmd/server'],
                   check=True, cwd=ROOT / 'daxin-server',
                   env={**env, 'GOPROXY': 'off', 'GOSUMDB': 'off', 'GOTOOLCHAIN': 'local'})
    start(['redis-server', '--bind', '127.0.0.1', '--port', str(redis_port),
           '--save', '', '--appendonly', 'no', '--dir', str(work)])
    go = start([str(binary)], DAXIN_ENV='dev', DAXIN_DRAW_SOURCE='local',
               DAXIN_PORT=str(go_port), DAXIN_REDIS_ADDR=f'127.0.0.1:{redis_port}',
               DAXIN_DATABASE_URL=f'host={db} port=55432 user={owner} dbname=postgres sslmode=disable',
               DAXIN_SESSION_BRIDGE_SECRET=bridge, DAXIN_BRIDGE_STATE_FILE=str(state))
    result['go_ready'] = json.loads(ready(f'http://127.0.0.1:{go_port}/readyz', go))
    assert result['go_ready']['postgres'] and result['go_ready']['redis']
    sim = start([sys.executable, '-c', SIM_LAUNCHER, str(fixture_server(work)), str(sim_port)],
                DAXIN_STATE_FILE=str(state), DAXIN_BETS_FILE=str(bets),
                DAXIN_STATE_ISOLATION_DIR=str(work), DAXIN_ISOLATE_STATE='1',
                DAXIN_GO_CONTROL_SYNC='0', DAXIN_GO_ODDS_SYNC='0', DAXIN_SESSION_BRIDGE_SECRET=bridge)
    ready(f'http://127.0.0.1:{sim_port}/', sim)
    return report_proxy(stack, go_port, sim_port), agent_id, member_id


def verify(page, base, agent_id, member_id, start, day, out, result, password):
    def local_only(route):
        req = route.request
        if not req.url.startswith(base + '/'):
            route.abort()
        elif endpoint(req.url, '/Bet/DoBet') or (
            req.method not in ('GET', 'HEAD') and not any(
                endpoint(req.url, path) for path in ('/App/TestSpeed', '/Member/DoLogin')
            )
        ):
            result['blocked_write_requests'] += 1
            route.abort()
        else:
            route.continue_()

    def record(response):
        path = re.sub(r'^/\(S\([^)]+\)\)', '', urlsplit(response.url).path)
        if path.startswith('/Report/'):
            result['report_http'].append({
                'path': path, 'status': response.status,
                'source': response.headers.get('x-qa-report-source'),
            })

    page.route('**/*', local_only)
    page.on('response', record)
    login(page, base, 'qa_report', password)
    result['bridge_cookie_present'] = any(c['name'] == 'daxin_go_session' for c in page.context.cookies())
    assert result['bridge_cookie_present']
    page.locator('#nav a[href="#!report"]').click()
    report = page.locator('#report')
    expect(report.locator('#game_lottery_type2001')).to_be_visible()
    for box in report.locator('.checkbox_game:checked:not([value="2001"]):not([value="2300"])').all()[::-1]:
        box.uncheck()
    for game in GAMES.split(','):
        report.locator(f'#game_lottery_type{game}').check()
    expect(report.locator('.checkbox_game:checked')).to_have_count(2)
    report.locator('input[name=startDate]').fill(start)
    report.locator('input[name=endDate]').fill(day)
    report.locator('input[name=endDate]').press('Tab')

    display_day = '-'.join(str(int(part)) for part in day.split('-'))
    min_period = int(day.replace('-', '') + '0685')

    def click(name, path, control, *, date_start=start, date_end=day, parent=None, child_type=None):
        path = '/Report/' + path
        row = {'step': name, 'endpoint': path}
        result['steps'].append(row)
        with page.expect_request_finished(
            lambda request: request.method == 'GET' and endpoint(request.url, path)
        ) as wait:
            control.click()
        request = wait.value
        response = request.response()
        query = {key: values[0] for key, values in parse_qs(urlsplit(request.url).query).items()}
        body = response.json()
        data = body.get('Data') or {}
        filters = {key: query.get(key) for key in FILTERS}
        row.update(http=response.status, status=body.get('Status'), request_finished=True,
                   filters=filters, dates=[query.get('startDate') or query.get('start'),
                                           query.get('endDate') or query.get('end')],
                   parent=query.get('parentid'), child_type=query.get('childtype'),
                   game_tab=query.get('gameId'), record_count=data.get('RecordCount'))
        assert row['http'] == 200 and row['status'] == 1
        assert filters == FILTERS and row['dates'] == [date_start, date_end]
        if parent is not None:
            assert row['parent'] == parent and row['child_type'] == child_type
        return data, row

    def row_link(parent, child_type):
        return report.locator(
            f'tbody a.fn-view-report[param*=\'"parentid":{parent},\'][param*=\'"childtype":{child_type},\']')

    click('open-summary', 'GetReportSummary', report.locator('input[type=submit]'))
    click('open-agent', 'GetReportSummary', row_link(agent_id, 1).first, parent=str(agent_id), child_type='1')
    click('open-members', 'GetReportSummary', row_link(agent_id, 2).first, parent=str(agent_id), child_type='2')
    daily, before = click('open-member-daily', 'GetReportMemberSummary', row_link(member_id, 6).first,
                          parent=str(member_id), child_type='6')
    day_rows = [row for row in daily['DataList'] if row.get('ChildType') == 5]
    assert len(day_rows) == 1 and daily['RecordCount'] == 1
    assert (day_rows[0]['ReportDay'], day_rows[0]['PeriodNo'], day_rows[0]['BetCount'], day_rows[0]['BetMoney']) == (
        display_day, min_period, 3, 6)
    day_link = report.locator('tbody a.fn-view-report').get_by_text(display_day, exact=True)
    detail_data, _ = click('open-day-detail', 'GetReportBetDetail', day_link,
                           date_start=display_day, date_end=display_day,
                           parent=str(member_id), child_type='5')
    detail = page.locator('#report_detail')
    expect(detail.locator('#tbody')).to_contain_text(str(910000 + GAME))
    detail_ids = [row['BetId'] for row in detail_data['DataList'] if row.get('BetId')]
    assert len(detail_ids) == detail_data['RecordCount'] == 3
    assert detail_ids == [910002 + GAME, 910001 + GAME, 910000 + GAME]
    page.screenshot(path=str(out / 'detail-nonempty.png'))

    data, empty = click('select-empty-game', 'GetReportBetDetail',
                        detail.locator(f'#game_list .item[id="{EMPTY_GAME}"]'),
                        date_start=display_day, date_end=display_day,
                        parent=str(member_id), child_type='5')
    expect(detail.locator('#tbody').get_by_text('暂无数据', exact=True)).to_be_visible()
    expect(detail.locator('#game_list .item.active')).to_have_attribute('id', str(EMPTY_GAME))
    page.screenshot(path=str(out / 'detail-empty.png'))
    empty['empty_message_visible'] = True
    empty['body_row_count'] = len(data['DataList'])
    assert empty['record_count'] == empty['body_row_count'] == 0
    assert empty['game_tab'] == str(EMPTY_GAME) and data['CurrentGameId'] == EMPTY_GAME
    link = [n for n in data['PathInfo']['NodeList'] if n['IsLink']][-1]
    empty['last_link'] = {'level': link['NodeLevel'], 'child_type': link['ChildType']}
    assert str(link['NodeId']) == str(member_id) and empty['last_link'] == {'level': 11, 'child_type': 6}

    _, back = click('return-to-member-daily', 'GetReportMemberSummary', detail.locator('.fn-path-back'),
                    date_start=display_day, date_end=display_day,
                    parent=str(member_id), child_type='6')
    expect(report.locator('tbody a.fn-view-report').get_by_text(display_day, exact=True)).to_be_visible()
    expect(report.locator('.mb10').first).to_contain_text(display_day)
    page.screenshot(path=str(out / 'back-to-member-daily.png'))
    expect(detail).to_have_count(0)
    route, _, query = unquote(page.evaluate('location.hash')).partition('?')
    params = {key: values[0] for key, values in parse_qs(query).items()}
    back['route'] = route
    back['view_filters'] = {key: params.get(key) for key in FILTERS}
    back['view_dates'] = [params.get('startDate'), params.get('endDate')]
    assert route == '#!report.member_summary' and params.get('parentid') == str(member_id)

    def normalize_day(value):
        return '-'.join(str(int(part)) for part in str(value or '').split('-'))

    assert back['view_filters'] == before['filters']
    assert [normalize_day(value) for value in back['view_dates']] == [
        normalize_day(value) for value in before['dates']]
    assert not back['game_tab'] and not params.get('gameId')
    assert back['record_count'] == before['record_count'] == 1
    assert not result['blocked_write_requests']
    assert result['report_http'] and all(
        row['source'] == 'go' and row['status'] == 200 for row in result['report_http'])


def main():
    if {name for _, name in socket.if_nameindex()} != {'lo'}:
        raise SystemExit('loopback-only network namespace required')
    paths = ('daxin-server', 'daxin-agent', 'shared')
    subprocess.run(['git', 'diff', '--quiet', 'HEAD', '--', *paths], cwd=ROOT, check=True)
    password = secrets.token_hex(8)
    OUT.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix='run-', dir=OUT))
    day = recent_period_day(date.today())
    start = day.isoformat()
    result = {'source': 'Go empty detail + private PostgreSQL through loopback proxy',
              'login_fixture': 'ephemeral RSA pair in temporary sim + shell, not a bundled-key test',
              'revision': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
              'day': day.isoformat(), 'start': start, 'steps': [], 'report_http': [],
              'blocked_write_requests': 0, 'passed': False}
    try:
        # The private postgres user cannot traverse the owner's 0700 TMPDIR.
        with tempfile.TemporaryDirectory(prefix='daxin-riz1336-go-empty-', dir='/tmp') as tmp:
            with ExitStack() as stack:
                base, agent_id, member_id = boot(Path(tmp), password, result, stack)
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(args=['--no-sandbox'])
                    page = browser.new_page(viewport={'width': 1560, 'height': 950}, service_workers='block')
                    page.set_default_timeout(7000)
                    try:
                        verify(page, base, agent_id, member_id, start, day.isoformat(), out, result, password)
                        result['passed'] = True
                    except (AssertionError, Error, KeyError, IndexError) as exc:
                        result['error_type'] = type(exc).__name__
                        result['error'] = str(exc).split('\n', 1)[0]
                        result['failed_line'] = traceback.extract_tb(exc.__traceback__)[-1].lineno
                        try:
                            page.screenshot(path=str(out / 'blocked.png'))
                        except Error:
                            pass
                    finally:
                        browser.close()
        result['fixture'] = 'synthetic-only'
    except Exception as exc:
        result['error_type'] = type(exc).__name__
        result['error'] = str(exc).split('\n', 1)[0]
    path = out / 'result.json'
    path.write_text(json.dumps(result, indent=2) + '\n')
    print(path)
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
