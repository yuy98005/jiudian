#!/usr/bin/env python3
"""RIZ-1327: compare the K3 monitor first view with the archived type4 contract."""
import argparse
import hashlib
import json
import re
import traceback
from decimal import Decimal
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

from verify_ssc_monitor_first_view_contract import (
    FIRST_LABEL, ORIGIN, PC, ROOT, Resources, capture_entry, game_frame,
    git, login, path, slot_lease, url_game,
)

ASSET = 'daxin-agent/webroot/game-assets/type4/Scripts/app.js'
TEMPLATE = 'daxin-agent/webroot/game-assets/type4/Htmls/Monitor/monitor.html'
FIXTURE = 'shared/game-blueprints/game2301_GetPageInit.json'
OPTIONAL_ROW_FIELDS = ('OddsExtension', 'Profits')


def read_contract():
    source = (ROOT / ASSET).read_text(encoding='utf-8-sig')
    groups = json.loads(re.search(r'zhengh:(\[\[.*?\]\])\},G\.betnoMapping=', source)[1])
    assert f'name:"{FIRST_LABEL}",link:"#!monitor",module:"zhengh"' in source
    mapping = re.search(r'G\.betnoMapping=\{(.*?)\}', source)[1]
    # The archived JS writes the all-triples option key as 1301e3.
    names = {int(Decimal(key)): json.loads(pair)[1] for key, pair in
             re.findall(r'(\d+(?:e\d+)?):(\["[^"]*","[^"]*"\])', mapping)}
    template = (ROOT / TEMPLATE).read_text(encoding='utf-8-sig')
    headings = re.findall(r"id:'\d+',\s*name:\"([^\"]+)\"", template)
    assert len(headings) == len(groups) == 6
    fixture = json.loads((ROOT / FIXTURE).read_text())['Data']
    rows = fixture['MainData']['OddsData']
    expected = {(row['MarketTypeId'], row['BetNo']) for row in rows}
    assert len(rows) == len(expected) == 52
    assert all(names.get(betno) for _, betno in expected)
    assert {market for market, _ in expected} == {int(market) for group in groups for market in group}
    named_options = {str(betno): names[betno] for _, betno in sorted(expected)}
    return expected, {
        'candidate_link': 'zhengh', 'candidate_tab': FIRST_LABEL, 'candidate_groups': groups,
        'group_headings': headings, 'option_labels_by_betno': named_options,
        'recent_draw_rows': len(fixture['RecentDrawResultData']),
        'optional_rows': {key: sum(isinstance(row.get(key), list) for row in rows)
                          for key in OPTIONAL_ROW_FIELDS},
        'sha256': {file: hashlib.sha256((ROOT / file).read_bytes()).hexdigest()
                   for file in (ASSET, TEMPLATE, FIXTURE)},
    }


def compare(page, resources, out, game, contract, expected):
    entry = capture_entry(page, resources, out, game, 4)
    assert not entry.get('error') and (entry['runtime']['game'], entry['runtime']['type']) == (game, 4)
    with page.expect_response(lambda r: path(r.url) == '/Monitor/GetPageInit'
                              and r.request.method == 'GET') as pending:
        page.locator('#nav a[name="monitor"]').first.click()
    baseline = pending.value
    original = baseline.json()
    query = parse_qs(urlsplit(baseline.url).query)
    assert baseline.status == 200 and original['Status'] == 1
    assert query['Link'] == ['guanyh']
    markets = list(map(int, json.loads(query['MarketTypeIds'][0])))
    assert markets == [2001, 2002, 2003]
    assert url_game(baseline.request.headers.get('referer', '')) == str(game)
    assert not original['Data']['MainData']['OddsData']
    frame = game_frame(page)
    active = frame.locator('#monitor .subnav a.on')
    expect(active).to_contain_text('\u51a0\u4e9a\u548c')
    expect(frame.locator('#monitor tr[name="betno"]')).to_have_count(0)

    groups = contract['candidate_groups']
    with page.expect_response(lambda r: path(r.url) == '/Monitor/GetPageInit'
                              and parse_qs(urlsplit(r.url).query).get('Link') == ['zhengh']) as pending:
        observed = frame.evaluate('''async ({url, groups, labels, optionalFields}) => {
            const probe = new URL(url);
            if (probe.origin !== location.origin) throw Error("Unexpected origin");
            probe.searchParams.set('Link', 'zhengh');
            probe.searchParams.set('MarketTypeIds', JSON.stringify(groups.flat()));
            const response = await fetch(probe, {cache: 'no-store', redirect: 'error'});
            const {Status, Data} = await response.json();
            const main = Data.MainData;
            const pairs = rows => rows.map(row => [row.MarketTypeId, row.BetNo]);
            const format = markets => G.format.monitor({Data: {
                TodayProfit: 0, MainData: {
                    OddsData: main.OddsData.map(({BetNo, MarketTypeId}) => ({BetNo, MarketTypeId})),
                    TotalStatData: [], SumMoney: Array(main.SumMoney.length).fill(0),
                },
            }}, {}, markets).Data;
            const candidate = format(groups);
            return {http: response.status, status: Status, previous_balls: Data.PrevPeriod.DrawNumber.length,
                    native_pairs: pairs(main.OddsData), candidate_groups: candidate.OddsData.map(pairs),
                    racing_group_sizes: format(G.marketTypeId.guanyh).OddsData.map(rows => rows.length),
                    candidate_current_tabs: candidate.SumMoneyData.map(tab => tab.name || ''),
                    missing_current_names: main.OddsData.filter(row => !G.format.sufname(row.BetNo)).length,
                    mismatched_current_names: main.OddsData.filter(row =>
                        G.format.sufname(row.BetNo) !== labels[row.BetNo]).length,
                    recent_draw_rows: Data.RecentDrawResultData?.length ?? null,
                    optional_rows: Object.fromEntries(optionalFields.map(key =>
                        [key, main.OddsData.filter(row => Array.isArray(row[key])).length])),
            };
        }''', {'url': baseline.url, 'groups': groups, 'labels': contract['option_labels_by_betno'],
               'optionalFields': OPTIONAL_ROW_FIELDS})
    assert pending.value.request.method == 'GET'
    assert url_game(pending.value.request.headers.get('referer', '')) == str(game)
    assert (observed['http'], observed['status'], observed['previous_balls']) == (200, 1, 3)
    pairs = observed.pop('native_pairs')
    assert len(pairs) == 52 and {tuple(pair) for pair in pairs} == expected
    assert not any(observed['racing_group_sizes'])
    expected_groups = [[pair for market in group for pair in sorted(expected) if pair[0] == int(market)]
                       for group in groups]
    candidate = observed.pop('candidate_groups')
    assert [[tuple(pair) for pair in group] for group in candidate] == expected_groups
    return {'game': game, 'entry': entry['entry'], 'menu_link': query['Link'][0], 'menu_markets': markets,
            'menu_odds_rows': 0, 'candidate_odds_rows': len(pairs),
            'candidate_group_sizes': list(map(len, candidate)), 'pairs_and_group_order_match_archive': True,
            **observed}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path, help='New evidence directory')
    args = parser.parse_args()
    expected, contract = read_contract()
    result = {'checkout': git('rev-parse', 'HEAD'), 'origin': ORIGIN, 'contract': contract,
              'scope': 'native menu read and same-iframe formatter diagnostic; no response overrides', 'games': []}
    with slot_lease(1), sync_playwright() as playwright:
        args.out.mkdir()
        with playwright.chromium.launch(headless=True, args=['--no-sandbox']) as browser:
            page = browser.new_page(viewport=PC, service_workers='block')
            page.set_default_timeout(8000)
            resources = Resources(page, ORIGIN, 'daxin-frontend')
            try:
                assert login(page, ORIGIN, allow_fallback=False)['authentication_status'] == 'dologin-reached-shell'
                for game in (2300, 2301):
                    result['step_game'] = game
                    result['games'].append(compare(page, resources, args.out, game, contract, expected))
            except Exception as exc:
                frame = next(f for f in reversed(traceback.extract_tb(exc.__traceback__))
                             if f.filename == __file__)
                result['error'] = f'{type(exc).__name__} ({Path(frame.filename).name}:{frame.lineno})'
            result.update(blocked_writes=resources.blocked, page_errors=dict(resources.page_errors))
    result['passed'] = len(result['games']) == 2 and not result['blocked_writes'] and not result['page_errors']
    (args.out / 'result.json').write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f"{len(result['games'])}/2 diagnosed: {args.out} (passed={result['passed']})")
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
