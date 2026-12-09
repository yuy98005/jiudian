#!/usr/bin/env python3
# 真实代理开户表单取证：只打开账户列表和新增表单，不提交；完事登出 shell。
import json,sys,time
from pathlib import Path
from playwright.sync_api import sync_playwright
sys.path.insert(0,'/opt/workspaces/other-project/tools')
import real_evidence_capture as rec
OUT=Path('/opt/workspaces/other-project/capture-evidence/agent-account-form-probe-20261208')
if OUT.exists():
 import shutil;shutil.rmtree(OUT)
store=rec.EvidenceStore(OUT)
res={'steps':[],'passed':False}
def step(name,**kw):res['steps'].append(dict(name=name,**kw));store.emit(kind='probe_step',name=name,**kw)
with sync_playwright() as p:
 browser=ctx=page=None;logged=False
 try:
  browser,ctx,page=rec.login_flow(p,store,'agent','pc')
  logged='/App/Index' in page.url and 'hhg5589.net' not in page.url
  step('login',logged=logged,url=page.url)
  if not logged:raise RuntimeError('login failed')
  fr=rec.wait_game_frame(page,2001,timeout_ms=15000)
  step('game_frame',found=bool(fr),url=fr.url if fr else None)
  if not fr:raise RuntimeError('game frame missing')
  fr.evaluate("() => G.util.setHash('#!account.list')")
  page.wait_for_timeout(4500)
  store.save_page('account-list-rendered',fr.content())
  store.shot(page,'account-list')
  buttons=fr.eval_on_selector_all('.fn-add-member','''els=>els.map(e=>({text:(e.innerText||e.value||'').trim(),param:e.getAttribute('param'),visible:!!(e.offsetWidth||e.offsetHeight),cls:e.className}))''')
  step('account_list',hash=fr.evaluate('location.hash'),buttons=buttons)
  if not buttons:raise RuntimeError('no add member button')
  fr.eval_on_selector('.fn-add-member','e=>window.jQuery?window.jQuery(e).click():e.click()')
  page.wait_for_timeout(5500)
  # 若进入选择上级，则再点第一行的新增下级/新增会员；若直接进表单则跳过。
  body=fr.locator('body').inner_text()[:1000]
  sublinks=fr.eval_on_selector_all('.fn-addsub','''els=>els.map(e=>({text:(e.innerText||'').trim(),name:e.getAttribute('name'),visible:!!(e.offsetWidth||e.offsetHeight)}))''')
  step('after_add_click',hash=fr.evaluate('location.hash'),body=body,sublinks=sublinks)
  if sublinks:
   fr.eval_on_selector('.fn-addsub','e=>window.jQuery?window.jQuery(e).click():e.click()')
   page.wait_for_timeout(5500)
  store.save_page('account-basic-add-rendered',fr.content())
  store.shot(page,'account-basic-add')
  fields=fr.evaluate('''() => [...document.querySelectorAll('#account_basic input,#account_basic select,#account_basic textarea,form input,form select,form textarea')].map(e=>({tag:e.tagName,type:e.type||'',name:e.name||'',id:e.id||'',value:e.value||'',checked:e.checked,required:e.required,maxlength:e.maxLength,min:e.getAttribute('min'),max:e.getAttribute('max'),visible:!!(e.offsetWidth||e.offsetHeight),disabled:e.disabled,cls:e.className||''}))''')
  buttons2=fr.eval_on_selector_all('.fn-submit,input[type=submit],input[type=button]','''els=>els.map(e=>({text:(e.innerText||e.value||'').trim(),status:e.getAttribute('status'),cls:e.className||'',type:e.type||'',visible:!!(e.offsetWidth||e.offsetHeight)}))''')
  info={'hash':fr.evaluate('location.hash'),'title_text':fr.locator('body').inner_text()[:1200],'fields':fields,'buttons':buttons2,'field_count':len(fields)}
  store.save_json('account-basic-add-fields',info)
  step('form_dump',hash=info['hash'],field_count=len(fields),buttons=buttons2,text=info['title_text'][:500])
  res['passed']=logged and len(fields)>10
 except Exception as e:
  step('exception',error=repr(e));res['exception']=repr(e)
 finally:
  if logged and page is not None:rec.logout(page,store)
  try:
   if ctx:ctx.close()
   if browser:browser.close()
  except Exception:pass
(OUT/'probe-result.json').write_text(json.dumps(res,ensure_ascii=False,indent=2),encoding='utf-8')
store.emit(kind='done',passed=res['passed'],responses=store.count)
print(json.dumps({'passed':res['passed'],'steps':res['steps'],'out':str(OUT)},ensure_ascii=False,indent=2))
