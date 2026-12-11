#!/usr/bin/env python3
"""RIZ-1327: verify monitor handicap selection and manual refresh in group1."""
import argparse
import json
import traceback
from collections import Counter
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

from verify_klsf_monitor_first_view import TWO_SIDED_MARKETS, TWO_SIDED_TAB
from verify_nine_game_monitor_first_views import load_contracts
from verify_ssc_monitor_first_view_contract import (
    ORIGIN, PC, Resources, capture_entry, game_frame, git, login, path, slot_lease, url_game,
)

CASES = ((2102, 2), (2202, 3), (2300, 4), (2001, 1))


def verify_game(page, resources, out, game, family, contract):
    entry = capture_entry(page, resources, out, game, family)
    assert not entry.get('error') and (entry['runtime']['game'], entry['runtime']['type']) == (game, family)
    panel = game_frame(page).locator('#monitor')
    selector = panel.locator('select[name="handicapId"]')
    rows = panel.locator('tr[name="betno"]')
    link, tab, markets, count, _, _ = contract

    def read(action, endpoint, trigger, value, steps):
        with page.expect_response(lambda r: path(r.url) == '/Monitor/' + endpoint
                                  and r.request.method == 'GET') as pending:
            trigger()
        response = pending.value
        query = {key.lower(): values for key, values in parse_qs(urlsplit(response.url).query).items()}
        ref_game = url_game(response.request.headers.get('referer', ''))
        payload = response.json()
        assert response.status == 200 and payload['Status'] == 1
        odds = payload['Data']['MainData']['OddsData']
        expect(selector).to_have_value(value)
        expect(panel.locator('.subnav a.on')).to_contain_text(tab)
        expect(rows).to_have_count(count)
        rendered = rows.evaluate_all('''rows => rows.map(row => [
            Number(row.getAttribute('marketType')), Number(row.id)
        ])''')
        steps.append({'action': action, 'endpoint': endpoint, 'selected_value': selector.input_value(),
                      'handicap_id': query.get('handicapid', []), 'referer_game': ref_game,
                      'link': query['link'], 'markets': json.loads(query['markettypeids'][0]),
                      'odds_rows': len(odds), 'rendered_rows': len(rendered)})
        assert ref_game == str(game) and query.get('gameid', [str(game)]) == [str(game)]
        assert query['link'] == [link] and list(map(int, steps[-1]['markets'])) == markets
        assert len(odds) == count and Counter(map(tuple, rendered)) == Counter(
            (row['MarketTypeId'], row['BetNo']) for row in odds)

    steps = []
    read('initial', 'GetPageInit', page.locator('#nav a[name="monitor"]').first.click, '1', steps)
    if family == 3:
        link, tab, markets, count = 'liangm', TWO_SIDED_TAB, list(TWO_SIDED_MARKETS), 78
        target = panel.locator('.subnav').get_by_role('link', name=tab)
        read('two-sided-tab', 'GetPageInit', target.click, '1', steps)
    expect(selector.locator('option[value="1"]')).to_have_text('A\u76d8')
    expect(selector.locator('option[value="2"]')).to_have_text('B\u76d8')
    panel.locator('#sel_timespan').select_option('50')
    read('select-b', 'GetPageRefresh', lambda: selector.select_option('2'), '2', steps)
    read('refresh-b', 'GetPageRefresh', panel.locator('.fn-refresh').click, '2', steps)
    selector.screenshot(path=out / f'handicap-b-{game}.png')
    read('restore-a', 'GetPageRefresh', lambda: selector.select_option('1'), '1', steps)
    return {'game': game, 'tab': tab, 'steps': steps}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path, help='New evidence directory')
    args = parser.parse_args()
    contracts = load_contracts()
    result = {'checkout': git('rev-parse', 'HEAD'), 'origin': ORIGIN, 'games': [],
              'scope': 'native group1 GETs and UI state; not a check of handicap pricing'}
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
                    result['games'].append(verify_game(page, resources, args.out, game, family, contracts[family]))
            except Exception as exc:
                frame = next(f for f in reversed(traceback.extract_tb(exc.__traceback__))
                             if f.filename == __file__)
                result['error'] = f'{type(exc).__name__} ({frame.name}:{frame.lineno})'
            result.update(blocked_writes=resources.blocked, page_errors=dict(resources.page_errors))
    result['request_mismatches'] = [
        {'game': game['game'], 'action': step['action']}
        for game in result['games'] for step in game['steps']
        if step['endpoint'] == 'GetPageRefresh' and step['handicap_id'] != [step['selected_value']]
    ]
    result['passed'] = (len(result['games']) == len(CASES) and not result['request_mismatches']
                        and not result['blocked_writes'] and not result['page_errors'])
    (args.out / 'result.json').write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f"{len(result['games'])}/{len(CASES)} verified: {args.out} (passed={result['passed']})")
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
