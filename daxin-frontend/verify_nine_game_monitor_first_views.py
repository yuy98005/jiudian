#!/usr/bin/env python3
"""RIZ-1327: verify native monitor first views and refreshes across all nine games."""
import argparse
import hashlib
import json
import traceback
from collections import Counter
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

from verify_k3_monitor_first_view_contract import read_contract as read_k3_contract
from verify_klsf_monitor_first_view import KLSF_MARKETS
from verify_ssc_monitor_first_view_contract import (
    FIRST_LABEL, ORIGIN, PC, ROOT, Resources, capture_entry, game_frame, git, login,
    path, read_contract as read_ssc_contract, slot_lease, url_game,
)

# Interleave families in one browser session, including the overflow entry and return to 2001.
CASES = ((2002, 1), (2102, 2), (2202, 3), (2300, 4), (2003, 1),
         (2203, 3), (2103, 2), (2301, 4), (2001, 1))


def load_contracts():
    ssc_groups, _, _, _ = read_ssc_contract()
    _, k3 = read_k3_contract()

    def flatten(groups):
        return [int(market) for group in groups for market in group]

    # Link, active tab, ordered request markets, odds rows, draw balls, summary tabs.
    return {
        1: ('guanyh', '\u51a0\u4e9a\u548c', [2001, 2002, 2003], 21, 10, 4),
        2: ('zhengh', FIRST_LABEL, flatten(ssc_groups), 92, 5, 1),
        3: ('zhengm', '\u6b63\u7801', list(KLSF_MARKETS), 26, 8, 11),
        4: ('zhengh', FIRST_LABEL, flatten(k3['candidate_groups']), 52, 3, 1),
    }


def verify_game(page, resources, out, game, family, contract):
    entry = capture_entry(page, resources, out, game, family)
    assert not entry.get('error') and entry['selected'] and entry['runtime']
    assert entry['iframe']['url_game'] == str(game)
    assert (entry['runtime']['game'], entry['runtime']['type']) == (game, family)
    link, label, market_ids, row_count, draw_balls, tab_count = contract
    panel = game_frame(page).locator('#monitor')
    rows = panel.locator('tr[name="betno"]')
    tabs = panel.locator('.subnav')

    def read(endpoint, control):
        with page.expect_response(lambda r: path(r.url) == '/Monitor/' + endpoint
                                  and r.request.method == 'GET') as pending:
            control.click()
        response = pending.value
        query = parse_qs(urlsplit(response.url).query)
        ref_game = url_game(response.request.headers.get('referer', ''))
        assert ref_game == str(game)
        explicit = [value for key, values in query.items() if key.lower() == 'gameid' for value in values]
        assert not explicit or explicit == [str(game)]
        assert query['Link'] == [link]
        assert list(map(int, json.loads(query['MarketTypeIds'][0]))) == market_ids
        payload = response.json()
        assert response.status == 200 and payload['Status'] == 1
        data = payload['Data']
        main = data['MainData']
        odds = main['OddsData']
        assert len(main['SumMoney']) == tab_count and len(data['PrevPeriod']['DrawNumber']) == draw_balls
        assert len(odds) == row_count and {row['MarketTypeId'] for row in odds} == set(market_ids)
        expect(tabs.locator('a.item')).to_have_count(tab_count)
        expect(tabs.locator('a.on')).to_contain_text(label)
        expect(rows).to_have_count(row_count)
        rendered = rows.evaluate_all('''rows => rows.map(row => {
            const cell = row.querySelector('td.t');
            return [Number(row.getAttribute('marketType')), Number(row.id),
                (cell.querySelector('[aria-label]')?.getAttribute('aria-label') || cell.textContent).trim()];
        })''')
        assert all(name for _, _, name in rendered)
        assert Counter((market, betno) for market, betno, _ in rendered) == Counter(
            (row['MarketTypeId'], row['BetNo']) for row in odds)
        return {'referer_game': int(ref_game), 'http': response.status, 'status': payload['Status'],
                'odds_rows': len(odds), 'rendered_rows': len(rendered), 'draw_balls': draw_balls,
                'summary_tabs': tab_count}

    initial = read('GetPageInit', page.locator('#nav a[name="monitor"]').first)
    refresh = read('GetPageRefresh', panel.locator('.fn-refresh'))
    return {'game': game, 'type': family, 'entry': entry['entry'], 'active_tab': label,
            'link': link, 'markets': market_ids, 'initial': initial, 'refresh': refresh}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path, help='New evidence directory')
    args = parser.parse_args()
    contracts = load_contracts()
    webroot = ROOT / 'daxin-frontend/webroot'
    assets = ['_pages/game_index.html', 'g/Htmls/Monitor/monitor.html'] + [
        f'g/Scripts/Monitor/{family}-first-view.js' for family in ('ssc', 'klsf', 'k3')]
    result = {'checkout': git('rev-parse', 'HEAD'), 'origin': ORIGIN,
              'scope': 'one group1 browser session, native menu reads and refreshes; no response overrides',
              'local_asset_sha256': {name: hashlib.sha256((webroot / name).read_bytes()).hexdigest()
                                     for name in assets}, 'games': []}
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
    result['passed'] = len(result['games']) == len(CASES) and not result['blocked_writes'] and not result['page_errors']
    (args.out / 'result.json').write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f"{len(result['games'])}/{len(CASES)} matched: {args.out} (passed={result['passed']})")
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
