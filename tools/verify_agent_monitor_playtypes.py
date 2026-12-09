#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""代理 2001 即时注单纵向切片验证：真实点击玩法标签，校验 DOM MarketType 归属、
期号一致性、详情弹窗、实时滚单弹窗、刷新链路。证据落 capture-evidence/local-verification/agent-monitor-2001/。

玩法归属集合照抄真实前端 type1 app.js 的 G.marketTypeId 定义，不自行发明。
"""
import json, re, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

import local_sim_harness  # noqa: F401
ROOT = Path('/opt/workspaces/other-project')
OUTDIR = ROOT / 'capture-evidence/local-verification/agent-monitor-2001'
OUTDIR.mkdir(parents=True, exist_ok=True)
BASE = local_sim_harness.base_url('agent')

# 真实前端 G.marketTypeId（type1 赛车），拍平成 MarketTypeId 集合。
def flat(groups):
    out = set()
    for g in groups:
        for x in g:
            out.add(int(x))
    return out

MT = {
    'guanyh': flat([["2001"], ["2002", "2003"]]),
    'liangm': flat([["2012","2013"],["2032","2033"],["2052","2053"],["2072","2073"],["2092","2093"],
                    ["2022","2023"],["2042","2043"],["2062","2063"],["2082","2083"],["2102","2103"],
                    ["2002","2003","2014","2024","2034","2044","2054"]]),
    '1to5': flat([["2012","2013","2014","2011"],["2042","2043","2044","2041"],["2022","2023","2024","2021"],
                  ["2052","2053","2054","2051"],["2032","2033","2034","2031"]]),
    '6to10': flat([["2062","2063","2061"],["2092","2093","2091"],["2072","2073","2071"],
                   ["2102","2103","2101"],["2082","2083","2081"]]),
}
TABS = [
    {'key': 'guanyh', 'name': '冠亚和', 'nav_index': 0},
    {'key': 'liangm', 'name': '两面盘', 'nav_index': 1},
    {'key': '1to5', 'name': '1-5', 'nav_index': 2},
    {'key': '6to10', 'name': '6-10', 'nav_index': 3},
]


def login(page):
    page.goto(BASE + '/')
    page.fill('input[name=SafeCode]', 'x')
    page.eval_on_selector('form[action="/App/TestSpeed"]','f=>f.removeAttribute("target")');page.click('input[type=submit]')
    page.wait_for_timeout(500)
    if page.locator('.fn-line-type[name="0"]').count():
        page.click('.fn-line-type[name="0"]'); page.wait_for_timeout(250)
    if page.locator('.fn-device-type[name="0"]').count():
        page.click('.fn-device-type[name="0"]'); page.wait_for_timeout(300)
    page.locator('a.url').first.click(); page.wait_for_timeout(700)
    page.fill('input[name=account]', 'zzkk688888'); page.fill('input[name=password]', 'x')
    page.click('#btn_submit'); page.wait_for_timeout(2800)
    if page.locator('.fn-agree').count():
        page.locator('.fn-agree').first.click(force=True); page.wait_for_timeout(2000)
    for _ in range(4):
        if not page.locator('.layui-layer:visible').count():
            break
        page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True)
        page.wait_for_timeout(300)


def frame(page):
    return next((f for f in page.frames if f.name == 'ifr_main'), None)


def ensure_2001_monitor(page):
    """按真实用户路径：点顶部“即时注单”菜单，确认进入 2001 monitor。"""
    try:
        page.locator('text=即时注单').first.click(timeout=2000)
        page.wait_for_timeout(1800)
    except Exception:
        pass
    fr = frame(page)
    if not fr:
        raise RuntimeError('ifr_main missing')
    return fr


def rows_info(fr):
    return fr.evaluate("""()=>{
      const rows=[...document.querySelectorAll('tr[name=betno]')];
      return {
        count: rows.length,
        markettypes: [...new Set(rows.map(r=>r.getAttribute('marketType')))].map(Number).sort((a,b)=>a-b),
        betnos: rows.slice(0,400).map(r=>r.id),
        period: (document.getElementById('PeriodId')||{}).innerText || '',
        nav_on: [...document.querySelectorAll('.subnav a.item')].map((a,i)=>({i,on:a.classList.contains('on'),text:(a.innerText||'').trim().split('\\n')[0],sum:(a.querySelector('.summoney')||{}).innerText||''})),
        body_len: document.body?document.body.innerText.length:0,
        template_error: document.body?document.body.innerText.includes('Template Error'):false,
      }
    }""")


def seed_current_period_bets():
    """种入当前期演示注单（共享业务状态），验证 monitor 汇总/详情联动；结束后由调用方恢复。"""
    sys.path.insert(0, str(ROOT / 'shared'))
    import sim
    info = sim.period_info(game_id=2001)
    period = str(info['period_no'])
    backup = open(sim.BETS_FILE, 'rb').read()
    bets = sim._bets()
    seeds = [
        {'BetId': 910001, 'GameId': 2001, 'GameName': '英国赛车', 'EventName': '英国赛车',
         'HandicapName': period + '期', 'PeriodNo': period, 'BetNo': '200103',
         'BetNoFullName': '冠亚和 3', 'BetNoName': '冠亚和 3', 'Odds': 42.5275,
         'BetMoney': 6.0, 'BetTime': time.strftime('%Y-%m-%d %H:%M:%S'), 'BetStatus': 1,
         'IsCancel': False, 'IsPrint': False, 'FailReason': '', 'ChildItem': [],
         'ResultMoney': 0.0, 'Account': 'huiyuan111', 'SettleStatus': 0, 'ResultStatus': '未结算',
         'MemberProfitMoney': 0.0},
        {'BetId': 910002, 'GameId': 2001, 'GameName': '英国赛车', 'EventName': '英国赛车',
         'HandicapName': period + '期', 'PeriodNo': period, 'BetNo': '201201',
         'BetNoFullName': '冠军 大', 'BetNoName': '冠军 大', 'Odds': 1.9827,
         'BetMoney': 12.0, 'BetTime': time.strftime('%Y-%m-%d %H:%M:%S'), 'BetStatus': 1,
         'IsCancel': False, 'IsPrint': False, 'FailReason': '', 'ChildItem': [],
         'ResultMoney': 0.0, 'Account': 'huiyuan111', 'SettleStatus': 0, 'ResultStatus': '未结算',
         'MemberProfitMoney': 0.0},
    ]
    bets.extend(seeds)
    sim._save_json(sim.BETS_FILE, bets)
    return backup, period


def restore_bets(backup):
    sys.path.insert(0, str(ROOT / 'shared'))
    import sim
    with open(sim.BETS_FILE, 'wb') as f:
        f.write(backup)


def main():
    api_calls = []
    result = {'tabs': [], 'errors': []}
    bets_backup, seed_period = seed_current_period_bets()
    result['seed_period'] = seed_period
    try:
      with sync_playwright() as p:
        b = p.chromium.launch(headless=True, args=['--no-sandbox'])
        ctx = b.new_context(viewport={'width': 1650, 'height': 950})
        page = ctx.new_page()
        page.on('pageerror', lambda e: result['errors'].append(str(e)))

        def on_response(r):
            if '/Monitor/' in r.url:
                api_calls.append({'url': r.url, 'status': r.status})
        page.on('response', on_response)

        login(page)
        fr = ensure_2001_monitor(page)
        result['entry_url'] = fr.url
        result['entry_hash'] = fr.evaluate('location.hash')

        period_by_tab = {}
        for tab in TABS:
            api_calls.clear()
            fr = frame(page)
            # 真实点击 subnav 第 N 个玩法标签
            navs = fr.locator('.subnav a.item')
            if navs.count() <= tab['nav_index']:
                result['tabs'].append({'tab': tab['key'], 'passed': False, 'error': 'subnav item missing', 'nav_count': navs.count()})
                continue
            navs.nth(tab['nav_index']).click()
            page.wait_for_timeout(1600)
            fr = frame(page)
            info = rows_info(fr)
            expected = MT[tab['key']]
            actual = set(info['markettypes'])
            foreign = sorted(actual - expected)
            missing = sorted(expected - actual)
            # 种子注单联动：校验对应行注额非 0（冠亚和3=6 在 guanyh；冠军大=12 在 liangm/1to5）。
            stake_check = fr.evaluate("""(want)=>{
              const out={};
              for(const [bn,money] of Object.entries(want)){
                const tr=document.querySelector('tr[name=betno][id="'+bn+'"]');
                if(!tr){out[bn]='row_missing';continue}
                const cell=tr.querySelector('.TotalMoney');
                out[bn]=cell?cell.innerText.trim():'cell_missing';
              }
              return out;
            }""", {'200103': '6', '201201': '12'})
            stake_expect = {}
            if tab['key'] == 'guanyh':
                stake_expect = {'200103': '6'}
            elif tab['key'] in ('liangm', '1to5'):
                stake_expect = {'201201': '12'}
            stake_ok = True
            stake_detail = {}
            for bn, money in stake_expect.items():
                got = (stake_check.get(bn) or '').replace(',', '')
                stake_detail[bn] = got
                if not got.startswith(money):
                    stake_ok = False
            entry = {
                'tab': tab['key'], 'name': tab['name'],
                'hash': fr.evaluate('location.hash'),
                'row_count': info['count'],
                'markettypes': info['markettypes'],
                'foreign_markettypes': foreign,
                'missing_markettypes': missing,
                'period': info['period'],
                'nav_on': info['nav_on'],
                'template_error': info['template_error'],
                'api_calls': list(api_calls),
                'stake_check': stake_detail,
                'stake_ok': stake_ok,
            }
            period_by_tab[tab['key']] = info['period']
            ok = (not foreign) and info['count'] > 0 and not info['template_error'] \
                and any(x['on'] and x['i'] == tab['nav_index'] for x in info['nav_on']) and stake_ok
            # missing 只告警不硬失败：部分 MarketType 可能真实无行（由赔率蓝图决定），记录待人工对真实站核实。
            entry['passed'] = bool(ok)
            entry['warn_missing'] = bool(missing)
            shot = OUTDIR / ('tab-%s.png' % tab['key'])
            try:
                fr.screenshot(path=str(shot))
                entry['screenshot'] = str(shot)
            except Exception as e:
                entry['screenshot_error'] = str(e)
            result['tabs'].append(entry)

        # 期号一致性：四个玩法必须同一期号
        periods = set(period_by_tab.values())
        result['period_consistent'] = len(periods) == 1 and '' not in periods
        result['periods'] = period_by_tab

        # 详情弹窗：回到冠亚和，点“冠亚和 3”行的注额链接（该行有种子注单）。
        # 校验：GetBetList 带正确 betNo、弹窗行全部是冠亚和 3、种子注单在其中。
        detail = {'passed': False}
        try:
            fr = frame(page)
            fr.locator('.subnav a.item').first.click()
            page.wait_for_timeout(1500)
            fr = frame(page)
            api_calls.clear()
            row = fr.locator('tr[id="200103"]')
            link = row.locator('.fn-view-detail').first if row.count() else fr.locator('tr').locator('x-never').first
            if row.count() and link.count():
                link.click(force=True)
                page.wait_for_timeout(1800)
                fr = frame(page)
                dlg = fr.evaluate("""()=>{
                  const d=document.querySelector('#dialog_betlist, .dialog-betlist, [name=module][id=betdetail]');
                  const vis=d?getComputedStyle(d).display!=='none':false;
                  return {found:!!d,visible:vis,text:d?(d.innerText||'').slice(0,600):''}
                }""")
                betlist_calls = [x for x in api_calls if 'GetBetList' in x['url']]
                correct_param = any('betNo=200103' in x['url'] for x in betlist_calls)
                only_seed_play = '冠亚和 3' in dlg['text'] and '第三名' not in dlg['text'] and '冠军' not in dlg['text']
                detail = {
                    'passed': bool(betlist_calls) and dlg['found'] and correct_param and only_seed_play,
                    'dialog': dlg,
                    'betlist_calls': betlist_calls,
                    'correct_betno_param': correct_param,
                    'only_seed_play_rows': only_seed_play,
                }
                try:
                    fr.screenshot(path=str(OUTDIR / 'detail-dialog.png'))
                except Exception:
                    pass
                # 关闭弹窗，避免遮罩拦截后续刷新点击。
                fr.evaluate("()=>{document.querySelectorAll('.layui-layer .layui-layer-close, #dialog_betlist .layui-layer-close').forEach(x=>x.click())}")
                fr.evaluate("()=>{if(window.doc)doc.triggerHandler('close_dialog_odds')}")
                page.wait_for_timeout(400)
            else:
                detail['error'] = 'no .fn-view-detail link on row 200103'
        except Exception as e:
            detail['error'] = str(e)
        result['detail_dialog'] = detail

        # 实时滚单/快速调赔：真实证据为一级代理 Level=2、IsUseQuickOdds=false，
        # 模板 {{if Level==1}} 与 IsUseQuickOdds 条件下两个按钮都必须不渲染。
        # 按钮缺失是忠实权限行为，不是缺陷；若渲染出来反而是越权 bug。
        betlist_pop = {'passed': False}
        try:
            fr = frame(page)
            n_betlist = fr.locator('.fn-betlist').count()
            n_tiaopei = fr.locator('.fn-tiaopeilist').count()
            betlist_pop = {
                'passed': n_betlist == 0 and n_tiaopei == 0,
                'classification': 'permission_boundary' if (n_betlist == 0 and n_tiaopei == 0) else 'permission_leak',
                'fn_betlist_count': n_betlist,
                'fn_tiaopeilist_count': n_tiaopei,
                'note': '一级代理 Level=2：实时滚单(Level==1)与快速调赔(IsUseQuickOdds)入口应隐藏',
            }
        except Exception as e:
            betlist_pop['error'] = str(e)
        result['realtime_betlist'] = betlist_pop

        # 刷新按钮：必须触发 GetPageRefresh
        refresh = {'passed': False}
        try:
            fr = frame(page)
            api_calls.clear()
            fr.locator('.fn-refresh').first.click(force=True)
            page.wait_for_timeout(1500)
            refresh_calls = [x for x in api_calls if 'GetPageRefresh' in x['url'] or 'GetPageInit' in x['url']]
            refresh = {'passed': bool(refresh_calls), 'calls': refresh_calls}
        except Exception as e:
            refresh['error'] = str(e)
        result['refresh_flow'] = refresh

        b.close()
    finally:
      restore_bets(bets_backup)

    tab_pass = all(t.get('passed') for t in result['tabs']) and len(result['tabs']) == 4
    result['summary'] = {
        'tabs_passed': tab_pass,
        'period_consistent': result['period_consistent'],
        'detail_dialog': detail.get('passed'),
        'realtime_betlist': betlist_pop.get('passed'),
        'refresh_flow': refresh.get('passed'),
        'no_pageerrors': not result['errors'],
    }
    result['passed'] = all(result['summary'].values())
    (OUTDIR / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'passed': result['passed'], 'summary': result['summary'],
                      'tabs': [{k: t.get(k) for k in ('tab', 'passed', 'row_count', 'foreign_markettypes', 'missing_markettypes', 'hash')} for t in result['tabs']],
                      'errors': result['errors'][:5],
                      'detail': detail.get('passed'), 'betlist': betlist_pop.get('passed'), 'refresh': refresh.get('passed')}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
