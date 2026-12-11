#!/usr/bin/env python3
"""RIZ-1327: verify the native SSC monitor first tab and refresh in group1."""
import argparse
import hashlib
import json
import traceback
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from verify_ssc_monitor_first_view_contract import (
    FIRST_LABEL, ORIGIN, PC, ROOT, Resources, capture_entry, game_frame, git,
    login, read_contract, slot_lease,
)
from verify_klsf_monitor_first_view import check as check_other_family, monitor_response


def check_ssc(page, resources, out, game, groups, names, expected):
    entry = capture_entry(page, resources, out, game, 2)
    assert not entry.get('error') and (entry['runtime']['game'], entry['runtime']['type']) == (game, 2)
    markets = tuple(int(market) for group in groups for market in group)
    expected_rows = [pair for market in markets for pair in sorted(expected) if pair[0] == market]
    panel = game_frame(page).locator('#monitor')
    rows = panel.locator('tr[name="betno"]')
    active = panel.locator('.subnav a.on')
    expected_labels = [names[betno] for _, betno in expected_rows]
    headings = '\u4e00\u56db\u4e8c\u4e94\u4e09'

    def check_rows(endpoint, control):
        odds = monitor_response(page, endpoint, control, game, 'zhengh', markets)
        assert len(odds) == len(expected)
        assert {(row['MarketTypeId'], row['BetNo']) for row in odds} == expected
        expect(active).to_contain_text(FIRST_LABEL)
        expect(rows.locator('td.t')).to_have_text(expected_labels)
        assert rows.evaluate_all('''rows => rows.map(row =>
            [Number(row.getAttribute('marketType')), Number(row.id)])''') == list(map(list, expected_rows))
        rendered = rows.evaluate_all('''rows => [...new Set(rows.map(row => row.parentElement))]
            .map(body => ({
                title: body.previousElementSibling.rows[0].textContent.trim(),
                sections: [...body.querySelectorAll('tr.bg1')].map(row => row.textContent.trim()),
                rows: body.querySelectorAll('tr[name="betno"]').length,
            }))''')
        assert rendered == [
            {'title': f'\u7b2c{i}\u7403', 'sections': [], 'rows': 14} for i in headings
        ] + [{'title': '\u603b\u548c-\u9f99\u864e\u548c',
              'sections': ['\u524d\u4e09', '\u4e2d\u4e09', '\u540e\u4e09'], 'rows': 22}]
        return rendered

    initial = check_rows('GetPageInit', page.locator('#nav a[name="monitor"]').first)
    refreshed = check_rows('GetPageRefresh', panel.locator('.fn-refresh'))
    return {'game': game, 'active_tab': FIRST_LABEL, 'link': 'zhengh', 'markets': markets,
            'odds_rows': len(expected), 'groups': initial, 'refresh_groups': refreshed,
            'labels_match_reference': True, 'rows_match_archive': True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path, help='New evidence directory')
    args = parser.parse_args()
    groups, names, expected, contract = read_contract()
    webroot = ROOT / 'daxin-frontend/webroot'
    assets = ('_pages/game_index.html', 'g/Scripts/Monitor/ssc-first-view.js',
              'g/Htmls/Monitor/monitor.html')
    result = {'checkout': git('rev-parse', 'HEAD'), 'origin': ORIGIN,
              'scope': 'native sim menu and refresh; no response overrides',
              'contract': contract, 'games': [],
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
                for game in (2102, 2103):
                    result['step_game'] = game
                    result['games'].append(check_ssc(page, resources, args.out, game, groups, names, expected))
                for game, family in ((2001, 1), (2202, 3)):
                    result['step_game'] = game
                    result['games'].append(check_other_family(page, resources, args.out, game, family))
            except Exception as exc:
                frame = traceback.extract_tb(exc.__traceback__)[-1]
                result['error'] = f'{type(exc).__name__} ({Path(frame.filename).name}:{frame.lineno})'
            result.update(blocked_writes=resources.blocked, page_errors=dict(resources.page_errors))
    result['passed'] = len(result['games']) == 4 and not result['blocked_writes'] and not result['page_errors']
    (args.out / 'result.json').write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f"{len(result['games'])}/4 matched: {args.out} (passed={result['passed']})")
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
