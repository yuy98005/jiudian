"""Exercise the capture guard with Chromium and a disposable loopback server."""

import json
import sys
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from member_pc_capture_guard_1337 import LoginProbe


PREFIX = "/(S(privateSID1337))"
MARKER = "privateFixture1337"
LOGIN_PAGE = """
<button id="btn_submit">Sign in</button>
<script>
const prefix = location.pathname.split('/').slice(0, 2).join('/');
const nonce = prefix + '/Member/GetLoginNonce';
const login = prefix + '/Member/DoLogin';
const scenario = new URLSearchParams(location.search).get('case');
const query = '?Token=privateFixture1337&Info=privateFixture1337';
const req = (path, method = 'GET') => new Promise(resolve => {
    const xhr = new XMLHttpRequest();
    xhr.onloadend = () => resolve(xhr.status);
    xhr.open(method, path + (path.includes('?') ? '&' + query.slice(1) : query));
    xhr.send(method === 'POST' ? 'privateFixture1337' : null);
});
document.querySelector('button').onclick = async () => {
    if (scenario === 'shell') {
        await req(login);
        await req(nonce.replace(prefix, '/(S(notTheSession))'));
        await req(nonce.replace(prefix, ''));
        await req(nonce, 'POST');
        await req(nonce.replace(prefix, location.origin.replace('127.0.0.1', 'localhost') + prefix));
    }
    if (await req(nonce) !== 200) return;
    if (scenario === 'shell') {
        await req(nonce);
        await fetch(login + query).catch(() => {});
        await req(prefix + '/H5/Member/DoLogin');
        await req(prefix + '/Member/AcceptAgreement');
        await req(prefix + '/Bet/DoBet');
        await req(prefix + '/Games/SetMemberGameSort');
    }
    const status = await req(login + '?mode=' + scenario + '&private=1&extra=x');
    if (scenario === 'shell') await req(login);
    if (scenario === 'http-only') return;
    if (status !== 200 && scenario !== 'rejected') return;
    location.href = (scenario === 'wrong-next' ? '/(S(notTheSession))' : prefix) +
        (scenario === 'agreement' ? '/Member/GetAgreement' : '/App/Index') + query;
};
</script>
"""


class Fixture(BaseHTTPRequestHandler):
    def do_GET(self):
        parts = urlsplit(self.path)
        self.server.received.append(parts.path)
        code, body = 200, "<title>Fixture</title>"
        if parts.path == PREFIX + "/Member/Login":
            body = LOGIN_PAGE
            if "case=captcha" in parts.query:
                body += '<div class="captchaContent">Captcha</div>'
        elif parts.path == PREFIX + "/Member/GetLoginNonce":
            body = json.dumps({"Status": 1, "Data": MARKER})
        elif parts.path == PREFIX + "/Member/DoLogin":
            if "mode=redirect" in parts.query:
                self.send_response(302)
                self.send_header("Location", PREFIX + "/Member/AcceptAgreement?Token=" + MARKER)
                self.end_headers()
                return
            body = json.dumps({"Status": 0 if "mode=rejected" in parts.query else 1, "Data": MARKER})
        elif parts.path == PREFIX + "/Member/GetAgreement":
            body = """<script>fetch(location.pathname.replace('GetAgreement', 'AcceptAgreement'))</script>"""
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(body.encode())

    def log_message(self, *_):
        pass


class CaptureGuardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Fixture)
        cls.server.received = []
        cls.thread = Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.addClassCleanup(cls.server.server_close)
        cls.addClassCleanup(cls.thread.join)
        cls.addClassCleanup(cls.server.shutdown)
        playwright = sync_playwright().start()
        cls.addClassCleanup(playwright.stop)
        cls.browser = playwright.chromium.launch()
        cls.addClassCleanup(cls.browser.close)
        print("Chromium", cls.browser.version)

    def run_probe(self, scenario):
        self.server.received.clear()
        context = self.browser.new_context(service_workers="block")
        try:
            page = context.new_page()
            url = (f"http://127.0.0.1:{self.server.server_port}{PREFIX}/Member/Login"
                   f"?case={scenario}&Token={MARKER}")
            page.goto(url)
            guard = LoginProbe(page)
            result = guard.submit_once(timeout=1500)
            with self.assertRaisesRegex(ValueError, "already used"):
                guard.submit_once()
            with TemporaryDirectory() as directory:
                output = Path(directory) / "result.json"
                guard.save(output)
                with self.assertRaises(FileExistsError):
                    guard.save(output)
                text = output.read_text()
                self.assertEqual(list(Path(directory).iterdir()), [output])
            for forbidden in (MARKER, PREFIX, "Token", "Info", "127.0.0.1", "Location", "extra"):
                self.assertNotIn(forbidden, text)
            evidence = json.loads(text)
            self.assertEqual(evidence["result"], result)
            expected = [PREFIX + "/Member/Login"]
            if scenario != "captcha":
                expected += [PREFIX + "/Member/GetLoginNonce", PREFIX + "/Member/DoLogin"]
            self.assertEqual(self.server.received[:len(expected)], expected)
            return evidence, self.server.received[len(expected):]
        finally:
            context.close()

    def test_single_nonce_and_login_with_correlated_shell_document(self):
        evidence, after_login = self.run_probe("shell")
        self.assertEqual(after_login, [PREFIX + "/App/Index"])
        self.assertEqual(evidence["result"], "shell-document")
        allowed = [row["route"] for row in evidence["requests"] if row["decision"] == "allowed"]
        self.assertEqual(allowed, ["nonce", "login", "shell"])
        denied = [row for row in evidence["requests"] if row["decision"] != "allowed"]
        self.assertEqual(len(denied), 12)
        self.assertEqual({row["decision"] for row in denied},
                         {"wrong-prefix", "wrong-method", "other-origin", "not-allowlisted"})

    def test_agreement_document_does_not_authorize_acceptance(self):
        evidence, after_login = self.run_probe("agreement")
        self.assertEqual(evidence["result"], "agreement-stop")
        self.assertEqual(after_login, [PREFIX + "/Member/GetAgreement"])
        self.assertTrue(any(row["route"] == "agreement-write" for row in evidence["requests"]))

    def test_wrong_next_hop_reaches_no_server(self):
        evidence, after_login = self.run_probe("wrong-next")
        self.assertEqual(after_login, [])
        self.assertEqual(evidence["result"], "incomplete")
        self.assertTrue(any(row["route"] == "shell" and row["decision"] == "wrong-prefix"
                            for row in evidence["requests"]))

    def test_redirect_is_not_forwarded(self):
        evidence, after_login = self.run_probe("redirect")
        self.assertEqual(after_login, [])
        self.assertEqual(evidence["result"], "incomplete")
        self.assertTrue(any(row["route"] == "login" and row["decision"] == "redirect-blocked"
                            and row["status"] == 302 for row in evidence["requests"]))

    def test_captcha_stops_before_submit(self):
        evidence, after_login = self.run_probe("captcha")
        self.assertEqual(after_login, [])
        self.assertEqual(evidence, {"result": "captcha-stop", "requests": []})

    def test_http_200_alone_does_not_establish_landing(self):
        for scenario in ("http-only", "rejected"):
            with self.subTest(scenario=scenario):
                evidence, after_login = self.run_probe(scenario)
                self.assertEqual(after_login, [])
                self.assertEqual(evidence["result"], "incomplete")
                if scenario == "rejected":
                    self.assertTrue(any(row["route"] == "login" and row["decision"] == "application-rejected"
                                        and row["status"] == 200 for row in evidence["requests"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
