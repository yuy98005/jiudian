#!/usr/bin/env python3
"""Observe the admin 2001 monitor's read-only A/B/A handicap selection."""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
from threading import Thread
import time
import traceback
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
BASE = '090384e694788e43d540ccbfda1d835a4ed6cb8f'
CLOCK = datetime(2026, 12, 13, 12, 2, tzinfo=timezone.utc)
VIEWPORT = {'width': 1650, 'height': 980}
GAME = 2001
BET_NO = 200201
INIT = '/Monitor/GetPageInit'
REFRESH = '/Monitor/GetPageRefresh'


def endpoint(url):
    path = re.sub(r'^/\(S\([^/]+\)\)', '', urlsplit(url).path).rstrip('/')
    return path.removeprefix('/g') if path.startswith('/g/') else path


def handicap(url):
    query = parse_qs(urlsplit(url).query)
    return next((values[0] for name, values in query.items() if name.lower() == 'handicapid'), None)


def read_matches(response, paths, board=None):
    request = response.request
    return (request.method == 'GET' and endpoint(request.url) in paths
            and (board is None or handicap(request.url) == board))


def capture(origin, out, report):
    def guard(route):
        request = route.request
        if not request.url.startswith(origin + '/'):
            report['external_blocked'] += 1
        elif request.method != 'GET':
            report['writes_blocked'] += 1
        else:
            route.continue_()
            return
        route.abort()

    def check(reply, board, dom_group=None):
        payload = reply.json()
        step = {'selected': board, 'request_handicap': handicap(reply.url),
                'endpoint': endpoint(reply.url), 'http': reply.status, 'api_status': payload['Status']}
        report['steps'].append(step)
        assert reply.ok and payload['Status'] == 1
        data = payload['Data']
        period = data['MainData']['CurrentPeriod']
        assert (period['PeriodNo'], period['PeriodStatus'], period['IsOpened'], period['IsClosed']) == (
            int(report['period']), 1, True, False)
        assert data['Level'] == {INIT: 1, REFRESH: 0}[step['endpoint']]
        expect(selector).to_have_value(board)
        expect(selector.locator('option:checked')).to_have_text(('A' if board == '1' else 'B') + '\u76d8')
        expect(active_tab).to_contain_text('\u51a0\u4e9a\u548c')
        if dom_group is not None:
            assert active_tab.get_attribute('href') == dom_group
        odds = next(item for item in data['MainData']['OddsData'] if item['BetNo'] == BET_NO)
        expect(row.locator('.TotalMoney')).to_have_text(str(int(odds['TotalMoney'])))
        expect(active_tab.locator('.summoney')).to_have_text(str(int(data['MainData']['SumMoney'][0])))
        assert float(row.locator('.Odds').inner_text().replace(',', '')) == float(odds['Odds'])
        step.update(level=data['Level'], period_status=period['PeriodStatus'], row_total=odds['TotalMoney'],
                    row_odds=odds['Odds'], tab_totals=data['MainData']['SumMoney'], dom_matches_row=True)

    with sync_playwright() as playwright, playwright.chromium.launch() as browser:
        report['chromium'] = browser.version
        context = browser.new_context(viewport=VIEWPORT, service_workers='block')
        context.route('**/*', guard)
        page = context.new_page()
        page.set_default_timeout(8000)
        page.on('pageerror', lambda _: report.__setitem__('page_errors', report['page_errors'] + 1))
        try:
            page.goto(origin + '/App/Index', wait_until='domcontentloaded')
            page.wait_for_function("""() => {
                const frame = document.querySelector('#ifr_main')?.contentWindow;
                return frame?.Global?.GameId == 2001 && frame.document.readyState === 'complete';
            }""")
            with page.expect_response(lambda reply: read_matches(reply, {INIT})) as pending:
                page.locator('#nav a[name="monitor"]').first.click()
            frame = page.frame_locator('#ifr_main')
            monitor = frame.locator('#monitor')
            selector = monitor.locator('select[name="handicapId"]')
            row = monitor.locator(f'tr[name="betno"][id="{BET_NO}"]')
            active_tab = monitor.locator('.subnav a.on')
            check(pending.value, '1')
            tab = active_tab.get_attribute('href')
            assert tab
            for board in ('2', '1'):
                with page.expect_response(lambda reply: read_matches(reply, {INIT, REFRESH}, board)) as pending:
                    selector.select_option(board)
                check(pending.value, board, tab)
                selector.screenshot(path=out / f'handicap-{board}.png')
            report['same_native_amount_on_both_selections'] = (
                report['steps'][1]['row_total'] == report['steps'][2]['row_total'])
            with page.expect_response(lambda reply: read_matches(reply, {'/Monitor/GetBetList'})) as pending:
                row.locator('a.fn-view-detail').click()
            reply = pending.value
            assert parse_qs(urlsplit(reply.url).query)['action'] == ['monitor.detail']
            payload = reply.json()
            assert reply.ok and payload['Status'] == 1
            detail = payload['Data']
            report['detail'] = {'count': detail['RecordCount'], 'total': detail['TotalBetMoney'],
                                'level': detail['CurrentMemberLevel']}
            assert report['detail'] == {'count': 2, 'total': 50, 'level': 1}
            assert detail['TotalBetMoney'] == report['steps'][-1]['row_total']
            assert sorted(item['BetId'] for item in detail['BetList']) == [1, 2]
            dialog = frame.locator('.layui-layer').filter(has=frame.locator('#betdetail'))
            expect(dialog.locator('#bd_betdetail table')).to_be_visible()
            dialog.locator('.layui-layer-close').click()
            expect(dialog).not_to_be_visible()
            expect(selector).to_have_value('1')
            expect(row.locator('.TotalMoney')).to_have_text('50')
            report['detail_returned'] = True
        finally:
            context.close()


def run_snapshot(out, report):
    with TemporaryDirectory(prefix='riz1278-monitor-') as directory:
        root = Path(directory)
        with subprocess.Popen(['git', '-C', str(ROOT), 'archive', BASE, 'daxin-frontend', 'shared'],
                              stdout=subprocess.PIPE) as archive:
            with tarfile.open(fileobj=archive.stdout, mode='r|') as stream:
                stream.extractall(root, filter='data')
            assert archive.wait() == 0
        state, bets = root / 'state.json', root / 'bets.json'
        state.write_text(json.dumps({'time_freeze_by_game': {str(GAME): CLOCK.timestamp()},
                                    'credit_reset_day': datetime.now(timezone.utc).strftime('%Y%m%d')}))
        bets.write_text('[]')
        os.environ.update(TZ='UTC', DAXIN_STATE_FILE=str(state), DAXIN_BETS_FILE=str(bets),
                          DAXIN_STATE_ISOLATED='1', DAXIN_DRAW_SOURCE='sim')
        time.tzset()
        sys.path.insert(0, str(root / 'daxin-frontend'))
        import server
        sim = server.sim
        assert Path(sim.__file__).resolve() == root / 'shared/sim.py'
        assert sim.STATE_ISOLATED and (Path(sim.STATE_FILE), Path(sim.BETS_FILE)) == (state, bets)
        period = sim.period_info(game_id=GAME)
        assert not period['is_closed'] and period['close_cd'] > 60
        report.update(period=period['period_no'], close_countdown=period['close_cd'],
                      synthetic_stakes={'A': 13, 'B': 37})
        rows = [{'GameId': GAME, 'PeriodNo': period['period_no'], 'BetNo': BET_NO,
                 'BetId': board, 'HandicapId': board, 'HandicapName': name, 'BetMoney': amount,
                 'BetTime': '2026-12-13 12:01:50', 'Account': 'synthetic', 'Odds': 2}
                for board, (name, amount) in enumerate(report['synthetic_stakes'].items(), 1)]
        rows.extend([dict(rows[0], BetId=3, BetMoney=90, IsCancel=True),
                     dict(rows[0], BetId=4, GameId=2002),
                     dict(rows[0], BetId=5, PeriodNo=period['prev_no'])])
        seed = json.dumps(rows)
        bets.write_text(seed)

        class ReadOnly(server.Handler):
            def route(self, method):
                target = endpoint(self.path)
                if method != 'GET' or (server.is_api(target)
                                       and not target.rsplit('/', 1)[-1].startswith('Get')):
                    report['server_denied'] += 1
                    self.send_error(405)
                    return
                super().route(method)

            def send_error(self, code, message=None, explain=None):
                server.SimpleHTTPRequestHandler.send_error(self, code, message, explain)

        with server.ThreadingHTTPServer(('127.0.0.1', 0), ReadOnly) as http:
            thread = Thread(target=http.serve_forever, daemon=True)
            thread.start()
            try:
                capture(f'http://127.0.0.1:{http.server_port}', out, report)
            finally:
                http.shutdown()
                thread.join()
                report['bets_unchanged'] = bets.read_text() == seed
        assert report['bets_unchanged'] and not any(report[key] for key in (
            'external_blocked', 'writes_blocked', 'server_denied', 'page_errors'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    out = parser.parse_args().output
    if not __debug__ or {name for _, name in socket.if_nameindex()} != {'lo'}:
        parser.error('use tools/run_loopback.py with assertions enabled')
    if any(key.startswith(('DAXIN_', 'PYTHONPATH')) for key in os.environ):
        parser.error('use a clean environment')
    out.mkdir()
    report = {'issue': 'RIZ-1278', 'base': BASE, 'passed': False, 'game': GAME,
              'clock_utc': CLOCK.isoformat(), 'viewport': VIEWPORT, 'network': 'loopback-only',
              'driver_sha256': sha256(Path(__file__).read_bytes()).hexdigest(),
              'external_blocked': 0, 'writes_blocked': 0, 'server_denied': 0, 'page_errors': 0, 'steps': []}
    try:
        run_snapshot(out, report)
        report['passed'] = True
    except Exception as error:
        report['error'] = type(error).__name__
        report['driver_line'] = next(frame.lineno for frame in reversed(traceback.extract_tb(error.__traceback__))
                                     if frame.filename == __file__)
    finally:
        (out / 'result.json').write_text(json.dumps(report, indent=2) + '\n')
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
