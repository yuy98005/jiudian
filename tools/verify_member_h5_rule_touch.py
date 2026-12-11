#!/usr/bin/env python3
"""RIZ-1295: check rule scrolling after the H5 menu stops intercepting touch."""

import argparse
import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from verify_h5_e2e4 import BASE, GAMENAMES, local_sim_harness, login, switch_game


EVIDENCE = Path(__file__).resolve().parents[1] / 'capture-evidence/local-verification'
REPRESENTATIVES = (2001, 2102, 2202, 2300)


def check(page, layout, gid=2001, verify_return=False):
    login(page)
    if gid != 2001:
        switch_game(page, gid)
    frame = page.frame_locator('#ifr_main')
    menu = frame.locator('.ico_menu:visible')
    if layout == 'Layout_2':
        menu.tap()
        page.get_by_text('盘面切换', exact=True).tap()
        expect(page.locator('#app')).to_have_class(layout)
        page.touchscreen.tap(page.viewport_size['width'] - 4, 300)
    expect(page.locator('#app')).to_have_class(layout)
    menu.tap()
    page.get_by_text('规则', exact=True).tap()
    main = frame.locator('.main')
    expect(main).to_contain_text('重要声明')
    rule = page.frame(name='ifr_main')
    assert rule.evaluate('Global.GameId') == gid, 'Incorrect rule game'

    # The route is ready before the exiting menu releases pointer input.
    points = [480, 415, 345, 260, 180]
    page.wait_for_function('([x,y]) => document.elementFromPoint(x,y)?.id === "ifr_main"',
                           arg=[160, points[0]])
    before = main.evaluate('el => el.scrollTop')
    cdp = page.context.new_cdp_session(page)
    try:
        for i, y in enumerate(points):
            cdp.send('Input.dispatchTouchEvent', {
                'type': 'touchMove' if i else 'touchStart',
                'touchPoints': [{'x': 160, 'y': y, 'radiusX': 2,
                                 'radiusY': 2, 'force': 1, 'id': 1}],
            })
            page.wait_for_timeout(65)
        cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
    finally:
        cdp.detach()
    rule.wait_for_function(
        'before => document.querySelector(".main").scrollTop > before', arg=before)
    result = {'passed': True, 'before': before, 'after': main.evaluate('el => el.scrollTop')}
    if verify_return:
        if layout == 'Layout_1':
            back = frame.get_by_text('立即下注', exact=True)
        else:
            back = page.locator('.footer:visible').get_by_text('游戏', exact=True)
        expect(back).to_be_in_viewport()
        back.tap()
        expect(frame.locator('.bet_group .item:visible').first).to_be_visible()
        title = frame.locator('.header:visible .game_dropdown:visible, '
                              '.header:visible .van-nav-bar__left > div').first
        expect(title).to_have_text(GAMENAMES[gid])
        assert page.frame(name='ifr_main').evaluate('Global.GameId') == gid
        result['return_game'] = gid
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--families', action='store_true', help='Check four representatives at 320x620')
    families = parser.parse_args().families
    if local_sim_harness.PREEXISTING_URLS.get('member'):
        raise RuntimeError('Run against a disposable local member instance')
    out = EVIDENCE / ('member-h5-1330-frontend' if families else 'member-h5-1295')
    out.mkdir(parents=True, exist_ok=True)
    width, height = (320, 620) if families else (360, 640)
    rows = {}
    with sync_playwright() as playwright, playwright.chromium.launch() as browser:
        for gid in REPRESENTATIVES if families else (2001,):
            for layout in ('Layout_1', 'Layout_2'):
                key = f'{gid}-{layout}' if families else layout
                with browser.new_context(viewport={'width': width, 'height': height},
                                         is_mobile=True, has_touch=True) as context:
                    page = context.new_page()
                    page.set_default_timeout(7000)
                    page.route('**/*', lambda route: route.continue_()
                               if route.request.url.startswith(BASE + '/')
                               and '/Bet/DoBet' not in route.request.url else route.abort())
                    try:
                        rows[key] = check(page, layout, gid, verify_return=families)
                    except Exception as exc:
                        rows[key] = {'passed': False, 'error': str(exc).split('\n', 1)[0]}
                    page.screenshot(path=str(out / f'{key}-rule-touch.png'))
    (out / 'rule-touch-result.json').write_text(json.dumps(rows, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(rows, ensure_ascii=False))
    return 0 if all(row['passed'] for row in rows.values()) else 1


if __name__ == '__main__':
    raise SystemExit(main())
