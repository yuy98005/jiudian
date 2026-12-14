"""Offline page-level retry check; all submission requests terminate in Playwright."""
import argparse
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

from riz1330_member_fixture import member_sim, require_isolation

ROOT = Path(__file__).resolve().parents[1]


def check(browser, origin, cookie, layout):
    mobile = layout != 'PC'
    attempts = []
    errors = []

    def intercept(route):
        request = route.request
        url = urlsplit(request.url)
        if f'{url.scheme}://{url.netloc}' != origin:
            return route.abort()
        if request.method == 'GET':
            return route.continue_()
        if request.method != 'POST' or not url.path.rstrip('/').endswith('/Bet/DoBet'):
            return route.abort()
        attempts.append((request.headers.get('idempotency-key'), request.post_data))
        if len(attempts) <= 2:
            return route.abort()
        return route.fulfill(json={'Status': 1, 'Data': {'BetItems': []}})

    with browser.new_context(is_mobile=mobile, has_touch=mobile, service_workers='block',
                             viewport={'width': 390, 'height': 844} if mobile else {'width': 1440, 'height': 960}) as ctx:
        ctx.add_cookies([{'name': 'daxin_agent_memberid', 'value': cookie, 'url': origin, 'httpOnly': True}])
        ctx.route('**/*', intercept)
        page = ctx.new_page()
        page.on('pageerror', lambda exc: errors.append(type(exc).__name__))
        page.set_default_timeout(6000)
        frame = page.frame_locator('#ifr_main')
        page.goto(origin + ('/H5/App/Index?GameId=2001' if mobile else '/App/Index'), wait_until='domcontentloaded')

        def prepare():
            if mobile:
                if layout == 'Layout_2' and not page.locator('#app.Layout_2').count():
                    frame.locator('.ico_menu:visible').tap()
                    menu = page.locator('.van-popup.nav:visible')
                    with page.expect_response(lambda r: '/Bet/GetBetData' in r.url):
                        menu.get_by_text('盘面切换', exact=True).tap()
                    expect(page.locator('#app')).to_have_class('Layout_2')
                    page.touchscreen.tap(386, 300)
                    expect(menu).to_have_count(0)
                expect(page.locator('#app')).to_have_class(layout)
                frame.locator('.bet_group .item:visible:has(.odds:visible)').first.tap()
                if layout == 'Layout_2':
                    order = frame.locator('.order:visible')
                    order.locator('input.bet_money').fill('2')
                    return order.locator('input.btn_confirm')
                page.locator('.footer:visible').get_by_text('投注', exact=True).tap()
                order = frame.locator('.popup-order:visible')
                order.locator('tbody input.input-text').first.fill('2')
                return order.locator('input.btn_confirm').first
            frame.locator('.item[id]:visible:not(.status-stop):not(.item-historymodel):not(.item-sub)').first.click()
            frame.locator('#betmoney').fill('2')
            frame.locator('#btn_orderconfirm').click()
            return frame.locator('#order #btn_submit')

        button = prepare()
        for _ in range(2):
            with page.expect_event('requestfailed', predicate=lambda req: '/Bet/DoBet' in req.url):
                button.click()
            expect(button).to_be_enabled()
        page.reload(wait_until='domcontentloaded')
        with page.expect_response(lambda res: '/Bet/DoBet' in res.url):
            prepare().click()
        page.wait_for_function("!Object.keys(sessionStorage).some(k => k.startsWith('pending-confirmation:'))")
        assert len(attempts) == 3 and all(k and body for k, body in attempts)
        assert len({body for _, body in attempts}) == 1, 'different confirmed payloads'
        assert not errors and attempts[0] == attempts[1] == attempts[2]
        page.reload(wait_until='domcontentloaded')
        with page.expect_response(lambda res: '/Bet/DoBet' in res.url):
            prepare().click()
        assert len(attempts) == 4 and attempts[3][1] == attempts[0][1]
        assert attempts[3][0] and attempts[3][0] != attempts[0][0]
        assert not errors
        print(browser.browser_type.name, layout, 'retry, reload and fresh confirmation passed', flush=True)


if __name__ == '__main__':
    require_isolation(argparse.ArgumentParser())
    failed = []
    with member_sim(ROOT, {2001: '2026-12-11 12:01:10'}) as (origin, cookie, audit), sync_playwright() as pw:
        for engine in (pw.chromium, pw.webkit):
            browser = engine.launch()
            for layout in ('PC', 'Layout_1', 'Layout_2'):
                try:
                    check(browser, origin, cookie, layout)
                except Exception as exc:
                    failed.append((engine.name, layout, type(exc).__name__, str(exc).split('\n')[0][:100]))
            browser.close()
    assert not audit['server_denials'] and audit['fixture_bets_unchanged']
    if failed:
        raise SystemExit(str(failed))
