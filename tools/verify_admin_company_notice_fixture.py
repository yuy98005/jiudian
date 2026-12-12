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
import json
from pathlib import Path
from urllib.parse import urlsplit
import re
import server

sim = server.sim
state_path = Path(sim.STATE_FILE)
st = sim.state_snapshot()
account = st['fixture_account']
st['operator_seed_version'] = sim._OPERATOR_SEED_VERSION
st['operators'] = [{'MemberId': 9101287, 'Account': account,
                    'PasswordHash': sim._hash_local_password('x')}]
sim._save_json(str(state_path), st)

class ReadOnlyFixture(server.Handler):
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


def run_profile(browser, profile, out, dates):
    state = fixture_state(profile, *dates[:2])
    result = {'profile': profile, 'reads': [], 'blocked_business_posts': [], 'page_errors': 0}
    with server_for(state) as (base, state_file), browser.new_context(
            viewport=VIEWPORT, service_workers='block') as context:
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
        try:
            result['native_login'] = login(page, base, allow_fallback=False,
                                          account=state['fixture_account'])['authentication_status']
            assert result['native_login'] == 'dologin-reached-shell'
            if profile == 'company':
                check_company(page, out, dates, result['reads'])
            else:
                check_restricted(page, out, result['reads'])
        except Exception as exc:
            result['error'] = type(exc).__name__
            result['failed_at'] = [f'{frame.name}:{frame.lineno}' for frame in extract_tb(exc.__traceback__)
                                   if frame.filename == __file__]
        after = json.loads(state_file.read_text(encoding='utf-8'))
        result['fixture_business_data_unchanged'] = all(after[k] == state[k] for k in (
            'agent_notices', 'system_notice_logs', 'agent_notice_write_enabled',
            'agent_system_notice_log_view_enabled'))
    result['passed'] = (not result['blocked_business_posts'] and not result['page_errors']
                        and result['fixture_business_data_unchanged'] and 'error' not in result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, help='New evidence directory')
    args = parser.parse_args()
    if {name for _, name in socket.if_nameindex()} != {'lo'}:
        parser.error("run under unshare --net with loopback brought up")
    args.output.mkdir()
    dates = tuple((date.today() - timedelta(days=i)).isoformat() for i in (1, 2, 3))
    with sync_playwright() as p, p.chromium.launch() as browser:
        profiles = [run_profile(browser, profile, args.output, dates)
                    for profile in ('company', 'restricted')]
    passed = all(profile['passed'] for profile in profiles)
    result = {'ticket': 'RIZ-1287', 'source': 'native isolated sim; synthetic instance-scoped profiles',
              'response_replay': False, 'dates': dict(zip(('populated', 'other', 'empty'), dates)),
              'profiles': profiles, 'passed': passed}
    (args.output / 'result.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'passed': passed, 'output': str(args.output)}))
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(main())
