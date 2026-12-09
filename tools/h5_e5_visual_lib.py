#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E5 H5 视觉取证共用导航：真实/本地都按用户可见控件点击。"""
import json, re, time
from pathlib import Path

GAME_IDS=[2001,2002,2003,2102,2103,2202,2203,2300,2301]
GAME_NAMES={
 2001:'英国赛车',2002:'英国极速赛车',2003:'英国飞艇',
 2102:'英国时时彩',2103:'英国极速时时彩',
 2202:'英国快乐彩',2203:'英国极速快乐彩',
 2300:'英国快三',2301:'英国极速快三',
}
GAME_TYPES={2001:1,2002:1,2003:1,2102:2,2103:2,2202:3,2203:3,2300:4,2301:4}
MENU=[
 ('bet','玩法投注'),('info','个人资讯'),('doubledragons','两面长龙'),('unsettle','未结明细'),
 ('settle','今日已结'),('weekstat','两周报表'),('result','开奖结果'),('quickselect','快选配置'),
 ('waybet','方式投'),('rule','规则'),
]

def safe(s):
    return re.sub(r'[^A-Za-z0-9_.-]+','_',str(s))[:100] or 'x'

def game_frame(page, timeout=10):
    end=time.time()+timeout
    while time.time()<end:
        f=next((x for x in page.frames if x.name=='ifr_main'),None)
        if f:
            try:
                if f.evaluate('window.Global&&Global.GameId'):
                    return f
            except Exception:
                pass
        page.wait_for_timeout(160)
    raise RuntimeError('missing h5 game iframe')

def dismiss_dialogs(page, fr=None):
    # 参数错误/网络提示不属于版式本身；真实点击关闭弹窗，同时保留 route_state 中的 hash/text 证据。
    for scope in ([page, fr] if fr else [page]):
        if scope is None:
            continue
        try:
            loc=scope.locator('.van-dialog:visible .van-dialog__confirm, .van-dialog:visible .van-dialog__cancel')
            if loc.count():
                loc.first.click(timeout=800)
                page.wait_for_timeout(250)
        except Exception:
            pass

def switch_game(page,gid):
    f=game_frame(page)
    try:
        if int(f.evaluate('window.Global&&Global.GameId') or 0)==gid:
            return f
    except Exception:
        pass
    f.locator('.game_dropdown:visible').first.click(timeout=6000)
    page.wait_for_timeout(350)
    page.locator('.van-picker-column__item:visible').filter(has_text=GAME_NAMES[gid]).first.click(timeout=5000)
    page.wait_for_timeout(100)
    page.locator('.van-picker__confirm:visible').first.click(timeout=5000)
    end=time.time()+11
    while time.time()<end:
        f=game_frame(page,timeout=1)
        try:
            if int(f.evaluate('window.Global&&Global.GameId') or 0)==gid and f.locator('.bet_group .item').count()>0:
                page.wait_for_timeout(350)
                return f
        except Exception:
            pass
        page.wait_for_timeout(180)
    raise RuntimeError('switch game timeout %s'%gid)

def open_menu(f,page):
    f.locator('.ico_menu:visible').first.click(timeout=6000)
    page.wait_for_timeout(300)

def click_menu(f,page,label,wait=1050):
    open_menu(f,page)
    page.locator('.van-popup li:visible').filter(has_text=label).first.click(timeout=5000)
    page.wait_for_timeout(wait)

def prepare_shot(page,f):
    dismiss_dialogs(page,f)
    try: page.evaluate('window.scrollTo(0,0)')
    except Exception: pass
    try: f.evaluate('window.scrollTo(0,0)')
    except Exception: pass
    page.wait_for_timeout(350)

def viewport_shot(page, fp):
    page.screenshot(path=str(fp), full_page=False)

def route_state(f):
    try:
        return f.evaluate('''() => ({
          hash: location.hash,
          game_id: window.Global && Global.GameId,
          game_type: window.Global && Global.GameType,
          text_len: document.body ? document.body.innerText.length : 0,
          undefined_visible: document.body ? document.body.innerText.toLowerCase().includes('undefined') : true
        })''')
    except Exception as e:
        return {'error':repr(e)}

def click_weekstat_nonzero_row(f,page):
    """真实点击两周报表日期行。真实/本地报表都列出两周全部日期（含无注单日期），
    因此必须先读行文本挑选注数>0 的日期，再点击；全部为零时回退第一行并如实记录。"""
    rows=f.locator('.weekstat .bdd .van-row')
    count=rows.count()
    if count<=0:
        raise RuntimeError('weekstat rows empty')
    before=f.evaluate('location.hash')
    scored=[]
    for idx in range(min(count,20)):
        try:
            txt=rows.nth(idx).inner_text(timeout=1500) or ''
        except Exception:
            continue
        if not re.search(r'\d{4}-\d{2}-\d{2}',txt):
            continue  # 跳过总计等非日期行
        body=re.sub(r'\d{4}-\d{2}-\d{2}','',txt)
        nums=re.findall(r'-?\d+(?:\.\d+)?',body)
        betcount=abs(float(nums[0])) if nums else 0.0
        scored.append((betcount,idx))
    if not scored:
        raise RuntimeError('weekstat date rows not parseable')
    # 注数非零行优先；同为零时保持原有顺序。
    scored.sort(key=lambda t:(-t[0],t[1]))
    for _bc,idx in scored:
        try:
            rows.nth(idx).click(timeout=2500)
            page.wait_for_timeout(850)
            h=f.evaluate('location.hash')
            if h.startswith('#/WeekStatDate') and h!=before:
                return
        except Exception:
            pass
    raise RuntimeError('no weekstat row navigated to WeekStatDate')

def capture_game_routes(page,gid,shoot,log,before_wildcard=None):
    """遍历一个游戏的全部业务路由；shoot(name) 在状态稳定后截 viewport。"""
    out=[]
    typ=GAME_TYPES[gid]
    f=switch_game(page,gid)
    def record(name,ok,**kw):
        row={'game_id':gid,'name':name,'passed':bool(ok)}; row.update(kw); out.append(row); log('route_result',**row)
    for route,label in MENU:
        if typ==4 and route in ('quickselect','doubledragons'):
            continue
        try:
            click_menu(f,page,label)
            prepare_shot(page,f)
            st=route_state(f)
            expected='#/'+route
            ok=st.get('hash','').startswith(expected) or (route=='bet' and st.get('hash') in ('#/','#/bet'))
            ok=ok and not st.get('undefined_visible') and int(st.get('game_id') or 0)==gid
            fp=shoot('game%d-%s'%(gid,route))
            record(route,ok,shot=fp,state=st,click_path='内层菜单→'+label)
        except Exception as e:
            record(route,False,error=repr(e),click_path='内层菜单→'+label)
    # waybetmodel：方式投页真实点击“添加方案”。
    try:
        click_menu(f,page,'方式投')
        f.locator('.waybet .hd span').first.click(timeout=4500)
        page.wait_for_timeout(1000)
        prepare_shot(page,f)
        st=route_state(f); ok=st.get('hash','').startswith('#/waybetmodel/') and not st.get('undefined_visible')
        fp=shoot('game%d-waybetmodel'%gid)
        record('waybetmodel',ok,shot=fp,state=st,click_path='方式投→添加方案')
    except Exception as e:
        record('waybetmodel',False,error=repr(e),click_path='方式投→添加方案')
    # WeekStatDate/Detail：优先点击有注单的历史日期行，再点彩种汇总行。
    try:
        click_menu(f,page,'两周报表')
        click_weekstat_nonzero_row(f,page)
        prepare_shot(page,f)
        st=route_state(f); ok=st.get('hash','').startswith('#/WeekStatDate') and not st.get('undefined_visible')
        fp=shoot('game%d-WeekStatDate'%gid)
        record('WeekStatDate',ok,shot=fp,state=st,click_path='两周报表→有注单日期行')
        if ok:
            f.locator('[data-gameid]').first.click(timeout=4500)
            page.wait_for_timeout(1000)
            prepare_shot(page,f)
            st=route_state(f); ok2=st.get('hash','').startswith('#/WeekStatDetail') and not st.get('undefined_visible')
            fp=shoot('game%d-WeekStatDetail'%gid)
            record('WeekStatDetail',ok2,shot=fp,state=st,click_path='WeekStatDate→彩种汇总行')
        else:
            record('WeekStatDetail',False,error='WeekStatDate not reached',click_path='WeekStatDate→彩种汇总行')
    except Exception as e:
        record('WeekStatDetail',False,error=repr(e),click_path='WeekStatDate→彩种汇总行')
    # 通配符兜底：直接输入非法 hash 是唯一触发方式；验收的是重定向后的 bet 画面。
    if before_wildcard:
        try:
            before_wildcard(gid)
        except Exception:
            pass
    try:
        f.evaluate("() => { location.hash='/__visual_no_such_route__' }")
        page.wait_for_timeout(900)
        prepare_shot(page,f)
        st=route_state(f); ok=st.get('hash') in ('#/','#/bet')
        fp=shoot('game%d-wildcard-bet'%gid)
        record('wildcard_bet_fallback',ok,shot=fp,state=st,click_path='非法hash→通配符重定向')
    except Exception as e:
        record('wildcard_bet_fallback',False,error=repr(e),click_path='非法hash→通配符重定向')
    # 回 bet，确保下一游戏的下拉入口可见。
    try:
        click_menu(f,page,'玩法投注')
    except Exception:
        pass
    return out
