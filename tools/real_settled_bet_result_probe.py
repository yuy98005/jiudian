#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只读补账：按期号和 BetId 查询真实代理报表中的已结算结果。"""
import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from playwright.sync_api import sync_playwright
sys.path.insert(0, str(Path(__file__).resolve().parent))
import real_evidence_capture as rec  # noqa: E402

GET = r'''async ({path,params}) => {const sid=(typeof SESSIONID!=='undefined'&&SESSIONID)?SESSIONID:((typeof SID!=='undefined'&&SID)?'/'+SID:'');
 const r=await fetch(sid+path+'?'+new URLSearchParams(Object.assign({_:Date.now()},params)),{headers:{'X-Requested-With':'XMLHttpRequest'},credentials:'same-origin'});
 const t=await r.text(); let j=null; try{j=JSON.parse(t)}catch(e){} return {status:r.status,json:j,text:t.slice(0,500)};}'''

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--period',required=True)
    ap.add_argument('--bet-id',required=True)
    ap.add_argument('--member-id',default='4327489')
    ap.add_argument('--out',type=Path)
    args=ap.parse_args()
    stamp=datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d-%H%M%S')
    out=args.out or Path('/opt/workspaces/other-project/capture-evidence')/('real-settled-result-'+stamp)
    out.mkdir(parents=True,exist_ok=True)
    store=rec.EvidenceStore(out)
    day=datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y-%m-%d')
    res={'passed':False}
    with sync_playwright() as p:
        browser=None; page=None
        try:
            browser,ctx,page=rec.login_flow(p,store,'agent','pc')
            params={'startDate':day,'endDate':day,'periodNo':args.period,'reportType':'0','settleStatus':'1','start':day,'end':day,'gameIds':'2001','IsTradingBackendFieldsVisible':'false','IsEnabledOddsRecudeFieldsVisible':'false','pageindex':'1','pagesize':'100','parentid':args.member_id,'childtype':'5','childlevel':'11'}
            detail=page.evaluate(GET,{'path':'/Report/GetReportBetDetail','params':params})
            store.save_json('settled-bet-detail',{'params':params,'resp':detail})
            rows=(((detail or {}).get('json') or {}).get('Data') or {}).get('DataList') or []
            target=next((x for x in rows if str(x.get('BetId'))==str(args.bet_id)),None)
            res['target']=target; res['passed']=bool(target)
            try: rec.logout(page,store)
            except Exception: pass
        except Exception as e: res['exception']=repr(e)
        finally:
            try:
                if browser: browser.close()
            except Exception: pass
    store.save_json('result',res)
    print(json.dumps({'passed':res.get('passed'),'target':{k:(target or {}).get(k) for k in ('BetId','PeriodNo','BetMoney','MemberResultMoney','MemberWaterMoney','MemberProfitMoney','ResultStatus','SettleStatus')} if res.get('target') else None,'out':str(out)},ensure_ascii=False))
    return 0 if res.get('passed') else 1
if __name__=='__main__':sys.exit(main())
