#!/usr/bin/env python3
"""RIZ-1329: sample a non-default PC market in each remaining game."""
import json
import os
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

if any(os.environ.get(key) for key in ('DAXIN_MEMBER_LOCAL', 'DAXIN_STATE_FILE', 'DAXIN_BETS_FILE')):
    raise SystemExit('Run without shared member or state overrides')

from verify_member_playtypes_d4_d7_browser import (
    BASE, dom_state, login, parse_api_url, response_item, switch_game, validate_success,
)

OUT = Path(__file__).resolve().parents[1] / 'capture-evidence/local-verification/member-pc-1329-qa'
CASES = {2002: ('guany', 4), 2003: ('6to10', 3), 2103: ('fifth', 4),
         2203: ('lianm', 4), 2301: ('yuxx', 4)}


def check(page, gid, link, suffix, row):
    fr = switch_game(page, gid)
    row['frame_game_id'] = int(parse_qs(urlsplit(fr.url).query)['GameId'][0])
    assert row['frame_game_id'] == gid
    nav = fr.locator(f'#nav a[name="{link}"]').first
    row['market_label'] = nav.inner_text().strip()
    with page.expect_response(lambda res: res.frame == fr and '/Bet/GetBetData' in res.url
                              and parse_api_url(res.url)['link'] == link) as response:
        nav.click()
    api = response_item(response.value)
    row['period'] = str(api.get('period') or '')
    period = row['period']
    assert period.isascii() and period.isdecimal() and len(period) == 8 + suffix, period
    expect(fr.locator('#bd_periodinfo:visible')).to_contain_text(period)
    validation = validate_success(gid, link, api, dom_state(fr))
    row['expected_odds_rows'] = validation['expected_rows']
    row['rendered_odds_rows'] = validation.get('dom_render_rows')
    if 'number_grid_count' in validation:
        row['number_grid_count'] = validation['number_grid_count']
    assert validation['result'] == 'passed', validation['failures']


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rows = {}
    with sync_playwright() as playwright, playwright.chromium.launch() as browser:
        page = browser.new_page(viewport={'width': 1450, 'height': 930})
        page.set_default_timeout(6500)
        page.route('**/*', lambda route: route.continue_()
                   if route.request.url.startswith(BASE + '/')
                   and '/Bet/DoBet' not in route.request.url else route.abort())
        login(page)
        for gid, (link, suffix) in CASES.items():
            row = rows[gid] = {'market': link, 'passed': False}
            try:
                check(page, gid, link, suffix, row)
                row['passed'] = True
            except Exception as exc:
                row['error'] = '\n'.join(str(exc).splitlines()[:5])
            page.screenshot(path=str(OUT / f'{gid}-market-{link}.png'))
    (OUT / 'sibling-period-markets.json').write_text(
        json.dumps(rows, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(rows, ensure_ascii=False))
    return int(not all(row['passed'] for row in rows.values()))


if __name__ == '__main__':
    raise SystemExit(main())
