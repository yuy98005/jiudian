#!/usr/bin/env python3
"""Verify native group1 admin report drilldown and game filtering."""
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
MIXED_GAMES = (2001, 2103)
MIXED_DAY = '2026-12-09'
DETAIL = 'GetReportBetDetail'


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


def form_context(page):
    expect(page.locator(FORM)).to_be_visible()
    expect(page.locator(GAME_INPUTS)).to_have_count(9)
    dates = {}
    for name in ('startDate', 'endDate'):
        field = page.locator(f'#main input[name="{name}"]')
        expect(field).not_to_have_value('')
        dates[name] = field.input_value()
    games = page.locator(GAME_INPUTS + ':checked').evaluate_all(
        '(inputs) => inputs.map(input => Number(input.value)).sort((a, b) => a - b)')
    return {'games': games, **dates}


def open_summary(page, result, games, day):
    result['step'] = 'summary'
    page.locator('#nav a[href="#!report"]').click()
    submit = page.locator(FORM)
    defaults = form_context(page)
    page.locator('#main .btn_select_none').click()
    for game in games:
        page.locator(f'#game_lottery_type{game}').click()
    expect(page.locator(GAME_INPUTS + ':checked')).to_have_count(len(games))
    for name in ('startDate', 'endDate'):
        field = page.locator(f'#main input[name="{name}"]')
        fill_like_user(field, day)
        page.keyboard.press('Escape')
        expect(field).to_have_value(day)

    context = {'gameIds': [','.join(map(str, games))], 'startDate': [day], 'endDate': [day]}
    summary = read_after_click(page, submit, 'GetReportSummary', result, **context)
    result['summary_rows'] = len(summary['DataList'])
    assert summary['RecordCount'] > 0, 'missing nonempty summary fixture'

    result['step'] = 'member-summary'
    member = page.locator('#main #report tbody tr').first.locator('a.fn-view-report')
    daily = read_after_click(page, member, 'GetReportMemberSummary', result, **context)
    days = [row['ReportDay'] for row in daily['DataList'] if row.get('ChildType') == 5]
    result['member_summary_days'] = days
    assert days == [day] and daily['RecordCount'] > 0
    return defaults, daily['RecordCount'], context


def open_detail(page, result, day, context):
    result['step'] = 'detail'
    link = page.locator('#main #report tbody a.fn-view-report').get_by_text(day, exact=True)
    return read_after_click(page, link, DETAIL, result, **context)


def drilldown(page, result, out, test):
    defaults, daily_count, context = open_summary(page, result, (GAME,), DAY)
    detail = open_detail(page, result, DAY, context)
    rows = [row for row in detail['DataList'] if row.get('BetId')]
    result['detail'] = {'record_count': detail['RecordCount'], 'rows': len(rows),
                        'games': sorted({row['GameId'] for row in rows}),
                        'days': sorted({row['BetTime'][:10] for row in rows}),
                        'game_tabs': [row['GameId'] for row in detail['GameList']]}
    assert len(rows) == detail['RecordCount'] == daily_count > 0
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
    if test in ('detail-game-tab', 'detail-back'):
        check_game_tab(page, module, tabs, rendered, rows, result, out)
    if test == 'detail-back':
        nodes = detail['PathInfo']['NodeList']
        check_detail_back(page, module, nodes, defaults, result, out)
    result['step'] = 'complete'


def check_game_tab(page, module, tabs, rendered, baseline_rows, result, out):
    result['step'] = 'detail-game-tab'
    tab = tabs.locator(f'.item[id="{GAME}"]')
    old_row = rendered.first.element_handle()
    data = read_after_click(page, tab, DETAIL, result,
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


def check_detail_back(page, module, nodes, defaults, result, out):
    result['step'] = 'detail-back'
    back = module.locator('.fn-path-back[value="返回"]')
    expect(back).to_be_visible()
    expect(back).to_be_enabled()
    links = back.locator('..').locator('a').count()
    back_result = result['detail_back'] = {
        'breadcrumb_nodes': len(nodes), 'linkable_breadcrumb_nodes': sum(bool(n['IsLink']) for n in nodes),
        'breadcrumb_links': links, 'initial_form': defaults, 'report_data_requests': [],
    }
    assert len(nodes) == 1 and back_result['linkable_breadcrumb_nodes'] == links == 0

    def collect(request):
        route = path(request.url)
        if route in ('/Report/GetReportSummary', '/Report/GetReportMemberSummary',
                     '/Report/GetReportBetDetail'):
            back_result['report_data_requests'].append(route)

    page.on('request', collect)
    try:
        back.click()
        expect(module).to_have_count(0)
        current = form_context(page)
    finally:
        page.remove_listener('request', collect)
    back_result.update(route=urlsplit(page.url).fragment.split('?', 1)[0], returned_form=current,
                       retained_games=current['games'] == [GAME],
                       retained_dates=current['startDate'] == current['endDate'] == DAY)
    assert urlsplit(page.url).fragment == '!report'
    assert current == defaults and not back_result['report_data_requests']
    assert not back_result['retained_games'] and not back_result['retained_dates']
    page.locator('#main #report form table').first.screenshot(path=str(out / 'report-form-after-back.png'))


def mixed_filter(page, result, out):
    _, daily_count, context = open_summary(page, result, MIXED_GAMES, MIXED_DAY)
    baseline = open_detail(page, result, MIXED_DAY, context)
    module = page.locator('#main #report_detail')
    tabs = module.locator('#game_list')
    rendered = module.locator('tbody tr[gameid]:not([gameid=""])')

    def snapshot(data):
        rows = [row for row in data['DataList'] if row.get('BetId')]
        counts = Counter(row['GameId'] for row in rows)
        expect(rendered).to_have_count(len(rows))
        if rows:
            expect(rendered.first).to_be_visible()
        dom_counts = Counter(rendered.evaluate_all('(rows) => rows.map(row => Number(row.getAttribute("gameid")))'))
        return {'current_game': data['CurrentGameId'], 'record_count': data['RecordCount'],
                'days': sorted({row['BetTime'][:10] for row in rows}),
                'response_games': dict(counts), 'rendered_games': dict(dom_counts)}

    expect(tabs.locator('.item[id="0"].active')).to_be_visible()
    initial = result['mixed_baseline'] = snapshot(baseline)
    assert initial['response_games'] == initial['rendered_games'] == {2001: 2, 2103: 1}
    assert initial['days'] == [MIXED_DAY] and initial['record_count'] == daily_count == 3
    result['step'] = 'mixed-game-tabs'
    result['filters'] = []
    for game in MIXED_GAMES:
        tab = tabs.locator(f'.item[id="{game}"]')
        old_row = rendered.first.element_handle()
        data = read_after_click(page, tab, DETAIL, result, **context,
                                gameId=[str(game)], pageindex=['1'])
        page.wait_for_function('(row) => !row.isConnected', arg=old_row)
        expect(tabs.locator('.item.active')).to_have_attribute('id', str(game))
        observed = snapshot(data)
        expected = {game: initial['response_games'][game]}
        observed.update(selected_game=game, passed=(
            observed['current_game'] == game and observed['days'] == [MIXED_DAY]
            and observed['record_count'] == expected[game]
            and observed['response_games'] == observed['rendered_games'] == expected))
        result['filters'].append(observed)
        tabs.screenshot(path=str(out / f'detail-tab-{game}.png'))
    result['step'] = 'complete'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--verify-game-tab', dest='test', action='store_const', const='detail-game-tab')
    modes.add_argument('--verify-detail-back', dest='test', action='store_const', const='detail-back')
    modes.add_argument('--verify-mixed-filter', dest='test', action='store_const', const='mixed-filter')
    parser.set_defaults(test='drilldown')
    args = parser.parse_args()
    with slot_lease(1):
        return run(args.test)


def run(test):
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    fixture = 'mixed' if test == 'mixed-filter' else '2300'
    out = ROOT / 'capture-evidence/local-verification' / f'riz-1327-{fixture}-report-{test}-{stamp}'
    out.mkdir()
    result = {'checkout': git('rev-parse', 'HEAD'), 'source': 'group1 local direct',
              'games': MIXED_GAMES if fixture == 'mixed' else [GAME],
              'date': MIXED_DAY if fixture == 'mixed' else DAY, 'requests': [], 'step': 'login'}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
        page = browser.new_context(viewport=PC, service_workers='block').new_page()
        page.set_default_timeout(8000)
        resources = Resources(page, ORIGIN, 'daxin-frontend')
        try:
            result['authentication'] = login(page, ORIGIN, allow_fallback=False)['authentication_status']
            assert result['authentication'] == 'dologin-reached-shell'
            resources.phase = 'drilldown'
            if test == 'mixed-filter':
                mixed_filter(page, result, out)
            else:
                drilldown(page, result, out, test)
        except Exception as exc:
            result['failure'] = type(exc).__name__
        finally:
            resources.classify_reloads()
            result['resources'] = dict(Counter(row['class'] for row in resources.rows
                                               if row['phase'] == 'drilldown'))
            result.update(blocked_writes=resources.blocked, page_errors=dict(resources.page_errors))
            browser.close()
    result['passed'] = (result['step'] == 'complete' and all(case['passed'] for case in result.get('filters', []))
                        and not result['blocked_writes']
                        and not result['page_errors'] and not any(
                            label in result['resources'] for label in
                            ('local_missing', 'local_http_error', 'local_mime_mismatch',
                             'local_request_failed', 'local_abort')))
    (out / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(out)
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
