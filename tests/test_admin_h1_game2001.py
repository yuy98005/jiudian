"""Exercise the real browser capture callbacks against a private admin sim."""

import json
from pathlib import Path
import select
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from capture_real_admin_h1 import run_session, write_result

ACCOUNT = 'synthetic-game-account'
PRIVATE = 'synthetic-private-row'
AGENT = '998800010001'

# Use native login, game templates and stat APIs. Only the missing role and
# log classification/filter data are supplied by this private server fixture.
CHILD = r"""
import json
import sys
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
import server

sim = server.sim
mode, account, private, agent = sys.argv[1:]
level = -1 if mode == 'detail-visible' else 1
day = (date.today() - timedelta(days=2)).isoformat()
period = str(sim.api_systemlog_data_periods({'Date': [day]}, 2001)['Data']['Periods'][0])
current = sim.period_info(game_id=2001)
state = {
    'credit_reset_day': date.today().strftime('%Y%m%d'),
    'time_freeze_by_game': {'2001': current['period_start'] + 60},
    'operator_seed_version': sim._OPERATOR_SEED_VERSION,
    'operators': [{'MemberId': 998800, 'Account': account, 'PasswordHash': sim._hash_local_password('x')}],
}
bets = [
    {'GameId': 2001, 'PeriodNo': current['period_no'], 'BetId': 998811, 'BetNo': 201101,
     'IsSell': True, 'BetMoney': 10, 'Odds': 2, 'Account': private},
]
Path(sim.STATE_FILE).write_text(json.dumps(state))
Path(sim.BETS_FILE).write_text(json.dumps(bets))

class Fixture(server.Handler):
    def send_error(self, code, message=None, explain=None):
        server.SimpleHTTPRequestHandler.send_error(self, code, message, explain)

    def route(self, method):
        path = urlsplit(self.path).path
        with open(Path(sim.STATE_FILE).with_name('requests'), 'a') as stream:
            print(method, path, file=stream)
        if mode == 'redirect-denied' and path.rstrip('/') == '/Company/RedirectToGame':
            self.send_response(302)
            self.send_header('Location', '/Stat/RestoreCompanyOuterBet')
            self.end_headers()
            return
        if method == 'POST' and path not in ('/Member/GetLoginNonce', '/Member/DoLogin', '/Member/Logout'):
            self.send_error(405)
            return
        super().route(method)

    def send_html(self, rel):
        if rel != '_pages/game_index.html' or level != -1:
            return super().send_html(rel)
        body = (Path(server.ROOT) / rel).read_text().replace('Level: 1,', 'Level: -1,', 1).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def mock_api(self, path, query, body):
        endpoint = path.lower().rstrip('/').removeprefix('/g')
        if endpoint == '/systemlog/getallowadjustoddssubcompany':
            self.send_json(sim.resp({'List': [{'SubcompanyId': agent, 'SubcompanyName': private}]}))
            return
        company = endpoint == '/systemlog/getoddschangedata'
        if company or endpoint == '/systemlog/getsubcompanyadjustoddsdata':
            q = {k.lower(): v[0] for k, v in query.items()}
            cohort = q.get('date') == day and q.get('period') == period and q.get('markettype') == '2001'
            ids = [1] if company else [2, 3]
            if not cohort or (company and mode == 'log-empty'):
                ids = []
            if not company and q.get('subcompanyid') and mode != 'log-ignored':
                ids = [2] if q['subcompanyid'] == agent and cohort else []
            rows = [{'Id': i, 'CreatedTimeString': day, 'PeriodNo': period, 'OperatorAccount': private,
                     'HandicapBelong': private, 'BetNoName': private, 'BeforeValue': 1, 'AfterValue': 2,
                     'ChangeValue': 1, 'HandicapName': 'A'} for i in ids]
            self.send_json(sim.resp({'Details': rows, 'RecordCount': len(rows),
                                    'PageIndex': 1, 'PageSize': 30, 'PageCount': 1}))
            return
        super().mock_api(path, query, body)

with server.ThreadingHTTPServer(('127.0.0.1', 0), Fixture) as http:
    print(json.dumps([http.server_port, day, period]), flush=True)
    http.serve_forever()
"""


class GameCaptureTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if {name for _, name in socket.if_nameindex()} != {'lo'}:
            raise unittest.SkipTest('run in a loopback-only network namespace')
        playwright = sync_playwright().start()
        cls.addClassCleanup(playwright.stop)
        cls.browser = playwright.chromium.launch(headless=True, args=['--disable-background-networking'])
        cls.addClassCleanup(cls.browser.close)

    def capture(self, fixture, game_scope, *, expect_block=False):
        with TemporaryDirectory(prefix='riz1288-h1-game-') as tmp:
            tmp = Path(tmp)
            env = {'DAXIN_STATE_FILE': str(tmp / 'state.json'), 'DAXIN_BETS_FILE': str(tmp / 'bets.json'),
                   'DAXIN_STATE_ISOLATED': '1', 'DAXIN_DRAW_SOURCE': 'sim'}
            with subprocess.Popen([sys.executable, '-c', CHILD, fixture, ACCOUNT, PRIVATE, AGENT],
                                  cwd=ROOT / 'daxin-frontend', env=env, stdout=subprocess.PIPE,
                                  text=True) as child:
                try:
                    self.assertTrue(select.select([child.stdout], [], [], 10)[0])
                    port, day, period = json.loads(child.stdout.readline())
                    before = (tmp / 'bets.json').read_bytes()
                    url = f'http://127.0.0.1:{port}/Member/Login?trace=synthetic-query-canary'
                    result = run_session(self.browser, url, ACCOUNT, 'x', (day, period, '2001', AGENT),
                                         timeout_ms=5000, game_scope=game_scope, local_sim=True)
                finally:
                    child.terminate()
                    child.wait(timeout=5)
            self.assertEqual(before, (tmp / 'bets.json').read_bytes())
            requests = (tmp / 'requests').read_text().splitlines()
            self.assertEqual([line for line in requests if line.startswith('POST ')],
                             ['POST /Member/Logout'], result)
            self.assertEqual(requests.count('GET /Member/DoLogin'), 1, result)
            self.assertNotIn('GET /Stat/RestoreCompanyOuterBet', requests)
            evidence = write_result(tmp, result)
            for sentinel in (ACCOUNT, PRIVATE, AGENT, url, day, period, 'synthetic-query-canary'):
                self.assertNotIn(sentinel, evidence)
            self.assertEqual(result['logout'], 'http_ok', result)
            self.assertEqual(bool(result['blocked_requests']), expect_block, result)
            self.assertEqual(result['page_errors'], 0, result)
            return result

    def test_visible_detail_opens_and_returns(self):
        result = self.capture('detail-visible', 'deposit-detail')
        self.assertTrue(result['passed'], result)
        self.assertTrue(result['entry_visible'])
        self.assertEqual(result['rows'][1]['data_rows'], 1)
        self.assertTrue(result['returned_to_same_period'])

    def test_hidden_detail_is_not_forced(self):
        result = self.capture('detail-hidden', 'deposit-detail')
        self.assertEqual(result['state'], 'detail_not_visible', result)
        self.assertFalse(result['passed'])
        self.assertNotIn('deposit_detail', [r['endpoint'] for r in result['responses']])

    def test_log_category_and_agent_filter(self):
        result = self.capture('log-populated', 'operation-log')
        self.assertTrue(result['passed'], result)
        self.assertEqual([row['records'] for row in result['rows'] if 'records' in row], [1, 2, 1])
        self.assertTrue(result['filtered_rows_match_baseline'])

    def test_log_missing_sample_does_not_pass(self):
        result = self.capture('log-empty', 'operation-log')
        self.assertEqual(result['state'], 'nonempty_sample_missing', result)
        self.assertFalse(result['passed'])

    def test_log_ignored_filter_does_not_pass(self):
        result = self.capture('log-ignored', 'operation-log')
        self.assertEqual(result['state'], 'filter_not_demonstrated', result)
        self.assertFalse(result['passed'])

    def test_game_redirect_cannot_reach_unapproved_read(self):
        result = self.capture('redirect-denied', 'deposit-detail', expect_block=True)
        self.assertFalse(result['passed'])
