#!/usr/bin/env python3
"""RIZ-1327: verify monitor row-detail reads and rendering."""
import argparse
import hashlib
import json
import traceback
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

from verify_k3_monitor_first_view_contract import read_contract
from verify_klsf_monitor_first_view import TWO_SIDED_MARKETS, TWO_SIDED_TAB, monitor_response
from verify_nine_game_monitor_first_views import load_contracts
from verify_ssc_monitor_first_view_contract import (
    FIRST_LABEL, ORIGIN, PC, ROOT, Resources, capture_entry, game_frame,
    git, login, path, slot_lease, url_game,
)

ROWS = (1300104, 1302100)
GAMES = (2300, 2301)
CROSS_FAMILY = ((2102, 2), (2202, 3), (2001, 1))
EMPTY_LABEL = '\u6682\u65e0\u6570\u636e'


def install_nonempty_replay(page):
    served = []

    def reply(route):
        request = route.request
        url = urlsplit(request.url)
        query = {key.lower(): values for key, values in parse_qs(url.query).items()}
        game = url_game(request.headers.get('referer', ''))
        if (request.method != 'GET' or f'{url.scheme}://{url.netloc}' != ORIGIN
                or game not in map(str, GAMES)
                or query.get('gameid', [game]) != [game]
                or query.get('action') != ['monitor.detail']
                or query.get('betno') != [str(ROWS[0])]):
            return route.fallback()
        rows = [
            {'BetId': 900000 + int(game) * 10 + index, 'HandicapName': 'A',
             'BetNoFullName': 'QA \u70b9\u6570 4\u70b9', 'BetTime': '2026-01-01 12:00:00',
             'MemberAccount': f'replay-{game}-{index}', 'BetMoney': amount, 'Odds': 7.5,
             'ReturnWaterRate': 0.5, 'HoldMoney': amount, 'SellStatus': '-',
             'BetStatus': 'QA replay'}
            for index, amount in enumerate((12, 25), 1)
        ]
        total = sum(row['BetMoney'] for row in rows)
        served.append({'game': int(game), 'bet_no': ROWS[0], 'rows': len(rows)})
        route.fulfill(json={'Status': 1, 'Data': {
            'BetList': rows, 'GameList': [{'GameId': int(game)}], 'Details': [],
            'CurrentMemberLevel': 2, 'RecordCount': len(rows), 'PageCount': 1,
            'TotalBetMoney': total, 'TotalHoldMoney': total,
            'Condition': {'PageIndex': 1, 'PageSize': 20, 'RecordCount': len(rows), 'PageCount': 1},
        }})

    page.route(lambda url: path(url) == '/Monitor/GetBetList', reply)
    return served


def check_row(page, frame, panel, out, game, betno, replay=False, row_count=52):
    row = panel.locator(f'tr[name="betno"][id="{betno}"]')
    with page.expect_response(lambda r: path(r.url) == '/Monitor/GetBetList'
                              and r.request.method == 'GET') as pending:
        row.locator('a.fn-view-detail').click()
    response = pending.value
    params = {key.lower(): values for key, values in parse_qs(urlsplit(response.url).query).items()}
    assert params.get('betno') == [str(betno)]
    assert params.get('action') == ['monitor.detail']
    assert url_game(response.request.headers.get('referer', '')) == str(game)
    assert params.get('gameid', [str(game)]) == [str(game)]
    payload = response.json()
    assert response.status == 200 and payload['Status'] == 1
    data = payload['Data']
    returned_games = [item['GameId'] for item in data['GameList']]
    assert returned_games == [game]
    count = len(data['BetList'])
    assert data['Condition']['PageSize'] == 20
    replayed = replay and betno == ROWS[0]
    if replay:
        assert count == (2 if replayed else 0)
    if not count:
        assert data['RecordCount'] == data['Condition']['RecordCount'] == 0

    detail = frame.locator('#betdetail')
    dialog = frame.locator('.layui-layer').filter(has=detail)
    expect(dialog.locator('.layui-layer-title')).to_have_text('\u6ce8\u5355\u5217\u8868')
    expect(detail.locator('#bd_betdetail table')).to_be_visible()
    rows = detail.locator('tbody tr')
    empty_label = rows.get_by_text(EMPTY_LABEL, exact=False)
    if count:
        expect(rows).to_have_count(count)
        expect(empty_label).to_have_count(0)
        if replayed:
            for column, key in ((1, 'BetId'), (3, 'BetNoFullName'), (5, 'MemberAccount'), (6, 'BetMoney')):
                expect(rows.locator(f'td:nth-child({column})')).to_have_text(
                    [str(item[key]) for item in data['BetList']])
            expect(detail.locator('tfoot td').nth(1)).to_have_text(str(data['TotalBetMoney']))
            dialog.screenshot(path=out / f'replay-detail-{game}-{betno}.png')
    else:
        expect(rows).to_have_count(1)
        expect(empty_label).to_be_visible()
        expect(empty_label).to_have_attribute('colspan', str(detail.locator('thead th').count()))
        dialog.screenshot(path=out / f'empty-detail-{game}-{betno}.png')
    rendered_count = rows.count()
    empty = empty_label.is_visible()
    dialog.locator('.layui-layer-close').click()
    expect(detail).not_to_be_visible()
    expect(panel.locator('tr[name="betno"]')).to_have_count(row_count)
    expect(row.locator('a.fn-view-detail')).to_be_visible()
    return {'bet_no': betno, 'request_action': params.get('action'),
            'referer_game': game, 'response_games': returned_games, 'http': response.status,
            'status': payload['Status'], 'record_count': data['RecordCount'],
            'response_rows': count, 'rendered_body_rows': rendered_count,
            'empty_message_visible': empty, 'closed_and_returned_to_monitor': True,
            'source': 'synthetic replay' if replayed else 'native sim'}


def check_game(page, resources, out, game, markets, names, replay=False):
    entry = capture_entry(page, resources, out, game, 4)
    assert not entry.get('error') and (entry['runtime']['game'], entry['runtime']['type']) == (game, 4)
    odds = monitor_response(page, 'GetPageInit', page.locator('#nav a[name="monitor"]').first,
                            game, 'zhengh', markets)
    assert len(odds) == 52
    frame = game_frame(page)
    panel = frame.locator('#monitor')
    expect(panel.locator('.subnav a.on')).to_contain_text(FIRST_LABEL)
    checked = []
    for betno in ROWS:
        expect(panel.locator(f'tr[name="betno"][id="{betno}"] td.t')).to_have_text(names[str(betno)])
        checked.append(check_row(page, frame, panel, out, game, betno, replay))
    return {'game': game, 'entry': entry['entry'], 'details': checked}


def check_family(page, resources, out, game, family, contract):
    entry = capture_entry(page, resources, out, game, family)
    assert not entry.get('error') and (entry['runtime']['game'], entry['runtime']['type']) == (game, family)
    frame = game_frame(page)
    panel = frame.locator('#monitor')
    tabs = panel.locator('.subnav')
    link, tab, markets, count, _, _ = contract
    odds = monitor_response(page, 'GetPageInit', page.locator('#nav a[name="monitor"]').first,
                            game, link, tuple(markets))
    if family == 3:
        tab, markets, count = TWO_SIDED_TAB, TWO_SIDED_MARKETS, 78
        odds = monitor_response(page, 'GetPageInit', tabs.get_by_role('link', name=tab),
                                game, 'liangm', markets)
    assert len(odds) == count
    expect(tabs.locator('a.on')).to_contain_text(tab)
    checked = []
    for market in (markets[0], markets[-1]):
        betno = next(item['BetNo'] for item in odds if item['MarketTypeId'] == market)
        detail = check_row(page, frame, panel, out, game, betno, row_count=count)
        expect(tabs.locator('a.on')).to_contain_text(tab)
        detail['market_type_id'] = market
        checked.append(detail)
    return {'game': game, 'entry': entry['entry'], 'tab': tab, 'odds_rows': count, 'details': checked}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path, help='New evidence directory')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--replay-nonempty', action='store_true',
                      help='Replay two synthetic rows for the first K3 option, then verify a native empty read')
    mode.add_argument('--cross-family', action='store_true',
                      help='Verify native details for racing, SSC and KLSF instead of K3')
    args = parser.parse_args()
    _, contract = read_contract()
    markets = tuple(int(market) for group in contract['candidate_groups'] for market in group)
    template = 'daxin-frontend/webroot/g/Htmls/Monitor/betdetail.html'
    scope = ('group1 row-detail replay followed by native empty read' if args.replay_nonempty
             else 'native group1 row-detail requests; no fixture injection')
    result = {'checkout': git('rev-parse', 'HEAD'), 'origin': ORIGIN, 'scope': scope,
              'template_sha256': hashlib.sha256((ROOT / template).read_bytes()).hexdigest(), 'games': []}
    cases = CROSS_FAMILY if args.cross_family else tuple((game, 4) for game in GAMES)
    contracts = load_contracts() if args.cross_family else {}
    served = []
    with slot_lease(1), sync_playwright() as playwright:
        args.out.mkdir()
        with playwright.chromium.launch(headless=True, args=['--no-sandbox']) as browser:
            page = browser.new_page(viewport=PC, service_workers='block')
            page.set_default_timeout(8000)
            resources = Resources(page, ORIGIN, 'daxin-frontend')
            try:
                assert login(page, ORIGIN, allow_fallback=False)['authentication_status'] == 'dologin-reached-shell'
                if args.replay_nonempty:
                    served = install_nonempty_replay(page)
                for game, family in cases:
                    result['step_game'] = game
                    if args.cross_family:
                        checked = check_family(page, resources, args.out, game, family, contracts[family])
                    else:
                        checked = check_game(page, resources, args.out, game, markets,
                                             contract['option_labels_by_betno'], args.replay_nonempty)
                    result['games'].append(checked)
            except Exception as exc:
                frame = next(f for f in reversed(traceback.extract_tb(exc.__traceback__))
                             if f.filename == __file__)
                result['error'] = f'{type(exc).__name__} ({Path(frame.filename).name}:{frame.lineno})'
            result.update(blocked_writes=resources.blocked, page_errors=dict(resources.page_errors))
    result['empty_cases_verified'] = sum(
        detail['response_rows'] == 0 and detail['empty_message_visible']
        for game in result['games'] for detail in game['details']
    )
    if args.replay_nonempty:
        result['replayed_requests'] = served
    expected_replays = [{'game': game, 'bet_no': ROWS[0], 'rows': 2}
                        for game in GAMES] if args.replay_nonempty else []
    result['passed'] = (len(result['games']) == len(cases) and result['empty_cases_verified'] > 0
                        and served == expected_replays
                        and not result['blocked_writes'] and not result['page_errors'])
    (args.out / 'result.json').write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f"{len(result['games'])}/{len(cases)} verified: {args.out} (passed={result['passed']})")
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
