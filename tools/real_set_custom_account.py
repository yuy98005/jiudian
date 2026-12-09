#!/usr/bin/env python3
# 新代理首次登录并设置自定义账号；凭证只写 secrets，不打印密码。
import json,sys,secrets,string,os
from pathlib import Path
from playwright.sync_api import sync_playwright
sys.path.insert(0,'/opt/workspaces/other-project/tools')
import real_evidence_capture as rec
OUT=Path('/opt/workspaces/other-project/capture-evidence/agent-custom-account-20261208')
if OUT.exists():
 import shutil;shutil.rmtree(OUT)
store=rec.EvidenceStore(OUT)
sec=rec.load_secrets()
acct=sec.get('DAXIN_TEST_AGENT1_ORIGINAL_ACCOUNT')
oldpw=sec.get('DAXIN_TEST_AGENT1_PASSWORD')
if not acct or not oldpw:raise SystemExit('missing test agent credential')
custom='zk'+''.join(secrets.choice(string.digits) for _ in range(8))
newpw=secrets.choice(string.ascii_lowercase)+''.join(secrets.choice(string.ascii_letters+string.digits) for _ in range(9))
res={'steps':[],'passed':False,'custom_account':custom}
def step(n,**kw):res['steps'].append(dict(name=n,**kw));store.emit(kind='custom_step',name=n,**kw)
def setv(fr,sel,val):
 return fr.evaluate('''(x)=>{const e=document.querySelector(x.sel);if(!e)return false;e.value=x.val;e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));return true}''',{'sel':sel,'val':val})
with sync_playwright() as p:
 browser=ctx=page=None;logged=False
 try:
  browser,ctx,page=rec.login_flow(p,store,'agent','pc',account_override=acct,password_override=oldpw)
  logged='Login' not in page.url
  step('login',url=page.url,logged=logged)
  store.save_page('after-first-login',page.content());store.shot(page,'after-first-login')
  # 首次初始化会先进入 BindOtp；真实页面 IsSkippable=true，按“暂不绑订”流程跳过 OTP。
  if '/Member/BindOtp' in page.url:
   step('bind_otp_page',url=page.url)
   # 真实鼠标点击，不用 JS 合成事件；layer 弹窗按钮对合成点击不稳定。
   page.locator('#giveup').click()
   page.wait_for_timeout(1500)
   store.save_page('otp-confirm-1',page.content());store.shot(page,'otp-confirm-1')
   step('otp_confirm_1',text=page.locator('body').inner_text()[-800:])
   page.locator('.layui-layer-btn a',has_text='暂不绑订').last.click()
   page.wait_for_timeout(1800)
   store.save_page('otp-confirm-2',page.content());store.shot(page,'otp-confirm-2')
   step('otp_confirm_2',text=page.locator('body').inner_text()[-800:])
   page.locator('.layui-layer-btn a',has_text='暂不绑订').last.click()
   page.wait_for_timeout(7000)
   step('after_otp_skip',url=page.url)
   store.save_page('after-otp-skip',page.content());store.shot(page,'after-otp-skip')
  target=page
  # 自定义页面可能在 shell 或 iframe，找包含 custom_account 的 frame。
  frames=[page]+list(page.frames)
  found=None
  for fr in frames:
   try:
    if fr.locator('#custom_account,[name="custom_account"]').count():found=fr;break
   except Exception:pass
  step('custom_form_search',found=bool(found),frame_url=found.url if found else None)
  if found:
   store.save_page('custom-account-form-rendered',found.content())
   store.shot(page,'custom-account-form')
   # 记录自定义账号真实提交 payload；只保存加密后的 Info，不保存明文密码。
   found.evaluate("""()=>{window.__customPosts=[];if(!window.__customHooked&&window.G&&G.post){window.__customHooked=true;const old=G.post;G.post=function(o){try{window.__customPosts.push({url:o.url,dataKeys:Object.keys(o.data||{}),infoPreview:String((o.data||{}).Info||'').slice(0,24),infoLen:String((o.data||{}).Info||'').length})}catch(e){};return old.apply(this,arguments)}}}""")
  if not found:raise RuntimeError('custom account form not found')
  fields=found.evaluate('''()=>[...document.querySelectorAll('input,select,textarea,button')].map(e=>({tag:e.tagName,type:e.type||'',name:e.name||'',id:e.id||'',value:e.type==='password'?'<redacted>':(e.value||''),required:e.required,visible:!!(e.offsetWidth||e.offsetHeight)}))''')
  store.save_json('custom-form-fields',fields);step('fields',count=len(fields),fields=fields)
  ok=[]
  for sel,val in [('#custom_account,[name="custom_account"]',custom),('#old_password,[name="old_password"]',oldpw),('#new_pwd,[name="new_pwd"]',newpw),('#confirm_password,[name="confirm_password"]',newpw),('#again_new_pwd,[name="again_new_pwd"]',newpw)]:
   r=setv(found,sel,val)
   if r:ok.append(sel)
  # 先把候选自定义凭证写入 secrets；若后续失败下一轮会覆盖。绝不打印明文。
  sp=Path('/opt/ops/secrets/daxin.env');txt=sp.read_text(encoding='utf-8') if sp.exists() else ''
  def upsert_env(txt,k,v):
   lines=[l for l in txt.splitlines() if not l.startswith(k+'=')]
   lines.append(k+'='+v)
   return "\n".join(lines).rstrip()+"\n"
  txt=upsert_env(txt,'DAXIN_TEST_AGENT1_CUSTOM_ACCOUNT',custom)
  txt=upsert_env(txt,'DAXIN_TEST_AGENT1_CUSTOM_PASSWORD',newpw)
  sp.write_text(txt,encoding='utf-8');os.chmod(sp,0o600)
  step('filled',selectors=ok)
  # 提交真实表单一次。
  response_box={}
  with page.expect_response(lambda r:'/Member/SetCustomAccount' in r.url,timeout=20000) as resp_info:
   clicked=found.evaluate('''()=>{const cands=[...document.querySelectorAll('input[type=submit],button[type=submit],input[type=button],button')];const e=cands.find(x=>/确定|提交|保存/.test((x.value||x.innerText||'')))||cands[0];if(!e)return false;(window.jQuery?window.jQuery(e).click():e.click());return true}''')
  rr=resp_info.value
  try:response_box={'status':rr.status,'text':rr.text(),'url':rr.url}
  except Exception as e:response_box={'status':rr.status,'error':repr(e),'url':rr.url}
  store.save_json('set-custom-direct-response',response_box)
  step('direct_response',response={k:(v[:500] if isinstance(v,str) else v) for k,v in response_box.items()})
  step('submit_clicked',clicked=clicked)
  page.wait_for_timeout(8000)
  try:
   custom_posts=found.evaluate('()=>window.__customPosts||[]')
  except Exception:custom_posts=[]
  store.save_json('custom-post-payloads',custom_posts);step('custom_payloads',items=custom_posts)
  store.save_page('after-custom-submit',page.content());store.shot(page,'after-custom-submit')
  responses=[]
  for line in (OUT/'index.jsonl').read_text(encoding='utf-8').splitlines():
   try:r=json.loads(line)
   except:continue
   if r.get('kind')=='response' and '/Member/SetCustomAccount' in r.get('url',''):
    body=None
    if r.get('body_file') and (OUT/r['body_file']).exists():
     try:body=json.load(open(OUT/r['body_file'],encoding='utf-8-sig'))
     except Exception as e:body={'parse_error':repr(e)}
    responses.append({'status':r.get('status'),'body':body,'url':r.get('url')})
  step('set_custom_response',responses=responses,after_url=page.url)
  res['responses']=responses
  direct_ok=False
  try:direct_ok=(json.loads(response_box.get('text') or '{}').get('Status')==1)
  except Exception:direct_ok=False
  res['passed']=bool(direct_ok or (responses and responses[-1].get('body') and responses[-1]['body'].get('Status')==1) or '/App/Index' in page.url)
  if res['passed']:
   sp=Path('/opt/ops/secrets/daxin.env');txt=sp.read_text(encoding='utf-8')
   add=f"DAXIN_TEST_AGENT1_CUSTOM_ACCOUNT={custom}\nDAXIN_TEST_AGENT1_CUSTOM_PASSWORD={newpw}\n"
   if 'DAXIN_TEST_AGENT1_CUSTOM_ACCOUNT=' not in txt:
    sp.write_text(txt.rstrip()+'\n'+add,encoding='utf-8');os.chmod(sp,0o600)
   step('credential_saved',account=custom)
 except Exception as e:
  step('exception',error=repr(e));res['exception']=repr(e)
 finally:
  if logged and page is not None:rec.logout(page,store)
  try:
   if ctx:ctx.close()
   if browser:browser.close()
  except Exception:pass
(OUT/'custom-result.json').write_text(json.dumps(res,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'passed':res['passed'],'custom_account':custom if res['passed'] else None,'steps':res['steps'],'out':str(OUT)},ensure_ascii=False,indent=2))
