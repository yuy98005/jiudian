#!/usr/bin/env python3
"""RIZ-1327: verify admin odds-log play filters in isolated group1."""
import argparse
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

from qa_slot_lock import slot_lease
from verify_admin_2001_interactions import game_frame, login
from verify_admin_2001_stat_result_oddslog import HISTORICAL_DATE, HISTORICAL_PERIOD, ODDS, PERIODS, SUB_ODDS, select_date
from verify_admin_game_entries import GAME_TYPES, ORIGIN, capture_entry, url_game
from verify_visual_resources_2001 import PC, Resources, git, path

PLAY_TYPES = {2102: '1002', 2202: '4002', 2300: '13001', 2001: '2001'}
ISOLATION_TOTALS = {2003: 6, 2102: 2, 2001: 42}


def observe(page, endpoint, action):
    with page.expect_response(lambda r: path(r.url).lower() == endpoint) as loaded:
        action()
    response = loaded.value
    payload = response.json()
    query = parse_qs(urlsplit(response.url).query)
    request = {key: query.get(key, [None])[0] for key in ('Date', 'Period', 'MarketType', 'pageindex')}
    request.update(http=response.status, method=response.request.method, status=payload.get('Status'),
                   referer_game=url_game(response.request.headers.get('referer', '')))
    return request, payload.get('Data')


def check_game(page, resources, out, gid, *, subcompany=False, isolation_total=None):
    row = {'game': gid, 'steps': {}}
    stage = 'entry'
    try:
        entry = capture_entry(page, resources, out, gid, GAME_TYPES[gid])
        row['runtime'] = entry.get('runtime')
        assert entry.get('selected') and entry.get('iframe', {}).get('url_game') == str(gid)
        assert row['runtime']['game'] == gid and row['runtime']['type'] == GAME_TYPES[gid]
        frame = game_frame(page)
        stage = 'menu'
        page.locator('#nav a[name="stat"]').click()
        frame.wait_for_function("decodeURIComponent(location.hash).startsWith('#!stat')")
        opened, _ = observe(page, ODDS, lambda: page.locator('#nav a[name="oddslog"]').click())
        row['steps']['open'] = opened
        form = frame.locator('#oddslog')
        endpoint = SUB_ODDS if subcompany or isolation_total is not None else ODDS
        if endpoint == SUB_ODDS:
            switched, _ = observe(page, endpoint, lambda: form.locator('#RecordType').select_option('10'))
            row['steps']['category'] = switched
        stage = 'history'
        # Selecting a date loads its period directory and also queries the first period.
        with page.expect_response(lambda r: path(r.url).lower() == endpoint):
            dated, data = observe(page, PERIODS, lambda: select_date(frame, '#oddslog #Date', HISTORICAL_DATE))
        row['steps']['date'] = dated
        assert dated['Date'] == HISTORICAL_DATE and data['Periods']
        period_filter = '0' if isolation_total is not None else HISTORICAL_PERIOD
        if period_filter != '0':
            assert period_filter in map(str, data['Periods'])
        period, data = observe(page, endpoint, lambda: form.locator('#PeriodId').select_option(period_filter))
        row['steps']['period'] = period
        assert (period['Date'], period['Period'], period['MarketType']) == (HISTORICAL_DATE, period_filter, '0')
        stage = 'result'
        if isolation_total is not None:
            check_game_isolation(page, form, out, row, data, isolation_total)
        elif subcompany:
            check_nonempty(page, form, out, row, data)
        else:
            check_empty_filter(page, form, out, row, PLAY_TYPES[gid])
        row['passed'] = all((s['http'], s['method'], s['status'], s['referer_game']) ==
                            (200, 'GET', 1, str(gid)) for s in row['steps'].values())
    except Exception as exc:
        row.update(passed=False, error={'stage': stage, 'type': type(exc).__name__})
    return row


def check_empty_filter(page, form, out, row, play):
    market = form.locator('#MarketType')
    row['play_label'] = market.locator(f'option[value="{play}"]').text_content().strip()
    assert row['play_label']
    tbody = form.locator('#LogContainer tbody')
    for action, value in (('select', play), ('clear', '0')):
        result, data = observe(page, ODDS, lambda: market.select_option(value))
        row['steps'][action] = result
        assert (result['MarketType'], result['Date'], result['Period']) == (
            value, HISTORICAL_DATE, HISTORICAL_PERIOD)
        assert result['pageindex'] in (None, '1')
        assert isinstance(data['Details'], list)
        result['rows'] = len(data['Details'])
        if result['rows']:
            expect(tbody.locator('tr:has(td:nth-child(2))')).to_have_count(result['rows'])
        else:
            expect(tbody).to_contain_text('暂无数据')
        expect(market).to_have_value(value)
        if action == 'select':
            form.screenshot(path=out / f"filter-{row['game']}.png", mask=[tbody])


def check_nonempty(page, form, out, row, baseline):
    market = form.locator('#MarketType')
    pager = form.locator('#pager')
    tbody = form.locator('#LogContainer tbody')
    baseline_step = row['steps']['period']
    baseline_step['total'] = baseline['RecordCount']
    assert baseline['RecordCount'] == 42
    first_ids = set()
    for action, play, index, total, count in (
        ('first_play', '2001', 1, 34, 30),
        ('next_page', '2001', 2, 34, 4),
        ('second_play', '2002', 1, 4, 4),
        ('third_play', '2003', 1, 4, 4),
        ('no_match', '2011', 1, 0, 0),
        ('clear', '0', 1, 42, 30),
    ):
        control = (lambda: pager.locator('.btn-next').click()) if index == 2 else (
            lambda: market.select_option(play))
        result, data = observe(page, SUB_ODDS, control)
        row['steps'][action] = result
        details = data['Details']
        market_ids = sorted({str(item['MarketTypeId']) for item in details})
        result.update(total=data['RecordCount'], response_page=data['PageIndex'],
                      rows=len(details), returned_market_types=market_ids)
        assert (result['MarketType'], result['Date'], result['Period']) == (
            play, HISTORICAL_DATE, HISTORICAL_PERIOD)
        assert (result['pageindex'] or '1') == str(index)
        assert (data['RecordCount'], data['PageIndex'], len(details)) == (total, index, count)
        if play != '0':
            assert market_ids == ([play] if count else [])
        if count:
            expect(tbody.locator('tr td:nth-child(5)')).to_have_text([str(x['BetNoName']) for x in details])
        else:
            expect(tbody).to_contain_text('暂无数据')
        if action in ('first_play', 'next_page'):
            ids = {item['Id'] for item in details}
            assert len(ids) == count and not first_ids.intersection(ids)
            first_ids.update(ids)
            expect(pager.locator('.pageindex')).to_have_text(str(index))
        if action in ('next_page', 'second_play', 'no_match'):
            form.screenshot(path=out / f'subcompany-{action}.png', mask=[tbody, form.locator('#SubCompanyId')])
    row['distinct_rows_across_first_play_pages'] = len(first_ids)


def check_game_isolation(page, form, out, row, data, total):
    tbody = form.locator('#LogContainer tbody')
    seen = set()
    step = row['steps']['period']
    assert data['RecordCount'] == total
    page_size = data['PageSize']
    assert page_size == 30
    for index in range(1, (total + page_size - 1) // page_size + 1):
        if index > 1:
            step, data = observe(page, SUB_ODDS, lambda: form.locator('#pager .btn-next').click())
            row['steps'][f'page_{index}'] = step
        details = data['Details']
        gids = sorted({str(item['GameId']) for item in details})
        periods = sorted({str(item['PeriodNo']) for item in details})
        step.update(total=data['RecordCount'], response_page=data['PageIndex'], rows=len(details),
                    returned_games=gids, returned_periods=periods)
        assert (step['Date'], step['Period'], step['MarketType'], step['pageindex'] or '1') == (
            HISTORICAL_DATE, '0', '0', str(index))
        assert (step['total'], step['response_page'], step['rows']) == (
            total, index, min(page_size, total - len(seen)))
        assert gids == [str(row['game'])]
        assert all(str(item['CreatedTimeString']).startswith(HISTORICAL_DATE) for item in details)
        ids = {item['Id'] for item in details}
        assert len(ids) == len(details) and not seen.intersection(ids)
        seen.update(ids)
        expect(tbody.locator('tr td:nth-child(5)')).to_have_text([str(item['BetNoName']) for item in details])
        form.screenshot(path=out / f"isolation-{row['game']}-{index}.png",
                        mask=[tbody, form.locator('#SubCompanyId')])
    assert len(seen) == total
    row['distinct_rows_checked'] = len(seen)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path, help='New evidence directory')
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--subcompany', action='store_true', help='Use the historical 2001 nonempty log sample')
    modes.add_argument('--game-isolation', action='store_true', help='Compare three nonempty sets under the same query')
    args = parser.parse_args()
    args.out.mkdir()
    with slot_lease(1), sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
        page = browser.new_page(viewport=PC, service_workers='block')
        page.set_default_timeout(8000)
        resources = Resources(page, ORIGIN, 'daxin-frontend')
        auth = login(page, ORIGIN, allow_fallback=False)['authentication_status']
        rows = []
        if auth == 'dologin-reached-shell':
            if args.game_isolation:
                rows = [check_game(page, resources, args.out, gid, isolation_total=total)
                        for gid, total in ISOLATION_TOTALS.items()]
            elif args.subcompany:
                page.locator('#lottery_list a.item[gameid="2102"]').click()
                page.wait_for_function("new URL(document.querySelector('#ifr_main').contentWindow.location.href)"
                                       ".searchParams.get('GameId') === '2102'")
                rows = [check_game(page, resources, args.out, 2001, subcompany=True)]
            else:
                rows = [check_game(page, resources, args.out, gid) for gid in PLAY_TYPES]
        browser.close()
    expected_games = len(ISOLATION_TOTALS if args.game_isolation else PLAY_TYPES)
    passed = (len(rows) == (1 if args.subcompany else expected_games) and all(row['passed'] for row in rows)
              and not resources.blocked and not resources.page_errors)
    result = {'checkout': git('rev-parse', 'HEAD'), 'source': ORIGIN, 'viewport': PC,
              'authentication': auth, 'games': rows, 'blocked_writes': resources.blocked,
              'page_errors': dict(resources.page_errors), 'passed': passed}
    (args.out / 'result.json').write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(json.dumps({'out': str(args.out), 'passed': passed}))
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(main())
