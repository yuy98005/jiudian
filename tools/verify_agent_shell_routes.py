#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""代理顶层 shell 管理/报表路由逐路由运行时审计。

这些路由位于顶层 App/Index 的 G.map，不在游戏 iframe 的 G.map。
"""
import json, sys
from collections import Counter
from pathlib import Path
from playwright.sync_api import sync_playwright
sys.path.insert(0, str(Path(__file__).parent))
import verify_game_pages_runtime as V

import local_sim_harness  # noqa: F401
ROOT = Path('/opt/workspaces/other-project')
OUT = ROOT / 'capture-evidence/local-verification/shell-audit'
BASE = local_sim_harness.base_url('agent')

# 裸 hash 打开时缺少 dialog/param 上下文，不能判页面失败。
SHELL_CONTEXT_REQUIRED = {'followbet.add', 'operator_group.add', 'followbet.edit'}


def is_report_subpage(key):
    # 报表子页共享 Report.init，依赖父页的 #tpl_gamechecklist；裸 hash 不是有效用户路径。
    groups = ('report.', 'profit_report.', 'total_report.', 'trading_backend_report.', 'report_sell.')
    if not key.startswith(groups):
        return False
    return key.split('.')[-1] not in ('report', 'profit_report', 'total_report', 'trading_backend_report', 'report_sell')

def close_layers(page):
    try:
        page.evaluate("""()=>{document.querySelectorAll('.layui-layer .layui-layer-close').forEach(x=>x.click())}""")
    except Exception:
        pass

def visible_layers(page):
    try:
        return page.evaluate("""()=>[...document.querySelectorAll('.layui-layer')].filter(x=>{let s=getComputedStyle(x);return s.display!=='none'&&s.visibility!=='hidden'}).map(x=>({text:(x.innerText||'').slice(0,300),cls:x.className||'',scope:'page'}))""")
    except Exception:
        return []

def main():
    inv = json.loads((ROOT / 'docs/daxin-map/alignment-inventory.json').read_text(encoding='utf-8'))
    rows = [r for r in inv['pages'] if r['end'] == 'agent' and r['game_id'] is None]
    if len(sys.argv) > 1:
        wanted = set(sys.argv[1:])
        rows = [r for r in rows if r['key'] in wanted]
    rows.sort(key=lambda r: r['key'])
    OUT.mkdir(parents=True, exist_ok=True)
    result = []
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True, args=['--no-sandbox'])
        page = b.new_context(viewport={'width': 1650, 'height': 950}).new_page()
        logs = {'pageerror': [], 'console': [], 'bad': []}
        page.on('pageerror', lambda e: logs['pageerror'].append(str(e)))
        page.on('console', lambda m: logs['console'].append({'type': m.type, 'text': m.text, 'location': m.location}))
        page.on('response', lambda r: logs['bad'].append({'status': r.status, 'url': r.url}) if r.status >= 400 else None)
        V.login(page, BASE)
        shell_map = page.evaluate('''()=>{let out={};for(let g in G.map){for(let k in G.map[g])out[g+'.'+k]=G.map[g][k]}return out}''')
        for row in rows:
            key = row['key']
            logs['pageerror'].clear(); logs['console'].clear(); logs['bad'].clear()
            state = {'key': key, 'label': row['label'], 'template': row['template'], 'api': row['api']}
            if key not in shell_map:
                state.update({'classification': 'not_in_shell_map', 'note': '该 key 不在顶层 shell G.map，不是可路由页面'})
                result.append(state)
                (OUT / (V.slug(key) + '.json')).write_text(json.dumps(state, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
                print(key, state['classification'], flush=True)
                continue
            try:
                close_layers(page)
                page.evaluate('(k)=>G.util.setHash("#!"+k)', key)
                page.wait_for_timeout(1600)
                state.update({
                    'url': page.url,
                    'hash': page.evaluate('location.hash'),
                    'textlen': page.evaluate("()=>{let m=document.querySelector('#main');return m?m.innerText.length:document.body.innerText.length}"),
                    'text': page.evaluate("()=>{let m=document.querySelector('#main');return m?m.innerText.slice(0,300):document.body.innerText.slice(0,300)}"),
                    'template_error': page.evaluate("()=>{let m=document.querySelector('#main');return (m?m.innerText:document.body.innerText).includes('Template Error')}"),
                    'visible_layers': visible_layers(page),
                })
            except Exception as e:
                state['error'] = str(e)
            pe = [m for m in logs['pageerror'] if 'ERR_NAME_NOT_RESOLVED' not in m]
            bad = []
            expected = []
            for x in logs['bad']:
                if V.is_expected_upstream_404(row, x['url'], x['status']):
                    expected.append(x)
                elif any(s in x['url'] for s in ('hinet.net', 'baidu.com', '/ip=')):
                    continue
                else:
                    bad.append(x)
            expected_paths = [V.norm_path(x['url']) for x in expected]
            ce = []
            for e in logs['console']:
                if e['type'] != 'error':
                    continue
                loc = (e.get('location') or {}).get('url', '')
                if any(x in loc for x in ('hinet.net', 'baidu.com', '/ip=')):
                    continue
                lp = V.norm_path(loc) if loc else ''
                if any(ep and (lp == ep or lp.endswith(ep)) for ep in expected_paths):
                    continue
                ce.append(e)
            hard = bool(pe or ce or bad or state.get('template_error') or state.get('error'))
            state['pageerrors'] = pe; state['console_errors'] = ce; state['bad'] = bad; state['expected_upstream404'] = expected
            if hard and (key in SHELL_CONTEXT_REQUIRED or is_report_subpage(key)):
                state['classification'] = 'context_required'
                state['note'] = '裸 hash 缺少 dialog/param 或父报表页上下文，不能作为独立页面硬缺陷'
            elif expected and not pe and not ce and not bad and not state.get('template_error') and not state.get('error'):
                state['classification'] = 'upstream404_expected'
            elif hard:
                state['classification'] = 'runtime_hard_error'
            elif not state.get('hash') and not state.get('textlen'):
                state['classification'] = 'inconclusive_blank_frame'
            else:
                state['classification'] = 'rendered'
            result.append(state)
            (OUT / (V.slug(key) + '.json')).write_text(json.dumps(state, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
            print(key, state['classification'], state.get('hash'), state.get('textlen'), len(pe), len(ce), len(bad), flush=True)
        b.close()
    out = {'generated_by': 'tools/verify_agent_shell_routes.py', 'total': len(result), 'rows': result}
    (ROOT / 'docs/daxin-map/agent-shell-runtime-audit.json').write_text(json.dumps(out, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(Counter(x['classification'] for x in result)), ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
