#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""验证代理报表子页：带真实查询参数 gameIds/start/end，从顶层 shell 进入。"""
import json, sys
from collections import Counter
from pathlib import Path
from playwright.sync_api import sync_playwright
sys.path.insert(0, str(Path(__file__).parent))
import verify_game_pages_runtime as V

import local_sim_harness  # noqa: F401
ROOT = Path('/opt/workspaces/other-project')
OUT = ROOT / 'capture-evidence/local-verification/shell-context'
BASE = local_sim_harness.base_url('agent')
QUERY = '?gameIds=2001&start=2026-12-07&end=2026-12-07'

def main():
    audit = json.loads((ROOT/'docs/daxin-map/agent-shell-runtime-audit.json').read_text(encoding='utf-8'))
    keys = [r['key'] for r in audit['rows'] if r.get('classification')=='context_required' and r['key'].startswith(('report.','profit_report.','total_report.','trading_backend_report.','report_sell.'))]
    smap = json.loads((ROOT/'daxin-agent/capture/frame0-map.json').read_text(encoding='utf-8'))
    fragment_keys = {k for k, v in smap.items() if v.get('json') is None and k.endswith(('.larger', '.myhold'))}
    OUT.mkdir(parents=True, exist_ok=True)
    rows=[]
    with sync_playwright() as p:
        b=p.chromium.launch(headless=True,args=['--no-sandbox'])
        page=b.new_context(viewport={'width':1650,'height':950}).new_page()
        logs={'pe':[],'ce':[],'bad':[]}
        page.on('pageerror',lambda e:logs['pe'].append({'msg':str(e),'stack':getattr(e,'stack','')}))
        page.on('console',lambda m:logs['ce'].append({'type':m.type,'text':m.text,'location':m.location}) if m.type=='error' else None)
        page.on('response',lambda r:logs['bad'].append({'status':r.status,'url':r.url}) if r.status>=400 else None)
        V.login(page,BASE)
        for key in keys:
            logs['pe'].clear();logs['ce'].clear();logs['bad'].clear()
            state={'key':key,'query':QUERY}
            if key in fragment_keys:
                state.update({'classification':'fragment_only','note':'父报表页内的无 API 片段，不是独立 hash 页面'})
                rows.append(state)
                (OUT/(V.slug(key)+'.json')).write_text(json.dumps(state,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
                print(key,'fragment_only',flush=True)
                continue
            try:
                page.evaluate('(h)=>G.util.setHash(h)','#!'+key+QUERY)
                page.wait_for_timeout(1700)
                state.update({
                    'hash':page.evaluate('location.hash'),
                    'textlen':page.evaluate("()=>{let m=document.querySelector('#main');return m?m.innerText.length:0}"),
                    'text':page.evaluate("()=>{let m=document.querySelector('#main');return m?m.innerText.slice(0,300):''}"),
                    'template_error':page.evaluate("()=>{let m=document.querySelector('#main');return (m?m.innerText:'').includes('Template Error')}"),
                    'visible_layers':V.visible_layers(page,None),
                })
            except Exception as e:state['error']=str(e)
            pe=[x for x in logs['pe'] if 'ERR_NAME_NOT_RESOLVED' not in x.get('msg','')]
            ce=[]
            for e in logs['ce']:
                loc=(e.get('location') or {}).get('url','')
                if any(x in loc for x in ('hinet.net','baidu.com','/ip=')):continue
                ce.append(e)
            bad=[]
            for x in logs['bad']:
                if any(s in x['url'] for s in ('hinet.net','baidu.com','/ip=')):continue
                bad.append(x)
            hard=bool(pe or ce or bad or state.get('template_error') or state.get('error'))
            state['pageerrors']=pe;state['console_errors']=ce;state['bad']=bad
            state['classification']='passed' if (not hard and key in (state.get('hash') or '') and state.get('textlen',0)>0) else ('failed' if hard else 'inconclusive')
            rows.append(state)
            (OUT/(V.slug(key)+'.json')).write_text(json.dumps(state,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
            print(key,state['classification'],state.get('hash'),state.get('textlen'),len(pe),len(ce),len(bad),flush=True)
        b.close()
    out={'generated_by':'tools/verify_agent_shell_context.py','total':len(rows),'rows':rows,'summary':dict(Counter(x['classification'] for x in rows))}
    (ROOT/'docs/daxin-map/agent-shell-context-audit.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(out['summary'],ensure_ascii=False,indent=2))

if __name__=='__main__':main()
