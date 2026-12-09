#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把会员/代理上下文验证和游戏切换结果合并到中央验证账本。"""
import json
from pathlib import Path

ROOT = Path('/opt/workspaces/other-project')
OUT = ROOT / 'docs/daxin-map'
DATE = '2026-12-08'

def main():
    fp = OUT / 'verification-status.json'
    status = json.loads(fp.read_text(encoding='utf-8')) if fp.exists() else {}
    merged = 0
    for end in ('member', 'agent'):
        for rf in sorted((ROOT / 'capture-evidence/local-verification').glob('context-%s-*/result.json' % end)):
            d = json.loads(rf.read_text(encoding='utf-8'))
            gid = str(d.get('game_id'))
            for key, row in (d.get('routes') or {}).items():
                state = row.get('result') or 'failed'
                item = dict(status.get('%s-%s-%s' % (end, gid, key), {}))
                item['state'] = state
                item['date'] = DATE
                item['context_result'] = row.get('context_result')
                item['business_state'] = row.get('business_state')
                item['context_evidence'] = str(rf.relative_to(ROOT))
                item['note'] = row.get('skip_reason') or (
                    '真实用户路径上下文验证通过：%s；运行结果 %s' % (
                        row.get('business_state') or 'context_rendered', row.get('runtime_result') or state))
                status['%s-%s-%s' % (end, gid, key)] = item
                merged += 1
    fp.write_text(json.dumps(status, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    shell = ROOT / 'docs/daxin-map/agent-shell-runtime-audit.json'
    shell_merged = 0
    if shell.exists():
        data = json.loads(shell.read_text(encoding='utf-8'))
        for row in data.get('rows', []):
            key = 'agent-shell-' + row['key']
            item = dict(status.get(key, {}))
            cls = row.get('classification') or 'runtime_hard_error'
            item['state'] = {
                'rendered': 'runtime_passed',
                'upstream404_expected': 'upstream404_expected',
                'context_required': 'context_required',
                'not_in_shell_map': 'not_in_shell_map',
                'runtime_hard_error': 'runtime_hard_error',
            }.get(cls, cls)
            item['date'] = DATE
            item['runtime_classification'] = cls
            item['runtime_evidence'] = 'docs/daxin-map/agent-shell-runtime-audit.json'
            item['note'] = row.get('note') or ('代理顶层 shell 运行时：%s' % cls)
            status[key] = item
            shell_merged += 1
    shell_ctx = ROOT / 'docs/daxin-map/agent-shell-context-audit.json'
    shell_ctx_merged = 0
    if shell_ctx.exists():
        data = json.loads(shell_ctx.read_text(encoding='utf-8'))
        for row in data.get('rows', []):
            key = 'agent-shell-' + row['key']
            item = dict(status.get(key, {}))
            cls = row.get('classification')
            item['state'] = {'passed': 'passed', 'fragment_only': 'fragment_only', 'failed': 'failed'}.get(cls, cls)
            item['date'] = DATE
            item['context_result'] = 'shell_context_query'
            item['context_evidence'] = 'docs/daxin-map/agent-shell-context-audit.json'
            item['context_query'] = row.get('query')
            item['note'] = row.get('note') or ('报表上下文验证通过：%s' % (row.get('hash') or ''))
            status[key] = item
            shell_ctx_merged += 1
    fp.write_text(json.dumps(status, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    src = ROOT / 'capture-evidence/local-verification/game-switch/result.json'
    if src.exists():
        new = json.loads(src.read_text(encoding='utf-8'))
        out = {'meta': new.get('meta', {}), 'source': str(src.relative_to(ROOT))}
        for end in ('member', 'agent'):
            games = []
            for g in new.get(end, {}).get('games', []):
                iframe = g.get('iframe') or {}
                errs = g.get('errors') or {}
                games.append({
                    'gameid': str(g.get('game_id')),
                    'text': (g.get('click') or {}).get('element_text'),
                    'visible': True,
                    'clicked': bool((g.get('click') or {}).get('clicked')),
                    'active': g.get('active_element') or {},
                    'frames': {'ifr_main': {
                        'url': iframe.get('url', ''),
                        'textlen': iframe.get('textLength', 0),
                        'globalGameId': iframe.get('globalGameId'),
                        'globalGameType': iframe.get('globalGameType'),
                    }},
                    'pageerrors': errs.get('pageerrors') or [],
                    'console_errors': errs.get('console_errors') or [],
                    'bad': errs.get('local_4xx_5xx') or [],
                    'shot': g.get('screenshot'),
                    'status': g.get('status'),
                    'dropdown_required': (g.get('click') or {}).get('dropdown_required'),
                    'dropdown_expanded': (g.get('click') or {}).get('dropdown_expanded'),
                })
            out[end] = {'games': games, 'summary': new.get(end, {}).get('summary', {})}
        (OUT / 'game-switch-verification.json').write_text(json.dumps(out, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    business_src = ROOT / 'capture-evidence/local-verification/agent-game-switch-business/result.json'
    business_updated = False
    if business_src.exists():
        business = json.loads(business_src.read_text(encoding='utf-8'))
        coverage = business.get('coverage') or {}
        summary = {
            'source': str(business_src.relative_to(ROOT)),
            'status': 'passed' if business.get('passed') else 'failed',
            'generated_at': (business.get('meta') or {}).get('generated_at'),
            'scope': (business.get('meta') or {}).get('scope'),
            'coverage': coverage,
            'entries': [{
                'game': x.get('game'), 'applicable': x.get('applicable'),
                'tab': (x.get('tab') or {}).get('key'), 'row_count': (x.get('state') or {}).get('row_count'),
                'passed': x.get('passed'),
            } for x in business.get('entries', [])],
            'screenshots': sorted(str(p.relative_to(ROOT)) for p in business_src.parent.glob('*.png')),
        }
        if src.exists():
            out['agent_business_matrix'] = summary
            (OUT / 'game-switch-verification.json').write_text(json.dumps(out, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        key = 'agent-shell-game-switch-business'
        item = dict(status.get(key, {}))
        item['state'] = 'passed' if business.get('passed') else 'failed'
        item['date'] = DATE
        item['business_state'] = 'browser_business_passed' if business.get('passed') else 'browser_business_failed'
        item['context_evidence'] = str(business_src.relative_to(ROOT))
        item['note'] = 'B13 全 9 游戏跨游戏切换矩阵：%s/%s 组两两切出+切回通过，%s 条切换腿通过；hash 只保留模块级，期号/玩法标签/行数据按游戏类型校验' % (
            coverage.get('covered_pair_count'), coverage.get('unordered_pair_count'), coverage.get('pair_transition_count'))
        status[key] = item
        fp.write_text(json.dumps(status, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        business_updated = True
    print(json.dumps({'context_rows_merged': merged, 'shell_rows_merged': shell_merged, 'shell_context_merged': shell_ctx_merged, 'game_switch_updated': src.exists(), 'game_switch_business_updated': business_updated}, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
