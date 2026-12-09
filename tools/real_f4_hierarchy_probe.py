#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""F4 层级传播真实取证：在测试代理2下建 0 额度会员，验证上级停用/锁定/停押对下级登录与盘口状态的影响。

可逆纪律：每次仅改 agent2 一个状态并立即恢复；测试会员 0 额度，不删除已初始化账号。
"""
import json,sys,time,secrets as pysecrets,urllib.parse
from pathlib import Path
from playwright.sync_api import sync_playwright
sys.path.insert(0,'/opt/workspaces/other-project/tools')
import real_evidence_capture as rec
from real_f4_status_effects import api_eval, write_status, close_all, SEC, AGENT2_MID, GAME

ROOT=Path('/opt/workspaces/other-project'); OUT=ROOT/'capture-evidence'/('f4-hierarchy-'+time.strftime('%Y%m%d-%H%M%S'))
MARKETS=["2002","2003","2012","2013","2014","2022","2023","2024","2032","2033","2034","2042","2043","2044","2052","2053","2054","2062","2063","2072","2073","2082","2083","2092","2093","2102","2103"]

def cipher(ctxobj,parts):
    raw=','.join(urllib.parse.quote(str(x),safe='') for x in parts)
    return ctxobj.evaluate('(p)=>callSecret(p)',raw)

def post_data(ctx,path,obj,use_safe=False):
    return api_eval(ctx,'POST',path,None,{'Data':json.dumps(obj,ensure_ascii=False,separators=(',',':'))},use_safe)

def rw_template(mid):
    fp=ROOT/'capture-evidence/member11-returnwater-resume-20261209/maps/write-taps.jsonl'
    for line in fp.read_text(encoding='utf-8').splitlines():
        x=json.loads(line)
        if 'UpdateMemberLimitWater' not in x.get('url','') or (x.get('response_json') or {}).get('Status')!=1: continue
        raw=urllib.parse.parse_qs(x.get('post_data') or '').get('Data',[''])[0]
        obj=json.loads(raw);obj['MemberId']=str(mid)
        return obj
    raise RuntimeError('missing UpdateMemberLimitWater template')

def create_payload(acct,pwd,fr):
    return {
      'Info':cipher(fr,[acct,pwd]),'ParentId':str(AGENT2_MID),'MemberLevel':'11','Nickname':'F4层级测试','AccountMemo':'',
      'BalanceGroupSetting':[{'BalanceGroup':'1','ParentHoldRateQuick':'0','ProfitLimitRate':'0','Amount':'0','IsNextDayAmountEnabled':False,'NextDayAmount':'0'}],
      'CompetitionSetting':[],'GameSetting':[],
      'HoldSetting':[{'GameId':gid,'HoldRate':'0'} for gid in [2001,2002,2003,2102,2103,2202,2203,2300,2301]],
      'IsMultipleBet':True,
    }

def betdata(fr):
    return api_eval(fr,'GET','/Bet/GetBetData',{'link':'liangm','MarketTypeIds':json.dumps(MARKETS,separators=(',',':')),'Link':'liangm','_':str(int(time.time()*1000))})

def simple_login_probe(p,label,account,password):
    out=OUT/label;store=rec.EvidenceStore(out);res={'label':label,'logged_in':False}
    b=c=pg=None
    try:
        b,c,pg=rec.login_flow(p,store,'member','pc',account_override=account,password_override=password)
        fp=out/'maps'/'pc-dologin-response.json'
        if fp.exists():
            obj=json.loads(fp.read_text(encoding='utf-8'))
            res.update({'dologin_json':obj.get('response_json'),'dologin_status':obj.get('status')})
        res.update({'final_url':pg.url,'logged_in':'/App/Index' in pg.url,'passed':True})
    except Exception as e:res['exception']=repr(e)
    finally:
        try:
            if pg is not None and res.get('logged_in'):rec.logout(pg,store)
        except Exception:pass
        close_all(c,b)
    store.save_json('probe-result',res)
    return res

def active_snapshot(fr,store,label,do_bet=False):
    out={}
    mi=api_eval(fr,'GET','/Member/MemberInfo',{'_':str(int(time.time()*1000))})
    bd=betdata(fr)
    out['memberinfo']=mi;out['betdata']=bd
    data=(bd.get('json') or {}).get('Data') or {}
    rows=data.get('OddsDatas') or []
    row=next((x for x in rows if isinstance(x,dict) and str(x.get('BetNo'))=='200201'),None) or next((x for x in rows if isinstance(x,dict)),{})
    if do_bet:
        bp={'BetItems':[{'BetNo':str(row.get('BetNo') or '200201'),'Odds':str(row.get('Odds') or ''),'BetMoney':2}],'PeriodNo':str(data.get('PeriodNo') or '')}
        out['bet_attempt_shape']=bp
        time.sleep(2)
        out['dobet']=api_eval(fr,'POST','/Bet/DoBet/',None,{'betParams':json.dumps(bp,ensure_ascii=False,separators=(',',':'))})
    store.save_json(label,out)
    return out

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    cs=rec.EvidenceStore(OUT/'agent2-control'); ms=rec.EvidenceStore(OUT/'child-session')
    res={'out':str(OUT),'passed':False,'restored':False,'steps':[]}
    acct='f4'+str(pysecrets.randbelow(90000000)+10000000)[:8]
    oldpw='Pw'+pysecrets.token_hex(4)+'a1'
    custom='f4c'+str(pysecrets.randbelow(90000000)+10000000)[:8]
    newpw='Np'+pysecrets.token_hex(4)+'a1'
    # 账号写入 secrets 便于后续手工审计；密码不落证据/终端。
    def upsert(k,v):
        fp=Path('/opt/ops/secrets/daxin.env');lines=fp.read_text(encoding='utf-8').splitlines();pref=k+'='
        lines=[x for x in lines if not x.startswith(pref)]+[pref+v]
        fp.write_text('\n'.join(lines)+'\n',encoding='utf-8')
    with sync_playwright() as p:
        cb=cc=cp=mb=mc=mp=None;mid=None
        try:
            cb,cc,cp=rec.login_flow(p,cs,'agent','pc')
            cfr=rec.wait_game_frame(cp,GAME,timeout_ms=18000)
            if not cfr: raise RuntimeError('control game frame missing')
            # 1) 首次运行时在 agent2 下创建 0 额度会员；若已有中断遗留账号则复用，避免重复开户。
            existing_mid=SEC.get('DAXIN_TEST_HIER_MEMBER_ID')
            if existing_mid:
                mid=int(existing_mid)
                acct=SEC.get('DAXIN_TEST_HIER_MEMBER_ORIGINAL_ACCOUNT') or acct
                oldpw=SEC.get('DAXIN_TEST_HIER_MEMBER_PASSWORD') or oldpw
                res['steps'].append({'name':'reuse_child','member_id':mid,'account':acct})
            else:
                payload=create_payload(acct,oldpw,cfr)
                cr=post_data(cfr,'/Member/CreateMember',payload,True);cs.save_json('create-child',{'http_status':cr.get('status'),'json':cr.get('json'),'text':cr.get('text')})
                res['steps'].append({'name':'create_child','response':cr.get('json'),'account':acct})
                if (cr.get('json') or {}).get('Status')!=1: raise RuntimeError('create child failed')
                mid=int((cr.get('json') or {}).get('Data'))
                upsert('DAXIN_TEST_HIER_MEMBER_ORIGINAL_ACCOUNT',acct);upsert('DAXIN_TEST_HIER_MEMBER_PASSWORD',oldpw);upsert('DAXIN_TEST_HIER_MEMBER_ID',str(mid))
                time.sleep(5)
                rw=rw_template(mid)
                rr=post_data(cfr,'/Member/UpdateMemberLimitWater',rw,True);cs.save_json('child-returnwater',{'http_status':rr.get('status'),'json':rr.get('json'),'text':rr.get('text')})
                res['steps'].append({'name':'child_returnwater','response':rr.get('json'),'member_id':mid})
                if (rr.get('json') or {}).get('Status')!=1: raise RuntimeError('child returnwater failed')
                time.sleep(12)

            # 2) 子会员首次登录并 API 初始化 OTP/custom；保持这个会话做“已登录会话”探测。
            mb,mc,mp=rec.login_flow(p,ms,'member','pc',account_override=acct,password_override=oldpw)
            ms.save_json('initial-login-url',{'url':mp.url})
            sk=api_eval(mp,'POST','/Member/SkipOtp',None,{})
            ms.save_json('skip-otp',sk);time.sleep(3)
            sc=api_eval(mp,'POST','/Member/SetCustomAccount',None,{'Info':cipher(mp,[custom,newpw,oldpw])})
            ms.save_json('set-custom',{'http_status':sc.get('status'),'json':sc.get('json'),'text':sc.get('text')})
            # 直接 API 曾因真实站返回 Status=3 失败；失败时不重试 API，改用同一会话的真实表单路径补证。
            if (sc.get('json') or {}).get('Status')!=1:
                ms.save_page('custom-form-before-ui-submit',mp.content())
                for sel,val in [('#custom_account',custom),('#old_password',oldpw),('#new_pwd',newpw),('#confirm_password',newpw)]:
                    mp.locator(sel).fill(val)
                mp.locator('#btn_submit').click()
                mp.wait_for_timeout(8000)
                ms.save_json('set-custom-ui-result',{'url':mp.url})
                sc={'json':{'Status':1 if '/App/Index' in mp.url else sc.get('json')},'status':200,'text':'ui fallback'}
            res['steps'].append({'name':'child_initialization','skip':sk.get('json'),'custom':sc.get('json'),'custom_account':custom})
            if (sc.get('json') or {}).get('Status')!=1: raise RuntimeError('set custom failed')
            upsert('DAXIN_TEST_HIER_MEMBER_CUSTOM_ACCOUNT',custom);upsert('DAXIN_TEST_HIER_MEMBER_CUSTOM_PASSWORD',newpw)
            mp.evaluate('()=>{const sid=(typeof SESSIONID!=="undefined"&&SESSIONID)?SESSIONID:((typeof SID!=="undefined"&&SID)?"/"+SID:"");location.href=sid+"/App/Index"}')
            time.sleep(8)
            mfr=rec.wait_game_frame(mp,GAME,timeout_ms=18000)
            if not mfr: raise RuntimeError('child game frame missing')
            base=active_snapshot(mfr,ms,'baseline-active',False)
            res['steps'].append({'name':'baseline_active','memberinfo':base['memberinfo'].get('json'),'betdata_ispaused':((base['betdata'].get('json') or {}).get('Data') or {}).get('IsPaused')})

            # 3) 状态传播矩阵。每次停 15 秒再观测；新登录探测低频间隔。
            matrix=[('pause','PauseMember','ResumePausedMember',True),('disable','DisableMember','ResumeDisabledMember',False),('lock','LockMember','ResumeLockedMember',False)]
            for label,ep,resume,do_bet in matrix:
                wr=write_status(cp,ep,AGENT2_MID);cs.save_json('write-agent2-'+label,{'http_status':wr.get('status'),'json':wr.get('json'),'text':wr.get('text')})
                res['steps'].append({'name':'write_agent2_'+label,'response':wr.get('json')})
                if (wr.get('json') or {}).get('Status')!=1: continue
                time.sleep(15)
                try:
                    snap=active_snapshot(mfr,ms,'active-agent2-'+label,do_bet)
                    res['steps'].append({'name':'active_child_when_agent2_'+label,'memberinfo':snap['memberinfo'].get('json'),'betdata_ispaused':((snap['betdata'].get('json') or {}).get('Data') or {}).get('IsPaused'),'dobet':(snap.get('dobet') or {}).get('json')})
                except Exception as e:
                    res['steps'].append({'name':'active_child_when_agent2_'+label,'exception':repr(e)})
                lp=simple_login_probe(p,'newlogin-agent2-'+label,custom,newpw)
                res['steps'].append({'name':'newlogin_child_when_agent2_'+label,'result':lp})
                rwr=write_status(cp,resume,AGENT2_MID);cs.save_json('restore-agent2-'+label,{'http_status':rwr.get('status'),'json':rwr.get('json'),'text':rwr.get('text')})
                res['steps'].append({'name':'restore_agent2_'+label,'response':rwr.get('json')})
                time.sleep(20)
            res['passed']=True
        except Exception as e:
            res['exception']=repr(e)
        finally:
            # 无论如何恢复 agent2 三类状态。
            restore=[]
            try:
                if cp is not None:
                    for ep,label in [('ResumePausedMember','resume'),('ResumeDisabledMember','enable'),('ResumeLockedMember','unlock')]:
                        time.sleep(3)
                        x=write_status(cp,ep,AGENT2_MID);cs.save_json('final-'+label,x);restore.append((label,(x.get('json') or {}).get('Status')==1))
            except Exception as e:res['restore_exception']=repr(e)
            res['restored']=bool(restore and all(x[1] for x in restore));res['restore_results']=restore
            try:
                if mp is not None and '/App/Index' in mp.url:rec.logout(mp,ms)
            except Exception:pass
            try:
                if cp is not None:rec.logout(cp,cs)
            except Exception:pass
            close_all(mc,mb);close_all(cc,cb)
    res['finished']=time.strftime('%F %T')
    (OUT/'hierarchy-summary.json').write_text(json.dumps(res,ensure_ascii=False,indent=2),encoding='utf-8')
    print('F4_HIERARCHY '+json.dumps({'out':str(OUT),'passed':res.get('passed'),'restored':res.get('restored'),'exception':res.get('exception')},ensure_ascii=False),flush=True)
if __name__=='__main__':main()
