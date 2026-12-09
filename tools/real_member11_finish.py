#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json,sys,time,shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
sys.path.insert(0,'/opt/workspaces/other-project/tools')
import real_evidence_capture as rec
import real_agent2_init_chain as h
import real_member11_chain as c8
BASE=Path('/opt/workspaces/other-project/capture-evidence'); DATE='20261209'; P='DAXIN_TEST_MEMBER1_'
def outd(n):
 o=BASE/(n+'-'+DATE)
 if o.exists():shutil.rmtree(o)
 return o
def finish_init(p):
 out=outd('member11-init-finish');store=rec.EvidenceStore(out);res={'passed':False,'steps':[]};browser=ctx=page=None;logged=False
 try:
  browser,ctx,page=rec.login_flow(p,store,'member','pc',account_override=h.secret(P+'ORIGINAL_ACCOUNT'),password_override=h.secret(P+'PASSWORD'))
  logged='Login' not in page.url;h.step(store,res,'login',url=page.url,logged=logged)
  if not logged:raise RuntimeError('login failed')
  h.tap_write_endpoints(ctx,store)
  if '/Member/GetAgreement' in page.url:
   store.save_page('member-agreement',page.content())
   page.evaluate('''async()=>{const sid=(typeof SID!=='undefined'&&SID)?'/'+SID:'';await fetch(sid+'/Member/AcceptAgreement?_='+Date.now(),{headers:{'X-Requested-With':'XMLHttpRequest'}});location.href=sid+'/App/Index'}''')
   page.wait_for_timeout(8000)
  h.step(store,res,'after_agreement',url=page.url)
  if '/Member/BindOtp' in page.url:
   page.locator('#giveup').click();page.wait_for_timeout(1200)
   page.locator('.layui-layer-btn a',has_text='暂不绑订').last.click();page.wait_for_timeout(1200)
   page.locator('.layui-layer-btn a',has_text='暂不绑订').last.click();page.wait_for_timeout(7000)
   if '/Member/GetAgreement' in page.url:
    page.evaluate('''async()=>{const sid=(typeof SID!=='undefined'&&SID)?'/'+SID:'';await fetch(sid+'/Member/AcceptAgreement?_='+Date.now(),{headers:{'X-Requested-With':'XMLHttpRequest'}});location.href=sid+'/App/Index'}''')
    page.wait_for_timeout(8000)
  h.step(store,res,'before_custom',url=page.url)
  if '/Member/ChangeCustomAccount' not in page.url:raise RuntimeError('not custom page '+page.url)
  store.save_page('member-custom-form',page.content());store.shot(page,'member-custom-form')
  custom=h.customgen();newpw=h.pwgen();h.upsert_secret(P+'CUSTOM_ACCOUNT_PENDING',custom);h.upsert_secret(P+'CUSTOM_PASSWORD_PENDING',newpw)
  for sel,val in [('#custom_account',custom),('#old_password',h.secret(P+'PASSWORD')),('#new_pwd',newpw),('#confirm_password',newpw)]:page.locator(sel).fill(val)
  page.locator('#btn_submit').click();page.wait_for_timeout(8000)
  arr=c8.parse_taps(out,'SetCustomAccount');store.save_json('setcustom11-taps-parsed',arr)
  final=arr[-1].get('response_json') if arr else None;h.step(store,res,'set_custom',statuses=[x.get('response_json',{}).get('Status') for x in arr],final=final,url=page.url)
  if not((final and final.get('Status')==1) or '/App/Index' in page.url):raise RuntimeError('custom failed')
  h.upsert_secret(P+'CUSTOM_ACCOUNT',custom);h.upsert_secret(P+'CUSTOM_PASSWORD',newpw);res['passed']=True;res['custom_account']=custom
 except Exception as e:h.step(store,res,'exception',error=repr(e));res['exception']=repr(e)
 finally:
  if logged and page is not None:rec.logout(page,store)
  h.close_all(ctx,browser)
 (out/'init-finish-result.json').write_text(json.dumps(res,ensure_ascii=False,indent=2),encoding='utf-8')
 return res
def verify(p):
 return c8.member_init(p,h.secret(P+'CUSTOM_ACCOUNT'),h.secret(P+'CUSTOM_PASSWORD'),True)
def delete_ui(p):
 out=outd('member11-delete-ui');store=rec.EvidenceStore(out);res={'passed':False,'steps':[]};browser=ctx=page=None;logged=False
 try:
  browser,ctx,page=rec.login_flow(p,store,'agent','pc');logged='/App/Index' in page.url
  if not logged:raise RuntimeError('login failed')
  h.tap_write_endpoints(ctx,store);fr,state=h.wait_game_frame_fixed(page,2001)
  acct=h.secret(P+'ORIGINAL_ACCOUNT')
  fr.evaluate("() => G.util.setHash('#!account.list?MemberLevel=11&status=0&account=%s')"%acct)
  page.wait_for_timeout(6500);store.save_page('member11-list-delete',fr.content());store.shot(page,'member11-list-delete')
  rows=fr.evaluate('''()=>[...document.querySelectorAll('.fn-iscandelete')].map(e=>({memberid:e.dataset.memberid,visible:!!(e.offsetWidth||e.offsetHeight)}))''')
  h.step(store,res,'delete_links',rows=rows)
  fr.locator('.fn-iscandelete').first.click();page.wait_for_timeout(1200)
  fr.locator('.layui-layer-btn a',has_text='确定').last.click();page.wait_for_timeout(2500)
  h.handle_safe_dialog(fr,page,store,res);page.wait_for_timeout(5000)
  arr=c8.parse_taps(out,'DeleteMember');store.save_json('deletemember11-taps-parsed',arr)
  final=arr[-1].get('response_json') if arr else None;h.step(store,res,'delete_response',count=len(arr),statuses=[x.get('response_json',{}).get('Status') for x in arr],final=final)
  res['passed']=bool(final and final.get('Status')==1)
 except Exception as e:h.step(store,res,'exception',error=repr(e));res['exception']=repr(e)
 finally:
  if logged and page is not None:rec.logout(page,store)
  h.close_all(ctx,browser)
 (out/'delete-ui-result.json').write_text(json.dumps(res,ensure_ascii=False,indent=2),encoding='utf-8')
 return res
def main():
 results=[]
 with sync_playwright() as p:
  for name,fn in [('init_finish',finish_init),('verify',verify),('delete_ui',delete_ui)]:
   print('PHASE_START',name,flush=True);r=fn(p);results.append({'phase':name,'passed':r.get('passed'),'custom_account':r.get('custom_account'),'exception':r.get('exception')});print('PHASE_END '+json.dumps(results[-1],ensure_ascii=False),flush=True)
   if not r.get('passed') and name!='verify':break
   time.sleep(8)
 summary={'results':results,'passed':bool(results and all(x.get('passed') for x in results))};(BASE/('member11-finish-summary-'+DATE+'.json')).write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8');print('CHAIN_RESULT '+json.dumps(summary,ensure_ascii=False),flush=True)
if __name__=='__main__':main()
