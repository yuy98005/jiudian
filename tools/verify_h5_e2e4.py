#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E2+E4：会员 H5 内层路由与玩法赔率浏览器验收（本地隔离仿真）。"""
import json, re, time, sys, os
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from playwright.sync_api import sync_playwright
import local_sim_harness  # noqa

ROOT=Path('/opt/workspaces/other-project'); OUT=ROOT/'capture-evidence/local-verification/h5-e2e4'
OUT.mkdir(parents=True,exist_ok=True)
BASE=local_sim_harness.base_url('member')
sys.path.insert(0,str(ROOT/'shared'))
import sim

GAMES=[2001,2002,2003,2102,2103,2202,2203,2300,2301]
GAMENAMES={int(k):v['GameName'] for k,v in sim.GAME_CONFIGS.items()}
TYPE_PREFIX={1:'2',2:'1',3:'4',4:'13'}
MENU=[('bet','玩法投注'),('info','个人资讯'),('doubledragons','两面长龙'),('unsettle','未结明细'),('settle','今日已结'),('weekstat','两周报表'),('result','开奖结果'),('quickselect','快选配置'),('waybet','方式投'),('rule','规则')]

def qjson(resp):
    try:return resp.json()
    except Exception:return None

def load_bp(gid):
    o=json.load(open(ROOT/('shared/game-blueprints/game%d_GetBetData.json'%gid)))
    return (o.get('Data') or o).get('OddsDatas') or (o.get('Data') or o).get('OddsData') or []

def seed_bets():
    rows=json.load(open(local_sim_harness.BETS_FILE))
    today=time.strftime('%Y-%m-%d'); compact=time.strftime('%Y%m%d')
    first={1:200201,2:100201,3:400201,4:1300104}
    for gid in GAMES:
        cfg=sim.game_config(gid); pno=sim.period_info(game_id=gid)['period_no']; bn=first[cfg['GameType']]
        for settled in (0,1):
            bid=int('88%03d%d'%(gid%1000,settled))
            rows.append({'BetId':bid,'GameId':gid,'GameName':cfg['GameName'],'EventName':cfg['GameName'],'Account':'huiyuan111','MemberId':4327489,
              'PeriodNo':pno,'HandicapName':str(pno)+'期','BetNo':bn,'BetNoFullName':sim.betno_name(bn),'BetNoName':sim.betno_name(bn),'Odds':2.0,
              'BetMoney':2.0,'TotalBetMoney':2.0,'BetTime':today+' 10:0%d:00'%settled,'BetStatus':1,'IsCancel':False,'FailReason':'','ChildItem':[],
              'SettleStatus':settled,'ResultStatus':'输' if settled else '未结算','MemberProfitMoney':-2.0 if settled else 0,'ResultMoney':0,
              'MemberWaterMoney':0.02 if settled else 0,'MemberNetProfitMoney':-1.98 if settled else 0,'MemberReturnWaterRate':0.865,'HandicapId':1})
    json.dump(rows,open(local_sim_harness.BETS_FILE,'w'),ensure_ascii=False)

def login(page):
    page.goto(BASE+'/H5/Member/Login?Token=x&device=1',wait_until='domcontentloaded',timeout=10000)
    page.fill('input[name=account]','huiyuan1111'); page.fill('input[name=password]','x'); page.click('#btn_submit'); page.wait_for_timeout(1800)
    if page.locator('.notice .btn_close').count(): page.locator('.notice .btn_close').first.click(force=True); page.wait_for_timeout(150)
    page.locator('button.agree_btn').click(timeout=5000); page.wait_for_timeout(2300)

def game_frame(page):
    end=time.time()+10
    while time.time()<end:
        f=next((x for x in page.frames if x.name=='ifr_main'),None)
        if f:
            try:
                if f.evaluate('window.Global&&Global.GameId'): return f
            except Exception: pass
        page.wait_for_timeout(150)
    raise RuntimeError('missing game iframe')

def switch_game(page,gid):
    f=game_frame(page); cur=f.evaluate('window.Global&&Global.GameId')
    if cur==gid: return f
    f.locator('.game_dropdown').click(timeout=5000); page.wait_for_timeout(350)
    page.locator('.van-picker-column__item').filter(has_text=GAMENAMES[gid]).first.click(timeout=4000); page.wait_for_timeout(100)
    page.locator('.van-picker__confirm:visible').first.click(timeout=4000)
    end=time.time()+10
    while time.time()<end:
        f=game_frame(page)
        try:
            if f.evaluate('window.Global&&Global.GameId')==gid and f.locator('.bet_group .item').count()>0: return f
        except Exception: pass
        page.wait_for_timeout(200)
    raise RuntimeError('switch game timeout %s'%gid)

def open_menu(f,page):
    f.locator('.ico_menu:visible').first.click(timeout=5000); page.wait_for_timeout(280)

def click_menu(f,page,label):
    open_menu(f,page)
    page.locator('.van-popup li:visible').filter(has_text=label).first.click(timeout=5000)
    page.wait_for_timeout(950)

def row_result(name,passed,**kw):
    d={'name':name,'passed':bool(passed)}; d.update(kw); return d

def validate_route(gid,route,label,f,page,responses):
    expected={
      'bet':['/Bet/GetBetData'], 'info':['/App/GetPersonalInfo'], 'doubledragons':['/Bet/GetBetData'],
      'unsettle':['/Member/GetBetDateDetail'], 'settle':['/Member/GetBetDateDetail'], 'weekstat':['/App/GetHistory'],
      'result':['/App/GetDrawResults'], 'quickselect':['/App/GetPersonalInfo'], 'waybet':['/WayBet/List'], 'rule':['/App/GetRules'],
    }
    marker=len(responses)
    click_menu(f,page,label)
    h=f.evaluate('location.hash'); txt=f.locator('body').inner_text()
    bad=('undefined' in txt.lower()) or ('{{' in txt) or len(txt.strip())<8
    ok=(h.startswith('#/'+route) or (route=='bet' and h in ('#/','#/bet'))) and not bad
    detail={'hash':h,'text_len':len(txt),'excerpt':txt[:120]}
    typ=sim.game_config(gid)['GameType']
    if route=='info': ok=ok and '账号' in txt and 'huiyuan111' in txt and '投注限制' in txt
    if route=='waybet': ok=ok and '添加方案' in txt
    if route=='quickselect': ok=ok and ('保存' in txt or '快选' in txt)
    if route=='weekstat': ok=ok and ('本周' in txt or '上周' in txt or '总计' in txt)
    if route=='doubledragons': ok=ok and ('期' in txt or '暂无' in txt)
    if route in ('unsettle','settle'): ok=ok and ('冠亚' in txt or '大' in txt or '小' in txt or '暂无数据' in txt)
    if route=='result': ok=ok and '期数' in txt and f.locator('.result tbody tr').count()>0
    if route=='rule':
        keys={1:('赛车','飞艇'),2:('时时彩',),3:('快乐',),4:('快三',)}; ok=ok and any(k in txt for k in keys[typ]) and len(txt)>500
    if route=='bet': ok=ok and f.locator('.bet_group .item').count()>0

    want=expected.get(route,[])
    rs=[r for r in responses[marker:] if any(x in r.url for x in want)]
    if not rs and route=='bet':
        prior=[r for r in responses[:marker] if any(x in r.url for x in want)]
        rs=prior[-1:] if prior else []
    api_ok=bool(rs) and rs[-1].status==200
    api_kind=''
    if rs:
        try:
            obj=rs[-1].json(); api_kind='json'
            if route in ('info','quickselect'):
                data=(obj.get('Data') or {}); api_ok=api_ok and obj.get('Status')==1 and 'Credit' in data and 'Balance' in data
            elif route=='waybet':
                api_ok=api_ok and obj.get('Status')==1 and isinstance((obj.get('Data') or {}).get('DataList',[]),list)
            elif route=='weekstat':
                api_ok=api_ok and obj.get('Status')==1 and isinstance((obj.get('Data') or {}).get('BetHistory'),list) and len((obj.get('Data') or {}).get('BetHistory') or [])>=14
            elif route in ('unsettle','settle'):
                api_ok=api_ok and obj.get('Status')==1 and isinstance((obj.get('Data') or {}).get('DataList'),list)
            elif route=='result':
                api_ok=api_ok and obj.get('Status')==1 and isinstance((obj.get('Data') or {}).get('Details'),list) and len((obj.get('Data') or {}).get('Details') or [])>0
            elif route in ('bet','doubledragons'):
                api_ok=api_ok and obj.get('Status')==1 and isinstance(obj.get('Data'),(dict,list))
        except Exception:
            api_kind='nonjson'
            if route=='rule':
                try: api_ok=api_ok and len(rs[-1].body())>500
                except Exception: pass
    detail['api']=[r.url.split('?')[0].split('/')[-2]+'/'+r.url.split('?')[0].split('/')[-1] for r in rs[-2:]]
    detail['api_status']=rs[-1].status if rs else None
    detail['api_kind']=api_kind
    return row_result(route,ok and api_ok,label=label,**detail)

def validate_playtypes(gid,f,page,responses):
    out=[]; bp=load_bp(gid); typ=sim.game_config(gid)['GameType']; prefix=TYPE_PREFIX[typ]
    items=f.locator('.bet .playtype .item')
    names=[x.strip() for x in items.all_inner_texts()]
    for i,name in enumerate(names):
        marker=len(responses)
        # Layout_1 左侧 playtype 列表在移动端隐藏；真实路径是点内层头部玩法下拉，
        # 再在外层 van-picker 中选择并确认。
        f.locator('.playtype_dropdown:visible').first.click(timeout=5000); page.wait_for_timeout(250)
        page.locator('.van-picker-column__item:visible').filter(has_text=name).first.click(timeout=4000); page.wait_for_timeout(80)
        page.locator('.van-picker__confirm:visible').first.click(timeout=4000); page.wait_for_timeout(1000)
        rs=[r for r in responses[marker:] if '/Bet/GetBetData' in r.url]
        if not rs and i == 0:
            prior=[r for r in responses[:marker] if '/Bet/GetBetData' in r.url]
            rs=prior[-1:] if prior else []
        robj=qjson(rs[-1]) if rs else None
        qs=parse_qs(urlparse(rs[-1].url).query) if rs else {}
        mt=[]
        try: mt=json.loads((qs.get('MarketTypeIds') or ['[]'])[0])
        except Exception: pass
        rows=((robj or {}).get('Data') or {}).get('OddsDatas') or []
        expected=[x for x in bp if int(x.get('MarketTypeId') or 0) in mt]
        dom_count=f.locator('.bet_group .item').count()
        leak=[x for x in rows if not str(x.get('BetNo','')).startswith(prefix)]
        mismatch=[]
        if len(rows)==len(expected):
            for a,b in zip(rows,expected):
                if int(a.get('BetNo') or 0)!=int(b.get('BetNo') or 0) or abs(float(a.get('Odds') or 0)-float(b.get('Odds') or 0))>0.0001: mismatch.append([a.get('BetNo'),b.get('BetNo')])
        expected_dom=len(rows)+20 if name=='连码' else len(rows)
        ok=bool(rs) and len(rows)>0 and len(rows)==len(expected) and dom_count==expected_dom and not leak and not mismatch
        out.append(row_result('playtype:'+name,ok,market_type_ids=mt,api_rows=len(rows),blueprint_rows=len(expected),dom_rows=dom_count,expected_dom=expected_dom,leak=len(leak),mismatch=mismatch[:3]))
    return out

def main():
    seed_bets()
    res={'passed':False,'games':{},'errors':[],'notes':['E2 菜单主路由+E4 玩法赔率；WeekStatDate/Detail/waybetmodel 另列点击钻取检查']}
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
        page=browser.new_context(viewport={'width':390,'height':844},is_mobile=True,has_touch=True).new_page()
        responses=[]; page.on('response',lambda r: responses.append(r))
        page.on('pageerror',lambda e: res['errors'].append(str(e)))
        login(page)
        for gid in GAMES:
            gres={'routes':[],'playtypes':[],'drilldowns':[]}
            try:
                f=switch_game(page,gid)
                gres['game']=row_result('switch_game',f.evaluate('window.Global&&Global.GameId')==gid,hash=f.evaluate('location.hash'))
                gres['playtypes']=validate_playtypes(gid,f,page,responses)
                typ=sim.game_config(gid)['GameType']
                for route,label in MENU:
                    if typ==4 and route in ('quickselect','doubledragons'): continue
                    try: gres['routes'].append(validate_route(gid,route,label,f,page,responses))
                    except Exception as e: gres['routes'].append(row_result(route,False,error=repr(e)))
                # 钻取：waybetmodel 添加方案；新表单无服务端详情请求，但必须渲染方式投表单。
                try:
                    click_menu(f,page,'方式投'); f.locator('.waybet .hd span').first.click(timeout=4000); page.wait_for_timeout(800)
                    h=f.evaluate('location.hash'); txt=f.locator('body').inner_text()
                    ok=h.startswith('#/waybetmodel/') and len(txt)>20 and 'undefined' not in txt.lower()
                    gres['drilldowns'].append(row_result('waybetmodel_add',ok,hash=h,excerpt=txt[:100]))
                except Exception as e: gres['drilldowns'].append(row_result('waybetmodel_add',False,error=repr(e)))
                # 钻取：weekstat -> date -> detail；同时核对真实业务 API。
                try:
                    click_menu(f,page,'两周报表')
                    marker=len(responses)
                    f.locator('.weekstat .bdd .van-row').first.click(timeout=3500); page.wait_for_timeout(900)
                    h1=f.evaluate('location.hash'); txt1=f.locator('body').inner_text()
                    rs1=[r for r in responses[marker:] if '/Member/GetBetDateSummary' in r.url]
                    ok1=h1.startswith('#/WeekStatDate') and bool(rs1) and rs1[-1].status==200 and len(txt1)>10
                    gres['drilldowns'].append(row_result('WeekStatDate',ok1,hash=h1,api_status=rs1[-1].status if rs1 else None,excerpt=txt1[:100]))
                    if h1.startswith('#/WeekStatDate'):
                        marker=len(responses)
                        f.locator('[data-gameid]').first.click(timeout=3500); page.wait_for_timeout(900)
                        h2=f.evaluate('location.hash'); txt2=f.locator('body').inner_text()
                        rs2=[r for r in responses[marker:] if '/Member/GetBetDateDetail' in r.url]
                        ok2=h2.startswith('#/WeekStatDetail') and bool(rs2) and rs2[-1].status==200 and len(txt2)>10
                        gres['drilldowns'].append(row_result('WeekStatDetail',ok2,hash=h2,api_status=rs2[-1].status if rs2 else None,excerpt=txt2[:100]))
                except Exception as e: gres['drilldowns'].append(row_result('weekstat_drilldown',False,error=repr(e)))
                # 通配符兜底无法通过菜单点击触发，直接输入非法 hash 是该项的合法验收方式。
                try:
                    f.evaluate("() => { location.hash = '/__h5_no_such_route__' }")
                    page.wait_for_timeout(700)
                    h=f.evaluate('location.hash'); txt=f.locator('body').inner_text()
                    gres['drilldowns'].append(row_result('wildcard_redirect_bet',h in ('#/','#/bet') and f.locator('.bet_group .item').count()>0,hash=h,note='通配符兜底只能直接输入非法hash验收'))
                except Exception as e: gres['drilldowns'].append(row_result('wildcard_redirect_bet',False,error=repr(e)))
                try:
                    click_menu(f,page,'玩法投注')
                except Exception:
                    pass
                try: page.screenshot(path=str(OUT/('game%d-routes.png'%gid)),full_page=True)
                except Exception: pass
            except Exception as e:
                gres['fatal']=repr(e)
            res['games'][str(gid)]=gres
        browser.close()
    allrows=[]
    for g in res['games'].values():
        allrows += ([g.get('game')] if g.get('game') else []) + g.get('routes',[]) + g.get('playtypes',[]) + g.get('drilldowns',[])
    res['summary']={'total':len(allrows),'passed':sum(1 for x in allrows if x and x.get('passed')),'failed':sum(1 for x in allrows if x and not x.get('passed')),'pageerrors':len(res['errors'])}
    res['passed']=res['summary']['failed']==0 and not res['errors']
    (OUT/'result.json').write_text(json.dumps(res,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'passed':res['passed'],'summary':res['summary'],'failed_cases':[x['name'] for g in res['games'].values() for x in (g.get('routes',[])+g.get('playtypes',[])+g.get('drilldowns',[])) if not x.get('passed')][:40]},ensure_ascii=False,indent=2))
if __name__=='__main__': main()
