#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""RIZ-1489 隔离浏览器验收：报表可查天数按角色（公司 45 / 中间商 30）与超范围服务端拒绝。

隔离口径：local_sim_harness 私有 state/bets + 空闲端口本地 server，只允许回环 GET，
不登录真实站、不读写共享环境。两个阶段：
1) 默认配置：管理端 45 天、代理端（一级代理账号）30 天；46/31 天查询被服务端拒绝。
2) state 内 report_limit_days 改成 30/20 后**不重启服务**刷新页面，两端提示与拒绝文案同步变化。
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import local_sim_harness

ROOT = local_sim_harness.ROOT
OUT = ROOT / 'capture-evidence/local-verification/frontend-1/RIZ-1489'
STATE, BETS = local_sim_harness.STATE_PATH, local_sim_harness.BETS_PATH
ADMIN = local_sim_harness.base_url('admin')
AGENT = local_sim_harness.base_url('agent')
AGENT_ACCOUNT = 'dx78132730'   # 一级代理（上级为公司根 zzk688888）
REPORT_LINK = '#nav a[href="#!report"]'
HINT = '查询最近报表天数为'


def business_day():
    now = time.localtime()
    if now.tm_hour < 6:
        now = time.localtime(time.mktime(now) - 86400)
    return time.strftime('%Y-%m-%d', now)


def shift(day, delta):
    import datetime
    return (datetime.date(*map(int, day.split('-'))) + datetime.timedelta(days=delta)).isoformat()


def seed():
    day = business_day()
    state = {'open': True, 'paused': False, 'balance': 1000, 'credit': 1000, 'adjust': {},
             'finance': {'report_share_rate': 0.5}}
    bets = [{'BetId': 910001, 'GameId': 2001, 'GameName': '英国赛车', 'PeriodNo': day.replace('-', '') + '001',
             'BetNo': 203401, 'BetNoFullName': '第三名 龙', 'BetNoName': '第三名 龙', 'Odds': 2.0,
             'BetMoney': 100.0, 'TotalBetMoney': 100.0, 'BetTime': day + ' 10:00:00', 'BetStatus': 1,
             'IsCancel': False, 'SettleStatus': 1, 'ResultStatus': '赢', 'MemberProfitMoney': 100.0,
             'ResultMoney': 200.0, 'Account': 'huiyuan111', 'MemberReturnWaterRate': 0.865, 'HandicapId': 1}]
    return state, bets, day


def agent_login(page, base):
    page.goto(base + '/')
    # 同一上下文里已登录时不要再走入口/登录表单（第二次登录会被已有会话挡回）。
    for _ in range(10):
        if page.locator('#nav').count():
            return
        if page.locator('input[name=SafeCode]').count():
            break
        page.wait_for_timeout(500)
    if page.locator('#nav').count():
        return
    page.fill('input[name=SafeCode]', 'x')
    page.eval_on_selector('form[action="/App/TestSpeed"]', 'f=>f.removeAttribute("target")')
    page.click('input[type=submit]')
    page.wait_for_timeout(500)
    if page.locator('.fn-line-type[name="0"]').count():
        page.click('.fn-line-type[name="0"]')
        page.wait_for_timeout(250)
    if page.locator('.fn-device-type[name="0"]').count():
        page.click('.fn-device-type[name="0"]')
        page.wait_for_timeout(350)
    page.locator('a.url').first.click()
    page.wait_for_timeout(600)
    page.fill('input[name=account]', AGENT_ACCOUNT)
    page.fill('input[name=password]', 'x')
    page.click('#btn_submit')
    # 等登录态真正建立（协议按钮或 shell 导航出现），不靠固定 sleep。
    for _ in range(40):
        if page.locator('.fn-agree').count() or page.locator('#nav').count():
            break
        page.wait_for_timeout(500)
    if page.locator('.fn-agree').count():
        page.locator('.fn-agree').first.click(force=True)
        page.wait_for_timeout(2400)
    for _ in range(6):
        if not page.locator('.layui-layer:visible').count():
            break
        btn = page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first
        if btn.count():
            btn.click(force=True)
        page.wait_for_timeout(400)
    for _ in range(30):
        if page.locator('#nav').count():
            break
        page.wait_for_timeout(500)
    assert page.locator('#nav').count(), 'agent login did not reach shell'


def open_form(page):
    """回到报表查询表单：结果列表页会把表单隐藏，每次查询前先回 #!report。"""
    page.evaluate('()=>G.util.setHash("#!report")')
    page.wait_for_timeout(800)
    if not page.locator('#report input[type="submit"]').count():
        link = page.locator(REPORT_LINK)
        if link.count():
            link.first.click(force=True)
            page.wait_for_timeout(1500)
    page.locator('#report input[type="submit"]').wait_for(timeout=20000)
    page.locator('#report input[name="startDate"]').wait_for(timeout=20000)


def open_report(page, base):
    page.goto(base + '/App/Index', wait_until='domcontentloaded')
    page.wait_for_timeout(3000)
    open_form(page)


def hint_text(page):
    import re
    text = (page.locator('#main') if page.locator('#main').count() else page.locator('body')).inner_text()
    found = re.search(r'查询最近报表天数为\s*(\d+)\s*天', text)
    return '查询最近报表天数为%s天' % found.group(1) if found else ''


def date_attrs(page):
    return page.evaluate(
        '()=>[...document.querySelectorAll("#report input.datepicker")]'
        '.map(el=>({name:el.getAttribute("name"),min:el.getAttribute("min"),max:el.getAttribute("max"),'
        'minDate:el.getAttribute("minDate"),maxDate:el.getAttribute("maxDate"),'
        'readonly:el.hasAttribute("readonly")}))')


def dismiss_layers(page):
    """拒绝弹层是模态遮罩，不关掉会挡住下一次查询的点击。"""
    for _ in range(4):
        layer = page.locator('.layui-layer:visible')
        if not layer.count():
            return
        btn = layer.first.locator('.layui-layer-btn0, .layui-layer-close').first
        if btn.count():
            btn.click(force=True)
        page.wait_for_timeout(400)


def run_query(page, result, days, expect_status, report_type='0'):
    open_form(page)
    day = business_day()
    start = shift(day, -(days - 1))
    page.locator('#report input[name="reportType"][value="%s"]' % report_type).check()
    for name, value in (('startDate', start), ('endDate', day)):
        field = page.locator('#report input[name="%s"]' % name)
        field.click()
        field.fill(value)
        page.keyboard.press('Escape')
        page.wait_for_timeout(150)
    endpoint = '/Report/GetReportSummary' if report_type == '0' else '/Report/GetLedgerSummary'
    with page.expect_response(lambda r: urlsplit(r.url).path.endswith(endpoint),
                              timeout=20000) as pending:
        page.locator('#report input[type="submit"]').click()
    response = pending.value
    payload = response.json()
    page.wait_for_timeout(1200)
    body = page.locator('body').inner_text()
    step = {'reportType': report_type, 'endpoint': endpoint, 'days': days, 'start': start, 'end': day,
            'http': response.status, 'status': payload.get('Status'),
            'message': payload.get('Data') if payload.get('Status') == 2 else payload.get('Message'),
            'record_count': (payload.get('Data') or {}).get('RecordCount') if isinstance(payload.get('Data'), dict) else None,
            'dialogs': page.dialogs,
            'template_error': '{Template Error}' in body,
            'page_has_message': bool(payload.get('Status') == 2 and payload.get('Data')) and (
                payload['Data'] in body)}
    page.dialogs = []
    result['queries'].append(step)
    assert response.status == 200, step
    assert payload.get('Status') == expect_status, step
    assert not step['template_error'], step
    if expect_status == 2:
        assert '查询天数超过上限' in (payload.get('Data') or ''), step
        # 厂商客户端对 Status 2 以弹层展示文案；页面必须显示可读拒绝原因。
        assert step['page_has_message'], step
        page.screenshot(path=str(OUT / ('reject-%s-type%s-days%s.png'
                                       % (result.get('phase'), report_type, days))))
    elif report_type == '1':
        page.screenshot(path=str(OUT / ('ledger-%s-days%s.png' % (result.get('phase'), days))))
    dismiss_layers(page)
    return step


def phase(page, base, result, label, limit, over, endpoint):
    result['phase'] = label
    expected = HINT + '%d天' % limit
    for attempt in range(5):
        open_report(page, base)
        result['hint'] = hint_text(page)
        if result['hint'] == expected:
            break
        time.sleep(1)
    result['hint_attempts'] = attempt + 1
    result['date_inputs'] = date_attrs(page)
    assert result['hint'] == expected, result['hint']
    for report_type, name in (('0', '总账'), ('1', '分类账')):
        result['%s_limit' % name] = run_query(page, result, limit, 1, report_type)
        run_query(page, result, over, 2, report_type)
    page.screenshot(path=str(OUT / ('%s-%s.png' % (label, endpoint))), full_page=False)


def main():
    global OUT
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=str(OUT))
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    OUT = out
    state0 = STATE.read_bytes() if STATE.exists() else b'{}'
    bets0 = BETS.read_bytes() if BETS.exists() else b'[]'
    state, bets, day = seed()
    res = {'passed': False, 'scope': 'riz1489-report-limit-days',
           'base': os.popen('git -C %s rev-parse HEAD' % ROOT).read().strip(),
           'business_day': day, 'isolation': {'state': str(STATE), 'bets': str(BETS)},
           'admin_base': ADMIN, 'agent_base': AGENT, 'agent_account': AGENT_ACCOUNT,
           'phases': {}, 'queries': [], 'pageerrors': [], 'external_blocked': 0}
    try:
        STATE.write_text(json.dumps(state, ensure_ascii=False), encoding='utf-8')
        BETS.write_text(json.dumps(bets, ensure_ascii=False), encoding='utf-8')
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.launch(args=['--no-sandbox', '--disable-background-networking'])
            res['chromium'] = browser.version
            context = browser.new_context(viewport={'width': 1650, 'height': 950})
            def guard(route):
                url = urlsplit(route.request.url)
                if url.hostname == '127.0.0.1':
                    if route.request.method != 'GET':
                        # 入口测速/登录是本地既有表单提交；登记路径，不参与产品断言。
                        res.setdefault('local_non_get', []).append(
                            '%s %s' % (route.request.method, url.path))
                    route.continue_()
                    return
                # 测速页会探测本机外网 IP/延迟，属既有页面行为，单独登记不参与断言。
                probe = any(x in url.netloc for x in ('hinet.net', 'baidu.com', 'ipify', 'ipinfo'))
                if probe:
                    res['speedtest_probe'] = res.get('speedtest_probe', 0) + 1
                else:
                    res['external_blocked'] += 1
                    res.setdefault('blocked_urls', []).append(url.geturl()[:160])
                route.abort()

            context.route('**/*', guard)
            page = context.new_page()
            page.dialogs = []
            page.on('pageerror', lambda e: res['pageerrors'].append(str(e)[:200]))
            page.on('dialog', lambda d: (page.dialogs.append(d.message), d.dismiss()))

            # 阶段 1：默认配置
            for name, base, label, limit, over, login in (
                    ('default-admin', ADMIN, 'default', 45, 46, None),
                    ('default-agent', AGENT, 'default', 30, 31, agent_login)):
                box = {'queries': []}
                res['queries'] = box['queries']
                try:
                    if login:
                        login(page, base)
                    phase(page, base, box, label, limit, over, name.split('-')[-1])
                except Exception as exc:
                    box['error'] = repr(exc)
                    page.screenshot(path=str(OUT / ('%s-error.png' % name)), full_page=False)
                res['phases'][name] = box

            # 阶段 2：改 state 配置（不重启服务）后两端同步生效。
            # 必须先写 state 再登录：state 里带会话，登录后覆盖会把刚建立的会话冲掉。
            changed = dict(state, report_limit_days={'company': 30, 'middle': 20})
            STATE.write_text(json.dumps(changed, ensure_ascii=False), encoding='utf-8')
            for name, base, limit, over, login in (
                    ('config-admin', ADMIN, 30, 31, None),
                    ('config-agent', AGENT, 20, 21, agent_login)):
                box = {'queries': []}
                res['queries'] = box['queries']
                try:
                    if login:
                        login(page, base)
                    phase(page, base, box, 'config30-20', limit, over, name.split('-')[-1])
                except Exception as exc:
                    box['error'] = repr(exc)
                    page.screenshot(path=str(OUT / ('%s-error.png' % name)), full_page=False)
                res['phases'][name] = box

            browser.close()
        res['passed'] = (not res['pageerrors'] and res['external_blocked'] == 0
                         and len(res['phases']) == 4 and not any('error' in x for x in res['phases'].values()))
    except Exception as exc:
        res['exception'] = repr(exc)
    finally:
        STATE.write_bytes(state0)
        BETS.write_bytes(bets0)
        (out / 'result.json').write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps({k: res.get(k) for k in ('passed', 'exception', 'external_blocked', 'pageerrors')},
                         ensure_ascii=False))
        for name, data in (res.get('phases') or {}).items():
            print(name, data.get('hint'), [(q['days'], q['status'], q['message']) for q in data.get('queries', [])])
    return 0 if res.get('passed') else 1


if __name__ == '__main__':
    sys.exit(main())
