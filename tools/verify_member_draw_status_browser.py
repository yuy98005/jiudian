#!/usr/bin/env python3
# 浏览器验证开奖 iframe 随 9 游戏切换；只访问本地。
import json,time
from pathlib import Path
from playwright.sync_api import sync_playwright
import local_sim_harness  # noqa: F401
ROOT=Path('/opt/workspaces/other-project'); OUT=ROOT/'capture-evidence/local-verification/member-draw-status-browser.json'; BASE=local_sim_harness.base_url('member')
GAMES=[2001,2002,2003,2102,2103,2202,2203,2300,2301]
EXPECT={1:('ball-pk10',10),2:('ball-ssc',5),3:('ball-klsf',8),4:('ball-k3',3)}
def login(page):
 page.goto(BASE+'/',wait_until='domcontentloaded',timeout=10000); page.fill('input[name=SafeCode]','x'); page.eval_on_selector('form[action="/App/TestSpeed"]','f=>f.removeAttribute("target")');page.click('input[type=submit]'); page.wait_for_timeout(500)
 if page.locator('.fn-line-type[name="0"]').count(): page.click('.fn-line-type[name="0"]'); page.wait_for_timeout(200)
 if page.locator('.fn-device-type[name="0"]').count(): page.click('.fn-device-type[name="0"]'); page.wait_for_timeout(200)
 page.locator('a.url').first.click(); page.wait_for_timeout(700); page.fill('input[name=account]','huiyuan1111'); page.fill('input[name=password]','x'); page.click('#btn_submit'); page.wait_for_timeout(2400)
 for _ in range(5):
  if not page.locator('.layui-layer:visible').count(): break
  page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True); page.wait_for_timeout(250)
 if page.locator('.fn-agree').count(): page.locator('.fn-agree').first.click(force=True); page.wait_for_timeout(2400)
 for _ in range(5):
  if not page.locator('.layui-layer:visible').count(): break
  page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True); page.wait_for_timeout(250)
def click_game(page,gid):
 sel='#lottery_list .item[domain*="GameId=%s"]'%gid
 try:
  if not page.locator(sel).first.is_visible(): page.locator('.link-more').first.hover(timeout=1500); page.wait_for_timeout(200)
 except Exception:
  try: page.locator('.link-more').first.hover(timeout=1500)
  except Exception: pass
 try: page.locator(sel).first.click(timeout=2000)
 except Exception: page.eval_on_selector(sel,'e=>e.click()')
def result_frame(page,gid):
 end=time.time()+9
 while time.time()<end:
  fr=next((f for f in page.frames if 'GetLatestDrawResult' in (f.url or '')),None)
  if fr:
   try:
    if fr.evaluate('document.readyState') in ('interactive','complete'):
     # 等 Ajax 填出球
     if fr.locator('.hd i').count(): return fr
   except Exception: pass
  page.wait_for_timeout(200)
 raise TimeoutError('result frame timeout '+str(gid))
res={'games':{},'passed':False}
with sync_playwright() as p:
 b=p.chromium.launch(headless=True,args=['--no-sandbox']); page=b.new_context(viewport={'width':1600,'height':950}).new_page()
 errs=[]; page.on('pageerror',lambda e:errs.append(str(e)))
 login(page)
 for gid in GAMES:
  click_game(page,gid); page.wait_for_timeout(2500); fr=result_frame(page,gid)
  typ=1 if gid in (2001,2002,2003) else 2 if gid in (2102,2103) else 3 if gid in (2202,2203) else 4
  cls,n=EXPECT[typ]
  info=fr.evaluate('''cls => ({html:document.body.innerHTML.slice(0,300), count:document.querySelectorAll('.hd i.'+cls).length, cls:cls, states:[...document.querySelectorAll('.state')].map(x=>x.innerText)})''',cls)
  row={'expected_class':cls,'expected_count':n,'actual_count':info['count'],'states':info['states'],'url':fr.url,'passed':info['count']==n}
  res['games'][str(gid)]=row
 res['errors']=errs; res['passed']=all(x['passed'] for x in res['games'].values()) and not errs
 b.close()
OUT.write_text(json.dumps(res,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'passed':res['passed'],'summary':{k:{'passed':v['passed'],'class':v['expected_class'],'count':v['actual_count'],'states':len(v['states'])} for k,v in res['games'].items()},'errors':errs[:3]},ensure_ascii=False,indent=2))
