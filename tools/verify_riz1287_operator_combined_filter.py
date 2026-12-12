#!/usr/bin/env python3
"""Check the nonempty operator keyword/status intersection in a private sim."""

import argparse
from datetime import date
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import select
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import traceback
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
BASE = 'facdbe1f82a84a4f7be940f33e53c1b374ac9999'
ENDPOINT = '/Operator/GetOperatorList'
KEYWORD = 'fixture-match'
VIEWPORT = {'width': 1650, 'height': 980}
# Each status contains both a keyword hit and an exclusion control.
SEED = [('fixture-match-a', False), ('fixture-match-b', True),
        ('fixture-other-a', False), ('fixture-other-b', True)]
CHILD = r"""
from pathlib import Path
import json
import re
from urllib.parse import urlsplit
import server

assert server.sim is not None and server.sim.STATE_ISOLATED
state_file = Path(server.sim.STATE_FILE)
state = json.loads(state_file.read_text())
state['operator_seed_version'] = server.sim._OPERATOR_SEED_VERSION
state_file.write_text(json.dumps(state))

class ReadOnly(server.Handler):
    def route(self, method):
        path = re.sub(r'^/\(S\([^)]*\)\)', '', urlsplit(self.path).path).rstrip('/')
        api = path.removeprefix('/g') if path.startswith('/g/') else path
        if method != 'GET' or (server.is_api(path) and not api.rsplit('/', 1)[-1].startswith('Get')):
            self.send_error(405)
            return
        super().route(method)

    def send_error(self, code, message=None, explain=None):
        # Bypass the product's shared 404 log.
        server.SimpleHTTPRequestHandler.send_error(self, code, message, explain)

with server.ThreadingHTTPServer(('127.0.0.1', 0), ReadOnly) as http:
    print(http.server_port, flush=True)
    http.serve_forever()
"""


def is_operator_read(response):
    path = re.sub(r'^/\(S\([^)]*\)\)', '', urlsplit(response.url).path)
    return path.rstrip('/') == ENDPOINT and response.request.method == 'GET'


def verify_browser(origin, output, result):
    def guard(route):
        url = urlsplit(route.request.url)
        if f'{url.scheme}://{url.netloc}' != origin:
            result['external_blocked'] += 1
        elif route.request.method != 'GET':
            result['writes_blocked'] += 1
        else:
            route.continue_()
            return
        route.abort()

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        result['chromium'] = browser.version
        context = browser.new_context(viewport=VIEWPORT, service_workers='block')
        context.route('**/*', guard)
        page = context.new_page()
        page.set_default_timeout(8000)
        page.on('pageerror', lambda _: result.__setitem__('page_errors', result['page_errors'] + 1))
        page.on('response', lambda r: result.__setitem__(
            'server_denied', result['server_denied'] + int(r.status == 405)))
        try:
            # This local shell does not require login; this is not an auth test.
            page.goto(origin + '/App/Index', wait_until='domcontentloaded')
            with page.expect_response(is_operator_read):
                page.locator('#nav a[href="#!operator"]').click()
            module = page.locator('#main #operator')
            expect(module.locator('#pager')).not_to_be_empty()
            keyword = module.locator('input[name=keyword]')
            keyword.fill(KEYWORD)
            for status, expected in [('2', [SEED[1]]), ('0', SEED[:2]), ('1', [SEED[0]])]:
                radio = module.locator(f'input[name=status][value="{status}"]')
                radio.check()
                with page.expect_response(is_operator_read) as pending:
                    module.locator('input[type=submit]').click()
                response = pending.value
                query = parse_qs(urlsplit(response.url).query, keep_blank_values=True)
                step = {'requested_status': query.get('status'), 'request_page': query.get('pageindex'),
                        'keyword_preserved': query.get('keyword') == [KEYWORD], 'http': response.status}
                result['steps'].append(step)
                payload = response.json()
                step['api_status'] = payload['Status']
                assert response.ok and payload['Status'] == 1
                assert step['requested_status'] == [status] and step['request_page'] == ['1']
                assert step['keyword_preserved']
                data = payload['Data']
                step.update(page=data['PageIndex'], count=data['RecordCount'], pages=data['PageCount'])
                assert (step['page'], step['count'], step['pages']) == (1, len(expected), 1)
                assert [(r['Account'], r['IsDisabled']) for r in data['Data']] == expected
                step['api_rows'] = expected

                rows = module.locator('#tbody tr')
                expect(rows.locator('td:nth-child(2)')).to_have_text([name for name, _ in expected])
                expect(rows.locator('td:nth-child(5)')).to_have_text([
                    '\u505c\u7528' if disabled else '\u542f\u7528' for _, disabled in expected])
                expect(keyword).to_have_value(KEYWORD)
                expect(radio).to_be_checked()
                step['visible_rows_match'] = True
                shot = output / f'status-{status}.png'
                module.locator('table').nth(1).screenshot(path=str(shot))
                step['screenshot'] = shot.name
                step['screenshot_sha256'] = sha256(shot.read_bytes()).hexdigest()
        finally:
            context.close()
            browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    out = parser.parse_args().output.resolve()
    if {name for _, name in socket.if_nameindex()} != {'lo'}:
        parser.error('run in a private network namespace with only loopback enabled')
    result = {'issue': 'RIZ-1287', 'base': BASE, 'passed': False, 'viewport': VIEWPORT,
              'network': 'loopback-only', 'fixture': 'synthetic native sim; no login',
              'driver_sha256': sha256(Path(__file__).read_bytes()).hexdigest(), 'steps': [],
              'page_errors': 0, 'external_blocked': 0, 'writes_blocked': 0, 'server_denied': 0}
    out.mkdir()
    try:
        with TemporaryDirectory(prefix='riz1287-filter-') as tmp:
            root = Path(tmp)
            with subprocess.Popen(['git', 'archive', BASE, 'daxin-frontend', 'shared'],
                                  cwd=ROOT, stdout=subprocess.PIPE) as archive:
                subprocess.run(['tar', '-xf', '-', '-C', tmp], stdin=archive.stdout, check=True)
                if archive.wait():
                    raise RuntimeError('baseline export failed')
            state, bets = root / 'state.json', root / 'bets.json'
            state.write_text(json.dumps({
                'credit_reset_day': date.today().strftime('%Y%m%d'),
                'operators': [{'MemberId': 9128700 + i, 'Account': name, 'OperatorName': 'Synthetic',
                               'GroupName': 'Fixture', 'IsDisabled': disabled}
                              for i, (name, disabled) in enumerate(SEED)]
            }))
            bets.write_text('[]')
            env = {'DAXIN_STATE_FILE': str(state), 'DAXIN_BETS_FILE': str(bets),
                   'DAXIN_STATE_ISOLATED': '1', 'DAXIN_DRAW_SOURCE': 'sim',
                   'HOME': tmp, 'PATH': os.defpath}
            with subprocess.Popen([sys.executable, '-B', '-c', CHILD], cwd=root / 'daxin-frontend',
                                  env=env, stdout=subprocess.PIPE, text=True) as child:
                try:
                    if not select.select([child.stdout], [], [], 10)[0]:
                        raise RuntimeError('fixture server startup timed out')
                    port = int(child.stdout.readline())
                    before = (json.loads(state.read_text())['operators'], bets.read_bytes())
                    verify_browser(f'http://127.0.0.1:{port}', out, result)
                    result['operators_and_bets_unchanged'] = before == (
                        json.loads(state.read_text())['operators'], bets.read_bytes())
                    assert result['operators_and_bets_unchanged']
                    assert not any(result[key] for key in (
                        'page_errors', 'external_blocked', 'writes_blocked', 'server_denied'))
                    result['passed'] = True
                finally:
                    child.terminate()
                    child.wait(timeout=5)
    except Exception as exc:
        frames = traceback.extract_tb(exc.__traceback__)
        result['failure'] = {'type': type(exc).__name__, 'driver_line': next(
            (f.lineno for f in reversed(frames) if Path(f.filename).name == Path(__file__).name), None)}
    (out / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result))
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
