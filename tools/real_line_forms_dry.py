#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只打开 agent2/测试会员 的修改与退水表单，导出字段名与当前值；不点提交。"""
import json,sys,time
from pathlib import Path
from playwright.sync_api import sync_playwright
sys.path.insert(0,'/opt/workspaces/other-project/tools')
import real_evidence_capture as rec
SEC=rec.load_secrets()
OUT=Path('/opt/workspaces/other-project/capture-evidence')/('line-forms-dry-'+time.strftime('%Y%m%d-%H%M%S'))
A2=int(SEC.get('DAXIN_TEST_AGENT2_MEMBER_ID') or 4330039); M=int(SEC.get('DAXIN_TEST_HIER_MEMBER_ID') or 4330789)
FORMS=[('agent2-basic',f'#!account.account_basic?MemberLevel=3&memberid={A2}&parent_level=2&gameid=2001&type=edit','#account_basic'),
       ('agent2-water',f'#!account.account_returnwater?memberid={A2}&MemberLevel=3&parent_level=2&gameid=2001','#account_returnwater'),
       ('member-basic',f'#!account.account_basic?MemberLevel=11&memberid={M}&parent_level=3&gameid=2001&type=edit','#account_basic'),
       ('member-water',f'#!account.account_returnwater?memberid={M}&MemberLevel=11&parent_level=3&gameid=2001','#account_returnwater')]
DUMP='''(root)=>{const r=document.querySelector(root)||document;return [...r.querySelectorAll('input,select,textarea')].map(e=>({tag:e.tagName,type:e.type||'',name:e.name||'',cls:e.className||'',attrs:Object.fromEntries([...e.attributes].filter(a=>/^(balancegroup|gameid|marketypeid|markettypeid|handicapid|index|max|min|data-.*)$/i.test(a.name)).map(a=>[a.name,a.value])),value:e.type==='password'?'<redacted>':(e.type==='checkbox'||e.type==='radio'?(e.checked?'[x]'+e.value:'[ ]'+e.value):e.value),opts:e.tagName==='SELECT'?[...e.options].map(o=>o.value).slice(0,30):undefined,vis:!!(e.offsetWidth||e.offsetHeight),dis:e.disabled}))}'''
def main():
    OUT.mkdir(parents=True,exist_ok=True); store=rec.EvidenceStore(OUT); res={'forms':{}}
    with sync_playwright() as p:
        b=c=pg=None
        try:
            b,c,pg=rec.login_flow(p,store,'agent','pc')
            fr=rec.wait_game_frame(pg,2001,timeout_ms=18000)
            pg.evaluate('''()=>{const f=document.querySelector('#ifr_main');if(f){f.classList.remove('hide');f.style.display='block';f.style.width='1450px';f.style.height='1200px'}}''')
            for label,h,root in FORMS:
                fr.evaluate('(h)=>G.util.setHash(h)',h); pg.wait_for_timeout(6500)
                fields=fr.evaluate(DUMP,root); store.save_json(label+'-fields',fields); store.shot(pg,label)
                res['forms'][label]={'hash':fr.evaluate('location.hash')[:80],'n':len(fields),'names':sorted(set(f['name'] for f in fields if f['name']))}
                time.sleep(3)
        except Exception as e: res['exception']=repr(e)
        finally:
            try:
                if pg is not None and '/App/Index' in pg.url: rec.logout(pg,store)
            except Exception: pass
            try:
                if b: b.close()
            except Exception: pass
    store.save_json('dry-result',res); print(json.dumps(res,ensure_ascii=False,indent=1)[:4000]); print('OUT',OUT)
if __name__=='__main__': main()
