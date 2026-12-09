#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B10 本地验收：种入已知注单，验证代理端盈亏统计 API 与页面渲染对平。"""
import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

import local_sim_harness  # noqa: F401
ROOT = Path('/opt/workspaces/other-project')
sys.path.insert(0, str(ROOT / 'shared'))
import sim  # noqa: E402

BASE = local_sim_harness.base_url('agent')
OUT = ROOT / 'capture-evidence/local-verification/agent-stat-b10'
OUT.mkdir(parents=True, exist_ok=True)


def http_json(path):
    with urllib.request.urlopen(BASE + path, timeout=8) as r:
        return json.loads(r.read().decode('utf-8'))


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
    page.wait_for_timeout(700)
    page.fill('input[name=account]', 'zzkk688888')
    page.fill('input[name=password]', 'x')
    page.click('#btn_submit')
    page.wait_for_timeout(2800)
    for _ in range(5):
        if not page.locator('.layui-layer:visible').count():
            break
        btn = page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first
        if btn.count():
            btn.click(force=True)
        page.wait_for_timeout(300)
    if page.locator('.fn-agree').count():
        page.locator('.fn-agree').first.click(force=True)
        page.wait_for_timeout(1800)


def num(text):
    m = re.search(r'-?[\d,]+(?:\.\d+)?', text or '')
    return float(m.group(0).replace(',', '')) if m else None


def main():
    backups = {}
    for fp in (sim.STATE_FILE, sim.BETS_FILE):
        backups[fp] = open(fp, 'rb').read()
    result = {'passed': False, 'checks': {}, 'api': {}, 'dom': {}, 'errors': []}
    try:
        info = sim.period_info(game_id=2001)
        period = str(info['period_no'])
        state = sim._state()
        state['open'] = True
        state['paused'] = False
        fin = state.setdefault('finance', {})
        fin['stat_share_rate'] = 0.05
        sim._save_json(sim.STATE_FILE, state)
        rows = [
            {'BetId': 910101, 'GameId': 2001, 'GameName': '英国赛车', 'PeriodNo': period,
             'BetNo': 201101, 'BetNoFullName': '冠军 1', 'BetMoney': 100, 'Odds': 9.0,
             'BetTime': time.strftime('%Y-%m-%d %H:%M:%S'), 'Account': 'huiyuan111',
             'IsCancel': False, 'SettleStatus': 0, 'MemberReturnWaterRate': 1},
            {'BetId': 910102, 'GameId': 2001, 'GameName': '英国赛车', 'PeriodNo': period,
             'BetNo': 201101, 'BetNoFullName': '冠军 1', 'BetMoney': 50, 'Odds': 10.0,
             'BetTime': time.strftime('%Y-%m-%d %H:%M:%S'), 'Account': 'huiyuan111',
             'IsCancel': False, 'SettleStatus': 0, 'MemberReturnWaterRate': 1},
            {'BetId': 910103, 'GameId': 2001, 'GameName': '英国赛车', 'PeriodNo': period,
             'BetNo': 201102, 'BetNoFullName': '冠军 2', 'BetMoney': 30, 'Odds': 9.5,
             'BetTime': time.strftime('%Y-%m-%d %H:%M:%S'), 'Account': 'huiyuan111',
             'IsCancel': False, 'SettleStatus': 0},
            {'BetId': 910104, 'GameId': 2001, 'GameName': '英国赛车', 'PeriodNo': period,
             'BetNo': 200103, 'BetNoFullName': '冠亚和 3', 'BetMoney': 20, 'Odds': 40.0,
             'BetTime': time.strftime('%Y-%m-%d %H:%M:%S'), 'Account': 'huiyuan111',
             'IsCancel': False, 'SettleStatus': 0},
            {'BetId': 910105, 'GameId': 2001, 'GameName': '英国赛车', 'PeriodNo': period,
             'BetNo': 201101, 'BetNoFullName': '冠军 1', 'BetMoney': 40, 'Odds': 9.0,
             'BetTime': time.strftime('%Y-%m-%d %H:%M:%S'), 'OperatorAccount': 'zzkk688888',
             'SellAccount': 'company', 'HandicapName': 'A', 'BetWayName': '后台补货',
             'IsSell': True, 'IsCancel': False, 'SettleStatus': 0, 'MemberReturnWaterRate': 0.5},
        ]
        sim._save_json(sim.BETS_FILE, rows)

        api = http_json('/Stat/GetBetData?marketTypeIds=2011&link=1')
        sell_bare = http_json('/Stat/SellDetailInitial')
        result['api']['get_bet_data'] = api
        result['api']['sell_detail_bare'] = sell_bare
        data = api['Data']
        stat_rows = {int(r['BetNo']): r for r in data['Datas']}
        expected_api = {
            'row_count': sorted(stat_rows) == [201101, 201102],
            'bet_count': stat_rows.get(201101, {}).get('BetCount') == 2,
            'bet_money': stat_rows.get(201101, {}).get('BetMoney') == 150.0,
            'risk_money': stat_rows.get(201101, {}).get('RiskMoney') == 7.5,
            'water_money': stat_rows.get(201101, {}).get('WaterMoney') == -1.5,
            'max_loss': stat_rows.get(201101, {}).get('MaxLoss') == 70.0,
            'pre_profit': stat_rows.get(201102, {}).get('PreProfitMoney') == -6.75,
            'sum_money': data.get('SumMoney') == [180.0, 0.0, 20.0],
            'sell_bare_error': sell_bare == {'Status': 2, 'Data': '传入的期号错误：0'},
        }
        result['checks'].update(expected_api)

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
            page = browser.new_page(viewport={'width': 1500, 'height': 950}, ignore_https_errors=True)
            console_errors = []
            pageerrors = []
            bad = []
            failed_requests = []
            stat_hits = []
            page.on('console', lambda m: console_errors.append(m.text) if m.type == 'error' else None)
            page.on('requestfailed', lambda req: failed_requests.append({'url': req.url, 'failure': req.failure}))
            page.on('pageerror', lambda e: pageerrors.append(str(e)))
            def on_response(resp):
                if resp.url.startswith(BASE) and resp.status >= 400:
                    bad.append({'status': resp.status, 'url': resp.url})
                if resp.url.startswith(BASE) and '/Stat/' in resp.url:
                    item = {'url': resp.url, 'status': resp.status}
                    try:
                        item['json'] = resp.json()
                    except Exception:
                        pass
                    stat_hits.append(item)
            page.on('response', on_response)
            login(page)
            nav = page.locator('#nav a', has_text='盈亏统计').first
            nav.click(force=True)
            page.wait_for_timeout(4500)
            fr = next((f for f in page.frames if f.name == 'ifr_main'), None)
            if fr is None:
                raise RuntimeError('ifr_main missing')
            # shell 导航如果只是容器 hash，补一次游戏内 stat.stat；这仍属于同一页面内的只读导航。
            state0 = fr.evaluate('''()=>({hash:location.hash,hasStat:!!document.querySelector('#liability'),text:document.body.innerText.slice(0,300)})''')
            if not state0.get('hasStat'):
                fr.evaluate('''()=>window.G && G.util && G.util.setHash('#!stat.stat?marketTypeIds=2011&link=1')''')
                page.wait_for_timeout(3000)
            dom = fr.evaluate('''()=>({
                hash:location.hash,
                rows:Array.from(document.querySelectorAll('#bd_stat_body tr.betnos')).map(tr=>({
                    id:tr.id, cells:Array.from(tr.cells).map(td=>(td.innerText||'').trim())
                })),
                sums:Array.from(document.querySelectorAll('.subnav .summoney')).map(e=>(e.innerText||'').trim()),
                templateError:document.body.innerText.includes('Template Error'),
                bodyText:document.body.innerText.slice(0,1000)
            })''')
            result['dom'] = dom
            page.screenshot(path=str(OUT / 'stat-page.png'), full_page=True)
            fr.evaluate('''()=>window.G && G.util && G.util.setHash('#!stat.detail?MarketTypeIds=2011&PeriodNo=%s&TodayProfit=0')''' % period)
            page.wait_for_timeout(3000)
            detail_dom = fr.evaluate('''()=>({
                hash:location.hash,
                rows:Array.from(document.querySelectorAll('#tbody tr[id]')).map(tr=>({
                    id:tr.id, cells:Array.from(tr.cells).map(td=>(td.innerText||'').trim())
                })),
                templateError:document.body.innerText.includes('Template Error'),
                bodyText:document.body.innerText.slice(0,1000)
            })''')
            result['detail_dom'] = detail_dom
            page.screenshot(path=str(OUT / 'stat-detail-page.png'), full_page=True)
            result['browser'] = {
                'console_errors': console_errors,
                'pageerrors': pageerrors,
                'bad_responses': bad,
                'failed_requests': failed_requests,
                'stat_hits': stat_hits,
            }
            browser.close()

        rows_dom = {x['id']: x['cells'] for x in result['dom'].get('rows', [])}
        row1 = rows_dom.get('201101', [])
        row2 = rows_dom.get('201102', [])
        sums = [num(x) for x in result['dom'].get('sums', [])]
        detail_rows = result.get('detail_dom', {}).get('rows', [])
        detail_row = detail_rows[0]['cells'] if detail_rows else []
        app_console_errors = [x for x in result['browser']['console_errors'] if 'ERR_NAME_NOT_RESOLVED' not in x]
        result['checks'].update({
            'rendered_rows': sorted(rows_dom) == ['201101', '201102'],
            'rendered_name_count_stake': len(row1) >= 4 and '冠军 1' in row1[1] and num(row1[2]) == 2 and num(row1[3]) == 150,
            'rendered_second_stake': len(row2) >= 4 and num(row2[3]) == 30,
            'rendered_sums': sums[:3] == [180.0, 0.0, 20.0],
            'no_template_error': not result['dom'].get('templateError'),
            'no_pageerror': not result['browser']['pageerrors'],
            'no_console_error': not app_console_errors,
            'no_bad_response': not result['browser']['bad_responses'],
            'detail_rendered': len(detail_rows) == 1 and detail_row[0] == '910105' and detail_row[1] == '后台补货' and '冠军 1' in detail_row[2] and num(detail_row[7]) == 40,
            'detail_no_template_error': not result.get('detail_dom', {}).get('templateError'),
        })
        result['passed'] = all(result['checks'].values())
    except Exception as e:
        result['errors'].append(repr(e))
    finally:
        for fp, data in backups.items():
            tmp = fp + '.verifyrestore'
            with open(tmp, 'wb') as f:
                f.write(data)
            os.replace(tmp, fp)
    (OUT / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'passed': result['passed'], 'checks': result['checks'], 'errors': result['errors'], 'out': str(OUT)}, ensure_ascii=False, indent=2))
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
