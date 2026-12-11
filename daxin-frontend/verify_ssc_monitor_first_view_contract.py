#!/usr/bin/env python3
"""RIZ-1327: diagnose the SSC monitor first-view contract without changing the UI."""
import argparse
import hashlib
import json
import re
import sys
import traceback
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from qa_slot_lock import slot_lease
from verify_admin_2001_interactions import game_frame, login
from verify_admin_game_entries import ORIGIN, capture_entry, url_game
from verify_visual_resources_2001 import PC, Resources, git, path

ASSET = 'daxin-agent/webroot/game-assets/type2/Scripts/app.js'
FIXTURE = 'shared/game-blueprints/game2103_GetPageInit.json'
FIRST_LABEL = '\u6574\u5408'


def read_contract():
    asset = (ROOT / ASSET).read_bytes()
    source = asset.decode('utf-8-sig')
    groups = json.loads(re.search(r'zhengh:(\[\[.*?\]\]),zongh:', source)[1])
    assert f'name:"{FIRST_LABEL}",link:"#!monitor",module:"zhengh"' in source
    mapping = re.search(r'G\.betnoMapping=\{(.*?)\}', source)[1]
    names = {int(key): json.loads(pair)[1] for key, pair in
             re.findall(r'(\d+):(\["[^"]*","[^"]*"\])', mapping)}
    fixture = (ROOT / FIXTURE).read_bytes()
    rows = json.loads(fixture)['Data']['MainData']['OddsData']
    expected = {(row['MarketTypeId'], row['BetNo']) for row in rows}
    assert len(rows) == len(expected) == 92
    assert all(names.get(betno) for _, betno in expected)
    return groups, names, expected, {
        'reference_asset': ASSET, 'reference_sha256': hashlib.sha256(asset).hexdigest(),
        'archive': FIXTURE, 'archive_sha256': hashlib.sha256(fixture).hexdigest(),
        'candidate_link': 'zhengh', 'candidate_tab': FIRST_LABEL, 'candidate_groups': groups,
    }


def compare(page, resources, out, game, groups, names, expected):
    entry = capture_entry(page, resources, out, game, 2)
    assert not entry.get('error') and (entry['runtime']['game'], entry['runtime']['type']) == (game, 2)
    with page.expect_response(lambda r: path(r.url) == '/Monitor/GetPageInit'
                              and r.request.method == 'GET') as pending:
        page.locator('#nav a[name="monitor"]').first.click()
    response = pending.value
    original = response.json()
    query = parse_qs(urlsplit(response.url).query)
    assert response.status == 200 and original['Status'] == 1
    assert query['Link'] == ['guanyh']
    original_markets = list(map(int, json.loads(query['MarketTypeIds'][0])))
    assert original_markets == [2001, 2002, 2003]
    assert url_game(response.request.headers.get('referer', '')) == str(game)
    assert not original['Data']['MainData']['OddsData']

    frame = game_frame(page)
    active = frame.locator('#monitor .subnav a.on')
    expect(active).to_have_text(re.compile(r'\u51a0\u4e9a\u548c'))
    expect(frame.locator('#monitor tr[name="betno"]')).to_have_count(0)
    # Fetch the candidate from the same iframe, without intercepting any UI request.
    observed = frame.evaluate('''async ({url, groups, labels}) => {
        const request = new URL(url);
        request.searchParams.set('Link', 'zhengh');
        request.searchParams.set('MarketTypeIds', JSON.stringify(groups.flat()));
        const response = await fetch(request, {cache: 'no-store', redirect: 'error'});
        const {Status, Data} = await response.json();
        const source = Data.MainData.OddsData;
        const format = markets => {
            const clean = {Data: {TodayProfit: 0, MainData: {
                OddsData: source.map(({BetNo, MarketTypeId}) => ({BetNo, MarketTypeId})),
                TotalStatData: [], SumMoney: Array(Data.MainData.SumMoney.length).fill(0),
            }}};
            const result = G.format.monitor(clean, {}, markets).Data;
            return {rows: result.OddsData.map(group => group.map(row => [row.MarketTypeId, row.BetNo])),
                    tabs: result.SumMoneyData.map(item => item.name || '')};
        };
        return {
            http: response.status, status: Status, previousBalls: Data.PrevPeriod.DrawNumber.length,
            nativePairs: source.map(row => [row.MarketTypeId, row.BetNo]),
            racing: format(G.marketTypeId.guanyh), candidate: format(groups),
            missingCurrentNames: source.filter(row => !G.format.sufname(row.BetNo)).length,
            mismatchedCurrentNames: source.filter(row => G.format.sufname(row.BetNo) !== labels[row.BetNo]).length,
        };
    }''', {'url': response.url, 'groups': groups, 'labels': {str(betno): names[betno] for _, betno in expected}})
    assert (observed['http'], observed['status'], observed['previousBalls']) == (200, 1, 5)
    native = observed['nativePairs']
    assert len(native) == 92 and {tuple(pair) for pair in native} == expected
    assert not any(observed['racing']['rows'])
    candidate = observed['candidate']
    assert [len(group) for group in candidate['rows']] == [14, 14, 14, 14, 14, 22]
    assert {tuple(pair) for group in candidate['rows'] for pair in group} == expected
    assert candidate['tabs'] != [FIRST_LABEL] and observed['missingCurrentNames'] > 0
    return {'game': game, 'menu_link': query['Link'][0], 'menu_markets': original_markets,
            'menu_odds_rows': 0, 'candidate_odds_rows': len(native),
            'group_sizes': [len(group) for group in candidate['rows']],
            'candidate_matches_archive_pairs': True, 'candidate_current_tabs': candidate['tabs'],
            'missing_current_names': observed['missingCurrentNames'],
            'mismatched_current_names': observed['mismatchedCurrentNames'],
            'reference_named_rows': len(expected)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path, help='New evidence directory')
    args = parser.parse_args()
    groups, names, expected, contract = read_contract()
    report = {'checkout': git('rev-parse', 'HEAD'), 'origin': ORIGIN,
              'scope': 'native read plus formatter diagnostic; no UI route or response override',
              'contract': contract, 'games': []}
    with slot_lease(1), sync_playwright() as playwright:
        args.out.mkdir()
        with playwright.chromium.launch(headless=True, args=['--no-sandbox']) as browser:
            page = browser.new_page(viewport=PC, service_workers='block')
            page.set_default_timeout(8000)
            resources = Resources(page, ORIGIN, 'daxin-frontend')
            try:
                assert login(page, ORIGIN, allow_fallback=False)['authentication_status'] == 'dologin-reached-shell'
                for game in (2102, 2103):
                    report['step_game'] = game
                    report['games'].append(compare(page, resources, args.out, game, groups, names, expected))
            except Exception as exc:
                frame = next(f for f in reversed(traceback.extract_tb(exc.__traceback__)) if f.filename == __file__)
                report['error'] = f'{type(exc).__name__} ({frame.name}:{frame.lineno})'
            report.update(blocked_writes=resources.blocked, page_errors=dict(resources.page_errors))
    report['passed'] = len(report['games']) == 2 and not report['blocked_writes'] and not report['page_errors']
    (args.out / 'result.json').write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f"{len(report['games'])}/2 matched: {args.out} (passed={report['passed']})")
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
