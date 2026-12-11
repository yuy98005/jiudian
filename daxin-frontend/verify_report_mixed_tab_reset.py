#!/usr/bin/env python3
"""RIZ-1327: verify that the All tab restores the original mixed report scope."""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from playwright.sync_api import Error, expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from qa_slot_lock import slot_lease
from verify_admin_2001_interactions import login
from verify_admin_game_entries import ORIGIN
from verify_admin_report_2300_drilldown import (
    DETAIL, MIXED_DAY, MIXED_GAMES, open_detail, open_summary, read_after_click,
)
from verify_visual_resources_2001 import PC, Resources


def detail_rows(data):
    return [(row['BetId'], row['GameId']) for row in data['DataList'] if row.get('BetId')]


def check_reset(page, result, out):
    _, daily_count, context = open_summary(page, result, MIXED_GAMES, MIXED_DAY)
    baseline = open_detail(page, result, MIXED_DAY, context)
    expected = detail_rows(baseline)
    counts = Counter(game for _, game in expected)
    assert set(counts) == set(MIXED_GAMES) and baseline['RecordCount'] == daily_count == len(expected)

    module = page.locator('#main #report_detail')
    tabs = module.locator('#game_list')
    rendered = module.locator('tbody tr[gameid]:not([gameid=""])')
    expect(tabs.locator('.item.active')).to_have_attribute('id', '0')
    expect(rendered).to_have_count(len(expected))

    game = str(MIXED_GAMES[-1])
    result['step'] = 'select-game'
    chosen = read_after_click(page, tabs.locator(f'.item[id="{game}"]'), DETAIL, result,
                              **context, gameId=[game], pageindex=['1'])
    expect(tabs.locator('.item.active')).to_have_attribute('id', game)
    expect(rendered).to_have_count(len(detail_rows(chosen)))
    result['selected_game_counts'] = dict(Counter(gid for _, gid in detail_rows(chosen)))

    result['step'] = 'reset-all'
    old_row = rendered.first.element_handle()
    restored = read_after_click(page, tabs.locator('.item[id="0"]'), DETAIL, result,
                                **context, gameId=['0'], pageindex=['1'])
    page.wait_for_function('(row) => !row.isConnected', arg=old_row)
    expect(tabs.locator('.item.active')).to_have_attribute('id', '0')
    expect(rendered).to_have_count(len(expected))
    games = rendered.evaluate_all('(rows) => rows.map(row => Number(row.getAttribute("gameid")))')
    result.update(baseline_game_counts=dict(counts), restored_game_counts=dict(Counter(games)),
                  restored_record_count=restored['RecordCount'],
                  restored_original_records=detail_rows(restored) == expected)
    assert restored['CurrentGameId'] == 0 and restored['RecordCount'] == len(expected)
    assert result['restored_original_records'] and games == [gid for _, gid in expected]
    tabs.screenshot(path=out / 'all-tab-restored.png')
    result['step'] = 'complete'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path, help='New evidence directory')
    args = parser.parse_args()
    result = {'origin': ORIGIN, 'source': 'native group1, no response replay',
              'scope': 'return to All; single-tab backend filtering not required',
              'requests': [], 'step': 'login'}
    with slot_lease(1), sync_playwright() as playwright:
        args.out.mkdir()
        with playwright.chromium.launch(headless=True, args=['--no-sandbox']) as browser:
            page = browser.new_page(viewport=PC, service_workers='block')
            page.set_default_timeout(8000)
            resources = Resources(page, ORIGIN, 'daxin-frontend')
            try:
                result['authentication'] = login(page, ORIGIN, allow_fallback=False)['authentication_status']
                assert result['authentication'] == 'dologin-reached-shell'
                resources.phase = 'report'
                check_reset(page, result, args.out)
            except (Error, AssertionError) as exc:
                result['error'] = type(exc).__name__
            result.update(blocked_writes=resources.blocked, page_errors=dict(resources.page_errors))
    result['passed'] = result['step'] == 'complete' and not result['blocked_writes'] and not result['page_errors']
    report = json.dumps(result, indent=2) + '\n'
    (args.out / 'result.json').write_text(report, encoding='utf-8')
    print(report, end='')
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
