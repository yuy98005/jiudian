#!/usr/bin/env python3
"""RIZ-1327: check whether the archived SSC zongh route is a supported tab."""
import argparse
import hashlib
import json
import re
import traceback
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

from verify_ssc_monitor_first_view_contract import (
    ASSET, FIRST_LABEL, FIXTURE, ORIGIN, PC, ROOT, Resources, capture_entry,
    game_frame, git, login, path, read_contract, slot_lease, url_game,
)

TEMPLATE = 'daxin-agent/webroot/game-assets/type2/Htmls/Monitor/zongh.html'


def archived_contract():
    source = (ROOT / ASSET).read_text(encoding='utf-8-sig')
    groups = json.loads(re.search(r',zongh:(\[\[.*?\]\])\},G\.betnoMapping', source)[1])
    markets = {int(market) for group in groups for market in group}
    dictionary = re.search(r',monitor:\{(.*?)\},tiaoPeiPre:', source)[1]
    tabs = re.findall(r'name:"([^"]+)",link:"[^"]+",module:"([^"]+)"', dictionary)
    assert 'zongh:["/Htmls/Monitor/zongh.html","/Monitor/GetPageInit"' in source
    assert tabs == [(FIRST_LABEL, 'zhengh')]
    template = (ROOT / TEMPLATE).read_bytes()
    fixture = json.loads((ROOT / FIXTURE).read_text())['Data']['MainData']
    _, names, _, _ = read_contract()
    return {'groups': groups, 'archived_tabs': tabs, 'template': TEMPLATE,
            'template_is_404_document': b'<title>404 Not Found</title>' in template,
            'archive_summary_slots': len(fixture['SumMoney']),
            'archive_candidate_rows': sum(row['MarketTypeId'] in markets for row in fixture['OddsData']),
            'reference_candidate_named_options': sum(betno // 100 in markets for betno in names),
            'sha256': {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                       for name in (ASSET, FIXTURE, TEMPLATE)}}


def probe(page, resources, out, game, groups):
    entry = capture_entry(page, resources, out, game, 2)
    assert not entry.get('error') and (entry['runtime']['game'], entry['runtime']['type']) == (game, 2)
    with page.expect_response(lambda r: path(r.url) == '/Monitor/GetPageInit'
                              and r.request.method == 'GET'
                              and parse_qs(urlsplit(r.url).query).get('Link') == ['zhengh']) as pending:
        page.locator('#nav a[name="monitor"]').first.click()
    baseline = pending.value
    assert baseline.status == 200 and baseline.json()['Status'] == 1
    assert url_game(baseline.request.headers.get('referer', '')) == str(game)
    frame = game_frame(page)
    tabs = frame.locator('#monitor .subnav a.item')
    expect(tabs).to_have_count(1)
    expect(tabs).to_contain_text(FIRST_LABEL)
    expect(frame.locator('#monitor tr[name="betno"]')).to_have_count(92)

    queries = {}
    for endpoint in ('GetPageInit', 'GetPageRefresh'):
        request_path = '/Monitor/' + endpoint
        with page.expect_response(lambda r: path(r.url) == request_path
                                  and parse_qs(urlsplit(r.url).query).get('Link') == ['zongh']) as pending:
            response = frame.evaluate('''async ({url, endpoint, groups}) => {
                const probe = new URL(url);
                if (probe.origin !== location.origin) throw Error("Unexpected origin");
                probe.pathname = "/Monitor/" + endpoint;
                probe.searchParams.set("Link", "zongh");
                probe.searchParams.set("MarketTypeIds", JSON.stringify(groups.flat()));
                const response = await fetch(probe, {cache: "no-store", redirect: "error"});
                const {Status, Data} = await response.json();
                const main = Data?.MainData;
                return {http: response.status, status: Status, summary_slots: main?.SumMoney?.length,
                        markets: main?.OddsData?.map(row => row.MarketTypeId)};
            }''', {'url': baseline.url, 'endpoint': endpoint, 'groups': groups})
        assert pending.value.request.method == 'GET'
        assert url_game(pending.value.request.headers.get('referer', '')) == str(game)
        assert response['http'] == 200 and response['status'] == 1
        assert response['markets'] is not None
        markets = response.pop('markets')
        assert set(markets) <= {int(market) for group in groups for market in group}
        queries[endpoint] = dict(response, odds_rows=len(markets), returned_markets=sorted(set(markets)))
    expect(frame.locator('#monitor tr[name="betno"]')).to_have_count(92)
    return {'game': game, 'visible_tabs': [FIRST_LABEL], 'visible_odds_rows': 92, 'candidate': queries}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path, help='New evidence directory')
    args = parser.parse_args()
    archive = archived_contract()
    result = {'checkout': git('rev-parse', 'HEAD'), 'origin': ORIGIN, 'archive': archive,
              'scope': 'asset comparison and same-iframe read probes; no UI or response override',
              'games': []}
    with slot_lease(1), sync_playwright() as playwright:
        args.out.mkdir()
        with playwright.chromium.launch(headless=True, args=['--no-sandbox']) as browser:
            page = browser.new_page(viewport=PC, service_workers='block')
            page.set_default_timeout(8000)
            resources = Resources(page, ORIGIN, 'daxin-frontend')
            try:
                assert login(page, ORIGIN, allow_fallback=False)['authentication_status'] == 'dologin-reached-shell'
                for game in (2102, 2103):
                    result['step_game'] = game
                    result['games'].append(probe(page, resources, args.out, game, archive['groups']))
            except Exception as exc:
                frame = traceback.extract_tb(exc.__traceback__)[-1]
                result['error'] = f'{type(exc).__name__} ({Path(frame.filename).name}:{frame.lineno})'
            result.update(blocked_writes=resources.blocked, page_errors=dict(resources.page_errors))
    result['passed'] = len(result['games']) == 2 and not result['blocked_writes'] and not result['page_errors']
    (args.out / 'result.json').write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f"{len(result['games'])}/2 diagnosed: {args.out} (passed={result['passed']})")
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
