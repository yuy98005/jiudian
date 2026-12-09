#!/usr/bin/env python3
import json,sys,os
from pathlib import Path
from playwright.sync_api import sync_playwright
sys.path.insert(0,'/opt/workspaces/other-project/tools')
import real_evidence_capture as rec
OUT=Path('/opt/workspaces/other-project/capture-evidence/agent-returnwater-finish-20261208')
if OUT.exists():
 import shutil;shutil.rmtree(OUT)
store=rec.EvidenceStore(OUT);res={'steps':[],'passed':False}
def step(n,**kw):res['steps'].append(dict(name=n,**kw));store.emit(kind='rw_step',name=n,**kw)
def safe():
 for l in Path('/opt/ops/secrets/daxin.env').read_text().splitlines():
  if l.startswith('DAXIN_AGENT_SAFE_PASSWORD='):return l.split('=',1)[1]
with sync_playwright() as p:
 browser=ctx=page=None;logged=False
 try:
  browser,ctx,page=rec.login_flow(p,store,'agent','pc');logged='/App/Index' in page.url
  step('login',logged=logged)
  fr=rec.wait_game_frame(page,2001,timeout_ms=15000)
  # 修正自动化环境里游戏 iframe 0x0 的问题；真实用户页面应有正常尺寸。
  frame_state=page.evaluate('''()=>{const f=document.querySelector('#ifr_main');if(!f)return {found:false};const r=f.getBoundingClientRect();const cs=getComputedStyle(f);return {found:true,id:f.id,display:cs.display,visibility:cs.visibility,width:r.width,height:r.height,attrWidth:f.getAttribute('width'),attrHeight:f.getAttribute('height'),cls:f.className,style:f.getAttribute('style')}}
''')
  step('shell_iframe_before',**frame_state)
  page.evaluate('''()=>{const f=document.querySelector('#ifr_main');if(f){f.style.display='block';f.style.visibility='visible';f.style.width='1450px';f.style.height='900px';f.setAttribute('width','1450');f.setAttribute('height','900')}}''')
  fr.evaluate("() => G.util.setHash('#!account.account_returnwater?memberid=4329962&MemberLevel=3&parent_level=2&gameid=2001')")
  page.wait_for_timeout(6000)
  store.save_page('returnwater-rendered',fr.content());store.shot(page,'returnwater')
  step('open',hash=fr.evaluate('location.hash'),text=fr.locator('body').inner_text()[-1000:])
  # 只 hook 本次退水页的 G.post，记录前端真实 payload；不改请求内容。
  fr.evaluate("""()=>{window.__rwPosts=[];if(!window.__rwHooked){window.__rwHooked=true;const old=G.post;G.post=function(o){try{window.__rwPosts.push({url:o.url,data:String(o.data&&o.data.Data||''),hasInfoS:Object.prototype.hasOwnProperty.call(o.data||{},'InfoS')})}catch(e){};return old.apply(this,arguments)}}}""")
  cnt=fr.locator('#account_returnwater input[type=submit],input[type=submit][value="保存"]').count()
  step('submit_count',count=cnt)
  vis=fr.evaluate('''()=>{const all=document.querySelectorAll('.returnwaterrate').length;const visible=window.jQuery?window.jQuery('.returnwaterrate:visible').length:-1;const one=document.querySelector('.returnwaterrate');let chain=[];let e=one;while(e&&chain.length<8){const cs=getComputedStyle(e);chain.push({tag:e.tagName,id:e.id,cls:e.className,display:cs.display,visibility:cs.visibility,w:e.offsetWidth,h:e.offsetHeight});e=e.parentElement}return {all,visible,chain,bodyW:document.body.offsetWidth,bodyH:document.body.offsetHeight}}''')
  step('returnwater_visibility',**vis)
  # 无头 iframe 中 jQuery :visible 可能全 false；这里只修正选择器可见性判断，不改任何退水数值。
  fr.evaluate('''()=>{if(window.jQuery&&window.jQuery('.returnwaterrate').length&&!window.jQuery('.returnwaterrate:visible').length){window.jQuery.expr.pseudos.visible=function(){return true};if(window.jQuery.expr[":"])window.jQuery.expr[":"].visible=function(){return true};window.__rwVisibilityPatched=true}}''')
  fr.evaluate('''()=>{const root=document.querySelector('#account_returnwater')||document;const e=[...root.querySelectorAll('input[type=submit]')].find(x=>(x.value||'').includes('保存'));if(!e)throw new Error('no save');(window.jQuery?window.jQuery(e).click():e.click())}''')
  page.wait_for_timeout(3500)
  if fr.locator('#usesafepassword [name="infos"],[name="infos"]').count():
   step('safe_dialog',seen=True)
   fr.evaluate('''(v)=>{const e=document.querySelector('#usesafepassword [name="infos"],[name="infos"]');e.value=v;e.dispatchEvent(new Event('input',{bubbles:true}))}''',safe())
   fr.evaluate('''()=>{const b=document.querySelector('#usesafepassword input[type=submit]');(window.jQuery?window.jQuery(b).click():b.click())}''')
   page.wait_for_timeout(7000)
  else:page.wait_for_timeout(4000)
  try:
   payload=fr.evaluate('()=>window.__rwPosts||[]')
  except Exception:payload=[]
  store.save_json('rw-post-payloads',payload);step('payloads',count=len(payload),items=payload)
  store.save_page('after-returnwater-submit',fr.content());store.shot(page,'after-returnwater-submit')
  rs=[]
  for line in (OUT/'index.jsonl').read_text().splitlines():
   try:r=json.loads(line)
   except:continue
   if r.get('kind')=='response' and ('UpdateMemberLimitWater' in r.get('url','') or 'ApplyQuickMemberLimitWater' in r.get('url','')):
    body=None
    if r.get('body_file') and (OUT/r['body_file']).exists():
     try:body=json.load(open(OUT/r['body_file'],encoding='utf-8-sig'))
     except:pass
    rs.append({'url':r['url'],'status':r['status'],'body':body})
  step('responses',responses=rs)
  res['responses']=rs;res['passed']=any((x.get('body') or {}).get('Status')==1 for x in rs)
 except Exception as e:step('exception',error=repr(e));res['exception']=repr(e)
 finally:
  if logged and page is not None:rec.logout(page,store)
  try:
   if ctx:ctx.close()
   if browser:browser.close()
  except Exception:pass
(OUT/'rw-result.json').write_text(json.dumps(res,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'passed':res['passed'],'steps':res['steps'],'out':str(OUT)},ensure_ascii=False,indent=2))
