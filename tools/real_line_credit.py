#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""测试线额度：agent2 额度 200、测试会员额度 100（一级会话内真实表单 + 安全码），提交后回读。"""
import json,sys,time
from pathlib import Path
from playwright.sync_api import sync_playwright
sys.path.insert(0,'/opt/workspaces/other-project/tools')
import real_evidence_capture as rec
import real_line_setup as ls
OUT=Path('/opt/workspaces/other-project/capture-evidence')/('line-credit-'+time.strftime('%Y%m%d-%H%M%S'))
def main():
    OUT.mkdir(parents=True,exist_ok=True); store=rec.EvidenceStore(OUT); res={'steps':[]}
    def step(n,**k): res['steps'].append(dict(name=n,**k)); print(n,json.dumps(k,ensure_ascii=False)[:500],flush=True)
    with sync_playwright() as p:
        b=c=pg=None
        try:
            b,c,pg=rec.login_flow(p,store,'agent','pc')
            fr=rec.wait_game_frame(pg,2001,timeout_ms=18000)
            pg.evaluate('''()=>{const f=document.querySelector('#ifr_main');if(f){f.classList.remove('hide');f.style.display='block';f.style.width='1450px';f.style.height='1200px'}}''')
            me=fr.evaluate(ls.GET,{'path':'/Member/GetPersonalSettingInfo','params':{}}); step('self',Credit=(me or {}).get('Data',{}).get('Credit'))
            for label,h,amt,q in [('agent2',f'#!account.account_basic?MemberLevel=3&memberid={ls.A2}&parent_level=2&gameid=2001&type=edit','200',{'MemberLevel':'3','memberid':str(ls.A2),'parent_level':'2'}),
                                  ('member',f'#!account.account_basic?MemberLevel=11&memberid={ls.M}&parent_level=3&gameid=2001&type=edit','100',{'MemberLevel':'11','memberid':str(ls.M),'parent_level':'3'})]:
                fr.evaluate('(h)=>G.util.setHash(h)',h); pg.wait_for_timeout(6500)
                fr.evaluate(ls.SETV,{'sel':'#account_basic input[name="Amount"]','v':amt,'vis':False})
                r=ls.submit(pg,fr,'#account_basic',store,label+'-credit'); step(label+'_submit',**r)
                time.sleep(4)
                s=fr.evaluate(ls.GET,{'path':'/Member/GetMemberSetting','params':dict(q,gameid='2001',type='edit')})
                bg=(s or {}).get('Data',{}).get('BalanceGroupSetting',[{}])[0]
                step(label+'_readback',Amount=bg.get('Amount'),Balance=bg.get('Balance'),ParentBalance=bg.get('ParentBalance'))
                if bg.get('Amount')!=int(amt): raise RuntimeError(label+' credit mismatch')
                time.sleep(6)
            res['passed']=True
        except Exception as e: step('exception',error=repr(e))
        finally:
            try:
                if pg is not None and '/App/Index' in pg.url: rec.logout(pg,store)
            except Exception: pass
            try:
                if b: b.close()
            except Exception: pass
    store.save_json('credit-result',res); print('PASSED',res.get('passed'),'OUT',OUT)
if __name__=='__main__': main()
