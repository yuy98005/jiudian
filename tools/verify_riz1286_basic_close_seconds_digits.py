#!/usr/bin/env python3
"""Exercise the admin 2001 close-seconds digits rule without saving settings."""

import argparse
from datetime import date
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
from threading import Thread
import traceback
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
BASE = '7d67b05b25acaceaa3681e821192e2414cf0ce3e'
READ = '/SettingBasic/GetBasicSetting'
UPDATE = '/SettingBasic/UpdateBasicSetting'
VIEWPORT = {'width': 1650, 'height': 980}


def endpoint(url):
    path = re.sub(r'^/\(S\([^/]+\)\)', '', urlsplit(url).path).rstrip('/')
    return path.removeprefix('/g') if path.startswith('/g/') else path


def capture(origin, output, report):
    def guard(route):
        request = route.request
        if not request.url.startswith(origin + '/'):
            report['external_blocked'] += 1
        elif request.method != 'GET' or endpoint(request.url) == UPDATE:
            report['mutation_requests_blocked'] += 1
        else:
            route.continue_()
            return
        route.abort()

    with sync_playwright() as playwright, playwright.chromium.launch() as browser:
        report['chromium'] = browser.version
        context = browser.new_context(viewport=VIEWPORT, service_workers='block')
        context.route('**/*', guard)
        page = context.new_page()
        page.set_default_timeout(8000)
        page.on('pageerror', lambda _: report['page_errors'].append('pageerror'))
        try:
            report['stage'] = 'open_basic_setting'
            page.goto(origin + '/App/Index', wait_until='domcontentloaded')
            page.wait_for_function("""() => {
                const frame = document.querySelector('#ifr_main')?.contentWindow;
                return frame?.Global?.GameId == 2001 && frame.document.readyState === 'complete';
            }""")
            nav = page.locator('#nav span.item').filter(has=page.locator('a[name="setting.blank"]'))
            nav.hover()
            with page.expect_response(lambda response: endpoint(response.url) == READ
                                      and response.request.method == 'GET') as pending:
                nav.locator('a[name="setting.blank"]').click()
            reply = pending.value
            payload = reply.json()
            assert reply.ok and payload['Status'] == 1
            original = str(payload['Data']['PeriodCloseSeconds'])
            assert original == '27'
            report['initial_read'] = {'endpoint': READ, 'http': reply.status, 'seconds': int(original)}
            frame = page.frame_locator('#ifr_main')
            form = frame.locator('#basic form')
            field = form.locator('input[name="PeriodCloseSeconds"]')
            expect(field).to_have_value(original)

            report['stage'] = 'reject_decimal'
            field.fill('27.5')
            form.locator('input[type=submit]').click()
            message = field.evaluate('() => jQuery.validator.messages.digits')
            assert message and form.evaluate('(form, msg) => '
                'jQuery(form).data("validator").errorMap.PeriodCloseSeconds === msg', message)
            tip = frame.locator('.layui-layer-tips:visible').filter(has_text=message)
            expect(tip).to_be_visible()
            expect(field).to_have_value('27.5')
            tip.screenshot(path=output / 'decimal-validation.png')
            report['decimal_rejected_by_digits'] = True

            report['stage'] = 'correct_without_saving'
            field.fill(original)
            field.press('Tab')
            expect(field).to_have_value(original)
            # The product disables on-blur validation. Check the field rule without submitting.
            assert field.evaluate('(input) => jQuery(input.form).data("validator").element(input)')
            form.screenshot(path=output / 'original-value-restored.png')
            report['original_value_restored_without_submit'] = True
            report['original_value_passed_direct_field_validation'] = True
        finally:
            context.close()


def run_snapshot(output, report):
    with TemporaryDirectory(prefix='riz1286-basic-') as directory:
        root = Path(directory)
        with subprocess.Popen(['git', '-C', str(ROOT), 'archive', BASE, 'daxin-frontend', 'shared'],
                              stdout=subprocess.PIPE) as archive:
            with tarfile.open(fileobj=archive.stdout, mode='r|') as stream:
                stream.extractall(root, filter='data')
            assert archive.wait() == 0
        state = root / 'state.json'
        bets = root / 'bets.json'
        state.write_text(json.dumps({'credit_reset_day': date.today().strftime('%Y%m%d')}))
        bets.write_text('[]')
        os.environ.update(DAXIN_STATE_FILE=str(state), DAXIN_BETS_FILE=str(bets),
                          DAXIN_STATE_ISOLATED='1', DAXIN_DRAW_SOURCE='sim')
        sys.path.insert(0, str(root / 'daxin-frontend'))
        import server
        assert Path(server.sim.__file__).resolve() == root / 'shared/sim.py'
        assert server.sim.STATE_ISOLATED and Path(server.sim.STATE_FILE) == state
        assert Path(server.sim.BETS_FILE) == bets

        class ReadOnly(server.Handler):
            def route(self, method):
                target = endpoint(self.path)
                if method != 'GET' or (server.is_api(target)
                                       and not target.rsplit('/', 1)[-1].startswith('Get')):
                    report['server_denied'] += 1
                    self.send_error(405)
                    return
                super().route(method)

            def send_error(self, code, message=None, explain=None):
                server.SimpleHTTPRequestHandler.send_error(self, code, message, explain)

        with server.ThreadingHTTPServer(('127.0.0.1', 0), ReadOnly) as http:
            thread = Thread(target=http.serve_forever, daemon=True)
            thread.start()
            try:
                capture(f'http://127.0.0.1:{http.server_port}', output, report)
            finally:
                http.shutdown()
                thread.join()
        assert bets.read_bytes() == b'[]'
        assert not (report['external_blocked'] or report['mutation_requests_blocked']
                    or report['server_denied'] or report['page_errors'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    if not __debug__ or {name for _, name in socket.if_nameindex()} != {'lo'}:
        parser.error('use tools/run_loopback.py with assertions enabled')
    if any(key.startswith(('DAXIN_', 'PYTHONPATH')) for key in os.environ):
        parser.error('use a clean environment')
    args.output.mkdir()
    report = {'issue': 'RIZ-1286', 'base': BASE, 'passed': False,
              'driver_sha256': sha256(Path(__file__).read_bytes()).hexdigest(),
              'fixture': 'private synthetic sim; no login', 'network': 'loopback-only',
              'game': 2001, 'viewport': VIEWPORT, 'page_errors': [],
              'external_blocked': 0, 'mutation_requests_blocked': 0, 'server_denied': 0}
    try:
        run_snapshot(args.output, report)
        report['passed'] = True
        report.pop('stage')
    except Exception as error:
        report['error'] = type(error).__name__
        report['driver_line'] = next(frame.lineno for frame in reversed(traceback.extract_tb(error.__traceback__))
                                     if frame.filename == __file__)
    finally:
        (args.output / 'result.json').write_text(json.dumps(report, indent=2) + '\n')
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
