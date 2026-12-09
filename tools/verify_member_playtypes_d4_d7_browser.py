#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""D4-D7：会员 PC 2002/2003/2102/2103/2202/2203/2300/2301 投注玩法浏览器验收。

按真实用户路径登录会员 shell，逐个切换游戏并点击玩法导航；校验：
- /Bet/GetBetData 请求 Link/MarketTypeIds 与真实前端 G.map 捕获契约一致；
- API BetNo/MarketTypeId/Odds 序列与对应游戏真实蓝图完全一致（防串游戏/串玩法）；
- 浏览器 DOM 渲染行数、BetNo、可见赔率与 API/蓝图一致；
- 快乐彩 lianm 另校验 6 个连码赔率项 + 20 个号码格；
- 时时彩 zongh/sebo/guoguan 不在真实导航中，直接走 hash 路由，精确断言上游业务错误。

证据输出：capture-evidence/local-verification/member-playtypes-d4-d7/
"""
import json
import time
import traceback
import urllib.parse
from pathlib import Path

from playwright.sync_api import sync_playwright

import local_sim_harness  # noqa: F401

ROOT = Path('/opt/workspaces/other-project')
OUTDIR = ROOT / 'capture-evidence/local-verification/member-playtypes-d4-d7'
OUTDIR.mkdir(parents=True, exist_ok=True)
BASE = local_sim_harness.base_url('member')

GAME_TYPES = {
    2002: 1, 2003: 1,
    2102: 2, 2103: 2,
    2202: 3, 2203: 3,
    2300: 4, 2301: 4,
}
NORMAL_LINKS = {
    1: ['liangm', '1to10', '1to5', '6to10', 'guany'],
    2: ['zhengh', 'liangm', 'first', 'second', 'third', 'fourth', 'fifth'],
    3: ['liangm', 'first', 'second', 'third', 'fourth', 'fifth', 'sixth', 'seventh', 'eighth', 'zhengm', 'lianm'],
    4: ['zhengh', 'yuxx'],
}
ERROR_LINKS = {2: ['zongh', 'sebo', 'guoguan']}
ERROR_TEXT = '获取号码赔率错误'


def read_json(path):
    with open(str(path), encoding='utf-8') as f:
        return json.load(f)


def norm_no(value):
    try:
        return int(value)
    except Exception:
        return str(value)


def parse_api_url(url):
    qs = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query, keep_blank_values=True)
    raw = (qs.get('MarketTypeIds') or qs.get('marketTypeIds') or [''])[0]
    try:
        mt_ids = json.loads(raw) if raw else []
    except Exception:
        mt_ids = []
    return {
        'link': (qs.get('Link') or qs.get('link') or [''])[0],
        'market_type_ids': mt_ids,
    }


def hydrate(item):
    response = item.pop('_response', None)
    if response is None:
        return item
    try:
        body = response.json()
        item['json_status'] = body.get('Status') if isinstance(body, dict) else None
        data = body.get('Data') if isinstance(body, dict) else None
        if isinstance(data, dict):
            rows = data.get('OddsDatas') or []
            item['row_count'] = len(rows)
            item['rows'] = [
                {'BetNo': r.get('BetNo'), 'MarketTypeId': r.get('MarketTypeId'), 'Odds': r.get('Odds'), 'IsPaused': r.get('IsPaused')}
                for r in rows if isinstance(r, dict)
            ]
            item['period'] = data.get('PeriodNo')
        elif data is not None:
            item['data_text'] = str(data)
    except Exception as exc:
        item['json_error'] = str(exc).split('\n')[0]
    return item


class Recorder(object):
    def __init__(self, page):
        self.bet = []
        self.pageerrors = []
        self.console_errors = []
        self.bad = []
        page.on('pageerror', lambda e: self.pageerrors.append(str(e)))
        page.on('console', lambda m: self.console_errors.append({'type': m.type, 'text': m.text, 'location': m.location}) if m.type == 'error' else None)
        page.on('response', self._response)

    def _response(self, response):
        url = response.url
        if not url.startswith(BASE):
            return
        if response.status >= 400 and 'favicon.ico' not in url:
            self.bad.append({'url': url, 'status': response.status})
        if '/Bet/GetBetData' in url:
            item = {'url': url, 'status': response.status, '_response': response}
            item.update(parse_api_url(url))
            self.bet.append(item)

    def clear_bet(self):
        self.bet[:] = []

    def wait_link(self, link, timeout=5):
        deadline = time.time() + timeout
        while time.time() < deadline:
            rows = [x for x in self.bet if str(x.get('link') or '').lower() == link.lower()]
            if rows:
                return hydrate(rows[-1])
            time.sleep(0.15)
        rows = [x for x in self.bet if str(x.get('link') or '').lower() == link.lower()]
        return hydrate(rows[-1]) if rows else None



def response_item(response):
    item = {'url': response.url, 'status': response.status, '_response': response}
    item.update(parse_api_url(response.url))
    return hydrate(item)


def click_and_capture(page, fr, rec, link, use_existing=False):
    """真实点击导航并同步等待对应响应；首屏已 active 的默认玩法允许复用初始响应。"""
    loc = fr.locator('#nav a[name="%s"]' % link)
    if not loc.count():
        return None, False
    if use_existing:
        loc.first.click(timeout=5000)
        return rec.wait_link(link, timeout=3), True
    def match(response):
        if '/Bet/GetBetData' not in response.url:
            return False
        try:
            return str(parse_api_url(response.url).get('link') or '').lower() == link.lower()
        except Exception:
            return False
    try:
        with page.expect_response(match, timeout=7000) as response_info:
            loc.first.click(timeout=5000)
        return response_item(response_info.value), True
    except Exception:
        return rec.wait_link(link, timeout=1), True

def load_gmap(gid):
    return read_json(ROOT / ('capture-evidence/member-pc/maps/pc-game%d-gmap.json' % gid))


def load_blueprint(gid):
    return read_json(ROOT / ('shared/game-blueprints/game%d_GetBetData.json' % gid))['Data']['OddsDatas']


def expected_case(gid, link):
    meta = load_gmap(gid)[link]
    raw = meta['param']['MarketTypeIds']
    mts = [int(x) for x in json.loads(raw)]
    rows = [r for r in load_blueprint(gid) if int(r['MarketTypeId']) in set(mts)]
    return raw, mts, rows


def is_noise_console(item):
    text = ((item.get('text') or '') + '\n' + str(item.get('location') or '')).lower()
    return 'hinet.net' in text or 'baidu.com' in text or 'err_name_not_resolved' in text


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


def wait_game_ready(page, gid, timeout=10):
    deadline = time.time() + timeout
    while time.time() < deadline:
        fr = frame(page)
        if fr:
            try:
                actual = fr.evaluate('window.Global && window.Global.GameId || null')
                nav_count = fr.evaluate('document.querySelectorAll("#nav a[name]").length')
                if str(actual) == str(gid) and ('GameId=%s' % gid) in fr.url and nav_count:
                    return fr
            except Exception:
                pass
        time.sleep(0.25)
    raise TimeoutError('等待游戏 iframe GameId=%s 超时' % gid)


def switch_game(page, gid):
    loc = page.locator('#lottery_list a.item[id="%s"]' % gid)
    if not loc.count():
        raise RuntimeError('shell 游戏入口不存在：%s' % gid)
    if not loc.first.is_visible():
        page.locator('#lottery_list .link-more').hover()
        page.wait_for_timeout(350)
    loc.first.click(timeout=5000)
    fr = wait_game_ready(page, gid)
    page.wait_for_timeout(700)
    return fr


def dom_state(fr):
    return fr.evaluate('''() => {
      const mods=[...document.querySelectorAll('[name=module]')];
      const root=mods.find(x=>x.classList && x.classList.contains('bet')) || document.getElementById('bet') || document.body;
      const items=[...root.querySelectorAll('.item[id]')];
      const pick=(arr)=>arr.map(x=>({
        id:x.id,
        name:x.getAttribute('name')||'',
        odds:(x.querySelector('.status1')||{}).innerText?.trim() || '',
        paused:x.classList.contains('status-stop'),
        text:(x.innerText||'').trim().slice(0,80)
      }));
      const bet=(window.G&&G.instance&&(G.instance.bet||G.instance.lianma))||null;
      const data=bet&&bet.data||{};
      return {
        hash:location.hash,
        module_id:root.id||'',
        module_class:root.className||'',
        non_empty:pick(items.filter(x=>x.getAttribute('name')!=='empty')),
        empty:pick(items.filter(x=>x.getAttribute('name')==='empty')),
        nav:[...document.querySelectorAll('#nav a[name]')].map(a=>({name:a.getAttribute('name'),text:(a.innerText||'').trim(),active:a.classList.contains('active'),href:a.getAttribute('href')})),
        api_row_count:(data.Odds||data.OddsDatas||[]).length,
        body_len:document.body?document.body.innerText.length:0,
        body_text:document.body?document.body.innerText.slice(0,500):'',
        template_error:document.body?document.body.innerText.includes('Template Error'):false,
      }
    }''')


def fail(row, message):
    row['result'] = 'failed'
    row.setdefault('failures', []).append(message)
    return row


def validate_success(gid, link, api, dom):
    raw, mts, expected = expected_case(gid, link)
    row = {
        'game': gid, 'link': link, 'result': 'passed', 'failures': [],
        'expected_rows': len(expected), 'expected_market_type_ids': mts,
        'api': {k: v for k, v in (api or {}).items() if k != 'rows'},
        'dom': dom,
    }
    if not api:
        return fail(row, '未捕获对应 Link 的 /Bet/GetBetData 响应')
    row['api_rows'] = api.get('rows') or []
    if api.get('status') != 200 or api.get('json_status') != 1:
        fail(row, 'API 非成功响应')
    if api.get('market_type_ids') != [str(x) for x in mts]:
        fail(row, '请求 MarketTypeIds 与 G.map 不一致: %r' % (api.get('market_type_ids'),))
    actual_tuple = [(norm_no(r.get('BetNo')), int(r.get('MarketTypeId') or 0), float(r.get('Odds') or 0)) for r in row['api_rows']]
    expected_tuple = [(norm_no(r.get('BetNo')), int(r.get('MarketTypeId') or 0), float(r.get('Odds') or 0)) for r in expected]
    if actual_tuple != expected_tuple:
        fail(row, 'API BetNo/MarketTypeId/Odds 序列与蓝图不一致')
    if len({x[0] for x in actual_tuple}) != len(actual_tuple):
        fail(row, 'API BetNo 存在重复，疑似串行')

    if link == 'lianm':
        odds_items = dom.get('empty') or []
        number_items = [x for x in (dom.get('non_empty') or []) if str(x.get('id') or '').isdigit() and int(x['id']) <= 20]
        row['dom_render_rows'] = len(odds_items)
        row['number_grid_count'] = len(number_items)
        if len(number_items) != 20:
            fail(row, '连码号码格数量应为 20，实际 %s' % len(number_items))
    else:
        odds_items = dom.get('non_empty') or []
        row['dom_render_rows'] = len(odds_items)
    if len(odds_items) != len(expected):
        fail(row, 'DOM 行数 %s != 期望 %s' % (len(odds_items), len(expected)))
    dom_ids = [norm_no(x.get('id')) for x in odds_items]
    exp_ids = [norm_no(r.get('BetNo')) for r in expected]
    if set(dom_ids) != set(exp_ids):
        fail(row, 'DOM BetNo 集合与蓝图不一致')
    if len(set(dom_ids)) != len(dom_ids):
        fail(row, 'DOM BetNo 存在重复，疑似串行')
    exp_odds = {str(norm_no(r.get('BetNo'))): ('%s' % r.get('Odds')).rstrip('0').rstrip('.') if '.' in str(r.get('Odds')) else str(r.get('Odds')) for r in expected}
    wrong_odds = []
    for item in odds_items:
        exp = exp_odds.get(str(norm_no(item.get('id'))))
        got = str(item.get('odds') or '').strip()
        if exp is not None and got and abs(float(got) - float(exp)) > 0.000001:
            wrong_odds.append({'id': item.get('id'), 'dom': got, 'expected': exp})
    if wrong_odds:
        fail(row, 'DOM 可见赔率与蓝图不一致: %r' % wrong_odds[:5])
    if dom.get('template_error') or '{{' in (dom.get('body_text') or ''):
        fail(row, '页面存在模板错误/未渲染占位')
    active = [x for x in dom.get('nav') or [] if x.get('name') == link and x.get('active')]
    if not active:
        fail(row, '导航点击后未处于 active 状态')
    return row


def direct_error_page(browser, gid, link):
    page = browser.new_page()
    rec = Recorder(page)
    try:
        def match(response):
            if '/Bet/GetBetData' not in response.url:
                return False
            try:
                return str(parse_api_url(response.url).get('link') or '').lower() == link.lower()
            except Exception:
                return False
        try:
            with page.expect_response(match, timeout=7000) as response_info:
                page.goto(BASE + '/g/App/Index?GameId=%s#!%s' % (gid, link), wait_until='domcontentloaded', timeout=10000)
            api = response_item(response_info.value)
        except Exception:
            api = rec.wait_link(link, timeout=2)
        page.wait_for_timeout(500)
        body = page.locator('body').inner_text()
        shot = OUTDIR / ('game%d-%s-error.png' % (gid, link))
        page.screenshot(path=str(shot), full_page=True)
        row = {
            'game': gid, 'link': link, 'result': 'passed', 'failures': [],
            'access': 'direct_hash_because_real_nav_omits_error_module',
            'api': api, 'body_excerpt': body[:300], 'screenshot': str(shot.relative_to(ROOT)),
            'pageerrors': list(rec.pageerrors), 'bad': list(rec.bad),
        }
        if not api or api.get('json_status') != 2 or api.get('data_text') != ERROR_TEXT:
            fail(row, '未精确返回上游业务错误 Status=2/Data=%s' % ERROR_TEXT)
        if ERROR_TEXT not in body:
            fail(row, '浏览器未显示上游业务错误文案')
        return row
    finally:
        page.close()


def main():
    started = time.strftime('%Y-%m-%d %H:%M:%S')
    rows = []
    fatal = None
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
        page = browser.new_page(viewport={'width': 1500, 'height': 950})
        rec = Recorder(page)
        try:
            login(page)
            for gid in sorted(GAME_TYPES):
                gt = GAME_TYPES[gid]
                fr = switch_game(page, gid)
                nav_names = fr.evaluate('Array.from(document.querySelectorAll("#nav a[name]")).map(a=>a.getAttribute("name"))')
                first_shot_done = False
                for link in NORMAL_LINKS[gt]:
                    # 首屏默认玩法已经发出请求；先消费本 link 最近一次响应，验证后再清空，避免点击已 active 导航时不重发。
                    loc = fr.locator('#nav a[name="%s"]' % link)
                    if not loc.count():
                        row = {'game': gid, 'link': link, 'result': 'failed', 'failures': ['真实玩法导航入口不存在']}
                    else:
                        api, clicked = click_and_capture(page, fr, rec, link, use_existing=(link == NORMAL_LINKS[gt][0]))
                        page.wait_for_timeout(350)
                        dom = dom_state(fr)
                        row = validate_success(gid, link, api, dom)
                        row['nav_names'] = nav_names
                        if not first_shot_done or link in ('zhengm', 'lianm', 'yuxx'):
                            shot = OUTDIR / ('game%d-%s.png' % (gid, link))
                            page.screenshot(path=str(shot), full_page=True)
                            row['screenshot'] = str(shot.relative_to(ROOT))
                            first_shot_done = True
                    rows.append(row)
                    rec.clear_bet()
                for link in ERROR_LINKS.get(gt, []):
                    rows.append(direct_error_page(browser, gid, link))
        except Exception:
            fatal = traceback.format_exc()
        finally:
            try:
                browser.close()
            except Exception:
                pass

    failed = [r for r in rows if r.get('result') != 'passed']
    summary = {
        'ticket': 'D4-D7',
        'started': started,
        'finished': time.strftime('%Y-%m-%d %H:%M:%S'),
        'base': BASE,
        'isolation': local_sim_harness.isolation_info(),
        'total_cases': len(rows),
        'passed': len(rows) - len(failed),
        'failed': len(failed),
        'fatal': fatal,
        'cases': rows,
    }
    out = OUTDIR / 'summary.json'
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    print('total=%d passed=%d failed=%d out=%s' % (len(rows), len(rows) - len(failed), len(failed), out))
    if fatal:
        print(fatal)
    for row in failed:
        print('FAIL game=%s link=%s %s' % (row.get('game'), row.get('link'), ';'.join(row.get('failures') or [])))
    return 1 if failed or fatal else 0


if __name__ == '__main__':
    raise SystemExit(main())
