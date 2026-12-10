#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只读：以代理身份（一级默认 / --agent2）从报表总账逐层下钻到测试会员的逐注明细，保存每层原始响应。"""
import json,sys,time
from pathlib import Path
from playwright.sync_api import sync_playwright
sys.path.insert(0,'/opt/workspaces/other-project/tools')
import real_evidence_capture as rec
SEC=rec.load_secrets()
WHO='agent2' if '--agent2' in sys.argv else 'lv1'
OUT=Path('/opt/workspaces/other-project/capture-evidence')/(f'line-report-{WHO}-'+time.strftime('%Y%m%d-%H%M%S'))
A2=int(SEC.get('DAXIN_TEST_AGENT2_MEMBER_ID') or 4330039); M=int(SEC.get('DAXIN_TEST_HIER_MEMBER_ID') or 4330789)
DAY=time.strftime('%Y-%m-%d')
GET=r'''async ({path,params}) => {const sid=(typeof SESSIONID!=='undefined'&&SESSIONID)?SESSIONID:((typeof SID!=='undefined'&&SID)?'/'+SID:'');
 const r=await fetch(sid+path+'?'+new URLSearchParams(Object.assign({_:Date.now()},params)),{headers:{'X-Requested-With':'XMLHttpRequest'},credentials:'same-origin'});
 const t=await r.text(); let j=null; try{j=JSON.parse(t)}catch(e){} return j;}'''
BASE={'startDate':DAY,'endDate':DAY,'periodNo':'0','reportType':'0','settleStatus':'1','start':DAY,'end':DAY,'gameIds':'2001',
      'IsTradingBackendFieldsVisible':'false','IsEnabledOddsRecudeFieldsVisible':'false','pageindex':'1','pagesize':'100'}
def main():
    OUT.mkdir(parents=True,exist_ok=True); store=rec.EvidenceStore(OUT); res={'who':WHO,'path':[]}
    with sync_playwright() as p:
        b=c=pg=None
        try:
            if WHO=='agent2':
                b,c,pg=rec.login_flow(p,store,'agent','pc',account_override=SEC['DAXIN_TEST_AGENT2_CUSTOM_ACCOUNT'],password_override=SEC['DAXIN_TEST_AGENT2_CUSTOM_PASSWORD'])
            else:
                b,c,pg=rec.login_flow(p,store,'agent','pc')
            if '/App/Index' not in pg.url: raise RuntimeError('login failed '+pg.url[:60])
            ctx=pg  # 报表在 shell 域
            params=dict(BASE); data=ctx.evaluate(GET,{'path':'/Report/GetReportSummary','params':params})
            for depth in range(8):
                store.save_json(f'summary-{depth}',{'params':params,'resp':data})
                D=(data or {}).get('Data') or {}
                rows=D.get('DataList') or []
                res['path'].append({'depth':depth,'ParentLevel':D.get('ParentLevel'),'ChildLevel':D.get('ChildLevel'),'rows':[(r.get('ChildAccount'),r.get('ChildId'),r.get('ChildType')) for r in rows][:8]})
                row=next((r for r in rows if r.get('ChildId') in (A2,M)),None) or next((r for r in rows if r.get('ChildType') in (2,) ),None)
                if not row: raise RuntimeError('no path row at depth %d'%depth)
                ct=row.get('ChildType'); params=dict(BASE,parentid=str(row['ChildId']),childtype=str(ct),childlevel=str(D.get('ChildLevel')))
                time.sleep(2.5)
                if ct==6:
                    ms=ctx.evaluate(GET,{'path':'/Report/GetReportMemberSummary','params':params}); store.save_json('member-summary',{'params':params,'resp':ms})
                    mrows=((ms or {}).get('Data') or {}).get('DataList') or []
                    res['member_summary']=[{k:r.get(k) for k in ('ReportDay','BetCount','BetMoney','MemberResultMoney','MemberWaterMoney','MemberProfitMoney')} for r in mrows]
                    dp=dict(params,childtype='5',startDate=DAY,endDate=DAY); time.sleep(2.5)
                    det=ctx.evaluate(GET,{'path':'/Report/GetReportBetDetail','params':dp}); store.save_json('bet-detail',{'params':dp,'resp':det})
                    res['detail']=((det or {}).get('Data') or {}).get('DataList')
                    break
                data=ctx.evaluate(GET,{'path':'/Report/GetReportSummary','params':params})
            res['passed']=bool(res.get('detail'))
        except Exception as e: res['exception']=repr(e)
        finally:
            try:
                if pg is not None and '/App/Index' in pg.url: rec.logout(pg,store)
            except Exception: pass
            try:
                if b: b.close()
            except Exception: pass
    store.save_json('drill-result',res)
    print(json.dumps({k:v for k,v in res.items() if k!='detail'},ensure_ascii=False)[:2500]); print('detail rows',len(res.get('detail') or []),'OUT',OUT)
if __name__=='__main__': main()
