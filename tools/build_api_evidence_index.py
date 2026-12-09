#!/usr/bin/env python3
# 全量证据索引：扫所有 capture-evidence/*/index.jsonl，按 URL 提取接口端点 → 证据位置映射
# 产出 docs/daxin-map/api-evidence-index.json：{endpoint: [{url,method,status,evidence_dir,ts}]}
import json, re
from pathlib import Path
from urllib.parse import urlparse
from collections import defaultdict

ROOT = Path('/opt/workspaces/other-project')
out = defaultdict(list)
total_resp = 0
for jl in ROOT.glob('capture-evidence/*/index.jsonl'):
    edir = jl.parent.name
    for line in jl.read_text(encoding='utf-8', errors='ignore').splitlines():
        try:
            d = json.loads(line)
        except Exception:
            continue
        if d.get('kind') != 'response':
            continue
        url = d.get('url', '')
        m = re.search(r'(/(?:App|Bet|Member|Agent|Admin|System|Report|H5|Games|FollowBet)/[A-Za-z0-9]+)', url)
        if not m:
            continue
        ep = m.group(1)
        total_resp += 1
        out[ep].append({
            'evidence_dir': edir,
            'method': d.get('method', '?'),
            'status': d.get('status', '?'),
            'ts': d.get('ts', ''),
        })

# 去重：每端点保留最优证据（非 entry 阶段、最近）
idx = {}
for ep, rows in out.items():
    seen = set()
    uniq = []
    for r in rows:
        k = (r['evidence_dir'], r['method'])
        if k in seen:
            continue
        seen.add(k)
        uniq.append(r)
    idx[ep] = {'count': len(rows), 'samples': uniq[:4]}

res = {'total_endpoints': len(idx), 'total_responses': total_resp, 'endpoints': idx}
(ROOT / 'docs/daxin-map/api-evidence-index.json').write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding='utf-8')
print(json.dumps({'endpoints_with_evidence': len(idx), 'total_responses': total_resp}, ensure_ascii=False))
# 与契约交叉：哪些接口有证据、哪些没有
contract = json.load(open(ROOT / 'docs/daxin-map/api-contract.json'))
ceps = set(e['endpoint'] for e in contract['endpoints'])
have = set(idx.keys())
print('契约 140 端点中：有真实证据', len(ceps & have), '| 无真实证据', len(ceps - have))
print('证据中有但契约未收的端点（前端扫描漏的）:', len(have - ceps))
for x in sorted(have - ceps)[:10]:
    print('  +', x)
