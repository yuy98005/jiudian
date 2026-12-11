#!/usr/bin/env python3
"""RIZ-1327: test KLSF monitor rendering with an unmodified native odds response."""
import json
from datetime import datetime, timezone
from urllib.parse import parse_qs, parse_qsl, urlencode, urlsplit

from playwright.sync_api import expect, sync_playwright

from qa_slot_lock import slot_lease
from verify_admin_2001_interactions import game_frame, login
from verify_admin_game_entries import ORIGIN, capture_entry, url_game
from verify_visual_resources_2001 import PC, ROOT, Resources, git, path


ENDPOINT = '/Monitor/GetPageInit'
GAMES = (2202, 2203)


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


def main():
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    out = ROOT / 'capture-evidence/local-verification' / f'riz-1327-klsf-native-render-{stamp}'
    result = {'checkout': git('rev-parse', 'HEAD'), 'source': 'isolated group1; request-only control',
              'games': []}
    with slot_lease(1), sync_playwright() as p:
        out.mkdir()
        with p.chromium.launch(headless=True, args=['--no-sandbox']) as browser:
            page = browser.new_page(viewport=PC, service_workers='block')
            page.set_default_timeout(8000)
            resources = Resources(page, ORIGIN, 'daxin-frontend')
            try:
                result['authentication'] = login(page, ORIGIN, allow_fallback=False)['authentication_status']
                assert result['authentication'] == 'dologin-reached-shell'
                for game in GAMES:
                    evidence = {'game': game}
                    result['games'].append(evidence)
                    check(page, resources, out, evidence)
            except Exception as exc:
                result['error'] = type(exc).__name__
            result.update(blocked_writes=resources.blocked, page_errors=dict(resources.page_errors))
    result['passed'] = (len(result['games']) == len(GAMES)
                        and all(row.get('reproduced') for row in result['games'])
                        and not result['blocked_writes'] and not result['page_errors'])
    (out / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(out)
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
