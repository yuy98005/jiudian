import json, time, urllib.parse, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
import local_sim_harness  # noqa: F401
ROOT=Path('/opt/workspaces/other-project'); OUT=ROOT/'capture-evidence/local-verification/agent-followbet-browser.json'
BASE=local_sim_harness.base_url('agent')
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

def cleanup_rows():
 try:
  rows=json.loads(urllib.request.urlopen(BASE+'/FollowBet/GetFollowBetList',timeout=5).read().decode())['Data']['Details']
  for x in rows:
   if x.get('FollowBetName') in ('浏览器验证跟投','浏览器验证跟投-已改'):
    data=urllib.parse.urlencode({'followBetSettingId':str(x['FollowBetSettingId'])}).encode()
    urllib.request.urlopen(urllib.request.Request(BASE+'/FollowBet/DeleteFollowBetSetting/',data=data,method='POST'),timeout=5).read()
 except Exception:
  pass

with sync_playwright() as p:
 cleanup_rows()
 b=p.chromium.launch(headless=True,args=['--no-sandbox']); page=b.new_context(viewport={'width':1600,'height':950}).new_page()
 errors=[]; page.on('pageerror',lambda e:errors.append(str(e)))
 login(page)
 res={'steps':[],'errors':errors}
 def step(name,ok,extra=None): res['steps'].append({'name':name,'passed':bool(ok),'detail':extra})
 try:
  page.evaluate("G.util.setHash('#!followbet.list')"); page.wait_for_timeout(1800)
  step('open_list', page.locator('#followlist').count()>0, {'text':page.locator('body').inner_text()[:200]})
  page.locator('.fn-add').click(force=True); page.wait_for_timeout(1800)
  step('open_add', page.locator('#add_followbet').count()>0, {'hash':page.evaluate('location.hash')})
  # 填真实表单字段；目标账号通过隐藏字段模拟“账号列表”选择结果，验证表单序列化和后端闭环。
  page.fill('#FollowBetName','浏览器验证跟投')
  page.evaluate("document.querySelector('#FollowBetTargetIds').value='4327489'")
  page.fill('#FollowBetRate','20')
  page.locator('input[name=GameIds]').first.check(force=True)
  page.fill('input[name=SafeCode0]','safe')
  page.fill('input[name=Account0]','huiyuan111')
  page.fill('input[name=Password0]','pass')
  page.fill('input[name=DispatchRate0]','100')
  page.locator('#add_followbet input[type=submit]').click(force=True); page.wait_for_timeout(2500)
  txt=page.locator('body').inner_text()
  step('create_submit', '浏览器验证跟投' in txt or '保存成功' in txt, {'text':txt[:500],'errors':list(errors)})
  # 先关闭保存成功 layer，让前端自己的 history.back() 回列表；不能抢先手动跳 hash。
  if page.locator('.layui-layer:visible .layui-layer-btn0').count():
   page.locator('.layui-layer:visible .layui-layer-btn0').first.click(force=True)
   page.wait_for_timeout(1800)
  if not page.locator('#followlist').count():
   page.evaluate("G.util.setHash('#!followbet.list')"); page.wait_for_timeout(1500)
  txt=page.locator('body').inner_text()
  row=page.locator('#tbody tr').filter(has_text='浏览器验证跟投')
  step('list_has_created', row.count()>0, {'text':txt[:500], 'hash':page.evaluate('location.hash')})
  if row.count():
   fid=row.first.evaluate("tr=>{let x=tr.querySelector('td[id]'); return x?x.id:null}")
   step('row_id', bool(fid), {'id':fid})
   if fid:
    # 启停按钮带 confirm，直接覆盖 confirm 后点击
    row.first.locator('.fn-switch').click(force=True); page.wait_for_timeout(700)
    if page.locator('.layui-layer:visible .layui-layer-btn0').count(): page.locator('.layui-layer:visible .layui-layer-btn0').first.click(force=True)
    page.wait_for_timeout(2200)
    if page.locator('.layui-layer:visible .layui-layer-btn0').count(): page.locator('.layui-layer:visible .layui-layer-btn0').first.click(force=True); page.wait_for_timeout(500)
    txt=page.locator('body').inner_text()
    step('switch_click_no_error', (not errors) and '跟投中' in txt, {'errors':list(errors),'text':txt[:400]})
    # 修改：从列表真实点击“修改”，改组名后提交，验证 edit 上下文和更新闭环。
    row=page.locator('#tbody tr').filter(has_text='浏览器验证跟投')
    if row.count():
     row.first.locator('a[href*="followbet.add"]').click(force=True); page.wait_for_timeout(1600)
     step('open_edit', page.locator('#add_followbet').count()>0 and '修改跟投' in page.locator('body').inner_text(), {'hash':page.evaluate('location.hash')})
     page.fill('#FollowBetName','浏览器验证跟投-已改')
     page.locator('#add_followbet input[type=submit]').click(force=True); page.wait_for_timeout(1800)
     if page.locator('.layui-layer:visible .layui-layer-btn0').count():
      page.locator('.layui-layer:visible .layui-layer-btn0').first.click(force=True); page.wait_for_timeout(1600)
     if not page.locator('#followlist').count(): page.evaluate("G.util.setHash('#!followbet.list')"); page.wait_for_timeout(1200)
     txt=page.locator('body').inner_text()
     step('edit_submit_reflected', '浏览器验证跟投-已改' in txt, {'text':txt[:500]})
    # 删除，确认框同理
    row=page.locator('#tbody tr').filter(has_text='浏览器验证跟投-已改')
    if row.count():
     row.first.locator('.fn-delete').click(force=True); page.wait_for_timeout(700)
     if page.locator('.layui-layer:visible .layui-layer-btn0').count(): page.locator('.layui-layer:visible .layui-layer-btn0').first.click(force=True)
     page.wait_for_timeout(3000)
     txt=page.locator('body').inner_text()
     step('delete_click_removed_or_success', '浏览器验证跟投-已改' not in txt or '操作成功' in txt, {'text':txt[:500]})
 except Exception as e:
  res['exception']=str(e)
 res['passed']=all(x['passed'] for x in res['steps']) and not errors and 'exception' not in res
 OUT.write_text(json.dumps(res,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps({'passed':res['passed'],'steps':res['steps'],'errors':errors,'exception':res.get('exception')},ensure_ascii=False,indent=2))
 b.close()
