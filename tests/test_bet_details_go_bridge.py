"""api_bet_details（下注状况）Go 桥接：canary 账户的未结仓必须来自 Go bets，而非 sim bets.json。"""

import json
import os
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

import daxin_test_isolation
import sim


class OpenStub(BaseHTTPRequestHandler):
    payload = {}
    requests = []

    def do_GET(self):
        OpenStub.requests.append(self.path)
        body = json.dumps(self.payload).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        pass


def go_row(bet_id, game_id=2001, money='6', water='0.865', odds='5.8', settle=0, bet_status=1):
    return dict(BetId=bet_id, GameId=game_id, PeriodNo='20261214001', BetTime='2026-12-14 10:00:00',
                BetNo=200201, BetNoName='冠亚 大', MarketTypeId=2002, Odds=odds, BetMoney=money,
                TotalMoney=money, UnitCount=1, MemberReturnWaterRate=water, HandicapId=1,
                SerialNo=bet_id, IsSerial=0, SettleStatus=settle, BetStatus=bet_status, ResultStatus='')


class BetDetailsGoBridgeTest(daxin_test_isolation.IsolatedSimTestCase):
    def setUp(self):
        super().setUp()
        self.assert_using_isolated_sim_files(sim)
        OpenStub.payload = {}
        OpenStub.requests = []
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), OpenStub)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.server.server_close)
        for key in ('DAXIN_GO_LEDGER_BASE', 'DAXIN_GO_LEDGER_STRICT', 'DAXIN_ADMIN_TOKEN'):
            self.addCleanup(os.environ.pop, key, None)
        os.environ['DAXIN_GO_LEDGER_BASE'] = 'http://127.0.0.1:%d' % self.server.server_port
        os.environ['DAXIN_ADMIN_TOKEN'] = 'qa-token'
        sim._GO_LEDGER_CACHE.clear()
        sim._GO_READ_SOURCE_CACHE.clear()
        self.addCleanup(sim._GO_LEDGER_CACHE.clear)
        self.addCleanup(sim._GO_READ_SOURCE_CACHE.clear)
        st = sim._state()
        st['member_login_account'] = 'huiyuan111'
        sim._save_json(sim.STATE_FILE, st)

    def seed_sim_bet(self, bet_id=77001):
        # 必须在当前开盘窗口注入，否则 settle_due_bets 会立即把它结算掉（回退路径就为空）。
        import time
        from unittest import mock
        now = time.time()
        open_ts = None
        for delta in range(0, 900, 10):
            info = sim.period_info(now + delta, game_id=2001)
            if not info.get('is_closed') and int(info.get('close_cd') or 0) > 60:
                open_ts = now + delta
                break
        if open_ts is None:
            self.skipTest('找不到开盘窗口')
        with mock.patch.object(sim, 'is_business_open', return_value=True):
            rb = sim.place_bet([{'BetNo': 200201, 'BetNoFullName': '冠亚 大', 'Odds': 2.1982, 'BetMoney': 99}],
                               account='huiyuan111', game_id=2001, ts=open_ts)
        items = (rb.get('Data') or {}).get('BetItems') or []
        if not items or items[0].get('Status') != 1:
            self.skipTest('下注未成功')
        return items[0].get('BetId')

    def open_payload(self, rows):
        OpenStub.payload = dict(Status=1, Data=dict(Rows=rows, RecordCount=len(rows)))

    def test_heartbeat_matches_open_and_refreshes_after_settlement(self):
        sim._save_json(sim.BETS_FILE, [])
        recent = dict(BetNoFullName='A', BetTime='2026-12-14 10:00:00', Odds='5.8', BetMoney='6')
        for balance, rows, total in [(94, [go_row(88001)], 6), (100, [], 0)]:
            OpenStub.payload = dict(Status=1, Data=dict(Credit=100, Balance=balance,
                                                      BetMoney=total, BetData=[recent]))
            info = sim.api_member_info(2001)['Data']
            self.assertIn('/ledger/heartbeat?', OpenStub.requests[-1])
            self.assertIn('game_id=2001', OpenStub.requests[-1])
            self.open_payload(rows)
            detail = sim.api_bet_details({'gameid': '2001'})['Data']
            self.assertEqual((info['Balance'], info['BetMoney'], len(info['BetData'])), (balance, total, 1))
            self.assertEqual(info['BetMoney'], detail['TotalBetMoney'])
            self.assertEqual(info['BetData'][0]['BetMoney'], 6)

    def test_empty_heartbeat_ignores_local_rows(self):
        self.seed_sim_bet()
        OpenStub.payload = dict(Status=1, Data=dict(Credit=100, Balance=100, BetMoney=0, BetData=[]))
        info = sim.api_member_info(2001)['Data']
        self.assertEqual((info['Balance'], info['BetMoney'], info['BetData']), (100, 0, []))

    def test_go_rows_render_with_real_schema(self):
        self.open_payload([go_row(88001), go_row(88002, money='4')])
        data = sim.api_bet_details({})['Data']
        rows = data['BetDetails']
        self.assertEqual([r['BetId'] for r in rows], [88001, 88002])
        self.assertEqual(rows[0]['BetMoney'], 6)
        self.assertEqual(rows[0]['MemberReturnWaterRate'], 0.00865)
        self.assertEqual(data['TotalBetMoney'], 10)
        self.assertEqual(data['RecordCount'], 2)
        real_keys = {'BetId', 'BetMoney', 'BetNo', 'BetNoFullName', 'BetNoName', 'BetStatus', 'BetTime',
                     'CanCancel', 'EventId', 'EventName', 'FailReason', 'GameId', 'GameName', 'HandicapName',
                     'IsCancel', 'IsPrint', 'IsSerial', 'MarketTypeName', 'MemberProfitMoney',
                     'MemberResultMoneyPossible', 'MemberReturnWaterRate', 'Odds', 'OddsExtend', 'OddsStatus',
                     'OddsStr', 'PackageCount', 'PeriodNo', 'PrintTime', 'SerialNo'}
        self.assertFalse(real_keys - set(rows[0].keys()), '行级 keys 缺失: %s' % sorted(real_keys - set(rows[0].keys())))

    def test_empty_go_snapshot_is_authoritative(self):
        self.seed_sim_bet()
        self.open_payload([])
        data = sim.api_bet_details({})['Data']
        self.assertEqual(data['BetDetails'], [], 'Go 空快照必须权威，sim 本地注单不得混入')
        self.assertEqual(data['RecordCount'], 0)

    def test_fallback_to_sim_when_go_unconfigured(self):
        bet_id = self.seed_sim_bet()
        with patch.dict(os.environ, DAXIN_GO_LEDGER_BASE=''):
            data = sim.api_bet_details({})['Data']
        ids = [r['BetId'] for r in data['BetDetails']]
        self.assertIn(bet_id, ids, '回退路径必须读到 sim 本地未结注单')
        self.assertEqual(data['RecordCount'], len(ids))

    def test_fail_view_and_game_filter_passed_to_go(self):
        self.open_payload([go_row(88003, bet_status=2)])
        sim.api_bet_details({'fail': '1', 'gameid': '2001'})
        self.assertTrue(any('view=failed' in r for r in OpenStub.requests), OpenStub.requests)
        self.assertTrue(any('game_id=2001' in r for r in OpenStub.requests), OpenStub.requests)
        OpenStub.requests.clear()
        sim.api_bet_details({})
        self.assertTrue(any('view=open' in r or 'view' not in r for r in OpenStub.requests), OpenStub.requests)

    def test_settled_bets_never_appear_even_if_go_returns_them(self):
        self.open_payload([go_row(88004, settle=1), go_row(88005, settle=0)])
        rows = sim.api_bet_details({})['Data']['BetDetails']
        self.assertEqual([r['BetId'] for r in rows], [88005])

    def test_strict_mode_raises_on_go_failure(self):
        OpenStub.payload = dict(Status=0, Message='down')
        with patch.dict(os.environ, DAXIN_GO_LEDGER_STRICT='1'):
            with self.assertRaises(sim.MemberLedgerUnavailable):
                sim.api_bet_details({})

    def test_pagination_over_go_rows(self):
        self.open_payload([go_row(88010 + i) for i in range(35)])
        data = sim.api_bet_details({'pageindex': '2', 'pagesize': '30'})['Data']
        self.assertEqual(data['RecordCount'], 35)
        self.assertEqual(data['PageCount'], 2)
        self.assertEqual(len(data['BetDetails']), 5)


if __name__ == '__main__':
    unittest.main()
