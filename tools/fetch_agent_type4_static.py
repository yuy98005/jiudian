#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""低速抓取 2300/type4 公开静态资源证据。

不登录、不读取凭据、不访问业务 API；只抓 CSS/include 已证明需要的静态文件。
"""
import hashlib
import json
import time
import urllib.request
from pathlib import Path

ROOT = Path('/opt/workspaces/other-project')
OUT = ROOT / 'capture-evidence/agent-2300-static-public-b3'
HOST = 'https://2300b3.zjs7769535andapple.com'
PATHS = [
    '/Htmls/Monitor/guide-monitor.html',
    '/Htmls/Setting/menu.html',
    '/Htmls/Stat/periodinfo.html',
    '/Images/Default/ball-k3.png',
    '/Images/Default/ball-sb.png',
    '/Images/Default/ico.png',
    '/Images/Default/btn-status.png',
    '/Images/Default/ico-backend.png',
    '/Images/Default/icon_refresh.png',
    '/Images/Default/ico-audio.gif',
    '/Images/Default/btn-backend.png',
    '/Images/Default/tongji.png',
    # 公开 HTML 模板：只静态 GET，不登录、不调用业务/敏感 API。
    '/Htmls/Account/list-holdsetting.html',
    '/Htmls/SetUserSafePassword/SetUserSafePassword.html',
    '/Htmls/Setting/betlimit.html',
    '/Htmls/Setting/blank.html',
    '/Htmls/Setting/odds.html',
    '/Htmls/Setting/oddsdrop.html',
    '/Htmls/Setting/oddsreduce.html',
    '/Htmls/Setting/oddsreduce2.html',
    '/Htmls/Setting/other.html',
    '/Htmls/Setting/sell.html',
    '/Htmls/domain.html',
    '/Htmls/Report/betpackagelist.html',
]


def main():
    bodies = OUT / 'bodies'
    bodies.mkdir(parents=True, exist_ok=True)
    rows = []
    for path in PATHS:
        url = HOST + path
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = resp.read()
                status = resp.status
                ctype = resp.headers.get('Content-Type', '')
        except urllib.error.HTTPError as e:
            data = e.read()
            sha = hashlib.sha256(data).hexdigest()
            fp = bodies / sha
            fp.write_bytes(data)
            rows.append({
                'kind': 'response', 'url': url, 'status': e.code, 'bytes': len(data),
                'sha256': sha, 'body_file': 'bodies/' + sha,
                'content_type': e.headers.get('Content-Type', ''), 'error': str(e), 'ts': time.time(),
            })
            time.sleep(0.7)
            continue
        except Exception as e:
            rows.append({'kind': 'response', 'url': url, 'status': 0, 'error': str(e), 'ts': time.time()})
            time.sleep(0.7)
            continue
        sha = hashlib.sha256(data).hexdigest()
        fp = bodies / sha
        fp.write_bytes(data)
        rows.append({
            'kind': 'response', 'url': url, 'status': status, 'bytes': len(data),
            'sha256': sha, 'body_file': 'bodies/' + sha, 'content_type': ctype,
            'ts': time.time(),
        })
        time.sleep(0.7)
    (OUT / 'index.jsonl').write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows), encoding='utf-8')
    print(json.dumps({'out': OUT.name, 'responses': len(rows), 'ok': sum(1 for r in rows if r.get('status') == 200)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
