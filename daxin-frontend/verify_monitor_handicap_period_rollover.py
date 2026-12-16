#!/usr/bin/env python3
"""RIZ-1327: verify the real contract when monitor refresh observes a new period.

Real admin/agent assets replay the page param on `GetPageInit` (no `handicapId`,
`statMoney` from the route param), so a period rollover re-initializes to A盘/实货.
`GetPageRefresh` still serializes the current form selection.
"""
import argparse
import json
import traceback
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

from verify_klsf_monitor_first_view import TWO_SIDED_MARKETS, TWO_SIDED_TAB
from verify_monitor_handicap_filter import CASES
from verify_nine_game_monitor_first_views import load_contracts
from verify_ssc_monitor_first_view_contract import (
    ORIGIN, PC, Resources, capture_entry, game_frame, git, login, path, slot_lease, url_game,
)

INIT = '/Monitor/GetPageInit'
REFRESH = '/Monitor/GetPageRefresh'


def wait_for_read(page, endpoint):
    return page.expect_response(lambda r: path(r.url) == endpoint and r.request.method == 'GET')


def request_context(request, game, link, markets):
    query = {key.lower(): values for key, values in parse_qs(urlsplit(request.url).query).items()}
    referer_game = url_game(request.headers.get('referer', ''))
    assert referer_game == str(game) and query.get('gameid', [str(game)]) == [str(game)]
    assert query['link'] == [link] and list(map(int, json.loads(query['markettypeids'][0]))) == markets
    return {'endpoint': path(request.url), 'handicap_id': query.get('handicapid', []),
            'stat_money': query.get('statmoney', []),
            'referer_game': int(referer_game), 'link': link, 'markets': markets}


def read_payload(response, count):
    payload = response.json()
    assert response.status == 200 and payload['Status'] == 1
    assert len(payload['Data']['MainData']['OddsData']) == count
    return payload


def verify_game(page, resources, out, game, family, contract, virtual=False):
    entry = capture_entry(page, resources, out, game, family)
    assert not entry.get('error') and (entry['runtime']['game'], entry['runtime']['type']) == (game, family)
    frame = game_frame(page)
    panel = frame.locator('#monitor')
    selector = panel.locator('select[name="handicapId"]')
    stat_money = panel.locator('select[name="statMoney"]')
    period_label = panel.locator('#PeriodId')
    link, tab, markets, count, _, _ = contract
    with wait_for_read(page, INIT) as initial:
        page.locator('#nav a[name="monitor"]').first.click()
    if family == 3:
        link, tab, markets, count = 'liangm', TWO_SIDED_TAB, list(TWO_SIDED_MARKETS), 78
        with wait_for_read(page, INIT) as initial:
            panel.locator('.subnav').get_by_role('link', name=tab).click()
    init_payload = read_payload(initial.value, count)
    expect(selector).to_have_value('1')
    panel.locator('#sel_timespan').select_option('50')
    with wait_for_read(page, REFRESH) as native:
        selector.select_option('2')
    if virtual:
        assert request_context(native.value.request, game, link, markets)['handicap_id'] == ['2']
        expect(stat_money).to_have_value('1')
        with wait_for_read(page, REFRESH) as native:
            stat_money.select_option('0')
    before = request_context(native.value.request, game, link, markets)
    assert before['handicap_id'] == ['2']
    if virtual:
        assert before['stat_money'] == ['0']
        expect(stat_money).to_have_value('0')
        stat_money.screenshot(path=out / f'before-rollover-stat-money-{game}.png')
    refresh_payload = read_payload(native.value, count)
    period = int(refresh_payload['Data']['MainData']['CurrentPeriod']['PeriodNo'])
    next_period = period + 1
    expect(period_label).to_have_text(str(period))
    expect(selector).to_have_value('2')
    selector.screenshot(path=out / f'before-rollover-{game}.png')
    old_period_node = period_label.element_handle()

    # Replay the same next period on refresh and re-init so the live sim clock cannot race the browser.
    for payload in (refresh_payload, init_payload):
        main = payload['Data']['MainData']
        main['CurrentPeriod'].update(PeriodNo=next_period, PeriodStatus=1, IsOpened=True, IsClosed=False)
        main['CurrentPeriodNo'] = payload['Data']['CurrentPeriodNo'] = next_period
        main['LastDrawPeriodNo'] = refresh_payload['Data']['MainData']['LastDrawPeriodNo']

    def matches(url):
        return urlsplit(url).netloc == urlsplit(ORIGIN).netloc and path(url) in (INIT, REFRESH)

    def replay(route):
        if route.request.method != 'GET':
            return route.fallback()
        payload = init_payload if path(route.request.url) == INIT else refresh_payload
        route.fulfill(json=payload)

    refresh = panel.locator('.fn-refresh')
    page.route(matches, replay)
    try:
        with wait_for_read(page, INIT) as reinit, wait_for_read(page, REFRESH) as rollover:
            refresh.click()
        frame.wait_for_function('(node) => !node.isConnected', arg=old_period_node)
        expect(period_label).to_have_text(str(next_period))
        expect(panel.locator('.subnav a.on')).to_contain_text(tab)
        expect(panel.locator('tr[name="betno"]')).to_have_count(count)
        rollover_req = request_context(rollover.value.request, game, link, markets)
        init_req = request_context(reinit.value.request, game, link, markets)
        assert rollover_req['handicap_id'] == ['2']
        if virtual:
            assert rollover_req['stat_money'] == ['0']
        # Real contract: re-init replays the page param only, so it must not carry
        # the current handicap selection and keeps the route's statMoney (实货 1).
        assert init_req['handicap_id'] == []
        assert init_req['stat_money'] == ['1']
        selected = selector.input_value()
        stat_selected = stat_money.input_value()
        assert selected == '1'
        selector.screenshot(path=out / f'after-rollover-{game}.png')
        if virtual:
            stat_money.screenshot(path=out / f'after-rollover-stat-money-{game}.png')
        with wait_for_read(page, REFRESH) as after:
            refresh.click()
        after_req = request_context(after.value.request, game, link, markets)
        assert after_req['handicap_id'] == [selected]
    finally:
        page.unroute(matches, replay)
    result = {'game': game, 'tab': tab, 'odds_rows': count, 'period_before': period,
              'period_after': next_period, 'before': before, 'rollover': rollover_req, 'reinit': init_req,
              'selected_after': selected, 'after': after_req,
              'reinit_resets_to_a': selected == '1' and init_req['handicap_id'] == [],
              'reinit_stat_money': init_req['stat_money']}
    if virtual:
        result['stat_money_selected_after'] = stat_selected
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path, help='New evidence directory')
    parser.add_argument('--virtual', action='store_true',
                        help='Also exercise the virtual-goods refresh selection before rollover')
    args = parser.parse_args()
    contracts = load_contracts()
    result = {'checkout': git('rev-parse', 'HEAD'), 'origin': ORIGIN, 'games': [], 'virtual': args.virtual,
              'scope': 'native group1 setup; browser-only GET response replay for the next period'}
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
                    result['games'].append(verify_game(page, resources, args.out, game, family,
                                                      contracts[family], virtual=args.virtual))
            except Exception as exc:
                frame = next(f for f in reversed(traceback.extract_tb(exc.__traceback__)) if f.filename == __file__)
                result['error'] = f'{type(exc).__name__} ({frame.name}:{frame.lineno})'
            result.update(blocked_writes=resources.blocked, page_errors=dict(resources.page_errors))
    result['completed'] = (len(result['games']) == len(CASES)
                           and not result['blocked_writes'] and not result['page_errors'])
    result['passed'] = result['completed'] and all(
        game['reinit_resets_to_a'] and game['reinit_stat_money'] == ['1'] for game in result['games'])
    (args.out / 'result.json').write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f"{len(result['games'])}/{len(CASES)} observed: {args.out} "
          f"(completed={result['completed']}, passed={result['passed']})")
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
