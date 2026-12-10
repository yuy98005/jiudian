#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""多级测试线只读预检：用一级代理会话读取 agent2(二级) 与其下测试会员的设置/退水/限额。只读，不写。"""
import json,sys,time
from pathlib import Path
from playwright.sync_api import sync_playwright
sys.path.insert(0,'/opt/workspaces/other-project/tools')
import real_evidence_capture as rec

SEC=rec.load_secrets()
OUT=Path('/opt/workspaces/other-project/capture-evidence')/('line-probe-'+time.strftime('%Y%m%d-%H%M%S'))
A2=int(SEC.get('DAXIN_TEST_AGENT2_MEMBER_ID') or 4330039)
M=int(SEC.get('DAXIN_TEST_HIER_MEMBER_ID') or 4330789)

GET=r'''async ({path,params}) => {
  const sid=(typeof SESSIONID!=='undefined'&&SESSIONID)?SESSIONID:((typeof SID!=='undefined'&&SID)?'/'+SID:'');
  const r=await fetch(sid+path+'?'+new URLSearchParams(Object.assign({_:Date.now()},params)),{headers:{'X-Requested-With':'XMLHttpRequest'},credentials:'same-origin'});
  const t=await r.text(); let j=null; try{j=JSON.parse(t)}catch(e){} return {status:r.status,json:j,len:t.length};
}'''

def main():
    OUT.mkdir(parents=True,exist_ok=True); store=rec.EvidenceStore(OUT); res={'steps':[]}
    with sync_playwright() as p:
        b=c=pg=None
        try:
            b,c,pg=rec.login_flow(p,store,'agent','pc')
            fr=rec.wait_game_frame(pg,2001,timeout_ms=18000)
            if not fr: raise RuntimeError('no game frame')
            calls=[
              ('lower-l3',  '/Member/GetMemberList',{'MemberLevel':'3','Status':'0','PageIndex':'1','PageSize':'50'}),
              ('agent2-setting','/Member/GetMemberSetting',{'MemberLevel':'3','memberid':str(A2),'parent_level':'2','gameid':'2001','type':'edit'}),
              ('agent2-water','/Member/GetMemberQuickLimitWater',{'memberid':str(A2),'MemberLevel':'3','parent_level':'2','gameid':'2001'}),
              ('member-setting','/Member/GetMemberSetting',{'MemberLevel':'11','memberid':str(M),'parent_level':'3','gameid':'2001','type':'edit'}),
              ('member-water','/Member/GetMemberQuickLimitWater',{'memberid':str(M),'MemberLevel':'11','parent_level':'3','gameid':'2001'}),
              ('self-info','/Member/GetPersonalSettingInfo',{}),
            ]
            for label,path,params in calls:
                r=fr.evaluate(GET,{'path':path,'params':params}); store.save_json(label,r)
                j=r.get('json') or {}
                res['steps'].append({'label':label,'http':r.get('status'),'Status':j.get('Status'),'len':r.get('len'),'err':None if j.get('Status')==1 else str(j.get('Data'))[:120]})
                time.sleep(2.5)
            res['passed']=True
        except Exception as e:
            res['exception']=repr(e)
        finally:
            try:
                if pg is not None and '/App/Index' in pg.url: rec.logout(pg,store)
            except Exception: pass
            try:
                if b: b.close()
            except Exception: pass
    store.save_json('probe-result',res); print(json.dumps(res,ensure_ascii=False,indent=1)); print('OUT',OUT)
if __name__=='__main__': main()
