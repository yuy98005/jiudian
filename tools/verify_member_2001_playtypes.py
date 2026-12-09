#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""会员 2001 投注玩法纵向切片验证（D1 标杆）。

按真实用户路径登录本地会员端，逐一点击 liangm/1to10/1to5/6to10/guany 玩法导航；
抓取 /Bet/GetBetData 的 Link/MarketTypeIds、响应行、DOM 渲染行、分组 MarketType、
赔率，并验收快捷/一般投注类型、近期开奖四类筛选、16 项快选。

证据输出：capture-evidence/local-verification/member-2001-playtypes/
"""
import json
import time
import traceback
import urllib.parse
from pathlib import Path

from playwright.sync_api import sync_playwright

import local_sim_harness  # noqa: F401
ROOT = Path('/opt/workspaces/other-project')
OUTDIR = ROOT / 'capture-evidence/local-verification/member-2001-playtypes'
OUTDIR.mkdir(parents=True, exist_ok=True)
BASE = local_sim_harness.base_url('member')
GAME_ID = 2001

# 会员 type1 app.js 的 G.marketTypeId。显式展开用于独立比对，不读取运行页对象当期望。
MT_GROUPS = {
    'liangm': [["2002", "2003"], ["2012", "2013", "2014"], ["2022", "2023", "2024"], ["2032", "2033", "2034"],
               ["2042", "2043", "2044"], ["2052", "2053", "2054"], ["2062", "2063"], ["2072", "2073"],
               ["2082", "2083"], ["2092", "2093"], ["2102", "2103"]],
    '1to10': [["2012", "2013", "2014", "2011"], ["2022", "2023", "2024", "2021"], ["2032", "2033", "2034", "2031"],
              ["2042", "2043", "2044", "2041"], ["2052", "2053", "2054", "2051"], ["2062", "2063", "2061"],
              ["2072", "2073", "2071"], ["2082", "2083", "2081"], ["2092", "2093", "2091"], ["2102", "2103", "2101"]],
    '1to5': [["2012", "2013", "2014", "2011"], ["2022", "2023", "2024", "2021"], ["2032", "2033", "2034", "2031"],
             ["2042", "2043", "2044", "2041"], ["2052", "2053", "2054", "2051"]],
    '6to10': [["2062", "2063", "2061"], ["2072", "2073", "2071"], ["2082", "2083", "2081"],
              ["2092", "2093", "2091"], ["2102", "2103", "2101"]],
    'guany': [["2001", "2002", "2003"]],
}
TAB_ORDER = ['liangm', '1to10', '1to5', '6to10', 'guany']
TAB_NAMES = {'liangm': '两面盘', '1to10': '1 ~ 10', '1to5': '1 ~ 5', '6to10': '6 ~ 10', 'guany': '冠亚军组合'}
EXPECTED_ROWS = {'liangm': 54, '1to10': 150, '1to5': 80, '6to10': 70, 'guany': 21}

FIXED_QUICKSELECT = {
    1: [200202, 201202, 202202],
    2: [200201, 201201, 202201],
    3: [200301, 201301, 202301],
    4: [200302, 201302, 202302],
    5: [201202, 202202, 203202, 204202, 205202],
    6: [201201, 202201, 203201, 204201, 205201],
    7: [201301, 202301, 203301, 204301, 205301],
    8: [201302, 202302, 203302, 204302, 205302],
    9: [201401, 202401, 203401, 204401, 205401],
    10: [201402, 202402, 203402, 204402, 205402],
    11: [206202, 207202, 208202, 209202, 210202],
    12: [206201, 207201, 208201, 209201, 210201],
    13: [206301, 207301, 208301, 209301, 210301],
    14: [206302, 207302, 208302, 209302, 210302],
}
EXPECTED_QUICKSELECT_NAMES = [
    (1, '冠, 亚+冠亚和-小'), (2, '冠, 亚+冠亚和-大'), (3, '冠, 亚+冠亚和-单'), (4, '冠, 亚+冠亚和-双'),
    (5, '1-5名小'), (6, '1-5名大'), (7, '1-5名单'), (8, '1-5名双'),
    (9, '1-5名龙'), (10, '1-5名虎'),
    (11, '6-10名小'), (12, '6-10名大'), (13, '6-10名单'), (14, '6-10名双'),
    (23021, '长龙>=2 追同'), (23022, '长龙>=2 追反'),
]


def flat(groups):
    return [int(x) for group in groups for x in group]


def norm_betno(value):
    try:
        return str(int(value))
    except Exception:
        return str(value or '')


def reverse_two_side_betno(betno):
    n = int(betno)
    tail = n % 100
    if tail == 1:
        return n + 1
    if tail == 2:
        return n - 1
    return None


def load_blueprint():
    fp = ROOT / 'shared/game-blueprints/game2001_GetBetData.json'
    obj = json.loads(fp.read_text(encoding='utf-8'))
    rows = obj['Data']['OddsDatas']
    return obj, rows, {int(r['BetNo']): r for r in rows}


BP, BP_ROWS, BP_BY_NO = load_blueprint()


def parse_api_url(url):
    qs = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query, keep_blank_values=True)
    mt_raw = (qs.get('MarketTypeIds') or qs.get('marketTypeIds') or [''])[0]
    try:
        mt_ids = json.loads(mt_raw) if mt_raw else []
    except Exception:
        mt_ids = []
    if not isinstance(mt_ids, list):
        mt_ids = []
    return {
        'link_lower': (qs.get('link') or [''])[0],
        'Link': (qs.get('Link') or [''])[0],
        'market_type_ids': mt_ids,
        'refresh': (qs.get('refresh') or [''])[0],
        'quick_select_id': (qs.get('quickSelectId') or qs.get('quickselectid') or [''])[0],
    }


def slim_rows(rows):
    if not isinstance(rows, list):
        return []
    out = []
    for r in rows:
        if isinstance(r, dict):
            out.append({'BetNo': r.get('BetNo'), 'MarketTypeId': r.get('MarketTypeId'), 'Odds': r.get('Odds'), 'IsPaused': r.get('IsPaused')})
    return out


def hydrate_api_item(item):
    if not item or item.get('_hydrated'):
        return item
    item['_hydrated'] = True
    response = item.pop('_response', None)
    if response is None:
        return item
    try:
        body = response.json()
        item['json_status'] = body.get('Status') if isinstance(body, dict) else None
        data = body.get('Data') if isinstance(body, dict) else None
        if isinstance(data, dict):
            if isinstance(data.get('OddsDatas'), list):
                item['row_count'] = len(data['OddsDatas'])
                item['rows'] = slim_rows(data['OddsDatas'])
                item['period'] = data.get('PeriodNo')
                item['quickselect_count'] = len(data.get('QuickSelects') or [])
                item['double_dragons'] = data.get('DoubleDragons') or []
            if isinstance(data.get('BetNoOddsData'), list):
                item['row_count'] = len(data['BetNoOddsData'])
                item['rows'] = slim_rows(data['BetNoOddsData'])
        elif data is not None:
            item['data_preview'] = str(data)[:160]
    except Exception as exc:
        item['json_error'] = str(exc).split('\n')[0]
    return item


class Recorder(object):
    def __init__(self, page):
        self.bet = []
        self.quick = []
        self.page = page
        self.pageerrors = []
        self.console = []
        self.bad = []
        page.on('pageerror', lambda e: self.pageerrors.append(str(e)))
        page.on('console', self._console)
        page.on('response', self._response)

    def _console(self, msg):
        try:
            loc = dict(msg.location or {})
        except Exception:
            loc = {}
        self.console.append({'type': msg.type, 'text': msg.text, 'location': loc})

    def _response(self, response):
        url = response.url
        if not url.startswith(BASE):
            return
        if response.status >= 400 and 'favicon.ico' not in url:
            self.bad.append({'url': url, 'status': response.status})
        if '/Bet/GetBetData' not in url and '/Member/GetQuickSelectBetOddsData' not in url:
            return
        item = {'url': url, 'status': response.status, '_response': response}
        item.update(parse_api_url(url))
        if '/Bet/GetBetData' in url:
            self.bet.append(item)
        else:
            self.quick.append(item)

    def clear_bet(self):
        self.bet[:] = []

    def clear_quick(self):
        self.quick[:] = []


def is_console_noise(item):
    loc = ((item.get('location') or {}).get('url') or '').lower()
    text = (item.get('text') or '').lower()
    hay = loc + '\n' + text
    if 'hinet.net' in hay or 'baidu.com' in hay or 'err_name_not_resolved' in hay:
        return True
    return False


def login(page):
    page.goto(BASE + '/', wait_until='domcontentloaded', timeout=10000)
    page.fill('input[name=SafeCode]', 'x')
    page.eval_on_selector('form[action="/App/TestSpeed"]','f=>f.removeAttribute("target")');page.click('input[type=submit]')
    page.wait_for_timeout(500)
    page.click('.fn-line-type[name="0"]')
    page.wait_for_timeout(250)
    if page.locator('.fn-device-type').count():
        page.click('.fn-device-type[name="0"]')
        page.wait_for_timeout(350)
    page.locator('a.url').first.click()
    page.wait_for_timeout(600)
    page.fill('input[name=account]', 'huiyuan1111')
    page.fill('input[name=password]', 'x')
    page.click('#btn_submit')
    page.wait_for_timeout(2800)
    for _ in range(4):
        if not page.locator('.layui-layer').count():
            break
        btn = page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first
        if btn.count():
            btn.click(force=True)
        page.wait_for_timeout(250)
    if page.locator('.fn-agree').count():
        page.locator('.fn-agree').first.click(force=True)
        page.wait_for_timeout(2400)


def frame(page):
    return next((f for f in page.frames if f.name == 'ifr_main'), None)


def safe_eval(fr, expr, default=None):
    try:
        return fr.evaluate(expr)
    except Exception:
        return default


def wait_game_ready(page, timeout=12):
    deadline = time.time() + timeout
    while time.time() < deadline:
        fr = frame(page)
        if fr:
            try:
                gid = fr.evaluate('window.Global && window.Global.GameId || null')
                ready = fr.evaluate('!!(window.G && G.instance && G.instance.bet && document.getElementById("bet"))')
                if str(gid) == str(GAME_ID) and ready:
                    return fr
            except Exception:
                pass
        time.sleep(0.25)
    raise TimeoutError('等待会员 2001 游戏 iframe 超时')


def bet_state(fr):
    return fr.evaluate('''() => {
      const rows=[...document.querySelectorAll('#bet .item:not([name=empty])')];
      const bet=(window.G&&G.instance&&G.instance.bet)||null;
      const data=bet&&bet.data||{};
      const grouped=(data.OddsData||[]).map(g=>(g||[]).map(r=>({BetNo:r.BetNo,MarketTypeId:r.MarketTypeId,Odds:r.Odds,IsPaused:r.IsPaused})));
      return {
        hash:location.hash,
        row_count:rows.length,
        row_ids:rows.map(x=>x.id),
        row_odds:rows.map(x=>{const el=x.querySelector('.status1');return el?(el.innerText||'').trim():''}),
        empty_item_count:document.querySelectorAll('#bet .item[name=empty]').length,
        nav:[...document.querySelectorAll('#nav a')].map((a,i)=>({i,name:a.getAttribute('name'),text:(a.innerText||'').trim(),active:a.classList.contains('active'),href:a.getAttribute('href')})),
        period:(document.getElementById('PeriodId')||{}).innerText||'',
        bettype:bet?bet.bettype:null,
        status:bet?bet.status:null,
        param:bet?bet.param:null,
        grouped:grouped,
        group_lengths:grouped.map(g=>g.length),
        quickselects:data.QuickSelects||[],
        double_dragons:data.DoubleDragons||[],
        selected:rows.filter(x=>x.classList.contains('selected')).map(x=>x.id),
        select_count:(document.getElementById('selectCount')||{}).innerText||'',
        normalbet:!!document.querySelector('#bd_bet.normalbet'),
        body_len:document.body?document.body.innerText.length:0,
        template_error:document.body?document.body.innerText.includes('Template Error'):false,
      }
    }''')


def wait_view_settled(fr, link, timeout=8):
    deadline = time.time() + timeout
    last_sig = None
    stable = 0
    while time.time() < deadline:
        try:
            st = bet_state(fr)
            param = st.get('param') or {}
            sig = (st.get('row_count'), ','.join(st.get('row_ids')[:5]), st.get('period'))
            if str(param.get('Link') or param.get('link') or '').lower() == link:
                if sig == last_sig:
                    stable += 1
                else:
                    stable = 0
                last_sig = sig
                if stable >= 1 and time.time() < deadline:
                    return st
        except Exception:
            pass
        time.sleep(0.25)
    return bet_state(fr)


def wait_open_period(fr, timeout=80):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            st = fr.evaluate('window.G && G.instance && G.instance.bet && G.instance.bet.status === true')
            if st:
                return True
        except Exception:
            pass
        time.sleep(1.0)
    return False


def expected_view_rows(link):
    mts = set(flat(MT_GROUPS[link]))
    return [r for r in BP_ROWS if int(r.get('MarketTypeId', 0)) in mts]


def expected_group_mt_sequence(link):
    by_mt = {}
    for r in expected_view_rows(link):
        by_mt.setdefault(int(r['MarketTypeId']), []).append(r)
    seq = []
    lengths = []
    for group in MT_GROUPS[link]:
        glen = 0
        for mt in group:
            rows = by_mt.get(int(mt), [])
            seq.extend([int(mt)] * len(rows))
            glen += len(rows)
        lengths.append(glen)
    return seq, lengths


def numeric_close(a, b, eps=0.000001):
    try:
        return abs(float(a) - float(b)) <= eps
    except Exception:
        return False


def select_bet_response(calls, link):
    matches = []
    for item in calls:
        if (item.get('Link') or '').lower() == link or (item.get('link_lower') or '').lower() == link:
            matches.append(item)
    return (matches[0] if matches else None), matches


def analyze_tab(link, state, calls, errors_before, bad_before):
    for item in calls:
        hydrate_api_item(item)
    expected_mts = flat(MT_GROUPS[link])
    expected_rows = expected_view_rows(link)
    expected_ids = [str(int(r['BetNo'])) for r in expected_rows]
    expected_id_set = set(expected_ids)
    expected_mt_set = set(expected_mts)
    api, matching = select_bet_response(calls, link)
    row_ids = [norm_betno(x) for x in state.get('row_ids', [])]
    row_id_set = set(row_ids)
    foreign = sorted(row_id_set - expected_id_set)
    missing_dom = sorted(expected_id_set - row_id_set)
    duplicate_ids = sorted(x for x in row_id_set if row_ids.count(x) > 1)

    dom_odds_mismatch = []
    for betno, odds_text in zip(row_ids, state.get('row_odds', [])):
        bp = BP_BY_NO.get(int(betno)) if betno.isdigit() else None
        if not bp or not numeric_close(odds_text, bp.get('Odds')):
            dom_odds_mismatch.append({'BetNo': betno, 'dom_odds': odds_text, 'blueprint_odds': bp.get('Odds') if bp else None})

    api_rows = (api or {}).get('rows') or []
    api_ids = [norm_betno(r.get('BetNo')) for r in api_rows]
    api_mt_set = set()
    api_odds_mismatch = []
    api_mt_mismatch = []
    for r in api_rows:
        try:
            bn = int(r.get('BetNo'))
            mt = int(r.get('MarketTypeId'))
            api_mt_set.add(mt)
            bp = BP_BY_NO.get(bn)
            if bp:
                if int(bp['MarketTypeId']) != mt:
                    api_mt_mismatch.append({'BetNo': bn, 'api_markettype': mt, 'blueprint_markettype': bp['MarketTypeId']})
                if not numeric_close(r.get('Odds'), bp.get('Odds')):
                    api_odds_mismatch.append({'BetNo': bn, 'api_odds': r.get('Odds'), 'blueprint_odds': bp.get('Odds')})
        except Exception:
            continue

    expected_mt_seq, expected_group_lengths = expected_group_mt_sequence(link)
    actual_mt_seq = []
    for group in state.get('grouped') or []:
        for r in group:
            try:
                actual_mt_seq.append(int(r.get('MarketTypeId')))
            except Exception:
                actual_mt_seq.append(0)

    qs_mt = [int(x) for x in (api or {}).get('market_type_ids', []) if str(x).isdigit()] if api else []
    nav = state.get('nav') or []
    active = [x for x in nav if x.get('active')]
    link_ok = bool(api) and (api.get('Link') or '').lower() == link and (not api.get('link_lower') or api.get('link_lower').lower() == link)
    checks = {
        'bet_response_present': bool(api),
        'link_param_correct': link_ok,
        'markettypeids_param_exact_order': qs_mt == expected_mts,
        'response_status_ok': bool(api) and api.get('status') == 200 and api.get('json_status') == 1,
        'api_row_count_correct': bool(api) and api.get('row_count') == EXPECTED_ROWS[link],
        'api_markettypes_exact': bool(api) and api_mt_set == expected_mt_set,
        'api_betno_set_exact': bool(api) and set(api_ids) == expected_id_set,
        'api_blueprint_odds_match': not api_odds_mismatch,
        'api_markettype_attribution_match': not api_mt_mismatch,
        'dom_row_count_correct': state.get('row_count') == EXPECTED_ROWS[link],
        'dom_betno_set_exact': row_id_set == expected_id_set,
        'dom_blueprint_odds_match': not dom_odds_mismatch,
        'dom_no_duplicate_betno': not duplicate_ids,
        'no_cross_play_foreign_rows': not foreign,
        'group_markettype_sequence_correct': actual_mt_seq == expected_mt_seq,
        'group_lengths_correct': (state.get('group_lengths') or []) == expected_group_lengths,
        'nav_active_correct': len(active) == 1 and active[0].get('name') == link,
        'period_present': bool(str(state.get('period') or '').strip()),
        'no_template_error': not state.get('template_error'),
        'no_new_pageerrors': len(errors_before) == 0,
        'no_new_bad_responses': len(bad_before) == 0,
    }
    return {
        'tab': link,
        'name': TAB_NAMES[link],
        'hash': state.get('hash'),
        'expected_row_count': EXPECTED_ROWS[link],
        'actual_row_count': state.get('row_count'),
        'expected_markettypes': expected_mts,
        'api_call_count': len(matching),
        'api_call': api,
        'api_ids_count': len(api_ids),
        'api_markettypes': sorted(api_mt_set),
        'dom_ids_count': len(row_ids),
        'foreign_rows': foreign,
        'missing_dom_rows': missing_dom,
        'duplicate_dom_rows': duplicate_ids,
        'dom_odds_mismatch': dom_odds_mismatch[:30],
        'api_odds_mismatch': api_odds_mismatch[:30],
        'api_markettype_mismatch': api_mt_mismatch[:30],
        'group_lengths': state.get('group_lengths'),
        'expected_group_lengths': expected_group_lengths,
        'group_markettype_sequence_len': len(actual_mt_seq),
        'period': state.get('period'),
        'nav': nav,
        'bettype': state.get('bettype'),
        'status': state.get('status'),
        'selected': state.get('selected'),
        'template_error': state.get('template_error'),
        'checks': checks,
        'passed': all(checks.values()),
    }


def close_simple_alerts(fr):
    for _ in range(4):
        layers = fr.locator('.layui-layer:visible')
        if not layers.count():
            return
        if fr.locator('.layui-layer:visible #order').count():
            return
        btn = fr.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first
        if not btn.count():
            return
        try:
            btn.click(force=True)
        except Exception:
            return
        fr.page.wait_for_timeout(250)


def cancel_order_if_present(fr):
    cancel = fr.locator('.layui-layer:visible #order .fn-close').first
    if not cancel.count():
        return False
    cancel.click(force=True)
    fr.page.wait_for_timeout(500)
    btn = fr.locator('.layui-layer:visible .layui-layer-btn0').first
    if btn.count():
        btn.click(force=True)
    deadline = time.time() + 5
    while time.time() < deadline:
        if not fr.locator('.layui-layer:visible #order').count():
            return True
        time.sleep(0.2)
    return False


def order_dialog_state(fr):
    return fr.evaluate('''() => {
      const layers=[...document.querySelectorAll('.layui-layer')].filter(x=>getComputedStyle(x).display!=='none');
      const layer=layers.find(x=>x.querySelector('#order'));
      if(!layer) return {found:false};
      return {
        found:true,
        text:(layer.innerText||'').slice(0,1200),
        input_names:[...layer.querySelectorAll('#order input.w60')].map(x=>x.name),
        quick_input_names:[...layer.querySelectorAll('#order input.item-betmoney')].map(x=>x.name).filter(Boolean),
        betcount:(layer.querySelector('#betcount')||{}).innerText||'',
      }
    }''')


def verify_bettype(fr, page):
    out = {'checks': {}, 'steps': []}
    close_simple_alerts(fr)
    wait_open_period(fr)
    # 快捷模式：真实点击一个开放投注项，必须选中并计数。
    first_id = safe_eval(fr, '''() => {
      const el=[...document.querySelectorAll('#bet .item:not([name=empty]):not(.status-stop)')].find(x=>!x.querySelector('input')||!x.querySelector('input').disabled);
      return el?el.id:null
    }''')
    quick_before = bet_state(fr)
    if first_id:
        fr.locator('#bet .item[id="%s"]' % first_id).first.click()
        fr.page.wait_for_timeout(450)
    quick_after = bet_state(fr)
    quick_ok = first_id in (quick_after.get('selected') or []) and (quick_after.get('select_count') or '').strip() == '1'
    out['steps'].append({'name': 'quick_select_item', 'betno': first_id, 'before_selected': quick_before.get('selected'), 'after_selected': quick_after.get('selected'), 'select_count': quick_after.get('select_count'), 'passed': quick_ok})

    # 切到一般：按钮状态、normalbet class、已选清空必须正确。
    fr.locator('.fn-bettype[name="2"]').first.click()
    fr.page.wait_for_timeout(500)
    general = bet_state(fr)
    general_mode_ok = str(general.get('bettype')) == '2' and general.get('normalbet') is True and not general.get('selected')
    out['steps'].append({'name': 'switch_general_mode', 'bettype': general.get('bettype'), 'normalbet': general.get('normalbet'), 'selected': general.get('selected'), 'passed': general_mode_ok})

    # 一般模式下点击名称/赔率区域，应按单项快速注单弹窗；只打开核对，不提交。
    single_dialog_ok = False
    dialog = {'found': False}
    if first_id:
        try:
            fr.locator('#bet .item[id="%s"] .odds' % first_id).first.click()
            fr.page.wait_for_timeout(900)
            dialog = order_dialog_state(fr)
            names = dialog.get('quick_input_names') or dialog.get('input_names') or []
            single_dialog_ok = bool(dialog.get('found')) and str(first_id) in [str(x) for x in names]
            if dialog.get('found'):
                cancel_order_if_present(fr)
        except Exception as exc:
            dialog = {'found': False, 'error': str(exc)}
    out['steps'].append({'name': 'general_single_order_dialog', 'betno': first_id, 'dialog': dialog, 'passed': single_dialog_ok})

    # 切回快捷：恢复默认快捷状态。
    fr.locator('.fn-bettype[name="1"]').first.click()
    fr.page.wait_for_timeout(500)
    back = bet_state(fr)
    back_ok = str(back.get('bettype')) == '1' and back.get('normalbet') is False and not back.get('selected')
    out['steps'].append({'name': 'switch_back_quick_mode', 'bettype': back.get('bettype'), 'normalbet': back.get('normalbet'), 'selected': back.get('selected'), 'passed': back_ok})

    out['checks'] = {x['name']: bool(x.get('passed')) for x in out['steps']}
    out['passed'] = all(out['checks'].values())
    try:
        shot = OUTDIR / 'bettype-quick-general.png'
        page.screenshot(path=str(shot), full_page=True)
        out['screenshot'] = str(shot)
    except Exception as exc:
        out['screenshot_error'] = str(exc)
    return out


def history_dialog_state(fr):
    return fr.evaluate('''() => {
      const dlg=document.getElementById('dialog_historyresult');
      if(!dlg) return {found:false};
      const titles=[...dlg.querySelectorAll('.fn-changeType')].map((x,i)=>({i,index:x.getAttribute('data-index'),text:(x.innerText||'').trim(),active:x.classList.contains('active')}));
      const bodies=[...dlg.querySelectorAll('tbody')].map((b,i)=>{
        const row=b.querySelector('tr');
        const third=row?row.querySelectorAll('td')[2]:null;
        const marks=third?[...third.querySelectorAll('span.mr5')].map(x=>({text:(x.innerText||'').trim(),cls:x.className})):[] ;
        return {i,index:b.getAttribute('data-index'),hidden:b.classList.contains('hide'),row_count:b.querySelectorAll('tr').length,ball_count:row?row.querySelectorAll('.ball-pk10').length:0,marks:marks,text:row?(row.innerText||'').trim().slice(0,220):''};
      });
      return {found:true,titles:titles,bodies:bodies};
    }''')


def verify_history_filters(fr, page):
    out = {'filters': [], 'checks': {}, 'passed': False}
    close_simple_alerts(fr)
    try:
        btn = fr.locator('.btn-recent-draw.fn-history-result').first
        btn.click()
        deadline = time.time() + 5
        while time.time() < deadline and not fr.locator('#dialog_historyresult').count():
            time.sleep(0.2)
    except Exception as exc:
        out['open_error'] = str(exc)
    opened = history_dialog_state(fr) if fr.locator('#dialog_historyresult').count() else {'found': False}
    out['opened'] = opened
    if not opened.get('found'):
        out['checks']['open_history_dialog'] = False
        return out
    out['checks']['open_history_dialog'] = True

    expected_titles = ['号码', '大小', '单双', '亚冠/龙虎']
    out['checks']['filter_titles_correct'] = [x.get('text') for x in opened.get('titles', [])] == expected_titles
    for idx in range(4):
        try:
            fr.locator('#dialog_historyresult .fn-changeType[data-index="%d"]' % idx).first.click()
            fr.page.wait_for_timeout(350)
        except Exception as exc:
            out['filters'].append({'index': idx, 'passed': False, 'error': str(exc)})
            continue
        st = history_dialog_state(fr)
        bodies = st.get('bodies') or []
        visible = [b.get('index') for b in bodies if not b.get('hidden')]
        active = [x.get('index') for x in st.get('titles', []) if x.get('active')]
        body = next((b for b in bodies if str(b.get('index')) == str(idx)), {})
        semantic = False
        if idx == 0:
            semantic = body.get('ball_count') == 10
        elif idx in (1, 2):
            vals = [x.get('text') for x in body.get('marks', [])]
            allowed = set('大小') if idx == 1 else set('单双')
            semantic = len(vals) == 10 and all(v in allowed for v in vals)
        else:
            vals = [x.get('text') for x in body.get('marks', [])]
            semantic = len(vals) == 8 and vals[0].isdigit() and vals[1].startswith('冠亚') and vals[2].startswith('冠亚') and all(v in ('龙', '虎') for v in vals[3:])
        item = {'index': idx, 'title': expected_titles[idx], 'active': active, 'visible': visible, 'semantic_ok': semantic, 'body': body}
        item['passed'] = active == [str(idx)] and visible == [str(idx)] and semantic
        out['filters'].append(item)
    for item in out['filters']:
        out['checks']['filter_%d_%s' % (item['index'], item['title'])] = bool(item.get('passed'))
    try:
        shot = OUTDIR / 'history-filter-dragon.png'
        page.screenshot(path=str(shot), full_page=True)
        out['screenshot'] = str(shot)
    except Exception as exc:
        out['screenshot_error'] = str(exc)
    # 关闭近期开奖弹窗，避免遮蔽后续快选。
    try:
        close = fr.locator('.layui-layer:visible .layui-layer-close').first
        if close.count():
            close.click(force=True)
            fr.page.wait_for_timeout(300)
    except Exception:
        pass
    out['passed'] = all(out['checks'].values())
    return out


def expected_quickselect_betnos(qid, dragons):
    qid = int(qid)
    if qid in FIXED_QUICKSELECT:
        return list(FIXED_QUICKSELECT[qid])
    base = []
    for d in dragons or []:
        try:
            base.append(int(d.get('BetNo')))
        except Exception:
            pass
    if qid == 23021:
        return base
    if qid == 23022:
        return [reverse_two_side_betno(x) for x in base if reverse_two_side_betno(x)]
    return []


def wait_quick_response(recorder, qid, timeout=6):
    deadline = time.time() + timeout
    while time.time() < deadline:
        for item in recorder.quick:
            if str(item.get('quick_select_id')) == str(qid):
                return hydrate_api_item(item)
        recorder.page.wait_for_timeout(200)
    return None


def analyze_quickselect(qid, api, state_after, dialog, dragons):
    expected = expected_quickselect_betnos(qid, dragons)
    rows = (api or {}).get('rows') or []
    actual = []
    mt_mismatch = []
    odds_mismatch = []
    for row in rows:
        try:
            bn = int(row.get('BetNo'))
            actual.append(bn)
            bp = BP_BY_NO.get(bn)
            if bp:
                if int(row.get('MarketTypeId')) != int(bp['MarketTypeId']):
                    mt_mismatch.append({'BetNo': bn, 'api_markettype': row.get('MarketTypeId'), 'blueprint_markettype': bp['MarketTypeId']})
                if not numeric_close(row.get('Odds'), bp.get('Odds')):
                    odds_mismatch.append({'BetNo': bn, 'api_odds': row.get('Odds'), 'blueprint_odds': bp.get('Odds')})
        except Exception:
            continue
    selected = [int(x) for x in (state_after.get('selected') or []) if str(x).isdigit()]
    input_names = [int(x) for x in (dialog.get('input_names') or []) if str(x).isdigit()]
    checks = {
        'api_response_present': bool(api),
        'api_status_ok': bool(api) and api.get('status') == 200 and api.get('json_status') == 1,
        'api_betnos_exact_order': actual == expected,
        'api_markettype_attribution_match': not mt_mismatch,
        'api_blueprint_odds_match': not odds_mismatch,
        'visible_selection_exact': set(selected) == set(expected),
        'order_dialog_opened': bool(dialog.get('found')),
        'order_inputs_exact_order': input_names == expected,
    }
    return {
        'quick_select_id': int(qid),
        'expected_betnos': expected,
        'actual_betnos': actual,
        'api_call': api,
        'selected': selected,
        'dialog_input_names': input_names,
        'dialog_text': (dialog.get('text') or '')[:500],
        'markettype_mismatch': mt_mismatch,
        'odds_mismatch': odds_mismatch,
        'checks': checks,
        'passed': all(checks.values()),
    }


def verify_quickselects(fr, page, recorder):
    out = {'items': [], 'checks': {}, 'passed': False}
    close_simple_alerts(fr)
    wait_open_period(fr)
    state0 = bet_state(fr)
    dragons = state0.get('double_dragons') or []
    catalog = [(int(x.get('QuickSelectId')), x.get('Name')) for x in state0.get('quickselects') or []]
    out['catalog'] = catalog
    out['dragon_source_count'] = len(dragons)
    out['checks']['catalog_exact_16'] = catalog == EXPECTED_QUICKSELECT_NAMES
    screenshot_qids = {1, 9, 23021, 23022}

    for qid, name in EXPECTED_QUICKSELECT_NAMES:
        if not wait_open_period(fr, timeout=40):
            out['items'].append({'quick_select_id': qid, 'name': name, 'passed': False, 'error': '等待开盘超时'})
            continue
        cancel_order_if_present(fr)
        close_simple_alerts(fr)
        recorder.clear_quick()
        item = {'quick_select_id': qid, 'name': name, 'passed': False}
        try:
            loc = fr.locator('.fn-quickselect[name="%s"]' % qid).first
            loc.click(timeout=5000)
        except Exception as exc:
            # 若被封盘/提示层遮住，关闭后重试一次；仍失败则作为真实失败记录。
            close_simple_alerts(fr)
            try:
                loc = fr.locator('.fn-quickselect[name="%s"]' % qid).first
                loc.click(timeout=3000)
            except Exception as exc2:
                item['click_error'] = str(exc2).split('\n')[0]
        if 'click_error' not in item:
            api = wait_quick_response(recorder, qid, timeout=6)
            fr.page.wait_for_timeout(700)
            state_after = bet_state(fr)
            dialog = order_dialog_state(fr)
            item.update(analyze_quickselect(qid, api, state_after, dialog, dragons))
            if qid in screenshot_qids or not item.get('passed'):
                try:
                    shot = OUTDIR / ('quickselect-%s.png' % qid)
                    page.screenshot(path=str(shot), full_page=True)
                    item['screenshot'] = str(shot)
                except Exception as exc:
                    item['screenshot_error'] = str(exc)
            item['cancelled'] = cancel_order_if_present(fr)
            fr.page.wait_for_timeout(250)
            item['selection_cleared_after_cancel'] = not (bet_state(fr).get('selected') or [])
        out['items'].append(item)
        key = 'quickselect_%s' % qid
        out['checks'][key] = bool(item.get('passed')) and bool(item.get('selection_cleared_after_cancel'))

    out['passed'] = all(out['checks'].values())
    return out


def click_nav_and_verify(page, fr, recorder):
    results = []
    # 默认页已是 liangm；先真实点到 1to10 预置离开默认页，保证随后 liangm 也是一次真实 hash 切换。
    fr.locator('#nav a[name="1to10"]').first.click()
    page.wait_for_timeout(1200)
    wait_view_settled(fr, '1to10', timeout=6)

    for link in TAB_ORDER:
        recorder.clear_bet()
        err0 = len(recorder.pageerrors)
        bad0 = len(recorder.bad)
        nav = fr.locator('#nav a[name="%s"]' % link).first
        nav.click()
        page.wait_for_timeout(500)
        state = wait_view_settled(fr, link, timeout=8)
        page.wait_for_timeout(350)
        state = bet_state(fr)
        entry = analyze_tab(link, state, list(recorder.bet), recorder.pageerrors[err0:], recorder.bad[bad0:])
        try:
            shot = OUTDIR / ('tab-%s.png' % link)
            page.screenshot(path=str(shot), full_page=True)
            entry['screenshot'] = str(shot)
        except Exception as exc:
            entry['screenshot_error'] = str(exc)
        results.append(entry)
    return results


def summarize(result):
    def tab_ok(x):
        return bool(x.get('passed'))
    return {
        'passed': result.get('passed'),
        'tabs': {x['tab']: {'passed': x.get('passed'), 'rows': x.get('actual_row_count'), 'checks_false': sorted(k for k, v in x.get('checks', {}).items() if not v)} for x in result.get('tabs', [])},
        'bettype': result.get('bettype', {}).get('checks'),
        'history_filter': result.get('history_filter', {}).get('checks'),
        'quickselect_failed': [x.get('quick_select_id') for x in result.get('quickselects', {}).get('items', []) if not x.get('passed') or not x.get('selection_cleared_after_cancel', True)],
        'pageerrors': result.get('pageerrors'),
        'bad_responses': result.get('bad_responses'),
        'outdir': str(OUTDIR),
    }


def main():
    result = {'game_id': GAME_ID, 'base': BASE, 'started_at': time.strftime('%Y-%m-%d %H:%M:%S'), 'tabs': [], 'passed': False}
    browser = None
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
            ctx = browser.new_context(viewport={'width': 1650, 'height': 950})
            page = ctx.new_page()
            recorder = Recorder(page)
            login(page)
            fr = wait_game_ready(page)
            result['entry'] = {'page_url': page.url, 'frame_url': fr.url, 'hash': safe_eval(fr, 'location.hash')}
            result['tabs'] = click_nav_and_verify(page, fr, recorder)

            # 回到两面盘做投注类型/筛选/快选；这些功能以两面盘为标杆，因为它覆盖所有两面与龙虎行。
            fr = frame(page)
            fr.locator('#nav a[name="liangm"]').first.click()
            page.wait_for_timeout(1000)
            wait_view_settled(fr, 'liangm', timeout=8)
            result['bettype'] = verify_bettype(fr, page)
            result['history_filter'] = verify_history_filters(fr, page)
            result['quickselects'] = verify_quickselects(fr, page, recorder)

            result['pageerrors'] = list(recorder.pageerrors)
            result['console_errors'] = [x for x in recorder.console if x.get('type') == 'error' and not is_console_noise(x)]
            result['console_noise'] = [x for x in recorder.console if x.get('type') == 'error' and is_console_noise(x)]
            result['bad_responses'] = list(recorder.bad)
            parts = []
            parts.append(all(x.get('passed') for x in result['tabs']))
            parts.append(bool(result.get('bettype', {}).get('passed')))
            parts.append(bool(result.get('history_filter', {}).get('passed')))
            parts.append(bool(result.get('quickselects', {}).get('passed')))
            parts.append(not result['pageerrors'])
            parts.append(not result['console_errors'])
            parts.append(not result['bad_responses'])
            result['passed'] = all(parts)
        except Exception as exc:
            result['exception'] = str(exc)
            result['traceback'] = traceback.format_exc()
            result['passed'] = False
        finally:
            try:
                if browser:
                    browser.close()
            except Exception:
                pass
    result['finished_at'] = time.strftime('%Y-%m-%d %H:%M:%S')
    (OUTDIR / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(summarize(result), ensure_ascii=False, indent=2))
    return 0 if result.get('passed') else 1


if __name__ == '__main__':
    raise SystemExit(main())
