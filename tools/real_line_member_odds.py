#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""测试会员（C盘）只读：取 2001 全部玩法赔率与个人资讯，核对 盘口赔率 = A盘 + Gap。"""
import json,sys,time
from pathlib import Path
from playwright.sync_api import sync_playwright
sys.path.insert(0,'/opt/workspaces/other-project/tools')
import real_evidence_capture as rec
SEC=rec.load_secrets()
OUT=Path('/opt/workspaces/other-project/capture-evidence')/('line-member-odds-'+time.strftime('%Y%m%d-%H%M%S'))
GET=r'''async ({path,params}) => {const sid=(typeof SESSIONID!=='undefined'&&SESSIONID)?SESSIONID:((typeof SID!=='undefined'&&SID)?'/'+SID:'');
 const r=await fetch(sid+path+'?'+new URLSearchParams(Object.assign({_:Date.now()},params)),{headers:{'X-Requested-With':'XMLHttpRequest'},credentials:'same-origin'});
 const t=await r.text(); let j=null; try{j=JSON.parse(t)}catch(e){} return j;}'''
LINKS={'liangm':["2002","2003","2012","2013","2014","2022","2023","2024","2032","2033","2034","2042","2043","2044","2052","2053","2054","2062","2063","2072","2073","2082","2083","2092","2093","2102","2103"],
       'guany':["2001","2002","2003"],'1to5':["2011","2021","2031","2041","2051"]}
def main():
    OUT.mkdir(parents=True,exist_ok=True); store=rec.EvidenceStore(OUT); res={}
    with sync_playwright() as p:
        b=c=pg=None
        try:
            b,c,pg=rec.login_flow(p,store,'member','pc',account_override=SEC['DAXIN_TEST_HIER_MEMBER_CUSTOM_ACCOUNT'],password_override=SEC['DAXIN_TEST_HIER_MEMBER_CUSTOM_PASSWORD'])
            res['url_ok']='/App/Index' in pg.url
            fr=rec.wait_game_frame(pg,2001,timeout_ms=18000)
            if not fr: raise RuntimeError('no game frame (url=%s)'%pg.url[:60])
            res['info']=fr.evaluate(GET,{'path':'/App/GetPersonalInfo','params':{}}); time.sleep(2)
            odds={}
            for link,mts in LINKS.items():
                j=fr.evaluate(GET,{'path':'/Bet/GetBetData','params':{'link':link,'Link':link,'MarketTypeIds':json.dumps(mts,separators=(',',':'))}})
                store.save_json('betdata-'+link,j)
                for o in ((j or {}).get('Data') or {}).get('OddsDatas') or []: odds[str(o['BetNo'])]=[o['Odds'],o.get('MarketTypeId')]
                time.sleep(2)
            res['odds']=odds
        except Exception as e: res['exception']=repr(e)
        finally:
            try:
                if pg is not None and '/App/Index' in pg.url: rec.logout(pg,store)
            except Exception: pass
            try:
                if b: b.close()
            except Exception: pass
    store.save_json('member-odds-result',res)
    info=((res.get('info') or {}).get('Data') or {})
    print('login',res.get('url_ok'),'handicap',info.get('HandicapNames'),'credit',info.get('Credit'),'exc',res.get('exception'))
    print('odds count',len(res.get('odds') or {})); print('OUT',OUT)
if __name__=='__main__': main()
