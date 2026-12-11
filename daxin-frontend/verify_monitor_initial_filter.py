#!/usr/bin/env python3
"""RIZ-1327: isolate the effect of the racing filter on monitor init."""
import argparse
import json
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from qa_slot_lock import slot_lease
from verify_admin_2001_interactions import game_frame, login
from verify_admin_game_entries import ORIGIN, capture_entry, url_game
from verify_visual_resources_2001 import PC, Resources, git, path


def summarize(body, http):
    data = body['Data']
    odds = data['MainData']['OddsData']
    return {'http': http, 'status': body['Status'], 'odds_rows': len(odds),
            'market_types': sorted({row['MarketTypeId'] for row in odds}),
            'previous_balls': len(data['PrevPeriod']['DrawNumber'])}


def compare(game, family, page, resources, out):
    entry = capture_entry(page, resources, out, game, family)
    assert not entry.get('error')
    assert (entry['runtime']['game'], entry['runtime']['type']) == (game, family)
    with page.expect_response(lambda r: path(r.url) == '/Monitor/GetPageInit'
                              and r.request.method == 'GET') as captured:
        page.locator('#nav a[name="monitor"]').first.click()
    response = captured.value
    query = parse_qs(urlsplit(response.url).query)
    assert query['Link'] == ['guanyh']
    filter_ids = json.loads(query['MarketTypeIds'][0])
    assert filter_ids == [2001, 2002, 2003] or filter_ids == ['2001', '2002', '2003']
    assert url_game(response.request.headers.get('referer', '')) == str(game)
    original = summarize(response.json(), response.status)

    # Replay the read from the same document, changing only the market filter.
    control = game_frame(page).evaluate('''async url => {
        const request = new URL(url);
        request.searchParams.delete('MarketTypeIds');
        const response = await fetch(request, {cache: 'no-store', redirect: 'error'});
        return {body: await response.json(), http: response.status};
    }''', response.url)
    comparison = summarize(control['body'], control['http'])
    assert original['http'] == comparison['http'] == 200
    assert original['status'] == comparison['status'] == 1
    assert original['previous_balls'] == comparison['previous_balls'] == {1: 10, 2: 5, 3: 8, 4: 3}[family]
    if family == 1:
        assert original['odds_rows'] > 0
    else:
        assert original['odds_rows'] == 0 and comparison['odds_rows'] > 0
    return {'game': game, 'family': family, 'link': query['Link'][0], 'request_market_types': filter_ids,
            'entry': entry['entry'], 'menu_click': original, 'without_market_type_ids': comparison}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path, help='New evidence directory')
    parser.add_argument('--siblings', action='store_true', help='check the other non-racing variants')
    args = parser.parse_args()
    cases = ((2103, 2), (2203, 3), (2301, 4)) if args.siblings else (
        (2102, 2), (2202, 3), (2300, 4), (2001, 1))
    report = {'checkout': git('rev-parse', 'HEAD'), 'origin': ORIGIN,
              'scope': 'native read-only A/B; not a rendering fix', 'games': []}
    with slot_lease(1), sync_playwright() as playwright:
        args.out.mkdir()
        with playwright.chromium.launch(headless=True, args=['--no-sandbox']) as browser:
            page = browser.new_page(viewport=PC, service_workers='block')
            page.set_default_timeout(8000)
            resources = Resources(page, ORIGIN, 'daxin-frontend')
            try:
                login_state = login(page, ORIGIN, allow_fallback=False)
                assert login_state['authentication_status'] == 'dologin-reached-shell'
                for game, family in cases:
                    report['games'].append(compare(game, family, page, resources, args.out))
            except Exception as exc:
                report['error'] = type(exc).__name__
            report.update(blocked_writes=resources.blocked, page_errors=dict(resources.page_errors))
    report['passed'] = (len(report['games']) == len(cases)
                        and not report['blocked_writes'] and not report['page_errors'])
    (args.out / 'result.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(f"{len(report['games'])}/{len(cases)} matched: {args.out} (passed={report['passed']})")
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
