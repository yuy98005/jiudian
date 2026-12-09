#!/usr/bin/env python3
# 测速页浏览器验证：线路表由服务端按环境发行（本地=本机端口），原版 JS 不改；任何链接都不得指向真实站。只访问本地。
import json
from pathlib import Path
from playwright.sync_api import sync_playwright
import local_sim_harness  # noqa: F401
ROOT=Path('/opt/workspaces/other-project'); OUT=ROOT/'capture-evidence/local-verification/testspeed-browser.json'
MEMBER_BASE=local_sim_harness.base_url('member')
AGENT_BASE=local_sim_harness.base_url('agent')

def enter(page,base,mobile=False):
 page.goto(base+'/',wait_until='domcontentloaded');page.fill('input[name=SafeCode]','x');page.eval_on_selector('form[action="/App/TestSpeed"]','f=>f.removeAttribute("target")');page.click('input[type=submit]');page.wait_for_timeout(1400)

def rows(page):
 return page.eval_on_selector_all('a','as=>as.map(a=>({text:(a.innerText||"").trim(),href:a.href})).filter(x=>x.href.includes("Member/Login")||x.text.includes("hy9635599")||x.text.includes("zjs7769535"))')
res={'cases':{},'passed':False}
with sync_playwright() as p:
 b=p.chromium.launch(headless=True,args=['--no-sandbox'])
 # 会员端：先选会员，再分别验电脑版和手机版。
 ctx=b.new_context(viewport={'width':430,'height':900});page=ctx.new_page();enter(page,MEMBER_BASE)
 page.click('.fn-line-type[name="0"]');page.wait_for_timeout(250)
 if page.locator('.fn-device-type[name="0"]').count():
  page.click('.fn-device-type[name="0"]');page.wait_for_timeout(1300)
 pc=rows(page);res['cases']['member_pc']={'rows':pc[:3],'passed':not any('andapple.com' in (x['text']+x['href']) for x in pc) and any((MEMBER_BASE + '/Member/Login') in x['href'] for x in pc) and not any('/H5/Member/Login' in x['href'] for x in pc)}
 ctx.close()
 # 重新走一遍入口验手机版，避免 POST 历史后退导致设备选择丢失。
 ctx=b.new_context(viewport={'width':430,'height':900});page=ctx.new_page();enter(page,MEMBER_BASE)
 page.click('.fn-line-type[name="0"]');page.wait_for_timeout(250)
 if page.locator('.fn-device-type[name="3"]').count():
  page.click('.fn-device-type[name="3"]');page.wait_for_timeout(1300)
 h5=rows(page);res['cases']['member_h5']={'rows':h5[:3],'passed':not any('andapple.com' in (x['text']+x['href']) for x in h5) and any((MEMBER_BASE + '/H5/Member/Login') in x['href'] and 'device=1' in x['href'] for x in h5)}
 ctx.close()
 # 代理端入口选代理线路，应发行本地代理线路 18083。
 ctx=b.new_context(viewport={'width':430,'height':900});page=ctx.new_page();enter(page,AGENT_BASE)
 page.click('.fn-line-type[name="1"]');page.wait_for_timeout(1300)
 ag=rows(page);res['cases']['agent_pc']={'rows':ag[:3],'passed':not any('andapple.com' in (x['text']+x['href']) for x in ag) and any((AGENT_BASE + '/Member/Login') in x['href'] for x in ag)}
 ctx.close();b.close()
res['passed']=all(x['passed'] for x in res['cases'].values())
OUT.write_text(json.dumps(res,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'passed':res['passed'],'cases':{k:{'passed':v['passed'],'first':v['rows'][0] if v['rows'] else None} for k,v in res['cases'].items()}},ensure_ascii=False,indent=2))
raise SystemExit(0 if res['passed'] else 1)
