"""Exercise the H1 browser/session harness against a synthetic loopback site."""

import json
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from capture_real_admin_h1 import run_session, write_result

ACCOUNT = 'synthetic-account-canary'
PASSWORD = 'synthetic-password-canary'
TOKEN = 'synthetic-query-canary'
PRIVATE_TEXT = 'synthetic-response-and-visible-dom-canary'
SID = '/(S(synthetic-path-canary))'


class Fixture(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, body=''):
        self.send_response(status)
        self.send_header('Content-Type', f'text/html; x-test={TOKEN}')
        self.send_header('Set-Cookie', f'FixtureCookie={TOKEN}; Path=/')
        self.end_headers()
        self.wfile.write(body.encode())

    def do_GET(self):
        path = urlsplit(self.path).path
        self.server.seen.append(('GET', path))
        if path == '/Member/Login':
            self.reply(200, f'''
                <form action="/Member/DoLogin?Token={TOKEN}" method="post">
                <input name="account"><input name="password"><button id="btn_submit">Login</button>
                </form><main>{PRIVATE_TEXT}</main>
            ''')
        elif path == SID + '/Member/GetAgreement':
            self.reply(200, f'<script>fetch("{SID}/Member/AcceptAgreement?Token={TOKEN}").catch(() => {{}})</script>')
        else:
            self.reply(200, f'<main id="main">{PRIVATE_TEXT}</main>')

    def do_POST(self):
        path = urlsplit(self.path).path
        self.server.seen.append(('POST', path))
        self.rfile.read(int(self.headers.get('Content-Length', 0)))
        if path == '/Member/DoLogin':
            self.send_response(303)
            self.send_header('Location', self.server.destination)
            self.end_headers()
        elif path == SID + '/Member/Logout':
            self.reply(self.server.logout_status, PRIVATE_TEXT)
        else:
            self.reply(403)


class CaptureSafetyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        playwright = sync_playwright().start()
        cls.addClassCleanup(playwright.stop)
        cls.browser = playwright.chromium.launch(headless=True)
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        server = ThreadingHTTPServer(('127.0.0.1', 0), Fixture)
        server.seen = []
        server.destination = SID + '/App/Index'
        server.logout_status = 200
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.server = server
        self.url = f'http://127.0.0.1:{server.server_port}/Member/Login?Token={TOKEN}'

    def run_capture(self, callback):
        result = run_session(self.browser, self.url, ACCOUNT, PASSWORD, callback, timeout_ms=2500)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            stdout = write_result(out, result)
            self.assertEqual([p.name for p in out.iterdir()], ['result.json'])
            archive = (out / 'result.json').read_text()
            self.assertEqual(json.loads(archive), result)
            for sentinel in (ACCOUNT, PASSWORD, TOKEN, PRIVATE_TEXT, SID, '/Member/Login?', '127.0.0.1'):
                self.assertNotIn(sentinel, archive + stdout)
        self.assertEqual(self.server.seen.count(('POST', '/Member/DoLogin')), 1)
        self.assertEqual(self.server.seen.count(('POST', SID + '/Member/Logout')), 1)
        return result

    def test_success_projects_dom_and_blocks_unapproved_writes(self):
        def capture(page):
            page.evaluate(f'''async () => {{
                await Promise.all([
                    fetch('{SID}/Member/AcceptAgreement').catch(() => {{}}),
                    fetch('{SID}/UpdateConfig').catch(() => {{}}),
                    fetch('{SID}/unknown', {{method: 'POST'}}).catch(() => {{}})
                ]);
            }}''')
            return page.locator('#main').evaluate('(main) => main.innerText.length')

        result = self.run_capture(capture)
        self.assertTrue(result['passed'])
        self.assertEqual(result['rows'][0]['main_text_len'], len(PRIVATE_TEXT))
        self.assertIn({'endpoint': 'login_submit', 'method': 'POST', 'status': 303}, result['responses'])
        self.assertEqual(result['blocked_requests'], 3)
        self.assertFalse(any(path.endswith(('/AcceptAgreement', '/UpdateConfig', '/unknown'))
                             for _, path in self.server.seen))

    def test_agreement_stops_before_capture_and_logs_out(self):
        self.server.destination = SID + '/Member/GetAgreement'
        invoked = []
        result = self.run_capture(lambda page: invoked.append(True))
        self.assertEqual(result['state'], 'agreement_required')
        self.assertEqual(result['logout'], 'http_ok')
        self.assertFalse(result['passed'])
        self.assertFalse(invoked)
        self.assertNotIn(('GET', SID + '/Member/AcceptAgreement'), self.server.seen)
        self.assertNotIn(('GET', SID + '/App/Index'), self.server.seen)

    def test_capture_failure_logs_out_once_even_if_page_closed(self):
        def capture(page):
            page.close()
            raise RuntimeError(PRIVATE_TEXT + TOKEN)

        result = self.run_capture(capture)
        self.assertEqual(result['state'], 'capture_failed')
        self.assertEqual(result['logout'], 'http_ok')
        self.assertFalse(result['passed'])

    def test_non_success_logout_is_not_reported_as_success(self):
        self.server.logout_status = 500
        result = self.run_capture(lambda page: len(PRIVATE_TEXT))
        self.assertEqual(result['logout'], 'http_failed')
        self.assertFalse(result['passed'])

    def test_redirect_back_to_login_during_capture_stops_without_retry(self):
        def capture(page):
            page.goto(self.url)
            return len(PRIVATE_TEXT)

        result = self.run_capture(capture)
        self.assertEqual(result['state'], 'session_lost')
        self.assertEqual(result['logout'], 'http_ok')
        self.assertFalse(result['passed'])


if __name__ == '__main__':
    unittest.main()
