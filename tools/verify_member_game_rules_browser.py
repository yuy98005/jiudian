#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""浏览器验证会员游戏规则随 9 个游戏切换；只访问本地。"""
import json,hashlib,time
from pathlib import Path
from playwright.sync_api import sync_playwright
import local_sim_harness  # noqa: F401
ROOT=Path('/opt/workspaces/other-project'); BASE=local_sim_harness.base_url('member')
OUT=ROOT/'capture-evidence/local-verification/member-game-rules-browser.json'
GAMES=[2001,2002,2003,2102,2103,2202,2203,2300,2301]
MARKERS={
2001:'英国赛车',2002:'英国极速赛车',2003:'英国飞艇',
2102:'英国时时彩',2103:'英国极速时时彩',2202:'英国快乐彩',2203:'英国极速快樂彩',
2300:'英国快三',2301:'英国极速快三'}
def login(page):
 page.goto(BASE+'/',wait_until='domcontentloaded',timeout=10000)
 page.fill('input[name=SafeCode]','x'); page.eval_on_selector('form[action="/App/TestSpeed"]','f=>f.removeAttribute("target")');page.click('input[type=submit]'); page.wait_for_timeout(500)
 if page.locator('.fn-line-type[name="0"]').count(): page.click('.fn-line-type[name="0"]'); page.wait_for_timeout(200)
 if page.locator('.fn-device-type[name="0"]').count(): page.click('.fn-device-type[name="0"]'); page.wait_for_timeout(200)
 page.locator('a.url').first.click(); page.wait_for_timeout(700)
 page.fill('input[name=account]','huiyuan1111'); page.fill('input[name=password]','x'); page.click('#btn_submit'); page.wait_for_timeout(2400)
 for _ in range(4):
  if not page.locator('.layui-layer:visible').count(): break
  page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True); page.wait_for_timeout(250)
 if page.locator('.fn-agree').count(): page.locator('.fn-agree').first.click(force=True); page.wait_for_timeout(2400)
 for _ in range(4):
  if not page.locator('.layui-layer:visible').count(): break
  page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True); page.wait_for_timeout(250)
 page.wait_for_selector('#lottery_list .item[domain]',timeout=10000)
def frame(page): return next((f for f in page.frames if f.name=='ifr_main'),None)
def wait_game(page,gid):
 end=time.time()+10; last=''
 while time.time()<end:
  fr=frame(page)
  if fr:
   try:
    last=fr.url
    if ('GameId=%s'%gid) in fr.url and str(fr.evaluate('window.Global&&Global.GameId'))==str(gid): return fr
   except Exception: pass
  page.wait_for_timeout(150)
 raise TimeoutError('game frame timeout %s last=%s'%(gid,last))
def click_game(page,gid):
 # 菜单项可能被“更多游戏”下拉遮住；先 hover，再真实 click，必要时用 DOM click 兜底。
 item=page.locator('#lottery_list .item[domain*="GameId=%s"]'%gid).first
 try:
  if not item.is_visible(): page.locator('.link-more').first.hover(timeout=2000); page.wait_for_timeout(250)
 except Exception:
  try: page.locator('.link-more').first.hover(timeout=2000); page.wait_for_timeout(250)
  except Exception: pass
 try: item.click(timeout=2500)
 except Exception: page.eval_on_selector('#lottery_list .item[domain*="GameId=%s"]'%gid,'e=>e.click()')
 page.wait_for_timeout(1800)
def main():
 res={'steps':[],'games':{},'passed':False}
 with sync_playwright() as p:
  b=p.chromium.launch(headless=True,args=['--no-sandbox']); page=b.new_context(viewport={'width':1600,'height':950}).new_page()
  errors=[]; page.on('pageerror',lambda e:errors.append(str(e)))
  login(page)
  for gid in GAMES:
   click_game(page,gid)
   fr=wait_game(page,gid)
   # 从游戏 iframe 内按真实路由打开游戏规则
   fr.evaluate("() => window.G && G.util && G.util.setHash ? G.util.setHash('#!rule') : (location.hash='#!rule')")
   page.wait_for_timeout(1800)
   txt=fr.locator('body').inner_text()
   marker=MARKERS[gid]
   local=(ROOT/('daxin-member/webroot/_pages/rules/game%d.html'%gid)).read_bytes()
   row={'frame_game':fr.evaluate('window.Global&&Global.GameId'),'hash':fr.evaluate('location.hash'),'marker':marker,'marker_found':marker in txt,'text_len':len(txt),'local_sha256':hashlib.sha256(local).hexdigest()}
   # 额外防止串游戏：其他游戏标题不应成为当前规则主标题。
   row['other_markers_found']=[m for g,m in MARKERS.items() if g!=gid and m in txt]
   row['passed']=row['frame_game']==gid and row['marker_found'] and len(txt)>1500
   res['games'][str(gid)]=row
   page.wait_for_timeout(250)
  res['errors']=errors
  res['passed']=all(x['passed'] for x in res['games'].values()) and not errors
  b.close()
 OUT.write_text(json.dumps(res,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps({'passed':res['passed'],'games':{k:{'passed':v['passed'],'marker':v['marker'],'frame_game':v['frame_game'],'hash':v['hash'],'len':v['text_len']} for k,v in res['games'].items()},'errors':errors},ensure_ascii=False,indent=2))
if __name__=='__main__': main()
