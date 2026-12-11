#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""C2 代理 report 父页真实点击链本地验收。"""
import argparse,json,os,sys,time
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit
from playwright.sync_api import sync_playwright

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--back', choices=('native', 'fixture'),
                    help='verify detail back using the original response or an injected member breadcrumb')
parser.add_argument('--game', type=int, choices=(2001, 2102, 2202, 2300), default=2001)
args=parser.parse_args()
if args.game!=2001 and not args.back:
 parser.error('--game other than 2001 requires --back')
if args.back and any(os.environ.get(key) for key in (
        'DAXIN_AGENT_LOCAL', 'DAXIN_STATE_FILE', 'DAXIN_BETS_FILE', 'DAXIN_STATE_ISOLATION_DIR')):
 parser.error('--back requires the default disposable local server and state')
if args.back:
 os.environ.update(DAXIN_ISOLATE_STATE='1', DAXIN_GO_CONTROL_SYNC='0', DAXIN_GO_ODDS_SYNC='0')

import local_sim_harness
import verify_game_pages_runtime as V

ROOT=Path('/opt/workspaces/other-project'); OUT=ROOT/'capture-evidence/local-verification/agent-report-c2'
if args.back:
 OUT=OUT/(f'back-{args.back}' if args.game==2001 else f'back-{args.back}-{args.game}')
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
if args.game!=2001:
 seed_bets[0].update(GameId=args.game, GameName={2102:'英国时时彩',2202:'英国快乐彩',2300:'英国快三'}[args.game],
                     BetNo={2102:101101,2202:400202,2300:1300101}[args.game],
                     BetNoFullName='C2 fixture', BetNoName='C2 fixture')
res={'passed':False,'steps':[]}
if args.back:
 res['back_mode']=args.back
 res['game']=args.game
def step(name,ok,**kw): res['steps'].append(dict(name=name,passed=bool(ok),**kw))


def add_breadcrumb(route, detail):
 response=route.fetch()
 payload=response.json()
 member_id=int(parse_qs(urlsplit(route.request.url).query)['parentid'][0])
 # Shape only: the disposable fixture does not model a real multi-level tree.
 payload['Data']['PathInfo']['NodeList']=[
     {'NodeId':4327465,'NodeName':'root','NodeLevel':2,'IsLink':1,'ChildType':0},
     {'NodeId':4330041,'NodeName':'agent fixture','NodeLevel':3,'IsLink':1,'ChildType':2 if detail else 1},
     {'NodeId':member_id,'NodeName':'huiyuan111','NodeLevel':11,'IsLink':int(detail),'ChildType':6 if detail else 1},
 ]
 route.fulfill(response=response,json=payload)


def back_context(hash_value):
 query=parse_qs(unquote(hash_value).partition('?')[2])
 return {key:query.get(key) for key in ('parentid','gameIds','startDate','endDate')}


try:
 STATE.write_text(json.dumps(seed_state,ensure_ascii=False),encoding='utf-8')
 BETS.write_text(json.dumps(seed_bets,ensure_ascii=False),encoding='utf-8')
 with sync_playwright() as p:
  b=p.chromium.launch(headless=True,args=['--no-sandbox']); page=b.new_context(viewport={'width':1650,'height':950}).new_page()
  errors=[]; bad=[]; page.on('pageerror',lambda e:errors.append(str(e))); page.on('response',lambda r:bad.append({'status':r.status,'url':r.url}) if r.status>=400 else None)
  if args.back:
   page.route('**/*',lambda route: route.continue_() if route.request.url.startswith(BASE+'/') else route.abort())
  if args.back=='fixture':
   page.route('**/Report/GetReportBetDetail?*',lambda route:add_breadcrumb(route,True))
   page.route('**/Report/GetReportMemberSummary?*',lambda route:add_breadcrumb(route,False))
  V.login(page,BASE)
  page.locator('#nav a[href="#!report"]').click()
  submit=page.locator('#report input[type="submit"]')
  submit.wait_for()
  step('open_report_home',True,hash=page.evaluate('location.hash'))
  if args.back:
   checkboxes=page.locator('#report .checkbox_game')
   checkboxes.first.wait_for()
   for checkbox in checkboxes.all():
    checkbox.set_checked(checkbox.get_attribute('value')==str(args.game))
  submit.click(); page.wait_for_timeout(3000)
  txt=page.evaluate('()=>document.querySelector("#main")?document.querySelector("#main").innerText:document.body.innerText')
  step('summary_rendered','huiyuan111' in txt and '100' in txt and '101' in txt,excerpt=txt[:500],hash=page.evaluate('location.hash'))
  links=page.locator('tbody a.fn-view-report')
  step('summary_drill_link',links.count()>0,count=links.count())
  links.first.click(force=True); page.wait_for_timeout(2600)
  txt=page.evaluate('()=>document.querySelector("#main")?document.querySelector("#main").innerText:document.body.innerText')
  step('member_summary_rendered',TODAY in txt and '101' in txt,excerpt=txt[:400],hash=page.evaluate('location.hash'))
  summary_context=back_context(page.evaluate('location.hash'))
  if args.back:
   step('selected_game_context',summary_context['gameIds']==[str(args.game)],context=summary_context)
  links=page.locator('tbody a.fn-view-report')
  step('member_day_link',links.count()>0,count=links.count())
  links.first.click(force=True); page.wait_for_timeout(3000)
  txt=page.evaluate('()=>document.querySelector("#main")?document.querySelector("#main").innerText:document.body.innerText')
  step('detail_rendered','910001' in txt and seed_bets[0]['BetNoName'] in txt and '0.865%' in txt and '100.87' in txt,excerpt=txt[:800],hash=page.evaluate('location.hash'))
  page.screenshot(path=str(OUT/'detail.png'),full_page=True)
  detail_hash=page.evaluate('location.hash')
  if args.back:
   back=page.locator('#report_detail .fn-path-back')
   breadcrumbs=back.locator('..').locator('a.fn-view-report').count()
   back.click()
   page.locator('#report_detail').wait_for(state='hidden')
   page.locator('#report').wait_for()
   returned_hash=page.evaluate('location.hash')
   returned_context=back_context(returned_hash)
   step('detail_back_preserves_context', returned_hash.startswith('#!report.member_summary') and
        all(summary_context.values()) and returned_context==summary_context,
        links=breadcrumbs, hash=returned_hash, expected=summary_context, actual=returned_context)
   page.screenshot(path=str(OUT/'returned.png'),full_page=True)
   if args.back=='fixture' and returned_hash.startswith('#!report.member_summary'):
    with page.expect_response(lambda r:urlsplit(r.url).path.endswith('/Report/GetReportSummary')) as returned:
     page.locator('#report .fn-path-back').click()
    params=parse_qs(urlsplit(returned.value.url).query)
    step('summary_back_uses_agent_breadcrumb',
         returned.value.json()['Status']==1 and params.get('parentid')==['4330041'] and
         params.get('childtype')==['1'] and all(
             params.get(key)==summary_context[key] for key in ('gameIds','startDate','endDate')),
         parentid=params.get('parentid'), childtype=params.get('childtype'),
         gameIds=params.get('gameIds'), startDate=params.get('startDate'), endDate=params.get('endDate'))
    page.screenshot(path=str(OUT/'returned-agent-summary.png'),full_page=True)
  if args.game==2001:
   # 退水报表/明细：真实当前账号隐藏入口；本地用同一报表参数直接验证模板与数值，不冒充真实入口可见。
   h=detail_hash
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
if args.back:
 sys.exit(0 if res['passed'] else 1)
