#!/usr/bin/env python3
"""Verify native return from an empty game tab to the member's daily report."""
import json
import secrets
import socket
import subprocess
import tempfile
import traceback
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from playwright.sync_api import Error, expect, sync_playwright

from verify_agent_2102_module_timing import ROOT, sim_server
from verify_agent_u05_control_profit_settings_2001 import endpoint, login

OUT = ROOT / 'capture-evidence/local-verification/coordinator/RIZ-1336'
MEMBER = '880003'  # Synthetic direct member in the disposable server fixture.
BET = 913360
GAMES = '2001,2300'
FILTERS = {'gameIds': GAMES, 'settleStatus': '1', 'reportType': '0'}


def verify(page, base, password, start, day, result):
    def local_only(route):
        req = route.request
        if not req.url.startswith(base + '/'):
            route.abort()
        elif endpoint(req.url, '/Bet/DoBet') or (
            req.method not in ('GET', 'HEAD') and not any(
                endpoint(req.url, path) for path in ('/App/TestSpeed', '/Member/DoLogin')
            )
        ):
            result['blocked_write_requests'] += 1
            route.abort()
        else:
            route.continue_()

    page.route('**/*', local_only)
    login(page, base, 'qa_timing_agent', password)
    page.locator('#nav a[href="#!report"]').click()
    report = page.locator('#report')
    expect(report.locator('#game_lottery_type2001')).to_be_visible()
    for box in report.locator('.checkbox_game:checked:not([value="2001"]):not([value="2300"])').all()[::-1]:
        box.uncheck()
    for game in GAMES.split(','):
        report.locator(f'#game_lottery_type{game}').check()
    expect(report.locator('.checkbox_game:checked')).to_have_count(2)
    report.locator('input[name=startDate]').fill(start)
    report.locator('input[name=endDate]').fill(day)
    report.locator('input[name=endDate]').press('Tab')

    def click(name, path, control, *, date_start=start, parent=None, child_type=None):
        path = '/Report/' + path
        row = {'step': name, 'endpoint': path}
        result['steps'].append(row)
        with page.expect_request_finished(
            lambda request: request.method == 'GET' and endpoint(request.url, path)
        ) as wait:
            control.click()
        request = wait.value
        response = request.response()
        query = {key: values[0] for key, values in parse_qs(urlsplit(request.url).query).items()}
        body = response.json()
        data = body.get('Data') or {}
        filters = {key: query.get(key) for key in FILTERS}
        row.update(http=response.status, status=body.get('Status'), request_finished=True,
                   filters=filters, dates=[query.get('startDate') or query.get('start'),
                                           query.get('endDate') or query.get('end')],
                   parent=query.get('parentid'), child_type=query.get('childtype'),
                   game_tab=query.get('gameId'), record_count=data.get('RecordCount'))
        assert row['http'] == 200 and row['status'] == 1
        assert filters == FILTERS and row['dates'] == [date_start, day]
        if parent is not None:
            assert row['parent'] == parent and row['child_type'] == child_type
        return data, row

    click('open-summary', 'GetReportSummary', report.locator('input[type=submit]'))
    member = report.locator(f'tbody a.fn-view-report[param*=\'"parentid":{MEMBER},\'][param*=\'"childtype":6,\']')
    _, before = click('open-member-daily', 'GetReportMemberSummary', member, parent=MEMBER, child_type='6')
    day_link = report.locator('tbody a.fn-view-report').get_by_text(day, exact=True)
    click('open-day-detail', 'GetReportBetDetail', day_link, date_start=day, parent=MEMBER, child_type='5')
    detail = page.locator('#report_detail')
    expect(detail.locator('#tbody')).to_contain_text(str(BET))

    data, empty = click('select-empty-game', 'GetReportBetDetail', detail.locator('#game_list .item[id="2300"]'),
                        date_start=day, parent=MEMBER, child_type='5')
    expect(detail.locator('#tbody').get_by_text('暂无数据', exact=True)).to_be_visible()
    expect(detail.locator('#game_list .item.active')).to_have_attribute('id', '2300')
    empty['empty_message_visible'] = True
    empty['body_row_count'] = len(data['DataList'])
    assert empty['record_count'] == empty['body_row_count'] == 0
    assert empty['game_tab'] == '2300' and data['CurrentGameId'] == 2300
    link = [n for n in data['PathInfo']['NodeList'] if n['IsLink']][-1]
    empty['last_link'] = {'level': link['NodeLevel'], 'child_type': link['ChildType']}
    assert str(link['NodeId']) == MEMBER and empty['last_link'] == {'level': 11, 'child_type': 6}

    _, back = click('return-to-member-daily', 'GetReportMemberSummary', detail.locator('.fn-path-back'),
                    parent=MEMBER, child_type='6')
    expect(report.locator('tbody a.fn-view-report').get_by_text(day, exact=True)).to_be_visible()
    expect(report.locator('.mb10').first).to_contain_text(start)
    expect(report.locator('.mb10').first).to_contain_text(day)
    expect(detail).to_have_count(0)
    route, _, query = unquote(page.evaluate('location.hash')).partition('?')
    params = {key: values[0] for key, values in parse_qs(query).items()}
    back['route'] = route
    back['view_filters'] = {key: params.get(key) for key in FILTERS}
    back['view_dates'] = [params.get('startDate'), params.get('endDate')]
    assert route == '#!report.member_summary' and params.get('parentid') == MEMBER
    assert back['view_filters'] == before['filters'] and back['view_dates'] == before['dates']
    assert not back['game_tab'] and not params.get('gameId')
    assert back['record_count'] == before['record_count'] == 1
    assert not result['blocked_write_requests']


def main():
    if {name for _, name in socket.if_nameindex()} != {'lo'}:
        raise SystemExit('loopback-only network namespace required')
    OUT.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix='empty-return-', dir=OUT))
    day = date.today() - timedelta(days=1)
    start = (day - timedelta(days=1)).isoformat()
    day = day.isoformat()
    password = secrets.token_hex(8)
    result = {'revision': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
              'source': 'disposable loopback sim with synthetic fixture', 'steps': [],
              'blocked_write_requests': 0, 'passed': False}
    with tempfile.TemporaryDirectory(prefix='daxin-riz1336-empty-') as tmp, sim_server(Path(tmp), password) as base:
        (Path(tmp) / 'bets.json').write_text(json.dumps([
            {'BetId': BET, 'GameId': 2001, 'PeriodNo': day.replace('-', '') + '001',
             'BetNo': 203401, 'Odds': 2, 'BetMoney': 100, 'TotalBetMoney': 100,
             'BetTime': day + ' 10:00:00', 'BetStatus': 1, 'SettleStatus': 1,
             'MemberProfitMoney': 100, 'ResultMoney': 200, 'Account': 'qa_timing_member',
             'MemberId': int(MEMBER), 'HandicapId': 1}
        ]))
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(args=['--no-sandbox'])
            page = browser.new_page(viewport={'width': 1560, 'height': 950}, service_workers='block')
            page.set_default_timeout(7000)
            try:
                verify(page, base, password, start, day, result)
                result['passed'] = True
            except (AssertionError, Error, KeyError, IndexError) as exc:
                result['error_type'] = type(exc).__name__
                result['failed_line'] = traceback.extract_tb(exc.__traceback__)[-1].lineno
            finally:
                browser.close()
    path = out / 'result.json'
    path.write_text(json.dumps(result, indent=2) + '\n')
    print(path)
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
