#!/usr/bin/env python3
"""抓取懒加载模块 JS（纯静态文件，无需登录，限速 1s/个）"""
import os, re, subprocess, sys, time

ROOT = '/opt/workspaces/other-project/daxin-frontend/webroot'
HOSTS = {'shell': 'https://c2.gs2566762andapple.com', 'game': 'https://2001c2.gs2566762andapple.com'}
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/150.0.0.0 Safari/537.36'

def modules_from_htmls(base):
    out = []
    for dirpath, _, files in os.walk(base):
        for f in files:
            if f.endswith('.html'):
                rel = os.path.relpath(os.path.join(dirpath, f), base)
                out.append(rel[:-5])  # strip .html
    return sorted(set(out))

def fetch(host, rel, dest):
    if os.path.exists(dest):
        return 'exists'
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    url = '%s/Scripts/%s.js' % (host, rel)
    r = subprocess.run(['curl', '-s', '-o', dest, '-w', '%{http_code}', '--max-time', '15', '-k', '-H', 'User-Agent: ' + UA, url], capture_output=True, text=True)
    code = r.stdout.strip()
    if code != '200':
        if os.path.exists(dest):
            os.unlink(dest)
        return code
    return 'ok'

count = {'ok': 0, 'exists': 0, 'fail': 0}
# shell: webroot/Htmls -> webroot/Scripts; game: webroot/g/Htmls -> webroot/g/Scripts
for kind, sub in (('shell', ''), ('game', 'g/')):
    mods = modules_from_htmls(os.path.join(ROOT, sub, 'Htmls'))
    print(kind, len(mods), 'modules')
    for m in mods:
        # domain.html / info.html 等无对应模块 JS，抓也无妨（404 就跳过）
        dest = os.path.join(ROOT, sub, 'Scripts', m + '.js')
        res = fetch(HOSTS[kind], m, dest)
        count['ok' if res == 'ok' else 'exists' if res == 'exists' else 'fail'] += 1
        if res not in ('ok', 'exists'):
            print('  miss', kind, m, res)
        time.sleep(1)
print('done', count)
