#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""C8 断点续跑：已创建会员 4330445 的退水/初始化/验证/删除恢复。"""
import json,sys,time,shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
sys.path.insert(0,'/opt/workspaces/other-project/tools')
import real_evidence_capture as rec
import real_agent2_init_chain as h
import real_member11_chain as c8

BASE=Path('/opt/workspaces/other-project/capture-evidence'); DATE='20261209'; PREF='DAXIN_TEST_MEMBER1_'

def outdir(name):
 o=BASE/(name+'-'+DATE)
 if o.exists(): shutil.rmtree(o)
 return o

def returnwater(p):
 out=outdir('member11-returnwater-resume'); store=rec.EvidenceStore(out); res={'passed':False,'steps':[]}
 browser=ctx=page=None; logged=False
 try:
  mid=h.secret(PREF+'MEMBER_ID')
  browser,ctx,page=rec.login_flow(p,store,'agent','pc'); logged='/App/Index' in page.url
  if not logged: raise RuntimeError('login failed')
  h.tap_write_endpoints(ctx,store)
  fr,state=h.wait_game_frame_fixed(page,2001)
  fr.evaluate("() => G.util.setHash('#!account.account_returnwater?memberid=%s&MemberLevel=11&parent_level=2&gameid=2001')"%mid)
  page.wait_for_timeout(7500)
  h.step(store,res,'open',hash=fr.evaluate('location.hash'),member_id=mid)
  store.save_page('returnwater11-rendered',fr.content()); store.shot(page,'returnwater11')
  fr.evaluate('''()=>{if(window.jQuery&&window.jQuery('.returnwaterrate').length&&!window.jQuery('.returnwaterrate:visible').length){window.jQuery.expr.pseudos.visible=function(){return true};if(window.jQuery.expr[':'])window.jQuery.expr[':'].visible=function(){return true}}}''')
  btn=fr.locator('#account_returnwater input[type=submit][value*="保存"],input[type=submit][value*="保存"]').first
  btn.click(timeout=12000)
  h.handle_safe_dialog(fr,page,store,res)
  page.wait_for_timeout(3500)
  store.save_page('after-returnwater11-submit',fr.content()); store.shot(page,'after-returnwater11-submit')
  arr=c8.parse_taps(out,'UpdateMemberLimitWater'); store.save_json('update-limitwater11-taps-parsed',arr)
  final=arr[-1].get('response_json') if arr else None
  h.step(store,res,'rw_response',count=len(arr),statuses=[x.get('response_json',{}).get('Status') for x in arr],final=final)
  if not(final and final.get('Status')==1): raise RuntimeError('rw not confirmed')
  res['passed']=True
 except Exception as e:
  h.step(store,res,'exception',error=repr(e)); res['exception']=repr(e)
 finally:
  if logged and page is not None: rec.logout(page,store)
  h.close_all(ctx,browser)
 (out/'returnwater11-result.json').write_text(json.dumps(res,ensure_ascii=False,indent=2),encoding='utf-8')
 return res

def main():
 results=[]
 with sync_playwright() as p:
  print('PHASE_START returnwater',flush=True)
  r=returnwater(p); results.append({'phase':'returnwater','passed':r.get('passed'),'exception':r.get('exception')})
  print('PHASE_END '+json.dumps(results[-1],ensure_ascii=False),flush=True)
  if r.get('passed'):
   time.sleep(8)
   print('PHASE_START first_init',flush=True)
   r=c8.member_init(p,h.secret(PREF+'ORIGINAL_ACCOUNT'),h.secret(PREF+'PASSWORD'),False); results.append({'phase':'first_init','passed':r.get('passed'),'custom_account':r.get('custom_account'),'exception':r.get('exception')})
   print('PHASE_END '+json.dumps(results[-1],ensure_ascii=False),flush=True)
   if r.get('passed'):
    time.sleep(8)
    print('PHASE_START verify',flush=True)
    r=c8.member_init(p,h.secret(PREF+'CUSTOM_ACCOUNT'),h.secret(PREF+'CUSTOM_PASSWORD'),True); results.append({'phase':'verify','passed':r.get('passed'),'exception':r.get('exception')})
    print('PHASE_END '+json.dumps(results[-1],ensure_ascii=False),flush=True)
  # 删除恢复独立低速会话；无论初始化是否成功，未下注账号都应可删。
  time.sleep(8)
  print('PHASE_START delete_restore',flush=True)
  out=outdir('member11-delete-restore'); store=rec.EvidenceStore(out); dr={'passed':False,'steps':[]}; browser=ctx=page=None; logged=False
  try:
   browser,ctx,page=rec.login_flow(p,store,'agent','pc'); logged='/App/Index' in page.url
   if not logged: raise RuntimeError('delete login failed')
   h.tap_write_endpoints(ctx,store); fr,state=h.wait_game_frame_fixed(page,2001); mid=h.secret(PREF+'MEMBER_ID')
   fr.evaluate('''(mid)=>{window.__deldone=false;function dopost(s){G.post({url:'/Member/DeleteMember/',data:{memberId:mid,InfoS:s},fn:dopost,success:function(x){window.__deleteLast=x;if(x.Status==7){Global.UseSafePassword=true;G.util.usesafepassword(dopost)}else{window.__deldone=true}}})};dopost(undefined)}''',mid)
   page.wait_for_timeout(3000); h.handle_safe_dialog(fr,page,store,dr); page.wait_for_timeout(5000)
   arr=c8.parse_taps(out,'DeleteMember'); store.save_json('deletemember11-taps-parsed',arr)
   final=arr[-1].get('response_json') if arr else None
   h.step(store,dr,'delete_response',count=len(arr),statuses=[x.get('response_json',{}).get('Status') for x in arr],final=final)
   dr['passed']=bool(final and final.get('Status')==1)
  except Exception as e:
   h.step(store,dr,'exception',error=repr(e)); dr['exception']=repr(e)
  finally:
   if logged and page is not None: rec.logout(page,store)
   h.close_all(ctx,browser)
  (out/'delete-result.json').write_text(json.dumps(dr,ensure_ascii=False,indent=2),encoding='utf-8')
  results.append({'phase':'delete_restore','passed':dr.get('passed'),'exception':dr.get('exception')})
  print('PHASE_END '+json.dumps(results[-1],ensure_ascii=False),flush=True)
 summary={'results':results,'passed':bool(results and all(x.get('passed') for x in results))}
 (BASE/('member11-resume-summary-'+DATE+'.json')).write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
 print('CHAIN_RESULT '+json.dumps(summary,ensure_ascii=False),flush=True)
if __name__=='__main__': main()
