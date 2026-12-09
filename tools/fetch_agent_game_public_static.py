#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""代理游戏子域公开静态证据抓取器。

边界：
- 不登录、不读取凭据、不访问业务 API；
- 只允许 /Scripts、/Styles、/Images、/Htmls 静态路径；
- 用 app.js 中的 /Htmls/*.html 字面量和 default.css 中的图片引用自动扩展；
- 对 HTML 模板递归解析 #include；
- 低速顺序请求，证据按 capture-evidence index.jsonl 格式保存。
"""
import argparse
import hashlib
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path('/opt/workspaces/other-project')
ALLOWED_PREFIXES = ('/Scripts/', '/Styles/', '/Images/', '/Htmls/')
SEEDS = [
    '/Scripts/app.js',
    '/Scripts/module.js',
    '/Styles/default.css',
    '/Scripts/App/Libs/jquery.js',
    '/Scripts/App/Plugins/Layer/theme/default/layer.css',
]
URL_RE = re.compile(r'(?:(?<!:)//)?/(?:Scripts|Styles|Images|Htmls)/[A-Za-z0-9_./-]+\.(?:js|css|png|gif|jpg|jpeg|html)')
CSS_URL_RE = re.compile(r'url\(([^)]+)\)')
INCLUDE_RE = re.compile(r'#include\s+([A-Za-z0-9_./-]+)')


def clean_static_path(raw):
    if not raw:
        return None
    u = raw.strip().strip('\'"')
    if u.startswith('//') or u.startswith('data:'):
        return None
    u = u.split('?', 1)[0].split('#', 1)[0]
    if not u.startswith('/'):
        # CSS 里通常是 ../Images/x 或 Images/x。
        if u.startswith('../'):
            u = u[3:]
        u = '/' + u
    if not u.startswith(ALLOWED_PREFIXES):
        return None
    if '..' in u or not re.match(r'^/(Scripts|Styles|Images|Htmls)/[A-Za-z0-9_./-]+\.(js|css|png|gif|jpg|jpeg|html)$', u):
        return None
    return u


def extract_refs(path, data):
    try:
        text = data.decode('utf-8-sig', errors='ignore')
    except Exception:
        return set()
    refs = set()
    for m in URL_RE.findall(text):
        p = clean_static_path(m)
        if p:
            refs.add(p)
    if path.endswith('.css'):
        for raw in CSS_URL_RE.findall(text):
            p = clean_static_path(raw)
            if p:
                refs.add(p)
    if path.endswith('.html'):
        for inc in INCLUDE_RE.findall(text):
            p = clean_static_path('/Htmls/' + inc + '.html')
            if p:
                refs.add(p)
    return refs


def fetch_one(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    try:
        with urllib.request.urlopen(req, timeout=18) as resp:
            return resp.status, resp.read(), resp.headers.get('Content-Type', ''), None
    except urllib.error.HTTPError as e:
        return e.code, e.read(), e.headers.get('Content-Type', ''), str(e)
    except Exception as e:
        return 0, b'', '', str(e)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--game', type=int, required=True)
    ap.add_argument('--line', default='b3')
    ap.add_argument('--delay', type=float, default=0.7)
    ap.add_argument('--out')
    args = ap.parse_args()

    host = '%d%s.zjs7769535andapple.com' % (args.game, args.line)
    out = Path(args.out) if args.out else ROOT / 'capture-evidence' / ('agent-%d-static-public-%s' % (args.game, args.line))
    bodies = out / 'bodies'
    bodies.mkdir(parents=True, exist_ok=True)
    rows = []
    seen = {}
    queue = list(dict.fromkeys(SEEDS))

    while queue:
        path = queue.pop(0)
        if path in seen:
            continue
        url = 'https://%s%s' % (host, path)
        status, data, ctype, err = fetch_one(url)
        sha = hashlib.sha256(data).hexdigest() if data else ''
        rec = {
            'kind': 'response', 'url': url, 'status': status, 'bytes': len(data),
            'content_type': ctype, 'ts': time.time(),
        }
        if data:
            fp = bodies / sha
            fp.write_bytes(data)
            rec.update({'sha256': sha, 'body_file': 'bodies/' + sha})
        if err:
            rec['error'] = err
        rows.append(rec)
        seen[path] = status
        print(status, path, len(data), flush=True)
        if status == 200 and path.endswith(('.js', '.css', '.html')):
            for ref in sorted(extract_refs(path, data)):
                if ref not in seen and ref not in queue:
                    queue.append(ref)
        time.sleep(args.delay)

    (out / 'index.jsonl').write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows), encoding='utf-8')
    summary = {
        'out': out.name, 'host': host, 'responses': len(rows),
        'ok': sum(1 for r in rows if r.get('status') == 200),
        'not_found': sum(1 for r in rows if r.get('status') == 404),
        'errors': sum(1 for r in rows if r.get('status') == 0),
    }
    (out / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
