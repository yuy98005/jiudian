#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""C2 代理 report 父页真实点击链本地验收。"""
import json,sys,shutil,time
from pathlib import Path
from playwright.sync_api import sync_playwright
sys.path.insert(0,str(Path(__file__).parent))
import verify_game_pages_runtime as V
import local_sim_harness  # noqa: F401
ROOT=Path('/opt/workspaces/other-project'); OUT=ROOT/'capture-evidence/local-verification/agent-report-c2'
OUT.mkdir(parents=True,exist_ok=True)
BASE=local_sim_harness.base_url('agent'); STATE=local_sim_harness.STATE_PATH; BETS=local_sim_harness.BETS_PATH
state0=STATE.read_bytes() if STATE.exists() else b'{}'; bets0=BETS.read_bytes() if BETS.exists() else b'[]'
seed_state={'open':True,'paused':False,'balance':1000,'credit':1000,'adjust':{},'finance':{'report_share_rate':0.5},'member_settings':{'actual_hold_rate':{},'odds_gap':{},'hold_money_discount':{'5000001':{'2001':[{'MarketTypeId':2034,'DiscountRate':95}]}}}}
# 报表营业日按 06:00 切日；06:00 前页面默认仍查询前一天。
_NOW=time.localtime()
if _NOW.tm_hour < 6:
    TODAY=time.strftime('%Y-%m-%d', time.localtime(time.mktime(_NOW)-86400))
else:
    TODAY=time.strftime('%Y-%m-%d', _NOW)
PERIOD=TODAY.replace('-','')+'001'
seed_bets=[{'BetId':910001,'GameId':2001,'GameName':'英国赛车','PeriodNo':PERIOD,'BetNo':203401,'BetNoFullName':'第三名 龙','BetNoName':'第三名 龙','Odds':2.0,'BetMoney':100.0,'TotalBetMoney':100.0,'BetTime':TODAY+' 10:00:00','BetStatus':1,'IsCancel':False,'SettleStatus':1,'ResultStatus':'赢','MemberProfitMoney':100.0,'ResultMoney':200.0,'Account':'huiyuan111','MemberReturnWaterRate':0.865,'HandicapId':1}]
res={'passed':False,'steps':[]}
def step(name,ok,**kw): res['steps'].append(dict(name=name,passed=bool(ok),**kw))
try:
 STATE.write_text(json.dumps(seed_state,ensure_ascii=False),encoding='utf-8')
 BETS.write_text(json.dumps(seed_bets,ensure_ascii=False),encoding='utf-8')
 with sync_playwright() as p:
  b=p.chromium.launch(headless=True,args=['--no-sandbox']); page=b.new_context(viewport={'width':1650,'height':950}).new_page()
  errors=[]; bad=[]; page.on('pageerror',lambda e:errors.append(str(e))); page.on('response',lambda r:bad.append({'status':r.status,'url':r.url}) if r.status>=400 else None)
  V.login(page,BASE)
  navs=page.eval_on_selector_all('#nav a',"as=>as.map((a,i)=>({i,text:(a.innerText||'').trim(),href:a.getAttribute('href')||''}))")
  hit=next(x for x in navs if x['text']=='报表')
  page.eval_on_selector_all('#nav a','(as,i)=>(window.jQuery?jQuery(as[i]).click():as[i].click())',hit['i']); page.wait_for_timeout(2500)
  step('open_report_home',page.locator('#report input[type="submit"]').count()>0,hash=page.evaluate('location.hash'))
  page.eval_on_selector('#report input[type="submit"]','e=>window.jQuery?jQuery(e).click():e.click()'); page.wait_for_timeout(3000)
  txt=page.evaluate('()=>document.querySelector("#main")?document.querySelector("#main").innerText:document.body.innerText')
  step('summary_rendered','huiyuan111' in txt and '100' in txt and '101' in txt,excerpt=txt[:500],hash=page.evaluate('location.hash'))
  links=page.locator('tbody a.fn-view-report')
  step('summary_drill_link',links.count()>0,count=links.count())
  links.first.click(force=True); page.wait_for_timeout(2600)
  txt=page.evaluate('()=>document.querySelector("#main")?document.querySelector("#main").innerText:document.body.innerText')
  step('member_summary_rendered',TODAY in txt and '101' in txt,excerpt=txt[:400],hash=page.evaluate('location.hash'))
  links=page.locator('tbody a.fn-view-report')
  step('member_day_link',links.count()>0,count=links.count())
  links.first.click(force=True); page.wait_for_timeout(3000)
  txt=page.evaluate('()=>document.querySelector("#main")?document.querySelector("#main").innerText:document.body.innerText')
  step('detail_rendered','910001' in txt and '第三名 龙' in txt and '0.865%' in txt and '100.87' in txt,excerpt=txt[:800],hash=page.evaluate('location.hash'))
  page.screenshot(path=str(OUT/'detail.png'),full_page=True)
  # 退水报表/明细：真实当前账号隐藏入口；本地用同一报表参数直接验证模板与数值，不冒充真实入口可见。
  h=page.evaluate('location.hash')
  q=h.split('?',1)[1] if '?' in h else 'startDate=%s&endDate=%s&periodNo=0&reportType=11&settleStatus=1&start=%s&end=%s&gameIds=2001' % (TODAY,TODAY,TODAY,TODAY)
  q=q.replace('reportType=0','reportType=11') if 'reportType=0' in q else q+'&reportType=11'
  page.evaluate('(h)=>G.util.setHash(h)','#!report.discount_detail?'+q)
  page.wait_for_timeout(2600)
  txt=page.evaluate('()=>document.querySelector("#main")?document.querySelector("#main").innerText:document.body.innerText')
  step('discount_detail_rendered','910001' in txt and '95%' in txt and '95' in txt and '48' in txt,excerpt=txt[:800],hash=page.evaluate('location.hash'))
  page.screenshot(path=str(OUT/'discount-detail.png'),full_page=True)
  bad2=[x for x in bad if not any(s in x['url'] for s in ('hinet.net','baidu.com','/ip='))]
  step('no_runtime_errors',not errors and not bad2 and 'Template Error' not in txt,pageerrors=errors,bad=bad2)
  res['passed']=all(x['passed'] for x in res['steps'])
  b.close()
except Exception as e:
 res['exception']=repr(e)
finally:
 STATE.write_bytes(state0); BETS.write_bytes(bets0)
 (OUT/'result.json').write_text(json.dumps(res,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps({'passed':res.get('passed'),'steps':[(x['name'],x['passed']) for x in res.get('steps',[])],'exception':res.get('exception')},ensure_ascii=False,indent=2))
