#!/usr/bin/env python3
"""RIZ-1327: verify the native monitor statMoney control, not accounting results."""
import argparse
import json
import traceback
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

from verify_klsf_monitor_first_view import TWO_SIDED_MARKETS, TWO_SIDED_TAB
from verify_nine_game_monitor_first_views import load_contracts
from verify_ssc_monitor_first_view_contract import (
    ORIGIN, PC, Resources, capture_entry, game_frame, git, login, path, slot_lease, url_game,
)

CASES = ((2102, 2), (2202, 3), (2300, 4), (2001, 1))
REAL = '\u5b9e\u8d27'
VIRTUAL = '\u865a\u8d27'


def verify_filter(page, resources, out, game, family, contract):
    entry = capture_entry(page, resources, out, game, family)
    assert not entry.get('error') and (entry['runtime']['game'], entry['runtime']['type']) == (game, family)
    panel = game_frame(page).locator('#monitor')
    selector = panel.locator('select[name="statMoney"]')
    link, tab, markets, rows, _, _ = contract

    def read(action, endpoint, trigger, value):
        with page.expect_response(lambda r: path(r.url) == '/Monitor/' + endpoint
                                  and r.request.method == 'GET') as pending:
            trigger()
        response = pending.value
        query = parse_qs(urlsplit(response.url).query)
        referer_game = url_game(response.request.headers.get('referer', ''))
        assert referer_game == str(game) and query['Link'] == [link]
        assert list(map(int, json.loads(query['MarketTypeIds'][0]))) == markets
        stat_money = [item for key, values in query.items() if key.lower() == 'statmoney' for item in values]
        payload = response.json()
        assert response.status == 200 and payload['Status'] == 1
        assert len(payload['Data']['MainData']['OddsData']) == rows
        expect(panel.locator('.subnav a.on')).to_contain_text(tab)
        expect(panel.locator('tr[name="betno"]')).to_have_count(rows)
        expect(selector).to_have_value(value)
        return {'action': action, 'endpoint': endpoint, 'stat_money': stat_money,
                'selected_value': value, 'request_matches_selection': stat_money == [value],
                'referer_game': int(referer_game), 'link': link, 'markets': markets, 'odds_rows': rows}

    steps = [read('initial', 'GetPageInit', page.locator('#nav a[name="monitor"]').first.click, '1')]
    expect(selector.locator('option')).to_have_text([REAL, VIRTUAL])
    if family == 3:
        link, tab, markets, rows = 'liangm', TWO_SIDED_TAB, list(TWO_SIDED_MARKETS), 78
        steps.append(read('two-sided-tab', 'GetPageInit',
                          panel.locator('.subnav').get_by_role('link', name=tab).click, '1'))
    steps.append(read('select-virtual', 'GetPageRefresh', lambda: selector.select_option(label=VIRTUAL), '0'))
    steps.append(read('refresh-virtual', 'GetPageRefresh', panel.locator('.fn-refresh').click, '0'))
    selector.screenshot(path=out / f'stat-money-virtual-{game}.png')
    steps.append(read('restore-real', 'GetPageRefresh', lambda: selector.select_option(label=REAL), '1'))
    return {'game': game, 'tab': tab, 'steps': steps}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path, help='New evidence directory')
    args = parser.parse_args()
    contracts = load_contracts()
    result = {'checkout': git('rev-parse', 'HEAD'), 'origin': ORIGIN,
              'scope': 'native group1 GETs and UI state; not a check of accounting semantics', 'games': []}
    with slot_lease(1), sync_playwright() as playwright:
        args.out.mkdir()
        with playwright.chromium.launch(headless=True, args=['--no-sandbox']) as browser:
            page = browser.new_page(viewport=PC, service_workers='block')
            page.set_default_timeout(8000)
            resources = Resources(page, ORIGIN, 'daxin-frontend')
            try:
                assert login(page, ORIGIN, allow_fallback=False)['authentication_status'] == 'dologin-reached-shell'
                for game, family in CASES:
                    result['step_game'] = game
                    result['games'].append(verify_filter(page, resources, args.out, game, family, contracts[family]))
            except Exception as exc:
                frame = next(f for f in reversed(traceback.extract_tb(exc.__traceback__))
                             if f.filename == __file__)
                result['error'] = f'{type(exc).__name__} ({frame.name}:{frame.lineno})'
            result.update(blocked_writes=resources.blocked, page_errors=dict(resources.page_errors))
    result['request_mismatches'] = [
        {'game': game['game'], 'action': step['action']}
        for game in result['games'] for step in game['steps'] if not step['request_matches_selection']
    ]
    result['passed'] = (len(result['games']) == len(CASES) and not result['request_mismatches']
                        and not result['blocked_writes'] and not result['page_errors'])
    (args.out / 'result.json').write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f"{len(result['games'])}/{len(CASES)} verified: {args.out} (passed={result['passed']})")
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
