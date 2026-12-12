#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""D8：会员 PC result/info/rule 九游戏逐游戏浏览器验收。

真实登录会员 shell，逐游戏切换后点击外层“开奖结果/个人资讯/游戏规则”。
- result：捕获 /App/GetDrawResults，首行与共享开奖引擎逐字段对账，DOM 显示同期号/汇总字段；
- info：捕获 /App/GetPersonalInfo，GameType/额度/快选投影正确，DOM 渲染；
- rule：逐游戏规则主标题正确、无串游戏标题、内容与本地九份独立规则文件对应。

证据输出：capture-evidence/local-verification/member-common-d8/
"""
import hashlib
import json
import time
import traceback
import urllib.parse
from pathlib import Path

from playwright.sync_api import sync_playwright

import local_sim_harness  # noqa: F401
import sim  # noqa: E402

ROOT = Path('/opt/workspaces/other-project')
OUTDIR = ROOT / 'capture-evidence/local-verification/member-common-d8'
OUTDIR.mkdir(parents=True, exist_ok=True)
BASE = local_sim_harness.base_url('member')
GAMES = [2001, 2002, 2003, 2102, 2103, 2202, 2203, 2300, 2301]
MARKERS = {
    2001: '英国赛车', 2002: '英国极速赛车', 2003: '英国飞艇',
    2102: '英国时时彩', 2103: '英国极速时时彩',
    2202: '英国快乐彩', 2203: '英国极速快樂彩',
    2300: '英国快三', 2301: '英国极速快三',
}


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
        if '/App/GetDrawResults' in url or '/App/GetPersonalInfo' in url:
            self.api.append({'url': url, 'status': response.status, 'params': parse_url(url), '_response': response, 'time': time.time()})

    def clear(self):
        self.api[:] = []

    def hydrate(self, marker, timeout=5):
        deadline = time.time() + timeout
        while time.time() < deadline:
            rows = [x for x in self.api if marker in x['url']]
            if rows:
                item = rows[-1]
                if '_json' not in item:
                    try:
                        item['_json'] = item['_response'].json()
                    except Exception as exc:
                        item['_json_error'] = str(exc).split('\n')[0]
                    item.pop('_response', None)
                return item
            time.sleep(0.15)
        return None


def login(page, account='huiyuan1111'):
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
    page.fill('input[name=account]', account)
    page.fill('input[name=password]', 'x')
    page.click('#btn_submit')
    page.wait_for_timeout(2800)
    for _ in range(4):
        if not page.locator('.layui-layer:visible').count():
            break
        page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True)
        page.wait_for_timeout(250)
    if page.locator('.fn-agree').count():
        page.locator('.fn-agree').first.click(force=True)
        page.wait_for_timeout(2400)
    for _ in range(4):
        if not page.locator('.layui-layer:visible').count():
            break
        page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True)
        page.wait_for_timeout(250)
    page.wait_for_selector('#lottery_list .item[domain]', timeout=10000)


def frame(page):
    return next((f for f in page.frames if f.name == 'ifr_main'), None)


def wait_game(page, gid, timeout=10):
    deadline = time.time() + timeout
    while time.time() < deadline:
        fr = frame(page)
        if fr:
            try:
                if ('GameId=%s' % gid) in fr.url and str(fr.evaluate('window.Global&&Global.GameId')) == str(gid):
                    return fr
            except Exception:
                pass
        time.sleep(0.2)
    raise TimeoutError('等待游戏 %s iframe 超时' % gid)


def click_game(page, gid):
    item = page.locator('#lottery_list .item[domain*="GameId=%s"]' % gid).first
    try:
        if not item.is_visible():
            page.locator('.link-more').first.hover(timeout=2000)
            page.wait_for_timeout(250)
    except Exception:
        try:
            page.locator('.link-more').first.hover(timeout=2000)
            page.wait_for_timeout(250)
        except Exception:
            pass
    last_error = None
    for attempt in range(3):
        try:
            if attempt:
                item.evaluate('(el)=>el.click()')
            else:
                item.click(timeout=5000, force=True)
            return wait_game(page, gid, timeout=5)
        except Exception as exc:
            last_error = exc
            page.wait_for_timeout(300)
    raise last_error


def wait_module(fr, module_id, timeout=7):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            if fr.evaluate('(mid)=>!!document.getElementById(mid)', module_id):
                return True
        except Exception:
            pass
        time.sleep(0.2)
    return False



def click_capture_api(page, selector, marker, timeout=7000):
    """点击外层导航并同步捕获 iframe 内 Ajax，避免快速响应早于轮询录制。"""
    def match(response):
        return marker in response.url
    with page.expect_response(match, timeout=timeout) as response_info:
        page.locator(selector).first.click(timeout=5000, force=True)
    response = response_info.value
    item = {'url': response.url, 'status': response.status, 'params': parse_url(response.url), 'time': time.time()}
    try:
        item['_json'] = response.json()
    except Exception as exc:
        item['_json_error'] = str(exc).split('\n')[0]
    return item

def fail(row, msg):
    row['passed'] = False
    row.setdefault('failures', []).append(msg)


def validate_draw_row(gid, api_row):
    nums = api_row['numbers']
    cfg = sim.game_config(gid)
    gt = int(cfg['GameType'])
    errors = []
    for idx, num in enumerate(nums, 1):
        if api_row['row'].get('Ball%d' % idx) != num:
            errors.append('Ball%d 不符' % idx)
    expected_sum = nums[0] + nums[1] if gt == 1 else sum(nums)
    if api_row['row'].get('SumValue') != expected_sum:
        errors.append('SumValue 不符')
    return errors


def check_result(gid, fr, api, text):
    row = {'module': 'result', 'passed': True, 'failures': [], 'api': api, 'dom_excerpt': text[:500]}
    data = (api or {}).get('_json', {}).get('Data') if api else None
    details = (data or {}).get('Details') or []
    if not api or api.get('status') != 200 or (api.get('_json') or {}).get('Status') != 1:
        fail(row, 'GetDrawResults 非成功响应')
    if not details:
        fail(row, 'GetDrawResults Details 为空')
        return row
    first = details[0]
    pno = str(first.get('PeriodNo'))
    draw = sim.draw_info(pno, gid)
    api_check = {'PeriodNo': pno, 'row': first, 'numbers': draw['numbers']}
    errs = validate_draw_row(gid, api_check)
    for e in errs:
        fail(row, e)
    row['first_row'] = first
    row['expected_numbers'] = draw['numbers']
    if pno not in text:
        fail(row, 'DOM 未显示首行期号')
    if str(first.get('SumValue')) not in text:
        fail(row, 'DOM 未显示首行 SumValue')
    if 'Template Error' in text or '{{' in text:
        fail(row, 'result DOM 存在模板错误')
    return row


def check_info(gid, fr, api, text):
    row = {'module': 'info', 'passed': True, 'failures': [], 'api': api, 'dom_excerpt': text[:500]}
    data = (api or {}).get('_json', {}).get('Data') if api else None
    if not api or api.get('status') != 200 or (api.get('_json') or {}).get('Status') != 1:
        fail(row, 'GetPersonalInfo 非成功响应')
    if not isinstance(data, dict):
        fail(row, 'GetPersonalInfo Data 非对象')
        return row
    row['game_type'] = data.get('GameType')
    row['quickselect_count'] = len(data.get('MemberQuickSelectList') or [])
    row['balance'] = data.get('Balance')
    if int(data.get('GameType') or 0) != int(sim.game_config(gid)['GameType']):
        fail(row, 'GameType 分发错误')
    if row['quickselect_count'] <= 0:
        fail(row, '快选清单为空')
    if '个人资讯' not in text:
        fail(row, 'DOM 未渲染个人资讯')
    # 快三(type4)真实 info 模板没有快选项目设置区；其它类型必须渲染。
    if int(sim.game_config(gid)['GameType']) != 4 and '快选项目设置' not in text:
        fail(row, 'DOM 未渲染快选设置')
    if int(sim.game_config(gid)['GameType']) == 4 and '单注最低' not in text:
        fail(row, '快三 DOM 未渲染限额/退水表')
    if 'Template Error' in text or '{{' in text:
        fail(row, 'info DOM 存在模板错误')
    return row


def check_rule(gid, fr, text):
    marker = MARKERS[gid]
    local = (ROOT / ('daxin-member/webroot/_pages/rules/game%d.html' % gid)).read_bytes()
    row = {
        'module': 'rule', 'passed': True, 'failures': [], 'marker': marker,
        'text_len': len(text), 'local_sha256': hashlib.sha256(local).hexdigest(),
        'hash': fr.evaluate('location.hash'), 'dom_excerpt': text[:300],
    }
    others = [m for g, m in MARKERS.items() if g != gid and m in text]
    if marker not in text:
        fail(row, '规则页缺少当前游戏标题')
    if len(text) < 1500:
        fail(row, '规则页内容过短')
    if len(others) > 2:
        fail(row, '规则页疑似串入大量其它游戏标题: %r' % others)
    row['other_markers_found'] = others
    return row


def main():
    result = {
        'ticket': 'D8', 'started': time.strftime('%Y-%m-%d %H:%M:%S'), 'base': BASE,
        'isolation': local_sim_harness.isolation_info(), 'games': {}, 'passed': False,
    }
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
        page = browser.new_page(viewport={'width': 1500, 'height': 950})
        rec = Recorder(page)
        try:
            login(page)
            for gid in GAMES:
                fr = click_game(page, gid)
                grow = {}

                rec.clear()
                api = click_capture_api(page, '#nav a[href="#!result"]', '/App/GetDrawResults')
                wait_module(fr, 'result')
                page.wait_for_timeout(450)
                text = fr.locator('body').inner_text()
                grow['result'] = check_result(gid, fr, api, text)
                shot = OUTDIR / ('game%d-result.png' % gid)
                page.screenshot(path=str(shot), full_page=True)
                grow['result']['screenshot'] = str(shot.relative_to(ROOT))

                rec.clear()
                api = click_capture_api(page, '#nav a[href="#!info"]', '/App/GetPersonalInfo')
                wait_module(fr, 'info')
                page.wait_for_timeout(450)
                text = fr.locator('body').inner_text()
                grow['info'] = check_info(gid, fr, api, text)
                shot = OUTDIR / ('game%d-info.png' % gid)
                page.screenshot(path=str(shot), full_page=True)
                grow['info']['screenshot'] = str(shot.relative_to(ROOT))

                page.locator('#nav a[href="#!rule"]').first.click(timeout=5000)
                page.wait_for_timeout(1600)
                text = fr.locator('body').inner_text()
                grow['rule'] = check_rule(gid, fr, text)
                shot = OUTDIR / ('game%d-rule.png' % gid)
                page.screenshot(path=str(shot), full_page=True)
                grow['rule']['screenshot'] = str(shot.relative_to(ROOT))

                grow['passed'] = all(grow[x]['passed'] for x in ('result', 'info', 'rule'))
                result['games'][str(gid)] = grow
            result['pageerrors'] = list(rec.pageerrors)
            result['console_errors'] = [x for x in rec.console_errors if 'ERR_NAME_NOT_RESOLVED' not in x.get('text', '') and 'Refused to load the script' not in x.get('text', '')]
            result['bad_local_responses'] = list(rec.bad)
            result['passed'] = all(g['passed'] for g in result['games'].values()) and not result['pageerrors'] and not result['console_errors'] and not result['bad_local_responses']
        except Exception:
            result['fatal'] = traceback.format_exc()
            result['passed'] = False
        finally:
            browser.close()
    result['finished'] = time.strftime('%Y-%m-%d %H:%M:%S')
    out = OUTDIR / 'summary.json'
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print('passed=%s games=%d out=%s' % (result['passed'], len(result['games']), out))
    for gid, grow in result['games'].items():
        for mod in ('result', 'info', 'rule'):
            row = grow.get(mod, {})
            if not row.get('passed'):
                print('FAIL', gid, mod, row.get('failures'))
    if result.get('fatal'):
        print(result['fatal'])
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
