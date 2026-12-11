#!/usr/bin/env python3
"""RIZ-1327: compare KLSF first-view fixtures with the admin monitor formatter."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from qa_slot_lock import slot_lease
from verify_admin_2001_interactions import game_frame, login
from verify_admin_game_entries import ORIGIN, capture_entry
from verify_visual_resources_2001 import PC, Resources

GROUPS = [[4201], [4002, 4003, 4006]]
FIRST_LABEL = '\u6b63\u7801'


def compare(page, resources, out, game):
    fixture = ROOT / f'shared/game-blueprints/game{game}_GetPageInit.json'
    raw = fixture.read_bytes()
    body = json.loads(raw)
    main = body['Data']['MainData']
    rows = [{'BetNo': row['BetNo'], 'MarketTypeId': row['MarketTypeId']} for row in main['OddsData']]
    assert body['Status'] == 1 and len(rows) == 26
    assert set(row['MarketTypeId'] for row in rows) == {4201, 4002, 4003, 4006}
    entry = capture_entry(page, resources, out, game, 3)
    assert not entry.get('error') and entry['runtime']['game'] == game and entry['runtime']['type'] == 3
    frame = game_frame(page)
    frame.wait_for_function('() => typeof G !== "undefined" && typeof G.format?.monitor === "function"')
    # Send only play-type IDs and synthetic zero totals to the browser formatter.
    observed = frame.evaluate('''({rows, groups, slots}) => {
        const format = types => {
            const input = {Data: {TodayProfit: 0, MainData: {
                OddsData: rows, TotalStatData: [], SumMoney: Array(slots).fill(0),
            }}};
            const data = G.format.monitor(input, {}, types).Data;
            return {
                groupSizes: data.OddsData.map(group => group.length),
                betNos: data.OddsData.flat().map(row => row.BetNo),
                tabLabels: data.SumMoneyData.map(item => item.name || ''),
            };
        };
        return {
            current: format(G.marketTypeId.guanyh),
            withKlsfGroups: format(groups),
            missingOptionNames: rows.filter(row => !G.format.sufname(row.BetNo)).length,
            racingLabelControl: G.format.sufname(200103),
        };
    }''', {'rows': rows, 'groups': GROUPS, 'slots': len(main['SumMoney'])})
    current, regrouped = observed['current'], observed['withKlsfGroups']
    assert sum(current['groupSizes']) == 0 and regrouped['groupSizes'] == [20, 6]
    assert sorted(regrouped['betNos']) == sorted(row['BetNo'] for row in rows)
    assert len(current['tabLabels']) == len(main['SumMoney']) == 11
    assert current['tabLabels'][0] != FIRST_LABEL and '' in current['tabLabels']
    assert observed['missingOptionNames'] and observed['racingLabelControl'] == '3'
    del regrouped['betNos'], current['betNos']
    return {'game': game, 'archive': str(fixture.relative_to(ROOT)),
            'archive_sha256': hashlib.sha256(raw).hexdigest(), 'archive_rows': len(rows), **observed}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path, help='New evidence directory')
    args = parser.parse_args()
    report = {'origin': ORIGIN, 'scope': 'formatter-only diagnostic; no frontend or response override',
              'expected_first_tab': FIRST_LABEL, 'games': []}
    with slot_lease(1), sync_playwright() as playwright:
        args.out.mkdir()
        with playwright.chromium.launch(headless=True, args=['--no-sandbox']) as browser:
            page = browser.new_page(viewport=PC, service_workers='block')
            page.set_default_timeout(8000)
            resources = Resources(page, ORIGIN, 'daxin-frontend')
            try:
                assert login(page, ORIGIN, allow_fallback=False)['authentication_status'] == 'dologin-reached-shell'
                for game in (2202, 2203):
                    report['step_game'] = game
                    report['games'].append(compare(page, resources, args.out, game))
            except Exception as exc:
                report['error'] = type(exc).__name__
            report.update(blocked_writes=resources.blocked, page_errors=dict(resources.page_errors))
    report['passed'] = len(report['games']) == 2 and not report['blocked_writes'] and not report['page_errors']
    (args.out / 'result.json').write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(f"{len(report['games'])}/2 matched: {args.out} (passed={report['passed']})")
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
