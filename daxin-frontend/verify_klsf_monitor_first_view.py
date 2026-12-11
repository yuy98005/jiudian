#!/usr/bin/env python3
"""RIZ-1327: verify native KLSF first-view requests and visible odds."""
import argparse
import json
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from qa_slot_lock import slot_lease
from verify_admin_2001_interactions import game_frame, login
from verify_admin_game_entries import ORIGIN, capture_entry, url_game
from verify_visual_resources_2001 import PC, Resources, path

KLSF_MARKETS = (4201, 4002, 4003, 4006)
TOTAL_NAMES = ('\u603b\u6570\u5927', '\u603b\u6570\u5c0f', '\u603b\u6570\u5355',
               '\u603b\u6570\u53cc', '\u603b\u6570\u5c3e\u5927', '\u603b\u6570\u5c3e\u5c0f')


def monitor_response(page, endpoint, control, game, link, markets):
    with page.expect_response(lambda r: path(r.url) == '/Monitor/' + endpoint
                              and r.request.method == 'GET') as pending:
        control.click()
    response = pending.value
    params = parse_qs(urlsplit(response.url).query)
    data = response.json()
    assert response.status == 200 and data['Status'] == 1
    assert url_game(response.request.headers.get('referer', '')) == str(game)
    assert params['Link'] == [link]
    assert tuple(map(int, json.loads(params['MarketTypeIds'][0]))) == markets
    return data['Data']['MainData']['OddsData']


def check(page, resources, out, game, family):
    entry = capture_entry(page, resources, out, game, family)
    assert not entry.get('error') and (entry['runtime']['game'], entry['runtime']['type']) == (game, family)
    is_klsf = family == 3
    link, markets = ('zhengm', KLSF_MARKETS) if is_klsf else ('guanyh', (2001, 2002, 2003))
    odds = monitor_response(page, 'GetPageInit', page.locator('#nav a[name="monitor"]').first,
                            game, link, markets)
    panel = game_frame(page).locator('#monitor')
    tabs = panel.locator('.subnav')
    displayed = panel.locator('tr[name="betno"]')
    expect(displayed).to_have_count(26 if is_klsf else 21)
    tab = '\u6b63\u7801' if is_klsf else '\u51a0\u4e9a\u548c'
    expect(tabs.locator('a.item.on')).to_contain_text(tab)
    assert len(odds) == displayed.count()
    assert {item['MarketTypeId'] for item in odds} == set(markets)
    assert sorted(displayed.evaluate_all('(rows) => rows.map(row => Number(row.id))')) == sorted(
        item['BetNo'] for item in odds)
    counts = [len([item for item in odds if item['MarketTypeId'] == market]) for market in markets]
    result = {'game': game, 'link': link, 'markets': markets, 'odds_rows': len(odds), 'active_tab': tab,
              'rows_per_market': counts}
    if is_klsf:
        assert counts == [20, 2, 2, 2]
        expect(displayed.locator('td.t')).to_have_text([str(i) for i in range(1, 21)] + list(TOTAL_NAMES))
        expect(tabs.locator('a.item')).to_have_count(1)
        expect(tabs.locator('span.item')).to_have_count(10)
        expect(panel.locator('#bd_totalcountdata a')).to_have_count(0)
        refreshed = monitor_response(page, 'GetPageRefresh', panel.locator('.fn-refresh'), game, link, markets)
        assert sorted(row['BetNo'] for row in refreshed) == sorted(row['BetNo'] for row in odds)
        result['refresh_odds_rows'] = len(refreshed)
        tabs.screenshot(path=out / f'tabs-{game}.png', mask=[tabs.locator('.summoney')])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path, help='New evidence directory')
    args = parser.parse_args()
    result = {'origin': ORIGIN, 'scope': 'native read-only menu and refresh clicks', 'games': []}
    with slot_lease(1), sync_playwright() as playwright:
        args.out.mkdir()
        with playwright.chromium.launch(headless=True, args=['--no-sandbox']) as browser:
            page = browser.new_page(viewport=PC, service_workers='block')
            page.set_default_timeout(8000)
            resources = Resources(page, ORIGIN, 'daxin-frontend')
            try:
                assert login(page, ORIGIN, allow_fallback=False)['authentication_status'] == 'dologin-reached-shell'
                for game, family in ((2202, 3), (2203, 3), (2001, 1)):
                    result['step_game'] = game
                    result['games'].append(check(page, resources, args.out, game, family))
            except Exception as exc:
                result['error'] = type(exc).__name__
            result.update(blocked_writes=resources.blocked, page_errors=dict(resources.page_errors))
    result['passed'] = len(result['games']) == 3 and not result['blocked_writes'] and not result['page_errors']
    report = json.dumps(result, indent=2, ensure_ascii=False) + '\n'
    (args.out / 'result.json').write_text(report, encoding='utf-8')
    print(report, end='')
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
