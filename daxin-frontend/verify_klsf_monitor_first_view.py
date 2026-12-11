#!/usr/bin/env python3
"""RIZ-1327: verify native KLSF monitor navigation and refresh."""
import argparse
import json
import sys
import traceback
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from qa_slot_lock import slot_lease
from verify_admin_2001_interactions import game_frame, login
from verify_admin_game_entries import ORIGIN, capture_entry, url_game
from verify_visual_resources_2001 import PC, Resources, path

KLSF_MARKETS = (4201, 4002, 4003, 4006)
TWO_SIDED_MARKETS = (
    4012, 4013, 4016, 4017, 4032, 4033, 4036, 4037, 4052, 4053, 4056, 4057,
    4072, 4073, 4076, 4077, 4022, 4023, 4026, 4027, 4042, 4043, 4046, 4047,
    4062, 4063, 4066, 4067, 4082, 4083, 4086, 4087, 4002, 4003, 4006,
    4014, 4024, 4034, 4044,
)
TOTAL_NAMES = ('\u603b\u6570\u5927', '\u603b\u6570\u5c0f', '\u603b\u6570\u5355',
               '\u603b\u6570\u53cc', '\u603b\u6570\u5c3e\u5927', '\u603b\u6570\u5c3e\u5c0f')
TWO_SIDED_TAB = '\u4e24\u9762\u76d8'
FIRST_BALL_TAB = '\u7b2c\u4e00\u7403'
FIRST_BALL_MARKETS = (4011, 4012, 4013, 4016, 4017, 4018, 4019, 4014)
SECOND_BALL_TAB = '\u7b2c\u4e8c\u7403'
SECOND_BALL_MARKETS = (4021, 4022, 4023, 4026, 4027, 4028, 4029, 4024)
THIRD_BALL_TAB = '\u7b2c\u4e09\u7403'
THIRD_BALL_MARKETS = (4031, 4032, 4033, 4036, 4037, 4038, 4039, 4034)
FOURTH_BALL_TAB = '\u7b2c\u56db\u7403'
FOURTH_BALL_MARKETS = (4041, 4042, 4043, 4046, 4047, 4048, 4049, 4044)
FIFTH_BALL_TAB = '\u7b2c\u4e94\u7403'
FIFTH_BALL_MARKETS = (4051, 4052, 4053, 4056, 4057, 4058, 4059)
SIXTH_BALL_TAB = '\u7b2c\u516d\u7403'
SIXTH_BALL_MARKETS = (4061, 4062, 4063, 4066, 4067, 4068, 4069)
SEVENTH_BALL_TAB = '\u7b2c\u4e03\u7403'
SEVENTH_BALL_MARKETS = (4071, 4072, 4073, 4076, 4077, 4078, 4079)
EIGHTH_BALL_TAB = '\u7b2c\u516b\u7403'
EIGHTH_BALL_MARKETS = (4081, 4082, 4083, 4086, 4087, 4088, 4089)
OTHER_TAB = '\u5176\u4ed6'
OTHER_MARKETS = (4310, 4330, 4350, 4360, 4320, 4340)
OTHER_LABELS = ('\u4efb\u9009\u4e8c', '\u4efb\u9009\u4e09', '\u4efb\u9009\u56db',
                '\u4efb\u9009\u4e94', '\u4efb\u9009\u4e8c\u8fde\u7ec4', '\u9009\u4e09\u524d\u7ec4')
POSITION_OPTIONS = '\u5927 \u5c0f \u5355 \u53cc \u5c3e\u5927 \u5c3e\u5c0f \u5408\u5355 \u5408\u53cc'.split()


def monitor_response(page, endpoint, control, game, link, markets):
    def matches(response):
        return (path(response.url) == '/Monitor/' + endpoint and response.request.method == 'GET'
                and parse_qs(urlsplit(response.url).query).get('Link') == [link])

    with page.expect_response(matches) as pending:
        control.click()
    response = pending.value
    params = parse_qs(urlsplit(response.url).query)
    data = response.json()
    assert response.status == 200 and data['Status'] == 1
    assert url_game(response.request.headers.get('referer', '')) == str(game)
    assert tuple(map(int, json.loads(params['MarketTypeIds'][0]))) == markets
    return data['Data']['MainData']['OddsData']


def check_two_sided(page, panel, tabs, out, game):
    odds = monitor_response(page, 'GetPageInit', tabs.get_by_role('link', name=TWO_SIDED_TAB),
                            game, 'liangm', TWO_SIDED_MARKETS)
    expect(tabs.locator('a.item.on')).to_contain_text(TWO_SIDED_TAB)
    rows = panel.locator('tr[name="betno"]')
    expect(rows).to_have_count(78)
    assert len(odds) == 78
    expected_betnos = [market * 100 + option for market in TWO_SIDED_MARKETS for option in (1, 2)]
    assert sorted(row['BetNo'] for row in odds) == sorted(expected_betnos)
    assert rows.evaluate_all('(rows) => rows.map(row => Number(row.id))') == expected_betnos
    expect(rows.locator('td.t')).to_have_text(
        POSITION_OPTIONS * 8 + list(TOTAL_NAMES) + ['\u9f99', '\u864e'] * 4)
    groups = rows.evaluate_all('''(rows) => [...new Set(rows.map(row => row.parentElement))]
        .map(body => [body.previousElementSibling.rows[0].textContent.trim(),
                      body.querySelectorAll('tr[name="betno"]').length])''')
    assert groups == [[f'\u7b2c{i}\u7403', 8] for i in '\u4e00\u4e09\u4e94\u4e03\u4e8c\u56db\u516d\u516b'] + [
        ['\u603b\u6570', 14]]
    expect(tabs.locator('a.item')).to_have_count(11)
    expect(tabs.locator('span.item')).to_have_count(0)
    expect(panel.locator('#bd_totalcountdata a')).to_have_count(0)
    refreshed = monitor_response(page, 'GetPageRefresh', panel.locator('.fn-refresh'),
                                 game, 'liangm', TWO_SIDED_MARKETS)
    assert sorted(row['BetNo'] for row in refreshed) == sorted(expected_betnos)
    expect(rows).to_have_count(78)
    expect(tabs.locator('a.item.on')).to_contain_text(TWO_SIDED_TAB)
    tabs.screenshot(path=out / f'two-sided-tabs-{game}.png', mask=[tabs.locator('.summoney')])
    return {'link': 'liangm', 'markets': TWO_SIDED_MARKETS, 'odds_rows': len(odds),
            'refresh_odds_rows': len(refreshed), 'active_tab': TWO_SIDED_TAB,
            'groups': groups}


def check_ball(page, panel, tabs, out, game, link, tab, markets):
    odds = monitor_response(page, 'GetPageInit', tabs.get_by_role('link', name=tab),
                            game, link, markets)
    rows = panel.locator('tr[name="betno"]')
    market_counts = (20, 2, 2, 2, 2, 4, 3)
    labels = ([str(i) for i in range(1, 21)] + POSITION_OPTIONS
              + list('\u4e1c\u5357\u897f\u5317\u4e2d\u53d1\u767d'))
    if len(markets) == 8:
        market_counts += (2,)
        labels.extend('\u9f99\u864e')
    expected_betnos = [market * 100 + option for market, count in zip(markets, market_counts, strict=True)
                       for option in range(1, count + 1)]

    def check_rows():
        expect(tabs.locator('a.item.on')).to_contain_text(tab)
        expect(rows.locator('td.t')).to_have_text(labels)
        assert rows.evaluate_all('(rows) => rows.map(row => Number(row.id))') == expected_betnos

    assert sorted(row['BetNo'] for row in odds) == sorted(expected_betnos)
    check_rows()
    expect(panel.locator('#bd_totalcountdata a')).to_have_count(0)
    refreshed = monitor_response(page, 'GetPageRefresh', panel.locator('.fn-refresh'),
                                 game, link, markets)
    assert sorted(row['BetNo'] for row in refreshed) == sorted(expected_betnos)
    check_rows()
    tabs.screenshot(path=out / f'{link}-ball-tabs-{game}.png', mask=[tabs.locator('.summoney')])
    return {'link': link, 'markets': markets, 'odds_rows': len(odds),
            'refresh_odds_rows': len(refreshed), 'active_tab': tab,
            'rows_per_market': market_counts}


def check_other(page, panel, tabs, out, game):
    rows = panel.locator('tr[name="betno"]')
    expected = [(market, market * 100) for market in OTHER_MARKETS]

    def check_rows(odds):
        assert sorted((row['MarketTypeId'], row['BetNo']) for row in odds) == sorted(expected)
        expect(tabs.locator('a.item.on')).to_contain_text(OTHER_TAB)
        expect(rows.locator('td.t')).to_have_text(list(OTHER_LABELS))
        assert rows.evaluate_all('''rows => rows.map(row =>
            [Number(row.getAttribute('marketType')), Number(row.id)])''') == [list(pair) for pair in expected]

    odds = monitor_response(page, 'GetPageInit', tabs.get_by_role('link', name=OTHER_TAB),
                            game, 'other', OTHER_MARKETS)
    check_rows(odds)
    expect(panel.locator('#bd_totalcountdata a')).to_have_count(0)
    refreshed = monitor_response(page, 'GetPageRefresh', panel.locator('.fn-refresh'),
                                 game, 'other', OTHER_MARKETS)
    check_rows(refreshed)
    tabs.screenshot(path=out / f'other-tabs-{game}.png', mask=[tabs.locator('.summoney')])
    return {'link': 'other', 'markets': OTHER_MARKETS, 'odds_rows': len(odds),
            'refresh_odds_rows': len(refreshed), 'active_tab': OTHER_TAB,
            'labels': rows.locator('td.t').all_inner_texts()}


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
        first_labels = [str(i) for i in range(1, 21)] + list(TOTAL_NAMES)
        expect(displayed.locator('td.t')).to_have_text(first_labels)
        expect(tabs.locator('a.item')).to_have_count(11)
        expect(tabs.locator('span.item')).to_have_count(0)
        expect(panel.locator('#bd_totalcountdata a')).to_have_count(0)
        refreshed = monitor_response(page, 'GetPageRefresh', panel.locator('.fn-refresh'), game, link, markets)
        assert sorted(row['BetNo'] for row in refreshed) == sorted(row['BetNo'] for row in odds)
        result['refresh_odds_rows'] = len(refreshed)
        tabs.screenshot(path=out / f'tabs-{game}.png', mask=[tabs.locator('.summoney')])
        result['two_sided'] = check_two_sided(page, panel, tabs, out, game)
        result['first_ball'] = check_ball(page, panel, tabs, out, game, 'first', FIRST_BALL_TAB, FIRST_BALL_MARKETS)
        result['second_ball'] = check_ball(page, panel, tabs, out, game, 'second', SECOND_BALL_TAB,
                                           SECOND_BALL_MARKETS)
        result['third_ball'] = check_ball(page, panel, tabs, out, game, 'third', THIRD_BALL_TAB, THIRD_BALL_MARKETS)
        result['fourth_ball'] = check_ball(page, panel, tabs, out, game, 'fourth', FOURTH_BALL_TAB, FOURTH_BALL_MARKETS)
        result['fifth_ball'] = check_ball(page, panel, tabs, out, game, 'fifth', FIFTH_BALL_TAB, FIFTH_BALL_MARKETS)
        result['sixth_ball'] = check_ball(page, panel, tabs, out, game, 'sixth', SIXTH_BALL_TAB, SIXTH_BALL_MARKETS)
        result['seventh_ball'] = check_ball(page, panel, tabs, out, game, 'seventh', SEVENTH_BALL_TAB,
                                            SEVENTH_BALL_MARKETS)
        result['eighth_ball'] = check_ball(page, panel, tabs, out, game, 'eighth', EIGHTH_BALL_TAB,
                                           EIGHTH_BALL_MARKETS)
        result['other'] = check_other(page, panel, tabs, out, game)
        returned = monitor_response(page, 'GetPageInit', tabs.get_by_role('link', name=tab), game, link, markets)
        expect(tabs.locator('a.item.on')).to_contain_text(tab)
        expect(displayed.locator('td.t')).to_have_text(first_labels)
        assert sorted(row['BetNo'] for row in returned) == sorted(row['BetNo'] for row in odds)
        result['return_odds_rows'] = len(returned)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path, help='New evidence directory')
    args = parser.parse_args()
    result = {'origin': ORIGIN, 'scope': 'native sim menu, tab switches and refresh clicks', 'games': []}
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
                frame = next(f for f in reversed(traceback.extract_tb(exc.__traceback__))
                             if f.filename == __file__)
                result['error_location'] = f'{frame.name}:{frame.lineno}'
            result.update(blocked_writes=resources.blocked, page_errors=dict(resources.page_errors))
    result['passed'] = len(result['games']) == 3 and not result['blocked_writes'] and not result['page_errors']
    report = json.dumps(result, indent=2, ensure_ascii=False) + '\n'
    (args.out / 'result.json').write_text(report, encoding='utf-8')
    print(report, end='')
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
