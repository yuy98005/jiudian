#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""代理任意游戏即时注单纵向切片验证器。

复制 2001 标杆方法论到其余游戏：真实 shell 点击游戏与玩法标签，校验
DOM 行数、marketType 归属、betnoMapping 串行、种子注单上屏、详情 betNo 过滤、
刷新链路、期号一致性和一级代理权限边界。证据落：
capture-evidence/local-verification/agent-monitor-<gameId>/
"""
import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

import local_sim_harness  # noqa: F401
ROOT = Path('/opt/workspaces/other-project')
BASE = local_sim_harness.base_url('agent')

TYPE_TABS = {
    1: [
        {'key': 'guanyh', 'name': '冠亚和', 'nav_index': 0, 'expected_rows': 21, 'stake_expect': {'200103': '6'}},
        {'key': 'liangm', 'name': '两面盘', 'nav_index': 1, 'expected_rows': 54, 'stake_expect': {'201201': '12'}},
        {'key': '1to5', 'name': '1-5', 'nav_index': 2, 'expected_rows': 80, 'stake_expect': {'201201': '12'}},
        {'key': '6to10', 'name': '6-10', 'nav_index': 3, 'expected_rows': 70, 'stake_expect': {}},
    ],
    2: [
        {'key': 'zhengh', 'name': '整合', 'nav_index': 0, 'expected_rows': 92,
         'stake_expect': {'100201': '6', '101201': '12'}},
    ],
    3: [
        {'key': 'zhengm', 'name': '正码', 'nav_index': 0, 'expected_rows': 26, 'stake_expect': {'420101': '6'}},
        {'key': 'liangm', 'name': '两面盘', 'nav_index': 1, 'expected_rows': 78, 'stake_expect': {'401201': '12'}},
        {'key': 'first', 'name': '第一球', 'nav_index': 2, 'expected_rows': 37, 'stake_expect': {'401201': '12'}},
        {'key': 'second', 'name': '第二球', 'nav_index': 3, 'expected_rows': 37, 'stake_expect': {}},
        {'key': 'third', 'name': '第三球', 'nav_index': 4, 'expected_rows': 37, 'stake_expect': {}},
        {'key': 'fourth', 'name': '第四球', 'nav_index': 5, 'expected_rows': 37, 'stake_expect': {}},
        {'key': 'fifth', 'name': '第五球', 'nav_index': 6, 'expected_rows': 35, 'stake_expect': {}},
        {'key': 'sixth', 'name': '第六球', 'nav_index': 7, 'expected_rows': 35, 'stake_expect': {}},
        {'key': 'seventh', 'name': '第七球', 'nav_index': 8, 'expected_rows': 35, 'stake_expect': {}},
        {'key': 'eighth', 'name': '第八球', 'nav_index': 9, 'expected_rows': 35, 'stake_expect': {}},
        {'key': 'other', 'name': '其他', 'nav_index': 10, 'expected_rows': 6, 'stake_expect': {'431000': '9'}},
    ],
    4: [
        {'key': 'zhengh', 'name': '整合', 'nav_index': 0, 'expected_rows': 52,
         'stake_expect': {'1300104': '6', '1300201': '12'}},
    ],
}

GAME_TYPES = {2001: 1, 2002: 1, 2003: 1, 2102: 2, 2103: 2, 2202: 3, 2203: 3, 2300: 4, 2301: 4}

SEED_SPECS = {
    1: [
        {'BetNo': 200103, 'BetNoFullName': '冠亚和 3', 'BetMoney': 6.0, 'Odds': 42.5275},
        {'BetNo': 201201, 'BetNoFullName': '冠军 大', 'BetMoney': 12.0, 'Odds': 1.9827},
    ],
    2: [
        {'BetNo': 100201, 'BetNoFullName': '总和 大', 'BetMoney': 6.0, 'Odds': 1.9827},
        {'BetNo': 101201, 'BetNoFullName': '第一球 大', 'BetMoney': 12.0, 'Odds': 1.9827},
    ],
    3: [
        {'BetNo': 420101, 'BetNoFullName': '正码 1', 'BetMoney': 6.0, 'Odds': 2.378},
        {'BetNo': 401201, 'BetNoFullName': '第一球 大', 'BetMoney': 12.0, 'Odds': 1.9826},
        {'BetNo': 431000, 'BetNoFullName': '任选二', 'BetMoney': 9.0, 'Odds': 6.6},
    ],
    4: [
        {'BetNo': 1300104, 'BetNoFullName': '点数 4点', 'BetMoney': 6.0, 'Odds': 6.92},
        {'BetNo': 1300201, 'BetNoFullName': '两面 大', 'BetMoney': 12.0, 'Odds': 1.9829},
    ],
}

DETAIL_SPECS = {
    1: {'betno': '200103', 'want_text': '冠亚和 3', 'forbid_text': ['冠军 大']},
    2: {'betno': '100201', 'want_text': '总和 大', 'forbid_text': ['第一球 大']},
    3: {'betno': '420101', 'want_text': '正码 1', 'forbid_text': ['第一球 大', '任选二']},
    4: {'betno': '1300104', 'want_text': '点数 4点', 'forbid_text': ['两面 大']},
}


def load_sim():
    sys.path.insert(0, str(ROOT / 'shared'))
    import sim  # noqa: E402
    return sim


def login(page):
    page.goto(BASE + '/')
    page.fill('input[name=SafeCode]', 'x')
    page.eval_on_selector('form[action="/App/TestSpeed"]','f=>f.removeAttribute("target")');page.click('input[type=submit]')
    page.wait_for_timeout(500)
    if page.locator('.fn-line-type[name="0"]').count():
        page.click('.fn-line-type[name="0"]')
        page.wait_for_timeout(250)
    if page.locator('.fn-device-type[name="0"]').count():
        page.click('.fn-device-type[name="0"]')
        page.wait_for_timeout(300)
    page.locator('a.url').first.click()
    page.wait_for_timeout(700)
    page.fill('input[name=account]', 'zzkk688888')
    page.fill('input[name=password]', 'x')
    page.click('#btn_submit')
    page.wait_for_timeout(2800)
    if page.locator('.fn-agree').count():
        page.locator('.fn-agree').first.click(force=True)
        page.wait_for_timeout(2000)
    for _ in range(4):
        if not page.locator('.layui-layer:visible').count():
            break
        page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True)
        page.wait_for_timeout(300)


def frame(page):
    return next((f for f in page.frames if f.name == 'ifr_main'), None)


def click_game(page, gid):
    sel = ".item[domain*='GameId=%s']" % gid
    try:
        if not page.locator(sel).first.is_visible(timeout=800):
            try:
                page.locator('.link-more').first.click(force=True, timeout=1200)
                page.wait_for_timeout(400)
            except Exception:
                pass
        page.locator(sel).first.click(force=True, timeout=2500)
        return True
    except Exception:
        return False


def ensure_monitor(page):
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
        markettypes: [...new Set(rows.map(r=>Number(r.getAttribute('marketType'))))].sort((a,b)=>a-b),
        betnos: rows.slice(0,500).map(r=>r.id),
        duplicate_betnos: rows.map(r=>r.id).filter((x,i,a)=>a.indexOf(x)!==i),
        period: (document.getElementById('PeriodId')||{}).innerText || '',
        nav_on: [...document.querySelectorAll('.subnav a.item')].map((a,i)=>({i,on:a.classList.contains('on'),text:(a.innerText||'').trim().split('\\n')[0],sum:(a.querySelector('.summoney')||{}).innerText||''})),
        nav_count: document.querySelectorAll('.subnav a.item').length,
        body_len: document.body?document.body.innerText.length:0,
        template_error: document.body?document.body.innerText.includes('Template Error'):false,
        game_id: window.Global?Global.GameId:(window.G?G.GameId:null),
        game_type: window.Global?Global.GameType:(typeof GameType!=='undefined'?GameType:null),
      }
    }""")


def flatten_groups(groups):
    out = set()
    for group in groups or []:
        for item in group:
            try:
                out.add(int(item))
            except Exception:
                pass
    return out


def next_period_no(period_no, cfg):
    """按仿真周期规则求下一期；跨日时回到次日第 1 期。"""
    day = time.strptime(str(period_no)[:8], '%Y%m%d')
    day_start = time.mktime(day[:3] + (0, 0, 0, 0, 0, -1))
    idx = int(str(period_no)[8:])
    digits = len(str(period_no)) - 8
    per_day = max(1, int(86400 // int(cfg['PeriodSeconds'])))
    if idx < per_day:
        return ('%s%0' + str(digits) + 'd') % (str(period_no)[:8], idx + 1)
    nxt = time.localtime(day_start + 86400)
    return ('%s%0' + str(digits) + 'd') % (time.strftime('%Y%m%d', nxt), 1)


def seed_current_period_bets(gid):
    sim = load_sim()
    gtype = GAME_TYPES[gid]
    cfg = sim.game_config(gid)
    info = sim.period_info(game_id=gid)
    period = str(info['period_no'])
    periods = [period, next_period_no(period, cfg)]
    backup = open(sim.BETS_FILE, 'rb').read()
    bets = sim._bets()
    now = time.strftime('%Y-%m-%d %H:%M:%S')
    seeds = []
    for pidx, pno in enumerate(periods):
        for idx, spec in enumerate(SEED_SPECS[gtype]):
            row = {
                'BetId': 920000000 + gid * 100 + pidx * 10 + idx,
                'GameId': gid, 'GameName': cfg['GameName'], 'EventName': cfg['GameName'],
                'HandicapName': pno + '期', 'PeriodNo': pno,
                'BetNo': spec['BetNo'], 'BetNoFullName': spec['BetNoFullName'],
                'BetNoName': spec['BetNoFullName'], 'Odds': spec['Odds'],
                'BetMoney': spec['BetMoney'], 'BetTime': now, 'BetStatus': 1,
                'IsCancel': False, 'IsPrint': False, 'FailReason': '', 'ChildItem': [],
                'ResultMoney': 0.0, 'Account': 'huiyuan111', 'SettleStatus': 0,
                'ResultStatus': '未结算', 'MemberProfitMoney': 0.0,
            }
            seeds.append(row)
    bets.extend(seeds)
    sim._save_json(sim.BETS_FILE, bets)
    return backup, period, seeds


def restore_bets(backup):
    sim = load_sim()
    with open(sim.BETS_FILE, 'wb') as f:
        f.write(backup)


def query_monitor_rows(gid, mts, link):
    query = {
        'GameId': gid,
        'statMoney': 1,
        'MarketTypeIds': json.dumps([str(x) for x in mts], separators=(',', ':')),
        'Link': link,
    }
    # This helper verifies the local route's filtering semantics. Calling it with
    # bare urllib loses the cookieless session prefix and receives the shell HTML.
    payload = load_sim().handle('/Monitor/GetPageInit', query, {}, end='agent', game_id=gid)
    return ((payload.get('Data') or {}).get('MainData') or {}).get('OddsData') or []


def probe_type2_zongh(gid):
    """zongh 是 type2 死模块：真实模板 404，真实 API 返回 0 行；本地必须忠实复刻。"""
    out = {'passed': False, 'classification': 'upstream404_expected'}
    req = urllib.request.Request(
        BASE + '/g/Htmls/Monitor/zongh.html',
        headers={'Referer': BASE + '/g/App/Index?GameId=%s' % gid},
    )
    try:
        urllib.request.urlopen(req, timeout=5)
        out['template_status'] = 200
    except urllib.error.HTTPError as e:
        out['template_status'] = e.code
        out['template_bytes'] = len(e.read())
    except Exception as e:
        out['template_error'] = str(e)
    try:
        rows = query_monitor_rows(gid, [1001, 1800, 1810, 1820], 'zongh')
        out['api_rows'] = len(rows)
        out['api_markettypes'] = sorted({int(r.get('MarketTypeId') or 0) for r in rows})
    except Exception as e:
        out['api_error'] = str(e)
    out['passed'] = out.get('template_status') == 404 and out.get('api_rows') == 0
    out['note'] = '真实站 zongh.html 为 404 且 zongh GetPageInit OddsData=0；该模块不是可业务闭合的用户页面'
    return out


def verify_game(gid):
    gid = int(gid)
    gtype = GAME_TYPES[gid]
    tabs = TYPE_TABS[gtype]
    detail_spec = DETAIL_SPECS[gtype]
    outdir = ROOT / ('capture-evidence/local-verification/agent-monitor-%s' % gid)
    outdir.mkdir(parents=True, exist_ok=True)
    api_calls = []
    result = {'game_id': gid, 'game_type': gtype, 'tabs': [], 'errors': []}
    bets_backup, seed_period, seeds = seed_current_period_bets(gid)
    result['seed_period'] = seed_period
    result['seed_bets'] = seeds
    detail = {'passed': False}
    betlist_pop = {'passed': False}
    refresh = {'passed': False}
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
            ctx = browser.new_context(viewport={'width': 1650, 'height': 950})
            page = ctx.new_page()
            page.on('pageerror', lambda e: result['errors'].append(str(e)))

            def on_response(r):
                if '/Monitor/' in r.url:
                    api_calls.append({'url': r.url, 'status': r.status})
            page.on('response', on_response)

            login(page)
            fr = ensure_monitor(page)
            clicked_game = click_game(page, gid)
            page.wait_for_timeout(3200)
            fr = frame(page)
            result['clicked_game'] = clicked_game
            result['entry_url'] = fr.url if fr else ''
            result['entry_hash'] = fr.evaluate('location.hash') if fr else ''
            if not fr:
                raise RuntimeError('ifr_main missing after game click')
            live_defs = fr.evaluate("""()=>({
              marketTypeId: window.G && G.marketTypeId ? G.marketTypeId : {},
              betnoKeys: window.G && G.betnoMapping ? Object.keys(G.betnoMapping) : [],
            })""")
            result['live_marketTypeId'] = live_defs.get('marketTypeId')
            result['live_betno_mapping_count'] = len(live_defs.get('betnoKeys') or [])
            betno_keys = set(str(x) for x in (live_defs.get('betnoKeys') or []))

            period_by_tab = {}
            for tab in tabs:
                api_calls.clear()
                fr = frame(page)
                navs = fr.locator('.subnav a.item')
                if navs.count() <= tab['nav_index']:
                    result['tabs'].append({'tab': tab['key'], 'passed': False, 'error': 'subnav item missing', 'nav_count': navs.count()})
                    continue
                navs.nth(tab['nav_index']).click(force=True)
                page.wait_for_timeout(1700)
                fr = frame(page)
                info = rows_info(fr)
                groups = (live_defs.get('marketTypeId') or {}).get(tab['key']) or []
                expected_mts = flatten_groups(groups)
                actual = set(info['markettypes'])
                foreign = sorted(actual - expected_mts)
                missing = sorted(expected_mts - actual)
                unknown_betnos = [x for x in info['betnos'] if x not in betno_keys]
                stake_values = fr.evaluate("""(want)=>{
                  const out={};
                  for(const bn of Object.keys(want)){
                    const tr=document.querySelector('tr[name=betno][id="'+bn+'"]');
                    if(!tr){out[bn]='row_missing';continue}
                    const cell=tr.querySelector('.TotalMoney');
                    out[bn]=cell?cell.innerText.trim():'cell_missing';
                  }
                  return out;
                }""", tab.get('stake_expect') or {})
                stake_ok = True
                for bn, money in (tab.get('stake_expect') or {}).items():
                    got = (stake_values.get(bn) or '').replace(',', '')
                    if not got.startswith(money):
                        stake_ok = False
                query_mt_sets = []
                for call in api_calls:
                    if 'GetPageInit' not in call['url'] and 'GetPageRefresh' not in call['url']:
                        continue
                    qs = urllib.parse.parse_qs(urllib.parse.urlsplit(call['url']).query)
                    raw = (qs.get('MarketTypeIds') or [''])[0]
                    try:
                        query_mt_sets.append(sorted(int(x) for x in json.loads(raw)))
                    except Exception:
                        pass
                expected_mt_sorted = sorted(expected_mts)
                query_mt_ok = bool(query_mt_sets) and expected_mt_sorted in query_mt_sets
                entry = {
                    'tab': tab['key'], 'name': tab['name'],
                    'hash': fr.evaluate('location.hash'),
                    'expected_rows': tab['expected_rows'],
                    'row_count': info['count'],
                    'row_count_ok': info['count'] == tab['expected_rows'],
                    'markettypes': info['markettypes'],
                    'foreign_markettypes': foreign,
                    'missing_markettypes': missing,
                    'unknown_betnos': unknown_betnos[:30],
                    'unknown_betno_count': len(unknown_betnos),
                    'duplicate_betnos': info['duplicate_betnos'][:30],
                    'period': info['period'],
                    'nav_on': info['nav_on'],
                    'nav_count': info['nav_count'],
                    'template_error': info['template_error'],
                    'api_calls': list(api_calls),
                    'query_markettypeids_ok': query_mt_ok,
                    'stake_check': stake_values,
                    'stake_ok': stake_ok,
                    'game_id_seen': info.get('game_id'),
                    'game_type_seen': info.get('game_type'),
                }
                period_by_tab[tab['key']] = info['period']
                ok = (info['count'] == tab['expected_rows'] and not foreign and not unknown_betnos
                      and not info['duplicate_betnos'] and not info['template_error']
                      and any(x['on'] and x['i'] == tab['nav_index'] for x in info['nav_on'])
                      and stake_ok and query_mt_ok)
                entry['passed'] = bool(ok)
                entry['warn_missing'] = bool(missing)
                shot = outdir / ('tab-%s.png' % tab['key'])
                try:
                    fr.screenshot(path=str(shot))
                    entry['screenshot'] = str(shot)
                except Exception as e:
                    entry['screenshot_error'] = str(e)
                result['tabs'].append(entry)

            sim = load_sim()
            cfg = sim.game_config(gid)
            valid_periods = {seed_period, next_period_no(seed_period, cfg)}
            ordered_periods = list(period_by_tab.values())
            period_chain_ok = bool(ordered_periods) and all(p in valid_periods for p in ordered_periods)
            for prev, cur in zip(ordered_periods, ordered_periods[1:]):
                if cur != prev and cur != next_period_no(prev, cfg):
                    period_chain_ok = False
            result['period_consistent'] = period_chain_ok
            result['period_rollover'] = len(set(ordered_periods)) > 1
            result['valid_seed_periods'] = sorted(valid_periods)
            result['periods'] = period_by_tab

            detail = {'passed': False}
            try:
                fr = frame(page)
                fr.locator('.subnav a.item').first.click(force=True)
                page.wait_for_timeout(1500)
                fr = frame(page)
                api_calls.clear()
                row = fr.locator('tr[id="%s"]' % detail_spec['betno'])
                link = row.locator('.fn-view-detail').first if row.count() else None
                if row.count() and link and link.count():
                    link.click(force=True)
                    page.wait_for_timeout(1800)
                    fr = frame(page)
                    dlg = fr.evaluate("""()=>{
                      const d=document.querySelector('#dialog_betlist, .dialog-betlist, [name=module][id=betdetail]');
                      const vis=d?getComputedStyle(d).display!=='none':false;
                      return {found:!!d,visible:vis,text:d?(d.innerText||'').slice(0,900):''}
                    }""")
                    betlist_calls = [x for x in api_calls if 'GetBetList' in x['url']]
                    correct_param = any(('betNo=' + detail_spec['betno']) in x['url'] for x in betlist_calls)
                    forbidden_hit = [x for x in detail_spec['forbid_text'] if x in dlg['text']]
                    only_seed_play = detail_spec['want_text'] in dlg['text'] and not forbidden_hit
                    detail = {
                        'passed': bool(betlist_calls) and dlg['found'] and correct_param and only_seed_play,
                        'dialog': dlg,
                        'betlist_calls': betlist_calls,
                        'correct_betno_param': correct_param,
                        'want_text': detail_spec['want_text'],
                        'forbidden_hit': forbidden_hit,
                        'only_seed_play_rows': only_seed_play,
                    }
                    try:
                        fr.screenshot(path=str(outdir / 'detail-dialog.png'))
                    except Exception:
                        pass
                    fr.evaluate("()=>{document.querySelectorAll('.layui-layer .layui-layer-close, #dialog_betlist .layui-layer-close').forEach(x=>x.click())}")
                    fr.evaluate("()=>{if(window.doc)doc.triggerHandler('close_dialog_odds')}")
                    page.wait_for_timeout(400)
                else:
                    detail['error'] = 'no .fn-view-detail link on row %s' % detail_spec['betno']
            except Exception as e:
                detail['error'] = str(e)
            result['detail_dialog'] = detail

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

            if gtype == 2:
                result['zongh_upstream_probe'] = probe_type2_zongh(gid)

            browser.close()
    finally:
        restore_bets(bets_backup)

    tab_pass = all(t.get('passed') for t in result['tabs']) and len(result['tabs']) == len(tabs)
    result['summary'] = {
        'tabs_passed': tab_pass,
        'period_consistent': result['period_consistent'],
        'detail_dialog': detail.get('passed'),
        'realtime_betlist': betlist_pop.get('passed'),
        'refresh_flow': refresh.get('passed'),
        'no_pageerrors': not result['errors'],
    }
    if gtype == 2:
        result['summary']['zongh_upstream_expected'] = (result.get('zongh_upstream_probe') or {}).get('passed')
    result['passed'] = all(result['summary'].values())
    (outdir / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    return result


def compact(result):
    return {
        'game_id': result['game_id'], 'passed': result['passed'], 'summary': result['summary'],
        'tabs': [{k: t.get(k) for k in ('tab', 'passed', 'row_count', 'expected_rows', 'foreign_markettypes', 'unknown_betno_count', 'query_markettypeids_ok')} for t in result['tabs']],
        'errors': result['errors'][:5],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('game_ids', nargs='+', type=int)
    args = ap.parse_args()
    results = []
    for gid in args.game_ids:
        if gid not in GAME_TYPES:
            raise SystemExit('unsupported game %s' % gid)
        print('开始代理 %s 即时注单纵向切片' % gid, flush=True)
        res = verify_game(gid)
        results.append(compact(res))
        print(json.dumps(results[-1], ensure_ascii=False, indent=2), flush=True)
    ok = all(x['passed'] for x in results)
    print(json.dumps({'passed': ok, 'games': [x['game_id'] for x in results]}, ensure_ascii=False))
    raise SystemExit(0 if ok else 1)


if __name__ == '__main__':
    main()
