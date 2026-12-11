#!/usr/bin/env python3
"""RIZ-1327: verify four admin odds-log play filters in isolated group1."""
import argparse
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

from qa_slot_lock import slot_lease
from verify_admin_2001_interactions import game_frame, login
from verify_admin_2001_stat_result_oddslog import HISTORICAL_DATE, HISTORICAL_PERIOD, ODDS, PERIODS, select_date
from verify_admin_game_entries import GAME_TYPES, ORIGIN, capture_entry, url_game
from verify_visual_resources_2001 import PC, Resources, git, path

PLAY_TYPES = {2102: '1002', 2202: '4002', 2300: '13001', 2001: '2001'}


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


def check_game(page, resources, out, gid):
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
        stage = 'history'
        # Selecting a date loads its period directory and also queries the first period.
        with page.expect_response(lambda r: path(r.url).lower() == ODDS):
            dated, data = observe(page, PERIODS, lambda: select_date(frame, '#oddslog #Date', HISTORICAL_DATE))
        row['steps']['date'] = dated
        assert dated['Date'] == HISTORICAL_DATE and HISTORICAL_PERIOD in map(str, data['Periods'])
        period, _ = observe(page, ODDS, lambda: form.locator('#PeriodId').select_option(HISTORICAL_PERIOD))
        row['steps']['period'] = period
        assert (period['Date'], period['Period'], period['MarketType']) == (HISTORICAL_DATE, HISTORICAL_PERIOD, '0')
        stage = 'play_type'
        market = form.locator('#MarketType')
        play = PLAY_TYPES[gid]
        row['play_label'] = market.locator(f'option[value="{play}"]').text_content().strip()
        assert row['play_label']
        tbody = form.locator('#LogContainer tbody')
        for action, value in (('select', play), ('clear', '0')):
            stage = action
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
                form.screenshot(path=out / f'filter-{gid}.png', mask=[tbody])
        row['passed'] = all((s['http'], s['method'], s['status'], s['referer_game']) ==
                            (200, 'GET', 1, str(gid)) for s in row['steps'].values())
    except Exception as exc:
        row.update(passed=False, error={'stage': stage, 'type': type(exc).__name__})
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path, help='New evidence directory')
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
            rows = [check_game(page, resources, args.out, gid) for gid in PLAY_TYPES]
        browser.close()
    passed = (len(rows) == len(PLAY_TYPES) and all(row['passed'] for row in rows)
              and not resources.blocked and not resources.page_errors)
    result = {'checkout': git('rev-parse', 'HEAD'), 'source': ORIGIN, 'viewport': PC,
              'authentication': auth, 'games': rows, 'blocked_writes': resources.blocked,
              'page_errors': dict(resources.page_errors), 'passed': passed}
    (args.out / 'result.json').write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(json.dumps({'out': str(args.out), 'passed': passed}))
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(main())
