#!/usr/bin/env python3
"""Check native report drill-down and return on a private synthetic sim fixture."""
import hashlib
import json
import tempfile
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from playwright.sync_api import expect, sync_playwright

from riz1328_fixture import ROOT, activate, login, private_tempdir, response_after
from verify_agent_account_context_1328 import REPRESENTATIVES

OUT = ROOT / 'capture-evidence/local-verification/agent-report-back-1328'
CONTEXT_KEYS = ('parentid', 'gameIds', 'startDate', 'endDate', 'reportType', 'settleStatus')


def location(page):
    module, _, query = unquote(page.evaluate('location.hash')).partition('?')
    params = parse_qs(query)
    return {'module': module, **{key: params[key][0] for key in CONTEXT_KEYS if key in params}}


def report_data(page, endpoint, action, gid, day, target=None):
    response = response_after(page, '/Report/' + endpoint, action, query=target)
    body = response.json()
    assert body['Status'] == 1
    query = parse_qs(urlsplit(response.url).query)
    assert query.get('gameIds') == [str(gid)], query.get('gameIds')
    assert (query.get('startDate') or query.get('start')) == [day]
    assert (query.get('endDate') or query.get('end')) == [day]
    return body['Data']


def describe_nodes(data):
    return [{key: node.get(key) for key in ('NodeId', 'NodeLevel', 'IsLink', 'ChildType')}
            for node in data['PathInfo']['NodeList']]


def verify(page, gid, day, out, result):
    game = page.locator(f'#lottery_list .item[gameid="{gid}"]')
    if not game.is_visible():
        page.locator('.link-more').hover()
    if not game.evaluate("el => el.classList.contains('active')"):
        game.click()
    page.wait_for_function("""gid => Number(document.querySelector(
        '#ifr_main')?.contentWindow?.Global?.GameId) === gid""", arg=gid)
    page.locator('#nav a[href="#!report"]').click()
    report = page.locator('#report')
    expect(report.locator(f'#game_lottery_type{gid}')).to_be_visible()
    for checkbox in report.locator(f'.checkbox_game:checked:not([value="{gid}"])').all()[::-1]:
        checkbox.uncheck()
    report.locator(f'#game_lottery_type{gid}').check()
    expect(report.locator('.checkbox_game:checked')).to_have_count(1)
    for name in ('startDate', 'endDate'):
        report.locator(f'input[name={name}]').fill(day)
    report.locator('input[name=endDate]').press('Tab')

    summary = report_data(page, 'GetReportSummary',
                          report.locator('input[type=submit]').click, gid, day)
    assert summary['RecordCount'] == 1
    expect(report.locator('tbody a.fn-view-report').first).to_be_visible()
    result['summary'] = location(page)
    member = report_data(page, 'GetReportMemberSummary',
                         report.locator('tbody a.fn-view-report').first.click, gid, day)
    assert member['RecordCount'] == 1
    expect(report.locator('tbody a.fn-view-report').first).to_contain_text(day)
    result['member'] = location(page)
    result['member_nodes'] = describe_nodes(member)
    detail = report_data(page, 'GetReportBetDetail',
                         report.locator('tbody a.fn-view-report').first.click, gid, day)
    detail_page = page.locator('#report_detail')
    expect(detail_page).to_contain_text(str(910000 + gid))
    result['detail'] = location(page)
    result['detail_nodes'] = describe_nodes(detail)
    assert [(r['BetId'], r['GameId']) for r in detail['Details'] if r['BetId']] == [(910000 + gid, gid)]
    result['drill_down_passed'] = True
    page.screenshot(path=str(out / f'{gid}-detail.png'))
    member_id = result['member']['parentid']
    report_data(page, 'GetReportMemberSummary', detail_page.locator('.fn-path-back').click,
                gid, day, {'parentid': member_id, 'childtype': '6'})
    expect(detail_page).to_be_hidden()
    expect(report).to_be_visible()
    result['detail_back'] = location(page)
    page.screenshot(path=str(out / f'{gid}-detail-back.png'))
    expect(report.locator('tbody a.fn-view-report').first).to_contain_text(day)
    root_id = str(result['member_nodes'][0]['NodeId'])
    report_data(page, 'GetReportSummary', report.locator('.fn-path-back').click,
                gid, day, {'parentid': root_id, 'childtype': '0'})
    expect(report.locator('tbody a.fn-view-report').first).to_contain_text('huiyuan111')
    result['member_back'] = location(page)
    page.screenshot(path=str(out / f'{gid}-member-back.png'))
    result['passed'] = (result['detail_back'] == result['member']
                        and result['member_back'] == dict(result['summary'], parentid=root_id))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix='run-', dir=OUT))
    day = (date.today() - timedelta(days=1)).isoformat()
    result = {'day': day, 'games': {}, 'mode': 'private-synthetic-fixture',
              'shared_snapshot_used': False, 'persistent_credentials_used': False}
    with private_tempdir('riz1328-report-') as tmp:
        fixture = activate(tmp, 'report-back')
        fixture['initial_state_sha256'] = hashlib.sha256(Path(fixture['state_file']).read_bytes()).hexdigest()
        result['fixture'] = fixture
        bets = Path(fixture['bets_file'])
        import local_sim_harness as harness
        import sim

        bets.write_text(json.dumps([
            {'BetId': 910000 + gid, 'GameId': gid, 'GameName': sim.GAME_CONFIGS[gid]['GameName'],
             'PeriodNo': day.replace('-', '') + '1'.zfill(sim.GAME_CONFIGS[gid]['PeriodDigits']),
             'BetNo': 203401, 'BetNoFullName': f'QA fixture {gid}', 'BetNoName': f'QA fixture {gid}',
             'Odds': 2, 'BetMoney': 100, 'TotalBetMoney': 100, 'BetTime': day + ' 10:00:00',
             'BetStatus': 1, 'SettleStatus': 1, 'ResultStatus': '赢', 'MemberProfitMoney': 100,
             'ResultMoney': 200, 'Account': 'huiyuan111', 'HandicapId': 1}
            for gid in REPRESENTATIVES
        ]))
        try:
            base = harness.base_url('agent')
            result['harness'] = harness.isolation_info()
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(args=['--no-sandbox'])
                for gid in REPRESENTATIVES:
                    row = result['games'][gid] = {}
                    page = browser.new_page(viewport={'width': 1560, 'height': 950})
                    page.set_default_timeout(7000)
                    page.route('**/*', lambda r: r.continue_()
                               if r.request.url.startswith(base + '/') else r.abort())
                    try:
                        login(page, base, 'zzkk688888')
                        verify(page, gid, day, out, row)
                    except Exception as exc:
                        row['error'] = str(exc)
                        page.screenshot(path=str(out / f'{gid}-error.png'))
                    finally:
                        page.context.close()
                browser.close()
        finally:
            harness.cleanup()
    result['passed'] = all(row.get('passed') for row in result['games'].values())
    path = out / 'result.json'
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n')
    print(path)
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
