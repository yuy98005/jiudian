#!/usr/bin/env python3
# 接口契约文档生成器：扫三端前端提取全部接口端点，关联 sim 实现/证据样本/mock数据，
# 产出后端对接蓝图 docs/daxin-map/api-contract.md + api-contract.json
import json, re, os
from pathlib import Path
from collections import defaultdict

ROOT = Path('/opt/workspaces/other-project')
ENDS = {'admin': 'daxin-frontend', 'agent': 'daxin-agent', 'member': 'daxin-member'}

# 1) 扫前端提取端点引用
patterns = [
    re.compile(r'''url\s*:\s*['"](/[A-Za-z0-9]+/[A-Za-z0-9]+)'''),
    re.compile(r'''['"](/(?:App|Bet|Member|Agent|Admin|System|Report|H5)/[A-Za-z0-9]+)['"]'''),
    re.compile(r'''(?:\$\.(?:post|get|ajax)\s*\()\s*['"](/[A-Za-z0-9]+/[A-Za-z0-9]+)'''),
]

endpoints = defaultdict(lambda: {'refs': set(), 'end': set(), 'methods': set()})
for end, folder in ENDS.items():
    webroot = ROOT / folder / 'webroot'
    for fp in webroot.rglob('*'):
        if fp.suffix not in ('.js', '.html', '.htm') or not fp.is_file():
            continue
        try:
            txt = fp.read_text(encoding='utf-8', errors='ignore')
        except Exception:
            continue
        for pat in patterns:
            for m in pat.finditer(txt):
                ep = m.group(1)
                if ep.count('/') != 2:
                    continue
                endpoints[ep]['refs'].add(str(fp.relative_to(webroot)))
                endpoints[ep]['end'].add(end)

# 2) 标注 sim 实现（sim.py 里出现的接口尾名）
sim_src = (ROOT / 'shared/sim.py').read_text(encoding='utf-8', errors='ignore')
sim_funcs = set(re.findall(r'def (api_[a-z0-9_]+)', sim_src))

# 3) server.py 路由覆盖情况
server_cov = {}
for end, folder in ENDS.items():
    src = (ROOT / folder / 'server.py').read_text(encoding='utf-8', errors='ignore')
    server_cov[end] = set(re.findall(r'''['"](/[A-Za-z0-9]+/[A-Za-z0-9]+)['"]''', src))

# 4) 分类：读/写
WRITE_HINT = ('DoBet', 'Update', 'Create', 'Delete', 'Save', 'Add', 'Set', 'FastOpen', 'Close',
              'DoLogin', 'DoLogout', 'ChangePwd', 'Modify', 'Reset', 'Open', 'Lock', 'Deposit', 'Withdraw')

rows = []
for ep, info in sorted(endpoints.items()):
    tail = ep.split('/')[-1]
    is_write = any(h.lower() in tail.lower() for h in WRITE_HINT)
    sim_impl = [f for f in sim_funcs if tail.lower().replace('_', '') in f.lower().replace('api_', '').replace('_', '')]
    cov = {e: (ep in server_cov[e]) for e in ENDS}
    rows.append({
        'endpoint': ep,
        'ends': sorted(info['end']),
        'write': is_write,
        'sim_impl': sim_impl[:2],
        'server_dynamic': [e for e, c in cov.items() if c],
        'ref_count': len(info['refs']),
    })

# 5) 输出 json + markdown 骨架
out_json = ROOT / 'docs/daxin-map/api-contract.json'
out_json.write_text(json.dumps({'total': len(rows), 'write_count': sum(1 for r in rows if r['write']),
                                'endpoints': rows}, ensure_ascii=False, indent=1), encoding='utf-8')

md = ['# 大信三端接口契约（后端对接蓝图）', '',
      '> 自动生成骨架（tools/build_api_contract.py）。状态列：✅sim 已实现 / ⬜静态 mock。',
      '> 逐接口的入参/出参/字段语义从真实证据与 mock 样本补齐中。', '']
for grp in ('App', 'Bet', 'Member', 'Agent', 'Admin', 'System', 'Report', 'H5'):
    grp_rows = [r for r in rows if r['endpoint'].startswith('/' + grp + '/') or r['endpoint'].startswith('/H5/')]
    if grp == 'H5':
        grp_rows = [r for r in rows if r['endpoint'].startswith('/H5/')]
    if not grp_rows:
        continue
    md.append('## /%s/ 组（%d 个）' % (grp, len(grp_rows)))
    md.append('')
    md.append('| 端点 | 端 | 写 | sim | 引用数 |')
    md.append('|---|---|---|---|---|')
    for r in grp_rows:
        md.append('| `%s` | %s | %s | %s | %d |' % (
            r['endpoint'], '/'.join(r['ends']), '写' if r['write'] else '',
            '✅' if r['sim_impl'] else '⬜', r['ref_count']))
    md.append('')
out_md = ROOT / 'docs/daxin-map/api-contract.md'
out_md.write_text('\n'.join(md), encoding='utf-8')
print(json.dumps({'total_endpoints': len(rows), 'write': sum(1 for r in rows if r['write']),
                  'sim_covered': sum(1 for r in rows if r['sim_impl'])}, ensure_ascii=False))
