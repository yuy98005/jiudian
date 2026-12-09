#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""F4 停押下注阻断补证：控制代理低频停押/恢复 huiyuan111，会员会话内直接 DoBet 2 元探测。"""
import json,sys,time
from pathlib import Path
from playwright.sync_api import sync_playwright
sys.path.insert(0,'/opt/workspaces/other-project/tools')
import real_evidence_capture as rec
from real_f4_status_effects import api_eval, write_status, close_all, SEC, HUIYUAN_MID, GAME

ROOT=Path('/opt/workspaces/other-project'); OUT=ROOT/'capture-evidence'/('f4-pause-dobet-'+time.strftime('%Y%m%d-%H%M%S'))
MARKETS=["2002","2003","2012","2013","2014","2022","2023","2024","2032","2033","2034","2042","2043","2044","2052","2053","2054","2062","2063","2072","2073","2082","2083","2092","2093","2102","2103"]

def fetch_betdata(fr):
    return api_eval(fr,'GET','/Bet/GetBetData',{'link':'liangm','MarketTypeIds':json.dumps(MARKETS,separators=(',',':')),'Link':'liangm','_':str(int(time.time()*1000))})

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    control_store=rec.EvidenceStore(OUT/'agent-control')
    member_store=rec.EvidenceStore(OUT/'member-paused-dobet')
    res={'out':str(OUT),'passed':False,'restored':False,'steps':[]}
    with sync_playwright() as p:
        cb=cc=cp=mb=mc=mp=None
        try:
            cb,cc,cp=rec.login_flow(p,control_store,'agent','pc')
            time.sleep(2)
            wr=write_status(cp,'PauseMember',HUIYUAN_MID);control_store.save_json('write-pause',wr)
            res['steps'].append({'name':'write_pause','response':wr.get('json')})
            if (wr.get('json') or {}).get('Status')!=1: raise RuntimeError('pause write failed')
            time.sleep(15)
            mb,mc,mp=rec.login_flow(p,member_store,'member','pc',account_override=SEC.get('DAXIN_MEMBER_USERNAME','huiyuan1111'),password_override=SEC['DAXIN_MEMBER_PASSWORD'])
            res['steps'].append({'name':'member_login','url':mp.url,'logged':'/App/Index' in mp.url})
            fr=rec.wait_game_frame(mp,GAME,timeout_ms=18000)
            if not fr: raise RuntimeError('member game frame missing')
            bd=None;data={}
            for _ in range(8):
                bd=fetch_betdata(fr);data=(bd.get('json') or {}).get('Data') or {}
                if float(data.get('CloseTime') or 0)>8: break
                time.sleep(10)
            member_store.save_json('betdata-paused',bd)
            rows=data.get('OddsDatas') or []
            row=next((x for x in rows if isinstance(x,dict) and str(x.get('BetNo'))=='200201'),None) or next((x for x in rows if isinstance(x,dict)),{})
            mi=api_eval(fr,'GET','/Member/MemberInfo',{'_':str(int(time.time()*1000))})
            member_store.save_json('memberinfo-before',mi)
            bp={'BetItems':[{'BetNo':str(row.get('BetNo') or '200201'),'Odds':str(row.get('Odds') or ''),'BetMoney':2}],'PeriodNo':str(data.get('PeriodNo') or '')}
            res['bet_attempt']={'shape':bp,'betdata_ispaused':data.get('IsPaused'),'close_time':data.get('CloseTime')}
            time.sleep(3)
            rr=api_eval(fr,'POST','/Bet/DoBet/',None,{'betParams':json.dumps(bp,ensure_ascii=False,separators=(',',':'))})
            member_store.save_json('dobet-paused-attempt',rr)
            time.sleep(2)
            mi2=api_eval(fr,'GET','/Member/MemberInfo',{'_':str(int(time.time()*1000))})
            member_store.save_json('memberinfo-after',mi2)
            res['steps'].append({'name':'paused_memberinfo','json':mi.get('json')})
            res['steps'].append({'name':'paused_betdata_ispaused','value':data.get('IsPaused')})
            res['steps'].append({'name':'paused_dobet','http_status':rr.get('status'),'json':rr.get('json'),'text':rr.get('text')})
            res['steps'].append({'name':'paused_memberinfo_after','json':mi2.get('json')})
            res['passed']=bool(mi.get('json') and rr.get('status')==200)
        except Exception as e:
            res['exception']=repr(e)
        finally:
            # 恢复停押；即使会员探测失败也执行。
            try:
                if cp is not None:
                    time.sleep(4)
                    rw=write_status(cp,'ResumePausedMember',HUIYUAN_MID);control_store.save_json('write-resume',rw)
                    res['restored']=(rw.get('json') or {}).get('Status')==1
            except Exception as e:res['restore_exception']=repr(e)
            try:
                if mp is not None and '/App/Index' in mp.url: rec.logout(mp,member_store)
            except Exception: pass
            try:
                if cp is not None: rec.logout(cp,control_store)
            except Exception: pass
            close_all(mc,mb);close_all(cc,cb)
    res['finished']=time.strftime('%F %T')
    (OUT/'pause-dobet-summary.json').write_text(json.dumps(res,ensure_ascii=False,indent=2),encoding='utf-8')
    print('PAUSE_DOBET '+json.dumps({'out':str(OUT),'passed':res.get('passed'),'restored':res.get('restored'),'exception':res.get('exception')},ensure_ascii=False),flush=True)
if __name__=='__main__': main()
