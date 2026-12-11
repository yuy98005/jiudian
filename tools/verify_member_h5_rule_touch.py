#!/usr/bin/env python3
"""RIZ-1295: check rule scrolling after the H5 menu stops intercepting touch."""

import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from verify_h5_e2e4 import BASE, local_sim_harness, login


OUT = Path(__file__).resolve().parents[1] / 'capture-evidence/local-verification/member-h5-1295'


def check(page, layout):
    login(page)
    frame = page.frame_locator('#ifr_main')
    menu = frame.locator('.ico_menu:visible')
    if layout == 'Layout_2':
        menu.tap()
        page.get_by_text('盘面切换', exact=True).tap()
        expect(page.locator('#app')).to_have_class(layout)
        page.touchscreen.tap(356, 300)
    expect(page.locator('#app')).to_have_class(layout)
    menu.tap()
    page.get_by_text('规则', exact=True).tap()
    main = frame.locator('.main')
    expect(main).to_contain_text('重要声明')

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
    page.frame(name='ifr_main').wait_for_function(
        'before => document.querySelector(".main").scrollTop > before', arg=before)
    return {'passed': True, 'before': before, 'after': main.evaluate('el => el.scrollTop')}


def main():
    if local_sim_harness.PREEXISTING_URLS.get('member'):
        raise RuntimeError('Run against a disposable local member instance')
    OUT.mkdir(parents=True, exist_ok=True)
    rows = {}
    with sync_playwright() as playwright, playwright.chromium.launch() as browser:
        for layout in ('Layout_1', 'Layout_2'):
            with browser.new_context(viewport={'width': 360, 'height': 640},
                                     is_mobile=True, has_touch=True) as context:
                page = context.new_page()
                page.set_default_timeout(7000)
                page.route('**/*', lambda route: route.continue_()
                           if route.request.url.startswith(BASE + '/')
                           and '/Bet/DoBet' not in route.request.url else route.abort())
                try:
                    rows[layout] = check(page, layout)
                except Exception as exc:
                    rows[layout] = {'passed': False, 'error': str(exc).split('\n', 1)[0]}
                page.screenshot(path=str(OUT / f'{layout}-rule-touch.png'))
    (OUT / 'rule-touch-result.json').write_text(json.dumps(rows, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(rows, ensure_ascii=False))
    return 0 if all(row['passed'] for row in rows.values()) else 1


if __name__ == '__main__':
    raise SystemExit(main())
