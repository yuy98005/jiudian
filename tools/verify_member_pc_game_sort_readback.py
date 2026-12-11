#!/usr/bin/env python3
"""RIZ-1293/RIZ-1321: verify PC game ordering in disposable member sim."""

import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

from verify_member_common_modules_d8_browser import BASE, local_sim_harness, login


OUT = Path(__file__).resolve().parents[1] / 'capture-evidence/local-verification/member-pc-1293'


def nav_order(page):
    links = page.locator('#lottery_list .item[domain]')
    # Include games reachable via the collapsed More menu.
    return [int(value) for value in links.evaluate_all(
        """links => links.filter(link => getComputedStyle(link).display !== 'none'
           && !link.closest('[hidden], .hide')).map(link => link.id)""")]


def open_settings(page):
    page.locator('.fn-game-sort:visible').click()
    form = page.locator('#game_sort:visible')
    expect(form.locator('.games-cb').first).to_be_visible()
    return form


def read_settings(form):
    return form.locator('.games-cb').evaluate_all(
        "items => items.map(el => [Number(el.getAttribute('Gameid')), el.checked])")


def submit_and_reload(page, replies, endpoint, action):
    def matches(response):
        return (urlsplit(response.url).path.rstrip('/').endswith(endpoint)
                and response.request.method == 'POST')

    with page.expect_navigation(wait_until='domcontentloaded'):
        with page.expect_response(matches) as pending:
            action()
        response = pending.value
        assert response.ok
        payload = replies[endpoint]
        assert payload['Status'] == 1, f'{endpoint} rejected: {payload.get("Data")}'
    expect(page.locator('#lottery_list .item[domain]').first).to_be_attached()
    return parse_qs(response.request.post_data or '')


def check(page, replies, result):
    login(page)
    baseline_nav = nav_order(page)
    form = open_settings(page)
    baseline = read_settings(form)
    assert len(baseline) >= 2 and baseline[:2] == [[2001, True], [2002, True]]
    assert [2301, True] in baseline and 2301 in baseline_nav

    def edit(form):
        form.locator('.game-item-div').nth(1).locator('.fn-moveup').click()
        form.locator('.games-cb[Gameid="2301"]').uncheck()
        rows = read_settings(form)
        assert rows[0] == [2002, True] and [2301, False] in rows
        return rows

    desired = edit(form)
    form.locator('.fn-close').click()
    expect(form).to_have_count(0)
    form = open_settings(page)
    result['cancel_preserves_defaults'] = (read_settings(form) == baseline
                                           and nav_order(page) == baseline_nav)
    assert edit(form) == desired
    fields = submit_and_reload(page, replies, '/Games/SetMemberGameSort',
                               lambda: form.locator('input[type=submit]').click())
    submitted = sorted(json.loads(fields['GameSort'][0]), key=lambda item: int(item['Sort']))
    assert [[int(item['GameId']), bool(int(item['IsDisplay']))]
            for item in submitted] == desired

    result['expected'] = desired
    result['expected_nav'] = [game for game, shown in desired if shown]
    result['after_save_nav'] = nav_order(page)
    form = open_settings(page)
    result['after_save_settings'] = read_settings(form)
    page.screenshot(path=str(OUT / 'pc-sort-after-save.png'))
    result['save_readback'] = (result['after_save_settings'] == desired
                               and result['after_save_nav'] == result['expected_nav'])

    form.locator('.fn-reset').click()
    warning = page.locator('.layui-layer-dialog:visible').filter(has_text='确定要重置')
    expect(warning).to_be_visible()
    submit_and_reload(page, replies, '/Games/UnMemberGameSort',
                      lambda: warning.locator('.layui-layer-btn0').click())
    result['reset_matches_defaults'] = (nav_order(page) == baseline_nav
                                        and read_settings(open_settings(page)) == baseline)
    result['passed'] = all(result[key] for key in
                           ('cancel_preserves_defaults', 'save_readback', 'reset_matches_defaults'))


def main():
    if local_sim_harness.PREEXISTING_URLS.get('member'):
        raise RuntimeError('Run against a disposable local member instance')
    OUT.mkdir(parents=True, exist_ok=True)
    result = {'passed': False}
    with sync_playwright() as playwright, playwright.chromium.launch() as browser:
        page = browser.new_page(viewport={'width': 1450, 'height': 930})
        page.set_default_timeout(8000)
        page.route('**/*', lambda route: route.continue_()
                   if route.request.url.startswith(BASE + '/')
                   and '/Bet/DoBet' not in route.request.url else route.abort())
        replies = {}

        def capture_sort_reply(route):
            endpoint = '/' + urlsplit(route.request.url).path.split('/Games/', 1)[1].rstrip('/')
            # Capture the real response before the browser reload discards its body.
            response = route.fetch(max_redirects=0)
            replies['/Games' + endpoint] = response.json()
            route.fulfill(response=response)

        page.route(lambda url: url.startswith(BASE + '/') and urlsplit(url).path.rstrip('/')
                   .endswith(('/Games/SetMemberGameSort', '/Games/UnMemberGameSort')),
                   capture_sort_reply)
        try:
            check(page, replies, result)
        except Exception as exc:
            result['error'] = str(exc).split('\n', 1)[0] or type(exc).__name__
    (OUT / 'pc-sort-readback.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
