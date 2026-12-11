#!/usr/bin/env python3
"""RIZ-1307: capture read-only, local group1 visual/resource evidence."""
import argparse
import json
import math
import re
import subprocess
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

import h5_e5_visual_lib as h5
from verify_admin_2001_interactions import game_frame, login

ROOT = Path(__file__).resolve().parents[1]
PC = {'width': 1650, 'height': 950}
MOBILE = {'width': 430, 'height': 900}
SURFACES = {
    'admin': (18182, 'admin shell', 'daxin-frontend', PC),
    'agent-pc': (18183, 'agent', 'daxin-agent', PC),
    'member-pc': (18184, 'member', 'daxin-member', PC),
    'member-h5': (18184, 'member', 'daxin-member', MOBILE),
}
STATIC = {'stylesheet', 'script', 'font', 'image'}
PROBES = {'www.baidu.com', 'www.hinet.net', '127.0.0.1'}
LOCAL_PROBE = '/Htmls/net-test.html'
BOOT_POST = {'/member/dologin', '/h5/member/dologin', '/app/testspeed',
             '/member/agree', '/member/doagree'}
WRITE = ('add', 'cancel', 'change', 'create', 'delete', 'dobet', 'fastclose', 'fastopen',
         'remove', 'reset', 'restore', 'save', 'set', 'update')


def path(url):
    return re.sub(r'/\(S\([^/]+\)\)', '', urlsplit(url).path, flags=re.I).rstrip('/') or '/'


def template(url):
    return '/htmls/' in path(url).lower() or path(url).lower().endswith(('.html', '.htm'))


def mime_ok(kind, mime):
    if kind == 'image':
        return mime.startswith('image/')
    if kind == 'font':
        return mime.startswith('font/') or mime in {
            'application/octet-stream', 'application/font-woff', 'application/x-font-ttf',
            'application/vnd.ms-fontobject',
        }
    if kind == 'stylesheet':
        return mime == 'text/css'
    if kind == 'script':
        return mime in {'application/javascript', 'text/javascript', 'application/x-javascript'}
    return True


class Resources:
    def __init__(self, page, origin, endpoint_root):
        self.origin = urlsplit(origin).netloc
        self.phase = 'entry'
        self.endpoint_root = ROOT / endpoint_root
        self.rows = []
        self.blocked = []
        self.pending = set()
        self.period_responses = []
        self.page_errors = Counter()
        page.on('request', self.on_request)
        page.on('requestfinished', lambda request: self.pending.discard(request))
        page.on('response', self.response)
        page.on('requestfailed', self.failed)
        page.on('pageerror', lambda error: self.page_errors.update([self.phase]))
        page.route('**/*', self.guard)

    def tracked(self, request):
        return (request.resource_type in STATIC | {'document'} or
                template(request.url) or
                path(request.url).lower().endswith(('/getresultlist', '/getdrawresults')))

    def on_request(self, request):
        if (self.tracked(request) and path(request.url) != LOCAL_PROBE and
                urlsplit(request.url).netloc == self.origin):
            self.pending.add(request)

    def guard(self, route):
        request = route.request
        u = urlsplit(request.url)
        if u.netloc != self.origin:
            return route.abort()
        endpoint = path(request.url).lower()
        if ((request.method not in ('GET', 'HEAD') and
             not (self.phase == 'entry' and endpoint in BOOT_POST)) or
                (request.resource_type in {'xhr', 'fetch', 'document'} and
                 endpoint.rsplit('/', 1)[-1].startswith(WRITE) and not template(request.url))):
            self.blocked.append({'phase': self.phase, 'method': request.method, 'path': path(request.url)})
            return route.abort()
        return route.continue_()

    def response(self, response):
        request = response.request
        if (urlsplit(response.url).netloc == self.origin and request.resource_type in {'xhr', 'fetch'} and
                path(response.url).lower().endswith(('/getbetdata', '/getperioddata', '/getstatus'))):
            self.period_responses.append(response)
        if not self.tracked(request):
            return
        mime = response.headers.get('content-type', '').split(';', 1)[0].strip().lower()
        status = response.status
        label = 'local_ok'
        if path(response.url) == LOCAL_PROBE and status < 400:
            label = 'local_speed_probe'
        elif status == 404:
            # The server recognizes this exact historical upstream 404 stub.
            fp = self.endpoint_root / 'webroot' / path(response.url).lstrip('/')
            stub = fp.is_file() and fp.stat().st_size == 934
            if stub:
                stub = sha256(fp.read_bytes()).hexdigest() == (
                    '80336972220ab12c30531bf3c2141dd7f03c4a39d3a342136cd735a6a0e19da1')
            label = 'upstream_404_stub' if stub else 'local_missing'
        elif status >= 400:
            label = 'local_http_error'
        elif status < 300 and not mime_ok(request.resource_type, mime):
            label = 'local_mime_mismatch'
        self.record(request, label, status=status, mime=mime)

    def failed(self, request):
        self.pending.discard(request)
        if not self.tracked(request):
            return
        u = urlsplit(request.url)
        if u.netloc != self.origin:
            label = ('external_speed_probe' if self.phase == 'entry' and u.hostname in PROBES
                     else 'external_blocked_not_checked')
        elif path(request.url) == LOCAL_PROBE and request.failure == 'net::ERR_ABORTED':
            label = 'local_speed_probe'
        else:
            label = ('local_abort' if request.failure == 'net::ERR_ABORTED'
                     else 'local_request_failed')
        self.record(request, label)

    def classify_reloads(self):
        seen_ok = set()
        for row in reversed(self.rows):
            key = row['frame'], row['path'], row['type']
            if row['class'] == 'local_ok' and (200 <= row['status'] < 300 or (
                    row['path'] == '/Company/RedirectToGame' and 300 <= row['status'] < 400)):
                seen_ok.add(key)
            elif row['class'] == 'local_abort' and key in seen_ok:
                row['class'] = 'local_reload_recovered'

    def record(self, request, label, **fields):
        u = urlsplit(request.url)
        try:
            frame = request.frame.name or 'shell'
        except Exception:
            frame = 'unavailable'
        self.rows.append({'phase': self.phase, 'frame': frame if frame in
                          {'shell', 'ifr_main', 'ifr_period_status', 'ifr_result'} else 'other',
                          'path': path(request.url) if u.netloc == self.origin else None,
                          'type': request.resource_type, 'class': label, **fields})

    def period(self):
        for response in reversed(self.period_responses):
            try:
                data = response.json()['Data']
                nested = data.get('CurrentPeriod') or {}
                period = data.get('CurrentPeriodNo') or nested.get('PeriodNo') or data.get('PeriodNo')
                if not re.fullmatch(r'\d{10,13}', str(period)):
                    continue
                flags = {k: source[k] for source in (data, nested)
                         for k in ('IsOpened', 'IsClosed', 'IsDrawed', 'IsSettled', 'PeriodStatus',
                                   'ActualCloseTime', 'EnabledStatus', 'IsPaused')
                         if isinstance(source.get(k), (int, bool))}
                if 'IsOpened' not in flags:
                    if flags.get('EnabledStatus', 1) != 1 or flags.get('IsPaused', 0) > 0:
                        flags['IsOpened'] = False
                    elif {'ActualCloseTime', 'EnabledStatus', 'IsPaused'} <= flags.keys():
                        flags['IsOpened'] = flags['ActualCloseTime'] > 0
                return {'number': str(period), 'flags': flags, 'source': path(response.url),
                        'observed_before_screenshot': True}
            except (ValueError, TypeError, KeyError, AttributeError):
                continue
        return {'number': None, 'flags': {}, 'source': None}


def settle(page, resources):
    for _ in range(20):
        page.wait_for_timeout(100)
        if not resources.pending:
            break
    return len(resources.pending)


def visual_state(frame):
    return frame.evaluate(r'''async () => {
        const visible = el => {
            const r = el.getBoundingClientRect();
            return r.width && r.height && r.top < innerHeight && r.bottom > 0 &&
              r.left < innerWidth && r.right > 0 && getComputedStyle(el).visibility === 'visible';
        };
        const images = [...document.images].filter(el => visible(el) && (el.src || el.currentSrc));
        const decoded = await Promise.all(images.map(el => Promise.race([
            el.decode().then(() => true, () => false), new Promise(r => setTimeout(() => r(false), 1000))
        ])));
        const fontsReady = await Promise.race([
            document.fonts.ready.then(() => true), new Promise(r => setTimeout(() => r(false), 1000))
        ]);
        const drawn = document.querySelector('.result tbody tr td, .result [class*="period"]');
        const resultTxt = drawn?.innerText.trim() ?? '';
        const empty = /暂无数据/.test(document.querySelector('.result')?.innerText ?? '');
        const version = String(window.VERSION ?? '');
        return {game: Number(window.Global?.GameId ?? 0), level: Number(window.Global?.Level ?? -1),
            client_asset_version: /^\d{6,18}(?:V\d{1,3})?$/.test(version) ? version : null,
            result_first_period: /^\d{10,13}$/.test(resultTxt) ? resultTxt : null,
            result_empty: empty,
            image_count: images.length, image_decode_failures: decoded.filter(x => !x).length,
            font_set_ready: fontsReady, failed_font_faces: [...document.fonts].filter(x => x.status === 'error').length};
    }''')


def result_sprite_state(frame, frame_visible_width):
    return frame.evaluate(r'''async width => {
        const visible = el => {
            const r = el.getBoundingClientRect();
            return r.width && r.height && r.top < innerHeight && r.bottom > 0 &&
                r.left < width && r.right > 0 && getComputedStyle(el).visibility === 'visible';
        };
        const balls = [...document.querySelectorAll('.result .ball-pk10')].filter(visible);
        const firstRow = balls[0]?.closest('tr');
        const first = balls.filter(el => el.closest('tr') === firstRow).slice(0, 11);
        const assets = new Map();
        const samples = first.map(el => {
            const style = getComputedStyle(el);
            const digitClass = [...el.classList].find(c => /^ball-(?:[1-9]|10)$/.test(c));
            const match = /^url\("([^"]+)"\)$/.exec(style.backgroundImage);
            const url = match && new URL(match[1]);
            const local = url?.origin === location.origin &&
                /^\/(?:(?:g|Areas\/H5)\/)?Images\/Default\/ball-pk10\.png$/.test(url.pathname);
            if (local) assets.set(url.pathname, url.href);
            return {
                digit: digitClass ? Number(digitClass.slice(5)) : null,
                asset: local ? url.pathname : null,
                position: style.backgroundPosition,
                size: style.backgroundSize,
            };
        });
        const decoded = await Promise.all([...assets].map(async ([path, url]) => {
            const img = new Image();
            img.src = url;
            const ok = await Promise.race([
                img.decode().then(() => true, () => false),
                new Promise(resolve => setTimeout(() => resolve(false), 2000)),
            ]);
            return {path, decoded: ok, width: img.naturalWidth, height: img.naturalHeight};
        }));
        const framesMatch = firstRow && samples.length === 10 &&
            new Set(samples.map(s => s.digit)).size === 10 &&
            samples.every(s => s.digit && s.asset && s.size === 'auto' &&
                s.position === `0px ${-(s.digit - 1) * 21}px`);
        const passed = Boolean(framesMatch && decoded.length === 1 &&
            decoded[0].decoded && decoded[0].width >= 20 && decoded[0].height >= 209);
        return {status: passed ? 'passed' : balls.length ? 'failed' : 'no_visible_balls',
            visible_count: balls.length, first_row: samples, assets: decoded};
    }''', frame_visible_width)


def h5_login(page, origin):
    page.goto(origin + '/H5/Member/Login?Token=x&device=1', wait_until='domcontentloaded')
    page.locator('input[name=account]').fill('huiyuan1111')
    page.locator('input[name=password]').fill('x')
    page.locator('#btn_submit').click()
    agree = page.locator('button.agree_btn')
    agree.wait_for()
    if page.locator('.notice .btn_close:visible').count():
        page.locator('.notice .btn_close:visible').first.click()
    agree.click()
    return h5.switch_game(page, 2001)


def capture(browser, surface, out):
    port, role, root, viewport = SURFACES[surface]
    origin = f'http://127.0.0.1:{port}'
    mobile = surface == 'member-h5'
    report = {'surface': surface, 'fixture_role': role, 'port': port, 'viewport': viewport,
              'device_scale_factor': 1, 'mobile': mobile, 'scenes': []}
    context = browser.new_context(viewport=viewport, device_scale_factor=1, is_mobile=mobile,
                                  has_touch=mobile, service_workers='block')
    page = context.new_page()
    page.set_default_timeout(7000)
    resources = Resources(page, origin, root)

    def shot(scene, frame):
        pending = settle(page, resources)
        state = visual_state(frame)
        shell = visual_state(page.main_frame)
        metrics = ('image_count', 'image_decode_failures', 'font_set_ready', 'failed_font_faces')
        box = page.locator('iframe#ifr_main').bounding_box()
        if not box:
            raise RuntimeError('missing visible game iframe')
        left, top = max(0, math.ceil(box['x'])), max(0, math.ceil(box['y']))
        right = min(viewport['width'], math.floor(box['x'] + box['width']))
        bottom = min(viewport['height'], math.floor(box['y'] + box['height']))
        clip = {'x': left, 'y': top, 'width': right - left, 'height': bottom - top}
        if scene == 'results':
            state['sprite_check'] = result_sprite_state(frame, right - box['x'])
            pending = settle(page, resources)
        filename = f'{surface}-{scene}.png'
        # Keep the result layout, but do not publish balance or recent ticket values.
        private = ['.myinfo #Credit', '.myinfo #Balance', '.myinfo #BetMoney', '#bd_betlist td',
                   '#bd_betitemlist', 'input[type=password]', 'input[name=SafeCode]']
        page.screenshot(path=str(out / filename), clip=clip, animations='disabled',
                        mask=[frame.locator(selector) for selector in private], mask_color='#b3b3b3')
        report['scenes'].append({'name': scene, 'game_state': state, 'period_at_capture': resources.period(),
                                 'shell_assets': {key: shell[key] for key in metrics},
                                 'pending_resources': pending, 'screenshot': filename,
                                 'iframe_box': box, 'viewport_clip': clip, 'masked_selectors': private,
                                 'comparison': 'unpaired'})

    try:
        if mobile:
            frame = h5_login(page, origin)
            report['authentication'] = 'login-reached-game'
        else:
            auth = login(page, origin, allow_fallback=False,
                         account='huiyuan1111' if surface == 'member-pc' else 'zzkk688888')
            report['authentication'] = auth['authentication_status']
            if report['authentication'] != 'dologin-reached-shell':
                raise RuntimeError('local login did not reach shell')
            frame = game_frame(page)
            if surface in ('admin', 'agent-pc'):
                resources.phase = 'period-context'
                with page.expect_response(lambda r: path(r.url).lower() == '/stat/getbetdata'):
                    page.locator('#nav a[name=stat]').click()
                game_frame(page).locator('#liability').wait_for()
        resources.phase = 'results'
        if mobile:
            h5.click_menu(frame, page, '开奖结果')
            frame.wait_for_function("location.hash.startsWith('#/result')")
        else:
            selector = '#nav a[href="#!result"]' if surface == 'member-pc' else '#nav a[name=result]'
            page.locator(selector).click()
            frame = game_frame(page)
            frame.wait_for_function("location.hash.startsWith('#!result')")
        frame.locator('.result').first.wait_for()
        if surface == 'member-pc':
            with page.expect_response(lambda r: path(r.url).lower() == '/app/getdrawresults'):
                frame.locator('#result input[type=submit]').click()
        shot('results', frame)
        if surface == 'admin':
            resources.phase = 'calendar'
            frame.locator('#result input[name=Date]').click()
            frame.locator('.date_selector:visible').wait_for()
            shot('calendar', frame)
    except Exception as exc:
        # Exception text from Playwright can contain page URLs and credentials.
        report['error'] = {'phase': resources.phase, 'type': type(exc).__name__}
    finally:
        context.close()
    resources.classify_reloads()
    counts = Counter(row['class'] for row in resources.rows)
    report.update(resource_counts=dict(counts), resource_events=resources.rows,
                  blocked_writes=resources.blocked, page_errors=dict(resources.page_errors))
    report['captured'] = bool(report['scenes']) and 'error' not in report
    report['passed'] = (report['captured'] and not resources.blocked and not resources.page_errors and
                        not any(counts[k] for k in ('local_missing', 'local_http_error',
                                                    'local_mime_mismatch', 'local_request_failed',
                                                    'local_abort')) and
                        all(s['game_state']['game'] == 2001 and not s['pending_resources'] and
                            (s['name'] != 'results' or
                             s['game_state']['sprite_check']['status'] == 'passed' or
                             (s['game_state']['result_empty'] and
                              s['game_state']['sprite_check']['status'] == 'no_visible_balls')) and
                            all(a['font_set_ready'] and not a['image_decode_failures'] and
                                not a['failed_font_faces'] for a in (s['game_state'], s['shell_assets']))
                            for s in report['scenes']))
    return report


def git(*args):
    return subprocess.check_output(['git', '-C', str(ROOT), *args], text=True).strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--surface', choices=SURFACES, action='append')
    args = ap.parse_args()
    stamp = datetime.now(timezone.utc)
    out = ROOT / 'capture-evidence/local-verification/visual-resources-2001' / stamp.strftime('%Y%m%dT%H%M%S%fZ')
    out.mkdir(parents=True)
    reports = []
    selected = args.surface or SURFACES
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
        metadata = {'schema_version': 2, 'source': 'group1-local-sim', 'created_at': stamp.isoformat(),
                    'checkout': git('rev-parse', 'HEAD'), 'browser': browser.version,
                    'product_paths_dirty': bool(git('status', '--porcelain', '--',
                                                    'daxin-frontend', 'daxin-agent', 'daxin-member', 'shared')),
                    'runtime_build_verified': False}
        for surface in dict.fromkeys(selected):
            reports.append(capture(browser, surface, out))
            (out / 'result.json').write_text(
                json.dumps({**metadata, 'surfaces': reports}, ensure_ascii=False, indent=2), encoding='utf-8')
        browser.close()
    print(json.dumps({'out': str(out), 'surfaces': {s['surface']: s['passed'] for s in reports}}))
    return 0 if all(s['passed'] for s in reports) else 1


if __name__ == '__main__':
    raise SystemExit(main())
