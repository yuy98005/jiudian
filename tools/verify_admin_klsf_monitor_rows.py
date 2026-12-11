#!/usr/bin/env python3
"""RIZ-1327: verify native KLSF rendering or diagnose the old empty table."""
import argparse
import json
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
from urllib.parse import parse_qs, parse_qsl, urlencode, urlsplit

from playwright.sync_api import expect, sync_playwright

from qa_slot_lock import slot_lease
from verify_admin_2001_interactions import game_frame, login
from verify_admin_game_entries import ORIGIN, capture_entry, url_game
from verify_visual_resources_2001 import PC, ROOT, Resources, git, path


ENDPOINT = '/Monitor/GetPageInit'
GAMES = (2202, 2203)
KLSF_MARKETS = (4201, 4002, 4003, 4006)
BALL_TABS = {
    'first-ball': ('first', 4010, '\u7b2c\u4e00\u7403'),
    'second-ball': ('second', 4020, '\u7b2c\u4e8c\u7403'),
    'third-ball': ('third', 4030, '\u7b2c\u4e09\u7403'),
    'fourth-ball': ('fourth', 4040, '\u7b2c\u56db\u7403'),
    'fifth-ball': ('fifth', 4050, '\u7b2c\u4e94\u7403'),
    'sixth-ball': ('sixth', 4060, '\u7b2c\u516d\u7403'),
    'seventh-ball': ('seventh', 4070, '\u7b2c\u4e03\u7403'),
    'eighth-ball': ('eighth', 4080, '\u7b2c\u516b\u7403'),
}
BALL_COUNTS = (20, 2, 2, 2, 2, 4, 3, 2)
OTHER_MARKETS = (4310, 4330, 4350, 4360, 4320, 4340)
OTHER_LABELS = ('\u4efb\u9009\u4e8c', '\u4efb\u9009\u4e09', '\u4efb\u9009\u56db',
                '\u4efb\u9009\u4e94', '\u4efb\u9009\u4e8c\u8fde\u7ec4', '\u9009\u4e09\u524d\u7ec4')
TWO_SIDED_POSITIONS = (1, 3, 5, 7, 2, 4, 6, 8)
TWO_SIDED_MARKETS = tuple(4000 + pos * 10 + kind for pos in TWO_SIDED_POSITIONS
                          for kind in (2, 3, 6, 7)) + (4002, 4003, 4006, 4014, 4024, 4034, 4044)


def check(page, resources, out, evidence):
    game = evidence['game']
    entry = capture_entry(page, resources, out, game, 3)
    assert not entry.get('error')
    assert (entry['runtime']['game'], entry['runtime']['type']) == (game, 3)

    def is_init(url):
        return urlsplit(url).netloc == urlsplit(ORIGIN).netloc and path(url) == ENDPOINT

    def drop_filter(route):
        request = route.request
        params = parse_qs(urlsplit(request.url).query)
        referer_game = url_game(request.headers.get('referer', ''))
        if request.method != 'GET' or referer_game != str(game) or 'MarketTypeIds' not in params:
            return route.fallback()
        original = urlsplit(request.url)
        kept = [(k, v) for k, v in parse_qsl(original.query, keep_blank_values=True) if k != 'MarketTypeIds']
        evidence['request'] = {
            'method': request.method, 'path': ENDPOINT, 'referer_game': game,
            'link': params['Link'][0], 'removed_market_types': json.loads(params['MarketTypeIds'][0]),
        }
        return route.fallback(url=original._replace(query=urlencode(kept)).geturl())

    page.route(is_init, drop_filter, times=1)
    try:
        with page.expect_response(lambda response: is_init(response.url) and response.request.method == 'GET') as pending:
            page.locator('#nav a[name="monitor"]').first.click()
        response = pending.value
        body = response.json()
    finally:
        page.unroute(is_init, drop_filter)

    odds = body['Data']['MainData']['OddsData']
    evidence['response'] = {'http': response.status, 'status': body['Status'], 'odds': len(odds),
                            'market_types': sorted({row['MarketTypeId'] for row in odds})}
    assert evidence['request']['link'] == 'guanyh'
    assert set(map(int, evidence['request']['removed_market_types'])) == {2001, 2002, 2003}
    assert response.status == 200 and body['Status'] == 1
    assert len(odds) == 26 and set(evidence['response']['market_types']) == {4002, 4003, 4006, 4201}
    frame = game_frame(page)
    panel = frame.locator('#monitor')
    expect(panel).to_be_visible()
    tabs = frame.locator('.subnav').first
    expect(tabs.locator('a.item').first).to_be_visible()
    evidence['ui'] = {'odds_rows': panel.locator('tr[name="betno"]').count(),
                      'labels': tabs.locator('a.item').evaluate_all(
                          '(tabs) => tabs.map(tab => tab.firstChild.textContent.trim())')}
    tabs.screenshot(path=str(out / f'tabs-{game}.png'), mask=[tabs.locator('.summoney')])
    evidence['reproduced'] = evidence['ui']['odds_rows'] == 0


def native_check(page, resources, out, evidence, mode):
    game = evidence['game']
    klsf = game in GAMES
    family = 3 if klsf else 1
    entry = capture_entry(page, resources, out, game, family)
    assert not entry.get('error')
    assert (entry['runtime']['game'], entry['runtime']['type']) == (game, family)
    link, markets = ('zhengm', KLSF_MARKETS) if klsf else ('guanyh', (2001, 2002, 2003))
    expected_count = 26 if klsf else 21
    evidence['requests'] = []

    def receive(control, endpoint, expected_link=link, expected_markets=markets,
                count=expected_count):
        with page.expect_response(lambda r: urlsplit(r.url).netloc == urlsplit(ORIGIN).netloc
                                  and path(r.url) == endpoint and r.request.method == 'GET'
                                  and url_game(r.request.headers.get('referer', '')) == str(game)) as pending:
            control.click()
        response = pending.value
        params = parse_qs(urlsplit(response.url).query)
        body = response.json()
        odds = body['Data']['MainData']['OddsData']
        counts = Counter(int(row['MarketTypeId']) for row in odds)
        evidence['requests'].append({
            'path': endpoint, 'method': response.request.method,
            'referer_game': url_game(response.request.headers.get('referer', '')),
            'http': response.status, 'status': body['Status'],
            'link': params.get('Link'), 'markets': json.loads(params['MarketTypeIds'][0]),
            'rows': len(odds), 'rows_per_market': dict(counts),
        })
        assert response.status == 200 and body['Status'] == 1
        assert params['Link'] == [expected_link]
        assert tuple(map(int, json.loads(params['MarketTypeIds'][0]))) == expected_markets
        assert len(odds) == count and set(counts) == set(expected_markets)
        return Counter((int(row['BetNo']), int(row['MarketTypeId'])) for row in odds)

    initial = receive(page.locator('#nav a[name="monitor"]').first, ENDPOINT)
    panel = game_frame(page).locator('#monitor')
    rows = panel.locator('tr[name="betno"]')
    tabs = panel.locator('.subnav')
    label = '\u6b63\u7801' if klsf else '\u51a0\u4e9a\u548c'
    def check_rows(active, expected):
        expect(tabs.locator('a.item.on')).to_contain_text(active)
        expect(rows).to_have_count(sum(expected.values()))
        on_page = Counter(map(tuple, rows.evaluate_all(
            '(rows) => rows.map(row => [Number(row.id), Number(row.getAttribute("marketType"))])')))
        assert on_page == expected

    check_rows(label, initial)
    evidence.update(rendered_rows=rows.count(), active_tab=label, rendered_matches_response=True)
    other_tab = tabs.locator('a.item[href$="?link=other"]')
    if mode == 'cross-family':
        expect(other_tab).to_have_count(1 if klsf else 0)
        expect(tabs.locator('a.item[href$="?link=eighth"]')).to_have_count(1 if klsf else 0)
        evidence['tab_labels'] = tabs.locator('a.item').evaluate_all(
            '(tabs) => tabs.map(tab => tab.firstChild.textContent.trim())')
    if klsf:
        expect(rows.locator('td.t')).to_have_text([str(i) for i in range(1, 21)] + [
            '\u603b\u6570\u5927', '\u603b\u6570\u5c0f', '\u603b\u6570\u5355',
            '\u603b\u6570\u53cc', '\u603b\u6570\u5c3e\u5927', '\u603b\u6570\u5c3e\u5c0f'])
        evidence['two_sided_visible'] = tabs.locator('a.item[href*="liangm"]').is_visible()
        if mode == 'two-sided':
            two_label = '\u4e24\u9762\u76d8'
            selected = receive(tabs.locator('a.item[href*="liangm"]'), ENDPOINT,
                               'liangm', TWO_SIDED_MARKETS, 78)
            check_rows(two_label, selected)
            groups = rows.evaluate_all('''rows => [...new Set(rows.map(row => row.parentElement))]
                .map(body => [body.previousElementSibling.rows[0].textContent.trim(),
                              body.querySelectorAll('tr[name="betno"]').length])''')
            assert groups == [[f'\u7b2c{n}\u7403', 8] for n in '\u4e00\u4e09\u4e94\u4e03\u4e8c\u56db\u516d\u516b'] + [
                ['\u603b\u6570', 14]]
            evidence['two_sided'] = {'rendered_rows': rows.count(), 'groups': groups,
                                     'rendered_matches_response': True}
            tabs.screenshot(path=str(out / f'two-sided-tabs-{game}.png'), mask=[tabs.locator('.summoney')])
            returned = receive(tabs.get_by_role('link', name=label), ENDPOINT)
            assert returned == initial
            check_rows(label, returned)
            evidence['return_to_first'] = {'rendered_rows': rows.count(), 'same_rows_as_initial': True}
        elif mode in BALL_TABS:
            ball_link, base_market, ball_label = BALL_TABS[mode]
            kinds = (1, 2, 3, 6, 7, 8, 9)
            if base_market < 4050:  # Dragon/tiger is available only on the first four balls.
                kinds += (4,)
            ball_markets = tuple(base_market + kind for kind in kinds)
            expected_count = sum(BALL_COUNTS[:len(kinds)])
            expected = Counter((market * 100 + option, market)
                               for market, count in zip(ball_markets, BALL_COUNTS)
                               for option in range(1, count + 1))
            labels = [str(i) for i in range(1, 21)] + list(
                '\u5927 \u5c0f \u5355 \u53cc \u5c3e\u5927 \u5c3e\u5c0f '
                '\u5408\u5355 \u5408\u53cc \u4e1c \u5357 \u897f \u5317 '
                '\u4e2d \u53d1 \u767d \u9f99 \u864e'.split())
            labels = labels[:expected_count]
            for control, endpoint in (
                (tabs.get_by_role('link', name=ball_label), ENDPOINT),
                (panel.locator('.fn-refresh'), '/Monitor/GetPageRefresh'),
            ):
                observed = receive(control, endpoint, ball_link, ball_markets, expected_count)
                assert observed == expected
                check_rows(ball_label, observed)
                expect(rows.locator('td.t')).to_have_text(labels)
            evidence[mode.replace('-', '_')] = {
                'active_tab': ball_label, 'rendered_rows': rows.count(), 'labels': labels,
                'rendered_matches_response': True, 'refresh_matches_initial': True,
            }
        elif mode == 'other-tab':
            other_label = '\u5176\u4ed6'
            expected = Counter((market * 100, market) for market in OTHER_MARKETS)
            for control, endpoint in (
                (other_tab, ENDPOINT),
                (panel.locator('.fn-refresh'), '/Monitor/GetPageRefresh'),
            ):
                observed = receive(control, endpoint, 'other', OTHER_MARKETS, len(expected))
                assert observed == expected
                check_rows(other_label, observed)
                expect(rows.locator('td.t')).to_have_text(list(OTHER_LABELS))
            evidence['other_tab'] = {
                'active_tab': other_label, 'rendered_rows': rows.count(), 'labels': OTHER_LABELS,
                'rendered_matches_response': True, 'refresh_matches_initial': True,
            }
        else:
            refreshed = receive(panel.locator('.fn-refresh'), '/Monitor/GetPageRefresh')
            assert refreshed == initial
            check_rows(label, refreshed)
            evidence['refresh_matches_initial'] = True
    tabs.screenshot(path=str(out / f'tabs-{game}.png'), mask=[tabs.locator('.summoney')])
    evidence['passed'] = True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group()
    options.add_argument('--native', dest='mode', action='store_const', const='retest',
                         help='acceptance without altering requests')
    options.add_argument('--two-sided', dest='mode', action='store_const', const='two-sided',
                         help='verify two-sided tab and return')
    options.add_argument('--other-tab', dest='mode', action='store_const', const='other-tab',
                         help='verify other tab and refresh')
    options.add_argument('--cross-family', dest='mode', action='store_const', const='cross-family',
                         help='switch from KLSF other to racing and back in the same session')
    for ball in BALL_TABS:
        options.add_argument(f'--{ball}', dest='mode', action='store_const', const=ball,
                             help=f'verify {ball} tab and refresh')
    parser.set_defaults(mode='render')
    args = parser.parse_args()
    mode = args.mode
    native = mode != 'render'
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    out = ROOT / 'capture-evidence/local-verification' / f'riz-1327-klsf-native-{mode}-{stamp}'
    source = 'isolated group1; native requests' if native else 'isolated group1; request-only control'
    result = {'checkout': git('rev-parse', 'HEAD'), 'source': source,
              'games': []}
    steps = [(game, mode) for game in ((*GAMES, 2001) if mode == 'retest' else GAMES)]
    if mode == 'cross-family':
        steps = [step for game in GAMES for step in (
            (game, 'other-tab'), (2001, mode), (game, mode))]
    with slot_lease(1), sync_playwright() as p:
        out.mkdir()
        with p.chromium.launch(headless=True, args=['--no-sandbox']) as browser:
            page = browser.new_page(viewport=PC, service_workers='block')
            page.set_default_timeout(8000)
            resources = Resources(page, ORIGIN, 'daxin-frontend')
            if native:
                hashes = result['loaded_script_sha256'] = []

                def record_script(response):
                    if path(response.url) == '/g/Scripts/Monitor/klsf-first-view.js' and response.ok:
                        hashes.append(sha256(response.body()).hexdigest())

                page.on('response', record_script)
            try:
                result['authentication'] = login(page, ORIGIN, allow_fallback=False)['authentication_status']
                assert result['authentication'] == 'dologin-reached-shell'
                for index, (game, check_mode) in enumerate(steps, start=1):
                    evidence = {'game': game}
                    result['games'].append(evidence)
                    step_out = out
                    if mode == 'cross-family':
                        step_out = out / f'{index}-{game}'
                        step_out.mkdir()
                        evidence['step'] = step_out.name
                    if native:
                        native_check(page, resources, step_out, evidence, check_mode)
                    else:
                        check(page, resources, out, evidence)
            except Exception as exc:
                result['error'] = type(exc).__name__
            result.update(blocked_writes=resources.blocked, page_errors=dict(resources.page_errors))
    verdict = 'passed' if native else 'reproduced'
    result['passed'] = (len(result['games']) == len(steps)
                        and all(row.get(verdict) for row in result['games'])
                        and not result['blocked_writes'] and not result['page_errors'])
    (out / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(out)
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
