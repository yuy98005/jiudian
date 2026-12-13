#!/usr/bin/env python3
"""Re-capture the RIZ-1307 admin K3 detail dialog from a private sim snapshot."""
import argparse
import hashlib
import json
import os
import re
import secrets
import socket
import subprocess
import tarfile
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from traceback import extract_tb
from urllib.parse import parse_qs, urlsplit

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from playwright.sync_api import Error, expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE = 'a28b0d331cd82455c577dd2bb769c71cdf2a4f13'
SOURCES = ('daxin-frontend', 'shared')
GAME = 2300
BET_NO = 1300104
CLOCK = datetime(2026, 12, 13, 3, 1, 10, tzinfo=timezone.utc)
VIEWPORT = {'width': 1650, 'height': 950}
LOGIN = '/Member/DoLogin'
DETAIL = '/Monitor/GetBetList'
LAYER = '/Scripts/App/Plugins/Layer/theme/default/'
ASSETS = {
    '/Htmls/Monitor/betdetail.html': ('/g/Htmls/Monitor/betdetail.html', r'^text/html$'),
    LAYER + 'layer.css': ('/g' + LAYER + 'layer.css', r'^text/css$'),
    '/g/Scripts/module.js': ('/g/Scripts/module.js', r'^(text|application)/(x-)?javascript$'),
    '/g' + LAYER + 'icon.png': ('/g' + LAYER + 'icon.png', r'^image/png$'),
}


def git(*args):
    return subprocess.check_output(['git', '-C', str(ROOT), *args])


def sha(data):
    return hashlib.sha256(data).hexdigest()


def path(url):
    return re.sub(r'^/\(S\([^/]+\)\)', '', urlsplit(url).path).rstrip('/') or '/'


def api_path(url):
    value = path(url)
    return value.removeprefix('/g') if value.startswith('/g/') else value


def params(url):
    return {key.lower(): value for key, value in parse_qs(urlsplit(url).query).items()}


@contextmanager
def private_fixture(work, revision, report):
    source = work / 'source'
    source.mkdir()
    with subprocess.Popen(['git', '-C', str(ROOT), 'archive', revision, *SOURCES],
                          stdout=subprocess.PIPE) as archive:
        with tarfile.open(fileobj=archive.stdout, mode='r|') as stream:
            stream.extractall(source, filter='data')
        assert archive.wait() == 0
    state, bets = work / 'state.json', work / 'bets.json'
    os.environ.update(TZ='UTC', DAXIN_STATE_FILE=str(state), DAXIN_BETS_FILE=str(bets),
                      DAXIN_STATE_ISOLATED='1', DAXIN_DRAW_SOURCE='sim')
    time.tzset()
    entry = source / 'daxin-frontend/server.py'
    text = entry.read_text(encoding='utf-8')
    import_line = "_sys.path.insert(0, '/opt/workspaces/other-project/shared')"
    assert text.count(import_line) == 1
    # Resolve the legacy import inside the snapshot without editing any product file.
    server = {'__file__': str(entry), '__name__': 'visual_fixture'}
    exec(compile(text.replace(import_line, f'_sys.path.insert(0, {str(source / "shared")!r})'),
                 str(entry), 'exec'), server)
    sim = server['sim']
    assert Path(sim.__file__).resolve() == source / 'shared/sim.py'
    assert sim.STATE_ISOLATED and (Path(sim.STATE_FILE), Path(sim.BETS_FILE)) == (state, bets)
    period = sim.period_info(ts=CLOCK.timestamp(), game_id=GAME)
    assert not period['is_closed'] and period['close_cd'] > 60
    current = period['period_no']
    seed = json.dumps([
        {'BetId': 923000 + i, 'GameId': GAME, 'BetNo': BET_NO, 'PeriodNo': current,
         'BetMoney': i * 5, 'Odds': 7.5, 'HandicapName': 'A', 'BetNoFullName': 'QA 4',
         'Account': 'synthetic-member', 'BetTime': CLOCK.strftime('%F %T')}
        for i in range(1, 22)
    ], indent=2).encode()
    bets.write_bytes(seed)
    password = secrets.token_hex(16)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    with open(source / 'shared/local_rsa_private.pem', 'xb',
              opener=lambda name, flags: os.open(name, flags, 0o600)) as handle:
        handle.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                       serialization.NoEncryption()))
    account = 'synthetic-operator'
    state.write_text(json.dumps({
        'time_freeze_by_game': {str(GAME): CLOCK.timestamp()},
        'credit_reset_day': datetime.now(timezone.utc).strftime('%Y%m%d'),
        'operator_seed_version': sim._OPERATOR_SEED_VERSION,
        'operators': [{'Account': account, 'MemberId': 9101307,
                       'PasswordHash': sim._hash_local_password(password)}],
    }), encoding='utf-8')
    login = key.public_key().encrypt(f'{account},{password}'.encode(), padding.PKCS1v15()).hex()
    report.update(period=str(current), fixed_close_countdown=period['close_cd'],
                  fixed_draw_countdown=period['draw_cd'], fixture_rows=21, fixture_sha256=sha(seed),
                  server_denied=[])

    class Handler(server['Handler']):
        def route(self, method):
            endpoint = api_path(self.path)
            if not ((method == 'POST' and endpoint == LOGIN)
                    or (method == 'GET' and (not server['is_api'](endpoint)
                                            or endpoint.rsplit('/', 1)[-1].startswith('Get')))):
                report['server_denied'].append(method)
                self.send_error(405)
                return
            super().route(method)

        def send_error(self, code, message=None, explain=None):
            SimpleHTTPRequestHandler.send_error(self, code, message, explain)

    with server['ThreadingHTTPServer'](('127.0.0.1', 0), Handler) as http:
        thread = Thread(target=http.serve_forever, daemon=True)
        thread.start()
        try:
            yield f'http://127.0.0.1:{http.server_port}', login, Path(server['ROOT'])
        finally:
            http.shutdown()
            thread.join()
            report['bets_unchanged'] = bets.read_bytes() == seed


def read_after(page, endpoint, action):
    with page.expect_response(lambda r: api_path(r.url) == endpoint
                              and r.request.method == 'GET') as wait:
        action()
    reply = wait.value
    payload = reply.json()
    assert reply.ok and payload['Status'] == 1, endpoint
    return reply, payload['Data']


class Resources:
    def __init__(self, page, origin, report):
        self.origin = origin
        self.events = report['iframe_resources'] = []
        self.timeline = report['iframe_timeline'] = []
        self.blocked = report['blocked'] = []
        self.errors = report['page_errors'] = []
        self.assets = {}
        self.pending = set()
        self.frames = {}
        self.requests = {}
        self.started = time.monotonic_ns()
        self.phase = 'shell'
        page.context.route('**/*', self.guard)
        page.on('request', self.request)
        page.on('response', self.response)
        page.on('requestfinished', self.done)
        page.on('requestfailed', self.failed)
        page.on('framenavigated', self.navigated)
        page.on('framedetached', self.detached)
        page.on('pageerror', lambda error: self.errors.append(type(error).__name__))

    def frame_state(self, frame):
        if frame not in self.frames:
            self.frames[frame] = {'frame_id': len(self.frames) + 1, 'commits_seen': 0,
                                  'latest_document_request_id': None}
        return self.frames[frame]

    def trace(self, event, frame, **fields):
        self.timeline.append({'event': event, 'phase': self.phase,
                              'elapsed_us': (time.monotonic_ns() - self.started) // 1000,
                              **(self.frame_state(frame) if frame is not None else {}), **fields})

    def local_target(self, url):
        if not url.startswith(self.origin + '/'):
            return {}
        target = {'path': path(url)}
        game = params(url).get('gameid', [''])[0]
        if re.fullmatch(r'[0-9]{4}', game):
            target['game_id'] = int(game)
        return target

    def navigated(self, frame):
        if frame.name == 'ifr_main' or frame in self.frames:
            self.frame_state(frame)['commits_seen'] += 1
            self.trace('frame_navigated', frame, **self.local_target(frame.url))

    def detached(self, frame):
        if frame in self.frames:
            self.trace('frame_detached', frame)

    def guard(self, route):
        request = route.request
        if not request.url.startswith(self.origin + '/'):
            host = urlsplit(request.url).hostname
            kind = 'external_speed_probe' if host in {'www.baidu.com', 'www.hinet.net'} else 'external_blocked'
            self.blocked.append(kind)
            route.abort()
        elif request.method != 'GET':
            self.blocked.append('business_write_blocked')
            route.abort()
        else:
            route.continue_()

    def request(self, request):
        target = self.local_target(request.url)
        if not target or not (
                request.resource_type in {'document', 'image', 'font', 'stylesheet', 'script'}
                or target['path'].startswith(('/Htmls/', '/g/Htmls/'))):
            return
        try:
            frame = request.frame
        except Error:
            # Playwright may emit the navigation request before its Frame exists.
            previous = self.requests.get(request.redirected_from)
            self.trace('resource_frame_unavailable', None, **target, kind=request.resource_type,
                       redirected_from_id=previous[0] if previous else None)
            return
        if frame.name != 'ifr_main':
            return
        self.pending.add(request)
        request_id = len(self.requests) + 1
        self.requests[request] = (request_id, frame)
        previous = self.requests.get(request.redirected_from)
        if request.resource_type == 'document':
            self.frame_state(frame)['latest_document_request_id'] = request_id
        self.trace('request', frame, **target, request_id=request_id, kind=request.resource_type,
                   redirected_from_id=previous[0] if previous else None)

    def response(self, response):
        request = response.request
        if request not in self.pending:
            return
        target = path(response.url)
        mime = response.headers.get('content-type', '').split(';')[0]
        status = response.status
        kind = request.resource_type
        mime_pattern = (ASSETS[target][1] if target in ASSETS else {
            'image': r'^image/', 'stylesheet': r'^text/css$', 'script': r'javascript$',
            'font': r'^(font/|application/(font-|x-font-|octet-stream))',
        }.get(kind))
        result = 'local_missing' if status == 404 else 'local_http_error' if status >= 400 else (
            'local_mime_mismatch' if mime_pattern and status < 300 and not re.search(mime_pattern, mime)
            else 'local_ok')
        request_id, frame = self.requests[request]
        self.trace('response', frame, request_id=request_id, http=status, mime=mime)
        self.events.append({'phase': self.phase, 'path': target, 'kind': kind, 'request_id': request_id,
                            'http': status, 'mime': mime, 'classification': result})
        if (target in ASSETS and result == 'local_ok' and self.phase != 'decode'
                and params(frame.url).get('gameid') == [str(GAME)]):
            self.assets.setdefault(target, response)

    def done(self, request):
        if request in self.pending:
            request_id, frame = self.requests[request]
            self.trace('request_finished', frame, request_id=request_id)
            self.pending.remove(request)

    def failed(self, request):
        if request in self.pending:
            request_id, frame = self.requests[request]
            raw = request.failure
            code = raw if raw and re.fullmatch(r'net::ERR_[A-Z0-9_]+', raw) else None
            reason = ('browser_abort' if code == 'net::ERR_ABORTED' else
                      'network_error' if code else 'unclassified')
            fields = {'request_id': request_id, 'failure_code': code, 'failure_kind': reason}
            self.trace('request_failed', frame, **fields)
            self.events.append({'phase': self.phase, 'path': path(request.url),
                                'kind': request.resource_type,
                                'classification': 'local_request_failed', **fields})
            self.pending.remove(request)


def capture(origin, login, webroot, out, report):
    with sync_playwright() as playwright, playwright.chromium.launch() as browser:
        context = browser.new_context(viewport=VIEWPORT, service_workers='block')
        page = context.new_page()
        page.set_default_timeout(10000)
        report['browser'] = browser.version
        resources = Resources(page, origin, report)
        report['stage'] = 'fixture_login'
        reply = context.request.post(origin + LOGIN, form={'Info': login}, max_redirects=0)
        assert reply.ok and reply.json()['Status'] == 1
        page.goto(origin + '/App/Index', wait_until='domcontentloaded')
        agreement = page.locator('.fn-agree:visible')
        if agreement.count():
            agreement.first.click()
        report['stage'] = resources.phase = 'game_entry'
        with page.expect_response(lambda r: api_path(r.url) == '/Company/RedirectToGame'
                                  and params(r.url).get('gameid') == [str(GAME)]) as redirect:
            page.locator(f'#lottery_list a.item[gameid="{GAME}"]').click()
        assert redirect.value.status == 302
        page.wait_for_function("""id => {
            const frame = document.querySelector('#ifr_main')?.contentWindow;
            return frame?.document.readyState === 'complete'
                && new URL(frame.location.href).searchParams.get('GameId') === String(id);
        }""", arg=GAME)
        frame = page.frame_locator('#ifr_main')
        report['stage'] = resources.phase = 'monitor'
        request, data = read_after(page, '/Monitor/GetPageInit',
                                   page.locator('#nav a[name="monitor"]').first.click)
        runtime = frame.locator('body').evaluate('() => [Global.GameId, Global.GameType, Global.Level]')
        current = data['MainData']['CurrentPeriod']
        assert runtime[:2] == [GAME, 4] and params(request.url)['link'] == ['zhengh']
        assert str(current['PeriodNo']) == report['period'] and current['IsOpened']
        assert len(data['MainData']['OddsData']) == 52
        report.update(game=GAME, game_type=runtime[1], shell_level=runtime[2],
                      period_status=current['PeriodStatus'], is_open=current['IsOpened'])
        panel = frame.locator('#monitor')
        expect(panel.locator('tr[name="betno"]')).to_have_count(52)
        detail = frame.locator('#betdetail')
        dialog = frame.locator('.layui-layer').filter(has=detail)
        report['pages'] = []
        for index, click, ids in (
                (1, panel.locator(f'tr[name="betno"][id="{BET_NO}"] a.fn-view-detail').click,
                 list(range(923001, 923021))),
                (2, detail.locator('.btn-next').click, [923021])):
            report['stage'] = resources.phase = f'detail_page_{index}'
            request, data = read_after(page, DETAIL, click)
            assert params(request.url)['betno'] == [str(BET_NO)]
            assert params(request.url)['action'] == ['monitor.detail']
            assert params(request.request.headers['referer'])['gameid'] == [str(GAME)]
            assert [row['BetId'] for row in data['BetList']] == ids
            assert data['RecordCount'] == 21 and data['Condition']['PageIndex'] == index
            expect(dialog.locator('.layui-layer-title')).to_have_text('\u6ce8\u5355\u5217\u8868')
            expect(detail.locator('tbody tr td:first-child')).to_have_text([str(i) for i in ids])
            expect(detail.locator('.pageindex')).to_have_text(str(index))
            expect(detail.locator('.pagecount')).to_have_text('2')
            expect(detail.locator('.recordcount')).to_have_text('21')
            if index == 1:
                expect(dialog.locator('.layui-layer-close')).to_be_visible()
                assert '/g' + LAYER + 'icon.png' in resources.assets, 'icon not loaded by iframe'
                resources.phase = 'decode'
                report['decode'] = decode_dialog(dialog)
                resources.phase = report['stage']
            filename = f'detail-dialog-page{index}.png'
            dialog.screenshot(path=out / filename, animations='disabled')
            box = dialog.bounding_box()
            report['pages'].append({'page': index, 'rows': len(ids), 'http': request.status,
                                    'screenshot': filename, 'width': box['width'], 'height': box['height']})
        report['stage'] = 'resource_checks'
        report['assets'] = {}
        for target, (local, _) in ASSETS.items():
            # These responses must have come from the iframe loader, not an audit fetch.
            response = resources.assets[target]
            body = response.body()
            assert response.status == 200 and body == (webroot / local.lstrip('/')).read_bytes(), target
            report['assets'][target] = {'bytes': len(body), 'sha256': sha(body), 'http': response.status}
        dialog.locator('.layui-layer-close').click()
        expect(detail).not_to_be_visible()
        expect(panel.locator('tr[name="betno"]')).to_have_count(52)
        expect(panel.locator('.subnav a.on')).to_contain_text('\u6574\u5408')
        report['closed_and_returned'] = True
        report['pending_iframe_resources'] = len(resources.pending)
        report['natural_font_requests'] = sum(e.get('kind') == 'font' and e['phase'] != 'decode'
                                              for e in resources.events)
        assert not resources.errors and not resources.pending
        assert not any(kind != 'external_speed_probe' for kind in resources.blocked)
        assert all(row['classification'] == 'local_ok' for row in resources.events)


def decode_dialog(dialog):
    result = dialog.evaluate(r"""async el => {
        const close = el.querySelector('.layui-layer-close');
        const style = getComputedStyle(close);
        const url = style.backgroundImage.match(/^url\(["']?(.*?)["']?\)$/)?.[1];
        if (!url || new URL(url).origin !== location.origin) throw Error('missing local close icon');
        const img = new Image();
        img.src = url;
        await img.decode();
        const images = [...el.querySelectorAll('img')];
        const decodes = await Promise.allSettled(images.map(item => item.decode()));
        await document.fonts.ready;
        const rect = close.getBoundingClientRect();
        return {icon_path: new URL(url).pathname, natural_width: img.naturalWidth,
            natural_height: img.naturalHeight, background_position: style.backgroundPosition,
            close_width: rect.width, close_height: rect.height, dom_images: images.length,
            image_failures: decodes.filter(x => x.status === 'rejected').length,
            fonts_ready: document.fonts.status === 'loaded',
            font_failures: [...document.fonts].filter(f => f.status === 'error').length};
    }""")
    assert result['icon_path'] == '/g' + LAYER + 'icon.png'
    assert result['natural_width'] > 0 and result['natural_height'] > 0
    assert result['close_width'] > 0 and result['close_height'] > 0
    assert result['fonts_ready'] and not result['image_failures'] and not result['font_failures']
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path, help='New evidence directory')
    args = parser.parse_args()
    if not __debug__ or {name for _, name in socket.if_nameindex()} != {'lo'}:
        parser.error('requires enabled assertions and a private loopback-only network namespace')
    if any(key.startswith(('DAXIN_', 'PYTHONPATH')) for key in os.environ):
        parser.error('run with a clean environment (env -i)')
    revision = git('rev-parse', 'HEAD').decode().strip()
    trees = git('rev-parse', *(f'{revision}:{item}' for item in SOURCES))
    if trees != git('rev-parse', *(f'{BASE}:{item}' for item in SOURCES)):
        parser.error('product trees differ from the approved base')
    args.out.mkdir()
    report = {'ticket': 'RIZ-1307', 'role': 'admin (synthetic)', 'base': BASE,
              'revision': revision, 'driver_sha256': sha(Path(__file__).read_bytes()),
              'source_trees': dict(zip(SOURCES, trees.decode().splitlines())),
              'viewport': VIEWPORT, 'clock_utc': CLOCK.isoformat(),
              'upstream': 'not contacted', 'passed': False}
    try:
        with TemporaryDirectory(prefix='riz1307-') as directory:
            with private_fixture(Path(directory), revision, report) as (origin, login, webroot):
                capture(origin, login, webroot, args.out, report)
        assert not report['server_denied'] and report['bets_unchanged']
        report.pop('stage')
        report['passed'] = True
    except (AssertionError, Error, KeyError, OSError) as error:
        report['error'] = type(error).__name__
        report['failed_at'] = [f'{frame.name}:{frame.lineno}' for frame in extract_tb(error.__traceback__)
                               if frame.filename == __file__]
        return 1
    finally:
        (args.out / 'result.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
