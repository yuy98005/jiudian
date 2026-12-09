#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""逐个点击 shell 游戏入口，验证游戏 iframe 是否真正切换且加载业务内容。"""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright
import local_sim_harness  # noqa: F401
ROOT=Path('/opt/workspaces/other-project')
OUT=ROOT/'docs/daxin-map/game-switch-verification.json'
SHOTS=ROOT/'capture-evidence/local-verification/game-switch'
SHOTS.mkdir(parents=True,exist_ok=True)

def login(page,base):
 page.goto(base+'/');page.fill('input[name=SafeCode]','x');page.eval_on_selector('form[action="/App/TestSpeed"]','f=>f.removeAttribute("target")');page.click('input[type=submit]');page.wait_for_timeout(500)
 page.click('.fn-line-type[name="0"]');page.wait_for_timeout(250)
 if page.locator('.fn-device-type').count():page.click('.fn-device-type[name="0"]');page.wait_for_timeout(350)
 page.locator('a.url').first.click();page.wait_for_timeout(600)
 page.fill('input[name=account]',('huiyuan1111' if ':18084' in base else 'zzkk688888'));page.fill('input[name=password]','x');page.click('#btn_submit');page.wait_for_timeout(2800)
 for _ in range(4):
  if not page.locator('.layui-layer').count():break
  btn=page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first
  if btn.count():btn.click(force=True)
  page.wait_for_timeout(250)
 if page.locator('.fn-agree').count():page.locator('.fn-agree').first.click(force=True);page.wait_for_timeout(2400)

def frame_state(page):
 out={}
 for f in page.frames:
  if f.name in ('ifr_main','ifr_result','ifr_period_status'):
   try:
    out[f.name]={'url':f.url,'textlen':f.evaluate('document.body?document.body.innerText.length:0'),'rows':f.evaluate('document.querySelectorAll("table tr").length')}
   except Exception as e:out[f.name]={'error':str(e)}
 return out

out={}
with sync_playwright() as p:
 for end,base in [('member',local_sim_harness.base_url('member')),('agent',local_sim_harness.base_url('agent'))]:
  b=p.chromium.launch(headless=True,args=['--no-sandbox'])
  page=b.new_context(viewport={'width':1650,'height':950},ignore_https_errors=True).new_page()
  logs={'pageerror':[],'console':[],'bad':[]}
  page.on('pageerror',lambda e:logs['pageerror'].append({'message':str(e),'stack':getattr(e,'stack','')}))
  page.on('console',lambda m:logs['console'].append({'type':m.type,'text':m.text,'location':m.location}))
  page.on('response',lambda r:logs['bad'].append({'status':r.status,'url':r.url}) if r.status>=400 else None)
  login(page,base)
  # 真实用户先进入一个业务模块；游戏切换逻辑会沿用当前模块 hash
  try:
   navtext='下注状况' if end=='member' else '即时注单'
   page.locator('a').filter(has_text=navtext).first.click(force=True,timeout=2500)
   page.wait_for_timeout(2200)
  except Exception: pass
  games=page.evaluate('''()=>[...document.querySelectorAll('#lottery_list .item[domain], .item[domain]')].map((x,i)=>({i,text:(x.innerText||'').trim().replace(/\\s+/g,' '),domain:x.getAttribute('domain'),visible:!!(x.offsetWidth||x.offsetHeight)})).filter(x=>x.domain&&x.domain.includes('GameId='))''')
  # 去重 GameId
  uniq=[];seen=set()
  for g in games:
   gid=(g['domain'].split('GameId=')[1].split('&')[0] if 'GameId=' in g['domain'] else str(g['i']))
   if gid not in seen:seen.add(gid);uniq.append(g|{'gameid':gid})
  res=[]
  for g in uniq:
   logs['pageerror'].clear();logs['console'].clear();logs['bad'].clear()
   sel=f".item[domain*='GameId={g['gameid']}']"
   try:
    if not g.get('visible'):
     try:
      page.locator('.link-more').first.click(force=True,timeout=1200)
      page.wait_for_timeout(350)
     except Exception: pass
    page.locator(sel).first.click(force=True,timeout=2500);clicked=True
   except Exception:clicked=False
   page.wait_for_timeout(2500)
   state=frame_state(page)
   active=page.evaluate('''(gid)=>{let x=[...document.querySelectorAll('.item[domain]')].find(x=>(x.getAttribute('domain')||'').includes('GameId='+gid));return x?{cls:x.className,text:(x.innerText||'').trim().replace(/\\s+/g,' ')}:null}''',g['gameid'])
   shot=SHOTS/end/f"{g['gameid']}.png";shot.parent.mkdir(parents=True,exist_ok=True)
   try:page.screenshot(path=str(shot),full_page=True,timeout=4000)
   except Exception:pass
   # 过滤外网参考站噪音
   pe=[]
   for e in logs['pageerror']:
    msg=e.get('message','')
    if 'ERR_NAME_NOT_RESOLVED' not in msg:pe.append(msg)
   ce=[]
   for e in logs['console']:
    loc=(e.get('location') or {}).get('url','')
    if e['type']=='error' and not any(x in loc for x in ('hinet.net','baidu.com')):ce.append(e)
   bad=[x for x in logs['bad'] if not any(y in x['url'] for y in ('hinet.net','baidu.com'))]
   res.append({'gameid':g['gameid'],'text':g['text'],'visible':g['visible'],'clicked':clicked,'active':active,'frames':state,'pageerrors':pe,'console_errors':ce,'bad':bad,'shot':str(shot.relative_to(ROOT))})
  out[end]={'games':res}
  b.close()
OUT.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:[{'gid':x['gameid'],'clicked':x['clicked'],'url':x['frames'].get('ifr_main',{}).get('url',''),'textlen':x['frames'].get('ifr_main',{}).get('textlen'),'errors':len(x['pageerrors'])+len(x['console_errors'])+len(x['bad'])} for x in v['games']] for k,v in out.items()},ensure_ascii=False,indent=2))
