"""DB-driven read source: the policy table decides, not env allowlists."""

import json
import os
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import daxin_test_isolation
import sim


class Stub(BaseHTTPRequestHandler):
    source = 'go'
    quote_odds = 6.8
    include_handicap = True
    balance = 88.5

    def do_GET(self):
        path = self.path.split('?')[0]
        if path.endswith('/read-source'):
            body = {'Status': 1, 'Data': {'Source': Stub.source, 'PolicyId': 1,
                                          'Policy': 'qa', 'Reason': 'test'}}
        elif path.endswith('/bet/quotes'):
            body = {'Status': 1, 'Data': {'GameId': 2202, 'PeriodNo': '20200101200',
                                          'PrevNo': '20200101199', 'PeriodClosed': False,
                                          'GameClosed': False, 'BusinessOpen': True,
                                          'Rows': [{'BetNo': 431000, 'MarketTypeId': 4310,
                                                    'Odds': Stub.quote_odds, 'IsPaused': 0}]}}
            if Stub.include_handicap:
                body['Data']['HandicapId'] = 1
        elif path.endswith('/member/ledger/heartbeat'):
            body = {'Status': 1, 'Data': {'Balance': Stub.balance, 'Credit': 500,
                                         'BetMoney': 0, 'BetData': []}}
        elif path.endswith('/member/ledger'):
            body = {'Status': 1, 'Data': {'Account': 'huiyuan111', 'MemberId': 1,
                                          'Balance': Stub.balance, 'Credit': 500, 'Days': []}}
        else:
            self.send_response(404)
            self.end_headers()
            return
        payload = json.dumps(body).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *_args):
        pass


class ReadSourceDbModeTest(daxin_test_isolation.IsolatedSimTestCase):
    def setUp(self):
        super().setUp()
        self.assert_using_isolated_sim_files(sim)
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Stub)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.server.server_close)
        for key in ('DAXIN_GO_READ_SOURCE', 'DAXIN_GO_READ_STRICT', 'DAXIN_GO_QUOTE_BASE',
                    'DAXIN_GO_LEDGER_BASE', 'DAXIN_ADMIN_TOKEN', 'DAXIN_GO_QUOTE_ACCOUNTS',
                    'DAXIN_GO_LEDGER_ACCOUNTS'):
            self.addCleanup(os.environ.pop, key, None)
        base = 'http://127.0.0.1:%d' % self.server.server_port
        os.environ.update(DAXIN_GO_READ_SOURCE='1', DAXIN_GO_QUOTE_BASE=base,
                          DAXIN_GO_LEDGER_BASE=base, DAXIN_ADMIN_TOKEN='qa',
                          DAXIN_GO_QUOTE_STRICT='1', DAXIN_GO_LEDGER_STRICT='1')
        # 白名单故意留空：如果仍走环境变量，下面“切回 sim”的断言就会失败。
        os.environ['DAXIN_GO_QUOTE_ACCOUNTS'] = ''
        os.environ['DAXIN_GO_LEDGER_ACCOUNTS'] = ''
        sim._GO_READ_SOURCE_CACHE.clear()
        sim._GO_QUOTE_CACHE.clear()
        sim._GO_LEDGER_CACHE.clear()
        for cache in (sim._GO_READ_SOURCE_CACHE, sim._GO_QUOTE_CACHE, sim._GO_LEDGER_CACHE):
            self.addCleanup(cache.clear)

    def page(self):
        data = sim.api_bet_data({}, game_id=2202)
        data = data.get('Data') or data
        row = next(r for r in data['OddsDatas'] if int(r['BetNo']) == 431000)
        info = sim.api_member_info(game_id=2202)['Data']
        return row, info

    def test_policy_go_reads_go(self):
        Stub.source = 'go'
        row, info = self.page()
        self.assertEqual((float(row['Odds']), info['Balance']), (6.8, 88.5))

    def test_missing_quote_handicap_keeps_sim_odds(self):
        Stub.source = 'go'
        self.addCleanup(setattr, Stub, 'include_handicap', Stub.include_handicap)
        Stub.include_handicap = False
        row, info = self.page()
        self.assertEqual((float(row['Odds']), info['Balance']), (5.8, 88.5))
        self.assertFalse(sim._GO_QUOTE_CACHE)

    def test_policy_sim_keeps_sim_values(self):
        Stub.source = 'sim'
        row, info = self.page()
        self.assertNotEqual(float(row['Odds']), 6.8)
        self.assertNotEqual(info['Balance'], 88.5)

    def test_policy_failure_is_visible_in_strict_mode(self):
        os.environ['DAXIN_GO_READ_STRICT'] = '1'
        os.environ['DAXIN_GO_QUOTE_BASE'] = 'http://127.0.0.1:1'
        os.environ['DAXIN_GO_LEDGER_BASE'] = 'http://127.0.0.1:1'
        sim._GO_READ_SOURCE_CACHE.clear()
        with self.assertRaises(Exception):
            sim.api_bet_data({}, game_id=2202)


if __name__ == '__main__':
    unittest.main()
