#!/usr/bin/env python3
"""按模板 use 属性抓懒加载模块 JS（静态文件，限速 1s/个）"""
import os, re, subprocess, time

ROOT = '/opt/workspaces/other-project/daxin-frontend/webroot'
HOSTS = {'': 'https://c2.gs2566762andapple.com', 'g/': 'https://2001c2.gs2566762andapple.com'}
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/150.0.0.0 Safari/537.36'

ok, miss, exist = 0, [], 0
for sub, host in HOSTS.items():
    uses = set()
    hdir = os.path.join(ROOT, sub, 'Htmls')
    for dirpath, _, files in os.walk(hdir):
        for f in files:
            if f.endswith('.html'):
                try:
                    txt = open(os.path.join(dirpath, f), encoding='utf-8', errors='ignore').read()
                    uses.update(re.findall(r'use="([A-Za-z0-9_/.]+)"', txt))
                except Exception:
                    pass
    print(sub or 'shell', len(uses), 'use-modules')
    for u in sorted(uses):
        dest = os.path.join(ROOT, sub, 'Scripts', u + '.js')
        if os.path.exists(dest):
            exist += 1
            continue
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        url = '%s/Scripts/%s.js' % (host, u)
        r = subprocess.run(['curl', '-s', '-o', dest, '-w', '%{http_code}', '--max-time', '15', '-k', '-H', 'User-Agent: ' + UA, url], capture_output=True, text=True)
        if r.stdout.strip() == '200' and os.path.getsize(dest) > 10:
            ok += 1
        else:
            if os.path.exists(dest):
                os.unlink(dest)
            miss.append((sub or 'shell', u))
        time.sleep(1)
print('ok', ok, 'exist', exist, 'miss', len(miss))
for m in miss[:20]: print('  miss', *m)
