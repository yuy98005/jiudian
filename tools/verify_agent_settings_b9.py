#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B9 本地代理端 setting.oddsreduce2 / setting.sell 九游戏渲染验证。

验证目标：
1. server.py 按 game<gid> → typeN → 通用目录的优先级分发 mock；
2. 当前 Level=2 persona 菜单只显示“自动跳水设置”，不显示补货设定；
3. oddsreduce2/sell API 返回真实成功 schema 并可被原站模板渲染；
4. 全程只读，不点击提交/修改。
证据落 capture-evidence/local-verification/agent-settings-b9/。
"""
import json
import sys
import time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from playwright.sync_api import sync_playwright

import local_sim_harness  # noqa: F401
ROOT = Path('/opt/workspaces/other-project')
OUTDIR = ROOT / 'capture-evidence/local-verification/agent-settings-b9'
OUTDIR.mkdir(parents=True, exist_ok=True)
BASE = local_sim_harness.base_url('agent')
GAMES = [2001, 2002, 2003, 2102, 2103, 2202, 2203, 2300, 2301]
MODULES = {
    'oddsreduce2': {
        'hash': 'setting.oddsreduce2?link=oddsreduce2',
        'api': '/SettingSubCompanyOddsReduce/GetSubCompanySettingOddsReduce',
        'mock': 'SettingSubCompanyOddsReduce/GetSubCompanySettingOddsReduce.json',
        'module_selector': '[name=module]#oddsreduce',
    },
    'sell': {
        'hash': 'setting.sell|sell?link=sell',
        'api': '/SettingSell/GetSettingSellData',
        'mock': 'SettingSell/GetSettingSellData.json',
        'module_selector': '[name=module]#sell',
    },
}
TYPE_BY_GAME = {2001: 1, 2002: 1, 2003: 1, 2102: 2, 2103: 2, 2202: 3, 2203: 3, 2300: 4, 2301: 4}


def login(page):
    page.goto(BASE + '/')
    page.fill('input[name=SafeCode]', 'x')
    page.eval_on_selector('form[action="/App/TestSpeed"]','f=>f.removeAttribute("target")');page.click('input[type=submit]')
    page.wait_for_timeout(450)
    if page.locator('.fn-line-type[name="0"]').count():
        page.click('.fn-line-type[name="0"]')
        page.wait_for_timeout(200)
    if page.locator('.fn-device-type[name="0"]').count():
        page.click('.fn-device-type[name="0"]')
        page.wait_for_timeout(250)
    page.locator('a.url').first.click()
    page.wait_for_timeout(550)
    page.fill('input[name=account]', 'zzkk688888')
    page.fill('input[name=password]', 'x')
    page.click('#btn_submit')
    page.wait_for_timeout(2400)
    if page.locator('.fn-agree').count():
        page.locator('.fn-agree').first.click(force=True)
        page.wait_for_timeout(1200)
    for _ in range(4):
        if not page.locator('.layui-layer:visible').count():
            break
        page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True)
        page.wait_for_timeout(250)


def main_frame(page):
    return next((f for f in page.frames if f.name == 'ifr_main'), None)


def frame_game_id(fr):
    if not fr:
        return 0
    try:
        q = parse_qs(urlsplit(fr.url).query)
        return int((q.get('GameId') or [0])[0])
    except Exception:
        return 0


def switch_game(page, gid):
    fr = main_frame(page)
    if frame_game_id(fr) == gid:
        return fr
    selector = '#lottery_list .item[gameid="%d"]' % gid
    if not page.locator(selector).count():
        raise RuntimeError('shell game item missing: %d' % gid)
    page.eval_on_selector(selector, 'e=>window.jQuery?window.jQuery(e).click():e.click()')
    deadline = time.time() + 8
    while time.time() < deadline:
        fr = main_frame(page)
        if frame_game_id(fr) == gid:
            page.wait_for_timeout(1300)
            return main_frame(page)
        page.wait_for_timeout(180)
    raise RuntimeError('game frame did not switch to %d; current=%s' % (gid, main_frame(page).url if main_frame(page) else 'missing'))


def expected_mock(gid, key):
    rel = MODULES[key]['mock']
    for fp in ((ROOT / ('daxin-agent/mock/data/game%d' % gid)) / rel,
               (ROOT / ('daxin-agent/mock/data/type%d' % TYPE_BY_GAME[gid])) / rel,
               ROOT / 'daxin-agent/mock/data' / rel):
        if fp.exists():
            return json.loads(fp.read_text(encoding='utf-8')), str(fp)
    return None, ''


def capture_api(responses, api_path, since):
    rows = [r for r in responses if r['seq'] >= since and api_path in r['url']]
    if not rows:
        return None, None
    row = rows[-1]
    try:
        return row['json'], row
    except Exception:
        return None, row


def wait_module_rendered(page, key, timeout=9):
    """等原站模块 AJAX+template 渲染完成；冷启动首个模块可能超过固定 2.4 秒。"""
    selector = MODULES[key]['module_selector']
    deadline = time.time() + timeout
    while time.time() < deadline:
        fr = main_frame(page)
        if fr:
            try:
                if fr.locator(selector).count() > 0:
                    page.wait_for_timeout(500)
                    return True
            except Exception:
                pass
        page.wait_for_timeout(180)
    return False


def evaluate_module(fr, key, api):
    info = fr.evaluate("""(sel)=>{
      const txt=document.body?document.body.innerText:'';
      const visible=[...document.querySelectorAll('.aside .menu .item')].filter(e=>getComputedStyle(e).display!='none').map(e=>(e.innerText||'').trim());
      return {
        module_count: document.querySelectorAll(sel).length,
        template_error: txt.includes('Template Error') || txt.includes('Template error'),
        body_len: txt.length,
        body_start: txt.slice(0,240),
        visible_menu: visible,
        hash: location.hash,
      }
    }""", MODULES[key]['module_selector'])
    data = (api or {}).get('Data') if isinstance(api, dict) else {}
    if key == 'oddsreduce2' and isinstance(data, dict):
        info['main_rows'] = fr.locator('#oddsreduce [data-marketcategoryid]').count()
        info['detail_rows'] = fr.locator('#oddsreduce [data-typeid]').count()
        info['sync_checkboxes'] = fr.locator('#oddsreduce input[name=SyncGameIds]').count()
        info['sync_labels'] = fr.eval_on_selector_all('#oddsreduce input[name=SyncGameIds]', "es=>es.map(e=>({value:e.value,label:(e.parentElement.innerText||'').trim()}))")
        info['expected_main_len'] = len(data.get('Main') or [])
        info['expected_sync_len'] = len(data.get('SyncGameList') or [])
        if data.get('Main'):
            want = str(data['Main'][0].get('HoldMoney'))
            got = fr.locator('#oddsreduce [data-marketcategoryid] input[name=HoldMoney]').first.get_attribute('value') if info['main_rows'] else None
            info['first_main_holdmoney'] = {'want': want, 'got': got, 'match': want == got}
    elif key == 'sell' and isinstance(data, dict):
        rows = data.get('SettingSellData') or []
        info['sell_rows'] = fr.locator('#sell tbody.hover tr').count()
        info['expected_sell_len'] = len(rows)
        if rows:
            want = str(rows[0].get('SettingValue'))
            got = fr.locator('#sell input[name=SettingValue]').first.get_attribute('value') if fr.locator('#sell input[name=SettingValue]').count() else None
            info['first_setting_value'] = {
                'want': want, 'got': got,
                'match': _numeric_values_match(want, got),
            }
    return info


def _numeric_values_match(want, got):
    """Numeric inputs can serialize 0 as 0 or 0.0; compare values, not spelling."""
    try:
        return abs(float(want) - float(got)) < 1e-9
    except (TypeError, ValueError):
        return str(want) == str(got)


def check_result(gid, key, api, api_row, expected, expected_fp, ui):
    failures = []
    if not api_row:
        failures.append('api_response_missing')
    elif api_row.get('status') != 200:
        failures.append('api_http_%s' % api_row.get('status'))
    if not isinstance(api, dict) or api.get('Status') != 1 or not api.get('Data'):
        failures.append('api_not_success_schema')
    if expected is not None and api != expected:
        failures.append('api_not_selected_mock_file')
    if expected is None:
        failures.append('mock_file_missing')
    if not ui.get('module_count'):
        failures.append('module_not_rendered')
    if ui.get('template_error'):
        failures.append('template_error')
    menu = ui.get('visible_menu') or []
    if not any('自动跳水设置' in x for x in menu):
        failures.append('oddsreduce2_menu_missing')
    if any('补货设定' in x for x in menu):
        failures.append('sell_menu_should_be_hidden_for_level2_isallowsell0')
    if key == 'oddsreduce2':
        if ui.get('main_rows', 0) < 1 or ui.get('detail_rows', 0) < 1:
            failures.append('oddsreduce2_rows_empty')
        if ui.get('sync_checkboxes') != ui.get('expected_sync_len'):
            failures.append('sync_count_mismatch')
        fm = ui.get('first_main_holdmoney') or {}
        if not fm.get('match'):
            failures.append('first_main_holdmoney_mismatch')
    if key == 'sell':
        if ui.get('sell_rows', 0) < 1:
            failures.append('sell_rows_empty')
        # allSellType 操作行也落在同一 tbody，允许行数 >= 数据行数；关键是第一项输入值一致。
        fv = ui.get('first_setting_value') or {}
        if not fv.get('match'):
            failures.append('first_setting_value_mismatch')
    return failures


def main():
    result = {'base': BASE, 'games': {}, 'errors': [], 'started_at': time.strftime('%Y-%m-%d %H:%M:%S')}
    responses = []
    seq = {'n': 0}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
        ctx = browser.new_context(viewport={'width': 1650, 'height': 950})
        page = ctx.new_page()
        page.on('pageerror', lambda e: result['errors'].append(str(e)))

        def on_response(r):
            if '/Setting' not in r.url:
                return
            seq['n'] += 1
            row = {'seq': seq['n'], 'url': r.url, 'status': r.status}
            try:
                row['json'] = r.json()
            except Exception as e:
                row['json_error'] = str(e)[:160]
            responses.append(row)
        page.on('response', on_response)

        login(page)
        # 先按真实用户路径点顶部“系统设置”，让 shell 进入 setting 上下文；
        # 仅改 iframe hash 会让 DOM 验证通过但整屏截图仍停留在首页公告。
        page.locator('text=系统设置').first.click(timeout=2500)
        page.wait_for_timeout(1600)
        for gid in GAMES:
            game_out = {}
            result['games'][str(gid)] = game_out
            # shell 切游戏可能把上一个 setting hash 带入新 iframe 并自动发 API；
            # 第一模块必须从切游戏前开始记账，否则会误判 api_response_missing。
            switch_since = seq['n']
            try:
                fr = switch_game(page, gid)
            except Exception as e:
                game_out['fatal'] = str(e)
                continue
            game_out['frame_url'] = fr.url
            for key in ('oddsreduce2', 'sell'):
                since = switch_since if key == 'oddsreduce2' else seq['n']
                fr = main_frame(page)
                try:
                    fr.evaluate('k => window.G && G.util && G.util.setHash("#!"+k)', MODULES[key]['hash'])
                    wait_module_rendered(page, key)
                    page.wait_for_timeout(900)
                    fr = main_frame(page)
                    api, api_row = capture_api(responses, MODULES[key]['api'], since)
                    expected, expected_fp = expected_mock(gid, key)
                    ui = evaluate_module(fr, key, api)
                    failures = check_result(gid, key, api, api_row, expected, expected_fp, ui)
                    shot = OUTDIR / ('game%d-%s.png' % (gid, key))
                    shot_error_text = ''
                    try:
                        page.screenshot(path=str(shot))
                    except Exception as shot_error:
                        shot_error_text = repr(shot_error)
                        shot = None
                    game_out[key] = {
                        'passed': not failures,
                        'failures': failures,
                        'api_url': api_row.get('url') if api_row else '',
                        'api_status': api_row.get('status') if api_row else None,
                        'mock_file': expected_fp,
                        'ui': ui,
                        'screenshot': str(shot) if shot else '',
                        'screenshot_error': shot_error_text,
                    }
                except Exception as e:
                    game_out[key] = {'passed': False, 'failures': ['exception'], 'exception': repr(e)}
        browser.close()
    total = 0
    passed = 0
    for g in result['games'].values():
        for key in ('oddsreduce2', 'sell'):
            if key in g:
                total += 1
                passed += 1 if g[key].get('passed') else 0
    result['summary'] = {'total': total, 'passed': passed, 'failed': total - passed}
    (OUTDIR / 'summary.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result['summary'], ensure_ascii=False))
    if result['summary']['failed']:
        for gid, g in result['games'].items():
            for key in ('oddsreduce2', 'sell'):
                row = g.get(key)
                if row and not row.get('passed'):
                    print('FAIL', gid, key, ','.join(row.get('failures') or []), row.get('exception', ''))
    return 1 if result['summary']['failed'] or result['errors'] else 0


if __name__ == '__main__':
    sys.exit(main())
