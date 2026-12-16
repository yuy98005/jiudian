"""Offline guard verification for tools/real_evidence_capture.py.

Runs the agent capture harness against a synthetic loopback site and asserts:
single login submit, no automatic agreement acceptance, one verified logout,
and no token/session/credential/full-URL leakage in the written evidence.
No real site, no real credentials, no shared services.
"""

import json
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'tools' / 'real_evidence_capture.py'
sys.path.insert(0, str(ROOT / 'tools'))
import real_evidence_capture as rec  # noqa: E402

TOKEN = 'CANARY-TOKEN-7f3a9d2c'
SAFECODE = 'CANARY-SAFECODE-91'
ACCOUNT = 'CANARY-ACCOUNT-42'
PASSWORD = 'CANARY-PASSWORD-88'
SID = 'CANARY-SID-55'
PREFIX = '/(S(%s))' % SID


class Fixture(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, body=b'', ctype='text/html; charset=utf-8'):
        if isinstance(body, str):
            body = body.encode()
        self.send_response(status)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlsplit(self.path).path
        self.server.seen.append(('GET', path))
        port = self.server.server_port
        if path == '/':
            self.reply(200, '<form action="/testspeed" method="get">'
                            '<input name="SafeCode"><input type="submit"></form>')
        elif path == '/testspeed':
            self.reply(200, '<script>window.token=%s;window.urls={\'1\':[\'127.0.0.1:%d\'],'
                            '\'0\':[\'127.0.0.1:%d\']};</script>' % (
                                json.dumps(TOKEN), port, port))
        elif path == '/Member/Login':
            clicks = 'submit(); submit();' if self.server.mode == 'duplicate' else 'submit();'
            self.reply(200, '''
                <form><input name="account"><input name="password">
                <button id="btn_submit" type="button">Login</button></form>
                <script>
                async function submit() {
                  const r = await fetch('/Member/DoLogin', {method: 'POST',
                    headers: {'X-Requested-With': 'XMLHttpRequest'},
                    body: new URLSearchParams({
                      account: document.querySelector('[name=account]').value,
                      password: document.querySelector('[name=password]').value})});
                  if (r.ok) { location.href = %s; }
                }
                document.getElementById('btn_submit').addEventListener('click', () => { %s });
                </script>
            ''' % (json.dumps(self.server.destination), clicks))
        elif path == PREFIX + '/App/Index':
            self.reply(200, '<script>window.SID=%s;</script>'
                            '<nav id="nav"></nav><div id="lottery_list"></div>' % json.dumps(SID))
        elif path == PREFIX + '/Member/GetAgreement':
            self.reply(200, '<main>agreement</main>'
                            '<a href="%s/Member/AcceptAgreement">accept</a>' % PREFIX)
        else:
            self.reply(404)

    def do_POST(self):
        path = urlsplit(self.path).path
        self.server.seen.append(('POST', path))
        self.rfile.read(int(self.headers.get('Content-Length') or 0))
        if path == '/Member/DoLogin':
            self.server.dologin += 1
            if self.server.mode == 'failure':
                self.reply(500, '{"Status":0}', 'application/json')
            else:
                self.reply(200, json.dumps({
                    'Status': 1, 'Data': self.server.destination, 'Token': TOKEN,
                }), 'application/json')
        elif path.endswith('/Member/Logout'):
            self.server.logout += 1
            self.reply(200, '{}', 'application/json')
        else:
            self.reply(404)


class AgentCaptureHarnessSafetyTest(unittest.TestCase):
    def start_server(self, mode):
        server = ThreadingHTTPServer(('127.0.0.1', 0), Fixture)
        server.seen = []
        server.mode = mode
        server.dologin = 0
        server.logout = 0
        server.destination = {
            'agreement': PREFIX + '/Member/GetAgreement',
        }.get(mode, PREFIX + '/App/Index')
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        return server

    def run_harness(self, mode):
        server = self.start_server(mode)
        entry = 'http://127.0.0.1:%d' % server.server_port
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'evidence'
            secret = Path(tmp) / 'secret.env'
            secret.write_text('DAXIN_ENTRY_CODE=%s\nDAXIN_AGENT_PASSWORD=%s\n'
                              % (SAFECODE, PASSWORD), encoding='utf-8')
            proc = subprocess.run(
                [sys.executable, str(SCRIPT), '--end', 'agent', '--platform', 'pc',
                 '--out', str(out), '--entry', entry, '--secret-file', str(secret),
                 '--account', ACCOUNT],
                capture_output=True, text=True, timeout=240)
            self.assertEqual(proc.returncode, 0, proc.stderr[-2000:])
            summary = json.loads(proc.stdout.strip().splitlines()[-1])
            texts = {}
            for path in out.rglob('*'):
                if path.is_file() and path.suffix != '.png':
                    texts[path] = path.read_text(encoding='utf-8', errors='ignore')
            index = texts.get(out / 'index.jsonl', '')
            maps = {path.name: text for path, text in texts.items() if path.parent.name == 'maps'}
            for canary in (TOKEN, SAFECODE, ACCOUNT, PASSWORD, SID):
                self.assertNotIn(canary, ''.join(texts.values()), canary)
            self.assertNotIn('127.0.0.1', index)
            self.assertNotIn('127.0.0.1', ''.join(maps.values()))
            self.assertEqual(summary['redaction']['leaks'], 0)
            return server, summary, index, maps

    def test_happy_path_single_submit_verified_logout_and_redaction(self):
        server, summary, index, maps = self.run_harness('happy')
        self.assertEqual(server.dologin, 1)
        self.assertEqual(server.logout, 1)
        self.assertNotIn(('GET', PREFIX + '/Member/AcceptAgreement'), server.seen)
        self.assertEqual(summary['state'], 'shell')
        self.assertIn('"step": "logout"', index)
        self.assertIn('"result": "http_ok"', index)
        self.assertIn('"token_present": true', maps['testspeed-data.json'])
        self.assertNotIn('response_text', maps['pc-dologin-response.json'])

    def test_duplicate_submit_is_blocked_at_transport(self):
        server, summary, index, maps = self.run_harness('duplicate')
        self.assertEqual(server.dologin, 1)
        self.assertEqual(server.logout, 1)
        self.assertIn('duplicate_submit_blocked', index)
        self.assertEqual(summary['state'], 'shell')

    def test_agreement_stops_without_accept_and_logs_out(self):
        server, summary, index, maps = self.run_harness('agreement')
        self.assertEqual(server.dologin, 1)
        self.assertEqual(server.logout, 1)
        self.assertEqual(summary['state'], 'agreement_required')
        self.assertNotIn(('GET', PREFIX + '/Member/AcceptAgreement'), server.seen)
        self.assertNotIn(('POST', PREFIX + '/Member/AcceptAgreement'), server.seen)
        self.assertNotIn('agent-shell-nav.json', maps)

    def test_login_rejection_stops_without_second_submit(self):
        server, summary, index, maps = self.run_harness('failure')
        self.assertEqual(server.dologin, 1)
        self.assertEqual(server.logout, 1)
        self.assertEqual(summary['state'], 'login_failed')
        self.assertNotIn('agent-shell-nav', ''.join(index.splitlines()))

    def test_redactor_keeps_whitelisted_query_and_masks_credentials(self):
        redactor = rec.Redactor()
        redactor.register_secret(TOKEN)
        url = ('https://host%s/Report/GetReportSummary?startDate=2026-12-09'
               '&Token=%s&custom=value' % (PREFIX, TOKEN))
        safe = redactor.url(url)
        self.assertEqual(
            safe,
            '/%s/Report/GetReportSummary?startDate=2026-12-09&Token=<redacted>'
            '&custom=<redacted>' % '(S(redacted))')
        self.assertEqual(redactor.find(safe), [])

    def test_overrides_are_loopback_only(self):
        with self.assertRaises(ValueError):
            rec.validate_overrides('https://example.com', '/tmp/secret', None)
        with self.assertRaises(ValueError):
            rec.entry_scheme('http://example.com')
        self.assertEqual(rec.entry_scheme('http://127.0.0.1:9'), 'http')
        rec.validate_overrides('http://127.0.0.1:9', '/tmp/secret', ACCOUNT)

    def test_entry_only_override_is_rejected(self):
        # 只给入口覆盖也必须单独判定回环，不能借用生产默认入口通过。
        with self.assertRaises(ValueError):
            rec.validate_overrides('http://example.invalid', None, None)
        with self.assertRaises(ValueError):
            rec.validate_overrides('https://hhg5589.net', None, None)
        self.assertIsNone(rec.validate_overrides(None, None, None))
        self.assertIsNone(rec.validate_overrides('http://127.0.0.1:9', None, None))

    def test_cli_rejects_entry_only_override_before_browser_and_credentials(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'evidence'
            proc = subprocess.run(
                [sys.executable, str(SCRIPT), '--end', 'agent', '--platform', 'pc',
                 '--out', str(out), '--entry', 'http://example.invalid'],
                capture_output=True, text=True, timeout=120)
            self.assertEqual(proc.returncode, 2, proc.stderr[-2000:])
            self.assertIn('loopback-only', proc.stderr)
            self.assertFalse(out.exists())


class ScreenshotRedactionTest(unittest.TestCase):
    """截图不得绕过文本脱敏：命中即遮罩，复核不过或无法扫描则跳过。"""

    def test_shot_masks_registered_secret_and_records_clean_scan(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'evidence'
            store = rec.EvidenceStore(out)
            store.redactor.register_secret(TOKEN)
            with rec.sync_playwright() as p:
                browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
                page = browser.new_page(viewport={'width': 640, 'height': 320})
                page.set_content('<body style="font:16px monospace">'
                                 '<div id="acct">%s</div><div>normal row</div></body>' % TOKEN)
                raw = page.screenshot(full_page=True)
                store.shot(page, 'probe')
                self.assertEqual(page.inner_text('#acct'), '*' * len(TOKEN))
                page.close()
                store.shot(page, 'closed')
                browser.close()
            store.index_fp.close()
            shots = sorted((out / 'shots').glob('*.png'))
            self.assertEqual(len(shots), 1)
            # 正控：遮罩确实改变了画面，落盘截图不是未遮罩的原图。
            self.assertNotEqual(shots[0].read_bytes(), raw)
            rows = [json.loads(line) for line in
                    (out / 'index.jsonl').read_text(encoding='utf-8').splitlines()]
            saved = [r for r in rows if r.get('kind') == 'screenshot']
            self.assertEqual(len(saved), 1)
            self.assertEqual(saved[0]['scan'], 'clean')
            self.assertEqual(saved[0]['surface'], 'verified')
            self.assertEqual(saved[0]['frames'], 1)
            self.assertGreaterEqual(saved[0]['masked'], 1)
            skipped = [r for r in rows if r.get('kind') == 'screenshot_skipped']
            self.assertEqual([r['reason'] for r in skipped], ['scan_unavailable'])
            stats = store.finalize()
            self.assertEqual(stats['screenshots_withheld'], 0)
            self.assertTrue(shots[0].exists())

    def wait_for_frame(self, page):
        for _ in range(50):
            if len(page.frames) > 1:
                return page.frames[1]
            page.wait_for_timeout(100)
        self.fail('child frame did not load')

    def test_shot_masks_secret_inside_visible_child_frame(self):
        # 子框架正文同样在整页画面里，必须逐框架扫描与遮罩；只扫主文档会把正文原样落盘。
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'evidence'
            store = rec.EvidenceStore(out)
            store.redactor.register_secret(TOKEN)
            with rec.sync_playwright() as p:
                browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
                page = browser.new_page(viewport={'width': 640, 'height': 320})
                page.set_content(
                    '<body style="font:16px monospace"><div>header row</div>'
                    '<iframe id="f" style="width:600px;height:120px" '
                    'srcdoc="<body><div id=inner>%s</div></body>"></iframe></body>' % TOKEN)
                frame = self.wait_for_frame(page)
                frame.wait_for_selector('#inner')
                self.assertIn(TOKEN, frame.inner_text('#inner'))
                raw = page.screenshot(full_page=True)
                store.shot(page, 'framed')
                self.assertEqual(frame.inner_text('#inner'), '*' * len(TOKEN))
                browser.close()
            store.index_fp.close()
            shots = sorted((out / 'shots').glob('*.png'))
            rows = [json.loads(line) for line in
                    (out / 'index.jsonl').read_text(encoding='utf-8').splitlines()]
            skipped = [r['reason'] for r in rows if r.get('kind') == 'screenshot_skipped']
            if shots:
                # 允许落盘，但必须是遮罩后的画面且带整面凭据。
                self.assertNotEqual(shots[0].read_bytes(), raw)
                saved = [r for r in rows if r.get('kind') == 'screenshot']
                self.assertEqual(saved[0]['scan'], 'clean')
                self.assertEqual(saved[0]['surface'], 'verified')
                self.assertGreaterEqual(saved[0]['frames'], 2)
                self.assertEqual(skipped, [])
            else:
                self.assertIn('sensitive_visible', skipped)

    def test_shot_masks_live_input_value(self):
        # 录入值只存在于 value 属性里，静态 getAttribute 扫不到，必须按实时值遮罩。
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'evidence'
            store = rec.EvidenceStore(out)
            store.redactor.register_secret(TOKEN)
            with rec.sync_playwright() as p:
                browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
                page = browser.new_page(viewport={'width': 640, 'height': 200})
                page.set_content('<body style="font:16px monospace">'
                                 '<input id="acct" style="width:400px">'
                                 '<div>row</div></body>')
                page.fill('#acct', TOKEN)
                raw = page.screenshot(full_page=True)
                store.shot(page, 'typed')
                self.assertEqual(page.input_value('#acct'), '*' * len(TOKEN))
                browser.close()
            store.index_fp.close()
            shots = sorted((out / 'shots').glob('*.png'))
            self.assertEqual(len(shots), 1)
            self.assertNotEqual(shots[0].read_bytes(), raw)
            rows = [json.loads(line) for line in
                    (out / 'index.jsonl').read_text(encoding='utf-8').splitlines()]
            saved = [r for r in rows if r.get('kind') == 'screenshot']
            self.assertEqual(saved[0]['surface'], 'verified')
            self.assertGreaterEqual(saved[0]['masked'], 1)

    def test_shot_skips_generated_content_secret(self):
        # CSS 生成内容不在文本节点里，也无法就地遮罩：命中只能整张跳过。
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'evidence'
            store = rec.EvidenceStore(out)
            store.redactor.register_secret(TOKEN)
            with rec.sync_playwright() as p:
                browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
                page = browser.new_page()
                page.set_content('<style>#x::before{content:"%s"}</style>'
                                 '<body><div id="x">row</div></body>' % TOKEN)
                store.shot(page, 'pseudo')
                browser.close()
            store.index_fp.close()
            self.assertEqual(list((out / 'shots').glob('*.png')), [])
            rows = [json.loads(line) for line in
                    (out / 'index.jsonl').read_text(encoding='utf-8').splitlines()]
            skipped = [r for r in rows if r.get('kind') == 'screenshot_skipped']
            self.assertEqual([r['reason'] for r in skipped], ['sensitive_visible'])
            self.assertEqual(skipped[0]['source'], 'generated_content')

    def assert_generated_content_on_root_is_skipped(self, selector):
        # html/body 自身的生成内容同样渲染进画面；只扫 body 的后代会把它原样落盘。
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'evidence'
            store = rec.EvidenceStore(out)
            store.redactor.register_secret(TOKEN)
            with rec.sync_playwright() as p:
                browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
                page = browser.new_page(viewport={'width': 640, 'height': 200})
                page.set_content('<style>%s::before{content:"%s";display:block}'
                                 '</style><body><div>row</div></body>' % (selector, TOKEN))
                # 正控：生成内容确实带敏感值渲染，排除「没渲染所以没命中」。
                content = page.evaluate(
                    "(s) => getComputedStyle(document.querySelector(s), '::before').content",
                    selector)
                self.assertIn(TOKEN, content)
                raw = page.screenshot(full_page=True)
                store.shot(page, 'root-pseudo')
                browser.close()
            store.index_fp.close()
            self.assertEqual(list((out / 'shots').glob('*.png')), [])
            rows = [json.loads(line) for line in
                    (out / 'index.jsonl').read_text(encoding='utf-8').splitlines()]
            skipped = [r for r in rows if r.get('kind') == 'screenshot_skipped']
            self.assertEqual([r['reason'] for r in skipped], ['sensitive_visible'])
            self.assertEqual(skipped[0]['source'], 'generated_content')
            self.assertTrue(raw)

    def test_shot_skips_generated_content_on_body_root(self):
        self.assert_generated_content_on_root_is_skipped('body')

    def test_shot_skips_generated_content_on_html_root(self):
        self.assert_generated_content_on_root_is_skipped('html')

    def assert_shadow_root_is_skipped(self, mode):
        # shadow 正文不进文档文本节点，扫描与遮罩都到不了；closed 连页面 JS 都看不见。
        # 按画布同原则整张跳过，不实现 shadow 遍历。
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'evidence'
            store = rec.EvidenceStore(out)
            store.redactor.register_secret(TOKEN)
            with rec.sync_playwright() as p:
                browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
                page = browser.new_page(viewport={'width': 640, 'height': 200})
                page.set_content('<body><div id="host"></div><div>row</div></body>')
                page.evaluate(
                    "(mode) => {const host = document.querySelector('#host');"
                    "window.probeRoot = host.attachShadow({mode});"
                    "window.probeRoot.innerHTML = '<div>' + %s + '</div>';}" % json.dumps(TOKEN),
                    mode)
                # 正控：shadow 里的敏感值确实存在且已渲染。
                self.assertIn(TOKEN, page.evaluate("() => window.probeRoot.textContent"))
                raw = page.screenshot(full_page=True)
                store.shot(page, 'shadow')
                browser.close()
            store.index_fp.close()
            self.assertEqual(list((out / 'shots').glob('*.png')), [])
            rows = [json.loads(line) for line in
                    (out / 'index.jsonl').read_text(encoding='utf-8').splitlines()]
            skipped = [r for r in rows if r.get('kind') == 'screenshot_skipped']
            self.assertEqual([r['reason'] for r in skipped], ['unscannable_surface'])
            self.assertEqual(skipped[0]['opaque'], ['shadow-root'])
            self.assertGreaterEqual(skipped[0]['shadow_roots'], 1)
            self.assertTrue(raw)

    def test_shot_skips_open_shadow_root(self):
        self.assert_shadow_root_is_skipped('open')

    def test_shot_skips_closed_shadow_root(self):
        self.assert_shadow_root_is_skipped('closed')

    def open_cross_site_frame(self, page, with_shadow, mode='open'):
        # 两个不同站点由 route.fulfill 就地返回合成 HTML，不连外网。
        page.goto('http://shell.test/')
        with page.expect_event('framenavigated',
                               predicate=lambda f: f.url == 'http://child.test/'):
            page.evaluate("""() => {const f = document.createElement('iframe');
                f.src = 'http://child.test/';
                f.style.cssText = 'width:820px;height:260px';
                document.body.append(f);}""")
        frame = page.frames[1]
        if not with_shadow:
            return frame
        frame.evaluate("""mode => {const host = document.createElement('div');
            document.body.append(host);
            window.probeRoot = host.attachShadow({mode});
            window.probeRoot.innerHTML = '<div style="font:20px monospace"></div>';}""", mode)
        return frame

    def assert_cross_site_frame_shadow_is_skipped(self, mode):
        # 跨站子框架是独立进程，顶层 CDP 遍历看不到它的 shadow；逐 frame 补查后仍按
        # 「shadow 无法确认安全就整图拒截」处理，不实现 shadow 遍历。
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'evidence'
            store = rec.EvidenceStore(out)
            store.redactor.register_secret(TOKEN)
            with rec.sync_playwright() as p:
                browser = p.chromium.launch(
                    headless=True, args=['--no-sandbox', '--site-per-process'])
                context = browser.new_context(viewport={'width': 900, 'height': 480})
                context.route('**/*', lambda route: route.fulfill(
                    status=200, content_type='text/html',
                    body='<body style="font:20px monospace">safe row</body>'))
                page = context.new_page()
                frame = self.open_cross_site_frame(page, True, mode)
                setter = "v => window.probeRoot.querySelector('div').textContent = v"
                # 正控：跨站子框架里的敏感值确实渲染进了画面。
                frame.evaluate(setter, TOKEN)
                raw = page.screenshot()
                frame.evaluate(setter, '')
                blank = page.screenshot()
                frame.evaluate(setter, TOKEN)
                self.assertNotEqual(raw, blank)
                store.shot(page, 'cross-frame-shadow')
                browser.close()
            store.index_fp.close()
            self.assertEqual(list((out / 'shots').glob('*.png')), [])
            rows = [json.loads(line) for line in
                    (out / 'index.jsonl').read_text(encoding='utf-8').splitlines()]
            skipped = [r for r in rows if r.get('kind') == 'screenshot_skipped']
            self.assertEqual([r['reason'] for r in skipped], ['unscannable_surface'])
            self.assertEqual(skipped[0]['opaque'], ['shadow-root'])
            self.assertGreaterEqual(skipped[0]['shadow_roots'], 1)

    def test_shot_skips_open_shadow_root_in_cross_site_frame(self):
        self.assert_cross_site_frame_shadow_is_skipped('open')

    def test_shot_skips_closed_shadow_root_in_cross_site_frame(self):
        self.assert_cross_site_frame_shadow_is_skipped('closed')

    def test_shot_skips_shadow_root_in_same_process_frame_inside_cross_site_frame(self):
        # 跨站框架里的同进程子框架没有独立会话，靠跨站框架会话的 contentDocument 覆盖。
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'evidence'
            store = rec.EvidenceStore(out)
            store.redactor.register_secret(TOKEN)
            with rec.sync_playwright() as p:
                browser = p.chromium.launch(
                    headless=True, args=['--no-sandbox', '--site-per-process'])
                context = browser.new_context(viewport={'width': 900, 'height': 480})
                context.route('**/*', lambda route: route.fulfill(
                    status=200, content_type='text/html',
                    body='<body style="font:20px monospace">safe row</body>'))
                page = context.new_page()
                outer = self.open_cross_site_frame(page, False)
                outer.evaluate("""() => {const f = document.createElement('iframe');
                    f.srcdoc = '<body>inner frame</body>';
                    f.style.cssText = 'width:700px;height:200px';
                    document.body.append(f);}""")
                outer.wait_for_function(
                    "() => {const f = document.querySelector('iframe');"
                    " return f && f.contentDocument && f.contentDocument.body;}")
                inner = next(f for f in page.frames if f.url == 'about:srcdoc')
                inner.evaluate("""() => {const host = document.createElement('div');
                    document.body.append(host);
                    window.probeRoot = host.attachShadow({mode: 'open'});
                    window.probeRoot.innerHTML = '<div style="font:20px monospace"></div>';}""")
                inner.evaluate("v => window.probeRoot.querySelector('div').textContent = v", TOKEN)
                self.assertIn(TOKEN, inner.evaluate("() => window.probeRoot.textContent"))
                store.shot(page, 'nested-shadow')
                browser.close()
            store.index_fp.close()
            self.assertEqual(list((out / 'shots').glob('*.png')), [])
            rows = [json.loads(line) for line in
                    (out / 'index.jsonl').read_text(encoding='utf-8').splitlines()]
            skipped = [r for r in rows if r.get('kind') == 'screenshot_skipped']
            self.assertEqual([r['reason'] for r in skipped], ['unscannable_surface'])
            self.assertGreaterEqual(skipped[0]['shadow_roots'], 1)

    def test_shot_keeps_cross_site_frame_without_shadow(self):
        # 逐 frame 补查不能把正常的跨站子框架页面全部拒掉。
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'evidence'
            store = rec.EvidenceStore(out)
            store.redactor.register_secret(TOKEN)
            with rec.sync_playwright() as p:
                browser = p.chromium.launch(
                    headless=True, args=['--no-sandbox', '--site-per-process'])
                context = browser.new_context(viewport={'width': 900, 'height': 480})
                context.route('**/*', lambda route: route.fulfill(
                    status=200, content_type='text/html',
                    body='<body style="font:20px monospace">safe row</body>'))
                page = context.new_page()
                self.open_cross_site_frame(page, False)
                store.shot(page, 'cross-frame-clean')
                browser.close()
            store.index_fp.close()
            self.assertEqual(len(list((out / 'shots').glob('*.png'))), 1)
            rows = [json.loads(line) for line in
                    (out / 'index.jsonl').read_text(encoding='utf-8').splitlines()]
            saved = [r for r in rows if r.get('kind') == 'screenshot']
            self.assertEqual(saved[0]['surface'], 'verified')
            self.assertEqual(saved[0]['frames'], 2)

    def test_shot_skips_canvas_unscannable_surface(self):
        # 画布像素无法扫描，按「不确定安全就不存」跳过，不写 clean 凭据。
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'evidence'
            store = rec.EvidenceStore(out)
            with rec.sync_playwright() as p:
                browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
                page = browser.new_page()
                page.set_content('<body><div>row</div>'
                                 '<canvas width="80" height="40"></canvas></body>')
                store.shot(page, 'canvas')
                browser.close()
            store.index_fp.close()
            self.assertEqual(list((out / 'shots').glob('*.png')), [])
            rows = [json.loads(line) for line in
                    (out / 'index.jsonl').read_text(encoding='utf-8').splitlines()]
            skipped = [r for r in rows if r.get('kind') == 'screenshot_skipped']
            self.assertEqual([r['reason'] for r in skipped], ['unscannable_surface'])
            self.assertEqual(skipped[0]['opaque'], ['canvas'])

    def test_shot_skips_secret_split_across_text_nodes(self):
        # 跨节点拼接的敏感值无法按节点遮罩，必须跳过截图而不是落盘。
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'evidence'
            store = rec.EvidenceStore(out)
            store.redactor.register_secret(TOKEN)
            with rec.sync_playwright() as p:
                browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
                page = browser.new_page()
                page.set_content('<body><span>CANARY-TOKEN-</span><span>7f3a9d2c</span></body>')
                store.shot(page, 'split')
                browser.close()
            store.index_fp.close()
            self.assertEqual(list((out / 'shots').glob('*.png')), [])
            rows = [json.loads(line) for line in
                    (out / 'index.jsonl').read_text(encoding='utf-8').splitlines()]
            self.assertEqual([r['reason'] for r in rows if r.get('kind') == 'screenshot_skipped'],
                             ['sensitive_visible'])

    def test_finalize_drops_screenshot_without_clean_scan(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'evidence'
            store = rec.EvidenceStore(out)
            rogue = out / 'shots' / 'rogue.png'
            rogue.write_bytes(b'\x89PNG\r\n\x1a\nnot-a-real-capture')
            legacy = out / 'shots' / 'legacy.png'
            legacy.write_bytes(b'\x89PNG\r\n\x1a\nold-clean-without-surface')
            # 旧版只记 scan=clean、没有整面凭据的记录不能续用。
            store.emit(kind='screenshot', name='legacy', file='shots/legacy.png', scan='clean')
            store.index_fp.close()
            stats = store.finalize()
            self.assertFalse(rogue.exists())
            self.assertFalse(legacy.exists())
            self.assertEqual(stats['screenshots_withheld'], 2)


if __name__ == '__main__':
    unittest.main()
