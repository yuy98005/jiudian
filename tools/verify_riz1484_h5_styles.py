#!/usr/bin/env python3
"""Measure and capture H5 A/B on an isolated 390x844 mobile viewport."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import secrets
import socket
import sys
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

READS = {
    '/H5/App/Index', '/Company/RedirectToGame', '/Bet/GetBetData', '/Member/MemberInfo',
    '/Member/GetQuickSelectBetOddsData', '/Notice/GetLatestNotices', '/Notice/GetUpdateData',
}
STATIC = re.compile(r'^/(?:Scripts|Styles|Images|Areas|_h5_assets)/'
                    r'[\w./@-]+\.(?:js|css|png|jpe?g|gif|svg|ico|woff2?|ttf|eot)$', re.I)
MEASURE = """els => els.map(el => {
    const r = el.getBoundingClientRect(), s = getComputedStyle(el);
    const props = ['fontSize', 'fontWeight', 'lineHeight', 'padding', 'margin',
                   'color', 'backgroundColor', 'borderTopWidth', 'borderTopColor'];
    return {box: [r.x, r.y, r.width, r.height].map(n => Math.round(n * 100) / 100),
            ...Object.fromEntries(props.map(p => [p, s[p]]))};
})"""
SWITCH = '\u76d8\u9762\u5207\u6362'
A_FOOTER = '\u5feb\u9009 \u91cd\u7f6e \u6295\u6ce8 \u4e0b\u6ce8\u72b6\u51b5'.split()
B_FOOTER = '\u6e38\u620f \u5f00\u5956 \u5feb\u9009 \u672a\u7ed3'.split()
B_MENU = (
    '\u4e3b\u9875 \u4e2a\u4eba\u8d44\u8baf \u4fee\u6539\u5bc6\u7801 \u672a\u7ed3\u660e\u7ec6 '
    '\u4eca\u65e5\u5df2\u7ed3 \u4e24\u5468\u62a5\u8868 \u5f00\u5956\u7ed3\u679c '
    '\u5feb\u9009\u914d\u7f6e \u65b9\u5f0f\u6295 \u89c4\u5219 \u7f51\u7edc\u6d4b\u901f '
    + SWITCH + ' \u9000\u51fa'
).split()


def measure(scope, selectors):
    return {key: scope.locator(selector).evaluate_all(MEASURE) for key, selector in selectors.items()}


def snapshot_differences(a, b):
    # The real capture rounds boxes to whole pixels and deduplicates like elements.
    differences = []

    def compare(case, name, index=0, box=None, **styles):
        if len(case[name]) <= index:
            differences.append(f'{name}[{index}]: missing')
            return
        actual = case[name][index]
        if box and any(abs(got - want) > 1 for got, want in zip(actual['box'], box)):
            differences.append(f'{name}[{index}].box: {actual["box"]} != {box}')
        for prop, want in styles.items():
            if actual[prop] != want:
                differences.append(f'{name}[{index}].{prop}: {actual[prop]} != {want}')

    for case in (a, b):
        compare(case, 'root', box=(0, 0, 390, 844), fontSize='14px')
        for element in ('wrapper', 'iframe'):
            compare(case, element, box=(0, 0, 390, 797))
        compare(case, 'footer', box=(0, 797, 390, 47), lineHeight='46px',
                borderTopWidth='1px', borderTopColor='rgb(241, 241, 241)')
        compare(case, 'header', box=(0, 0, 390, 46), color='rgb(255, 255, 255)')
        compare(case, 'header_title', fontSize='16px', fontWeight='500', lineHeight='24px')
        compare(case, 'main', box=(0, 46, 390, 751))
        compare(case, 'balance_panel', box=(0, 46, 390, 75), backgroundColor='rgb(222, 222, 222)')
        compare(case, 'balance_row', box=(0, 46, 390, 62), backgroundColor='rgb(255, 255, 255)')
    compare(a, 'bet_paused', box=(0, 46, 390, 705))
    compare(a, 'markets', box=(15, 187, 360, 564), padding='0px 0px 120px')
    compare(a, 'footer_items', box=(0, 798, 91, 46), lineHeight='46px')
    compare(a, 'header_menu', box=(10, 10, 26, 26))
    compare(a, 'first_market_title', box=(15, 187, 360, 48), padding='20px 0px 10px')
    compare(a, 'first_market_card', box=(15, 235, 90, 54), lineHeight='21px', padding='5px')
    for element in ('game_dropdown', 'playtype_dropdown'):
        compare(a, element, fontSize='13px', fontWeight='500', lineHeight='30px',
                padding='0px 10px 0px 15px')
    # The detailed B snapshot shows the game iframe and four footer actions, not a Home tab.
    compare(b, 'bet_paused', box=(0, 46, 390, 751))
    compare(b, 'footer_items', box=(0, 798, 98, 46), lineHeight='46px')
    compare(b, 'header_menu', box=(354, 10, 26, 26))
    compare(b, 'stat_button', box=(185, 9, 64, 28), lineHeight='26px', padding='0px 15px')
    compare(b, 'first_market_title', box=(100, 188, 290, 49), padding='14.5px 0px')
    compare(b, 'first_market_card', box=(111, 237, 128, 54), lineHeight='21px', padding='5px')
    for index, left in enumerate((24, 122, 220, 318)):
        compare(b, 'footer_icons', index, box=(left, 812, 20, 20))
    compare(b, 'playtype', box=(0, 188, 100, 1000), backgroundColor='rgb(15, 75, 114)')
    compare(b, 'playtype_active', box=(0, 188, 100, 40), lineHeight='40px',
            color='rgb(255, 255, 255)', backgroundColor='rgb(11, 35, 71)')
    compare(b, 'markets', box=(100, 188, 290, 609), padding='0px 0px 120px')
    compare(b, 'menu', box=(0, 0, 240, 844), backgroundColor='rgb(255, 255, 255)')
    compare(b, 'menu_header', box=(0, 0, 240, 50), fontSize='16px', fontWeight='700', lineHeight='50px')
    for index in range(len(B_MENU)):
        compare(b, 'menu_items', index, box=(0, 50 + 47 * index, 240, 47),
                fontSize='16px', padding='8px 0px 8px 20px')
        compare(b, 'menu_icons', index, box=(20, 58 + 47 * index, 30, 30))
    for actual, expected in ((a['footer_labels'], A_FOOTER), (b['footer_labels'], B_FOOTER),
                             (b['menu_labels'], B_MENU)):
        if actual != expected:
            differences.append(f'labels: {actual} != {expected}')
    return differences


def check(browser, origin, cookie, out):
    blocked, errors = [], []
    with browser.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True,
                             has_touch=True, service_workers='block') as context:
        def only_reads(route):
            request = route.request
            url = urlsplit(request.url)
            path = re.sub(r'^/\(S\([^/]*\)\)', '', url.path).rstrip('/')
            same_origin = f'{url.scheme}://{url.netloc}' == origin
            if same_origin and request.method == 'GET' and (path in READS or STATIC.fullmatch(path)):
                return route.continue_()
            blocked.append([request.method, path if same_origin and path in READS else 'unlisted'])
            route.abort()

        context.route('**/*', only_reads)
        context.add_cookies([dict(name='daxin_agent_memberid', value=cookie, url=origin,
                                  httpOnly=True, sameSite='Lax')])
        page = context.new_page()
        page.on('pageerror', lambda error: errors.append(type(error).__name__))
        page.set_default_timeout(8000)
        response = page.goto(origin + '/H5/App/Index?GameId=2001', wait_until='domcontentloaded')
        assert response and response.ok
        frame = page.frame_locator('#ifr_main')
        menu = page.locator('.van-popup.nav:visible')
        overlay = page.locator('#app > .van-overlay:visible')
        footer = page.locator('#app > .footer:visible .item:visible')
        frame_menu = frame.locator('.header:visible .ico_menu')
        switch = menu.get_by_text(SWITCH, exact=True)

        def capture(layout):
            expect(page.locator('#app')).to_have_class(f'Layout_{layout}')
            expect(frame.locator(f'html.Layout_{layout}')).to_have_count(1)
            expect(frame.locator('.bet_group .item:visible').first).to_be_visible()
            expect(page.locator('.wrap_iframe .van-overlay:visible')).to_have_count(0)
            result = measure(page, {
                'root': '#app', 'wrapper': '.wrap_iframe:visible', 'iframe': '#ifr_main',
                'footer': '#app > .footer:visible', 'footer_items': '#app > .footer:visible .item:visible',
                'footer_icons': '#app > .footer:visible .item:visible .ico',
            })
            result.update(measure(frame, {
                'header': '.header:visible', 'header_title': '.van-nav-bar__title:visible',
                'header_menu': '.header:visible .ico_menu', 'stat_button': '.btn_stat:visible',
                'game_dropdown': '.game_dropdown:visible', 'playtype_dropdown': '.playtype_dropdown:visible',
                'main': '.main:visible', 'bet': '.bet:visible', 'bet_paused': '.bet.paused:visible',
                'balance_panel': '.bet .hd:visible', 'balance_row': '.bet .hdd:visible',
                'playtype': '.bet .playtype:visible',
                'playtype_active': '.bet .playtype .item.active:visible', 'markets': '.bet .container:visible',
                'first_market_title': '.market_category.horizontal:visible .market_category_name:visible',
                'first_market_card': '.market_category.horizontal:visible .bet_group .item:visible',
            }))
            result['footer_labels'] = [text.strip() for text in footer.all_inner_texts()]
            page.screenshot(path=out / f'layout-{layout}.png', animations='disabled')
            return result

        a = capture(1)
        frame_menu.tap()
        switch.tap()
        expect(page.locator('#app')).to_have_class('Layout_2')
        if menu.is_visible():
            overlay.tap(position={'x': 380, 'y': 300})
        expect(menu).to_have_count(0)
        b = capture(2)
        frame_menu.tap()
        page.wait_for_function("""() => {
            const menu = document.querySelector('.van-popup.nav');
            return menu?.offsetWidth > 0 && Math.abs(menu.getBoundingClientRect().x) < 0.1;
        }""")
        b.update(measure(page, {
            'menu': '.nav:visible', 'menu_header': '.nav:visible .hd',
            'menu_items': '.nav:visible .bd li:visible',
            'menu_icons': '.nav:visible .bd li:visible .ico',
        }))
        b['menu_labels'] = [text.strip() for text in menu.locator('.bd li:visible').all_inner_texts()]
        page.screenshot(path=out / 'layout-2-menu.png', animations='disabled', mask=[menu.locator('.hd')])
        switch.tap()
        expect(page.locator('#app')).to_have_class('Layout_1')
        expect(frame.locator('html.Layout_1')).to_have_count(1)
        return {'a': a, 'b': b, 'roundtrip': True, 'blocked': blocked, 'page_errors': errors,
                'style_differences': snapshot_differences(a, b)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if ({name for _, name in socket.if_nameindex()} != {'lo'}
            or os.readlink('/proc/self/ns/net') == os.readlink('/proc/1/ns/net')):
        parser.error('Run via tools/run_loopback.py in a private network namespace')
    if any(os.getenv(key) for key in ('DAXIN_MEMBER_LOCAL', 'DAXIN_STATE_FILE', 'DAXIN_BETS_FILE',
                                      'DAXIN_STATE_ISOLATION_DIR', 'DAXIN_USE_SHARED_STATE')):
        parser.error('Run without endpoint or state overrides')
    if not all((args.root / 'shared' / f'{name}.seed.json').is_file() for name in ('state', 'bets')):
        parser.error('Disposable seed files are required')
    os.environ.update(DAXIN_SESSION_BRIDGE_SECRET=secrets.token_hex(32),
                      DAXIN_GO_CONTROL_SYNC='0', DAXIN_GO_ODDS_SYNC='0')
    sys.path.insert(0, str(args.root.resolve() / 'tools'))
    import local_sim_harness as harness
    import entry_security
    import sim

    assert harness.ISOLATION_DIR and all(
        path.is_relative_to(harness.ISOLATION_DIR) for path in (Path(sim.STATE_FILE), harness.BETS_PATH))
    member_id = next(row['MemberId'] for row in sim._agent_account_rows()
                     if row.get('MemberId') and sim.session_account_row(row['MemberId'], 'member')
                     and not sim.h5_initial_redirect(row['MemberId']))
    cookie = entry_security.issue_member_session(member_id, sim.session_create(member_id, 'member'))
    origin = harness.base_url('member')
    assert urlsplit(origin).hostname == '127.0.0.1'
    bets_before = sha256(harness.BETS_PATH.read_bytes()).digest()
    args.output.mkdir()
    result = {'viewport': [390, 844], 'probe_sha256': sha256(Path(__file__).read_bytes()).hexdigest(),
              'engines': {}}
    with sync_playwright() as pw:
        for engine in ('chromium', 'webkit'):
            out = args.output / engine
            out.mkdir()
            browser_type = getattr(pw, engine)
            launch = {'executable_path': browser_type.executable_path} if engine == 'chromium' else {}
            with browser_type.launch(**launch) as browser:
                result['engines'][engine] = dict(check(browser, origin, cookie, out), version=browser.version)
    result['bets_unchanged'] = bets_before == sha256(harness.BETS_PATH.read_bytes()).digest()
    (args.output / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    for engine, row in result['engines'].items():
        print(f'{engine}: {len(row["style_differences"])} style differences, '
              f'{len(row["blocked"])} blocked requests, {len(row["page_errors"])} page errors')
    return int(not result['bets_unchanged'] or any(
        row['blocked'] or row['page_errors'] or row['style_differences']
        for row in result['engines'].values()))


if __name__ == '__main__':
    raise SystemExit(main())
