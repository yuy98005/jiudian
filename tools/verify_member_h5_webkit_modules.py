#!/usr/bin/env python3
"""RIZ-1295: isolated WebKit login, notice, module navigation and quick-select matrix."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import Error, expect, sync_playwright

from riz1295_member_fixture import ACCOUNT, EXPECTED_NOTICES, member_sim

ROOT = Path(__file__).resolve().parents[1]
CASES = ('Layout_1', 'Layout_2', 'agreement_decline', 'agreement_accept')
ROUTES = (
    ('开奖结果', 'result', '期数'),
    ('个人资讯', 'info', '投注限制'),
    ('规则', 'rule', '重要声明'),
    ('快选配置', 'quickselect', '快选配置'),
)
STATIC = re.compile(r'^/(?:Scripts|Styles|Images|Areas|_h5_assets)/'
                    r'[\w./@-]+\.(?:js|css|png|jpe?g|gif|svg|ico|woff2?|ttf|eot)$', re.I)
ALLOWED_WRITES = {
    '/h5/member/dologin': {'POST'},
    '/member/acceptagreement': {'GET'},
    '/member/updatememberquickselect': {'POST'},
}
FORBIDDEN_PATHS = {'/bet/dobet', '/member/changepassword'}
SOURCE_FILES = [
    'daxin-member/webroot/_pages/h5/index.html',
    'daxin-member/webroot/_pages/h5/login.html',
    'daxin-member/webroot/_pages/h5/agreement.html',
    'daxin-member/webroot/_h5_assets/common/Scripts/bundle.js',
    'daxin-member/webroot/_h5_assets/common/Scripts/game-entry.js',
    'daxin-member/webroot/_h5_assets/type1/Scripts/bundle.js',
    'daxin-member/webroot/Areas/H5/Styles/app.css',
    'daxin-member/webroot/Areas/H5/Images/Default/ball-pk10.png',
    'shared/sim.py',
    'daxin-member/server.py',
    'daxin-member/webroot/Areas/H5/Scripts/Secret/Secret.js',
    'shared/entry_security.py',
    'shared/sim_isolation.py',
    'tools/riz1295_member_fixture.py',
]


def path_only(url):
    return re.sub(r'^/\(S\([^/]*\)\)', '', urlsplit(url).path).rstrip('/') or '/'


def source_hashes():
    return {name: sha256((ROOT / name).read_bytes()).hexdigest() for name in SOURCE_FILES}


def endpoint(path):
    return path.lower().rstrip('/') or '/'


def install_network(context, row, origin):
    statuses = Counter()
    writes = Counter()
    stage = {'name': 'start'}

    def only_local(route):
        request = route.request
        url = urlsplit(request.url)
        path = path_only(request.url)
        key = endpoint(path)
        same = f'{url.scheme}://{url.netloc}' == origin
        allowed_write = request.method in ALLOWED_WRITES.get(key, set())
        if not same:
            reason = 'off_origin'
        elif key in FORBIDDEN_PATHS:
            reason = 'forbidden_write'
        elif request.method != 'GET' and not allowed_write:
            reason = 'unlisted_write'
        else:
            if allowed_write:
                writes[f'{path}:{request.method}'] += 1
            return route.continue_()
        row['blocked'].append({'stage': stage['name'], 'reason': reason,
                               'method': request.method,
                               'endpoint': path.rsplit('/', 1)[-1],
                               'resource': request.resource_type})
        route.abort()

    def observe_response(response):
        path = path_only(response.url)
        if not STATIC.fullmatch(path):
            statuses[f'{path}:{response.status}'] += 1

    def block_socket(ws):
        row['blocked'].append({'stage': stage['name'], 'reason': 'websocket',
                               'host': urlsplit(ws.url).hostname})
        ws.close()

    context.route('**/*', only_local)
    context.route_web_socket('**/*', block_socket)
    context.on('response', observe_response)
    row['read_http_statuses'] = statuses
    row['write_requests'] = writes
    row['network_stage'] = stage


def decode_ball(frame):
    return frame.locator('.ball-pk10:visible').first.evaluate(r"""async el => {
        const src = getComputedStyle(el).backgroundImage.match(/^url\("(.*?)"\)$/)?.[1];
        if (!src || new URL(src).origin !== location.origin) return null;
        const img = new Image();
        img.src = src;
        await img.decode();
        return {path: new URL(src).pathname, width: img.naturalWidth, height: img.naturalHeight};
    }""")


def finish_credentials(page):
    page.locator('input[name=account]').fill(ACCOUNT)
    page.locator('input[name=password]').fill('x')
    page.locator('#btn_submit').tap()


def accept_agreement_if_needed(page):
    frame = page.frame_locator('#ifr_main')
    if '/GetAgreement' in page.url:
        notice = page.locator('.notice:visible')
        agree = page.locator('button.agree_btn:visible')
        expect(notice.or_(agree).first).to_be_visible()
        if notice.is_visible():
            expect(notice.locator('.item').first).to_be_visible()
            notice.locator('.btn_close').tap()
            expect(notice).to_have_count(0)
        agree.tap()
    expect(frame.locator('.bet_group .item:visible').first).to_be_visible()


def open_login(page, base):
    page.goto(base + '/H5/Member/Login?Token=x&device=1', wait_until='domcontentloaded')


def enter_game(page, base):
    open_login(page, base)
    finish_credentials(page)
    page.wait_for_url(re.compile(r'/H5/(?:Member/GetAgreement|App/Index)'), timeout=9000)
    accept_agreement_if_needed(page)
    frame_now = page.frame(name='ifr_main')
    assert frame_now is not None and frame_now.evaluate('Number(Global.GameId)') == 2001


def check_agreement(page, base, out, accept):
    accepts = []
    external_nav = []

    def on_request(request):
        path = path_only(request.url)
        if endpoint(path) == '/member/acceptagreement':
            accepts.append(request.method)
        if (request.is_navigation_request() and request.frame == page.main_frame
                and urlsplit(request.url).netloc != urlsplit(base).netloc):
            external_nav.append(urlsplit(request.url).hostname)

    page.on('request', on_request)
    open_login(page, base)
    finish_credentials(page)
    notice = page.locator('.notice:visible')
    expect(notice).to_be_visible()
    expect(notice.locator('.item').first).to_be_visible()
    items = notice.locator('.item')
    count = items.count()
    notice_rows = items.evaluate_all("""nodes => nodes.map(node => ({
        time: node.querySelector('.hdd')?.innerText.trim() || '',
        content: node.querySelector('.bdd')?.innerText.trim() || '',
    }))""")
    embedded_rows = page.evaluate("""() => latestNotices.map(item => ({
        time: item.CreatedTime,
        content: item.NoticeContent,
    }))""")
    fixture_matches = embedded_rows == EXPECTED_NOTICES
    notice_valid = count == len(EXPECTED_NOTICES) and notice_rows == embedded_rows and fixture_matches
    notice.locator('.btn_close').tap()
    expect(notice).to_have_count(0)
    expect(page.get_by_text('游戏协议', exact=True)).to_be_visible()
    row = {'notice_items': count, 'embedded_notice_items': len(embedded_rows),
           'notice_matches_embedded': notice_rows == embedded_rows,
           'notice_matches_fixture': fixture_matches,
           'notice_valid': notice_valid, 'accept_methods': accepts,
           'external_main_navigation': external_nav}
    if accept:
        page.locator('button.agree_btn').tap()
        frame = page.frame_locator('#ifr_main')
        expect(frame.locator('.bet_group .item:visible').first).to_be_visible()
        frame_now = page.frame(name='ifr_main')
        game_id = frame_now.evaluate('Number(Global.GameId)') if frame_now else 0
        iframe_hash = frame_now.evaluate('location.hash') if frame_now else ''
        page.screenshot(path=out / 'agreement-accept.png')
        row.update(game_id=game_id, iframe_hash=iframe_hash,
                   passed=(game_id == 2001 and iframe_hash == '#/bet' and notice_valid
                           and accepts == ['GET'] and not external_nav))
        return row

    with page.expect_request(lambda request: request.is_navigation_request()
                             and request.frame == page.main_frame) as pending:
        page.get_by_text('不同意', exact=True).tap()
    target = urlsplit(pending.value.url)
    normalized = path_only(pending.value.url)
    local = target.netloc == urlsplit(base).netloc
    safe_code_visible = False
    if local:
        expect(page.locator('input[name=SafeCode]')).to_be_visible()
        safe_code_visible = page.locator('input[name=SafeCode]').is_visible()
    page.screenshot(path=out / 'agreement-decline.png')
    row.update(decline_target_path=normalized, safe_code_visible=safe_code_visible,
               passed=(local and normalized == '/' and safe_code_visible and notice_valid
                       and not accepts and not external_nav))
    return row


def run_layout(page, layout, steps, out, row):
    frame = page.frame_locator('#ifr_main')
    body = frame.locator('body')
    menu = frame.locator('.ico_menu:visible')
    nav_popup = page.locator('.van-popup.nav:visible')
    stage = row['network_stage']
    if layout == 'Layout_2':
        stage['name'] = 'layout_setup'
        menu.tap()
        nav_popup.get_by_text('盘面切换', exact=True).tap()
        expect(page.locator('#app')).to_have_class(layout)
        page.touchscreen.tap(356, 300)
        expect(nav_popup).to_have_count(0)
    expect(page.locator('#app')).to_have_class(layout)

    def visit(label, route, marker, capture_endpoint=None):
        stage['name'] = f'visit_{route}'
        payload = None
        if capture_endpoint:
            with page.expect_response(
                    lambda response: endpoint(path_only(response.url)) == capture_endpoint
                    and response.request.method == 'GET') as pending:
                menu.tap()
                expect(nav_popup).to_be_visible()
                nav_popup.get_by_text(label, exact=True).tap()
            response = pending.value
            assert response.ok
            payload = response.json()
        else:
            menu.tap()
            expect(nav_popup).to_be_visible()
            nav_popup.get_by_text(label, exact=True).tap()
        expect(nav_popup).to_have_count(0)
        expect(body).to_contain_text(marker)
        page.wait_for_function(
            "hash => document.getElementById('ifr_main')?.contentWindow.location.hash === hash",
            arg=f'#/{route}')
        data = {'marker': marker, 'iframe_hash': f'#/{route}'}
        if route == 'result':
            sprite = decode_ball(frame)
            assert sprite and sprite['width'] and sprite['height']
            visible_balls = frame.locator('.ball-pk10:visible').count()
            assert visible_balls > 0
            data.update(sprite=sprite, visible_balls=visible_balls)
        overflow = page.evaluate('document.documentElement.scrollWidth > innerWidth + 2')
        assert not overflow, f'{route}: shell horizontal overflow'
        data['shell_horizontal_overflow'] = overflow
        screenshot = f'{layout}-{route}.png'
        page.screenshot(path=out / screenshot)
        steps[route] = {'passed': True, 'screenshot': screenshot, **data}
        return payload

    for label, route, marker in ROUTES:
        visit(label, route, marker)

    stage['name'] = 'quickselect_save_readback'
    option = frame.get_by_text('10名特码-大', exact=True)
    expect(option).not_to_have_class('item selected')
    option.tap()
    expect(option).to_have_class('item selected')
    with page.expect_response(
            lambda response: endpoint(path_only(response.url)) == '/member/updatememberquickselect'
            and response.request.method == 'POST') as pending:
        frame.get_by_role('button', name='保存', exact=True).tap()
    update = pending.value
    payload = update.json()
    posted = parse_qs(update.request.post_data or '', keep_blank_values=True).get('QuickSelectIds', [])
    dialog = frame.locator('.van-dialog:visible')
    expect(dialog).to_be_visible()
    notice = dialog.inner_text().strip()
    save_png = f'{layout}-quickselect-save.png'
    page.screenshot(path=out / save_png)
    dialog.locator('.van-dialog__confirm').tap()
    visit('个人资讯', 'info', '投注限制')
    personal = visit('快选配置', 'quickselect', '快选配置', capture_endpoint='/app/getpersonalinfo')
    catalog = personal['Data']['MemberQuickSelectList']
    selected_ids = sorted(int(item['QuickSelectId']) for item in catalog if item['IsSelected'])
    api_selected = 75 in selected_ids
    selected = option.get_attribute('class').split()
    readback_png = f'{layout}-quickselect-readback.png'
    page.screenshot(path=out / readback_png)
    steps['quickselect_save_readback'] = {
        'passed': (update.ok and payload.get('Status') == 1 and posted == ['75']
                   and '保存成功' in notice and 'selected' in selected and api_selected),
        'posted_ids': posted,
        'api_status': payload.get('Status'),
        'notice': notice,
        'selected_after_reopen': 'selected' in selected,
        'api_selected_after_reopen': api_selected,
        'reopened_selected_ids': selected_ids,
        'save_screenshot': save_png,
        'readback_screenshot': readback_png,
    }

    stage['name'] = 'doubledragons_visibility'
    if layout == 'Layout_1':
        visit('两面长龙', 'doubledragons', '两面长龙')
    else:
        menu.tap()
        expect(nav_popup).to_be_visible()
        expect(nav_popup.get_by_text('两面长龙', exact=True)).to_be_hidden()
        page.touchscreen.tap(356, 300)
        expect(nav_popup).to_have_count(0)
        steps['doubledragons'] = {'passed': True, 'entry': 'hidden in Layout_2',
                                  'menu_popup_visible': True}

    stage['name'] = 'return_to_bet'
    if layout == 'Layout_1':
        frame.get_by_text('立即下注', exact=True).tap()
    else:
        page.locator('.footer:visible').get_by_text('游戏', exact=True).tap()
    expect(frame.locator('.bet_group .item:visible').first).to_be_visible()
    frame_now = page.frame(name='ifr_main')
    assert frame_now is not None
    assert frame_now.evaluate('Number(Global.GameId)') == 2001
    assert frame_now.evaluate('location.hash') == '#/bet'
    overflow = page.evaluate('document.documentElement.scrollWidth > innerWidth + 2')
    footer = page.locator('.footer:visible').first
    expect(footer).to_be_in_viewport()
    assert not overflow
    screenshot = f'{layout}-returned-bet.png'
    page.screenshot(path=out / screenshot)
    steps['return_to_bet'] = {'passed': True, 'game_id': 2001, 'iframe_hash': '#/bet',
                              'footer_visible': footer.is_visible(),
                              'shell_horizontal_overflow': overflow,
                              'screenshot': screenshot}


def run_case(case, out, origin):
    row = {'case': case, 'passed': False, 'blocked': [], 'page_errors': 0,
           'not_covered': ['rule_touch_scroll: Playwright WebKit lacks a native touch-move channel']}
    with sync_playwright() as playwright, playwright.webkit.launch() as browser:
        row['browser_version'] = browser.version
        with browser.new_context(viewport={'width': 360, 'height': 640}, is_mobile=True,
                                 has_touch=True, service_workers='block') as context:
            install_network(context, row, origin)
            page = context.new_page()
            page.on('pageerror', lambda _: row.update(page_errors=row['page_errors'] + 1))
            page.set_default_timeout(9000)
            try:
                row['network_stage']['name'] = 'login'
                if case.startswith('Layout_'):
                    enter_game(page, origin)
                    steps = row['steps'] = {}
                    run_layout(page, case, steps, out, row)
                    row['passed'] = all(step['passed'] for step in steps.values()) and len(steps) == 7
                else:
                    row['network_stage']['name'] = 'agreement_branch'
                    row.update(check_agreement(page, origin, out, case == 'agreement_accept'))
            except (AssertionError, Error, ValueError, KeyError) as exc:
                row['error_type'] = type(exc).__name__
                row['error_summary'] = re.sub(r'https?://\S+', '<redacted>',
                                              str(exc).split('\n', 1)[0])
                try:
                    page.screenshot(path=out / f'{case}-failed.png')
                except Error:
                    pass
    statuses = row['read_http_statuses']
    writes = row['write_requests']
    row['read_http_statuses'] = dict(sorted(statuses.items()))
    row['write_requests'] = dict(sorted(writes.items()))
    expected_writes = {'/H5/Member/DoLogin:POST': 1}
    if case != 'agreement_decline':
        expected_writes['/Member/AcceptAgreement:GET'] = 1
    if case.startswith('Layout_'):
        expected_writes['/Member/UpdateMemberQuickSelect:POST'] = 1
    row['expected_writes'] = expected_writes
    row['write_requests_match'] = writes == Counter(expected_writes)
    row['passed'] = bool(row['passed'] and not row['blocked'] and not row['page_errors']
                         and row['write_requests_match'])
    row.pop('network_stage', None)
    (out / f'{case}.json').write_text(json.dumps(row, ensure_ascii=False, indent=2) + '\n',
                                      encoding='utf-8')


def require_clean_private_net(parser):
    if ({name for _, name in socket.if_nameindex()} != {'lo'}
            or os.readlink('/proc/self/ns/net') == os.readlink('/proc/1/ns/net')):
        parser.error('Run in a private loopback-only network namespace')
    overrides = ('DAXIN_MEMBER_LOCAL', 'DAXIN_STATE_FILE', 'DAXIN_BETS_FILE',
                 'DAXIN_STATE_ISOLATION_DIR', 'DAXIN_USE_SHARED_STATE',
                 'DAXIN_SESSION_BRIDGE_SECRET', 'DAXIN_ENTRY_SAFE_CODE', 'DAXIN_ADMIN_TOKEN')
    if any(os.environ.get(key) for key in overrides):
        parser.error('Run without endpoint or state overrides')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--case', choices=CASES)
    args = parser.parse_args()
    require_clean_private_net(parser)
    out = args.output.resolve()
    if args.case:
        with member_sim(ROOT) as origin:
            run_case(args.case, out, origin)
        return 0

    before = source_hashes()
    out.mkdir()
    rows = {}
    for case in CASES:
        subprocess.run([sys.executable, str(Path(__file__).resolve()),
                        '--output', str(out), '--case', case], check=True)
        rows[case] = json.loads((out / f'{case}.json').read_text(encoding='utf-8'))
    passed = sum((sum(step['passed'] for step in row['steps'].values())
                  if 'steps' in row else int(row['passed'])) for row in rows.values())
    expected = 16
    after = source_hashes()
    result = {
        'ticket': 'RIZ-1295',
        'engine': 'webkit',
        'browser_version': next(iter(rows.values())).get('browser_version'),
        'scope': 'separate disposable member sims / WebKit touch',
        'viewport': [360, 640],
        'probe_sha256': sha256(Path(__file__).read_bytes()).hexdigest(),
        'source_hashes_before': before,
        'source_hashes_after': after,
        'source_stable': before == after,
        'passed_count': passed,
        'expected_count': expected,
        'cases': rows,
        'not_covered': ['rule_touch_scroll: Playwright WebKit lacks a native touch-move channel'],
    }
    result['blocked_attempts'] = {key: sum(1 for row in rows.values()
                                           for blocked in row['blocked'] if blocked['reason'] == key)
                                  for key in ('off_origin', 'forbidden_write', 'unlisted_write', 'websocket')}
    result['passed'] = (passed == expected and all(row['passed'] for row in rows.values())
                        and not any(result['blocked_attempts'].values())
                        and result['source_stable'])
    (out / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n',
                                     encoding='utf-8')
    print(f'{passed}/{expected}: {out}')
    return int(not result['passed'])


if __name__ == '__main__':
    raise SystemExit(main())
