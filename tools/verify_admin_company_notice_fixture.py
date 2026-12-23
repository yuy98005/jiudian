#!/usr/bin/env python3
"""RIZ-1287: native admin sim notice fixtures in a loopback-only network namespace."""

import argparse
from contextlib import contextmanager
from datetime import date, timedelta
import json
from pathlib import Path
import re
import select
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from traceback import extract_tb
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

from verify_admin_2001_interactions import ROOT, VIEWPORT, login, norm_path
from verify_admin_2001_stat_result_oddslog import select_date


NOTICE = '/Notice/GetNoticeList'
LOG = '/SystemLog/GetNoticeLogs'
LOGIN_POSTS = ('/App/TestSpeed', '/Member/DoLogin', '/Member/GetLoginNonce')
CHILD = r"""
from http.cookies import CookieError, SimpleCookie
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
import re
import secrets
import server

sim = server.sim
state_path = Path(sim.STATE_FILE)
st = sim.state_snapshot()
roles = st.get('fixture_roles')
accounts = list(roles) if roles else [st['fixture_account']]
by_id = {9101287 + i: account for i, account in enumerate(accounts)}
sessions = {}
st['operator_seed_version'] = sim._OPERATOR_SEED_VERSION
st['operators'] = [{'MemberId': mid, 'Account': account,
                    'PasswordHash': sim._hash_local_password('x')} for mid, account in by_id.items()]
sim._save_json(str(state_path), st)

class ReadOnlyFixture(server.Handler):
    def fixture_account(self):
        try:
            cookie = SimpleCookie(self.headers.get('Cookie', '')).get('riz1287_session')
        except CookieError:
            return None
        return sessions.get(cookie.value) if cookie else None

    def mock_api(self, path, query, body):
        if roles and path == '/Member/DoLogin':
            raw = body.decode('utf-8')
            reply = sim.handle(path, query, parse_qs(raw), raw, end='admin')
            account = by_id.get(int(reply.pop('_local_memberid', 0)))
            if reply.pop('_local_operator', False) and account and reply.get('Status') == 1:
                token = secrets.token_urlsafe(32)
                sessions[token] = account
                self.fixture_cookie = f'riz1287_session={token}; Path=/; HttpOnly; SameSite=Strict'
            self.send_json(reply)
            return
        if roles and path in ('/Notice/GetNoticeList', '/Notice/GetNoticeData',
                              '/Notice/GetCompanies', '/SystemLog/GetNoticeLogs'):
            if roles.get(self.fixture_account()) != 'company':
                self.send_json({'Status': 2, 'Data': '\u5bf9\u4e0d\u8d77\uff0c\u60a8\u6ca1\u6709\u64cd\u4f5c\u6743\u9650\u3002'})
                return
        super().mock_api(path, query, body)

    def end_headers(self):
        cookie = getattr(self, 'fixture_cookie', None)
        if cookie:
            self.send_header('Set-Cookie', cookie)
            self.fixture_cookie = None
        super().end_headers()

    def send_html(self, rel):
        if not roles or rel != '_pages/index.html':
            return super().send_html(rel)
        account = self.fixture_account()
        if account not in roles:
            self.send_response(302)
            self.send_header('Location', '/Member/Login')
            self.end_headers()
            return
        company = roles[account] == 'company'
        html = (Path(server.ROOT) / rel).read_text(encoding='utf-8')
        html = re.sub(r'(?m)^(\s*Account:\s*)"[^"]*"', lambda m: m[1] + json.dumps(account), html, count=1)
        html = html.replace('NotifyUpdate: true', 'NotifyUpdate: false', 1)
        if not company:
            html = html.replace('NotifyView: true', 'NotifyView: false', 1)
            html = re.sub(r'<a href="#!notice">[^<]*</a>', '', html, count=1)
            html = re.sub(r'<span class="item" name="[^"]*">\s*<a href="#!log">[^<]*</a>\s*</span>',
                          '', html, count=1)
        data = html.encode('utf-8')
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(data)

    def route(self, method):
        path = re.sub(r'^/\(S\([^)]*\)\)', '', urlsplit(self.path).path).rstrip('/')
        api_path = path.removeprefix('/g') if path.startswith('/g/') else path
        allowed_posts = ('/App/TestSpeed', '/Member/DoLogin', '/Member/GetLoginNonce')
        if ((method == 'POST' and api_path not in allowed_posts)
                or (method == 'GET' and server.is_api(path)
                    and api_path != '/Member/DoLogin'
                    and not api_path.rsplit('/', 1)[-1].startswith('Get'))):
            self.send_error(405)
            return
        super().route(method)

    def send_error(self, code, message=None, explain=None):
        # Do not use the product handler's global 404 logfile.
        server.SimpleHTTPRequestHandler.send_error(self, code, message, explain)

with server.ThreadingHTTPServer(('127.0.0.1', 0), ReadOnlyFixture) as http:
    print(http.server_port, flush=True)
    http.serve_forever()
"""


def fixture_state(profile, populated, other):
    enabled = profile == 'company'
    logs = [
        {'Id': i, 'CreatedTime': f'{day} 10:00:00', 'CreatedAccount': f'fixture-log-{i:02d}',
         'Operation': 'Synthetic update', 'UpdateItem': 'Synthetic notice',
         'BeforeValue': 'A', 'AfterValue': 'B'}
        for i, day in [(i, populated) for i in range(1, 32)] + [(32, other)]
    ]
    notices = [
        {'NoticeId': 910000 + i, 'CreatedTime': f'{populated} 09:00:00',
         'NoticeContent': f'fixture-notice-{i:02d}', 'ShowOrder': 0, 'IsUsed': True}
        for i in range(1, 32)
    ]
    return {'fixture_account': f'qa1287-{profile}', 'credit_reset_day': date.today().strftime('%Y%m%d'),
            'agent_notices': notices, 'system_notice_logs': logs,
            'agent_notice_write_enabled': enabled, 'agent_system_notice_log_view_enabled': enabled}


@contextmanager
def server_for(state):
    with TemporaryDirectory(prefix='riz1287-') as tmp:
        state_file = Path(tmp) / 'state.json'
        bets_file = Path(tmp) / 'bets.json'
        state_file.write_text(json.dumps(state), encoding='utf-8')
        bets_file.write_text('[]', encoding='utf-8')
        env = {'DAXIN_STATE_FILE': str(state_file), 'DAXIN_BETS_FILE': str(bets_file),
               'DAXIN_STATE_ISOLATED': '1', 'DAXIN_DRAW_SOURCE': 'sim'}
        with subprocess.Popen([sys.executable, '-c', CHILD], cwd=ROOT / 'daxin-frontend',
                              env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              text=True) as child:
            try:
                if not select.select([child.stdout], [], [], 10)[0]:
                    raise RuntimeError('Fixture server did not start')
                port = int(child.stdout.readline())
                yield f'http://127.0.0.1:{port}', state_file
            finally:
                if child.poll() is None:
                    child.terminate()
                    child.wait(timeout=5)


def click_read(page, control, endpoint, steps):
    with page.expect_response(lambda r: norm_path(r.url).rstrip('/') == endpoint
                              and r.request.method == 'GET') as pending:
        control.click()
    response = pending.value
    payload = response.json()
    data = payload['Data'] if payload['Status'] == 1 else {}
    query = parse_qs(urlsplit(response.url).query)
    step = {'endpoint': endpoint, 'http': response.status, 'status': payload['Status'],
            'date': query.get('Date', []), 'request_page': query.get('pageindex', []),
            'page': data.get('PageIndex'), 'total': data.get('RecordCount'),
            'rows': len(data.get('Details', []))}
    steps.append(step)
    assert response.ok
    return step


def menu_link(page, route):
    if route == 'notice':
        page.locator('#nav span.item').filter(has=page.locator('a[href="#!notice"]')).hover()
    return page.locator(f'#nav a[href="#!{route}"]').first


def check_company(page, out, dates, steps):
    populated, other, empty = dates
    notice = page.locator('#main #notice[use="Notice/list"]')
    first = click_read(page, menu_link(page, 'notice'), NOTICE, steps)
    assert (first['status'], first['page'], first['rows'], first['total']) == (1, 1, 30, 31)
    expect(notice.locator('#tbody tr')).to_have_count(30)
    expect(notice.locator('#tbody tr').first).to_contain_text('fixture-notice-31')
    second = click_read(page, notice.locator('.btn-next'), NOTICE, steps)
    assert (second['status'], second['page'], second['rows'], second['total']) == (1, 2, 1, 31)
    expect(notice.locator('#tbody tr')).to_have_count(1)
    expect(notice.locator('#tbody tr').first).to_contain_text('fixture-notice-01')
    notice.locator('table').screenshot(path=out / 'notice-page-2.png')

    module = page.locator('#main #notice[use="SystemLog/log"]')
    field = '#main #notice[use="SystemLog/log"] input[name="Date"]'
    submit = module.locator('input[type=submit]')
    rows = module.locator('#tbody tr')
    first = click_read(page, menu_link(page, 'log'), LOG, steps)
    assert (first['date'], first['status'], first['total'], first['rows']) == ([], 1, 32, 30)
    expect(rows.first).to_contain_text('fixture-log-31')
    expect(page.locator(field)).to_have_value(re.compile(r'^\d{4}-\d{2}-\d{2}$'))

    select_date(page, field, other)
    # A draft date must not silently narrow the initial, unfiltered list.
    pending = click_read(page, module.locator('.btn-next'), LOG, steps)
    assert (pending['date'], pending['page'], pending['total'], pending['rows']) == ([], 2, 32, 2)
    expect(rows).to_have_count(2)
    expect(page.locator(field)).to_have_value(other)
    row = click_read(page, submit, LOG, steps)
    assert (row['date'], row['total'], row['rows']) == ([other], 1, 1)
    expect(rows.first).to_contain_text('fixture-log-32')

    select_date(page, field, populated)
    for control, index, count in ((submit, 1, 30), (module.locator('.btn-next'), 2, 1),
                                  (module.locator('.btn-prev'), 1, 30),
                                  (module.locator('.btn-next'), 2, 1)):
        row = click_read(page, control, LOG, steps)
        assert (row['date'], row['request_page'], row['status'], row['page'],
                row['rows'], row['total']) == ([populated], [str(index)], 1, index, count, 31)
        expect(rows).to_have_count(count)
        expect(rows.first).to_contain_text(f'fixture-log-{31 if index == 1 else 1:02d}')
    module.locator('table').nth(1).screenshot(path=out / 'log-page-2.png')

    select_date(page, field, empty)
    pending = click_read(page, module.locator('.btn-prev'), LOG, steps)
    assert (pending['date'], pending['page'], pending['total']) == ([populated], 1, 31)
    expect(rows.first).to_contain_text('fixture-log-31')
    pending = click_read(page, module.locator('.btn-next'), LOG, steps)
    assert (pending['date'], pending['page'], pending['rows']) == ([populated], 2, 1)
    expect(rows.first).to_contain_text('fixture-log-01')
    expect(page.locator(field)).to_have_value(empty)
    row = click_read(page, submit, LOG, steps)
    assert (row['date'], row['request_page'], row['status'], row['page'],
            row['rows'], row['total']) == ([empty], ['1'], 1, 1, 0, 0)
    expect(rows).to_have_text(['\u6682\u65e0\u6570\u636e'])
    expect(module.locator('.pageindex')).not_to_have_text('2')
    module.locator('table').nth(1).screenshot(path=out / 'log-empty-after-page-2.png')


def check_restricted(page, out, steps):
    for route, endpoint, name in (('notice', NOTICE, 'notice'), ('log', LOG, 'log')):
        row = click_read(page, menu_link(page, route), endpoint, steps)
        assert row['status'] == 2
        alert = page.locator('.layui-layer:visible').filter(has_text='\u6ca1\u6709\u64cd\u4f5c\u6743\u9650')
        expect(alert.last).to_be_visible()
        alert.last.screenshot(path=out / f'restricted-{name}.png')
        row['permission_alert_visible'] = True
        alert.last.locator('.layui-layer-btn0').click()
        expect(alert).to_have_count(0)


@contextmanager
def fixture_page(browser, base, result):
    with browser.new_context(viewport=VIEWPORT, service_workers='block') as context:
        def guard(route):
            request = route.request
            if urlsplit(request.url).netloc != urlsplit(base).netloc:
                route.abort()
            elif request.method not in ('GET', 'HEAD') and not (
                    request.method == 'POST' and norm_path(request.url).rstrip('/') in LOGIN_POSTS):
                result['blocked_business_posts'].append(norm_path(request.url))
                route.abort()
            else:
                route.continue_()

        context.route('**/*', guard)
        page = context.new_page()
        page.set_default_timeout(10000)
        page.on('pageerror', lambda _: result.update(page_errors=result['page_errors'] + 1))
        yield page


def profile_result(profile):
    return {'profile': profile, 'reads': [], 'blocked_business_posts': [], 'page_errors': 0}


def record_error(result, exc):
    result['error'] = type(exc).__name__
    result['failed_at'] = [f'{frame.name}:{frame.lineno}' for frame in extract_tb(exc.__traceback__)
                           if frame.filename == __file__]


def fixture_unchanged(state_file, state):
    after = json.loads(state_file.read_text(encoding='utf-8'))
    return all(after[k] == state[k] for k in ('agent_notices', 'system_notice_logs',
               'agent_notice_write_enabled', 'agent_system_notice_log_view_enabled', 'fixture_roles')
               if k in state)


def run_profile(browser, profile, out, dates):
    state = fixture_state(profile, *dates[:2])
    result = profile_result(profile)
    with server_for(state) as (base, state_file), fixture_page(browser, base, result) as page:
        try:
            result['native_login'] = login(page, base, allow_fallback=False,
                                          account=state['fixture_account'])['authentication_status']
            assert result['native_login'] == 'dologin-reached-shell'
            if profile == 'company':
                check_company(page, out, dates, result['reads'])
            else:
                check_restricted(page, out, result['reads'])
        except Exception as exc:
            record_error(result, exc)
        result['fixture_business_data_unchanged'] = fixture_unchanged(state_file, state)
    result['passed'] = (not result['blocked_business_posts'] and not result['page_errors']
                        and result['fixture_business_data_unchanged'] and 'error' not in result)
    return result


def check_denied(request, base):
    reads = []
    for endpoint in (NOTICE, LOG):
        response = request.get(base + endpoint)
        payload = response.json()
        assert response.ok and payload['Status'] == 2 and isinstance(payload['Data'], str)
        reads.append({'endpoint': endpoint, 'http': response.status, 'status': payload['Status']})
    return reads


def run_same_instance(browser, out, dates):
    state = fixture_state('company', *dates[:2])
    state['fixture_roles'] = {'qa1287-company': 'company', 'qa1287-restricted': 'restricted'}
    company = profile_result('company')
    restricted = profile_result('restricted')
    result = {'profiles': [company, restricted], 'one_instance': True}
    with server_for(state) as (base, state_file), fixture_page(browser, base, company) as cp, \
            fixture_page(browser, base, restricted) as rp:
        try:
            result['anonymous_reads'] = check_denied(rp.request, base)
            for page, role in ((cp, company), (rp, restricted)):
                profile = role['profile']
                account = f'qa1287-{profile}'
                role['native_login'] = login(page, base, allow_fallback=False,
                                              account=account)['authentication_status']
                assert role['native_login'] == 'dologin-reached-shell'
                assert page.evaluate('Global.Account') == account
                assert page.evaluate('Global.Privileges.NotifyView') == (profile == 'company')
                for route in ('notice', 'log'):
                    control = page.locator(f'#nav a[href="#!{route}"]')
                    if profile == 'company':
                        expect(menu_link(page, route)).to_be_visible()
                    else:
                        expect(control).to_have_count(0)
                expect(page.locator('#nav a[href="#!subcompany"]')).to_have_count(1)
                expect(page.locator('#nav a[href="#!operator"]')).to_be_visible()
                role['menu_visibility_passed'] = True
                page.locator('#nav').screenshot(path=out / f'{profile}-menu.png')

            restricted['reads'] = check_denied(rp.request, base)
            check_company(cp, out, dates, company['reads'])
            expect(cp.locator('#nav a[href="#!log"]')).to_be_visible()
            rp.reload(wait_until='domcontentloaded')
            expect(rp.locator('#nav a[href="#!operator"]')).to_be_visible()
            expect(rp.locator('#nav a[href="#!notice"], #nav a[href="#!log"]')).to_have_count(0)
            restricted['after_company_reads'] = check_denied(rp.request, base)
            result['fixture_business_data_unchanged'] = fixture_unchanged(state_file, state)
        except Exception as exc:
            record_error(result, exc)
    result['passed'] = ('error' not in result and result['fixture_business_data_unchanged']
                        and all(not p['blocked_business_posts'] and not p['page_errors']
                                for p in result['profiles']))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, help='New evidence directory')
    parser.add_argument('--same-instance', action='store_true',
                        help='Check session-scoped menu visibility and read access on one instance')
    args = parser.parse_args()
    if {name for _, name in socket.if_nameindex()} != {'lo'}:
        parser.error("run under unshare --net with loopback brought up")
    args.output.mkdir()
    dates = tuple((date.today() - timedelta(days=i)).isoformat() for i in (1, 2, 3))
    with sync_playwright() as p, p.chromium.launch() as browser:
        if args.same_instance:
            result = run_same_instance(browser, args.output, dates)
            source = 'native isolated sim; synthetic session-scoped fixture'
        else:
            profiles = [run_profile(browser, profile, args.output, dates)
                        for profile in ('company', 'restricted')]
            result = {'profiles': profiles, 'passed': all(profile['passed'] for profile in profiles)}
            source = 'native isolated sim; synthetic instance-scoped profiles'
    passed = result['passed']
    result.update(ticket='RIZ-1287', source=source, response_replay=False,
                  dates=dict(zip(('populated', 'other', 'empty'), dates)))
    (args.output / 'result.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'passed': passed, 'output': str(args.output)}))
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(main())
