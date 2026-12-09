#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""真实点击 shell 游戏菜单，验证 9 个游戏 iframe 切换。

只访问本地 127.0.0.1；不登录真实站、不重启服务、不直接改 iframe URL。
2301 通过 hover 展开“更多游戏”下拉后真实点击菜单项。
"""
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import sync_playwright

import local_sim_harness  # noqa: F401
ROOT = Path('/opt/workspaces/other-project')
OUTDIR = ROOT / 'capture-evidence/local-verification/game-switch'
RESULT = OUTDIR / 'result.json'
GAMES = [
    {'id': '2001', 'type': 1}, {'id': '2002', 'type': 1}, {'id': '2003', 'type': 1},
    {'id': '2102', 'type': 2}, {'id': '2103', 'type': 2},
    {'id': '2202', 'type': 3}, {'id': '2203', 'type': 3},
    {'id': '2300', 'type': 4}, {'id': '2301', 'type': 4},
]
EXPECTED_UPSTREAM_404 = {
    '/SystemLog/GetOddsChangeMarquee',
    '/Htmls/Report/betpackagelist.html',
    '/Htmls/Monitor/zongh.html',
}
LOCAL_HOSTS = {'127.0.0.1', 'localhost'}


def compact_text(s):
    return re.sub(r'\s+', ' ', s or '').strip()


def norm_path(url):
    path = urlsplit(url or '').path
    return re.sub(r'^/\(S\([^)]+\)\)', '', path)


def url_game_id(url):
    try:
        return (parse_qs(urlsplit(url or '').query).get('GameId') or [None])[0]
    except Exception:
        return None


def url_kind(url, local_port):
    try:
        parts = urlsplit(url or '')
        host = parts.hostname
        if host in LOCAL_HOSTS:
            port = parts.port or (443 if parts.scheme == 'https' else 80)
            return 'local' if int(port) == int(local_port) else 'other-local'
        if host:
            return 'external'
    except Exception:
        pass
    return 'unknown'


def is_expected_upstream_404(url, status):
    return int(status) == 404 and norm_path(url) in EXPECTED_UPSTREAM_404


def login(page, base):
    page.goto(base + '/', wait_until='domcontentloaded', timeout=10000)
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
    page.fill('input[name=account]', ('huiyuan1111' if ':18084' in base else 'zzkk688888'))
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
    page.wait_for_selector('#lottery_list .item[domain]', timeout=10000)
    page.wait_for_selector('iframe[name="ifr_main"]', state='attached', timeout=10000)


def main_frame(page):
    return next((f for f in page.frames if f.name == 'ifr_main'), None)


def frame_probe_expression():
    return '''() => {
        const body = document.body;
        const text = body ? body.innerText : '';
        const g = window.Global || {};
        return {
            url: location.href,
            hash: location.hash,
            readyState: document.readyState,
            globalGameId: (g.GameId === undefined ? null : g.GameId),
            globalGameType: (g.GameType === undefined ? null : g.GameType),
            textLength: text.length,
            textSample: text.slice(0, 240),
            title: document.title || '',
            bodyChildren: body ? body.children.length : 0
        };
    }'''


def wait_game_frame(page, gid, timeout_ms=10000):
    deadline = time.monotonic() + timeout_ms / 1000.0
    last = 'ifr_main missing'
    while time.monotonic() < deadline:
        fr = main_frame(page)
        if fr:
            try:
                url = fr.url
                last = url
                if url_game_id(url) == str(gid) and urlsplit(url).path.endswith('/g/App/Index'):
                    state = fr.evaluate(frame_probe_expression())
                    if str(state.get('globalGameId')) == str(gid) and state.get('readyState') in ('interactive', 'complete'):
                        return fr
            except Exception as exc:
                last = '%s; evaluate error: %s' % (last, exc)
        page.wait_for_timeout(120)
    raise TimeoutError('等待 GameId=%s 的 /g/App/Index iframe 超时；最后状态：%s' % (gid, last))


def probe_frame(fr):
    last_exc = None
    for _ in range(4):
        try:
            return fr.evaluate(frame_probe_expression())
        except Exception as exc:
            last_exc = exc
            time.sleep(0.25)
    raise last_exc or RuntimeError('iframe probe failed')


def active_element_state(page, gid):
    return page.evaluate('''gid => {
        const items = [...document.querySelectorAll('#lottery_list .item[domain]')];
        const x = items.find(el => (el.getAttribute('domain') || '').includes('GameId=' + gid));
        if (!x) return null;
        const more = x.closest('.link-more');
        return {
            text: (x.innerText || '').trim().replace(/\s+/g, ' '),
            className: x.className || '',
            isActive: (x.className || '').split(/\s+/).includes('active'),
            insideMoreDropdown: !!more,
            moreDropdownActive: !!(more && (more.className || '').split(/\s+/).includes('active')),
            moreLabel: more ? ((more.querySelector('#more_game_name') || {}).textContent || '').trim() : null
        };
    }''', str(gid))


def expand_more_dropdown(page, gid):
    more = page.locator('.link-more').first
    item = page.locator('#lottery_list .item[domain*="GameId=%s"]' % gid).first
    more.hover(timeout=3000)
    deadline = time.monotonic() + 2.5
    while time.monotonic() < deadline:
        try:
            if item.is_visible():
                return True, 'hover .link-more（CSS :hover 展开）'
        except Exception:
            pass
        page.wait_for_timeout(100)
    return False, 'hover .link-more（CSS :hover 展开）'


def classify_console(entries, local_port):
    local, external = [], []
    for e in entries:
        if e.get('type') != 'error':
            continue
        loc = (e.get('location') or {}).get('url') or ''
        kind = url_kind(loc, local_port) if loc else 'local'
        if kind == 'external':
            external.append(e)
        elif is_expected_upstream_404(loc, 404):
            external.append(e | {'classification': 'expected_upstream404_console_echo'})
        else:
            local.append(e)
    return local, external


def classify_responses(entries, local_port):
    local_all, expected, unexpected, external = [], [], [], []
    for e in entries:
        kind = url_kind(e.get('url'), local_port)
        if kind == 'external':
            external.append(e)
            continue
        if kind in ('local', 'other-local', 'unknown'):
            local_all.append(e)
            if is_expected_upstream_404(e.get('url'), e.get('status')):
                expected.append(e)
            else:
                unexpected.append(e)
    return local_all, expected, unexpected, external


def open_business_page(page, end):
    navtext = '下注状况' if end == 'member' else '即时注单'
    try:
        page.locator('a').filter(has_text=navtext).first.click(timeout=3000)
        page.wait_for_timeout(2200)
        return {'status': 'clicked', 'nav_text': navtext, 'error': None}
    except Exception as exc:
        return {'status': 'failed', 'nav_text': navtext, 'error': str(exc)}


def initial_switch_to_2300(page):
    try:
        loc = page.locator('#lottery_list .item[domain*="GameId=2300"]').first
        text = compact_text(loc.inner_text(timeout=2000))
        loc.click(timeout=4000)
        wait_game_frame(page, '2300', timeout_ms=10000)
        page.wait_for_timeout(1200)
        return {'status': 'clicked', 'game_id': '2300', 'element_text': text, 'error': None}
    except Exception as exc:
        return {'status': 'failed', 'game_id': '2300', 'element_text': None, 'error': str(exc)}


def verify_end(pw, end, base):
    port = urlsplit(base).port or 80
    browser = pw.chromium.launch(headless=True, args=['--no-sandbox'])
    page = browser.new_context(viewport={'width': 1800, 'height': 1000}, ignore_https_errors=True).new_page()
    logs = {'pageerror': [], 'console': [], 'responses': []}
    page.on('pageerror', lambda e: logs['pageerror'].append({'message': str(e), 'stack': getattr(e, 'stack', '')}))
    page.on('console', lambda m: logs['console'].append({'type': m.type, 'text': m.text, 'location': m.location}))
    page.on('response', lambda r: logs['responses'].append({'status': r.status, 'url': r.url, 'resourceType': r.request.resource_type}) if r.status >= 400 else None)
    endout = {'base': base, 'setup': {}, 'games': [], 'summary': {}}
    try:
        login(page, base)
        wait_game_frame(page, '2001', timeout_ms=9000)
        endout['setup']['login'] = 'passed'
        endout['setup']['business_page'] = open_business_page(page, end)
        endout['setup']['initial_switch_to_2300'] = initial_switch_to_2300(page)
    except Exception as exc:
        endout['setup']['login'] = 'failed'
        endout['setup']['error'] = str(exc)

    for game in GAMES:
        gid = game['id']
        logs['pageerror'].clear()
        logs['console'].clear()
        logs['responses'].clear()
        row = {
            'game_id': gid,
            'expected_game_type': game['type'],
            'click': {
                'clicked': False,
                'selector': '#lottery_list .item[domain*="GameId=%s"]' % gid,
                'element_text': None,
                'already_active': None,
                'dropdown_required': gid == '2301',
                'dropdown_expanded': None,
                'dropdown_expand_method': None,
                'click_error': None,
            },
            'iframe': {},
            'active_element': None,
            'errors': {},
            'screenshot': None,
            'status': 'failed',
            'failure_reasons': [],
        }
        shot = OUTDIR / end / ('%s.png' % gid)
        try:
            shot.parent.mkdir(parents=True, exist_ok=True)
            if endout['setup'].get('login') != 'passed':
                row['failure_reasons'].append('登录或 shell 初始化失败：%s' % endout['setup'].get('error', 'unknown'))
            else:
                loc = page.locator(row['click']['selector']).first
                before = active_element_state(page, gid)
                row['click']['already_active'] = bool(before and before.get('isActive'))
                row['click']['element_text'] = compact_text(loc.inner_text(timeout=2000))
                if gid == '2301':
                    expanded, method = expand_more_dropdown(page, gid)
                    row['click']['dropdown_expanded'] = expanded
                    row['click']['dropdown_expand_method'] = method
                    if not expanded:
                        row['failure_reasons'].append('更多游戏下拉未展开，未执行 2301 点击')
                if gid != '2301' or row['click']['dropdown_expanded']:
                    try:
                        loc.click(timeout=4000)
                        row['click']['clicked'] = True
                    except Exception as exc:
                        row['click']['click_error'] = str(exc)
                        row['failure_reasons'].append('真实点击失败：%s' % exc)
                if row['click']['clicked']:
                    try:
                        fr = wait_game_frame(page, gid, timeout_ms=10000)
                        page.wait_for_timeout(1400)
                        fr = main_frame(page) or fr
                        state = probe_frame(fr)
                        state['urlGameId'] = url_game_id(state.get('url'))
                        state['urlHasExpectedGameId'] = state['urlGameId'] == gid
                        state['globalGameIdMatches'] = str(state.get('globalGameId')) == gid
                        state['globalGameTypeMatches'] = str(state.get('globalGameType')) == str(game['type'])
                        row['iframe'] = state
                        if not state['urlHasExpectedGameId']:
                            row['failure_reasons'].append('iframe URL GameId 不匹配：%s' % state.get('url'))
                        if not state['globalGameIdMatches']:
                            row['failure_reasons'].append('iframe Global.GameId=%r，期望 %s' % (state.get('globalGameId'), gid))
                        if not state['globalGameTypeMatches']:
                            row['failure_reasons'].append('iframe Global.GameType=%r，期望 %s' % (state.get('globalGameType'), game['type']))
                        if not state.get('textLength'):
                            row['failure_reasons'].append('iframe 文本长度为 0')
                    except Exception as exc:
                        row['failure_reasons'].append('iframe 状态等待/读取失败：%s' % exc)
                row['active_element'] = active_element_state(page, gid)
        except Exception as exc:
            row['failure_reasons'].append('验证流程异常：%s' % exc)
        finally:
            try:
                page.screenshot(path=str(shot), full_page=True, timeout=5000)
                row['screenshot'] = str(shot.relative_to(ROOT))
            except Exception as exc:
                row['failure_reasons'].append('截图失败：%s' % exc)

        console_local, console_external = classify_console(list(logs['console']), port)
        local_all, expected404, unexpected, external_resp = classify_responses(list(logs['responses']), port)
        pageerrors = []
        external_pageerrors = []
        for e in list(logs['pageerror']):
            msg = e.get('message', '')
            if 'ERR_NAME_NOT_RESOLVED' in msg or 'ERR_INTERNET_DISCONNECTED' in msg:
                external_pageerrors.append(e)
            else:
                pageerrors.append(e)
        row['errors'] = {
            'pageerrors': pageerrors,
            'console_errors': console_local,
            'local_4xx_5xx': local_all,
            'expected_upstream404': expected404,
            'unexpected_local_4xx_5xx': unexpected,
            'external_noise': {
                'responses': external_resp[:10],
                'console_errors': console_external[:10],
                'pageerrors': external_pageerrors[:10],
                'response_count': len(external_resp),
                'console_error_count': len(console_external),
                'pageerror_count': len(external_pageerrors),
            },
        }
        if pageerrors:
            row['failure_reasons'].append('本地 pageerror %d 条' % len(pageerrors))
        if console_local:
            row['failure_reasons'].append('本地 console error %d 条' % len(console_local))
        if unexpected:
            row['failure_reasons'].append('意外本地 4xx/5xx %d 条' % len(unexpected))
        if endout['setup'].get('login') == 'passed' and not row['click']['clicked'] and not any('真实点击失败' in x for x in row['failure_reasons']):
            row['failure_reasons'].append('未完成真实点击')
        if gid == '2301' and not row['click'].get('dropdown_expanded'):
            if not any('更多游戏下拉' in x for x in row['failure_reasons']):
                row['failure_reasons'].append('2301 未通过更多游戏下拉进入')
        row['failure_reasons'] = list(dict.fromkeys(row['failure_reasons']))
        row['status'] = 'passed' if not row['failure_reasons'] else 'failed'
        endout['games'].append(row)

    passed = sum(1 for x in endout['games'] if x['status'] == 'passed')
    endout['summary'] = {
        'total': len(endout['games']),
        'passed': passed,
        'failed': len(endout['games']) - passed,
        'unexpected_local_4xx_5xx_count': sum(len(x['errors'].get('unexpected_local_4xx_5xx', [])) for x in endout['games']),
        'expected_upstream404_count': sum(len(x['errors'].get('expected_upstream404', [])) for x in endout['games']),
        'pageerror_count': sum(len(x['errors'].get('pageerrors', [])) for x in endout['games']),
        'console_error_count': sum(len(x['errors'].get('console_errors', [])) for x in endout['games']),
    }
    browser.close()
    return endout


def main():
    OUTDIR.mkdir(parents=True, exist_ok=True)
    out = {
        'meta': {
            'generated_at': datetime.now(timezone.utc).isoformat(),
            'tool': 'tools/verify_game_switch.py',
            'scope': '仅访问 127.0.0.1 本地会员/代理 shell；2301 通过更多游戏下拉真实点击；不直接改 URL',
            'transition_precondition': '正式逐项点击前先真实点击 2300，使 2001 也从未激活状态发生真实切换',
            'games': GAMES,
        },
    }
    with sync_playwright() as pw:
        for end, base in [('member', local_sim_harness.base_url('member')), ('agent', local_sim_harness.base_url('agent'))]:
            out[end] = verify_end(pw, end, base)
    total = sum(out[end]['summary']['total'] for end in ('member', 'agent'))
    passed = sum(out[end]['summary']['passed'] for end in ('member', 'agent'))
    out['summary'] = {'total': total, 'passed': passed, 'failed': total - passed, 'all_passed': passed == total}
    RESULT.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding='utf-8')
    printable = {
        'result': str(RESULT),
        'summary': out['summary'],
        'member': out['member']['summary'],
        'agent': out['agent']['summary'],
        'failed': [
            {'end': end, 'game_id': x['game_id'], 'reasons': x['failure_reasons']}
            for end in ('member', 'agent') for x in out[end]['games'] if x['status'] != 'passed'
        ],
    }
    print(json.dumps(printable, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
