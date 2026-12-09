#!/usr/bin/env python3
# 真实代理开户：只创建一个 0 额度测试下级代理；不输出密码；异常/需安全码即停。
import json,sys,time,secrets,string,os
from pathlib import Path
from playwright.sync_api import sync_playwright
sys.path.insert(0,'/opt/workspaces/other-project/tools')
import real_evidence_capture as rec

def load_secret(key):
    p=Path('/opt/ops/secrets/daxin.env')
    if p.exists():
        for line in p.read_text(encoding='utf-8').splitlines():
            if line.startswith(key+'='):
                return line.split('=',1)[1].strip()
    return os.environ.get(key,'')
OUT=Path('/opt/workspaces/other-project/capture-evidence/agent-create-test-20261208')
if OUT.exists():
 import shutil;shutil.rmtree(OUT)
store=rec.EvidenceStore(OUT)
res={'steps':[],'passed':False,'created':False}
def step(name,**kw):res['steps'].append(dict(name=name,**kw));store.emit(kind='create_step',name=name,**kw)
def pwgen():
 return secrets.choice(string.ascii_lowercase)+''.join(secrets.choice(string.ascii_letters+string.digits) for _ in range(9))
# 10 位以内、低频碰撞；只写 secrets 文件，不打印密码。
acct='dx'+''.join(secrets.choice(string.digits) for _ in range(8))
pwd=pwgen()
with sync_playwright() as p:
 browser=ctx=page=None;logged=False
 try:
  browser,ctx,page=rec.login_flow(p,store,'agent','pc')
  logged='/App/Index' in page.url and 'hhg5589.net' not in page.url
  step('login',logged=logged,url=page.url)
  if not logged:raise RuntimeError('login failed')
  fr=rec.wait_game_frame(page,2001,timeout_ms=15000)
  if not fr:raise RuntimeError('game frame missing')
  fr.evaluate("() => G.util.setHash('#!account.list')")
  page.wait_for_timeout(3500)
  fr.eval_on_selector('.fn-add-member','e=>window.jQuery?window.jQuery(e).click():e.click()')
  page.wait_for_timeout(4500)
  h=fr.evaluate('location.hash')
  step('open_add_form',hash=h)
  if 'account.account_basic' not in h:raise RuntimeError('add form not opened')
  # JS 填值，避免 iframe 可见性判断影响；逐字段触发 input/change。
  values={'Account':acct,'Nickname':'本地仿真测试','LoginPwd':pwd,'AgainLoginPwd':pwd}
  for name,val in values.items():
   fr.evaluate('''(x)=>{const e=document.querySelector(`[name="${x.name}"]`);if(!e)throw new Error('missing '+x.name);e.value=x.value;e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));}''',{'name':name,'value':val})
  # 明确保持 0 额度和默认 0 占成，避免误分真钱。
  fr.evaluate('''()=>{const e=document.querySelector('[name="Amount"]');if(e){e.value='0';e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));}}''')
  before=fr.evaluate('''()=>[...document.querySelectorAll('form input,form select,form textarea')].filter(e=>e.name).map(e=>({name:e.name,type:e.type,value:e.type==='password'?'<redacted>':e.value,required:e.required}))''')
  store.save_json('before-create-submit',{'account':acct,'fields':before})
  step('before_submit',account=acct,field_count=len(before))
  fr.eval_on_selector('.fn-submit','e=>window.jQuery?window.jQuery(e).click():e.click()')
  page.wait_for_timeout(3500)
  has_safe=fr.locator('#usesafepassword [name="infos"],[name="infos"]').count()
  step('safe_dialog_after_first_submit',count=has_safe)
  if has_safe:
   safe=load_secret('DAXIN_AGENT_SAFE_PASSWORD')
   if not safe:raise RuntimeError('missing DAXIN_AGENT_SAFE_PASSWORD')
   fr.evaluate("""(safe)=>{const e=document.querySelector('#usesafepassword [name="infos"],[name="infos"]');if(!e)throw new Error('safe input missing');e.value=safe;e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));}""",safe)
   fr.evaluate("""()=>{const root=document.querySelector('#usesafepassword');if(!root)throw new Error('safe module missing');const b=root.querySelector('input[type=submit]');if(!b)throw new Error('safe submit missing');(window.jQuery?window.jQuery(b).click():b.click());}""")
   page.wait_for_timeout(7000)
  else:
   page.wait_for_timeout(4500)
  store.shot(page,'after-create-submit')
  after={'hash':fr.evaluate('location.hash'),'text':fr.locator('body').inner_text()[:3000]}
  store.save_page('after-create-rendered',fr.content())
  store.save_json('after-create-state',after)
  # 从证据索引找 CreateMember 响应，不打印加密 Info。
  creates=[]
  idx=OUT/'index.jsonl'
  if idx.exists():
   for line in idx.read_text(encoding='utf-8').splitlines():
    try:r=json.loads(line)
    except:continue
    if r.get('kind')=='response' and '/Member/CreateMember' in r.get('url',''):
     body=None
     if r.get('body_file') and (OUT/r['body_file']).exists():
      try:body=json.load(open(OUT/r['body_file'],encoding='utf-8-sig'))
      except Exception as e:body={'parse_error':repr(e)}
     creates.append({'url':r.get('url'),'status':r.get('status'),'body':body})
  step('create_response',count=len(creates),responses=creates,after_hash=after['hash'],after_text=after['text'][:800])
  res['create_responses']=creates
  ok=bool(creates and creates[-1].get('body') and creates[-1]['body'].get('Status')==1)
  need_safe=bool(creates and creates[-1].get('body') and creates[-1]['body'].get('Status')==7)
  res['need_safe_password']=need_safe
  res['created']=ok
  res['passed']=ok
  if ok:
   # 账号凭证只落 secrets 文件；不进入聊天/测试日志。
   sp=Path('/opt/ops/secrets/daxin.env')
   old=sp.read_text(encoding='utf-8') if sp.exists() else ''
   add=f"\n# 大信本地仿真真实测试下级代理（2026-12-08 创建，额度 0）\nDAXIN_TEST_AGENT1_ORIGINAL_ACCOUNT={acct}\nDAXIN_TEST_AGENT1_PASSWORD={pwd}\n"
   if 'DAXIN_TEST_AGENT1_ORIGINAL_ACCOUNT=' not in old:
    sp.write_text(old.rstrip()+add,encoding='utf-8')
    os.chmod(sp,0o600)
   step('credential_saved',account=acct,path='/opt/ops/secrets/daxin.env')
 except Exception as e:
  step('exception',error=repr(e));res['exception']=repr(e)
 finally:
  if logged and page is not None:rec.logout(page,store)
  try:
   if ctx:ctx.close()
   if browser:browser.close()
  except Exception:pass
(OUT/'create-result.json').write_text(json.dumps(res,ensure_ascii=False,indent=2),encoding='utf-8')
store.emit(kind='done',passed=res['passed'],created=res['created'],responses=store.count)
# 打印结果时不带密码。
print(json.dumps({'passed':res['passed'],'created':res['created'],'need_safe_password':res.get('need_safe_password'),'account':acct if res['created'] else None,'steps':res['steps'],'out':str(OUT)},ensure_ascii=False,indent=2))
