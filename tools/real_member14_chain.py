#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""C8 真实站直属会员 Level11 开户/初始化可逆取证。密码只写 secrets，不输出。"""
import json,os,sys,time,shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
sys.path.insert(0,'/opt/workspaces/other-project/tools')
import real_evidence_capture as rec
import real_agent2_init_chain as h

ROOT=Path('/opt/workspaces/other-project'); BASE=ROOT/'capture-evidence'; DATE='20261211'
h.WRITE_ENDPOINTS=('CreateMember','UpdateMemberLimitWater','SkipOtp','SetCustomAccount','DeleteMember')
PREF='DAXIN_TEST_MEMBER4_'

def outdir(name):
    o=BASE/(name+'-'+DATE)
    if o.exists(): shutil.rmtree(o)
    return o

def parse_taps(out,ep):
    arr=[]
    for t in h.read_taps(out,ep):
        it={'status':t.get('status'),'response_json':t.get('response_json'),'response_text':t.get('response_text'),'form':h.extract_form_data(t.get('post_data'))}
        if it['form'].get('DataJson') is not None: it['data_json']=it['form'].pop('DataJson')
        arr.append(it)
    return arr

def save_parsed(store,out,ep,filename):
    arr=parse_taps(out,ep); store.save_json(filename,arr); return arr

def create_rw(p, account=None):
    out=outdir('member14-create-rw'); store=rec.EvidenceStore(out)
    res={'passed':False,'steps':[],'phase':'create_rw'}; browser=ctx=page=None; logged=False
    acct=account or h.accountgen(); pwd=h.pwgen()
    try:
        browser,ctx,page=rec.login_flow(p,store,'agent','pc')
        logged='/App/Index' in page.url; h.step(store,res,'login',logged=logged,url=page.url)
        if not logged: raise RuntimeError('login failed')
        h.tap_write_endpoints(ctx,store)
        fr,state=h.wait_game_frame_fixed(page,2001); h.step(store,res,'iframe_fixed',before=state)
        fr.evaluate("() => G.util.setHash('#!account.list?MemberLevel=11')")
        page.wait_for_timeout(4500)
        store.save_page('member-list11-rendered',fr.content()); store.shot(page,'member-list11')
        fr.locator('.fn-add-member').first.click()
        page.wait_for_timeout(5000)
        shell=page.main_frame
        store.save_page('select-parent-shell',shell.content()); store.shot(page,'select-parent')
        cnt=shell.locator('#select_parent select[name=MemberLevel]').count()
        h.step(store,res,'parent_selector',count=cnt,main_text=shell.locator('body').inner_text()[:500])
        parent_link=''
        if cnt:
            shell.locator('#select_parent select[name=MemberLevel]').select_option('2')
            page.wait_for_timeout(4200)
            rows=shell.evaluate('''()=>[...document.querySelectorAll('#select_parent #tbody tr')].map(tr=>({text:tr.innerText,links:[...tr.querySelectorAll('a.fn-addsub')].map(a=>({text:a.innerText,name:a.getAttribute('name')}))}))''')
            store.save_json('parent-level2-rows',rows); h.step(store,res,'parent_rows',rows=rows)
            picked=shell.evaluate('''()=>{const as=[...document.querySelectorAll('#select_parent .fn-addsub')].filter(a=>a.innerText.includes('直属会员'));if(!as.length)return null;const a=as[0],n=a.getAttribute('name');a.click();return n}''')
            parent_link=picked or ''; h.step(store,res,'parent_picked',link=parent_link)
            page.wait_for_timeout(6000)
        hcur=fr.evaluate('location.hash')
        if 'account.account_basic' not in hcur:
            # 证据中主号 MemberId=4327465；仅作为选择上级失败时的等价路由回退。
            hstep='#!account.account_basic?MemberLevel=11&parent_id=4327465&memberid=0&parent_account=zzk688&parent_level=2&gameid=2001&type=add'
            fr.evaluate('(h)=>G.util.setHash(h)',hstep); page.wait_for_timeout(6000)
            h.step(store,res,'parent_fallback_hash',hash=hstep)
        h.step(store,res,'open_member_form',hash=fr.evaluate('location.hash'))
        store.save_page('member14-form-rendered',fr.content()); store.shot(page,'member14-form')
        h.install_payload_hook(fr)
        for name,val in [('Account',acct),('Nickname','C8链路测试'),('LoginPwd',pwd),('AgainLoginPwd',pwd),('Amount','0')]: h.fill_name(fr,name,val)
        fields=fr.evaluate('''()=>[...document.querySelectorAll('form input,form select,form textarea')].filter(e=>e.name).map(e=>({name:e.name,type:e.type,value:e.type==='password'?'<redacted>':e.value,required:e.required,visible:!!(e.offsetWidth||e.offsetHeight)}))''')
        store.save_json('before-member14-submit',{'account':acct,'fields':fields})
        fr.locator('.fn-submit').first.click(); h.handle_safe_dialog(fr,page,store,res)
        store.save_page('after-member14-create-submit',fr.content()); store.shot(page,'after-member14-create')
        arr=save_parsed(store,out,'CreateMember','createmember14-taps-parsed')
        final=arr[-1].get('response_json') if arr else None
        h.step(store,res,'create_response',count=len(arr),statuses=[x.get('response_json',{}).get('Status') for x in arr],final=final)
        if not(final and final.get('Status')==1 and str(final.get('Data') or '').isdigit()): raise RuntimeError('CreateMember success not confirmed')
        mid=str(final['Data'])
        h.upsert_secret(PREF+'ORIGINAL_ACCOUNT',acct); h.upsert_secret(PREF+'PASSWORD',pwd); h.upsert_secret(PREF+'MEMBER_ID',mid)
        page.wait_for_timeout(5500)
        h.step(store,res,'after_create_hash',hash=fr.evaluate('location.hash'),member_id=mid)
        store.save_page('member14-returnwater-rendered',fr.content()); store.shot(page,'member14-returnwater')
        fr.evaluate('''()=>{if(window.jQuery&&window.jQuery('.returnwaterrate').length&&!window.jQuery('.returnwaterrate:visible').length){window.jQuery.expr.pseudos.visible=function(){return true};if(window.jQuery.expr[':'])window.jQuery.expr[':'].visible=function(){return true}}}''')
        fr.locator('#account_returnwater input[type=submit][value*="保存"],input[type=submit][value*="保存"]').first.click()
        h.handle_safe_dialog(fr,page,store,res)
        store.save_page('after-member14-rw-submit',fr.content()); store.shot(page,'after-member14-rw')
        rw=save_parsed(store,out,'UpdateMemberLimitWater','update-limitwater11-taps-parsed')
        finalrw=rw[-1].get('response_json') if rw else None
        h.step(store,res,'rw_response',count=len(rw),statuses=[x.get('response_json',{}).get('Status') for x in rw],final=finalrw)
        if not(finalrw and finalrw.get('Status')==1): raise RuntimeError('UpdateMemberLimitWater success not confirmed')
        res.update({'passed':True,'account':acct,'member_id':mid,'browser':browser,'ctx':ctx,'page':page,'store':store,'out':out})
    except Exception as e:
        h.step(store,res,'exception',error=repr(e)); res.update({'exception':repr(e),'browser':browser,'ctx':ctx,'page':page,'store':store,'out':out})
    (out/'member14-create-rw-result.json').write_text(json.dumps({k:v for k,v in res.items() if k not in ('browser','ctx','page','store','out')},ensure_ascii=False,indent=2),encoding='utf-8')
    return res

def member_init(p,acct,oldpw,verify=False):
    name='member14-verify' if verify else 'member14-first-init'; out=outdir(name); store=rec.EvidenceStore(out)
    res={'passed':False,'steps':[],'phase':name}; browser=ctx=page=None; logged=False
    try:
        browser,ctx,page=rec.login_flow(p,store,'member','pc',account_override=acct,password_override=oldpw)
        logged='Login' not in page.url; h.step(store,res,'login',url=page.url,logged=logged)
        if not logged: raise RuntimeError('member login failed')
        h.tap_write_endpoints(ctx,store)
        store.save_page('after-member-login',page.content()); store.shot(page,'after-member-login')
        if not verify:
            if '/Member/BindOtp' not in page.url: raise RuntimeError('expected BindOtp got '+page.url)
            page.locator('#giveup').click(); page.wait_for_timeout(1500)
            store.save_page('member-otp-confirm-1',page.content())
            page.locator('.layui-layer-btn a',has_text='暂不绑订').last.click(); page.wait_for_timeout(1600)
            store.save_page('member-otp-confirm-2',page.content())
            page.locator('.layui-layer-btn a',has_text='暂不绑订').last.click(); page.wait_for_timeout(8000)
            h.step(store,res,'after_otp_skip',url=page.url)
            store.save_json('skipotp-taps',h.read_taps(out,'SkipOtp'))
            if '/Member/ChangeCustomAccount' not in page.url: raise RuntimeError('expected ChangeCustomAccount got '+page.url)
            custom=h.customgen(); newpw=h.pwgen()
            fields=page.evaluate('''()=>[...document.querySelectorAll('input,select,textarea,button')].map(e=>({tag:e.tagName,type:e.type||'',name:e.name||'',id:e.id||'',value:e.type==='password'?'<redacted>':(e.value||''),required:e.required,visible:!!(e.offsetWidth||e.offsetHeight)}))''')
            store.save_json('member-custom-form-fields',fields)
            h.upsert_secret(PREF+'CUSTOM_ACCOUNT_PENDING',custom); h.upsert_secret(PREF+'CUSTOM_PASSWORD_PENDING',newpw)
            for sel,val in [('#custom_account',custom),('#old_password',oldpw),('#new_pwd',newpw),('#confirm_password',newpw)]: page.locator(sel).fill(val)
            page.locator('#btn_submit').click(); page.wait_for_timeout(8000)
            arr=save_parsed(store,out,'SetCustomAccount','setcustom11-taps-parsed')
            final=arr[-1].get('response_json') if arr else None
            ok=bool(final and final.get('Status')==1) or '/App/Index' in page.url
            h.step(store,res,'set_custom_result',statuses=[x.get('response_json',{}).get('Status') for x in arr],final=final,url=page.url)
            if not ok: raise RuntimeError('SetCustomAccount success not confirmed')
            h.upsert_secret(PREF+'CUSTOM_ACCOUNT',custom); h.upsert_secret(PREF+'CUSTOM_PASSWORD',newpw)
            res['custom_account']=custom
        else:
            fr=rec.wait_game_frame(page,2001,timeout_ms=15000)
            h.step(store,res,'game_frame',found=bool(fr),url=fr.url if fr else None)
            if not fr: raise RuntimeError('member game frame missing')
        store.save_page(name+'-final',page.content()); store.shot(page,name+'-final')
        res['passed']=True
    except Exception as e:
        h.step(store,res,'exception',error=repr(e)); res['exception']=repr(e)
    finally:
        if logged and page is not None: rec.logout(page,store)
        h.close_all(ctx,browser)
    (out/(name+'-result.json')).write_text(json.dumps(res,ensure_ascii=False,indent=2),encoding='utf-8')
    return res

def delete_member(sess):
    store=sess['store']; page=sess['page']; out=sess['out']; res={'passed':False,'steps':[]}
    try:
        fr=h.wait_game_frame_fixed(page,2001)[0]
        mid=h.secret(PREF+'MEMBER_ID')
        h.step(store,res,'delete_begin',member_id=mid)
        # 等价于列表“删除”按钮的确认后提交；抓完整 DeleteMember 契约。
        fr.evaluate('''(mid)=>{G.post({url:'/Member/DeleteMember/',data:{memberId:mid,InfoS:undefined},success:function(x){window.__deleteResult=x},error:function(e){window.__deleteError=String(e)}})}''',mid)
        page.wait_for_timeout(2500)
        h.handle_safe_dialog(fr,page,store,res)
        page.wait_for_timeout(5000)
        arr=save_parsed(store,out,'DeleteMember','deletemember14-taps-parsed')
        final=arr[-1].get('response_json') if arr else None
        h.step(store,res,'delete_response',count=len(arr),statuses=[x.get('response_json',{}).get('Status') for x in arr],final=final)
        res['passed']=bool(final and final.get('Status')==1)
    except Exception as e:
        h.step(store,res,'exception',error=repr(e)); res['exception']=repr(e)
    store.save_json('delete-member14-result',res)
    return res

def main():
    started=time.strftime('%Y-%m-%d %H:%M:%S'); results=[]; sess=None
    with sync_playwright() as p:
        try:
            print('PHASE_START create_rw',flush=True)
            sess=create_rw(p); results.append({'phase':'create_rw','passed':sess.get('passed'),'account':sess.get('account'),'member_id':sess.get('member_id'),'exception':sess.get('exception')})
            print('PHASE_END '+json.dumps(results[-1],ensure_ascii=False),flush=True)
            if sess.get('passed'):
                time.sleep(8)
                print('PHASE_START first_init',flush=True)
                r=member_init(p,h.secret(PREF+'ORIGINAL_ACCOUNT'),h.secret(PREF+'PASSWORD'),False); results.append({'phase':'first_init','passed':r.get('passed'),'custom_account':r.get('custom_account'),'exception':r.get('exception')})
                print('PHASE_END '+json.dumps(results[-1],ensure_ascii=False),flush=True)
                if r.get('passed'):
                    time.sleep(8)
                    print('PHASE_START verify',flush=True)
                    r2=member_init(p,h.secret(PREF+'CUSTOM_ACCOUNT'),h.secret(PREF+'CUSTOM_PASSWORD'),True); results.append({'phase':'verify','passed':r2.get('passed'),'exception':r2.get('exception')})
                    print('PHASE_END '+json.dumps(results[-1],ensure_ascii=False),flush=True)
                    time.sleep(5)
            if sess and sess.get('member_id'):
                print('PHASE_START delete_restore',flush=True)
                dr=delete_member(sess); results.append({'phase':'delete_restore','passed':dr.get('passed'),'exception':dr.get('exception')})
                print('PHASE_END '+json.dumps(results[-1],ensure_ascii=False),flush=True)
        finally:
            if sess:
                try:
                    if sess.get('page'): rec.logout(sess['page'],sess['store'])
                except Exception: pass
                h.close_all(sess.get('ctx'),sess.get('browser'))
    summary={'started':started,'finished':time.strftime('%Y-%m-%d %H:%M:%S'),'results':results,'passed':bool(results and all(x.get('passed') for x in results))}
    fp=BASE/('member14-chain-summary-'+DATE+'.json'); fp.write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    print('CHAIN_RESULT '+json.dumps(summary,ensure_ascii=False),flush=True)
if __name__=='__main__': main()
