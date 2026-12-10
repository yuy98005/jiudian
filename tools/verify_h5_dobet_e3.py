#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E3：会员 H5 Layout_1 真实点击 DoBet → 余额/注单/PC/代理联动本地验收。"""
import json,sys,time,urllib.parse
from pathlib import Path
from playwright.sync_api import sync_playwright
sys.path.insert(0,'/opt/workspaces/other-project/tools')
import verify_member_dobet_crossend_browser as pc
import local_sim_harness
import verify_game_pages_runtime as V
import sim
ROOT=Path('/opt/workspaces/other-project'); OUTDIR=ROOT/'capture-evidence/local-verification/h5-dobet-e3'; OUTDIR.mkdir(parents=True,exist_ok=True)
MEMBER=local_sim_harness.base_url('member'); AGENT=local_sim_harness.base_url('agent')

def h5_login(page):
 page.goto(MEMBER+'/H5/Member/Login?Token=x&device=1',wait_until='domcontentloaded',timeout=10000)
 page.fill('input[name=account]','huiyuan1111'); page.fill('input[name=password]','x'); page.click('#btn_submit'); page.wait_for_timeout(1800)
 if page.locator('.notice .btn_close').count(): page.locator('.notice .btn_close').first.click(force=True); page.wait_for_timeout(150)
 page.locator('button.agree_btn').click(timeout=5000); page.wait_for_timeout(2300)

def frame(page):
 end=time.time()+8
 while time.time()<end:
  f=next((x for x in page.frames if x.name=='ifr_main'),None)
  if f:
   try:
    if f.evaluate('window.Global&&Global.GameId'):return f
   except Exception:pass
  page.wait_for_timeout(150)
 raise RuntimeError('no h5 frame')


def member_betdetails_h5():
    return sim.api_bet_details({'pageindex':1,'pagesize':30,'gameid':2001,'fail':0})

def monitor_main():
    groups=[["2012","2013"],["2032","2033"],["2052","2053"],["2072","2073"],["2092","2093"],
            ["2022","2023"],["2042","2043"],["2062","2063"],["2082","2083"],["2102","2103"],
            ["2002","2003","2014","2024","2034","2044","2054"]]
    mts=sorted({int(x) for group in groups for x in group})
    query={'GameId':2001,'statMoney':1,'MarketTypeIds':json.dumps([str(x) for x in mts]),'Link':'liangm'}
    return (sim.api_monitor_init(query,game_id=2001).get('Data') or {}).get('MainData') or {}

def click_h5_menu(f,page,label):
 for selector in ('.van-dialog__confirm:visible', '.layui-layer:visible .layui-layer-btn0', '.notice .btn_close:visible'):
  button=f.locator(selector).last
  if button.count():
   button.click(force=True,timeout=1500); page.wait_for_timeout(250)
 f.locator('.ico_menu:visible').first.click(timeout=5000)
 page.wait_for_timeout(300)
 page.locator('.van-popup li:visible').filter(has_text=label).first.click(timeout=5000)
 page.wait_for_timeout(900)

def st(rows,name,ok,**detail):
 d={'name':name,'passed':bool(ok)};d.update(detail);rows.append(d);print(('PASS' if ok else 'FAIL'),name,json.dumps(detail,ensure_ascii=False)[:300],flush=True)

def main():
 result={'passed':False,'steps':[],'boundary':'本地隔离仿真 H5 写链验收；不冒充真实站 H5 DoBet 成功取证'}
 before_balance=float((sim.api_member_info(2001).get('Data') or {}).get('Balance') or 0)
 before_main=monitor_main(); before_total,_=pc.monitor_row_total(before_main); before_total=before_total or 0
 errors=[]; responses=[]
 try:
  with sync_playwright() as p:
   br=p.chromium.launch(headless=True,args=['--no-sandbox']); ctx=br.new_context(viewport={'width':390,'height':844},is_mobile=True,has_touch=True); page=ctx.new_page()
   page.on('pageerror',lambda e:errors.append(str(e))); page.on('response',lambda r:responses.append(r))
   h5_login(page); f=frame(page)
   st(result['steps'],'h5_login_and_bet_ready',f.evaluate('location.hash')=='#/bet' and f.locator('.bet_group .item').count()>0,game=f.evaluate('window.Global&&Global.GameId'))
   # 真实点击第一个可用赔率（冠亚大），再从外层 H5 底栏点“投注”打开内层订单弹窗。
   item=f.locator('.bet_group .item').first; betno_text=item.locator('.betno').inner_text().strip(); odds=float(item.locator('.odds').inner_text().strip())
   item.click(timeout=5000)
   item.wait_for(state='attached',timeout=2000)
   page.wait_for_timeout(500)
   selected='selected' in (item.get_attribute('class') or '')
   st(result['steps'],'h5_odds_item_selected',selected,betno_text=betno_text,item_class=item.get_attribute('class'))
   page.locator('.footer:visible .item').filter(has_text='投注').first.click(timeout=5000); page.wait_for_timeout(1000)
   popup=f.locator('.popup-order:visible')
   popup_ok=popup.count()>0 and popup.first.locator('tbody input.input-text').count()>=1
   if not popup_ok:
    page.screenshot(path=str(OUTDIR/'order-popup-missing.png'),full_page=True)
   footer_text=' | '.join(page.locator('.footer:visible').all_inner_texts())
   st(result['steps'],'order_popup_opened',popup_ok,betno_text=betno_text,odds=odds,item_class=item.get_attribute('class'),footer_text=footer_text[:180],popup_count=popup.count())
   marker=len(responses)
   popup.first.locator('tbody input.input-text').first.fill('2',timeout=8000); page.wait_for_timeout(150)
   popup.first.locator('input.btn_confirm').first.click(timeout=5000); page.wait_for_timeout(2200)
   rr=next((r for r in reversed(responses[marker:]) if '/Bet/DoBet' in r.url),None)
   robj=None
   try:robj=rr.json() if rr else None
   except Exception:pass
   post=rr.request.post_data if rr else ''; header=(rr.request.headers.get('x-aspnet-model') if rr else '')
   params=urllib.parse.parse_qs(post or ''); payload=json.loads((params.get('betParams') or ['{}'])[0])
   items=payload.get('BetItems') or []
   ok=bool(rr and rr.status==200 and robj and robj.get('Status')==1 and header=='1' and len(items)==1 and items[0].get('BetNo')==200201 and float(items[0].get('BetMoney') or 0)==2 and payload.get('PeriodNo'))
   st(result['steps'],'h5_dobet_contract_success',ok,status=(robj or {}).get('Status'),header=header,payload_keys=sorted(payload.keys()),item_keys=sorted(items[0].keys()) if items else [],bet_items=len(items),post_prefix=post[:180])
   result['dobet_response']=robj
   marker=len(responses)
   click_h5_menu(f,page,'未结明细')
   settle_response=next((r for r in reversed(responses[marker:]) if '/Member/GetBetDateDetail' in r.url),None)
   settle_json=None
   try:settle_json=settle_response.json() if settle_response else None
   except Exception:pass
   unsettled=((settle_json or {}).get('Data') or {}).get('DataList') or []
   h5_bet_visible=any(int(x.get('BetNo') or 0)==200201 and float(x.get('BetMoney') or 0)==2.0 for x in unsettled)
   st(result['steps'],'h5_unsettle_route_data_visible',h5_bet_visible,http_status=settle_response.status if settle_response else None,row_count=len(unsettled),hash=f.evaluate('location.hash'))
   result['h5_unsettle_response']=settle_json
   page.screenshot(path=str(OUTDIR/'after-dobet.png'),full_page=True)
   br.close()
  after_balance=float((sim.api_member_info(2001).get('Data') or {}).get('Balance') or 0)
  st(result['steps'],'member_balance_decreased',before_balance-after_balance==2.0,before=before_balance,after=after_balance)
  detail=member_betdetails_h5(); drows=(detail.get('Data') or {}).get('BetDetails') or []
  hit=next((x for x in drows if int(x.get('BetNo') or 0)==200201 and float(x.get('BetMoney') or 0)==2.0),None)
  st(result['steps'],'member_pc_betdetails_visible',bool(hit),betid=(hit or {}).get('BetId'),period=(hit or {}).get('PeriodNo'),raw_count=len(drows))
  after_main=monitor_main(); after_total,arow=pc.monitor_row_total(after_main); after_total=after_total or 0
  st(result['steps'],'agent_monitor_money_increased',after_total-before_total==2.0,before=before_total,after=after_total)
  # 代理浏览器页面可见性
  with sync_playwright() as p:
   br=p.chromium.launch(headless=True,args=['--no-sandbox']); ap=br.new_context(viewport={'width':1400,'height':900}).new_page(); V.login(ap,AGENT); V.ensure_main_visible(ap,'agent')
   afr=pc.main_frame(ap)
   if afr:
    txt=afr.locator('body').inner_text(); dom=('冠亚大' in txt or '冠亚 大' in txt) and ('2' in txt)
    st(result['steps'],'agent_monitor_browser_visible',bool(dom),excerpt=txt[:100])
    ap.screenshot(path=str(OUTDIR/'agent-monitor.png'),full_page=True)
   else: st(result['steps'],'agent_monitor_browser_visible',False,error='no frame')
   br.close()
 except Exception as e:
  result['exception']=repr(e);print('EXCEPTION',repr(e),flush=True)
 result['errors']=errors
 result['passed']=all(x['passed'] for x in result['steps']) and not errors and not result.get('exception')
 (OUTDIR/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps({'passed':result['passed'],'steps':[(x['name'],x['passed']) for x in result['steps']],'errors':errors,'exception':result.get('exception')},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
