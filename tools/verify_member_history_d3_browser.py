#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""D3：会员 PC 2001 账户历史/报表浏览器端到端验收。

隔离状态种入已知注单后，按真实用户路径登录会员 shell -> 账户历史 ->
游戏过滤 -> 日期汇总 -> 按期数 -> 注单明细。API 数值与注单逐字段对账，
DOM 必须显示同一批关键数值；betprint 按真实上游 404 验收。

证据输出：capture-evidence/local-verification/member-history-d3/
"""
import datetime
import hashlib
import json
import time
import traceback
import urllib.parse
from pathlib import Path

from playwright.sync_api import sync_playwright

import local_sim_harness  # noqa: F401
import sim  # noqa: E402

ROOT = local_sim_harness.ROOT
OUTDIR = ROOT / 'capture-evidence/local-verification/member-history-d3'
OUTDIR.mkdir(parents=True, exist_ok=True)
BASE = local_sim_harness.base_url('member')
UPSTREAM_404_SHA256 = '80336972220ab12c30531bf3c2141dd7f03c4a39d3a342136cd735a6a0e19da1'
API_MARKERS = ('/App/GetHistory', '/Member/GetBetDateSummary', '/Member/GetBetPeriodSummary', '/Member/GetBetDateDetail')


def read_num(text):
    try:
        return float(str(text).replace(',', '').strip())
    except Exception:
        return None


def seed_fixture():
    lt = time.localtime()
    today = datetime.date(lt.tm_year, lt.tm_mon, lt.tm_mday)
    monday = today - datetime.timedelta(days=today.weekday())
    date1 = monday.isoformat()
    date2 = (monday + datetime.timedelta(days=1)).isoformat()
    p1 = date1.replace('-', '') + '001'
    p2 = date1.replace('-', '') + '002'
    p3 = date1.replace('-', '') + '003'
    p4 = date2.replace('-', '') + '001'

    def row(bet_id, game_id, period, dt, bet_money, odds, settle, result_money, profit_money, water, account='huiyuan111'):
        return {
            'BetId': bet_id, 'GameId': game_id, 'GameName': sim.game_config(game_id)['GameName'],
            'EventName': sim.game_config(game_id)['GameName'], 'Account': account,
            'PeriodNo': period, 'HandicapName': 'A盘', 'HandicapId': 1,
            'BetNo': 200201, 'BetNoFullName': '冠亚和 大', 'BetNoName': '冠亚和 大',
            'Odds': odds, 'BetMoney': bet_money, 'BetTime': dt + ' 10:00:00',
            'BetStatus': 1, 'IsCancel': False, 'FailReason': '', 'ChildItem': [],
            'SettleStatus': settle, 'ResultStatus': '赢' if result_money else ('-' if settle == 0 else '输'),
            'ResultMoney': result_money, 'MemberProfitMoney': profit_money,
            'MemberReturnWaterRate': 0.865, 'MemberWaterRate': 0.865, 'MemberWaterMoney': water,
            'MemberNetProfitMoney': round(profit_money + water, 2),
            'TotalBetMoney': bet_money,
        }

    rows = [
        row(910101, 2001, p1, date1, 10.0, 2.5, 1, 25.0, 15.0, 0.09),
        row(910102, 2001, p1, date1, 4.0, 2.0, 1, 0.0, -4.0, 0.03),
        row(910103, 2001, p2, date1, 6.0, 1.5, 1, 9.0, 3.0, 0.05),
        row(910104, 2002, date1.replace('-', '') + '009', date1, 100.0, 2.0, 1, 200.0, 100.0, 0.80),
        row(910105, 2001, p3, date1, 7.0, 2.0, 2, 7.0, 0.0, 0.0),
        row(910106, 2001, p4, date2, 8.0, 2.0, 1, 0.0, -8.0, 0.07),
        row(910107, 2001, p1, date1, 999.0, 2.0, 1, 0.0, -999.0, 9.99, account='othermember'),
    ]
    rows[4]['IsCancel'] = True
    rows[4]['ResultStatus'] = '注销'
    sim._save_json(sim.BETS_FILE, rows)
    return {'date1': date1, 'date2': date2, 'p1': p1, 'p2': p2, 'p3': p3, 'p4': p4, 'rows': rows}


def parse_url(url):
    return dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query, keep_blank_values=True))


class Recorder(object):
    def __init__(self, page):
        self.api = []
        self.pageerrors = []
        self.console_errors = []
        self.bad = []
        page.on('pageerror', lambda e: self.pageerrors.append(str(e)))
        page.on('console', lambda m: self.console_errors.append({'text': m.text, 'location': m.location}) if m.type == 'error' else None)
        page.on('response', self._response)

    def _response(self, response):
        url = response.url
        if not url.startswith(BASE):
            return
        if response.status >= 400 and 'favicon' not in url:
            self.bad.append({'url': url, 'status': response.status})
        if any(x in url for x in API_MARKERS):
            self.api.append({'url': url, 'status': response.status, 'params': parse_url(url), '_response': response, 'time': time.time()})

    def hydrate(self, marker, predicate=None, timeout=5):
        deadline = time.time() + timeout
        while time.time() < deadline:
            candidates = [x for x in self.api if marker in x['url'] and (predicate is None or predicate(x))]
            if candidates:
                item = candidates[-1]
                if '_json' not in item:
                    try:
                        item['_json'] = item['_response'].json()
                    except Exception as exc:
                        item['_json_error'] = str(exc).split('\n')[0]
                    item.pop('_response', None)
                return item
            time.sleep(0.15)
        return None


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


def wait_module(page, module_id, timeout=8):
    deadline = time.time() + timeout
    while time.time() < deadline:
        fr = frame(page)
        if fr:
            try:
                if fr.evaluate('(mid)=>!!document.getElementById(mid)', module_id):
                    return fr
            except Exception:
                pass
        time.sleep(0.25)
    raise TimeoutError('等待模块 %s 超时' % module_id)


def rows_text(fr, selector):
    return fr.locator(selector).all_inner_texts()

def save_screenshot(page, path):
    try:
        page.screenshot(path=str(path), full_page=True, timeout=8000)
        return None
    except Exception as exc:
        return str(exc).splitlines()[0]


def assert_true(row, cond, message):
    if not cond:
        row['result'] = 'failed'
        row.setdefault('failures', []).append(message)


def main():
    fixture = seed_fixture()
    date1, p1 = fixture['date1'], fixture['p1']
    result = {
        'ticket': 'D3', 'started': time.strftime('%Y-%m-%d %H:%M:%S'), 'base': BASE,
        'isolation': local_sim_harness.isolation_info(), 'fixture': fixture,
        'steps': [], 'result': 'passed', 'failures': [],
    }
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
        page = browser.new_page(viewport={'width': 1500, 'height': 950})
        rec = Recorder(page)
        try:
            login(page)
            page.locator('#nav a[href="#!history"]').first.click(timeout=5000)
            fr = wait_module(page, 'history')
            page.wait_for_timeout(600)

            # 真实点击游戏过滤 2001；验证历史首页 API 与 DOM 关键汇总。
            fr.locator('#game_list span.item[id="2001"]').click(timeout=5000)
            hist_api = rec.hydrate(
                '/App/GetHistory',
                lambda x: next((v for k, v in x.get('params', {}).items() if k.lower() == 'gameid'), '') == '2001',
            )
            if hist_api is None:
                hist_api = rec.hydrate('/App/GetHistory')
            page.wait_for_timeout(500)
            home_rows = rows_text(fr, '#wrap_data table tbody tr')
            home_step = {'name': 'history_home_2001', 'api': hist_api, 'dom_rows': home_rows, 'result': 'passed', 'failures': []}
            # The initial API deliberately returns the all-game history. The real
            # game filter updates the already-rendered table client-side.
            expected = {'BetCount': 5, 'BetMoney': 127.0, 'WaterMoney': 0.97, 'ProfitMoney': 114.97}
            hrow = None
            try:
                for r in (hist_api or {}).get('_json', {}).get('Data', {}).get('BetHistory', []):
                    if r.get('Date') == date1:
                        hrow = r
                for k, v in expected.items():
                    assert_true(home_step, hrow and abs(float(hrow.get(k) or 0) - v) < 0.001, '首页 %s 期望 %s 实际 %r' % (k, v, hrow))
                assert_true(home_step, (hist_api or {}).get('params', {}).get('gameid') == '',
                            '初始历史 API 应为全游戏数据，实际参数 %r' % ((hist_api or {}).get('params') or {}))
                date_line = next((x for x in home_rows if date1 in x), '')
                cols = [c.strip() for c in date_line.split('\t')]
                # 真实前端首页模板使用 format_value_general 且未传小数位，退水按上游行为整数舍入；
                # 精确小数由 API 与日期/明细页的 format_mathround:2 对账，不能把上游舍入误当业务错误。
                expected_cols = ['4', '27', '0', '14']
                assert_true(home_step, len(cols) >= 5 and cols[1:5] == expected_cols,
                            '首页 DOM 数值列期望 %s 实际 %r' % (expected_cols, cols[1:5]))
                home_step['dom_display_note'] = '初始 API 为全游戏数据；点击 2001 后 DOM 过滤到 4 笔/27 元，退水按 0 位显示'
            except Exception as exc:
                assert_true(home_step, False, '首页对账异常: %s' % exc)
            shot = OUTDIR / '01-history-home.png'
            home_step['screenshot_error'] = save_screenshot(page, shot)
            home_step['screenshot'] = str(shot.relative_to(ROOT))
            result['steps'].append(home_step)

            # 点击模板真实生成的日期链接 -> 日期汇总。
            href = '#!history.date?date=%s&SettleStatus=1&gameid=2001' % date1
            fr.locator('a[href="%s"]' % href).first.click(timeout=5000)
            fr = wait_module(page, 'history_date')
            date_api = rec.hydrate('/Member/GetBetDateSummary', lambda x: x.get('params', {}).get('date') == date1)
            page.wait_for_timeout(400)
            date_rows = rows_text(fr, '#tbody tr')
            date_step = {'name': 'history_date_summary', 'api': date_api, 'dom_rows': date_rows, 'result': 'passed', 'failures': []}
            try:
                groups = {(r.get('SettleStatus'), r.get('GameId')): r for r in (date_api or {}).get('_json', {}).get('Data', {}).get('Data', [])}
                grow = groups.get((1, 2001))
                for k, v in {'BetCount': 3, 'BetMoney': 20.0, 'ResultMoney': 14.0, 'WaterMoney': 0.17, 'ProfitMoney': 14.17}.items():
                    assert_true(date_step, grow and abs(float(grow.get(k) or 0) - v) < 0.001, '日期汇总 %s 期望 %s 实际 %r' % (k, v, grow))
                line2001 = next((x for x in date_rows if '英国赛车' in x), '')
                for token in ('3', '20', '14', '0.17', '14.17'):
                    assert_true(date_step, token in line2001, '日期页 DOM 行缺少关键数值 %s: %r' % (token, line2001))
            except Exception as exc:
                assert_true(date_step, False, '日期汇总对账异常: %s' % exc)
            shot = OUTDIR / '02-history-date.png'
            date_step['screenshot_error'] = save_screenshot(page, shot)
            date_step['screenshot'] = str(shot.relative_to(ROOT))
            result['steps'].append(date_step)

            # 点击“按期数查看” -> 期号汇总。
            fr.locator('a[href*="history.period"][href*="gameid=2001"]').first.click(timeout=5000)
            fr = wait_module(page, 'history_period')
            period_api = rec.hydrate('/Member/GetBetPeriodSummary', lambda x: x.get('params', {}).get('date') == date1)
            page.wait_for_timeout(400)
            period_rows = rows_text(fr, '#tbody tr')
            period_step = {'name': 'history_period_summary', 'api': period_api, 'dom_rows': period_rows, 'result': 'passed', 'failures': []}
            try:
                pdata = (period_api or {}).get('_json', {}).get('Data', {})
                assert_true(period_step, pdata.get('RecordCount') == 2, '期号分组数期望 2 实际 %r' % pdata.get('RecordCount'))
                assert_true(period_step, abs(float(pdata.get('TotalBetMoney') or 0) - 20.0) < 0.001, '期号总下注期望 20 实际 %r' % pdata.get('TotalBetMoney'))
                byp = {str(r.get('PeriodNo')): r for r in pdata.get('Data', [])}
                assert_true(period_step, byp.get(p1, {}).get('BetCount') == 2, '期号 %s 注数期望 2 实际 %r' % (p1, byp.get(p1)))
                assert_true(period_step, any(p1 in x and '2' in x for x in period_rows), '期号页 DOM 未显示 %s 两行注单分组' % p1)
                assert_true(period_step, abs(float(pdata.get('TotalMemberProfitMoney') or 0) - 14.17) < 0.001, '期号总盈亏期望 14.17 实际 %r' % pdata.get('TotalMemberProfitMoney'))
                assert_true(period_step, abs(float(byp.get(p1, {}).get('ProfitMoney') or 0) - 11.12) < 0.001, '期号 %s 盈亏期望 11.12 实际 %r' % (p1, byp.get(p1)))
            except Exception as exc:
                assert_true(period_step, False, '期号汇总对账异常: %s' % exc)
            shot = OUTDIR / '03-history-period.png'
            period_step['screenshot_error'] = save_screenshot(page, shot)
            period_step['screenshot'] = str(shot.relative_to(ROOT))
            result['steps'].append(period_step)

            # 点击期号 -> 注单明细，验证两行注单和小计/总计。
            fr.locator('a[href*="history.detail"][href*="period=%s"]' % p1).first.click(timeout=5000)
            fr = wait_module(page, 'history_detail')
            detail_api = rec.hydrate('/Member/GetBetDateDetail', lambda x: x.get('params', {}).get('period') == p1)
            page.wait_for_timeout(400)
            detail_rows = rows_text(fr, '#dataListTbody tr')
            detail_step = {'name': 'history_detail', 'api': detail_api, 'dom_rows': detail_rows, 'result': 'passed', 'failures': []}
            try:
                ddata = (detail_api or {}).get('_json', {}).get('Data', {})
                ids = [r.get('BetId') for r in ddata.get('DataList', [])[:-2]]
                assert_true(detail_step, ids == [910101, 910102], '明细 BetId 期望 [910101,910102] 实际 %r' % ids)
                assert_true(detail_step, ddata.get('RecordCount') == 2, '明细 RecordCount 期望 2 实际 %r' % ddata.get('RecordCount'))
                for token in ('910101', '910102', '15.09', '-3.97', '11.12', '0.865%'):
                    assert_true(detail_step, any(token in x for x in detail_rows), '明细 DOM 缺少关键值 %s' % token)
            except Exception as exc:
                assert_true(detail_step, False, '注单明细对账异常: %s' % exc)
            shot = OUTDIR / '04-history-detail.png'
            detail_step['screenshot_error'] = save_screenshot(page, shot)
            detail_step['screenshot'] = str(shot.relative_to(ROOT))
            result['steps'].append(detail_step)

            # betprint 真实上游就是 404；验证本地保持同状态同 body。
            resp = page.context.request.get(BASE + '/g/Htmls/Bet/betprint.html')
            body = resp.body()
            bp_step = {
                'name': 'betprint_upstream_404', 'status': resp.status, 'body_len': len(body),
                'sha256': hashlib.sha256(body).hexdigest(), 'result': 'passed', 'failures': [],
            }
            assert_true(bp_step, resp.status == 404, 'betprint 状态期望 404 实际 %s' % resp.status)
            assert_true(bp_step, len(body) == 934 and bp_step['sha256'] == UPSTREAM_404_SHA256, 'betprint 404 body 与真实上游不一致')
            result['steps'].append(bp_step)

            result['console_errors'] = [x for x in rec.console_errors if 'ERR_NAME_NOT_RESOLVED' not in x.get('text', '') and 'Refused to load the script' not in x.get('text', '')]
            result['pageerrors'] = list(rec.pageerrors)
            result['bad_local_responses'] = [x for x in rec.bad if 'betprint' not in x.get('url', '')]
        except Exception:
            result['result'] = 'failed'
            result['fatal'] = traceback.format_exc()
        finally:
            browser.close()

    for step in result['steps']:
        if step.get('result') != 'passed':
            result['result'] = 'failed'
            result['failures'].extend(step.get('failures') or [])
    if result.get('console_errors') or result.get('pageerrors') or result.get('bad_local_responses'):
        result['result'] = 'failed'
        result['failures'].append('存在本地 console/pageerror/HTTP>=400 噪声')
    result['finished'] = time.strftime('%Y-%m-%d %H:%M:%S')
    out = OUTDIR / 'summary.json'
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print('result=%s steps=%d out=%s' % (result['result'], len(result['steps']), out))
    for msg in result['failures']:
        print('FAIL', msg)
    if result.get('fatal'):
        print(result['fatal'])
    return 0 if result['result'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
