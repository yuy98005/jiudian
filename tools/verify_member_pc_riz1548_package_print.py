#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""RIZ-1548：会员 PC 包单/打印/组合子单原生入口隔离验收。

只读交互：隔离 sim + 一次性浏览器上下文，种入空态/普通单/连码单/包注单，
从原生下注状况与账户历史逐注菜单核对：
- 连码单是否出现「玩法明细」入口，点击后是否请求 /App/GetBetChildList；
- 包注单是否出现可点入口（模板类名 openPackageDetail），点击是否发请求/开弹层；
- 是否存在打印控件或 history.betprint / betpackagelist 的原生链接；
- 模板 404 仅作上游状态对照，不从裸请求推断可达。

证据输出：capture-evidence/local-verification/frontend-3/RIZ-1548/
"""
import datetime
import hashlib
import json
import os
import time
import traceback
from pathlib import Path

from playwright.sync_api import sync_playwright

import local_sim_harness  # noqa: F401
import sim  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUTDIR = Path(os.environ.get('DX_EVIDENCE_DIR') or ROOT / 'capture-evidence/local-verification/frontend-3/RIZ-1548')
ARCHIVE_ROOT = Path(os.environ.get('DX_REAL_ARCHIVE_ROOT') or '/opt/workspaces/other-project')
OUTDIR.mkdir(parents=True, exist_ok=True)
BASE = local_sim_harness.base_url('member')
UPSTREAM_404_SHA256 = '80336972220ab12c30531bf3c2141dd7f03c4a39d3a342136cd735a6a0e19da1'
API_MARKERS = ('/App/GetHistory', '/Member/GetBetDateSummary', '/Member/GetBetPeriodSummary',
               '/Member/GetBetDateDetail', '/App/GetBetDetails', '/App/GetBetChildList',
               '/App/GetPackageBets')

NORMAL_BET = 920201
SERIAL_BET = 920202
PACKAGE_BET = 920203


def seed_fixture():
    lt = time.localtime()
    today = datetime.date(lt.tm_year, lt.tm_mon, lt.tm_mday)
    date1 = today.isoformat()
    period = date1.replace('-', '') + '021'

    def row(bet_id, bet_no, bet_no_name, odds, is_serial=0, package_count=0, child_items=None,
            settle=1):
        child_items = child_items or []
        return {
            'BetId': bet_id, 'GameId': 2001, 'GameName': '英国赛车', 'EventName': '英国赛车',
            'Account': 'huiyuan111', 'PeriodNo': period, 'HandicapName': 'A盘', 'HandicapId': 1,
            'BetNo': bet_no, 'BetNoFullName': bet_no_name, 'BetNoName': bet_no_name,
            'Odds': odds, 'OddsStr': str(odds), 'BetMoney': 10.0,
            'BetTime': date1 + ' 10:00:00', 'BetStatus': 1, 'IsCancel': False, 'FailReason': '',
            'ChildItem': [], 'ChildDatas': child_items, 'ChildItems': child_items or None,
            'BetCount': len(child_items), 'TotalMoney': round(10.0 * max(len(child_items), 1), 2),
            'IsSerial': is_serial, 'PackageCount': package_count, 'IsPackage': package_count > 0,
            'SettleStatus': settle, 'ResultStatus': '赢' if settle else '-',
            'ResultMoney': 25.0 if settle else 0.0, 'MemberProfitMoney': 15.0 if settle else 7.0,
            'MemberReturnWaterRate': 0.865, 'MemberWaterRate': 0.865, 'MemberWaterMoney': 0.09,
            'MemberNetProfitMoney': 15.09, 'TotalBetMoney': 10.0, 'PrintTime': None, 'IsPrint': 0,
        }

    children = [
        {'BetNoName': '冠军 大', 'ChildItem': '1', 'Odds': 1.98, 'BetMoney': 3.0, 'IsWin': False},
        {'BetNoName': '冠军 小', 'ChildItem': '2', 'Odds': 1.98, 'BetMoney': 3.0, 'IsWin': True},
        {'BetNoName': '亚军 大', 'ChildItem': '3', 'Odds': 1.98, 'BetMoney': 4.0, 'IsWin': False},
    ]
    settled = [
        row(NORMAL_BET, 200201, '冠亚和 大', 1.98),
        row(SERIAL_BET, 2122, '任选二', 3.5, is_serial=1, child_items=children),
        row(PACKAGE_BET, 200301, '包注 三串一', 6.2, package_count=3),
    ]
    pending = [
        row(NORMAL_BET + 100, 200201, '冠亚和 大', 1.98, settle=0),
        row(SERIAL_BET + 100, 2122, '任选二', 3.5, is_serial=1, child_items=children, settle=0),
        row(PACKAGE_BET + 100, 200301, '包注 三串一', 6.2, package_count=3, settle=0),
    ]
    sim._save_json(sim.BETS_FILE, pending)
    return {'date': date1, 'period': period, 'settled': settled, 'pending': pending}


def parse_url(url):
    import urllib.parse
    return dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query, keep_blank_values=True))


class Recorder(object):
    def __init__(self, page):
        self.api = []
        self.bad = []
        self.pageerrors = []
        page.on('pageerror', lambda e: self.pageerrors.append(str(e)))
        page.on('response', self._response)

    def _response(self, response):
        url = response.url
        if not url.startswith(BASE):
            return
        if response.status >= 400 and 'favicon' not in url:
            self.bad.append({'url': url, 'status': response.status})
        if any(x in url for x in API_MARKERS):
            self.api.append({'url': url, 'status': response.status,
                             'params': parse_url(url), '_response': response, 'time': time.time()})

    def find(self, marker, since=0.0, predicate=None):
        return [x for x in self.api if marker in x['url'] and x['time'] >= since
                and (predicate is None or predicate(x))]

    def hydrate(self, marker, since=0.0, predicate=None, timeout=5):
        deadline = time.time() + timeout
        while time.time() < deadline:
            items = self.find(marker, since, predicate)
            if items:
                item = items[-1]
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
    page.eval_on_selector('form[action="/App/TestSpeed"]', 'f=>f.removeAttribute("target")')
    page.click('input[type=submit]')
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


def save_screenshot(page, name):
    path = OUTDIR / name
    try:
        page.screenshot(path=str(path), full_page=True, timeout=8000)
        return {'path': str(path.relative_to(ROOT)), 'error': None}
    except Exception as exc:
        return {'path': str(path.relative_to(ROOT)), 'error': str(exc).splitlines()[0]}


def scan_controls(fr):
    """扫描 iframe 内所有可能的打印/包单/子单入口。"""
    return fr.evaluate("""() => {
      const out = [];
      const nodes = document.querySelectorAll('a,button,input,[onclick],span,td');
      for (const el of nodes) {
        const text = (el.innerText || '').trim();
        const value = el.getAttribute('value') || '';
        const href = el.getAttribute('href') || '';
        const cls = el.getAttribute('class') || '';
        const onclick = el.getAttribute('onclick') || '';
        const blob = [text, value, href, cls, onclick].join(' ');
        if (/打印|print|包单|betprint|betpackagelist|package/i.test(blob)) {
          out.push({tag: el.tagName, text: text.slice(0, 80), value, href,
                    cls: cls.slice(0, 120), onclick: onclick.slice(0, 120)});
        }
      }
      return out;
    }""")


def row_snapshot(fr, selector):
    return fr.evaluate("""(sel) => Array.from(document.querySelectorAll(sel)).map(tr => ({
        text: (tr.innerText || '').replace(/\\s+/g, ' ').trim().slice(0, 220),
        packagecount: tr.getAttribute('packagecount'),
        serialno: tr.getAttribute('serialno'),
        isprint: tr.getAttribute('isprint'),
        serial_links: Array.from(tr.querySelectorAll('a.fn-view-serial')).map(a => ({
            text: (a.innerText || '').trim(), name: a.getAttribute('name')
        })),
        package_cells: Array.from(tr.querySelectorAll('td.openPackageDetail')).map(td => ({
            text: (td.innerText || '').replace(/\\s+/g, ' ').trim().slice(0, 120),
            cls: td.getAttribute('class')
        }))
    }))""", selector)


def click_serial_and_record(page, fr, rec):
    before = len(rec.api)
    anchor = fr.locator('a.fn-view-serial').first
    anchor.click(timeout=5000)
    page.wait_for_timeout(900)
    api = rec.hydrate('/App/GetBetChildList', since=0, timeout=4)
    dialog = fr.locator('.layui-layer')
    info = {
        'api': api,
        'dialog_count': dialog.count(),
        'dialog_text': dialog.first.inner_text()[:600] if dialog.count() else '',
        'screenshot': save_screenshot(page, 'serial-dialog.png'),
    }
    info['new_requests'] = [x['url'] for x in rec.api[before:]]
    return info


def click_package_and_record(page, fr, rec, name='package-click.png'):
    before = len(rec.api)
    hash_before = page.evaluate('location.hash')
    cell = fr.locator('td.openPackageDetail').first
    cell.click(timeout=5000, force=True)
    page.wait_for_timeout(800)
    return {
        'new_requests': [x['url'] for x in rec.api[before:]],
        'dialog_count': fr.locator('.layui-layer').count(),
        'hash_before': hash_before,
        'hash_after': page.evaluate('location.hash'),
        'screenshot': save_screenshot(page, name),
    }


def assert_true(step, cond, message):
    if not cond:
        step['result'] = 'failed'
        step.setdefault('failures', []).append(message)


def check_controls_absent(step, controls, allow_serial_links=False):
    bad = []
    for item in controls:
        blob = ' '.join(str(item.get(k) or '') for k in ('text', 'value', 'href', 'cls', 'onclick'))
        if 'fn-view-serial' in blob and allow_serial_links:
            continue
        if 'openPackageDetail' in blob and allow_serial_links:
            continue
        bad.append(item)
    assert_true(step, not bad, '存在打印/包单/子单疑似控件: %r' % bad[:6])


def file_facts(path):
    p = Path(path) if str(path).startswith('/') else ROOT / path
    if not p.exists():
        return {'path': path, 'exists': False}
    text = p.read_text(encoding='utf-8', errors='replace')
    return {
        'path': path, 'exists': True, 'bytes': len(text.encode('utf-8')),
        'sha256': hashlib.sha256(text.encode('utf-8')).hexdigest(),
        'betprint_route': 'betprint:["/Htmls/Bet/betprint.html"' in text,
        'betpackagelist_route': 'betpackagelist:["/Htmls/Bet/betpackagelist.html"' in text,
        'fn_view_serial': text.count('fn-view-serial'),
        'openPackageDetail': text.count('openPackageDetail'),
        'printForm': text.count('printForm'),
        'print_cn': text.count('打印'),
        'betprint_word': text.count('betprint'),
        'betpackagelist_word': text.count('betpackagelist'),
    }


def static_wiring_step(name, paths, expect):
    step = {'name': name, 'files': {p: file_facts(p) for p in paths}, 'result': 'passed', 'failures': []}
    for p, checks in expect.items():
        facts = step['files'][p]
        assert_true(step, facts.get('exists'), '%s 不存在' % p)
        for key, value in checks.items():
            assert_true(step, facts.get(key) == value, '%s %s 期望 %r 实际 %r' % (p, key, value, facts.get(key)))
    return step

def main():
    fixture = seed_fixture()
    result = {
        'ticket': 'RIZ-1548', 'step': 'verify-member-pc-package-bets-print-suborders',
        'started': time.strftime('%Y-%m-%d %H:%M:%S'), 'base': BASE,
        'isolation': local_sim_harness.isolation_info(), 'fixture': fixture,
        'steps': [], 'result': 'passed', 'failures': [],
    }
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
        page = browser.new_page(viewport={'width': 1500, 'height': 950})
        rec = Recorder(page)
        try:
            result['steps'].append(static_wiring_step(
                'frozen_frontend_wiring',
                ['daxin-member/webroot/g/Scripts/app.js',
                 'daxin-member/webroot/g/Scripts/History/history.js',
                 'daxin-member/webroot/g/Scripts/module.js',
                 'daxin-member/webroot/g/Htmls/History/detail.html',
                 'daxin-member/webroot/g/Htmls/bet-detail.html'],
                {
                    'daxin-member/webroot/g/Scripts/app.js': {'betprint_route': True, 'betpackagelist_route': True},
                    'daxin-member/webroot/g/Scripts/History/history.js': {'fn_view_serial': 1, 'openPackageDetail': 0, 'printForm': 3},
                    'daxin-member/webroot/g/Scripts/module.js': {'openPackageDetail': 0},
                    'daxin-member/webroot/g/Htmls/History/detail.html': {'fn_view_serial': 2, 'openPackageDetail': 1, 'print_cn': 0},
                    'daxin-member/webroot/g/Htmls/bet-detail.html': {'fn_view_serial': 0, 'openPackageDetail': 1, 'print_cn': 0},
                }))
            archive_history = str(ARCHIVE_ROOT / 'daxin-member/capture/static/game/Scripts/History/history.js')
            archive_detail = str(ARCHIVE_ROOT / 'daxin-member/capture/multigame-assets/htmls/g2001__4cce83772d69ec04__Htmls__History__detail.html')
            archive_betdetail = str(ARCHIVE_ROOT / 'daxin-member/capture/multigame-assets/htmls/g2001__d63b11059adc25fe__Htmls__bet-detail.html')
            archive_step = static_wiring_step(
                'real_archive_wiring',
                [archive_history, archive_detail, archive_betdetail],
                {
                    archive_history: {'fn_view_serial': 1, 'openPackageDetail': 0, 'printForm': 3},
                    archive_detail: {'fn_view_serial': 2, 'openPackageDetail': 1, 'print_cn': 0},
                    archive_betdetail: {'fn_view_serial': 0, 'openPackageDetail': 1, 'print_cn': 0},
                })
            archive_step['note'] = '真实站存档不在冻结提交内，按主目录只读归档单独记指纹'
            surface = ARCHIVE_ROOT / 'capture-evidence/member-read-surface-20261214/result.json'
            if surface.exists():
                data = json.loads(surface.read_text(encoding='utf-8'))
                archive_step['real_read_surface'] = {
                    'path': str(surface),
                    'sha256': hashlib.sha256(surface.read_bytes()).hexdigest(),
                    'GetBetChildList': data.get('endpoints', {}).get('/App/GetBetChildList'),
                    'GetPackageBets': data.get('endpoints', {}).get('/App/GetPackageBets'),
                }
            result['steps'].append(archive_step)
            login(page)

            # 1) 下注状况（原生菜单）逐注入口
            page.locator('#nav a[href="#!betdetail"]').first.click(timeout=5000)
            fr = wait_module(page, 'result')
            page.wait_for_timeout(800)
            step = {'name': 'bet_status_entries', 'rows': row_snapshot(fr, '#dataListTbody tr'),
                    'controls': scan_controls(fr), 'result': 'passed', 'failures': []}
            step['screenshot'] = save_screenshot(page, '01-bet-status.png')
            try:
                rows = step['rows']
                serial_rows = [r for r in rows if r['serial_links']]
                normal_rows = [r for r in rows if r['serial_links'] == [] and r['packagecount'] is None]
                package_rows = [r for r in rows if r['packagecount'] == '3']
                assert_true(step, not serial_rows, '下注状况意外渲染连码玩法明细入口')
                assert_true(step, len(package_rows) == 1, '下注状况包注行 packagecount=3 期望 1 实际 %d' % len(package_rows))
                assert_true(step, len(normal_rows) >= 1, '下注状况普通单行缺失')
                assert_true(step, all(r['package_cells'] for r in package_rows), '包注行未渲染 openPackageDetail 单元格')
                step['serial_entry_note'] = '下注状况模板无 fn-view-serial 锚点（真实存档同为 0），JS 绑定为死代码'
            except Exception as exc:
                assert_true(step, False, '下注状况入口核对异常: %s' % exc)
            check_controls_absent(step, step['controls'], allow_serial_links=True)
            result['steps'].append(step)

            # 2) 下注状况：连码「玩法明细」入口不存在（模板无锚点）
            step = {'name': 'bet_status_serial_entry_absent', 'result': 'passed', 'failures': []}
            before = len(rec.api)
            page.wait_for_timeout(300)
            step['serial_anchor_count'] = fr.locator('a.fn-view-serial').count()
            step['new_requests'] = [x['url'] for x in rec.api[before:]]
            assert_true(step, step['serial_anchor_count'] == 0, '下注状况出现连码玩法明细锚点')
            assert_true(step, not any('/App/GetBetChildList' in u for u in step['new_requests']),
                        '下注状况未点击却请求 GetBetChildList')
            result['steps'].append(step)

            # 3) 下注状况：包注单元格点击
            step = {'name': 'bet_status_package_click', 'result': 'passed', 'failures': []}
            try:
                info = click_package_and_record(page, fr, rec, 'bet-status-package-click.png')
                step.update(info)
                assert_true(step, not any('/App/GetPackageBets' in u for u in info['new_requests']),
                            '点击包注单元格意外请求 /App/GetPackageBets')
                assert_true(step, not info['new_requests'], '点击包注单元格产生请求: %r' % info['new_requests'][:3])
                assert_true(step, info['dialog_count'] == 0, '点击包注单元格打开了弹层')
                assert_true(step, info['hash_after'] == info['hash_before'], '点击包注单元格改变了路由')
            except Exception as exc:
                assert_true(step, False, '包注点击核对异常: %s' % exc)
            result['steps'].append(step)

            # 4) 账户历史 -> 日期 -> 期号 -> 逐注明细（原生点击链）
            sim._save_json(sim.BETS_FILE, fixture['settled'])
            page.locator('#nav a[href="#!history"]').first.click(timeout=5000)
            fr = wait_module(page, 'history')
            page.wait_for_timeout(500)
            fr.locator('#game_list span.item[id="2001"]').click(timeout=5000)
            page.wait_for_timeout(500)
            fr.locator('a[href*="history.date"][href*="date=%s"]' % fixture['date']).first.click(timeout=5000)
            fr = wait_module(page, 'history_date')
            page.wait_for_timeout(400)
            fr.locator('a[href*="history.period"][href*="gameid=2001"]').first.click(timeout=5000)
            fr = wait_module(page, 'history_period')
            page.wait_for_timeout(400)
            fr.locator('a[href*="history.detail"][href*="period=%s"]' % fixture['period']).first.click(timeout=5000)
            fr = wait_module(page, 'history_detail')
            page.wait_for_timeout(500)
            step = {'name': 'history_detail_entries', 'rows': row_snapshot(fr, '#dataListTbody tr'),
                    'controls': scan_controls(fr), 'result': 'passed', 'failures': []}
            step['screenshot'] = save_screenshot(page, '02-history-detail.png')
            try:
                rows = step['rows']
                serial_rows = [r for r in rows if r['serial_links']]
                package_rows = [r for r in rows if r['package_cells']]
                assert_true(step, len(serial_rows) == 1, '明细页连码行玩法明细入口期望 1 实际 %d' % len(serial_rows))
                assert_true(step, len(package_rows) == 1, '明细页包注行 openPackageDetail 单元格期望 1 实际 %d' % len(package_rows))
                assert_true(step, any(str(NORMAL_BET) in r['text'] for r in rows), '明细页缺少普通单 BetId')
                assert_true(step, any(str(SERIAL_BET) in r['text'] for r in rows), '明细页缺少连码单 BetId')
                assert_true(step, any(str(PACKAGE_BET) in r['text'] for r in rows), '明细页缺少包注单 BetId')
            except Exception as exc:
                assert_true(step, False, '明细页入口核对异常: %s' % exc)
            check_controls_absent(step, step['controls'], allow_serial_links=True)
            result['steps'].append(step)

            # 5) 明细页：连码「玩法明细」弹层
            step = {'name': 'history_detail_serial_dialog', 'result': 'passed', 'failures': []}
            try:
                info = click_serial_and_record(page, fr, rec)
                step.update(info)
                assert_true(step, info['dialog_count'] >= 1, '明细页点击玩法明细未打开弹层')
                assert_true(step, bool(info['api']) and info['api']['status'] == 200, '明细页 /App/GetBetChildList 未返回 200')
                data = (info['api'] or {}).get('_json', {}).get('Data') or {}
                step['child_data_keys'] = sorted(data) if isinstance(data, dict) else []
                step['child_data_empty'] = not (isinstance(data, dict) and data.get('ChildDatas'))
            except Exception as exc:
                assert_true(step, False, '明细页玩法明细核对异常: %s' % exc)
            result['steps'].append(step)

            # 6) 明细页：包注单元格点击
            step = {'name': 'history_detail_package_click', 'result': 'passed', 'failures': []}
            try:
                info = click_package_and_record(page, fr, rec, 'history-package-click.png')
                step.update(info)
                assert_true(step, not any('/App/GetPackageBets' in u for u in info['new_requests']),
                            '明细页点击包注单元格意外请求 /App/GetPackageBets')
                assert_true(step, not info['new_requests'], '明细页点击包注单元格产生请求: %r' % info['new_requests'][:3])
                assert_true(step, info['dialog_count'] == 0, '明细页点击包注单元格打开了弹层')
                assert_true(step, info['hash_after'] == info['hash_before'], '明细页点击包注单元格改变了路由')
            except Exception as exc:
                assert_true(step, False, '明细页包注点击核对异常: %s' % exc)
            result['steps'].append(step)

            # 7) 打印/包单模板 404 对照（只作上游状态对照，不作为可达证据）
            step = {'name': 'template_404_parity', 'result': 'passed', 'failures': []}
            try:
                parity = {}
                for name in ('betprint', 'betpackagelist'):
                    resp = page.context.request.get(BASE + '/g/Htmls/Bet/%s.html' % name)
                    body = resp.body()
                    parity[name] = {'status': resp.status, 'body_len': len(body),
                                    'sha256': hashlib.sha256(body).hexdigest()}
                    assert_true(step, resp.status == 404, '%s 状态期望 404 实际 %s' % (name, resp.status))
                    assert_true(step, len(body) == 934 and parity[name]['sha256'] == UPSTREAM_404_SHA256,
                                '%s 404 body 与真实上游不一致' % name)
                pkg = page.context.request.get(BASE + '/g/App/GetPackageBets?GameId=2001')
                step['parity'] = parity
                step['package_api'] = {'status': pkg.status, 'body': pkg.text()[:400]}
                step['note'] = '裸请求只对照上游 404/接口存在，不作为原生可达证据'
            except Exception as exc:
                assert_true(step, False, '模板 404 对照异常: %s' % exc)
            result['steps'].append(step)

            # 8) 空态：清空注单后原生菜单复查
            sim._save_json(sim.BETS_FILE, [])
            page.reload(wait_until='domcontentloaded')
            page.wait_for_timeout(2600)
            for _ in range(3):
                if not page.locator('.layui-layer').count():
                    break
                page.locator('.layui-layer:visible .layui-layer-btn0').first.click(force=True)
                page.wait_for_timeout(200)
            page.locator('#nav a[href="#!betdetail"]').first.click(timeout=5000)
            fr = wait_module(page, 'result')
            page.wait_for_timeout(700)
            step = {'name': 'empty_bet_status', 'rows': row_snapshot(fr, '#dataListTbody tr'),
                    'controls': scan_controls(fr), 'body_text': fr.locator('body').inner_text()[:400],
                    'result': 'passed', 'failures': []}
            step['screenshot'] = save_screenshot(page, '03-empty-bet-status.png')
            check_controls_absent(step, step['controls'])
            assert_true(step, all(not r['serial_links'] and not r['package_cells'] for r in step['rows']),
                        '空态下注状况仍渲染连码/包注入口')
            result['steps'].append(step)

            page.locator('#nav a[href="#!history"]').first.click(timeout=5000)
            fr = wait_module(page, 'history')
            page.wait_for_timeout(500)
            fr.locator('#game_list span.item[id="2001"]').click(timeout=5000)
            page.wait_for_timeout(400)
            fr.locator('a[href*="history.date"][href*="date=%s"]' % fixture['date']).first.click(timeout=5000)
            fr = wait_module(page, 'history_date')
            page.wait_for_timeout(500)
            step = {'name': 'empty_history_date', 'controls': scan_controls(fr),
                    'body_text': fr.locator('body').inner_text()[:400], 'result': 'passed', 'failures': []}
            step['screenshot'] = save_screenshot(page, '04-empty-history-date.png')
            check_controls_absent(step, step['controls'])
            assert_true(step, '暂无数据' in step['body_text'], '空态日期页未显示暂无数据')
            result['steps'].append(step)

            result['bad_local_responses'] = rec.bad
            result['pageerrors'] = rec.pageerrors
        except Exception:
            result['result'] = 'failed'
            result['fatal'] = traceback.format_exc()
        finally:
            browser.close()

    for step in result['steps']:
        if step.get('result') != 'passed':
            result['result'] = 'failed'
            result['failures'].extend(step.get('failures') or [])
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
