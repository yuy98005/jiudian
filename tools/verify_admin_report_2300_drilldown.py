#!/usr/bin/env python3
"""Verify the native group1 admin report drilldown for a settled 2300 fixture."""
import argparse
import json
from collections import Counter
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

from qa_slot_lock import slot_lease
from verify_admin_2001_interactions import fill_like_user, login
from verify_admin_game_entries import ORIGIN
from verify_admin_report_family_back import FORM, GAME_INPUTS
from verify_visual_resources_2001 import PC, ROOT, Resources, git, path


GAME = 2300
DAY = '2026-12-10'


def read_after_click(page, link, endpoint, result, **expected_args):
    route = f'/Report/{endpoint}'
    expect(link).to_be_visible()
    expect(link).to_be_enabled()
    with page.expect_response(lambda r: path(r.url) == route) as pending:
        link.click()
    response = pending.value
    payload = response.json()
    query = parse_qs(urlsplit(response.url).query)
    expected = {'gameIds': [str(GAME)], 'startDate': [DAY], 'endDate': [DAY], **expected_args}
    args = {key: query.get(key) for key in expected}
    result['requests'].append({'path': route, 'method': response.request.method,
                               'http': response.status, 'status': payload.get('Status'),
                               'args': args})
    assert response.request.method == 'GET' and response.status == 200
    assert payload['Status'] == 1, 'report did not return success'
    assert args == expected
    return payload['Data']


def drilldown(page, result, out, verify_game_tab):
    result['step'] = 'summary'
    page.locator('#nav a[href="#!report"]').click()
    submit = page.locator(FORM)
    expect(submit).to_be_visible()
    expect(page.locator(GAME_INPUTS)).to_have_count(9)
    page.locator('#main .btn_select_none').click()
    page.locator(f'#game_lottery_type{GAME}').click()
    expect(page.locator(GAME_INPUTS + ':checked')).to_have_count(1)
    for name in ('startDate', 'endDate'):
        field = page.locator(f'#main input[name="{name}"]')
        fill_like_user(field, DAY)
        page.keyboard.press('Escape')
        expect(field).to_have_value(DAY)

    summary = read_after_click(page, submit, 'GetReportSummary', result)
    result['summary_rows'] = len(summary['DataList'])
    assert summary['RecordCount'] > 0, 'missing nonempty summary fixture'

    result['step'] = 'member-summary'
    member = page.locator('#main #report tbody tr').first.locator('a.fn-view-report')
    daily = read_after_click(page, member, 'GetReportMemberSummary', result)
    days = [row['ReportDay'] for row in daily['DataList'] if row.get('ChildType') == 5]
    result['member_summary_days'] = days
    assert days == [DAY] and daily['RecordCount'] > 0

    result['step'] = 'detail'
    day = page.locator('#main #report tbody a.fn-view-report').get_by_text(DAY, exact=True)
    detail = read_after_click(page, day, 'GetReportBetDetail', result)
    rows = [row for row in detail['DataList'] if row.get('BetId')]
    result['detail'] = {'record_count': detail['RecordCount'], 'rows': len(rows),
                        'games': sorted({row['GameId'] for row in rows}),
                        'days': sorted({row['BetTime'][:10] for row in rows}),
                        'game_tabs': [row['GameId'] for row in detail['GameList']]}
    assert len(rows) == detail['RecordCount'] == daily['RecordCount'] > 0
    assert result['detail']['games'] == [GAME] and result['detail']['days'] == [DAY]
    assert result['detail']['game_tabs'] == [0, GAME]
    module = page.locator('#main #report_detail')
    rendered = module.locator(f'tbody tr[gameid="{GAME}"]')
    expect(rendered).to_have_count(len(rows))
    expect(rendered.first).to_be_visible()
    expect(module.locator('tbody tr[gameid]:not([gameid=""])')).to_have_count(len(rows))
    result['detail']['rendered_rows'] = rendered.count()
    tabs = module.locator('#game_list')
    expect(tabs.locator('.item')).to_have_count(2)
    expect(tabs.locator('.item[id="0"].active')).to_be_visible()
    expect(tabs.locator(f'.item[id="{GAME}"]')).to_be_visible()
    tabs.screenshot(path=str(out / 'detail-game-tabs.png'))
    if verify_game_tab:
        check_game_tab(page, module, tabs, rendered, rows, result, out)
    result['step'] = 'complete'


def check_game_tab(page, module, tabs, rendered, baseline_rows, result, out):
    result['step'] = 'detail-game-tab'
    tab = tabs.locator(f'.item[id="{GAME}"]')
    old_row = rendered.first.element_handle()
    data = read_after_click(page, tab, 'GetReportBetDetail', result,
                            gameId=[str(GAME)], pageindex=['1'])
    rows = [row for row in data['DataList'] if row.get('BetId')]
    filtered = result['game_tab'] = {
        'current_game': data['CurrentGameId'], 'record_count': data['RecordCount'],
        'page': data['PageIndex'], 'games': sorted({row['GameId'] for row in rows}),
        'days': sorted({row['BetTime'][:10] for row in rows}),
        'same_records_as_baseline': Counter(row['BetId'] for row in rows)
        == Counter(row['BetId'] for row in baseline_rows),
    }
    assert filtered['current_game'] == GAME and filtered['page'] == 1
    assert filtered['games'] == [GAME] and filtered['days'] == [DAY]
    assert len(rows) == filtered['record_count'] == len(baseline_rows)
    assert filtered['same_records_as_baseline']
    page.wait_for_function('(row) => !row.isConnected', arg=old_row)
    expect(tabs.locator('.item.active')).to_have_attribute('id', str(GAME))
    expect(rendered).to_have_count(len(rows))
    expect(rendered.first).to_be_visible()
    expect(module.locator('tbody tr[gameid]:not([gameid=""])')).to_have_count(len(rows))
    filtered.update(rendered_rows=rendered.count(), redrawn=True,
                    return_visible=module.locator('.fn-path-back[value="返回"]').is_visible())
    tabs.screenshot(path=str(out / 'detail-game-tab-selected.png'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify-game-tab', action='store_true')
    args = parser.parse_args()
    with slot_lease(1):
        return run(args.verify_game_tab)


def run(verify_game_tab):
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    test = 'detail-game-tab' if verify_game_tab else 'drilldown'
    out = ROOT / 'capture-evidence/local-verification' / f'riz-1327-2300-report-{test}-{stamp}'
    out.mkdir()
    result = {'checkout': git('rev-parse', 'HEAD'), 'source': 'group1 local direct',
              'game': GAME, 'date': DAY, 'requests': [], 'step': 'login'}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
        page = browser.new_context(viewport=PC, service_workers='block').new_page()
        page.set_default_timeout(8000)
        resources = Resources(page, ORIGIN, 'daxin-frontend')
        try:
            result['authentication'] = login(page, ORIGIN, allow_fallback=False)['authentication_status']
            assert result['authentication'] == 'dologin-reached-shell'
            resources.phase = 'drilldown'
            drilldown(page, result, out, verify_game_tab)
        except Exception as exc:
            result['failure'] = type(exc).__name__
        finally:
            resources.classify_reloads()
            result['resources'] = dict(Counter(row['class'] for row in resources.rows
                                               if row['phase'] == 'drilldown'))
            result.update(blocked_writes=resources.blocked, page_errors=dict(resources.page_errors))
            browser.close()
    result['passed'] = (result['step'] == 'complete' and not result['blocked_writes']
                        and not result['page_errors'] and not any(
                            label in result['resources'] for label in
                            ('local_missing', 'local_http_error', 'local_mime_mismatch',
                             'local_request_failed', 'local_abort')))
    (out / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(out)
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
