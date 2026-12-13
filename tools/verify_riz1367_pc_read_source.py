#!/usr/bin/env python3
"""Run with tools/run_loopback.py against an isolated member sim and a Go HTTP stub."""

import argparse
import datetime
import importlib.util
import json
import os
import tempfile
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
ACCOUNT, MEMBER_ID, GAME_ID = 'riz1367_synthetic', 910367, 2001
SIM_BET_ID, GO_BET_ID = 91367001, 91367002
API = '/api/internal/member/'
LEDGER_ERROR = {'Status': 2, 'Data': '会员账本暂不可用'}


@contextmanager
def serve(handler):
    with ThreadingHTTPServer(('127.0.0.1', 0), handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield f'http://127.0.0.1:{server.server_port}'
        finally:
            server.shutdown()


def verify(fixture, result):
    today = datetime.date.today().isoformat()
    calls = []
    mode = 'go_empty'
    remote_row = {'Date': today, 'BetCount': 2, 'BetMoney': 19, 'WaterMoney': 1, 'ProfitMoney': 3}
    detail_row = {'BetId': GO_BET_ID, 'BetMoney': 19}

    class GoStub(BaseHTTPRequestHandler):
        def do_GET(self):
            url = urlsplit(self.path)
            params = parse_qs(url.query)
            calls.append({'path': url.path, 'query': params})
            assert params['account'] == [ACCOUNT]
            source = 'sim' if mode == 'policy_miss' else 'go'
            status = 200
            if url.path == API + 'read-source':
                data = {'Source': source}
            elif url.path == API + 'ledger':
                status = 503 if mode.endswith('_failure') else 200
                data = {'Credit': 23, 'Balance': 17, 'Days': [remote_row]} if mode == 'go_nonempty' else {
                    'Credit': 0, 'Balance': 0, 'Days': [],
                }
            elif url.path == API + 'ledger/detail':
                status = 503 if mode.endswith('_failure') else 200
                rows = [detail_row] if mode == 'go_nonempty' else []
                data = {'DataList': rows, 'RecordCount': len(rows)}
            else:
                status, data = 404, None
            self.send_response(status)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({'Status': 1 if status == 200 else 2, 'Data': data}).encode())

        def log_message(self, *_args):
            pass

    state, bets = fixture / 'state.json', fixture / 'bets.json'
    state.write_text(json.dumps({'credit_reset_day': time.strftime('%Y%m%d'), 'agent_accounts': [
        {'MemberId': MEMBER_ID, 'MemberLevel': 11, 'Account': ACCOUNT, 'CustomAccount': ACCOUNT,
         'Nickname': 'RIZ1367 fixture', 'Credit': 41, 'Balance': 29, 'ReturnWaterDone': True,
         'OtpDone': True, 'AgreementDone': True, 'CustomDone': True},
        {'MemberId': 4327489, 'MemberLevel': 2, 'Account': 'synthetic_parent'},
    ]}))
    bets.write_text('[]')
    for key in tuple(os.environ):
        if key.startswith('DAXIN_') or key.lower().endswith('_proxy'):
            del os.environ[key]

    with serve(GoStub) as go:
        os.environ.update(DAXIN_STATE_FILE=str(state), DAXIN_BETS_FILE=str(bets),
                          DAXIN_ISOLATE_STATE='1', DAXIN_SESSION_BRIDGE_SECRET='synthetic-test-only',
                          DAXIN_GO_READ_SOURCE='1', DAXIN_GO_LEDGER_BASE=go)
        spec = importlib.util.spec_from_file_location('riz1367_member', ROOT / 'daxin-member/server.py')
        server = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(server)
        sim = server.sim
        assert sim.STATE_ISOLATED and Path(sim.STATE_FILE) == state and Path(sim.BETS_FILE) == bets
        period = sim.period_info(time.time() + 86400, game_id=GAME_ID)['period_no']
        bets.write_text(json.dumps([{
            'MemberId': MEMBER_ID, 'Account': ACCOUNT, 'GameId': GAME_ID, 'BetId': SIM_BET_ID,
            'BetNo': 200201, 'BetNoName': 'RIZ1367 marker', 'BetNoFullName': 'RIZ1367 marker',
            'PeriodNo': period, 'BetTime': today + ' 12:00:00', 'BetMoney': 7, 'Odds': 2.0,
            'SettleStatus': 0, 'IsPackage': True, 'PackageCount': 1,
        }]))
        original = bets.read_bytes()
        cookie = server.entry_security.issue_member_session(MEMBER_ID, sim.session_create(MEMBER_ID, 'member'))

        class Member(server.Handler):
            def log_message(self, *_args):
                pass

            def send_error(self, code, message=None, explain=None):
                # Avoid the member handler's global 404 log in an isolated test.
                BaseHTTPRequestHandler.send_error(self, code, message, explain)

            def handle(self):
                try:
                    super().handle()
                except (BrokenPipeError, ConnectionResetError):
                    pass

        with serve(Member) as origin, sync_playwright() as pw, pw.chromium.launch() as browser:
            denied = []

            def guard(route):
                if route.request.url.startswith(origin + '/') and route.request.method == 'GET':
                    return route.continue_()
                denied.append(route.request.method)
                return route.abort()

            def start_page(context):
                context.route('**/*', guard)
                context.add_cookies([{'name': 'daxin_agent_memberid', 'value': cookie, 'url': origin}])
                page = context.new_page()
                page.set_default_timeout(8000)
                return page

            def check_unavailable(response, observed):
                payload = response.json()
                observed.update(goRequests=calls[:], http=response.status, status=payload['Status'])
                assert any(c['path'] == API + 'ledger' for c in calls)
                assert response.status == 503 and payload == LEDGER_ERROR
                assert response.headers['cache-control'] == 'no-store'

            with browser.new_context(viewport={'width': 1450, 'height': 930}, service_workers='block') as context:
                page = start_page(context)
                frame = page.frame_locator('#ifr_main')

                def hear(path, action):
                    with page.expect_response(lambda r: urlsplit(r.url).path.endswith(path)) as pending:
                        action()
                    return pending.value

                def nav(name):
                    page.locator(f'#nav a[href="#!{name}"]').click()

                def select_history():
                    frame.locator(f'#history #game_list .item[id="{GAME_ID}"]').click()

                for mode, wallet, weekly, detail_ids in (
                    ('go_empty', (0, 0), (0, 0, 0, 0), []),
                    ('go_nonempty', (23, 17), (2, 19, 1, 3), [GO_BET_ID]),
                    ('policy_miss', (41, 29), (1, 7, 0, 0), [SIM_BET_ID]),
                    ('lenient_failure', (41, 29), (1, 7, 0, 0), [SIM_BET_ID]),
                ):
                    sim._GO_LEDGER_CACHE.clear()
                    sim._GO_READ_SOURCE_CACHE.clear()
                    calls.clear()
                    case = result['cases'][mode] = {}
                    action = page.reload if mode != 'go_empty' else lambda: page.goto(origin + '/App/Index')
                    home = hear('/Member/MemberInfo', action).json()['Data']
                    assert (home['Credit'], home['Balance']) == wallet and home['BetMoney'] == 7
                    assert [row['BetNoFullName'] for row in home['BetData']] == ['RIZ1367 marker']
                    for key, value in zip(('Credit', 'Balance', 'BetMoney'), (*wallet, 7)):
                        expect(frame.locator('#' + key)).to_have_text(str(value))
                    expect(frame.get_by_text('RIZ1367 marker', exact=True)).to_be_visible()
                    info = hear('/App/GetPersonalInfo', lambda: nav('info')).json()['Data']
                    assert (info['Account'], info['Credit'], info['Balance']) == (ACCOUNT, *wallet)
                    expect(frame.locator('#info tr').filter(has_text=ACCOUNT).locator('td').last).to_have_text(str(wallet[0]))
                    hear('/App/GetHistory', lambda: nav('history'))
                    history = hear('/App/GetHistory', select_history)
                    assert parse_qs(urlsplit(history.url).query)['gameid'] == [str(GAME_ID)]
                    rows = history.json()['Data']['BetHistory']
                    keys = ('BetCount', 'BetMoney', 'WaterMoney', 'ProfitMoney')
                    assert len(rows) == 16 and tuple(rows[-1][key] for key in keys) == weekly
                    assert tuple(sum(r[key] for r in rows if r['Date']) for key in keys) == weekly
                    expect(frame.get_by_text('本周', exact=True).locator('xpath=ancestor::tr/td').nth(1)).to_have_text(str(weekly[0]))
                    case.update(wallet=wallet, simUnsettled=7, simRecentRows=1, weekly=weekly,
                                pageReloaded=mode != 'go_empty')
                    detail_path = (f'/Member/GetBetDateDetail?date={today}&gameid={GAME_ID}'
                                   f'&SettleStatus=0&period={period}')
                    detail = page.evaluate('async path => (await fetch(path)).json()', detail_path)
                    ids = [row['BetId'] for row in detail['Data']['DataList'] if row.get('BetId')]
                    assert detail['Data']['RecordCount'] == len(detail_ids) and ids == detail_ids
                    case['historyDetail'] = {'request': detail_path, 'betIds': ids}
                    case['goRequests'] = calls[:]
                    assert calls and calls[0]['path'] == API + 'read-source'
                    assert all(c['path'] == API + 'read-source' for c in calls) == (mode == 'policy_miss')
                    if mode != 'policy_miss':
                        assert any(c['path'] == API + 'ledger' and 'game_id' not in c['query'] for c in calls)
                        assert any(c['path'] == API + 'ledger/detail' and c['query']['game_id'] == [str(GAME_ID)] for c in calls)
                    if mode == 'go_empty':
                        calls.clear()
                        status = hear('/App/GetBetDetails', lambda: nav('betdetail')).json()['Data']
                        assert [row['BetId'] for row in status['BetDetails']] == [SIM_BET_ID]
                        expect(frame.locator('#dataListTbody').get_by_text(str(SIM_BET_ID), exact=True)).to_be_visible()
                        package = hear('/App/GetPackageBets', lambda: frame.locator('body').evaluate(
                            "() => { location.hash = '!betpackagelist'; }")).json()['Data']
                        assert [row['BetId'] for row in package['Bets']] == [SIM_BET_ID] and not calls
                        case.update(simStatusBetIds=[SIM_BET_ID], simPackageBetIds=[SIM_BET_ID])

                nav('betdetail')
                expect(frame.locator('#dataListTbody').get_by_text(str(SIM_BET_ID), exact=True)).to_be_visible()
                mode = 'strict_failure'
                os.environ['DAXIN_GO_LEDGER_STRICT'] = '1'
                sim._GO_LEDGER_CACHE.clear()
                calls.clear()
                response = hear('/App/GetHistory', lambda: nav('history'))
                result['strictFailure'] = {'PC': {}}
                check_unavailable(response, result['strictFailure']['PC'])

            with pw.webkit.launch() as webkit:
                for layout in ('Layout_1', 'Layout_2'):
                    mode = 'go_empty'
                    with webkit.new_context(viewport={'width': 375, 'height': 667}, is_mobile=True,
                                            has_touch=True, service_workers='block') as context:
                        page = start_page(context)
                        frame = page.frame_locator('#ifr_main')
                        menu = frame.locator('.ico_menu:visible')
                        popup = page.locator('.van-popup.nav:visible')
                        report = frame.locator('.weekstat')
                        rows = report.locator('.bdd .van-row')
                        error = report.get_by_role('alert')
                        shell = page.locator('#app')

                        def ensure_layout():
                            expect(menu).to_be_visible()
                            if layout == 'Layout_2' and shell.get_attribute('class') != layout:
                                menu.tap()
                                popup.get_by_text('盘面切换', exact=True).tap()
                                page.touchscreen.tap(356, 300)
                                expect(popup).to_have_count(0)
                            expect(shell).to_have_class(layout)

                        def history_response(action):
                            with page.expect_response(lambda r: urlsplit(r.url).path.endswith('/App/GetHistory')) as pending:
                                action()
                            return pending.value

                        def visit_history():
                            menu.tap()
                            return history_response(lambda: popup.get_by_text('两周报表', exact=True).tap())

                        def check_error():
                            expect(error).to_have_text('历史查询失败，请重试')
                            expect(error).to_be_visible()
                            expect(rows).to_have_count(0)

                        page.goto(origin + f'/H5/App/Index?GameId={GAME_ID}')
                        ensure_layout()
                        os.environ.pop('DAXIN_GO_LEDGER_STRICT')
                        mode = 'lenient_failure'
                        sim._GO_LEDGER_CACHE.clear()
                        initial = visit_history()
                        assert initial.json()['Data']['BetHistory'][-1]['BetMoney'] == 7
                        expect(rows.last).to_contain_text('7')
                        expect(error).to_have_count(0)

                        mode = 'strict_failure'
                        os.environ['DAXIN_GO_LEDGER_STRICT'] = '1'
                        sim._GO_LEDGER_CACHE.clear()
                        calls.clear()
                        result['strictFailure'][layout] = {}
                        observed = result['strictFailure'][layout]
                        report.get_by_text('全部彩种', exact=True).tap()
                        filtered = history_response(lambda: frame.locator('.van-dropdown-item:visible')
                                                    .get_by_text('英国赛车', exact=True).tap())
                        assert parse_qs(urlsplit(filtered.url).query)['gameid'] == [str(GAME_ID)]
                        check_unavailable(filtered, observed)
                        check_error()
                        observed.update(failedFilter=GAME_ID, staleRows=0, filterErrorVisible=True)

                        page.reload()
                        ensure_layout()
                        calls.clear()
                        check_unavailable(visit_history(), observed.setdefault('failedFirstLoad', {}))
                        check_error()
                        observed['failedFirstLoad']['errorVisible'] = True

                        mode = 'go_empty'
                        sim._GO_LEDGER_CACHE.clear()
                        page.reload()
                        ensure_layout()
                        recovered = visit_history()
                        assert recovered.ok and all(row['BetCount'] == row['BetMoney'] == 0
                                                    for row in recovered.json()['Data']['BetHistory'])
                        expect(rows).to_have_count(8)
                        expect(rows.last.locator('.van-col').nth(2)).to_have_text('0')
                        expect(error).to_have_count(0)
                        observed['refreshRecoveredZeroRows'] = rows.count()

            assert bets.read_bytes() == original and not denied
            result.update(simBetsUnchanged=True, deniedBrowserRequests=len(denied))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = {'syntheticAccount': ACCOUNT, 'game': GAME_ID, 'cases': {}, 'complete': False}
    try:
        with tempfile.TemporaryDirectory(prefix='riz1367-pc-') as tmp:
            verify(Path(tmp), result)
        result['complete'] = True
    finally:
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
