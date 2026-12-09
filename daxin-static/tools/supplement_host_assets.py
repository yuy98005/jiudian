#!/usr/bin/env python3
import json
import sys
import time
import urllib.parse
from pathlib import Path

import requests

from mirror_frontend import (
    ALLOWED_HOST_SUFFIXES,
    COMMON_PLUGIN_PATHS,
    PAGE_EXTS,
    STATIC_EXTS,
    TEXT_EXTS,
    allowed_url,
    content_ext,
    extract_refs,
    mask_url,
    rewrite_css_urls,
    safe_local_path,
    static_candidate,
)

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / 'site'

SEED_PATHS = (
    '/Scripts/app.js?v=261028140000AFa',
    '/Scripts/module.js?v=261028140000AFa',
    '/Scripts/App/Libs/jquery.js?v=261028140000AFa',
    '/Scripts/Common/header.js',
    '/Styles/default.css?v=261028135742q4E',
    '/Scripts/App/Plugins/Layer/theme/default/layer.css?v=3.1.1',
) + COMMON_PLUGIN_PATHS


def norm_url(url):
    u = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit((u.scheme, u.netloc, u.path, u.query, ''))


def main(host, plugins_only=False):
    if not host.startswith('http'):
        host = 'https://' + host
    host = urllib.parse.urlsplit(host).netloc
    if not host.endswith(ALLOWED_HOST_SUFFIXES):
        raise SystemExit('host 不在允许范围: ' + host)
    page_delay = 5.0
    asset_delay = 1.0
    sess = requests.Session()
    sess.headers['User-Agent'] = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/150.0.0.0 Safari/537.36'
    pending = []
    visited = set()
    saved = []
    errors = []

    def enqueue(url):
        url = norm_url(url)
        if not allowed_url(url) or not static_candidate(url):
            return
        if urllib.parse.urlsplit(url).netloc != host:
            return
        if url not in visited and url not in pending:
            pending.append(url)

    seed_paths = COMMON_PLUGIN_PATHS if plugins_only else SEED_PATHS
    for path in seed_paths:
        enqueue(urllib.parse.urljoin('https://' + host, path))

    while pending:
        url = pending.pop(0)
        if url in visited:
            continue
        visited.add(url)
        ext = content_ext(url)
        time.sleep(page_delay if ext in PAGE_EXTS else asset_delay)
        try:
            r = sess.get(url, timeout=30)
        except Exception as e:
            errors.append({'url': mask_url(url), 'error': str(e)})
            continue
        if r.status_code >= 400:
            errors.append({'url': mask_url(url), 'status': r.status_code, 'final_url': mask_url(r.url)})
            continue
        h, local = safe_local_path(r.url)
        target = SITE / 'assets' / h / local
        target.parent.mkdir(parents=True, exist_ok=True)
        body = r.content
        target.write_bytes(body)
        saved.append({'url': mask_url(r.url), 'file': str(target.relative_to(SITE)), 'bytes': len(body), 'status': r.status_code})
        print('ASSET', r.status_code, mask_url(r.url), '->', target.relative_to(SITE), len(body))
        ext = content_ext(r.url, r.headers.get('content-type', ''))
        if ext in TEXT_EXTS:
            try:
                text = body.decode('utf-8-sig')
            except UnicodeDecodeError:
                text = body.decode('utf-8', errors='replace')
            if ext == '.css':
                target.write_text(rewrite_css_urls(text, r.url), encoding='utf-8')
            for ref in extract_refs(text, r.url):
                enqueue(ref)

    manifest_path = SITE / '_meta' / 'manifest.json'
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    else:
        manifest = {'pages': [], 'assets': [], 'errors': [], 'counts': {}}
    existing = {a.get('url') for a in manifest.get('assets', [])}
    manifest.setdefault('assets', []).extend(a for a in saved if a.get('url') not in existing)
    manifest.setdefault('errors', []).extend(errors)
    manifest['counts'] = {
        'pages': len(manifest.get('pages', [])),
        'assets': len(manifest.get('assets', [])),
        'errors': len(manifest.get('errors', [])),
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    print('supplement done', {'saved': len(saved), 'errors': len(errors), 'host': host})
    return 0 if not errors else 2

if __name__ == '__main__':
    if len(sys.argv) not in (2, 3):
        raise SystemExit('usage: supplement_host_assets.py <host> [--plugins-only]')
    sys.exit(main(sys.argv[1], plugins_only=len(sys.argv) == 3 and sys.argv[2] == '--plugins-only'))
