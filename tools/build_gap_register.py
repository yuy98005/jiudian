#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成真实缺口分级表：证据、上下文、视觉、写操作分开统计。"""
import json, re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path('/opt/workspaces/other-project')
OUT = ROOT / 'docs/daxin-map'
UPSTREAM = {'upstream404_expected', 'upstream_business_error_expected'}
NON_PAGE = {'api_only', 'dialog_only', 'fragment_only'}
NO_SUCCESS = {'no_real_api_evidence', 'real_business_error_only', 'real_auth_noise_only', 'real_success_empty_only'}
WRITE_RE = re.compile(r'(add|edit|save|update|delete|create|sell|returnwater|account_basic|setting\.|operator\.|followbet\.|notice\.|waybet\.)')


def load_write_verifications():
    fp = OUT / 'write-flow-verification.json'
    if not fp.exists():
        return []
    return (json.loads(fp.read_text(encoding='utf-8')).get('route_verifications') or [])


def route_write_verified(row, verifications):
    for item in verifications:
        if item.get('status') not in ('local_write_flow_verified', 'permission_boundary_verified'):
            continue
        if item.get('end') != row.get('end'):
            continue
        if item.get('key') and item.get('key') == row.get('key'):
            return item
        pat = item.get('key_pattern')
        if pat and re.search(pat, row.get('key') or ''):
            return item
    return None

def primary(row, schema_cls, browser):
    # closed 不能掩盖“只有真实业务错误/无真实成功”的 schema 缺口；
    # 否则权限拒绝证据只要齐视觉/模板就会被误报为闭环。
    if row.get('overall') == 'closed' and schema_cls in NO_SUCCESS:
        return 'schema_no_real_success'
    if row.get('overall') == 'closed':
        return 'closed'
    if browser in UPSTREAM:
        return 'upstream_expected'
    if browser in NON_PAGE:
        return 'non_page_route'
    if browser == 'context_required':
        return 'context_required'
    if browser == 'runtime_hard_error':
        return 'runtime_hard_error'
    if browser == 'not_in_shell_map':
        return 'not_in_shell_map'
    if schema_cls in NO_SUCCESS and (row.get('local_api') or {}).get('state') == 'ok':
        return 'schema_no_real_success'
    if (row.get('browser') or {}).get('context_result'):
        return 'context_verified_visual_pending'
    if browser in ('runtime_passed', 'passed'):
        return 'runtime_smoke_visual_pending'
    if browser == 'skipped_with_reason':
        return 'skipped_no_context'
    if browser == 'failed':
        return 'failed'
    return 'other_pending'

def main():
    inv = json.loads((OUT / 'alignment-inventory.json').read_text(encoding='utf-8'))
    sch = json.loads((OUT / 'schema-evidence-gaps.json').read_text(encoding='utf-8'))
    smap = {r['id']: r for r in sch.get('rows', [])}
    write_verifications = load_write_verifications()
    rows = []
    for r in inv['pages']:
        s = smap.get(r['id'], {})
        browser = (r.get('browser') or {}).get('state', 'untested')
        schema_cls = s.get('schema_evidence_classification') or 'not_scanned'
        flags = []
        if (r.get('visual') or {}).get('state') != 'page_shot':
            flags.append('visual_missing')
        if not r.get('real_template_evidence'):
            flags.append('real_template_missing')
        if not r.get('real_api_evidence'):
            flags.append('real_api_missing')
        if schema_cls in NO_SUCCESS:
            flags.append('schema_no_real_success')
        if browser not in ('passed',):
            flags.append('browser_not_business_validated')
        write_verified = route_write_verified(r, write_verifications) if WRITE_RE.search(r['key'] or '') else None
        if WRITE_RE.search(r['key'] or '') and not write_verified:
            flags.append('write_flow_unverified')
        if write_verified and write_verified.get('status') == 'local_write_flow_verified':
            flags.append('write_flow_local_verified')
        if write_verified and write_verified.get('status') == 'permission_boundary_verified':
            flags.append('write_flow_permission_boundary')
        if (r.get('browser') or {}).get('context_result'):
            flags.append('context_verified')
        rows.append({
            'id': r['id'], 'end': r['end'], 'game_id': r['game_id'], 'key': r['key'], 'label': r['label'],
            'primary': primary(r, schema_cls, browser), 'browser_state': browser,
            'schema_class': schema_cls, 'schema_label': s.get('schema_evidence_label'),
            'local_template': (r.get('local_template') or {}).get('state'),
            'local_api': (r.get('local_api') or {}).get('state'),
            'visual': (r.get('visual') or {}).get('state'),
            'write_verification': write_verified.get('status') if write_verified else None,
            'write_evidence': write_verified.get('evidence') if write_verified else [],
            'flags': flags,
        })
    by_primary = Counter(x['primary'] for x in rows)
    by_end = {end: dict(Counter(x['primary'] for x in rows if x['end'] == end)) for end in ('member','agent')}
    flag_counts = Counter(f for x in rows for f in x['flags'])
    schema_counts = Counter(x['schema_class'] for x in rows)
    priority = sorted([x for x in rows if x['primary'] in ('failed','schema_no_real_success','runtime_smoke_visual_pending','context_verified_visual_pending','skipped_no_context')],
                      key=lambda x: ({'failed':0,'schema_no_real_success':1,'runtime_smoke_visual_pending':2,'context_verified_visual_pending':3,'skipped_no_context':4}[x['primary']], x['id']))
    out = {
        'generated_by': 'tools/build_gap_register.py',
        'summary': {'total': len(rows), 'by_primary': dict(by_primary), 'by_end': by_end,
                    'flag_counts': dict(flag_counts), 'schema_class_counts': dict(schema_counts)},
        'write_surface': {
            'total': sum(1 for x in rows if WRITE_RE.search(x['key'] or '')),
            'unverified': sum('write_flow_unverified' in x['flags'] for x in rows),
            'local_verified': sum('write_flow_local_verified' in x['flags'] for x in rows),
            'permission_boundary': sum('write_flow_permission_boundary' in x['flags'] for x in rows),
            'note': '写操作页面必须做保存/失败/权限/状态刷新闭环；local_verified 只表示本地仿真闭环，不能冒充真实站写成功证据',
        },
        'priority_rows': priority,
        'rows': rows,
    }
    (OUT / 'gap-register.json').write_text(json.dumps(out, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    lines = ['# 大信三端真实缺口分级表', '', '生成：`tools/build_gap_register.py`', '', '## 总览', '']
    lines.append('- 总路由：%d' % len(rows))
    for k, v in sorted(by_primary.items(), key=lambda x: (-x[1], x[0])):
        lines.append('- `%s`：%d' % (k, v))
    lines += ['', '## 独立标志（可叠加）', '']
    for k, v in sorted(flag_counts.items(), key=lambda x: (-x[1], x[0])):
        lines.append('- `%s`：%d' % (k, v))
    lines += ['', '## 写操作', '',
              '- 写操作页面总数：%d' % out['write_surface']['total'],
              '- 本地已闭环：%d' % out['write_surface']['local_verified'],
              '- 权限边界已验证：%d' % out['write_surface']['permission_boundary'],
              '- 待闭环写操作页面：%d' % out['write_surface']['unverified'],
              '- 说明：%s' % out['write_surface']['note'],
              '- 登记：`docs/daxin-map/write-flow-verification.json`', '']
    lines += ['## 优先队列（前 120 条）', '', '| 优先级 | ID | 页面 | schema 证据 | 浏览器 | 视觉 |', '|---|---|---|---|---|---|']
    for x in priority[:120]:
        lines.append('| `%s` | `%s` | %s | %s | `%s` | `%s` |' % (x['primary'], x['id'], x['label'], x['schema_label'] or x['schema_class'], x['browser_state'], x['visual']))
    (OUT / 'gap-register.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(json.dumps(out['summary'], ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
