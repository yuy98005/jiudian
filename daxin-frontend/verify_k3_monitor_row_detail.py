#!/usr/bin/env python3
"""RIZ-1327: verify native K3 row-detail reads and their empty state."""
import argparse
import hashlib
import json
import traceback
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

from verify_k3_monitor_first_view_contract import read_contract
from verify_klsf_monitor_first_view import monitor_response
from verify_ssc_monitor_first_view_contract import (
    FIRST_LABEL, ORIGIN, PC, ROOT, Resources, capture_entry, game_frame,
    git, login, path, slot_lease, url_game,
)

ROWS = (1300104, 1302100)
EMPTY_LABEL = '\u6682\u65e0\u6570\u636e'


def check_row(page, frame, panel, out, game, betno):
    row = panel.locator(f'tr[name="betno"][id="{betno}"]')
    with page.expect_response(lambda r: path(r.url) == '/Monitor/GetBetList'
                              and r.request.method == 'GET') as pending:
        row.locator('a.fn-view-detail').click()
    response = pending.value
    params = {key.lower(): values for key, values in parse_qs(urlsplit(response.url).query).items()}
    assert params.get('betno') == [str(betno)]
    assert url_game(response.request.headers.get('referer', '')) == str(game)
    assert params.get('gameid', [str(game)]) == [str(game)]
    payload = response.json()
    assert response.status == 200 and payload['Status'] == 1
    data = payload['Data']
    returned_games = [item['GameId'] for item in data['GameList']]
    assert returned_games == [game]
    count = len(data['BetList'])
    assert data['Condition']['PageSize'] == 20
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
    else:
        expect(rows).to_have_count(1)
        expect(empty_label).to_be_visible()
        expect(empty_label).to_have_attribute('colspan', str(detail.locator('thead th').count()))
        dialog.screenshot(path=out / f'empty-detail-{game}-{betno}.png')
    rendered_count = rows.count()
    empty = empty_label.is_visible()
    dialog.locator('.layui-layer-close').click()
    expect(detail).not_to_be_visible()
    expect(panel.locator('tr[name="betno"]')).to_have_count(52)
    return {'bet_no': betno, 'request_action': params.get('action'),
            'referer_game': game, 'response_games': returned_games, 'http': response.status,
            'status': payload['Status'], 'record_count': data['RecordCount'],
            'response_rows': count, 'rendered_body_rows': rendered_count,
            'empty_message_visible': empty, 'closed_and_returned_to_monitor': True}


def check_game(page, resources, out, game, markets, names):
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
        checked.append(check_row(page, frame, panel, out, game, betno))
    return {'game': game, 'entry': entry['entry'], 'details': checked}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path, help='New evidence directory')
    args = parser.parse_args()
    _, contract = read_contract()
    markets = tuple(int(market) for group in contract['candidate_groups'] for market in group)
    template = 'daxin-frontend/webroot/g/Htmls/Monitor/betdetail.html'
    result = {'checkout': git('rev-parse', 'HEAD'), 'origin': ORIGIN,
              'scope': 'native group1 row-detail requests; no fixture injection or business writes',
              'template_sha256': hashlib.sha256((ROOT / template).read_bytes()).hexdigest(), 'games': []}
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
                    result['games'].append(check_game(page, resources, args.out, game, markets,
                                                      contract['option_labels_by_betno']))
            except Exception as exc:
                frame = next(f for f in reversed(traceback.extract_tb(exc.__traceback__))
                             if f.filename == __file__)
                result['error'] = f'{type(exc).__name__} ({Path(frame.filename).name}:{frame.lineno})'
            result.update(blocked_writes=resources.blocked, page_errors=dict(resources.page_errors))
    result['empty_cases_verified'] = sum(
        detail['response_rows'] == 0 and detail['empty_message_visible']
        for game in result['games'] for detail in game['details']
    )
    result['passed'] = (len(result['games']) == 2 and result['empty_cases_verified'] > 0
                        and not result['blocked_writes'] and not result['page_errors'])
    (args.out / 'result.json').write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f"{len(result['games'])}/2 verified: {args.out} (passed={result['passed']})")
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
