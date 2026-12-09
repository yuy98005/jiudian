#!/usr/bin/env python3
import json,time,sys
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT=Path('/opt/workspaces/other-project/capture-evidence/local-ui-audit')
OUT.mkdir(parents=True,exist_ok=True)

def audit(port,end):
    rows=[];errors=[];pageerrors=[]
    with sync_playwright() as p:
        b=p.chromium.launch(headless=True)
        page=b.new_page(viewport={'width':1400,'height':900})
        page.on('response',lambda r: rows.append({'status':r.status,'url':r.url,'type':r.request.resource_type}))
        page.on('console',lambda m: errors.append(m.text) if m.type=='error' else None)
        page.on('pageerror',lambda e: pageerrors.append(str(e)))
        base='http://127.0.0.1:%d'%port
        page.goto(base+'/App/Index',wait_until='domcontentloaded',timeout=30000)
        page.wait_for_timeout(5000)
        result={'end':end,'steps':[],'pageerrors':pageerrors,'console_errors':errors}
        def snap(label):
            bad=[x for x in rows if x['status']>=400]
            result['steps'].append({'label':label,'url':page.url,'bad':bad[-30:],'response_count':len(rows),'text':page.locator('body').inner_text()[:250]})
            rows.clear()
        snap('open')
        try:
            navs=page.eval_on_selector_all('#nav a',"as=>as.map((a,i)=>({i,text:(a.innerText||'').trim(),name:a.getAttribute('name')||'',href:a.getAttribute('href')||''}))")
        except Exception:
            navs=[]
        result['navs']=navs
        for n in navs:
            label=n.get('text') or n.get('name') or str(n['i'])
            if '退出' in label or '客服' in label:continue
            try:
                page.eval_on_selector_all('#nav a','(as,i)=>{const e=as[i];if(window.jQuery)window.jQuery(e).click();else e.click()}',n['i'])
                page.wait_for_timeout(1800)
                snap('nav:'+label)
            except Exception as e:
                result['steps'].append({'label':'nav:'+label,'error':repr(e)})
        (OUT/(end+'-shell-audit.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
        print(end,'navs',len(navs),'steps',len(result['steps']),'pageerrors',len(pageerrors),'console',len(errors))
        for st in result['steps']:
            if st.get('bad'):
                print(' ',st['label'],'bad',len(st['bad']))
                for x in st['bad'][:8]:print('   ',x['status'],x['url'])
        b.close()

for port,end in [(18084,'member'),(18083,'agent'),(18082,'admin')]:
    audit(port,end)
