#!/usr/bin/env python3
"""RIZ-1327: exercise the K3 monitor menu and native refresh in group1."""
import argparse
import hashlib
import json
import traceback
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

from verify_k3_monitor_first_view_contract import read_contract
from verify_klsf_monitor_first_view import check as check_other_family
from verify_ssc_monitor_first_view import check_ssc
from verify_ssc_monitor_first_view_contract import (
    FIRST_LABEL, ORIGIN, PC, ROOT, Resources, capture_entry, game_frame, git, login, path,
    read_contract as read_ssc_contract, slot_lease, url_game,
)


def check_k3(page, resources, out, game, contract, expected):
    entry = capture_entry(page, resources, out, game, 4)
    assert not entry.get('error') and (entry['runtime']['game'], entry['runtime']['type']) == (game, 4)
    markets = [int(market) for group in contract['candidate_groups'] for market in group]
    expected_rows = [[mt, no] for market in markets for mt, no in sorted(expected) if mt == market]
    labels = [contract['option_labels_by_betno'][str(no)] for _, no in expected_rows]
    panel = game_frame(page).locator('#monitor')
    rows = panel.locator('tr[name="betno"]')
    recent = panel.locator('#bd_doubledragondata')

    def check_read(endpoint, control):
        def matches(response):
            return (path(response.url) == '/Monitor/' + endpoint and response.request.method == 'GET'
                    and parse_qs(urlsplit(response.url).query).get('Link') == ['zhengh'])

        with page.expect_response(matches) as pending:
            control.click()
        response = pending.value
        query = parse_qs(urlsplit(response.url).query)
        payload = response.json()
        assert response.status == 200 and payload['Status'] == 1
        assert url_game(response.request.headers.get('referer', '')) == str(game)
        assert list(map(int, json.loads(query['MarketTypeIds'][0]))) == markets
        data = payload['Data']
        odds = data['MainData']['OddsData']
        assert len(odds) == len(expected) and {(row['MarketTypeId'], row['BetNo']) for row in odds} == expected
        expect(panel.locator('.subnav a.item')).to_have_count(1)
        expect(panel.locator('.subnav a.on')).to_contain_text(FIRST_LABEL)
        expect(rows).to_have_count(len(expected))
        expect(rows.locator('.Odds')).to_have_count(len(expected))
        actual = rows.evaluate_all('''rows => rows.map(row => {
            const cell = row.querySelector('td.t');
            const dice = [...cell.querySelectorAll('i.ball-k3')].map(i => i.className.slice(-1));
            return {pair: [Number(row.getAttribute('marketType')), Number(row.id)],
                    label: dice.length ? dice.join('') : cell.textContent.trim()};
        })''')
        assert actual == [dict(pair=pair, label=label) for pair, label in zip(expected_rows, labels)]
        rendered_groups = rows.evaluate_all('''rows => [...new Set(rows.map(row => row.parentElement))]
            .map(body => [body.previousElementSibling.rows[0].textContent.trim(),
                          body.querySelectorAll('tr[name="betno"]').length])''')
        assert rendered_groups == list(map(list, zip(contract['group_headings'], [14, 4, 7, 6, 15, 6])))
        expect(panel.locator('tr[name="betno"] i.ball-k3').first).to_have_css(
            'background-image', f'url("{ORIGIN}/g/Images/Default/ball-k3.png")')
        expect(recent.locator('.static-header')).to_have_text('\u8fd1\u671f\u5f00\u5956\u7ed3\u679c')
        history = data['RecentDrawResultData']
        expect(recent.locator('tbody tr')).to_have_count(len(history))
        assert len(history) == contract['recent_draw_rows']
        rendered_history = recent.locator('tbody tr').evaluate_all('''rows => rows.map(row => [
            row.cells[0].textContent.trim(),
            [...row.cells[1].querySelectorAll('i.ball-k3')].map(i => Number(i.className.slice(-1))),
            ...[...row.cells].slice(2).map(td => td.textContent.trim()),
        ])''')
        assert rendered_history == [
            [str(item['PeriodNo'])[-3:], [item['Ball1'], item['Ball2'], item['Ball3']],
             *(str(item[key]) for key in ('SumValue', 'BigSmall', 'SingleDouble'))]
            for item in history
        ]
        return {'odds_rows': len(odds), 'groups': rendered_groups, 'recent_draw_rows': len(history)}

    initial = check_read('GetPageInit', page.locator('#nav a[name="monitor"]').first)
    refresh = check_read('GetPageRefresh', panel.locator('.fn-refresh'))
    recent.screenshot(path=out / f'recent-draw-{game}.png')
    return {'game': game, 'entry': entry['entry'], 'link': 'zhengh', 'active_tab': FIRST_LABEL,
            'markets': markets, 'initial': initial, 'refresh': refresh}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path, help='New evidence directory')
    args = parser.parse_args()
    expected, contract = read_contract()
    groups_ssc, names_ssc, expected_ssc, _ = read_ssc_contract()
    assets = ('_pages/game_index.html', 'g/Scripts/Monitor/k3-first-view.js',
              'g/Htmls/Monitor/monitor.html', 'g/Styles/draw-family.css')
    webroot = ROOT / 'daxin-frontend/webroot'
    result = {'checkout': git('rev-parse', 'HEAD'), 'origin': ORIGIN,
              'scope': 'native sim menu and refresh; no response overrides', 'games': [],
              'asset_sha256': {name: hashlib.sha256((webroot / name).read_bytes()).hexdigest()
                               for name in assets}}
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
                    result['games'].append(check_k3(page, resources, args.out, game, contract, expected))
                result['step_game'] = 2103
                result['games'].append(check_ssc(page, resources, args.out, 2103, groups_ssc, names_ssc, expected_ssc))
                for game, family in ((2202, 3), (2001, 1)):
                    result['step_game'] = game
                    result['games'].append(check_other_family(page, resources, args.out, game, family))
            except Exception as exc:
                frame = next(f for f in reversed(traceback.extract_tb(exc.__traceback__))
                             if f.filename == __file__)
                result['error'] = f'{type(exc).__name__} ({frame.name}:{frame.lineno})'
            result.update(blocked_writes=resources.blocked, page_errors=dict(resources.page_errors))
    result['passed'] = len(result['games']) == 5 and not result['blocked_writes'] and not result['page_errors']
    (args.out / 'result.json').write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f"{len(result['games'])}/5 matched: {args.out} (passed={result['passed']})")
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
