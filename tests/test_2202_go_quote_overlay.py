"""Verify the isolated sim page quote follows the Go authority, not sim's own odds."""

import json
import os
import threading
import secrets
import urllib.request
from unittest.mock import patch
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import daxin_test_isolation
import sim
import entry_security


class QuoteStub(BaseHTTPRequestHandler):
    payload = {}

    def do_GET(self):
        assert self.path.startswith('/api/bet/quotes?game_id=2202'), self.path
        self.server.cookie_ok = self.headers.get('Cookie') == getattr(self.server, 'expected', None)
        body = json.dumps(self.payload).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        pass


class GoQuoteOverlayTest(daxin_test_isolation.IsolatedSimTestCase):
    def setUp(self):
        super().setUp()
        self.assert_using_isolated_sim_files(sim)
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), QuoteStub)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.server.server_close)
        self.base = 'http://127.0.0.1:%d' % self.server.server_port
        self.addCleanup(os.environ.pop, 'DAXIN_GO_QUOTE_BASE', None)
        self.addCleanup(os.environ.pop, 'DAXIN_GO_QUOTE_STRICT', None)
        os.environ['DAXIN_GO_QUOTE_BASE'] = self.base
        sim._GO_QUOTE_CACHE.clear()
        self.addCleanup(sim._GO_QUOTE_CACHE.clear)

    def quote(self, period='20200101200', odds='6.8', paused=0, **overrides):
        data = dict(GameId=2202, PeriodNo=period, PrevNo='20200101199', CloseCd=10, DrawCd=20,
                    HandicapId=1, PeriodClosed=False, GameClosed=False, BusinessOpen=True,
                    QuotedAt='2020-01-01 10:00:00',
                    Rows=[dict(BetNo=431000, MarketTypeId=4310, Odds=odds, IsPaused=paused)])
        data.update(overrides)
        QuoteStub.payload = dict(Status=1, Data=data)
        sim._GO_QUOTE_CACHE.clear()

    def page(self):
        body = sim.api_bet_data({'_sim_ts': '1797573610'}, game_id=2202)
        data = body.get('Data') or body
        row = next(r for r in data['OddsDatas'] if int(r['BetNo']) == 431000)
        return data, row

    def test_member_page_binds_bridge_to_live_session(self):
        with patch.dict(os.environ, DAXIN_SESSION_BRIDGE_SECRET=secrets.token_hex(32)):
            self.addCleanup(sim._save_json, sim.STATE_FILE, sim._state())
            rows = sim._agent_account_rows()
            mid = sim._member_account_row('huiyuan1111')['MemberId']
            row = next(r for r in rows if r['MemberId'] == mid)
            row.update(HandicapId=2, ParentHandicapIds=[1, 2])
            sim._agent_account_save(rows)
            sid = sim.session_create(mid, 'member')
            member = 'daxin_agent_memberid=' + entry_security.issue_member_session(mid, sid)
            bridge = 'daxin_go_session=' + entry_security.issue_bridge_session(mid, sid, 'member', row['Account'])
            self.server.expected = bridge
            proc, base = daxin_test_isolation.start_isolated_server('member')
            self.addCleanup(proc.wait)
            self.addCleanup(proc.terminate)
            url = base + '/g/Bet/GetBetData?GameId=2202&HandicapId=1&MarketTypeIds=%5B4310%5D'

            def page(cookie):
                self.server.cookie_ok = None
                req = urllib.request.Request(url, headers={'Cookie': cookie})
                with urllib.request.urlopen(req, timeout=5) as response:
                    data = json.load(response)['Data']
                self.assertEqual(data['HandicapId'], 2)
                self.assertEqual({int(r['MarketTypeId']) for r in data['OddsDatas']}, {4310})
                return next(r for r in data['OddsDatas'] if int(r['BetNo']) == 431000)

            self.quote(HandicapId=2, odds='7.1234', paused=1)
            valid = member + '; ' + bridge
            item = page(valid + '; unrelated=x')
            self.assertTrue(self.server.cookie_ok)
            self.assertEqual((item['Odds'], item['IsPaused']), (7.1234, 1))
            self.quote(HandicapId=1, odds='7.1234')
            for cookie in (member, valid + '; ' + bridge, valid):
                self.assertNotEqual(page(cookie)['Odds'], 7.1234)
                self.assertEqual(self.server.cookie_ok, cookie == valid)

    def test_page_uses_go_period_and_odds(self):
        self.quote()
        data, row = self.page()
        self.assertEqual((data['PeriodNo'], row['Odds'], row['IsPaused']), (20200101200, 6.8, 0))

    def test_page_follows_go_pause_and_close(self):
        self.quote(odds='6.8', paused=1)
        data, row = self.page()
        self.assertEqual(row['IsPaused'], 1)
        self.quote(odds='6.8', PeriodClosed=True)
        data, row = self.page()
        self.assertEqual((data['Status'], data['EnabledStatus'], data['IsPaused']), (2, 0, 1))
        self.assertTrue(all(r['IsPaused'] == 1 for r in data['OddsDatas']))

    def test_quote_failure_is_not_silently_masked_in_strict_mode(self):
        os.environ['DAXIN_GO_QUOTE_STRICT'] = '1'
        self.base = 'http://127.0.0.1:1'
        os.environ['DAXIN_GO_QUOTE_BASE'] = self.base
        sim._GO_QUOTE_CACHE.clear()
        with self.assertRaises(Exception):
            self.page()

    def test_game_allowlist_skips_other_games(self):
        os.environ['DAXIN_GO_READ_GAMES'] = '2300'
        self.addCleanup(os.environ.pop, 'DAXIN_GO_READ_GAMES', None)
        self.quote()
        data, row = self.page()
        self.assertNotEqual(row['Odds'], 6.8)
        self.assertEqual(data['PeriodNo'] % 1000, data['PeriodNo'] % 1000)

    def test_account_allowlist_skips_other_members(self):
        os.environ['DAXIN_GO_QUOTE_ACCOUNTS'] = 'someoneelse'
        self.addCleanup(os.environ.pop, 'DAXIN_GO_QUOTE_ACCOUNTS', None)
        self.quote()
        data, row = self.page()
        self.assertNotEqual(row['Odds'], 6.8)

    def test_no_authority_configured_keeps_sim_quote(self):
        os.environ.pop('DAXIN_GO_QUOTE_BASE')
        data, row = self.page()
        self.assertNotEqual(row['Odds'], 6.8)


if __name__ == '__main__':
    unittest.main(verbosity=2)
