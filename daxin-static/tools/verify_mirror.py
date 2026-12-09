#!/usr/bin/env python3
import json
import os
import re
import sys
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = Path(os.environ.get('MIRROR_OUT', ROOT / 'site')).resolve()
MANIFEST = SITE / '_meta' / 'manifest.json'

checks = []
errors = []

if not MANIFEST.exists():
    print(f'缺少 manifest: {MANIFEST}')
    sys.exit(1)

manifest = json.loads(MANIFEST.read_text(encoding='utf-8'))
pages = manifest.get('pages', [])
assets = manifest.get('assets', [])

checks.append(('页面快照数量 >= 4', len(pages) >= 4))
checks.append(('静态资源数量 > 20', len(assets) > 20))
checks.append(('剩余抓取错误均为上游 404 并已记录', all(e.get('status') == 404 for e in manifest.get('errors', []))))

asset_files = [p for p in SITE.rglob('*') if p.is_file()]
checks.append(('输出文件非空', len(asset_files) >= 20))

missing_links = []
for html_path in SITE.rglob('*.html'):
    rel = html_path.relative_to(SITE)
    text = html_path.read_text(encoding='utf-8', errors='replace')
    for m in re.finditer(r'(?:src|href)=["\'](/assets/[^"\']+)["\']', text):
        target = SITE / urllib.parse.unquote(m.group(1)).lstrip('/')
        if not target.exists():
            missing_links.append((str(rel), m.group(1)))
checks.append(('页面引用的本地资源都存在', not missing_links))

leaks = []
secret_values = [os.environ.get(k) for k in ('MIRROR_SAFE_CODE', 'MIRROR_ACCOUNT', 'MIRROR_PASSWORD')]
secret_values = [v for v in secret_values if v]
patterns = [
    ('明文凭据/安全码', None),
    ('Global.TOKEN 未脱敏', re.compile(r'Global\.TOKEN\s*=\s*["\'][^"\']+["\']')),
    ('Session ID 未脱敏', re.compile(r'\(S\((?!session\))')),
    ('URL Token 未脱敏', re.compile(r'Token=[A-Za-z0-9]{16,}', re.I)),
    ('CSRF Token 未脱敏', re.compile(r'name=["\']__RequestVerificationToken["\'][^>]*value=["\'][^"\']+["\']', re.I)),
]
for path in SITE.rglob('*'):
    if not path.is_file() or path.suffix.lower() not in ('.html', '.js', '.json', '.txt', '.css'):
        continue
    text = path.read_text(encoding='utf-8', errors='replace')
    for value in secret_values:
        if value and value in text:
            leaks.append((str(path.relative_to(SITE)), '明文凭据/安全码'))
    for name, pattern in patterns[1:]:
        if pattern.search(text):
            leaks.append((str(path.relative_to(SITE)), name))
checks.append(('快照/manifest 未泄露凭据或会话 Token', not leaks))

for name, ok in checks:
    print(('PASS' if ok else 'FAIL'), name)
if missing_links:
    print('缺失本地资源:')
    for item in missing_links[:30]: print(' ', item)
if leaks:
    print('敏感内容:')
    for item in leaks[:30]: print(' ', item)
if manifest.get('errors'):
    print('抓取错误:')
    for item in manifest['errors'][:30]: print(' ', item)
if not all(ok for _, ok in checks):
    sys.exit(1)
print('OK', {'pages': len(pages), 'assets': len(assets), 'files': len(asset_files)})
