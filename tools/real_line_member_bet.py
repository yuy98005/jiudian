#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""测试会员(C盘)在 2001 下 6 注×2 元（真实写，授权树内）；先确认开盘，按页面当前赔率提交。"""
import json,sys,time
from pathlib import Path
from playwright.sync_api import sync_playwright
sys.path.insert(0,'/opt/workspaces/other-project/tools')
import real_evidence_capture as rec
SEC=rec.load_secrets()
OUT=Path('/opt/workspaces/other-project/capture-evidence')/('line-member-bet-'+time.strftime('%Y%m%d-%H%M%S'))
API=r'''async ({method,path,params,data}) => {const sid=(typeof SESSIONID!=='undefined'&&SESSIONID)?SESSIONID:((typeof SID!=='undefined'&&SID)?'/'+SID:'');
 const q='?'+new URLSearchParams(Object.assign({_:Date.now()},params||{}));
 const opt={method,headers:{'X-Requested-With':'XMLHttpRequest'},credentials:'same-origin'};
 if(data){opt.body=new URLSearchParams(data).toString();opt.headers['Content-Type']='application/x-www-form-urlencoded; charset=UTF-8'}
 const r=await fetch(sid+path+(method==='GET'?q:''),opt); const t=await r.text(); let j=null; try{j=JSON.parse(t)}catch(e){} return {status:r.status,json:j,text:t.slice(0,500)};}'''
PICK=[('201201','冠军 大/小A'),('201202','冠军 大/小B'),('201301','冠军 单/双A'),('201302','冠军 单/双B'),('201107','冠军 7号'),('200201','冠亚和 大')]
def betdata(fr):
    mts=["2001","2002","2003","2011","2012","2013","2014"]
    return fr.evaluate(API,{'method':'GET','path':'/Bet/GetBetData','params':{'link':'liangm','Link':'liangm','MarketTypeIds':json.dumps(mts,separators=(',',':'))}})
def main():
    OUT.mkdir(parents=True,exist_ok=True); store=rec.EvidenceStore(OUT); res={'steps':[]}
    def step(n,**k): res['steps'].append(dict(name=n,**k)); print(n,json.dumps(k,ensure_ascii=False)[:700],flush=True)
    with sync_playwright() as p:
        b=c=pg=None
        try:
            b,c,pg=rec.login_flow(p,store,'member','pc',account_override=SEC['DAXIN_TEST_HIER_MEMBER_CUSTOM_ACCOUNT'],password_override=SEC['DAXIN_TEST_HIER_MEMBER_CUSTOM_PASSWORD'])
            fr=rec.wait_game_frame(pg,2001,timeout_ms=18000)
            if not fr: raise RuntimeError('no frame')
            mi=fr.evaluate(API,{'method':'GET','path':'/Member/MemberInfo'}); step('memberinfo_before',data=(mi.get('json') or {}).get('Data'))
            for i in range(20):
                bd=betdata(fr); D=(bd.get('json') or {}).get('Data') or {}
                act=D.get('ActualCloseTime'); 
                if D.get('PeriodNo') and act is not None and float(act)>25 and not D.get('IsPaused'): break
                step('wait_open',period=D.get('PeriodNo'),act=act,paused=D.get('IsPaused')); time.sleep(15)
            odds={str(o['BetNo']):o['Odds'] for o in D.get('OddsDatas') or []}
            items=[{'BetNo':bn,'Odds':str(odds[bn]),'BetMoney':2} for bn,_ in PICK if bn in odds]
            step('before_bet',period=D.get('PeriodNo'),act=D.get('ActualCloseTime'),items=items)
            store.save_json('betdata-before',bd)
            bp={'BetItems':items,'PeriodNo':str(D.get('PeriodNo'))}
            r=fr.evaluate(API,{'method':'POST','path':'/Bet/DoBet/','data':{'betParams':json.dumps(bp,ensure_ascii=False,separators=(',',':'))}})
            store.save_json('dobet',r); J=r.get('json') or {}
            step('dobet',Status=J.get('Status'),items=[{k:x.get(k) for k in('BetId','BetNo','Odds','BetMoney','Status','FailReason')} for x in ((J.get('Data') or {}).get('BetItems') or [])] if isinstance(J.get('Data'),dict) else J.get('Data'))
            time.sleep(3)
            mi=fr.evaluate(API,{'method':'GET','path':'/Member/MemberInfo'}); step('memberinfo_after',data=(mi.get('json') or {}).get('Data'))
            res['period']=D.get('PeriodNo'); res['passed']=J.get('Status')==1
        except Exception as e: step('exception',error=repr(e))
        finally:
            try:
                if pg is not None and '/App/Index' in pg.url: rec.logout(pg,store)
            except Exception: pass
            try:
                if b: b.close()
            except Exception: pass
    store.save_json('bet-result',res); print('PASSED',res.get('passed'),'PERIOD',res.get('period'),'OUT',OUT)
if __name__=='__main__': main()
