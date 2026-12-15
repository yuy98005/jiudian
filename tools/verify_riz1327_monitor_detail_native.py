#!/usr/bin/env python3
"""RIZ-1327: verify native 2300 detail reads from a pinned sim checkout."""
import argparse
import hashlib
import json
import os
import re
import secrets
import socket
import subprocess
import sys
import tarfile
import time
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import parse_qs, urlsplit

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE = 'a28b0d331cd82455c577dd2bb769c71cdf2a4f13'
GAME = 2300
TARGET = 1300104
OTHER_OPTION = 1302100
CLOCK = datetime(2026, 12, 13, 3, 1, 10, tzinfo=timezone.utc)
DETAIL = '/Monitor/GetBetList'
LOGIN = '/Member/DoLogin'
SOURCES = ('daxin-frontend', 'shared')


def git(*args):
    return subprocess.check_output(['git', '-C', str(ROOT), *args])


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def api_path(url):
    path = re.sub(r'^/\(S\([^/]+\)\)', '', urlsplit(url).path).rstrip('/')
    return path.removeprefix('/g') if path.startswith('/g/') else path


def params(url):
    return {key.lower(): values for key, values in parse_qs(urlsplit(url).query).items()}


def seed(sim, work):
    period = sim.period_info(ts=CLOCK.timestamp(), game_id=GAME)
    assert not period['is_closed'] and period['close_cd'] > 60
    current, previous = period['period_no'], period['prev_no']

    def row(identity, money, game=GAME, bet_no=TARGET, period_no=current):
        return {'BetId': identity, 'GameId': game, 'BetNo': bet_no,
                'PeriodNo': period_no, 'BetMoney': money, 'Odds': 7.5,
                'HandicapName': 'A', 'Account': 'synthetic-member',
                'BetNoFullName': f'QA {bet_no}', 'BetTime': CLOCK.strftime('%F %T')}

    bets = [row(950000 + i, 5 * i) for i in range(1, 22)]
    bets += [row(960001, 999, bet_no=OTHER_OPTION), row(960002, 999, game=2301),
             row(960003, 999, period_no=previous)]
    Path(sim.BETS_FILE).write_text(json.dumps(bets), encoding='utf-8')

    password = secrets.token_hex(16)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private = work / 'source/shared/local_rsa_private.pem'
    with open(private, 'xb', opener=lambda path, flags: os.open(path, flags, 0o600)) as key_file:
        key_file.write(key.private_bytes(serialization.Encoding.PEM,
                                        serialization.PrivateFormat.PKCS8,
                                        serialization.NoEncryption()))
    account = 'synthetic-operator'
    Path(sim.STATE_FILE).write_text(json.dumps({
        'time_freeze_by_game': {str(GAME): CLOCK.timestamp()},
        'credit_reset_day': datetime.now(timezone.utc).strftime('%Y%m%d'),
        'operator_seed_version': sim._OPERATOR_SEED_VERSION,
        'operators': [{'Account': account, 'MemberId': 9101327,
                       'PasswordHash': sim._hash_local_password(password)}],
    }), encoding='utf-8')
    encrypted = key.public_key().encrypt(f'{account},{password}'.encode(), padding.PKCS1v15())
    return current, previous, bets, encrypted.hex()


def open_server(source, work):
    server_file = source / 'daxin-frontend/server.py'
    text = server_file.read_text(encoding='utf-8')
    hardcoded_import = "_sys.path.insert(0, '/opt/workspaces/other-project/shared')"
    assert text.count(hardcoded_import) == 1
    # Redirect only the legacy import in memory; leave all archived files untouched.
    namespace = {'__file__': str(server_file), '__name__': 'isolated_admin_fixture'}
    exec(compile(text.replace(hardcoded_import, f'_sys.path.insert(0, {str(source / "shared")!r})'),
                 str(server_file), 'exec'), namespace)
    sim = namespace['sim']
    assert Path(sim.__file__).resolve() == source / 'shared/sim.py'
    assert Path(sim.STATE_FILE) == work / 'state.json'
    assert Path(sim.BETS_FILE) == work / 'bets.json'
    assert sim.STATE_ISOLATED
    denied = []

    class ReadOnlyHandler(namespace['Handler']):
        def route(self, method):
            path = api_path(self.path)
            allowed = ((method == 'POST' and path == LOGIN)
                       or (method == 'GET' and (not namespace['is_api'](path)
                                               or path.rsplit('/', 1)[-1].startswith('Get'))))
            if not allowed:
                denied.append(method)
                self.send_error(405)
                return
            super().route(method)

        def send_error(self, code, message=None, explain=None):
            SimpleHTTPRequestHandler.send_error(self, code, message, explain)

    return namespace['ThreadingHTTPServer'](('127.0.0.1', 0), ReadOnlyHandler), sim, denied


def response_for(page, endpoint, click):
    with page.expect_response(lambda r: api_path(r.url) == endpoint
                              and r.request.method == 'GET') as pending:
        click()
    result = pending.value
    payload = result.json()
    assert result.status == 200 and payload['Status'] == 1, endpoint
    return result, payload['Data']


def check_detail(response, data, detail, bet_no, page, ids, count, total):
    query = params(response.url)
    assert query.get('action') == ['monitor.detail'] and query.get('betno') == [str(bet_no)]
    assert params(response.request.headers['referer']).get('gameid') == [str(GAME)]
    assert [entry['GameId'] for entry in data['GameList']] == [GAME]
    assert [item['BetId'] for item in data['BetList']] == ids
    assert (data['Condition']['PageIndex'], data['Condition']['PageSize']) == (page, 20)
    assert (data['RecordCount'], data['PageCount']) == (count, (count + 19) // 20)
    assert data['TotalBetMoney'] == data['TotalHoldMoney'] == total
    rows = detail.locator('tbody tr')
    expect(rows).to_have_count(len(ids))
    for column, key in ((1, 'BetId'), (3, 'BetNoFullName'), (5, 'MemberAccount'), (6, 'BetMoney')):
        values = [item[key] for item in data['BetList']]
        expect(rows.locator(f'td:nth-child({column})')).to_have_text([
            str(int(value)) if key == 'BetMoney' else str(value) for value in values])
    expect(detail.locator('tfoot td').nth(1)).to_have_text(str(total))
    expect(detail.locator('.pageindex')).to_have_text(str(page))
    return {'http': response.status, 'method': response.request.method, 'game': GAME,
            'bet_no': bet_no, 'page': page, 'page_size': 20, 'ids': ids,
            'record_count': count, 'total': total}


def browser_checks(origin, encrypted, current, report, out):
    with sync_playwright() as playwright, playwright.chromium.launch() as browser:
        context = browser.new_context(viewport={'width': 1650, 'height': 950},
                                      service_workers='block')
        report.update(browser=browser.version, page_errors=0, blocked_writes=0,
                      blocked_external=0, reads={})
        reads = report['reads']

        def guard(route):
            request = route.request
            if not request.url.startswith(origin + '/'):
                report['blocked_external'] += 1
                route.abort()
            elif request.method != 'GET':
                report['blocked_writes'] += 1
                route.abort()
            else:
                route.continue_()

        context.route('**/*', guard)
        page = context.new_page()
        page.on('pageerror', lambda _: report.update(page_errors=report['page_errors'] + 1))
        page.set_default_timeout(10000)
        report['stage'] = 'login'
        login = context.request.post(origin + LOGIN, form={'Info': encrypted}, max_redirects=0)
        assert login.ok and login.json()['Status'] == 1
        page.goto(origin + '/App/Index', wait_until='domcontentloaded')
        agreement = page.locator('.fn-agree:visible')
        if agreement.count():
            agreement.first.click()
        report['stage'] = 'game-entry'
        with page.expect_response(lambda r: api_path(r.url) == '/Company/RedirectToGame'
                                  and params(r.url).get('gameid') == [str(GAME)]) as redirect:
            page.locator(f'#lottery_list a.item[gameid="{GAME}"]').click()
        assert redirect.value.status == 302
        frame = page.frame_locator('#ifr_main')
        page.wait_for_function("""game => {
            const frame = document.querySelector('#ifr_main')?.contentWindow;
            return frame?.document.readyState === 'complete'
                && new URL(frame.location.href).searchParams.get('GameId') === String(game);
        }""", arg=GAME)
        report['stage'] = 'monitor-init'
        init, data = response_for(page, '/Monitor/GetPageInit',
                                  page.locator('#nav a[name="monitor"]').first.click)
        runtime = frame.locator('body').evaluate('() => [Global.GameId, Global.GameType]')
        assert runtime == [GAME, 4]
        main = data['MainData']
        assert str(main['CurrentPeriod']['PeriodNo']) == str(current)
        assert params(init.url).get('link') == ['zhengh'] and len(main['OddsData']) == 52
        panel = frame.locator('#monitor')
        expect(panel.locator('tr[name="betno"]')).to_have_count(52)
        reads['monitor_init'] = {'game': GAME, 'type': 4, 'link': 'zhengh',
                                 'period': str(current), 'odds_rows': 52}
        detail = frame.locator('#betdetail')
        dialog = frame.locator('.layui-layer').filter(has=detail)
        first = list(range(950001, 950021))
        pager = detail.locator('#pagination_betlist')

        def row_click(bet_no):
            panel.locator(f'tr[name="betno"][id="{bet_no}"] a.fn-view-detail').click()

        for name, click, option, index, ids, count, total in (
                ('page_1', lambda: row_click(TARGET), TARGET, 1, first, 21, 1155),
                ('page_2', pager.locator('.btn-next').click, TARGET, 2, [950021], 21, 1155),
                ('back_page_1', pager.locator('.btn-prev').click, TARGET, 1, first, 21, 1155),
                ('other_option', lambda: row_click(OTHER_OPTION), OTHER_OPTION, 1, [960001], 1, 999)):
            report['stage'] = name
            reply, data = response_for(page, DETAIL, click)
            expect(dialog).to_be_visible()
            reads[name] = check_detail(reply, data, detail, option, index, ids, count, total)
            if name != 'back_page_1':
                dialog.screenshot(path=out / f'{name}.png')
            if name in ('back_page_1', 'other_option'):
                dialog.locator('.layui-layer-close').click()
                expect(detail).not_to_be_visible()
                expect(panel.locator('tr[name="betno"]')).to_have_count(52)
                active_tab = panel.locator('.subnav a.on')
                expect(active_tab).to_have_attribute('href', '#!monitor')
                expect(active_tab).to_contain_text('\u6574\u5408')
                reads[name]['returned_to_monitor'] = True
        assert not report['page_errors'] and not report['blocked_writes']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path, help='New evidence directory outside the source snapshot')
    args = parser.parse_args()
    if not __debug__:
        parser.error('assertions must be enabled')
    if {name for _, name in socket.if_nameindex()} != {'lo'}:
        parser.error('requires a private loopback-only network namespace')
    head = git('rev-parse', 'HEAD').decode().strip()
    driver = Path(__file__).resolve()
    if git('show', f'HEAD:tools/{driver.name}') != driver.read_bytes():
        parser.error('run the committed driver, not working-tree changes')
    tree = git('rev-parse', *(f'{head}:{path}' for path in SOURCES))
    if tree != git('rev-parse', *(f'{BASE}:{path}' for path in SOURCES)):
        parser.error('product trees differ from the approved base')
    args.out.mkdir()
    report = {'ticket': 'RIZ-1327', 'base': BASE, 'revision': head, 'passed': False,
              'source_trees': dict(zip(SOURCES, tree.decode().splitlines())),
              'driver_sha256': digest(driver), 'clock_utc': CLOCK.isoformat(),
              'network': 'loopback-only', 'fixture': 'synthetic, native sim reads'}
    try:
        with TemporaryDirectory(prefix='riz1327-') as raw:
            work = Path(raw)
            source = work / 'source'
            source.mkdir()
            with subprocess.Popen(['git', '-C', str(ROOT), 'archive', head, *SOURCES],
                                  stdout=subprocess.PIPE) as archive:
                with tarfile.open(fileobj=archive.stdout, mode='r|') as files:
                    files.extractall(source, filter='data')
                assert archive.wait() == 0
            report['source_sha256'] = {
                name: digest(source / name)
                for name in ('daxin-frontend/server.py', 'shared/sim.py',
                             'daxin-frontend/webroot/g/Htmls/Monitor/betdetail.html')
            }
            os.environ.update(TZ='UTC', DAXIN_STATE_FILE=str(work / 'state.json'),
                              DAXIN_BETS_FILE=str(work / 'bets.json'),
                              DAXIN_STATE_ISOLATED='1', DAXIN_DRAW_SOURCE='sim')
            time.tzset()
            server, sim, denied = open_server(source, work)
            with server:
                current, previous, bets, encrypted = seed(sim, work)
                report['periods'] = {'current': current, 'previous': previous}
                (args.out / 'synthetic-bets.json').write_text(json.dumps(bets, indent=2) + '\n',
                                                              encoding='utf-8')
                before = digest(Path(sim.BETS_FILE))
                worker = Thread(target=server.serve_forever, daemon=True)
                worker.start()
                try:
                    browser_checks(f'http://127.0.0.1:{server.server_port}', encrypted,
                                   current, report, args.out)
                finally:
                    server.shutdown()
                    worker.join()
                    report['server_denied_methods'] = denied
                    report['bets_unchanged'] = before == digest(Path(sim.BETS_FILE))
                assert not denied and report['bets_unchanged']
            report.pop('stage')
            report['passed'] = True
    except Exception as exc:
        report['error'] = type(exc).__name__
        raise
    finally:
        (args.out / 'result.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
