#!/usr/bin/env python3
import argparse
import hashlib
import json
import mimetypes
import os
import posixpath
import re
import time
import urllib.parse
from pathlib import Path

from playwright.sync_api import sync_playwright

DEFAULT_OUT = Path(__file__).resolve().parents[1] / 'site'
STATIC_EXTS = {
    '.css', '.js', '.mjs', '.map', '.png', '.jpg', '.jpeg', '.gif', '.svg', '.ico',
    '.webp', '.woff', '.woff2', '.ttf', '.eot', '.otf', '.swf', '.mp3', '.mp4',
    '.html', '.htm'
}
TEXT_EXTS = {'.css', '.js', '.mjs', '.map', '.html', '.htm', '.txt', '.svg'}
PAGE_EXTS = {'.html', '.htm'}
COMMON_PLUGIN_PATHS = (
    '/Scripts/App/Libs/require.css.js',
    '/Scripts/App/Plugins/DatePicker/jquery.ui.min.js',
    '/Scripts/App/Plugins/DatePicker/jquery-ui.min.css',
    '/Scripts/App/Plugins/DatePicker/jquery-ui-timepicker.min.js',
    '/Scripts/App/Plugins/DatePicker/jquery-ui-timepicker.min.css',
    '/Scripts/App/Plugins/Autocomplete/jquery.autocomplete.min.js',
    '/Scripts/App/Plugins/Autocomplete/jquery.autocomplete.css',
    '/Scripts/App/Plugins/Calendar/jquery.calendar.js',
    '/Scripts/App/Plugins/Calendar/jquery.calendar.css',
    '/Scripts/App/Plugins/Sortable/sortable.min.js',
)
ALLOWED_HOST_SUFFIXES = (
    'kkf2258.net', 'hht1335.net', 'gs2566762andapple.com'
)
ASSET_RE = re.compile(
    r'["\']((?:(?:https?:)?//[^"\']+|/|\./|\.\./)?[^"\']+?\.(?:css|js|mjs|map|png|jpe?g|gif|svg|ico|webp|woff2?|ttf|eot|otf|swf|mp3|mp4|html?)(?:\?[^"\']*)?)["\']',
    re.I
)
HTML_REF_RE = re.compile(r'(?:src|href|data-src)=["\']([^"\']+)["\']', re.I)
CSS_URL_RE = re.compile(r'url\(\s*(["\']?)(.*?)\1\s*\)', re.I)
INCLUDE_RE = re.compile(r'#include\s+([A-Za-z0-9_./-]+)')
SESSION_RE = re.compile(r'\(S\([^)]*\)\)')
TOKEN_RE = re.compile(r'(Token=)[A-Za-z0-9]{16,}', re.I)
HEX_TOKEN_RE = re.compile(r'\b[A-Fa-f0-9]{64,}\b')


def env(name, default=None):
    v = os.environ.get(name)
    return v if v not in (None, '') else default


def mask_url(url):
    url = SESSION_RE.sub('(S(session))', url)
    url = TOKEN_RE.sub(r'\1<masked>', url)
    url = HEX_TOKEN_RE.sub('<hex-token>', url)
    return url


def safe_local_path(url):
    u = urllib.parse.urlsplit(url)
    path = urllib.parse.unquote(u.path or '/')
    path = SESSION_RE.sub('session', path)
    path = posixpath.normpath('/' + path.lstrip('/'))
    if path.endswith('/'):
        path += 'index.html'
    name = posixpath.basename(path)
    if '.' not in name:
        path += '.html'
    if u.query:
        stem, ext = posixpath.splitext(path)
        qhash = hashlib.sha1(u.query.encode()).hexdigest()[:8]
        path = f'{stem}__q-{qhash}{ext}'
    return u.netloc, path.lstrip('/')


def content_ext(url, content_type=''):
    path = urllib.parse.urlsplit(url).path
    ext = posixpath.splitext(path)[1].lower()
    if ext:
        return ext
    ctype = (content_type or '').split(';')[0].strip().lower()
    return mimetypes.guess_extension(ctype) or '.bin'


def sanitize_html(text):
    text = SESSION_RE.sub('(S(session))', text)
    text = TOKEN_RE.sub(r'\1<masked>', text)
    text = re.sub(r'Global\.TOKEN\s*=\s*["\'][^"\']*["\']', 'Global.TOKEN = ""', text)
    text = re.sub(r'(var\s+SID\s*=\s*["\'])[^"\']*(["\'])', r'\1\2', text)
    text = re.sub(r'(ClientIp\s*:\s*["\'])[^"\']*(["\'])', r'\1\2', text)
    text = re.sub(r'(name=["\']__RequestVerificationToken["\'][^>]*value=["\'])[^"\']*', r'\1', text)
    return text


def rewrite_page_urls(text, source_url, frame_map=None):
    u = urllib.parse.urlsplit(source_url)
    host = u.netloc

    def repl(match):
        ref = match.group(1)
        if ref.startswith(('javascript:', 'mailto:', 'tel:', 'data:', '#')):
            return match.group(0)
        abs_url = urllib.parse.urljoin(source_url, ref)
        au = urllib.parse.urlsplit(abs_url)
        if au.netloc and not au.netloc.endswith(ALLOWED_HOST_SUFFIXES):
            return match.group(0)
        if frame_map and abs_url in frame_map:
            return match.group(0).replace(ref, frame_map[abs_url])
        if not static_candidate(abs_url):
            return match.group(0)
        _, local = safe_local_path(abs_url)
        return match.group(0).replace(ref, f'/assets/{au.netloc}/{local}')

    text = HTML_REF_RE.sub(repl, text)
    return text


def rewrite_css_urls(text, css_url):
    def repl(match):
        ref = match.group(2).strip()
        if not ref or ref.startswith(('data:', 'javascript:', '#')):
            return match.group(0)
        abs_url = urllib.parse.urljoin(css_url, ref)
        au = urllib.parse.urlsplit(abs_url)
        if not au.netloc.endswith(ALLOWED_HOST_SUFFIXES):
            return match.group(0)
        _, local = safe_local_path(abs_url)
        return f'url(/assets/{au.netloc}/{local})'
    return CSS_URL_RE.sub(repl, text)


def static_candidate(url):
    path = urllib.parse.urlsplit(url).path
    return content_ext(url) in STATIC_EXTS or path.startswith('/Htmls/')


def extract_refs(text, base_url):
    refs = set()
    for regex in (HTML_REF_RE, ASSET_RE):
        for m in regex.finditer(text):
            ref = m.group(1).strip()
            if not ref or ref.startswith(('javascript:', 'mailto:', 'tel:', 'data:', '#')) or '{{' in ref or '}}' in ref:
                continue
            if ref.startswith('css!'):
                ref = ref[4:]
            if ref.endswith('?v='):
                continue
            url = urllib.parse.urljoin(base_url, ref)
            if static_candidate(url):
                refs.add(url)
    for m in CSS_URL_RE.finditer(text):
        ref = m.group(2).strip()
        if not ref or ref.startswith(('data:', 'javascript:', '#')) or '{{' in ref or '}}' in ref:
            continue
        url = urllib.parse.urljoin(base_url, ref)
        if static_candidate(url):
            refs.add(url)
    for m in INCLUDE_RE.finditer(text):
        inc = m.group(1)
        if not inc.endswith('.html'):
            inc += '.html'
        refs.add(urllib.parse.urljoin(base_url, '/Htmls/' + inc.lstrip('/')))
    return refs


def allowed_url(url):
    u = urllib.parse.urlsplit(url)
    return u.scheme in ('http', 'https') and any(u.netloc.endswith(s) for s in ALLOWED_HOST_SUFFIXES)


def norm_url(url):
    u = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit((u.scheme, u.netloc, u.path, u.query, ''))


class Mirror:
    def __init__(self, args):
        self.args = args
        self.out = Path(args.out).resolve()
        self.pages_dir = self.out / 'pages'
        self.frames_dir = self.pages_dir / 'frames'
        self.assets_dir = self.out / 'assets'
        self.meta_dir = self.out / '_meta'
        for d in (self.pages_dir, self.frames_dir, self.assets_dir, self.meta_dir):
            d.mkdir(parents=True, exist_ok=True)
        self.visited = set()
        self.pending = []
        self.saved = []
        self.errors = []
        self.page_records = []
        self.asset_count = 0
        self.page_count = 0

    def enqueue(self, url):
        url = norm_url(url)
        if not allowed_url(url) or not static_candidate(url) or url in self.visited or url in self.pending:
            return
        self.pending.append(url)

    def sleep_for(self, url):
        ext = content_ext(url)
        time.sleep(self.args.page_delay if ext in PAGE_EXTS else self.args.asset_delay)

    def save_page(self, name, url, html, frame_map=None):
        html = sanitize_html(html)
        html = rewrite_page_urls(html, url, frame_map=frame_map)
        path = self.pages_dir / name
        path.write_text(html, encoding='utf-8')
        self.page_records.append({'name': name, 'url': mask_url(url), 'file': str(path.relative_to(self.out))})
        print('PAGE', name, mask_url(url), '->', path.relative_to(self.out))

    def save_frame(self, idx, frame):
        try:
            raw_html = frame.content()
            url = frame.url
            name = f'frame-{idx:02d}.html'
            for ref in extract_refs(raw_html, url):
                self.enqueue(ref)
            html = sanitize_html(raw_html)
            html = rewrite_page_urls(html, url)
            path = self.frames_dir / name
            path.write_text(html, encoding='utf-8')
            self.page_records.append({'name': f'frames/{name}', 'url': mask_url(url), 'file': str(path.relative_to(self.out))})
            print('FRAME', idx, mask_url(url), '->', path.relative_to(self.out))
        except Exception as e:
            self.errors.append({'frame': idx, 'url': mask_url(getattr(frame, 'url', '')), 'error': str(e)})

    def fetch(self, request, url):
        self.sleep_for(url)
        try:
            res = request.get(url, timeout=self.args.timeout * 1000)
            status = res.status
            body = res.body()
            headers = {k.lower(): v for k, v in res.headers.items()}
            return status, headers, body, res.url
        except Exception as e:
            return None, {}, str(e).encode(), url

    def fetch_pending(self, request, mobile_request=None):
        while self.pending and self.asset_count < self.args.max_assets:
            url = self.pending.pop(0)
            if url in self.visited:
                continue
            self.visited.add(url)
            self.asset_count += 1
            use_request = request
            if mobile_request and urllib.parse.urlsplit(url).netloc.endswith(('kkf2258.net', 'hht1335.net')):
                use_request = mobile_request
            status, headers, body, final_url = self.fetch(use_request, url)
            if status is None or status >= 400 or not allowed_url(final_url):
                self.errors.append({'url': mask_url(url), 'status': status, 'final_url': mask_url(final_url)})
                continue
            host, local = safe_local_path(final_url)
            ext = content_ext(final_url, headers.get('content-type', ''))
            if ext not in STATIC_EXTS and not local.endswith(('.js', '.css', '.html')):
                continue
            path = self.assets_dir / host / local
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body)
            self.saved.append({'url': mask_url(final_url), 'file': str(path.relative_to(self.out)), 'bytes': len(body), 'status': status})
            if ext in TEXT_EXTS:
                try:
                    text = body.decode('utf-8-sig')
                except UnicodeDecodeError:
                    text = body.decode('utf-8', errors='replace')
                if ext == '.css':
                    path.write_text(rewrite_css_urls(text, final_url), encoding='utf-8')
                for ref in extract_refs(text, final_url):
                    self.enqueue(ref)
            print('ASSET', status, mask_url(final_url), '->', path.relative_to(self.out), len(body))

    def collect_dom_refs(self, page):
        try:
            refs = page.evaluate('''() => Array.from(document.querySelectorAll('[src],[href],[data-src]')).map(e => e.src || e.href || e.getAttribute('data-src')).filter(Boolean)''')
            for ref in refs:
                self.enqueue(ref)
        except Exception as e:
            self.errors.append({'dom_refs': mask_url(page.url), 'error': str(e)})

    def seed_common_assets(self, host):
        if not host.endswith(ALLOWED_HOST_SUFFIXES):
            return
        for path in COMMON_PLUGIN_PATHS:
            self.enqueue(f'https://{host}{path}')

    def run(self):
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=self.args.headless)
            mobile = browser.new_context(
                user_agent='Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1',
                viewport={'width': 390, 'height': 844},
                ignore_https_errors=True,
            )
            desktop = browser.new_context(
                user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/150.0.0.0 Safari/537.36',
                viewport={'width': 1366, 'height': 900},
                ignore_https_errors=True,
            )
            try:
                token, login_url = self.capture_entry(mobile)
                self.capture_login(desktop, login_url)
                self.fetch_pending(desktop.request, mobile.request)
            finally:
                self.write_manifest()
                browser.close()

    def capture_entry(self, context):
        page = context.new_page()
        page.goto(self.args.entry_url, wait_until='domcontentloaded', timeout=self.args.timeout * 1000)
        page.wait_for_timeout(800)
        self.save_page('01-entry.html', page.url, page.content())
        self.collect_dom_refs(page)
        page.locator('input[name="SafeCode"]').fill(self.args.safe_code)
        page.evaluate('''() => { const f=document.querySelector('form'); if (f) f.target='_self'; }''')
        time.sleep(self.args.page_delay)
        with page.expect_navigation(wait_until='domcontentloaded', timeout=self.args.timeout * 1000):
            page.locator('input[type="submit"]').click()
        page.wait_for_timeout(1200)
        self.save_page('02-testspeed.html', page.url, page.content())
        self.collect_dom_refs(page)
        data = page.evaluate('''() => ({token: window.token || (typeof token !== 'undefined' ? token : ''), urls: window.urls || (typeof urls !== 'undefined' ? urls : {})})''')
        hosts = []
        for key in ('2', '0', '1', '4'):
            if data.get('urls', {}).get(key):
                hosts = data['urls'][key]
                break
        if not hosts:
            for v in data.get('urls', {}).values():
                if isinstance(v, list) and v:
                    hosts = v; break
        if not data.get('token') or not hosts:
            raise RuntimeError('未能从测速页提取 Token/线路')
        host = hosts[1] if len(hosts) > 1 else hosts[0]
        login_url = f'https://{host}/Member/Login?Token={urllib.parse.quote(data["token"])}&device=0'
        page.close()
        return data['token'], login_url

    def capture_login(self, context, login_url):
        page = context.new_page()
        page.goto(login_url, wait_until='domcontentloaded', timeout=self.args.timeout * 1000)
        page.wait_for_timeout(800)
        self.save_page('03-login.html', page.url, page.content())
        self.collect_dom_refs(page)
        if page.locator('input[name="account"]').count():
            page.locator('input[name="account"]').fill(self.args.account)
            page.locator('input[name="password"]').fill(self.args.password)
            if page.locator('input[name="captcha"]').count() and page.locator('.captchaContent').is_visible():
                raise RuntimeError('登录页要求图形验证码，请人工处理后重跑')
            time.sleep(self.args.page_delay)
            page.locator('#btn_submit').click()
            page.wait_for_timeout(5000)
        frame_srcs = page.evaluate('''() => Array.from(document.querySelectorAll('iframe')).map(f => f.src)''')
        frame_map = {}
        for frame_no, src in enumerate(frame_srcs, start=1):
            frame_map[urllib.parse.urljoin(page.url, src)] = f'/pages/frames/frame-{frame_no:02d}.html'
        self.save_page('04-after-login.html', page.url, page.content(), frame_map=frame_map)
        self.collect_dom_refs(page)
        hosts = {urllib.parse.urlsplit(page.url).netloc}
        for idx, frame in enumerate(page.frames):
            hosts.add(urllib.parse.urlsplit(frame.url).netloc)
            if frame == page.main_frame:
                continue
            self.save_frame(idx, frame)
        for host in hosts:
            self.seed_common_assets(host)
        page.close()


    def write_manifest(self):
        manifest = {
            'created_at': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
            'entry_url': mask_url(self.args.entry_url),
            'page_delay_seconds': self.args.page_delay,
            'asset_delay_seconds': self.args.asset_delay,
            'pages': self.page_records,
            'assets': self.saved,
            'errors': self.errors,
            'counts': {'pages': len(self.page_records), 'assets': len(self.saved), 'errors': len(self.errors)}
        }
        (self.meta_dir / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
        self.write_index(manifest)

    def write_index(self, manifest):
        rows = []
        for p in manifest['pages']:
            rows.append(f'<li><a href="{p["file"]}">{p["name"]}</a> <code>{p["url"]}</code></li>')
        asset_rows = ''.join(f'<li><a href="{a["file"]}">{a["file"]}</a> <small>{a["bytes"]} bytes</small></li>' for a in manifest['assets'])
        html = f'''<!doctype html><meta charset="utf-8"><title>Static mirror</title>
<style>body{{font-family:system-ui,Arial;margin:24px;line-height:1.5}}code{{color:#666}}li{{margin:4px 0}}</style>
<h1>前端静态镜像</h1>
<p>页面 {manifest['counts']['pages']} 个，静态资源 {manifest['counts']['assets']} 个，错误 {manifest['counts']['errors']} 个。所有页面快照已去除会话 Token。</p>
<h2>页面快照</h2><ul>{''.join(rows)}</ul>
<h2>资源文件</h2><ul>{asset_rows}</ul>'''
        (self.out / 'index.html').write_text(html, encoding='utf-8')


def parse_args():
    ap = argparse.ArgumentParser(description='限速镜像前端静态资源（页面 5 秒/个，资源默认 1 秒/个）')
    ap.add_argument('--entry-url', default=env('MIRROR_ENTRY_URL', 'https://kkf2258.net'))
    ap.add_argument('--safe-code', default=env('MIRROR_SAFE_CODE'))
    ap.add_argument('--account', default=env('MIRROR_ACCOUNT'))
    ap.add_argument('--password', default=env('MIRROR_PASSWORD'))
    ap.add_argument('--out', default=env('MIRROR_OUT', str(DEFAULT_OUT)))
    ap.add_argument('--page-delay', type=float, default=float(env('MIRROR_PAGE_DELAY', '5')))
    ap.add_argument('--asset-delay', type=float, default=float(env('MIRROR_ASSET_DELAY', '1')))
    ap.add_argument('--timeout', type=int, default=int(env('MIRROR_TIMEOUT', '30')))
    ap.add_argument('--max-assets', type=int, default=int(env('MIRROR_MAX_ASSETS', '700')))
    ap.add_argument('--headed', action='store_true', help='调试时显示浏览器窗口')
    args = ap.parse_args()
    args.headless = not args.headed
    missing = [k for k in ('safe_code', 'account', 'password') if not getattr(args, k)]
    if missing:
        ap.error('缺少参数/环境变量: ' + ', '.join(missing))
    return args


if __name__ == '__main__':
    Mirror(parse_args()).run()
