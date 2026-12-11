import json
from pathlib import Path
from playwright.sync_api import sync_playwright
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding

import local_sim_harness  # noqa: F401
ROOT=Path('/opt/workspaces/other-project'); OUT=ROOT/'capture-evidence/local-verification/agent-notice-browser.json'
BASE=local_sim_harness.base_url('agent')
STATE=local_sim_harness.STATE_PATH

def req(page,path):
 response=page.request.get(BASE+path,timeout=8000,max_redirects=0)
 if response.status != 200:
  raise RuntimeError(f'{path}: HTTP {response.status}')
 return response.json()

def enc_safe(text):
 with open(ROOT/'shared/local_rsa_private.pem','rb') as f:
  key=serialization.load_pem_private_key(f.read(),password=None).public_key()
 return key.encrypt(text.encode('utf-8'),padding.PKCS1v15()).hex().upper()

def post_in_page(page,path,data):
 return page.evaluate('''async ({path,data}) => {
   const r=await fetch(path,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:new URLSearchParams(data).toString()});
   const text=await r.text(); let json=null; try{json=JSON.parse(text)}catch(e){}
   return {status:r.status,json,text:text.slice(0,300)};
 }''',{'path':path,'data':data})

def login(page):
 page.goto(BASE+'/'); page.fill('input[name=SafeCode]','x'); page.eval_on_selector('form[action="/App/TestSpeed"]','f=>f.removeAttribute("target")');page.click('input[type=submit]'); page.wait_for_timeout(500)
 if page.locator('.fn-line-type[name="0"]').count(): page.click('.fn-line-type[name="0"]'); page.wait_for_timeout(200)
 if page.locator('.fn-device-type[name="0"]').count(): page.click('.fn-device-type[name="0"]'); page.wait_for_timeout(200)
 page.locator('a.url').first.click(); page.wait_for_timeout(700)
 page.fill('input[name=account]','zzkk688888'); page.fill('input[name=password]','x'); page.click('#btn_submit'); page.wait_for_timeout(2500)
 if page.locator('.fn-agree').count(): page.locator('.fn-agree').first.click(force=True); page.wait_for_timeout(1800)
 for _ in range(3):
  if not page.locator('.layui-layer:visible').count(): break
  page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True); page.wait_for_timeout(250)

def main():
 state0=STATE.read_bytes() if STATE.exists() else None
 res={'steps':[],'mode':'permission_boundary','restored_state_after_evidence':True}
 try:
  with sync_playwright() as p:
   b=p.chromium.launch(headless=True,args=['--no-sandbox']); page=b.new_context(viewport={'width':1600,'height':950}).new_page()
   errors=[]; page.on('pageerror',lambda e:errors.append(str(e)))
   notice_hits=[]
   page.on('response',lambda r: notice_hits.append({'status':r.status,'url':r.url}) if ('/Notice/GetNoticeList' in r.url or '/Htmls/Notice/list.html' in r.url) else None)
   login(page)
   page.wait_for_url('**/App/Index*',timeout=8000)
   res['errors']=errors
   def step(name,ok,extra=None): res['steps'].append({'name':name,'passed':bool(ok),'detail':extra})
   try:
    latest_before=req(page,'/Notice/GetLatestNotices?DataLimit=30')['Data']['Details']
    page.evaluate("G.util.setHash('#!notice.notice')"); page.wait_for_timeout(1800)
    hash_now=page.evaluate('location.hash')
    notice_count=page.locator('#notice').count()
    # 真实 zzk688 的口径：管理列表 XHR/模板会发出，但无权限时 hash 回退 lastnews，不渲染公告表格。
    template_hit=any('/Htmls/Notice/list.html' in x['url'] for x in notice_hits)
    api_hit=any('/Notice/GetNoticeList' in x['url'] for x in notice_hits)
    step('open_notice_route', notice_count>0 or (hash_now.startswith('#!lastnews') and template_hit and api_hit),
         {'hash':hash_now,'notice_count':notice_count,'template_hit':template_hit,'api_hit':api_hit})
    layer_text=''
    if page.locator('.layui-layer:visible').count(): layer_text=page.locator('.layui-layer:visible').last.inner_text()
    step('permission_error_visible', '对不起，您没有操作权限' in layer_text or '对不起，您没有操作权限' in page.locator('body').inner_text(), {'layer_text':layer_text[:300]})
    priv=page.evaluate('window.Global && window.Global.Privileges ? window.Global.Privileges : {}')
    step('privilege_notify_update_absent', 'NotifyUpdate' not in priv, {'NotifyUpdate':priv.get('NotifyUpdate'), 'privilege_keys':sorted(priv.keys())})
    counts={
     'add':page.locator('#notice .fn-add').count(),
     'edit':page.locator('#notice .fn-edit').count(),
     'remove':page.locator('#notice .fn-remove').count(),
    }
    step('write_buttons_hidden', counts=={'add':0,'edit':0,'remove':0}, counts)
    denied={'Status':2,'Data':'对不起，您没有操作权限。'}
    list0=req(page,'/Notice/GetNoticeList')
    step('default_list_read_denied', list0==denied, {'response':list0})

    # 写端点先过 F7 安全码两段式；这里带正确本地安全码，专门验证越过安全码后仍被公告权限拒绝。
    infos=enc_safe('safe123')
    payload={'data':json.dumps({'NoticeContent':'权限边界验证公告','ShowOrder':'1','IsUsed':'true','IsOperatorEnabled':'true'},ensure_ascii=False),'InfoS':infos}
    create=post_in_page(page,'/Notice/CreateNoticeData/',payload).get('json')
    latest_after_create=req(page,'/Notice/GetLatestNotices?DataLimit=30')['Data']['Details']
    step('direct_create_denied', create=={'Status':2,'Data':'未授权的操作'} and not any(x.get('NoticeContent')=='权限边界验证公告' for x in latest_after_create),
         {'response':create,'latest_mutated':latest_after_create!=latest_before})
    delete=post_in_page(page,'/Notice/DeleteNoticeData/',{'noticeid':'488','InfoS':infos}).get('json')
    latest_after_delete=req(page,'/Notice/GetLatestNotices?DataLimit=30')['Data']['Details']
    step('direct_delete_denied', delete=={'Status':2,'Data':'未授权的操作'} and latest_after_delete==latest_before,
         {'response':delete,'latest_mutated':latest_after_delete!=latest_before})
   except Exception as e:
    res['exception']=str(e)
   required={'open_notice_route','permission_error_visible','privilege_notify_update_absent','write_buttons_hidden','default_list_read_denied','direct_create_denied','direct_delete_denied'}
   seen={x['name'] for x in res['steps']}
   res['missing_steps']=sorted(required-seen)
   res['passed']=all(x['passed'] for x in res['steps']) and not errors and 'exception' not in res and not res['missing_steps']
   b.close()
 finally:
  if state0 is not None:
   STATE.write_bytes(state0)
  OUT.write_text(json.dumps(res,ensure_ascii=False,indent=2),encoding='utf-8')
  print(json.dumps({'passed':res.get('passed'),'steps':[(x['name'],x['passed']) for x in res.get('steps',[])],'missing':res.get('missing_steps'),'errors':res.get('errors'),'exception':res.get('exception')},ensure_ascii=False,indent=2))
 return 0 if res.get('passed') else 1

if __name__=='__main__':
 raise SystemExit(main())
