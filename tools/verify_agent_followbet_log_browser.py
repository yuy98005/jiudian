import json
from pathlib import Path
from playwright.sync_api import sync_playwright
import local_sim_harness  # noqa: F401
ROOT=Path('/opt/workspaces/other-project'); OUT=ROOT/'capture-evidence/local-verification/agent-followbet-log-browser.json'
BASE=local_sim_harness.base_url('agent')
def login(page):
 page.goto(BASE+'/'); page.fill('input[name=SafeCode]','x'); page.eval_on_selector('form[action="/App/TestSpeed"]','f=>f.removeAttribute("target")');page.click('input[type=submit]'); page.wait_for_timeout(500)
 if page.locator('.fn-line-type[name="0"]').count(): page.click('.fn-line-type[name="0"]'); page.wait_for_timeout(200)
 if page.locator('.fn-device-type[name="0"]').count(): page.click('.fn-device-type[name="0"]'); page.wait_for_timeout(200)
 page.locator('a.url').first.click(); page.wait_for_timeout(700)
 page.fill('input[name=account]','zzkk688888'); page.fill('input[name=password]','x'); page.click('#btn_submit'); page.wait_for_timeout(2400)
 if page.locator('.fn-agree').count(): page.locator('.fn-agree').first.click(force=True); page.wait_for_timeout(1800)
 for _ in range(3):
  if not page.locator('.layui-layer:visible').count(): break
  layer=page.locator('.layui-layer:visible').first
  if layer.locator('.layui-layer-btn0').count(): layer.locator('.layui-layer-btn0').first.click(force=True)
  else: layer.locator('.layui-layer-close').first.click(force=True)
  page.wait_for_timeout(300)
with sync_playwright() as p:
 b=p.chromium.launch(headless=True,args=['--no-sandbox']); page=b.new_context(viewport={'width':1600,'height':950}).new_page(); page.set_default_timeout(6000)
 errors=[]; page.on('pageerror',lambda e:errors.append(str(e)))
 login(page)
 res={'steps':[],'errors':errors}
 def step(n,ok,d=None): res['steps'].append({'name':n,'passed':bool(ok),'detail':d})
 try:
  page.evaluate("G.util.setHash('#!followbet.log')"); page.wait_for_timeout(1800)
  step('open_followbet_log',page.locator('#followlog').count()>0,{'hash':page.evaluate('location.hash')})
  text=page.locator('#followlog').inner_text() if page.locator('#followlog').count() else ''
  rows=page.locator('#followlog #tbody tr').count()
  step('log_rows_rendered',rows>0 and '删除跟投设置' in text and '暂无数据' not in text,{'rows':rows,'excerpt':text[:500]})
  before=text
  page.locator('#followlog input[type=submit]').click(force=True); page.wait_for_timeout(1200)
  text2=page.locator('#followlog').inner_text()
  step('query_submit_rerenders',rows>0 and '删除跟投设置' in text2,{'rows':page.locator('#followlog #tbody tr').count(),'excerpt':text2[:400]})
 except Exception as e: res['exception']=str(e)
 required={'open_followbet_log','log_rows_rendered','query_submit_rerenders'}
 seen={x['name'] for x in res['steps']}; res['missing_steps']=sorted(required-seen)
 res['passed']=all(x['passed'] for x in res['steps']) and not errors and 'exception' not in res and not res['missing_steps']
 OUT.write_text(json.dumps(res,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps({'passed':res['passed'],'steps':[(x['name'],x['passed']) for x in res['steps']],'missing':res['missing_steps'],'errors':errors,'exception':res.get('exception')},ensure_ascii=False,indent=2))
 b.close()
