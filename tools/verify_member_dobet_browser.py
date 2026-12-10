import json, shutil, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
import local_sim_harness  # noqa: F401
ROOT=Path('/opt/workspaces/other-project'); OUT=ROOT/'capture-evidence/local-verification/member-dobet-browser.json'
BASE=local_sim_harness.base_url('member')
STATE=local_sim_harness.STATE_PATH; BETS=local_sim_harness.BETS_PATH
state0=STATE.read_bytes() if STATE.exists() else None; bets0=BETS.read_bytes() if BETS.exists() else b'[]'
def api(fr,path):
 return fr.evaluate('''async path => {
  const sid=(typeof SESSIONID!=='undefined')?SESSIONID:'';
  const r=await fetch(sid+path,{headers:{'X-Requested-With':'XMLHttpRequest'}});
  const text=await r.text();
  try{return JSON.parse(text)}catch(_){return {http_status:r.status,text:text.slice(0,300)}}
 }''',path)
def login(page):
 page.goto(BASE+'/'); page.fill('input[name=SafeCode]','x'); page.eval_on_selector('form[action="/App/TestSpeed"]','f=>f.removeAttribute("target")');page.click('input[type=submit]'); page.wait_for_timeout(500)
 if page.locator('.fn-line-type[name="0"]').count(): page.click('.fn-line-type[name="0"]'); page.wait_for_timeout(200)
 if page.locator('.fn-device-type[name="0"]').count(): page.click('.fn-device-type[name="0"]'); page.wait_for_timeout(200)
 page.locator('a.url').first.click(); page.wait_for_timeout(700)
 page.fill('input[name=account]','huiyuan1111'); page.fill('input[name=password]','x'); page.click('#btn_submit'); page.wait_for_timeout(2400)
 if page.locator('.fn-agree').count():
  for _ in range(4):
   if not page.locator('.layui-layer:visible').count(): break
   page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True); page.wait_for_timeout(300)
  page.locator('.fn-agree').first.click(force=True); page.wait_for_timeout(2600)
 for _ in range(4):
  if not page.locator('.layui-layer:visible').count(): break
  page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True); page.wait_for_timeout(300)
def close_layers(fr):
 for _ in range(3):
  if not fr.locator('.layui-layer:visible').count(): break
  fr.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True)
  fr.page.wait_for_timeout(250)
res={'steps':[],'restored_state_after_evidence':True}
try:
 with sync_playwright() as p:
  b=p.chromium.launch(headless=True,args=['--no-sandbox']); page=b.new_context(viewport={'width':1600,'height':950}).new_page()
  errors=[]; page.on('pageerror',lambda e:errors.append(str(e)))
  login(page)
  fr=next((f for f in page.frames if f.name=='ifr_main'),None)
  res['errors']=errors
  def step(name,ok,extra=None): res['steps'].append({'name':name,'passed':bool(ok),'detail':extra})
  step('open_game_iframe', bool(fr and 'GameId=2001' in fr.url), {'url':fr.url if fr else None})
  # 等待当前期离开封盘窗口；极速周期短，最多等 45 秒。
  opened=False
  for _ in range(23):
   try:
    if fr.evaluate('window.G && G.instance && G.instance.bet && G.instance.bet.status === true'):
     opened=True; break
   except Exception: pass
   try:
    if fr.locator('.fn-refresh-bet').count(): fr.locator('.fn-refresh-bet').first.click(force=True)
   except Exception: pass
   page.wait_for_timeout(2000)
  step('wait_open_period', opened, {'status':fr.evaluate('G.instance.bet && G.instance.bet.status') if fr else None})
  balance_before=api(fr,'/Member/MemberInfo')['Data']['Balance']
  item=fr.evaluate('''() => {
   const el=[...document.querySelectorAll('.item')].find(x=>!x.className.includes('status-stop') && !x.querySelector('input')?.disabled);
   if(!el) return null;
   return {id:el.id,text:el.innerText.trim().replace(/\\s+/g,'|'),odds:el.querySelector('.status1')?.innerText.trim(),cls:el.className};
  }''')
  step('find_open_bet_item', bool(item and item.get('id')), item)
  if item:
   fr.locator('[id="'+item['id']+'"]').first.click(force=True); page.wait_for_timeout(250)
   selected=fr.evaluate('document.getElementById("'+item['id']+'").className.includes("selected")')
   step('select_bet_item', selected, {'id':item['id']})
   fr.fill('#betmoney','1')
   fr.locator('#btn_orderconfirm').click(force=True); page.wait_for_timeout(1000)
   order_count=fr.locator('#order').count()
   order_text=fr.locator('#order').inner_text() if order_count else ''
   step('open_order_dialog', order_count>0 and ('注数' in order_text and '总金额' in order_text), {'order_count':order_count,'text':order_text[:300]})
   if order_count:
    fr.locator('#order #btn_submit').click(force=True); page.wait_for_timeout(1800)
    result_text=''
    if fr.locator('#bd_betitemlist:visible').count(): result_text=fr.locator('#bd_betitemlist').inner_text()
    elif fr.locator('#bd_betitemlist').count(): result_text=fr.locator('#bd_betitemlist').inner_text()
    balance_after=api(fr,'/Member/MemberInfo')['Data']['Balance']
    step('submit_order_success_feedback', '成功' in result_text or '注单' in result_text, {'result_text':result_text[:500]})
    step('balance_decreased', abs((balance_before-1)-balance_after)<0.001, {'before':balance_before,'after':balance_after})
    latest=fr.locator('body').inner_text()
    step('latest_bet_visible', item['id'] in latest or ('冠军 小' in latest) or ('冠亚' in latest and '1' in latest), {'excerpt':latest[:500],'betno':item['id']})
   # 清空后空提交必须前端失败且不改变余额
   close_layers(fr)
   before_invalid=api(fr,'/Member/MemberInfo')['Data']['Balance']
   if fr.locator('.fn-cancel').count(): fr.locator('.fn-cancel').first.click(force=True); page.wait_for_timeout(200)
   fr.fill('#betmoney','1')
   fr.locator('#btn_orderconfirm').click(force=True); page.wait_for_timeout(800)
   txt=''
   if fr.locator('.layui-layer:visible').count(): txt=fr.locator('.layui-layer:visible').first.inner_text()
   after_invalid=api(fr,'/Member/MemberInfo')['Data']['Balance']
   step('empty_submit_rejected_no_mutation', '未选择任何号码' in txt and after_invalid==before_invalid, {'message':txt,'before':before_invalid,'after':after_invalid})
  required={'open_game_iframe','wait_open_period','find_open_bet_item','select_bet_item','open_order_dialog','submit_order_success_feedback','balance_decreased','latest_bet_visible','empty_submit_rejected_no_mutation'}
  seen={x['name'] for x in res['steps']}
  res['missing_steps']=sorted(required-seen)
  res['passed']=all(x['passed'] for x in res['steps']) and not errors and not res['missing_steps']
  b.close()
except Exception as e:
 res['exception']=str(e); res['passed']=False
finally:
 if state0 is not None: STATE.write_bytes(state0)
 if bets0 is not None: BETS.write_bytes(bets0)
 OUT.write_text(json.dumps(res,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps({'passed':res.get('passed'),'steps':[(x['name'],x['passed']) for x in res.get('steps',[])],'missing':res.get('missing_steps'),'errors':res.get('errors'),'exception':res.get('exception')},ensure_ascii=False,indent=2))
