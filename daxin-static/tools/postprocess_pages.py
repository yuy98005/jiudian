#!/usr/bin/env python3
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / 'site'
PAGES = SITE / 'pages'
SESSION_RE = re.compile(r'\(S\([^)]*\)\)')
TOKEN_RE = re.compile(r'(Token=)[A-Za-z0-9]{16,}', re.I)


def sanitize_html(text):
    text = SESSION_RE.sub('(S(session))', text)
    text = TOKEN_RE.sub(r'\1<masked>', text)
    text = re.sub(r'Global\.TOKEN\s*=\s*["\'][^"\']*["\']', 'Global.TOKEN = ""', text)
    text = re.sub(r'(var\s+SID\s*=\s*["\'])[^"\']*(["\'])', r'\1\2', text)
    text = re.sub(r'(ClientIp\s*:\s*["\'])[^"\']*(["\'])', r'\1\2', text)
    text = re.sub(r'(name=["\']__RequestVerificationToken["\'][^>]*value=["\'])[^"\']*', r'\1', text)
    return text


def patch_after_login_frames(path):
    if not path.exists():
        return 0
    text = path.read_text(encoding='utf-8', errors='replace')
    count = 0
    def repl(m):
        nonlocal count
        count += 1
        return m.group(1) + m.group(2) + f'/pages/frames/frame-{count:02d}.html' + m.group(2)
    text = re.sub(r'(<iframe\b[^>]*?\bsrc=)(["\'])(.*?)\2', repl, text)
    path.write_text(text, encoding='utf-8')
    return count


def strip_external_scripts(text):
    return re.sub(r'<script[^>]*src=(["\'])https?://(?!kkf2258\.net)[^>]*>\s*</script>', '', text)


def wire_navigation():
    wired = []

    entry = PAGES / '01-entry.html'
    if entry.exists():
        t = entry.read_text(encoding='utf-8', errors='replace')
        t = t.replace('action="/App/TestSpeed" method="post" target="_blank"',
                      'action="/pages/02-testspeed.html" method="get"')
        t = re.sub(r'<form([^>]*?)target="_blank"', r'<form\1', t)
        entry.write_text(t, encoding='utf-8')
        wired.append('entry->testspeed')

    speed = PAGES / '02-testspeed.html'
    if speed.exists():
        t = speed.read_text(encoding='utf-8', errors='replace')
        t = re.sub(r'href="javascript:void\(0\)"(?=[^>]*class="url")', 'href="/pages/03-login.html"', t)
        t = re.sub(r'(?<!<a )href="javascript:void\(0\)" class="url"', 'href="/pages/03-login.html" class="url"', t)
        speed.write_text(t, encoding='utf-8')
        wired.append('testspeed->login')

    login = PAGES / '03-login.html'
    if login.exists():
        t = login.read_text(encoding='utf-8', errors='replace')
        hook = ('<script>document.addEventListener("submit",function(e){'
                'e.preventDefault();location.href="/pages/04-after-login.html"},true)</script>')
        if '04-after-login.html' not in t:
            t = t.replace('</body>', hook + '</body>')
        login.write_text(t, encoding='utf-8')
        wired.append('login->afterlogin')

    for name in ('04-after-login.html', 'frames/frame-01.html', 'frames/frame-02.html'):
        p = PAGES / name
        if p.exists():
            t = p.read_text(encoding='utf-8', errors='replace')
            n = strip_external_scripts(t)
            if n != t:
                p.write_text(n, encoding='utf-8')
                wired.append('strip-external:' + name)

    return wired


def main():
    changed = 0
    for path in PAGES.rglob('*.html'):
        old = path.read_text(encoding='utf-8', errors='replace')
        new = sanitize_html(old)
        if new != old:
            path.write_text(new, encoding='utf-8')
            changed += 1
    frames = patch_after_login_frames(PAGES / '04-after-login.html')
    wired = wire_navigation()
    print(f'postprocess ok: sanitized={changed}, iframe_links={frames}, wired={wired}')
    return 0

if __name__ == '__main__':
    sys.exit(main())
