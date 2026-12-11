#!/usr/bin/env python3
"""RIZ-1295/RIZ-1322: verify H5 quick-select persistence in disposable sim."""

import argparse
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

from verify_h5_e2e4 import BASE, local_sim_harness, login


OUT = Path(__file__).resolve().parents[1] / 'capture-evidence/local-verification/member-h5-1295'


def matches(response, endpoint, method):
    return (urlsplit(response.url).path.rstrip('/').endswith(endpoint)
            and response.request.method == method)


def check_layout(page, layout, option_id, row):
    login(page)
    frame = page.frame_locator('#ifr_main')
    menu = frame.locator('.ico_menu:visible')
    if layout == 'Layout_2':
        menu.tap()
        page.get_by_text('盘面切换', exact=True).tap()
        expect(page.locator('#app')).to_have_class(layout)
        page.touchscreen.tap(315, 240)
    expect(page.locator('#app')).to_have_class(layout)

    def open_config():
        with page.expect_response(lambda r: matches(r, '/App/GetPersonalInfo', 'GET')) as pending:
            menu.tap()
            page.get_by_text('快选配置', exact=True).tap()
        payload = pending.value.json()
        assert payload['Status'] == 1
        return next(item for item in payload['Data']['MemberQuickSelectList']
                    if int(item['QuickSelectId']) == option_id)

    option = open_config()
    game = page.frame(name='ifr_main').evaluate('Global.GameId')
    assert game == 2001, f'Unexpected game: {game}'
    control = frame.locator('.quickselect .item').get_by_text(option['Name'], exact=True)
    before = bool(option['IsSelected'])
    expect(control).to_have_class('item selected' if before else 'item')
    control.tap()
    desired = not before
    expect(control).to_have_class('item selected' if desired else 'item')

    with page.expect_response(
            lambda r: matches(r, '/Member/UpdateMemberQuickSelect', 'POST')) as pending:
        frame.get_by_role('button', name='保存', exact=True).tap()
    response = pending.value
    fields = parse_qs(response.request.post_data or '', keep_blank_values=True)
    assert 'QuickSelectIds' in fields, 'Missing QuickSelectIds'
    submitted = str(option_id) in fields['QuickSelectIds'][0].split(',')
    assert submitted == desired
    reply = response.json()
    row.update(game=game, option_id=option_id, option=option['Name'], before=before,
               desired=desired, submitted=submitted, status=reply['Status'])

    alert = frame.locator('.van-dialog:visible')
    if reply['Status'] != 1:
        expect(alert).to_contain_text(reply['Data'])
        row['visible_rejection'] = reply['Data']
        return
    expect(alert).to_contain_text('保存成功')
    alert.get_by_text('确认', exact=True).tap()
    menu.tap()
    page.get_by_text('个人资讯', exact=True).tap()
    expect(frame.locator('.quickselect')).to_have_count(0)
    reopened = open_config()
    row['reopened_api'] = bool(reopened['IsSelected'])
    assert row['reopened_api'] == desired, 'API did not return the saved selection'
    expect(control).to_have_class('item selected' if desired else 'item')
    row['reopened_ui'] = desired
    row['passed'] = True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--option-id', type=int, default=75)
    option_id = parser.parse_args().option_id
    if local_sim_harness.PREEXISTING_URLS.get('member'):
        raise RuntimeError('Run against a disposable local member instance')
    OUT.mkdir(parents=True, exist_ok=True)
    stem = 'quickselect-readback' if option_id == 75 else f'quickselect-readback-{option_id}'
    rows = {}
    with sync_playwright() as playwright, playwright.chromium.launch() as browser:
        for layout in ('Layout_1', 'Layout_2'):
            row = rows[layout] = {'passed': False, 'viewport': [320, 620]}
            with browser.new_context(viewport={'width': 320, 'height': 620},
                                     is_mobile=True, has_touch=True) as context:
                context.route('**/*', lambda route: route.continue_()
                              if route.request.url.startswith(BASE + '/')
                              and '/Bet/DoBet' not in route.request.url else route.abort())
                page = context.new_page()
                page.set_default_timeout(7000)
                try:
                    check_layout(page, layout, option_id, row)
                except Exception as exc:
                    row['error'] = str(exc).split('\n', 1)[0]
                page.screenshot(path=str(OUT / f'{layout}-{stem}.png'))
    (OUT / f'{stem}.json').write_text(
        json.dumps(rows, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(rows, ensure_ascii=False))
    return 0 if all(row['passed'] for row in rows.values()) else 1


if __name__ == '__main__':
    raise SystemExit(main())
