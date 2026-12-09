#!/usr/bin/env python3
# 验证测试下级代理自定义账号能独立登录后台；不操作业务，只进首页和 2001 iframe 后登出。
import json,sys
from pathlib import Path
from playwright.sync_api import sync_playwright
sys.path.insert(0,'/opt/workspaces/other-project/tools')
import real_evidence_capture as rec
OUT=Path('/opt/workspaces/other-project/capture-evidence/agent-custom-login-verify-20261208')
if OUT.exists():
 import shutil;shutil.rmtree(OUT)
store=rec.EvidenceStore(OUT)
sec=rec.load_secrets();acct=sec.get('DAXIN_TEST_AGENT1_CUSTOM_ACCOUNT');pw=sec.get('DAXIN_TEST_AGENT1_CUSTOM_PASSWORD')
res={'passed':False,'steps':[]}
def step(n,**kw):res['steps'].append(dict(name=n,**kw));store.emit(kind='verify_step',name=n,**kw)
with sync_playwright() as p:
 browser=ctx=page=None;logged=False
 try:
  if not acct or not pw:raise RuntimeError('missing custom credential')
  browser,ctx,page=rec.login_flow(p,store,'agent','pc',account_override=acct,password_override=pw)
  logged='/App/Index' in page.url
  step('login',url=page.url,logged=logged,account=acct)
  store.save_page('custom-login-index',page.content());store.shot(page,'custom-login-index')
  fr=rec.wait_game_frame(page,2001,timeout_ms=15000) if logged else None
  step('game_frame',found=bool(fr),url=fr.url if fr else None)
  if fr:
   store.save_page('custom-login-game2001',fr.content())
   # 只读提取身份级别，不点击业务。
   data=fr.evaluate('''()=>({href:location.href,hash:location.hash,gameId:window.Global&&Global.GameId,level:window.Global&&Global.Level,text:document.body.innerText.slice(0,1000)})''')
   store.save_json('custom-login-game-state',data);step('game_state',**{k:v for k,v in data.items() if k!='text'})
  res['passed']=bool(logged and fr)
 except Exception as e:step('exception',error=repr(e));res['exception']=repr(e)
 finally:
  if logged and page is not None:rec.logout(page,store)
  try:
   if ctx:ctx.close()
   if browser:browser.close()
  except Exception:pass
(OUT/'verify-result.json').write_text(json.dumps(res,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'passed':res['passed'],'steps':res['steps'],'out':str(OUT)},ensure_ascii=False,indent=2))
