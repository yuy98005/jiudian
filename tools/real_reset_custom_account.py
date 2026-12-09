#!/usr/bin/env python3
# 主号重置下级代理自定义账号：截取账户列表、确认弹窗、安全码、接口响应。
import json,sys
from pathlib import Path
from playwright.sync_api import sync_playwright
sys.path.insert(0,'/opt/workspaces/other-project/tools')
import real_evidence_capture as rec
OUT=Path('/opt/workspaces/other-project/capture-evidence/agent-reset-custom-20261208')
if OUT.exists():
 import shutil;shutil.rmtree(OUT)
store=rec.EvidenceStore(OUT);res={'steps':[],'passed':False}
def step(n,**kw):res['steps'].append(dict(name=n,**kw));store.emit(kind='reset_custom_step',name=n,**kw)
def safe():
 for l in Path('/opt/ops/secrets/daxin.env').read_text().splitlines():
  if l.startswith('DAXIN_AGENT_SAFE_PASSWORD='):return l.split('=',1)[1]
def layer_in(page,fr):
 for obj,where in [(page,'page'),(fr,'frame')]:
  try:
   if obj.locator('.layui-layer').count():return obj,where
  except:pass
 return page,'page'
with sync_playwright() as p:
 browser=ctx=page=None;logged=False
 try:
  browser,ctx,page=rec.login_flow(p,store,'agent','pc');logged='/App/Index' in page.url
  step('login',logged=logged)
  fr=rec.wait_game_frame(page,2001,timeout_ms=15000)
  # 让 iframe 可见，保证截图和点击像真实用户。
  page.evaluate('''()=>{const f=document.querySelector('#ifr_main');if(f){f.classList.remove('hide');f.style.display='block';f.style.visibility='visible';f.style.width='1450px';f.style.height='900px'}}''')
  fr.evaluate("() => G.util.setHash('#!account.list')")
  page.wait_for_timeout(5000)
  store.save_page('account-list-before-reset',fr.content());store.shot(page,'account-list-before-reset')
  rows=fr.evaluate('''()=>[...document.querySelectorAll('tr')].filter(tr=>(tr.innerText||'').includes('dx78132730')).map(tr=>({text:tr.innerText,html:tr.outerHTML}))''')
  links=fr.eval_on_selector_all('.fn-iscustomaccount','''els=>els.map(e=>({text:e.innerText,memberid:e.dataset.memberid,title:e.title,visible:!!(e.offsetWidth||e.offsetHeight)}))''')
  store.save_json('reset-custom-target',{'rows':rows,'links':links})
  step('target',rows=len(rows),links=links)
  fr.locator('.fn-iscustomaccount[data-memberid="4329962"]').first.click()
  page.wait_for_timeout(1600)
  obj,where=layer_in(page,fr)
  store.save_page('reset-confirm-'+where,obj.content());store.shot(page,'reset-confirm')
  step('confirm',where=where,text=obj.locator('body').inner_text()[-700:])
  # 确认重置。layer 第一个按钮通常是确定。
  try:obj.locator('.layui-layer-btn0').last.click()
  except:
   obj.locator('.layui-layer-btn a').first.click()
  page.wait_for_timeout(2000)
  # 若需要安全码，在出现的安全框中输入一次。
  obj,where=layer_in(page,fr)
  count=obj.locator('#usesafepassword [name="infos"],[name="infos"]').count()
  step('safe_dialog',where=where,count=count)
  store.save_page('reset-safe-'+where,obj.content());store.shot(page,'reset-safe')
  if count:
   obj.locator('#usesafepassword [name="infos"],[name="infos"]').first.fill(safe())
   obj.locator('#usesafepassword input[type=submit]').first.click()
   page.wait_for_timeout(6000)
  else:page.wait_for_timeout(4000)
  store.save_page('after-reset-custom',fr.content());store.shot(page,'after-reset-custom')
  rs=[]
  for line in (OUT/'index.jsonl').read_text(encoding='utf-8').splitlines():
   try:r=json.loads(line)
   except:continue
   if r.get('kind')=='response' and '/Member/UnCustomAccount' in r.get('url',''):
    body=None
    if r.get('body_file') and (OUT/r['body_file']).exists():
     try:body=json.load(open(OUT/r['body_file'],encoding='utf-8-sig'))
     except Exception as e:body={'parse_error':repr(e)}
    rs.append({'status':r.get('status'),'body':body,'url':r.get('url'),'body_error':r.get('body_error')})
  step('responses',responses=rs)
  res['responses']=rs;res['passed']=bool(rs and (rs[-1].get('body') or {}).get('Status')==1)
 except Exception as e:step('exception',error=repr(e));res['exception']=repr(e)
 finally:
  if logged and page is not None:rec.logout(page,store)
  try:
   if ctx:ctx.close()
   if browser:browser.close()
  except Exception:pass
(OUT/'reset-result.json').write_text(json.dumps(res,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'passed':res['passed'],'steps':res['steps'],'out':str(OUT)},ensure_ascii=False,indent=2))
