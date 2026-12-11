#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""三端浏览器混合路由冒烟（本机 nginx，不触真实站）。

用 Chromium host-resolver-rules 把 *.hq888888.cc 固定到 127.0.0.1，保留真实 Host；
同一浏览器会话里验证“页面/未迁移 API 落 sim，Report//api//Bet/DoBet 落 Go”。
只读验证为主；会员 Go 写桥用 0 元非法注探测，不会成交/扣款。密码只从 600 secrets 读取，
证据不输出密码或 cookie 值。
"""
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding

ROOT = Path('/opt/workspaces/other-project')
OUTDIR = ROOT / 'capture-evidence' / 'local-verification' / 'mixed-route-smoke'
OUTDIR.mkdir(parents=True, exist_ok=True)
RESULT = OUTDIR / 'result.json'
SIM_SECRET = Path('/opt/ops/secrets/daxin-sim-test-accounts.env')
REAL_SECRET = Path('/opt/ops/secrets/daxin.env')
RESOLVER = '--host-resolver-rules=MAP *.hq888888.cc 127.0.0.1'
sys.path.insert(0, str(ROOT / 'shared'))
import sim  # noqa: E402


def rsa_enc(text):
    pem = open(os.path.join(sim.BASE, 'local_rsa_private.pem'), 'rb').read()
    key = serialization.load_pem_private_key(pem, password=None).public_key()
    return key.encrypt(text.encode(), padding.PKCS1v15()).hex().upper()


def load_secret(fp, key):
    if not fp.exists():
        return ''
    for line in fp.read_text().splitlines():
        if '=' in line and not line.startswith('#'):
            k, v = line.split('=', 1)
            if k.strip() == key:
                return v.strip()
    return ''


def sanitize_url(url):
    parts = urllib.parse.urlsplit(url)
    query = []
    for k, v in urllib.parse.parse_qsl(parts.query, keep_blank_values=True):
        if k.lower() in {'token', 'info', 'password', 'session', 'sessionid', 'sid', 'secret', 'key'}:
            v = 'redacted'
        if k != '_':
            query.append((k, v))
    path = re.sub(r'/\(S\([^)]+\)\)', '/(S(redacted))', parts.path)
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, path, urllib.parse.urlencode(query), parts.fragment))


def close_layers(scope, rounds=4):
    page = scope.page if hasattr(scope, 'page') else scope
    for _ in range(rounds):
        try:
            if not scope.locator('.layui-layer:visible').count():
                break
            scope.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True, timeout=1200)
        except Exception:
            break
        page.wait_for_timeout(260)


def entry_login(page, base, account, password):
    page.goto(base + '/', wait_until='domcontentloaded', timeout=12000)
    page.fill('input[name=SafeCode]', 'x', timeout=8000)
    page.eval_on_selector('form[action="/App/TestSpeed"]', 'f=>f.removeAttribute("target")')
    page.click('input[type=submit]')
    page.wait_for_timeout(800)
    if page.locator('.fn-line-type[name="0"]').count():
        page.click('.fn-line-type[name="0"]')
        page.wait_for_timeout(350)
    if page.locator('.fn-device-type[name="0"]').count():
        page.click('.fn-device-type[name="0"]')
        page.wait_for_timeout(350)
    page.wait_for_selector('a.url', timeout=10000)
    page.locator('a.url').first.click()
    page.wait_for_timeout(900)
    page.wait_for_selector('input[name=account]', timeout=10000)
    page.fill('input[name=account]', account)
    page.fill('input[name=password]', password)
    page.click('#btn_submit')
    page.wait_for_timeout(3200)
    for _ in range(3):
        try:
            if page.locator('.fn-agree').count() and page.locator('.fn-agree').first.is_visible():
                page.locator('.fn-agree').first.click(force=True, timeout=1200)
                page.wait_for_timeout(1500)
        except Exception:
            pass
        close_layers(page, 2)
    close_layers(page, 4)


def fetch_json(page, path):
    return page.evaluate('''async path => {
      const r = await fetch(path, {headers:{'X-Requested-With':'XMLHttpRequest'}});
      const text = await r.text();
      let json = null;
      try { json = JSON.parse(text); } catch (e) {}
      return {httpStatus:r.status, text:text.slice(0,500), json};
    }''', path)


def post_dobet_zero(page, probe_game):
    payload = {
        'gameId': int(probe_game['gameId']),
        'periodNo': str(probe_game['periodNo']),
        'betItems': [{
            'betNo': int(probe_game['betNo']),
            'betNoFullName': probe_game['betNoFullName'],
            'odds': float(probe_game['odds']),
            'betMoney': 0,
        }],
    }
    return page.evaluate('''async payload => {
      const body = new URLSearchParams({betParams: JSON.stringify(payload)});
      const r = await fetch('/Bet/DoBet', {
        method:'POST',
        headers:{'Content-Type':'application/x-www-form-urlencoded','X-Game-Id':String(payload.gameId),'X-Requested-With':'XMLHttpRequest'},
        body: body.toString(),
      });
      const text = await r.text();
      let json = null;
      try { json = JSON.parse(text); } catch (e) {}
      return {httpStatus:r.status, text:text.slice(0,500), json};
    }''', payload)


def step(rows, name, passed, detail=None, skipped=False):
    row = {'name': name, 'passed': bool(passed)}
    if skipped:
        row['skipped'] = True
    if detail is not None:
        row['detail'] = detail
    rows.append(row)
    print(('SKIP' if skipped else ('PASS' if passed else 'FAIL')), name, json.dumps(detail, ensure_ascii=False)[:260] if detail is not None else '', flush=True)


def cookie_names(context, host):
    return sorted({c.get('name') for c in context.cookies('http://' + host)})


def verify_bridge_cookie_scope(context, host, end, rows):
    cookie_name = 'daxin_go_session'
    candidates = [
        urllib.parse.urlsplit(mixed_base(name + '.hq888888.cc')).hostname
        for name in ('member', 'agent', 'admin', 'manage')
    ] + ['hq888888.cc', '2001.hq888888.cc', '2103.hq888888.cc']
    checked_hosts = sorted(set(candidates) - {host})
    unexpected_hosts = [name for name in checked_hosts if cookie_name in cookie_names(context, name)]
    # Chromium stores domain cookies with a leading dot. Playwright's URL
    # filter also matches child hosts for host-only cookies, so inspect the scope directly.
    domains = sorted({c['domain'] for c in context.cookies() if c['name'] == cookie_name})
    step(rows, end + '_go_bridge_cookie_host_only',
         domains == [host] and cookie_name in cookie_names(context, host) and not unexpected_hosts,
         {'issued_host': host, 'cookie_domains': domains, 'checked_hosts': checked_hosts,
          'unexpected_hosts': unexpected_hosts})


def business_open_now():
    hour = time.localtime().tm_hour
    return hour >= 9 or hour < 4


def direct_json_via_nginx(base, path):
    """用 127.0.0.1 + Host 读本机 nginx，避免 context.request/系统 DNS 走到公网。"""
    parts = urllib.parse.urlsplit(base)
    port = parts.port or 80
    req = urllib.request.Request(
        'http://127.0.0.1:%d%s' % (port, path),
        headers={'Host': parts.hostname, 'User-Agent': 'mixed-route-gate/1.0'},
    )
    with urllib.request.urlopen(req, timeout=6) as resp:
        return resp.status, json.loads(resp.read().decode('utf-8'))


# 每个游戏类型取一个静态基线中确定存在且未停押的投注项；0 元探测不会成交，
# 只要求它能通过 Go 的存在性/赔率校验，从而稳定走到金额校验。
PROBE_ITEMS = {
    2001: {'betNo': 201101, 'betNoFullName': '冠军-大', 'odds': 9.9135},
    2002: {'betNo': 201101, 'betNoFullName': '冠军-大', 'odds': 9.9135},
    2003: {'betNo': 201101, 'betNoFullName': '冠军-大', 'odds': 9.9135},
    2102: {'betNo': 100201, 'betNoFullName': '第一球 大', 'odds': 1.9827},
    2103: {'betNo': 100201, 'betNoFullName': '第一球 大', 'odds': 1.9827},
    2202: {'betNo': 400201, 'betNoFullName': '正码一 大', 'odds': 1.9826},
    2203: {'betNo': 400201, 'betNoFullName': '正码一 大', 'odds': 1.9826},
    2300: {'betNo': 1300104, 'betNoFullName': '点数 4', 'odds': 49.38},
    2301: {'betNo': 1300104, 'betNoFullName': '点数 4', 'odds': 49.38},
}


def choose_open_probe_game(base, min_close_cd=10):
    """在九游戏里找足够远离封盘时间的探测窗口；找不到就显式 skip。"""
    candidates = []
    for gid in PROBE_ITEMS:
        try:
            status, payload = direct_json_via_nginx(base, '/api/draw/current?game_id=%d' % gid)
            data = payload.get('Data') or {}
            row = dict(PROBE_ITEMS[gid])
            row.update({
                'gameId': gid,
                'periodNo': data.get('PeriodNo'),
                'isClosed': bool(data.get('IsClosed')),
                'closeCd': int(data.get('CloseCd') or 0),
                'http': status,
            })
            candidates.append({k: row[k] for k in ('gameId', 'isClosed', 'closeCd')})
            if status == 200 and payload.get('Status') == 1 and not row['isClosed'] and row['closeCd'] >= min_close_cd and row['periodNo']:
                row['candidates'] = candidates
                return row
        except Exception as exc:
            candidates.append({'gameId': gid, 'error': type(exc).__name__})
    return {'error': 'no game open with enough close buffer', 'candidates': candidates}


def mixed_base(host):
    port = os.environ.get('DAXIN_MIXED_ROUTE_PORT', '').strip()
    prefix = os.environ.get('DAXIN_MIXED_HOST_PREFIX', '').strip()
    suffix = ':' + port if port and port != '80' else ''
    return 'http://' + prefix + host + suffix


def bridge_login_request(context, base, account, password):
    """本机 nginx 调 /Member/DoLogin 并把 Go 桥 cookie 注入浏览器 context。

    不能走 context.request：Playwright APIRequestContext 不继承 Chromium 的
    host-resolver-rules，可能绕出本机。这里固定 127.0.0.1 + Host 头。
    """
    parts = urllib.parse.urlsplit(base)
    host = parts.hostname
    port = parts.port or 80
    body = urllib.parse.urlencode({'Info': rsa_enc(account + ',' + password)}).encode()
    req = urllib.request.Request(
        'http://127.0.0.1:%d/Member/DoLogin' % port, data=body,
        headers={'Host': host, 'Content-Type': 'application/x-www-form-urlencoded', 'User-Agent': 'Mozilla/5.0'},
    )
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            payload = json.loads(resp.read().decode() or '{}')
            set_cookies = resp.headers.get_all('Set-Cookie') or []
            status = resp.status
    except Exception as exc:
        return 0, {'Status': 0, 'Data': repr(exc)[:160]}
    for header in set_cookies:
        first = header.split(';', 1)[0]
        name, sep, value = first.partition('=')
        if sep and name == 'daxin_go_session':
            # Do not normalize a domain-scoped upstream cookie into a host-only one.
            attributes = [part.strip().split('=', 1)[0].lower() for part in header.split(';')[1:]]
            if 'domain' in attributes:
                return status, {'Status': 0}
            context.add_cookies([{
                'name': name, 'value': value, 'domain': host, 'path': '/',
                'httpOnly': True, 'sameSite': 'Lax',
            }])
    return status, payload


def run_end(browser, end, base, account, password, rows, evidence):
    context = browser.new_context(viewport={'width': 1500, 'height': 920})
    page = context.new_page()
    page_errors = []
    page.on('pageerror', lambda e: page_errors.append(str(e)[:240]))
    host = urllib.parse.urlsplit(base).hostname
    try:
        entry_login(page, base, account, password)
        fallback_used = False
        bridge_status = None
        frame = next((f for f in page.frames if f.name == 'ifr_main'), None)
        shell_ok = ('/App/Index' in page.url) or bool(frame)
        # 管理端 sim 的 RSA 登录链目前只签 Go 桥、不签本地 shell 会话（capture_local_admin_h1.py 已记录）。
        # 门禁要测混合路由而不是该未实现登录链；用同一浏览器 cookie jar 直接调 DoLogin 后开 shell。
        if end == 'admin' and not shell_ok:
            bridge_status, bridge_body = bridge_login_request(context, base, account, password)
            if bridge_status == 200 and bridge_body.get('Status') == 1:
                fallback_used = True
                page.goto(base + '/App/Index', wait_until='domcontentloaded', timeout=10000)
                page.wait_for_timeout(2200)
                frame = next((f for f in page.frames if f.name == 'ifr_main'), None)
                shell_ok = ('/App/Index' in page.url) or bool(frame)
        url = sanitize_url(page.url)
        step_name = end + '_ui_login_shell' if end != 'admin' else end + '_shell_ready_with_bridge_fallback'
        detail = {'url': url, 'frame': bool(frame)}
        if end == 'admin':
            detail['bridge_fallback_used'] = fallback_used
            detail['bridge_api_status'] = bridge_status
        step(rows, step_name, shell_ok, detail)
        evidence[end + '_screenshot'] = 'mixed-route-smoke/' + end + '-shell.png'
        try:
            page.screenshot(path=str(OUTDIR / (end + '-shell.png')), full_page=False, timeout=8000)
        except Exception:
            pass
        names = cookie_names(context, host)
        step(rows, end + '_go_bridge_cookie_present', 'daxin_go_session' in names, {'cookie_names': names})
        verify_bridge_cookie_scope(context, host, end, rows)
        return page, context, page_errors
    except Exception as exc:
        step(rows, end + '_ui_login_shell', False, {'error': repr(exc)[:240]})
        context.close()
        return None, None, page_errors


def main():
    rows = []
    evidence = {'passed': False, 'generated_at': time.strftime('%Y-%m-%d %H:%M:%S'), 'steps': rows,
                'boundary': '本机 nginx + 本地 sim/Go；不触真实站；证据不含密码/cookie 值',
                'mixed_route_port': os.environ.get('DAXIN_MIXED_ROUTE_PORT', '80'),
                'mixed_host_prefix': os.environ.get('DAXIN_MIXED_HOST_PREFIX', '')}
    passwords = {
        'member': load_secret(SIM_SECRET, 'DAXIN_TEST_HYQA01_PASSWORD'),
        'agent': load_secret(SIM_SECRET, 'DAXIN_TEST_DXQA01_PASSWORD'),
        'admin': load_secret(REAL_SECRET, 'DAXIN_ADMIN_PASSWORD'),
    }
    missing = [k for k, v in passwords.items() if not v]
    if missing:
        step(rows, 'secret_keys_available', False, {'missing_keys': missing})
    else:
        step(rows, 'secret_keys_available', True, {'keys': ['DAXIN_TEST_HYQA01_PASSWORD', 'DAXIN_TEST_DXQA01_PASSWORD', 'DAXIN_ADMIN_PASSWORD']})

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox', RESOLVER])
        # 会员：sim 页面/会员信息 + Go draw；营业窗口内用 0 元非法注探测 Go 写桥身份解析。
        page, context, perr = run_end(browser, 'member', mixed_base('member.hq888888.cc'), 'hyqa01', passwords['member'], rows, evidence)
        if page:
            sim_info = fetch_json(page, '/Member/MemberInfo')
            step(rows, 'member_sim_memberinfo_status1', (sim_info.get('json') or {}).get('Status') == 1,
                 {'http': sim_info.get('httpStatus'), 'status': (sim_info.get('json') or {}).get('Status')})
            go_draw = fetch_json(page, '/api/draw/current?game_id=2001')
            data = (go_draw.get('json') or {}).get('Data') or {}
            step(rows, 'member_go_draw_current_status1', (go_draw.get('json') or {}).get('Status') == 1 and data.get('GameId') == 2001,
                 {'http': go_draw.get('httpStatus'), 'status': (go_draw.get('json') or {}).get('Status'), 'gameId': data.get('GameId')})
            if business_open_now():
                probe_game = choose_open_probe_game(mixed_base('member.hq888888.cc'))
                if probe_game.get('periodNo'):
                    probe = post_dobet_zero(page, probe_game)
                    body = probe.get('json') or {}
                    items = ((body.get('Data') or {}).get('BetItems') or []) if isinstance(body.get('Data'), dict) else []
                    first = items[0] if items else {}
                    ok = (probe.get('httpStatus') == 200 and body.get('Status') == 1
                          and first.get('Status') == 3 and first.get('FailReason') == '请输入正确的下注金额')
                    step(rows, 'member_go_dobet_bridge_zero_money_probe', ok,
                         {'http': probe.get('httpStatus'), 'status': body.get('Status'), 'itemStatus': first.get('Status'),
                          'failReason': first.get('FailReason'), 'message': body.get('Data') if isinstance(body.get('Data'), str) else body.get('Message'),
                          'probeGameId': probe_game.get('gameId'), 'probeCloseCd': probe_game.get('closeCd')})
                else:
                    step(rows, 'member_go_dobet_bridge_zero_money_probe', True,
                         {'reason': probe_game.get('error'), 'candidates': probe_game.get('candidates')}, skipped=True)
            else:
                step(rows, 'member_go_dobet_bridge_zero_money_probe', True, {'reason': '04:00-09:00 休市窗口，无法区分账户映射；营业时段自动执行'}, skipped=True)
            evidence['member_pageerrors'] = perr
            context.close()

        # 代理：sim 监控 + Go 报表桥（cookie 带账号名，可按名字跨 sim/Go ID 解析）。
        page, context, perr = run_end(browser, 'agent', mixed_base('agent.hq888888.cc'), 'dxqa01', passwords['agent'], rows, evidence)
        if page:
            monitor = fetch_json(page, '/Monitor/GetPageInit?GameId=2001&statMoney=1')
            step(rows, 'agent_sim_monitor_status1', (monitor.get('json') or {}).get('Status') == 1,
                 {'http': monitor.get('httpStatus'), 'status': (monitor.get('json') or {}).get('Status')})
            report = fetch_json(page, '/Report/GetReportLimitDays')
            step(rows, 'agent_go_report_bridge_status1', (report.get('json') or {}).get('Status') == 1,
                 {'http': report.get('httpStatus'), 'status': (report.get('json') or {}).get('Status'), 'message': (report.get('json') or {}).get('Message')})
            evidence['agent_pageerrors'] = perr
            context.close()

        # 管理：sim 监控 + Go 公司视角报表桥（member_id=0）。
        page, context, perr = run_end(browser, 'admin', mixed_base('manage.hq888888.cc'), 'zzkk688888', passwords['admin'], rows, evidence)
        if page:
            monitor = fetch_json(page, '/Monitor/GetPageInit?GameId=2001&statMoney=1')
            step(rows, 'admin_sim_monitor_status1', (monitor.get('json') or {}).get('Status') == 1,
                 {'http': monitor.get('httpStatus'), 'status': (monitor.get('json') or {}).get('Status')})
            report = fetch_json(page, '/Report/GetReportLimitDays')
            step(rows, 'admin_go_report_bridge_status1', (report.get('json') or {}).get('Status') == 1,
                 {'http': report.get('httpStatus'), 'status': (report.get('json') or {}).get('Status'), 'message': (report.get('json') or {}).get('Message')})
            evidence['admin_pageerrors'] = perr
            context.close()
        browser.close()

    hard_rows = [x for x in rows if not x.get('skipped')]
    evidence['summary'] = {'total': len(hard_rows), 'passed': sum(1 for x in hard_rows if x.get('passed')),
                           'failed': sum(1 for x in hard_rows if not x.get('passed')),
                           'skipped': sum(1 for x in rows if x.get('skipped'))}
    evidence['passed'] = bool(hard_rows) and all(x.get('passed') for x in hard_rows)
    RESULT.write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'passed': evidence['passed'], 'summary': evidence['summary'], 'result': str(RESULT)}, ensure_ascii=False, indent=2))
    return 0 if evidence['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
