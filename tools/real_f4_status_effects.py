#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""F4 真实站账号状态语义取证：停用/锁定/停押对登录与下注的可逆验证。

纪律：低频、单代理会话执行状态写；目标账号逐个登录探测；finally 恢复全部状态。
凭据只读 /opt/ops/secrets/daxin.env，不输出密码/安全码。
"""
import json, sys, time, urllib.parse
from pathlib import Path
from playwright.sync_api import sync_playwright
sys.path.insert(0,'/opt/workspaces/other-project/tools')
import real_evidence_capture as rec

ROOT=Path('/opt/workspaces/other-project')
STAMP=time.strftime('%Y%m%d-%H%M%S')
OUT=ROOT/'capture-evidence'/('f4-status-effects-'+STAMP)
SEC=rec.load_secrets()
GAME=2001
HUIYUAN_MID=4327489
AGENT2_MID=int(SEC.get('DAXIN_TEST_AGENT2_MEMBER_ID') or 4330039)

def close_all(ctx,browser):
    try:
        if ctx: ctx.close()
    except Exception: pass
    try:
        if browser: browser.close()
    except Exception: pass

def emit_result(store,name,obj):
    store.save_json(name,obj)

def api_eval(fr,method,path,params=None,data=None,use_safe=False):
    """在游戏 iframe 内按真实 cookieless session 调 API；返回状态与 JSON。"""
    script=r'''async ({method,path,params,data,useSafe}) => {
      const sid=(typeof SESSIONID!=='undefined'&&SESSIONID)?SESSIONID:((typeof SID!=='undefined'&&SID)?'/'+SID:'');
      const q=params?('?'+(new URLSearchParams(params)).toString()):'';
      let body=null;
      if(data){
        const fd=new URLSearchParams();
        for(const k of Object.keys(data)) fd.set(k,data[k]);
        if(useSafe){
          const nr=await fetch(sid+'/Member/GetSafeCodeNonce?_='+Date.now(),{headers:{'X-Requested-With':'XMLHttpRequest'},credentials:'same-origin'});
          const nj=await nr.json().catch(()=>null);
          const nonce=nj&&nj.Status===1&&nj.Data?nj.Data:'';
          const raw=window.__f4_safe_plain;
          fd.set('InfoS',callSecret(encodeURIComponent(raw)+(nonce?',N:'+nonce:'')));
        }
        body=fd.toString();
      }
      const opt={method:method,headers:{'X-Requested-With':'XMLHttpRequest'},credentials:'same-origin'};
      if(body){opt.body=body;opt.headers['Content-Type']='application/x-www-form-urlencoded; charset=UTF-8';}
      const r=await fetch(sid+path+q,opt);
      const text=await r.text();
      let json=null; try{json=JSON.parse(text)}catch(e){}
      return {status:r.status,text:text.slice(0,3000),json:json,url:r.url};
    }'''
    # 安全码只在页面上下文瞬时使用，不写证据。
    fr.evaluate('(v)=>window.__f4_safe_plain=v', SEC.get('DAXIN_AGENT_SAFE_PASSWORD',''))
    return fr.evaluate(script, {'method':method,'path':path,'params':params or {},'data':data or {},'useSafe':bool(use_safe)})

def write_status(fr,endpoint,mid):
    return api_eval(fr,'POST','/Member/'+endpoint,None,{'MemberId':str(mid),'GameId':str(GAME)},True)

def login_probe(p,label,end,account,password,member_bet_probe=False):
    out=OUT/label; store=rec.EvidenceStore(out)
    res={'label':label,'account':account,'passed':False,'logged_in':False}
    browser=ctx=page=None
    try:
        browser,ctx,page=rec.login_flow(p,store,end,'pc',account_override=account,password_override=password)
        res['final_url']=page.url
        fp=out/'maps'/'pc-dologin-response.json'
        if fp.exists():
            obj=json.loads(fp.read_text(encoding='utf-8'))
            res['dologin_status']=obj.get('status')
            res['dologin_json']=obj.get('response_json')
            res['dologin_text']=obj.get('response_text')
        res['logged_in']=('/App/Index' in page.url) or ('/Member/GetAgreement' in page.url) or ('/Member/BindOtp' in page.url) or ('/Member/ChangeCustomAccount' in page.url)
        if member_bet_probe and res['logged_in']:
            fr=rec.wait_game_frame(page,GAME,timeout_ms=18000)
            res['game_frame']=bool(fr)
            if fr:
                mi=api_eval(fr,'GET','/Member/MemberInfo',{'GameId':str(GAME),'_':str(int(time.time()*1000))})
                res['memberinfo_before']=mi.get('json')
                bd=api_eval(fr,'GET','/Bet/GetBetData',{'GameId':str(GAME),'_':str(int(time.time()*1000))})
                res['betdata_status']=bd.get('status')
                data=(bd.get('json') or {}).get('Data') or {}
                odds=data.get('OddsDatas') or []
                row=next((x for x in odds if str(x.get('BetNo'))=='200201'),None) or (odds[0] if odds else {})
                period=str(data.get('PeriodNo') or '')
                bp={'BetItems':[{'BetNo':str(row.get('BetNo') or '200201'),'Odds':str(row.get('Odds') or ''),'BetMoney':2}],'PeriodNo':period}
                res['bet_attempt_shape']={'BetNo':bp['BetItems'][0]['BetNo'],'Odds':bp['BetItems'][0]['Odds'],'BetMoney':2,'PeriodNo':period}
                time.sleep(2.5)
                rr=api_eval(fr,'POST','/Bet/DoBet/',None,{'betParams':json.dumps(bp,ensure_ascii=False,separators=(',',':'))})
                res['dobet_http_status']=rr.get('status')
                res['dobet_response']=rr.get('json') if rr.get('json') is not None else rr.get('text')
                time.sleep(2)
                mi2=api_eval(fr,'GET','/Member/MemberInfo',{'GameId':str(GAME),'_':str(int(time.time()*1000))})
                res['memberinfo_after']=mi2.get('json')
        res['passed']=True
    except Exception as e:
        res['exception']=repr(e)
        store.emit(kind='probe_exception',error=repr(e)[:300])
    finally:
        try:
            if page is not None and res.get('logged_in'): rec.logout(page,store)
        except Exception: pass
        close_all(ctx,browser)
    store.save_json('probe-result',res)
    return res

def main():
    summary={'started':time.strftime('%F %T'),'out':str(OUT),'steps':[],'restored':False,'passed':False}
    OUT.mkdir(parents=True,exist_ok=True)
    agent_store=rec.EvidenceStore(OUT/'agent-control-session')
    with sync_playwright() as p:
        browser=ctx=page=None
        try:
            print('F4_PHASE login_control_agent',flush=True)
            browser,ctx,page=rec.login_flow(p,agent_store,'agent','pc')
            fr=rec.wait_game_frame(page,GAME,timeout_ms=20000)
            if not fr: raise RuntimeError('agent game frame missing')
            # 只读补充：账号行、MoneyType=2 可见性、GetSaveDraw 权限/schema，供 F5/F6 前置判断。
            readonly={}
            for name,path,params in [
                ('member_level11_all','/Member/GetMemberList',{'MemberLevel':'11','status':'0','moneytype':'0','membertype':'0','pagesize':'100'}),
                ('agent_level3_all','/Member/GetMemberList',{'MemberLevel':'3','status':'0','moneytype':'0','membertype':'0','pagesize':'100'}),
                ('member_level11_cash','/Member/GetMemberList',{'MemberLevel':'11','status':'0','moneytype':'2','membertype':'0','pagesize':'100'}),
                ('agent_level3_cash','/Member/GetMemberList',{'MemberLevel':'3','status':'0','moneytype':'2','membertype':'0','pagesize':'100'}),
                ('savedraw_huiyuan','/Member/GetSaveDraw',{'memberid':str(HUIYUAN_MID)}),
                ('savedraw_agent2','/Member/GetSaveDraw',{'memberid':str(AGENT2_MID)}),
            ]:
                time.sleep(1.5)
                readonly[name]=api_eval(page,'GET',path,params)
            agent_store.save_json('readonly-moneytype-savedraw',readonly)
            summary['steps'].append({'name':'readonly_moneytype_savedraw','saved':True})

            def w(endpoint,mid,label):
                time.sleep(4)
                r=write_status(page,endpoint,mid)
                agent_store.save_json(label,r)
                summary['steps'].append({'name':label,'response':r.get('json'),'http_status':r.get('status')})
                return (r.get('json') or {}).get('Status')==1

            def restore_all():
                ok=[]
                for endpoint,mid,label in [
                    ('ResumeDisabledMember',HUIYUAN_MID,'restore_huiyuan_enable'),
                    ('ResumeLockedMember',HUIYUAN_MID,'restore_huiyuan_unlock'),
                    ('ResumePausedMember',HUIYUAN_MID,'restore_huiyuan_resume'),
                    ('ResumeDisabledMember',AGENT2_MID,'restore_agent2_enable'),
                    ('ResumeLockedMember',AGENT2_MID,'restore_agent2_unlock'),
                    ('ResumePausedMember',AGENT2_MID,'restore_agent2_resume'),
                ]:
                    try: ok.append((label,w(endpoint,mid,label)))
                    except Exception as e: ok.append((label,'exception '+repr(e)))
                summary['restore_results']=ok
                summary['restored']=all(x[1] is True for x in ok)

            # 1) 会员停用：验证登录是否阻断。
            print('F4_PHASE member_disable',flush=True)
            if w('DisableMember',HUIYUAN_MID,'write_huiyuan_disable'):
                time.sleep(18)
                r=login_probe(p,'member-disabled-login','member',SEC.get('DAXIN_MEMBER_USERNAME','huiyuan1111'),SEC['DAXIN_MEMBER_PASSWORD'])
                summary['steps'].append({'name':'member_disabled_login_probe','result':r})
                w('ResumeDisabledMember',HUIYUAN_MID,'write_huiyuan_enable_after_disable')
                time.sleep(20)

            # 2) 会员锁定：验证登录是否阻断（手动锁定路径，补足既有风控锁定证据）。
            print('F4_PHASE member_lock',flush=True)
            if w('LockMember',HUIYUAN_MID,'write_huiyuan_lock'):
                time.sleep(18)
                r=login_probe(p,'member-locked-login','member',SEC.get('DAXIN_MEMBER_USERNAME','huiyuan1111'),SEC['DAXIN_MEMBER_PASSWORD'])
                summary['steps'].append({'name':'member_locked_login_probe','result':r})
                w('ResumeLockedMember',HUIYUAN_MID,'write_huiyuan_unlock_after_lock')
                time.sleep(20)

            # 3) 会员停押：验证是否仍能登录，并做最低 2 元下注探测；若停押生效应业务失败不扣款。
            print('F4_PHASE member_pause_bet',flush=True)
            if w('PauseMember',HUIYUAN_MID,'write_huiyuan_pause'):
                time.sleep(18)
                r=login_probe(p,'member-paused-login-bet','member',SEC.get('DAXIN_MEMBER_USERNAME','huiyuan1111'),SEC['DAXIN_MEMBER_PASSWORD'],member_bet_probe=True)
                summary['steps'].append({'name':'member_paused_login_bet_probe','result':r})
                w('ResumePausedMember',HUIYUAN_MID,'write_huiyuan_resume_after_pause')
                time.sleep(20)

            # 4) 代理停用/停押对代理自身登录的影响；锁定登录已有明确真实风控证据，这里仍用低频手工锁定补一条。
            agent_acct=SEC.get('DAXIN_TEST_AGENT2_CUSTOM_ACCOUNT') or SEC.get('DAXIN_TEST_AGENT2_ORIGINAL_ACCOUNT')
            agent_pw=SEC.get('DAXIN_TEST_AGENT2_CUSTOM_PASSWORD') or SEC.get('DAXIN_TEST_AGENT2_PASSWORD')
            for label,endpoint,resume in [
                ('agent2_disabled','DisableMember','ResumeDisabledMember'),
                ('agent2_paused','PauseMember','ResumePausedMember'),
            ]:
                print('F4_PHASE '+label,flush=True)
                if w(endpoint,AGENT2_MID,'write_'+label):
                    time.sleep(18)
                    r=login_probe(p,label+'-login','agent',agent_acct,agent_pw)
                    summary['steps'].append({'name':label+'_login_probe','result':r})
                    w(resume,AGENT2_MID,'write_resume_'+label)
                    time.sleep(20)

            print('F4_PHASE restore_verify',flush=True)
            restore_all()
            summary['passed']=summary['restored']
        except Exception as e:
            summary['exception']=repr(e)
            agent_store.emit(kind='f4_exception',error=repr(e)[:300])
            try:
                restore_all()
            except Exception as ee:
                summary['restore_exception']=repr(ee)
        finally:
            try:
                if page is not None: rec.logout(page,agent_store)
            except Exception: pass
            close_all(ctx,browser)
    summary['finished']=time.strftime('%F %T')
    (OUT/'f4-status-effects-summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    print('F4_SUMMARY '+json.dumps({'out':str(OUT),'passed':summary.get('passed'),'restored':summary.get('restored'),'exception':summary.get('exception')},ensure_ascii=False),flush=True)

if __name__=='__main__':
    main()
