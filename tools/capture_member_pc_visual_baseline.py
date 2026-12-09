#!/usr/bin/env python3
# 本地会员 PC 干净视觉基线：1500x950（与真实 real_evidence_capture PC 视口一致）、9 游戏默认下注页、关闭弹窗；只访问本地。
import json,time
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path('/opt/workspaces/other-project'); OUT=ROOT/'capture-evidence/local-visual/member-pc'; OUT.mkdir(parents=True,exist_ok=True)
BASE='http://127.0.0.1:18084'; GAMES=[2001,2002,2003,2102,2103,2202,2203,2300,2301]
def close_layers(page):
 for _ in range(5):
  if not page.locator('.layui-layer:visible').count():break
  page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True);page.wait_for_timeout(200)
def login(page):
 page.goto(BASE+'/',wait_until='domcontentloaded');page.fill('input[name=SafeCode]','x');page.eval_on_selector('form[action="/App/TestSpeed"]','f=>f.removeAttribute("target")');page.click('input[type=submit]');page.wait_for_timeout(450)
 if page.locator('.fn-line-type[name="0"]').count():page.click('.fn-line-type[name="0"]');page.wait_for_timeout(180)
 if page.locator('.fn-device-type[name="0"]').count():page.click('.fn-device-type[name="0"]');page.wait_for_timeout(180)
 page.locator('a.url').first.click();page.wait_for_timeout(650);page.fill('input[name=account]','huiyuan1111');page.fill('input[name=password]','x');page.click('#btn_submit');page.wait_for_timeout(2400)
 close_layers(page)
 if page.locator('.fn-agree').count():page.locator('.fn-agree').first.click(force=True);page.wait_for_timeout(2400)
 close_layers(page)
def click_game(page,gid):
 sel='#lottery_list .item[domain*="GameId=%s"]'%gid
 try:
  if not page.locator(sel).first.is_visible():page.locator('.link-more').first.hover(timeout=1200);page.wait_for_timeout(200)
 except Exception:
  try:page.locator('.link-more').first.hover(timeout=1200)
  except Exception:pass
 try:page.locator(sel).first.click(timeout=1800)
 except Exception:page.eval_on_selector(sel,'e=>e.click()')
def game_frame(page,gid):
 end=time.time()+8
 while time.time()<end:
  fr=next((f for f in page.frames if f.name=='ifr_main'),None)
  if fr:
   try:
    if ('GameId=%s'%gid) in fr.url and str(fr.evaluate('window.Global&&Global.GameId'))==str(gid):return fr
   except Exception:pass
  page.wait_for_timeout(150)
 raise TimeoutError('game frame timeout '+str(gid))
res={'viewport':{'width':1500,'height':950},'games':{},'passed':False}
with sync_playwright() as p:
 b=p.chromium.launch(headless=True,args=['--no-sandbox']);page=b.new_context(viewport={'width':1500,'height':950},device_scale_factor=1).new_page()
 errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
 login(page);page.wait_for_timeout(1800);close_layers(page)
 page.screenshot(path=str(OUT/'pc-open.png'),full_page=False)
 for gid in GAMES:
  click_game(page,gid);fr=game_frame(page,gid);page.wait_for_timeout(1200);close_layers(page)
  opened=False;probe={}
  for _w in range(15):
   try:
    probe=fr.evaluate('()=>{const items=[...document.querySelectorAll(".item")];const openItems=items.filter(e=>!(e.className||"").match(/status-stop|close/)&&!(e.innerText||"").includes("封盘"));return {items:items.length,openItems:openItems.length};}')
    if probe.get("openItems",0)>0:opened=True;break
   except Exception:pass
   page.wait_for_timeout(2000)
  close_layers(page)
  fp=OUT/('pc-game%d-open.png'%gid);page.screenshot(path=str(fp),full_page=False)
  info=fr.evaluate('''()=>({url:location.href,hash:location.hash,game:window.Global&&Global.GameId,type:window.Global&&Global.GameType,text:document.body.innerText.slice(0,300),items:document.querySelectorAll('.item').length})''')
  expected_hash={1:'#!liangm',2:'#!zhengh',3:'#!liangm',4:'#!zhengh'}[1 if gid in (2001,2002,2003) else 2 if gid in (2102,2103) else 3 if gid in (2202,2203) else 4]
  info['screenshot']=str(fp.relative_to(ROOT));info['expected_hash_prefix']=expected_hash;info['opened']=opened;info['probe']=probe;info['passed']=info['game']==gid and info['items']>0 and str(info['hash']).startswith(expected_hash)
  res['games'][str(gid)]=info
 res['errors']=errors;res['passed']=all(x['passed'] for x in res['games'].values()) and not errors
 b.close()
(OUT/'result.json').write_text(json.dumps(res,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'passed':res['passed'],'shots':len(res['games'])+1,'errors':errors[:3],'games':{k:{'passed':v['passed'],'items':v['items'],'hash':v['hash']} for k,v in res['games'].items()}},ensure_ascii=False,indent=2))
