"""Verify sim balance and weekly history follow the Go ledger snapshot."""

import json
import os
import threading
import unittest
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

import daxin_test_isolation
import sim


class LedgerStub(BaseHTTPRequestHandler):
    payload = {}

    def do_GET(self):
        assert self.path.startswith(('/api/internal/member/ledger?account=',
                                     '/api/internal/member/ledger/heartbeat?account=')), self.path
        assert self.headers.get('X-Admin-Token') == 'qa-token'
        body = json.dumps(self.payload).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        pass


class GoLedgerOverlayTest(daxin_test_isolation.IsolatedSimTestCase):
    def setUp(self):
        super().setUp()
        self.assert_using_isolated_sim_files(sim)
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), LedgerStub)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.server.server_close)
        for key in ('DAXIN_GO_LEDGER_BASE', 'DAXIN_GO_LEDGER_STRICT', 'DAXIN_ADMIN_TOKEN'):
            self.addCleanup(os.environ.pop, key, None)
        os.environ['DAXIN_GO_LEDGER_BASE'] = 'http://127.0.0.1:%d' % self.server.server_port
        os.environ['DAXIN_ADMIN_TOKEN'] = 'qa-token'
        sim._GO_LEDGER_CACHE.clear()
        self.addCleanup(sim._GO_LEDGER_CACHE.clear)
        self.today = date.today().isoformat()
        self.yesterday = (date.today() - timedelta(days=1)).isoformat()

    def ledger(self, **overrides):
        data = dict(Account='huiyuan111', MemberId=4327489, Balance=88.5, Credit=500,
                    MoneyType=1, BetMoney=0, BetData=[], Days=[
                        dict(Date=self.yesterday, BetCount=1, BetMoney=4, WaterMoney=0.03, ProfitMoney=-4),
                        dict(Date=self.today, BetCount=2, BetMoney=8, WaterMoney=0.05, ProfitMoney=5.6),
                    ])
        data.update(overrides)
        LedgerStub.payload = dict(Status=1, Data=data)
        sim._GO_LEDGER_CACHE.clear()

    def test_balance_comes_from_go(self):
        self.ledger()
        info = sim.api_member_info(game_id=2202)['Data']
        self.assertEqual((info['Credit'], info['Balance']), (500.0, 88.5))

    def test_broken_heartbeat_never_mixes_wallet_and_local_rows(self):
        with patch.dict(os.environ, DAXIN_GO_LEDGER_BASE=''):
            local = sim.api_member_info(2202)['Data']
        self.ledger(BetData=[{}])
        sim.api_personal_info(2202)
        self.assertEqual(sim.api_member_info(2202)['Data'], local)
        with patch.dict(os.environ, DAXIN_GO_LEDGER_STRICT='1'):
            with self.assertRaises(sim.MemberLedgerUnavailable):
                sim.api_member_info(2202)

    def test_personal_info_matches_home_including_zero(self):
        for credit, balance in [(500, 88.5), (0, 0)]:
            self.ledger(Credit=credit, Balance=balance)
            for handler in (sim.api_member_info, sim.api_personal_info):
                info = handler(game_id=2202)['Data']
                self.assertEqual((info['Credit'], info['Balance']), (credit, balance))

    def test_empty_history_is_not_a_local_fallback(self):
        self.ledger(Days=[])
        local = [{'BetTime': self.today + ' 12:00:00', 'BetMoney': 7}]
        with patch.object(sim, '_member_rows', return_value=local):
            rows = sim.api_history({})['Data']['BetHistory']
            self.assertEqual(len(rows), 16)
            self.assertTrue(all(row['BetCount'] == row['BetMoney'] == 0 for row in rows))
            with patch.dict(os.environ, DAXIN_GO_LEDGER_BASE=''):
                rows = sim.api_history({})['Data']['BetHistory']
                self.assertEqual((rows[-1]['BetCount'], rows[-1]['BetMoney']), (1, 7))

    def test_strict_history_rejects_missing_days(self):
        self.ledger()
        del LedgerStub.payload['Data']['Days']
        with patch.dict(os.environ, DAXIN_GO_LEDGER_STRICT='1'):
            with self.assertRaises(ValueError):
                sim.api_history({})

    def test_weekly_history_and_totals_come_from_go(self):
        self.ledger()
        history = sim.api_history({})['Data']['BetHistory']
        by_date = {row['Date']: row for row in history if row['Date']}
        self.assertEqual((by_date[self.today]['BetCount'], by_date[self.today]['BetMoney'],
                          by_date[self.today]['WaterMoney'], by_date[self.today]['ProfitMoney']),
                         (2, 8, 0.05, 5.6))
        self.assertEqual((by_date[self.yesterday]['BetCount'], by_date[self.yesterday]['BetMoney'],
                          by_date[self.yesterday]['ProfitMoney']), (1, 4, -4))
        this_week = [row for row in history if row['Date'] is None][1]
        self.assertEqual((this_week['BetCount'], this_week['BetMoney'], this_week['ProfitMoney']),
                         (2, 8, 5.6) if date.today().weekday() == 0 else (3, 12, 1.6))

    def test_account_allowlist_skips_other_members(self):
        os.environ['DAXIN_GO_LEDGER_ACCOUNTS'] = 'someoneelse'
        self.addCleanup(os.environ.pop, 'DAXIN_GO_LEDGER_ACCOUNTS', None)
        self.ledger()
        info = sim.api_member_info(game_id=2202)['Data']
        self.assertNotEqual((info['Credit'], info['Balance']), (500.0, 88.5))
        personal = sim.api_personal_info(game_id=2202)['Data']
        self.assertEqual((personal['Credit'], personal['Balance']), (info['Credit'], info['Balance']))

    def test_strict_mode_does_not_hide_a_broken_ledger(self):
        os.environ['DAXIN_GO_LEDGER_STRICT'] = '1'
        os.environ['DAXIN_GO_LEDGER_BASE'] = 'http://127.0.0.1:1'
        sim._GO_LEDGER_CACHE.clear()
        with self.assertRaises(Exception):
            sim.api_member_info(game_id=2202)

    def test_without_ledger_sim_values_remain(self):
        os.environ.pop('DAXIN_GO_LEDGER_BASE')
        info = sim.api_member_info(game_id=2202)['Data']
        self.assertNotEqual((info['Credit'], info['Balance']), (500.0, 88.5))


if __name__ == '__main__':
    unittest.main(verbosity=2)
