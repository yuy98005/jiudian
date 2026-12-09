#!/usr/bin/env python3
# 主号修改测试下级代理密码：抓账户编辑页、payload、安全码、响应。明文密码只写 secrets。
import json,sys,secrets,string,os
from pathlib import Path
from playwright.sync_api import sync_playwright
sys.path.insert(0,'/opt/workspaces/other-project/tools')
import real_evidence_capture as rec
OUT=Path('/opt/workspaces/other-project/capture-evidence/agent-reset-password-20261208')
if OUT.exists():
 import shutil;shutil.rmtree(OUT)
store=rec.EvidenceStore(OUT);res={'steps':[],'passed':False}
def step(n,**kw):res['steps'].append(dict(name=n,**kw));store.emit(kind='reset_pw_step',name=n,**kw)
def secret(key):
 for l in Path('/opt/ops/secrets/daxin.env').read_text().splitlines():
  if l.startswith(key+'='):return l.split('=',1)[1]
 return ''
def upsert(txt,k,v):
 lines=[l for l in txt.splitlines() if not l.startswith(k+'=')]
 lines.append(k+'='+v)
 return '\n'.join(lines).rstrip()+'\n'
newpw=secrets.choice(string.ascii_lowercase)+''.join(secrets.choice(string.ascii_letters+string.digits) for _ in range(9))
with sync_playwright() as p:
 browser=ctx=page=None;logged=False
 try:
  browser,ctx,page=rec.login_flow(p,store,'agent','pc');logged='/App/Index' in page.url
  step('login',logged=logged)
  fr=rec.wait_game_frame(page,2001,timeout_ms=15000)
  page.evaluate('''()=>{const f=document.querySelector('#ifr_main');if(f){f.classList.remove('hide');f.style.display='block';f.style.visibility='visible';f.style.width='1450px';f.style.height='900px'}}''')
  fr.evaluate("() => G.util.setHash('#!account.account_basic?MemberLevel=3&memberid=4329962&parent_level=2&gameid=2001&type=edit')")
  page.wait_for_timeout(6000)
  store.save_page('edit-account-rendered',fr.content());store.shot(page,'edit-account')
  fields=fr.evaluate('''()=>[...document.querySelectorAll('#account_basic input,#account_basic select,#account_basic textarea')].map(e=>({tag:e.tagName,type:e.type||'',name:e.name||'',id:e.id||'',value:e.type==='password'?'<redacted>':(e.value||''),required:e.required,visible:!!(e.offsetWidth||e.offsetHeight),disabled:e.disabled}))''')
  store.save_json('edit-account-fields',fields);step('edit_form',hash=fr.evaluate('location.hash'),field_count=len(fields))
  # 只填密码和确认密码，其它字段保持页面真实加载值。
  for name in ['LoginPwd','AgainLoginPwd']:
   fr.evaluate('''(x)=>{const e=document.querySelector(`[name="${x.name}"]`);if(!e)throw new Error('missing '+x.name);e.value=x.value;e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));}''',{'name':name,'value':newpw})
  # 候选密码先以 PENDING 落盘，防止成功后解析误判导致丢失。
  sp=Path('/opt/ops/secrets/daxin.env');txt=sp.read_text(encoding='utf-8')
  sp.write_text(upsert(txt,'DAXIN_TEST_AGENT1_PASSWORD_PENDING',newpw),encoding='utf-8');os.chmod(sp,0o600)
  # hook payload，复制真实 UpdateMemberSetting 结构。
  fr.evaluate("""()=>{window.__pwPosts=[];if(!window.__pwHooked){window.__pwHooked=true;const old=G.post;G.post=function(o){try{window.__pwPosts.push({url:o.url,data:String(o.data&&o.data.Data||''),hasInfoS:Object.prototype.hasOwnProperty.call(o.data||{},'InfoS')})}catch(e){};return old.apply(this,arguments)}}}""")
  fr.eval_on_selector('#account_basic .fn-submit,.fn-submit','e=>window.jQuery?window.jQuery(e).click():e.click()')
  page.wait_for_timeout(3500)
  # 安全码弹窗在 shell page 或 frame 都可能出现，两处查找。
  target=None;where=''
  for obj,w in [(page,'page'),(fr,'frame')]:
   try:
    if obj.locator('#usesafepassword [name="infos"],[name="infos"]').count():target=obj;where=w;break
   except:pass
  step('safe_dialog',where=where,found=bool(target))
  if target:
   target.locator('#usesafepassword [name="infos"],[name="infos"]').first.fill(secret('DAXIN_AGENT_SAFE_PASSWORD'))
   target.locator('#usesafepassword input[type=submit]').first.click()
   page.wait_for_timeout(7000)
  else:page.wait_for_timeout(4000)
  store.save_page('after-password-submit',fr.content());store.shot(page,'after-password-submit')
  try:payload=fr.evaluate('()=>window.__pwPosts||[]')
  except Exception:payload=[]
  store.save_json('update-setting-payloads',payload);step('payloads',count=len(payload),items=payload)
  rs=[]
  for line in (OUT/'index.jsonl').read_text(encoding='utf-8').splitlines():
   try:r=json.loads(line)
   except:continue
   if r.get('kind')=='response' and '/Member/UpdateMemberSetting' in r.get('url',''):
    body=None
    if r.get('body_file') and (OUT/r['body_file']).exists():
     try:body=json.load(open(OUT/r['body_file'],encoding='utf-8-sig'))
     except Exception as e:body={'parse_error':repr(e)}
    rs.append({'status':r.get('status'),'body':body,'url':r.get('url')})
  step('responses',responses=rs)
  res['responses']=rs;res['passed']=bool(rs and (rs[-1].get('body') or {}).get('Status')==1)
  if res['passed']:
   txt=sp.read_text(encoding='utf-8')
   txt=upsert(txt,'DAXIN_TEST_AGENT1_PASSWORD',newpw)
   txt='\n'.join([l for l in txt.splitlines() if not l.startswith('DAXIN_TEST_AGENT1_PASSWORD_PENDING=')])+'\n'
   sp.write_text(txt,encoding='utf-8');os.chmod(sp,0o600)
   step('credential_updated')
 except Exception as e:step('exception',error=repr(e));res['exception']=repr(e)
 finally:
  if logged and page is not None:rec.logout(page,store)
  try:
   if ctx:ctx.close()
   if browser:browser.close()
  except Exception:pass
(OUT/'reset-password-result.json').write_text(json.dumps(res,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'passed':res['passed'],'steps':res['steps'],'out':str(OUT)},ensure_ascii=False,indent=2))
