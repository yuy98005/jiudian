import json
from pathlib import Path
from playwright.sync_api import sync_playwright
import local_sim_harness  # noqa: F401
ROOT=Path('/opt/workspaces/other-project'); OUT=ROOT/'capture-evidence/local-verification/member-waybet-browser.json'
BASE=local_sim_harness.base_url('member'); STATE=local_sim_harness.STATE_PATH
state0=STATE.read_bytes() if STATE.exists() else None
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
def close_layer(fr):
 for _ in range(4):
  if not fr.locator('.layui-layer:visible').count(): break
  layer=fr.locator('.layui-layer:visible').first
  if layer.locator('.layui-layer-btn0').count(): layer.locator('.layui-layer-btn0').first.click(force=True)
  else: layer.locator('.layui-layer-close').first.click(force=True)
  fr.page.wait_for_timeout(450)
def confirm_layer(fr):
 fr.locator('.layui-layer:visible .layui-layer-btn0').first.click(force=True); fr.page.wait_for_timeout(900)
res={'steps':[],'restored_state_after_evidence':True}
try:
 with sync_playwright() as p:
  b=p.chromium.launch(headless=True,args=['--no-sandbox']); page=b.new_context(viewport={'width':1600,'height':950}).new_page(); page.set_default_timeout(5000)
  errors=[]; page.on('pageerror',lambda e:errors.append(str(e)))
  login(page); fr=next((f for f in page.frames if f.name=='ifr_main'),None)
  res['errors']=errors
  def step(n,ok,d=None): res['steps'].append({'name':n,'passed':bool(ok),'detail':d})
  step('open_game_iframe',bool(fr),{'url':fr.url if fr else None})
  fr.locator('.waybet-link a').first.click(force=True); page.wait_for_timeout(1800)
  step('open_waybet_list',fr.locator('#waybet').count()>0,{'hash':fr.evaluate('location.hash'),'text':fr.locator('#waybet').inner_text()[:200] if fr.locator('#waybet').count() else ''})
  fr.locator('#waybet .fn-add').first.click(force=True); page.wait_for_timeout(1800)
  step('open_add_form',fr.locator('#add_eidt_waybet').count()>0,{'hash':fr.evaluate('location.hash')})
  name='浏览器方式投A'
  fr.locator('input[name="1_big_small"][value="11"]').first.check(force=True)
  fr.locator('.waybet-item[index="1"] [name=SettingName]').fill(name)
  fr.locator('.waybet-item[index="1"] [name=MoneyBetList]').fill('1')
  fr.locator('.waybet-item[index="1"] [name=MaxWinMoney]').fill('100')
  fr.locator('.waybet-item[index="1"] [name=MaxLoseMoney]').fill('100')
  fr.locator('.waybet-item[index="1"] input[type=submit]').click(force=True); page.wait_for_timeout(1200)
  alert_text=fr.locator('.layui-layer:visible').first.inner_text() if fr.locator('.layui-layer:visible').count() else ''
  step('create_success_alert','保存成功' in alert_text,{'alert':alert_text})
  close_layer(fr); page.wait_for_timeout(1500)
  step('back_to_list_after_create',fr.locator('#waybet').count()>0,{'hash':fr.evaluate('location.hash')})
  row=fr.locator('#waybet tbody tr',has_text=name)
  step('list_has_created',row.count()>0,{'rows':fr.locator('#waybet tbody').inner_text()[:500] if fr.locator('#waybet tbody').count() else ''})
  row_id=row.first.get_attribute('id') if row.count() else None
  step('row_id',bool(row_id),{'id':row_id})
  # 启停
  row.first.locator('.fn-status').click(force=True); page.wait_for_timeout(500); confirm_layer(fr); page.wait_for_timeout(500)
  close_layer(fr); page.wait_for_timeout(1500)
  row=fr.locator('#waybet tbody tr',has_text=name)
  cls=row.first.locator('.fn-status').get_attribute('class') if row.count() else ''
  step('switch_click_no_error',row.count()>0 and 'waybetoff' in (cls or ''),{'class':cls})
  # 修改
  row.first.locator('a[href*="waybet.add"]').click(force=True); page.wait_for_timeout(1600)
  step('open_edit',fr.locator('#add_eidt_waybet').count()>0,{'hash':fr.evaluate('location.hash')})
  newname='浏览器方式投B'
  fr.locator('.waybet-item[index="1"] [name=SettingName]').fill(newname)
  fr.locator('.waybet-item[index="1"] input[type=submit]').click(force=True); page.wait_for_timeout(1200)
  alert_text=fr.locator('.layui-layer:visible').first.inner_text() if fr.locator('.layui-layer:visible').count() else ''
  close_layer(fr); page.wait_for_timeout(1500)
  step('edit_submit_reflected','保存成功' in alert_text and fr.locator('#waybet tbody tr',has_text=newname).count()>0,{'alert':alert_text,'hash':fr.evaluate('location.hash')})
  # 删除
  row=fr.locator('#waybet tbody tr',has_text=newname)
  row.first.locator('.fn-remove').click(force=True); page.wait_for_timeout(500); confirm_layer(fr); page.wait_for_timeout(700)
  close_layer(fr); page.wait_for_timeout(1500)
  remaining=fr.locator('#waybet tbody tr',has_text=newname).count()
  step('delete_click_removed',remaining==0,{'remaining':remaining,'text':fr.locator('#waybet tbody').inner_text()[:400] if fr.locator('#waybet tbody').count() else ''})
  required={'open_game_iframe','open_waybet_list','open_add_form','create_success_alert','back_to_list_after_create','list_has_created','row_id','switch_click_no_error','open_edit','edit_submit_reflected','delete_click_removed'}
  seen={x['name'] for x in res['steps']}; res['missing_steps']=sorted(required-seen)
  res['passed']=all(x['passed'] for x in res['steps']) and not errors and not res['missing_steps']
  b.close()
except Exception as e:
 res['exception']=str(e); res['passed']=False
finally:
 if state0 is not None: STATE.write_bytes(state0)
 OUT.write_text(json.dumps(res,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps({'passed':res.get('passed'),'steps':[(x['name'],x['passed']) for x in res.get('steps',[])],'missing':res.get('missing_steps'),'errors':res.get('errors'),'exception':res.get('exception')},ensure_ascii=False,indent=2))
