#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按真实前端 JS 调用生成写端点矩阵。

这是端点级账本，弥补 gap-register 只能按页面 key 粗分写操作的问题。
扫描只证明“前端会调用该端点”，不证明真实站写成功 schema 已取证。
"""
import json
import re
from pathlib import Path

ROOT = Path('/opt/workspaces/other-project')
OUT = ROOT / 'docs' / 'daxin-map'
VERIFY_FP = OUT / 'write-flow-verification.json'

SOURCES = {
    'agent': [ROOT / 'daxin-agent' / 'webroot' / 'Scripts'] + sorted((ROOT / 'daxin-agent' / 'webroot' / 'game-assets').glob('type*/Scripts')),
    'member': [ROOT / 'daxin-member' / 'webroot' / 'Scripts', ROOT / 'daxin-member' / 'webroot' / 'g' / 'Scripts'],
}
URL_RE = re.compile(r'''url\s*:\s*(["'])(/(?!/)[A-Za-z0-9_./|-]+)\1''')
API_CONTROLLERS = (
    'App', 'Bet', 'Company', 'FollowBet', 'Games', 'Member', 'Monitor', 'Notice', 'Operator',
    'Period', 'Report', 'Setting', 'Stat', 'SubCompany', 'SystemLog', 'WayBet'
)
ANY_API_RE = re.compile(r'''(["'])/((?:%s)/[A-Za-z0-9_./|-]+)\1''' % '|'.join(API_CONTROLLERS))
DEFINE_RE = re.compile(r'''define\s*\(\s*["']([^"']+)["']''')
WRITE_VERB_RE = re.compile(
    r'^(?:Create|Update|Delete|Save|Add|Remove|DoBet|Bind|Unbind|Reset|Suspend|Run|Switch|Change|FastOpen|FastClose|Set|Submit|Cancel|Logout|Skip|Lock|Resume|Pause|Disable|Enable|Un)',
    re.I,
)


NON_WRITE_PATHS = {'/App/LogoutSuccess'}


def is_write_endpoint(endpoint):
    endpoint = (endpoint or '').rstrip('/')
    if endpoint in NON_WRITE_PATHS:
        return False
    segment = endpoint.rsplit('/', 1)[-1]
    return bool(WRITE_VERB_RE.match(segment))


def scan_file(fp):
    text = fp.read_text(encoding='utf-8', errors='ignore')
    rows = []
    seen_positions = set()
    matches = [(m.start(), m.group(2)) for m in URL_RE.finditer(text)]
    matches += [(m.start(), '/' + m.group(2)) for m in ANY_API_RE.finditer(text)]
    for pos, raw_endpoint in sorted(matches):
        endpoint_key = (pos, raw_endpoint)
        if endpoint_key in seen_positions:
            continue
        seen_positions.add(endpoint_key)
        endpoint = raw_endpoint.rstrip('/') or '/'
        prefix = text[:pos]
        dpos = prefix.rfind('define(')
        module = None
        if dpos >= 0:
            dm = DEFINE_RE.search(text, dpos, min(len(text), dpos + 160))
            module = dm.group(1) if dm else None
        rows.append({
            'endpoint': endpoint,
            'source': str(fp.relative_to(ROOT)),
            'module': module,
            'is_write_frontend_call': is_write_endpoint(endpoint),
        })
    return rows


def load_endpoint_verifications():
    if not VERIFY_FP.exists():
        return {}
    obj = json.loads(VERIFY_FP.read_text(encoding='utf-8'))
    out = {}
    for row in obj.get('endpoint_verifications') or []:
        out[(row.get('end'), (row.get('api') or '').rstrip('/'))] = row
    return out


def main():
    verified = load_endpoint_verifications()
    rows = []
    seen = set()
    for end, dirs in SOURCES.items():
        for base in dirs:
            if not base.exists():
                continue
            for fp in sorted(base.rglob('*.js')):
                for row in scan_file(fp):
                    ep = row['endpoint'].rstrip('/')
                    key = (end, ep, row['source'], row.get('module') or '')
                    if key in seen:
                        continue
                    seen.add(key)
                    v = verified.get((end, ep))
                    row.update({
                        'end': end,
                        'endpoint': ep,
                        'verification_status': (v or {}).get('status') or 'unverified',
                        'verification_evidence': (v or {}).get('evidence') or [],
                    })
                    rows.append(row)

    # 去重汇总：同一端点可能被多个模块调用；保留调用点，同时生成 endpoint 级矩阵。
    by_endpoint = {}
    for row in rows:
        key = (row['end'], row['endpoint'])
        cur = by_endpoint.setdefault(key, {
            'end': row['end'], 'endpoint': row['endpoint'],
            'is_write_frontend_call': row['is_write_frontend_call'],
            'verification_status': row['verification_status'],
            'verification_evidence': row['verification_evidence'],
            'call_sites': [],
        })
        cur['is_write_frontend_call'] = cur['is_write_frontend_call'] or row['is_write_frontend_call']
        if row['verification_status'] != 'unverified':
            cur['verification_status'] = row['verification_status']
            cur['verification_evidence'] = row['verification_evidence']
        cur['call_sites'].append({'source': row['source'], 'module': row.get('module')})

    matrix = sorted(by_endpoint.values(), key=lambda x: (x['end'], x['endpoint']))
    write_rows = [x for x in matrix if x['is_write_frontend_call']]
    summary = {
        'endpoint_total': len(matrix),
        'write_endpoint_total': len(write_rows),
        'write_endpoint_local_verified': sum(1 for x in write_rows if x['verification_status'] == 'local_write_flow_verified'),
        'write_endpoint_real_and_local_verified': sum(1 for x in write_rows if x['verification_status'] == 'real_and_local_write_flow_verified'),
        'write_endpoint_permission_boundary': sum(1 for x in write_rows if x['verification_status'] == 'permission_boundary_verified'),
        'write_endpoint_unverified': sum(1 for x in write_rows if x['verification_status'] not in ('local_write_flow_verified', 'real_and_local_write_flow_verified', 'permission_boundary_verified')),
        'by_end': {},
    }
    for end in sorted(SOURCES):
        subset = [x for x in write_rows if x['end'] == end]
        summary['by_end'][end] = {
            'write_endpoint_total': len(subset),
            'local_verified': sum(1 for x in subset if x['verification_status'] == 'local_write_flow_verified'),
            'real_and_local_verified': sum(1 for x in subset if x['verification_status'] == 'real_and_local_write_flow_verified'),
            'permission_boundary': sum(1 for x in subset if x['verification_status'] == 'permission_boundary_verified'),
            'unverified': sum(1 for x in subset if x['verification_status'] not in ('local_write_flow_verified', 'real_and_local_write_flow_verified', 'permission_boundary_verified')),
        }

    out = {
        'generated_by': 'tools/build_write_endpoint_matrix.py',
        'note': '按真实前端 JS 静态扫描得到；写操作状态只代表本地仿真闭环，不代表真实站写成功 schema。动态拼接 URL 可能漏扫，后续需结合运行时请求补账。',
        'summary': summary,
        'rows': matrix,
    }
    (OUT / 'write-endpoint-matrix.json').write_text(json.dumps(out, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    lines = [
        '# 写端点矩阵', '',
        '生成：`tools/build_write_endpoint_matrix.py`', '',
        '> 按真实前端 JS 静态扫描。`local_write_flow_verified` 只表示本地仿真闭环；`real_and_local_write_flow_verified` 表示真实站写成功证据也已取得。动态拼接 URL 可能漏扫。', '',
        '## 总览', '',
        '- API 端点总数：%d' % summary['endpoint_total'],
        '- 前端写端点总数：%d' % summary['write_endpoint_total'],
        '- 本地已闭环：%d' % summary['write_endpoint_local_verified'],
        '- 真实+本地双验证：%d' % summary['write_endpoint_real_and_local_verified'],
        '- 权限边界已验证：%d' % summary['write_endpoint_permission_boundary'],
        '- 待闭环：%d' % summary['write_endpoint_unverified'],
    ]
    for end, row in summary['by_end'].items():
        lines.append('- `%s`：写端点 %d，本地闭环 %d，待闭环 %d' % (end, row['write_endpoint_total'], row['local_verified'], row['unverified']))
    lines += ['', '## 待闭环写端点', '', '| 端 | 端点 | 调用模块 |', '|---|---|---|']
    for row in write_rows:
        if row['verification_status'] in ('local_write_flow_verified', 'real_and_local_write_flow_verified', 'permission_boundary_verified'):
            continue
        mods = sorted({x.get('module') or '-' for x in row['call_sites']})
        lines.append('| `%s` | `%s` | %s |' % (row['end'], row['endpoint'], ', '.join(mods[:4])))
    lines += ['', '## 已闭环/权限边界写端点', '', '| 端 | 端点 | 证据 |', '|---|---|---|']
    for row in write_rows:
        if row['verification_status'] not in ('local_write_flow_verified', 'real_and_local_write_flow_verified', 'permission_boundary_verified'):
            continue
        lines.append('| `%s` | `%s` | %s |' % (row['end'], row['endpoint'], '<br>'.join(row['verification_evidence'])))
    (OUT / 'write-endpoint-matrix.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
