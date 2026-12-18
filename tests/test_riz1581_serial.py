"""Member readback for a synthetic, unexpired multi-unit ticket."""
import os
import unittest
from unittest.mock import patch

import daxin_test_isolation
import sim


class SerialReadback(daxin_test_isolation.IsolatedSimTestCase):
    def setUp(self):
        self.assert_using_isolated_sim_files(sim)
        self.row = dict(GameId=2202, PeriodNo='20990101001', BetId=81, Account='alice',
                        MemberId=71, BetTime='2026-12-10 12:00:00', BetNo=431000,
                        MarketTypeId=4310, BetMoney=10, TotalBetMoney=30, Odds=5.75,
                        ChildItems=['01,02', '01,03', '02,03'])
        self.query = dict(_local_memberid=['71'], gameId=['2202'], periodNo=['20990101001'],
                          betId=['81'], date=['2026-12-10'], SettleStatus=['0'])
        for name, value in [('_bets_after_settlement', [self.row]), ('_bets', [self.row]),
                            ('session_account_row', dict(MemberId=71, Account='alice'))]:
            mock = patch.object(sim, name, return_value=value)
            mock.start()
            self.addCleanup(mock.stop)

    def test_open(self):
        data = sim.api_bet_details(self.query)['Data']
        row, = data['BetDetails']
        self.assertEqual((row['BetMoney'], data['TotalBetMoney'], row['IsSerial']), (30, 30, 1))
        self.assertEqual((row['BetNoName'], row['MarketTypeName']), ('任选二', '任选二'))
        self.assertEqual(row['PackageCount'], 0)

    def test_history(self):
        row, sub, total = sim.api_bet_date_detail(self.query)['Data']['DataList']
        self.assertEqual([r['BetMoney'] for r in (row, sub, total)], [30]*3)
        self.assertEqual((row.get('IsSerial'), row.get('BetNoName')), (1, '任选二'))

    def test_children(self):
        result = sim.handle('/App/GetBetChildList', self.query, {})
        self.assertTrue(result and result['Status'] == 1)
        self.assertEqual(result['Data']['ChildItem'], '01,02,03')
        self.assertEqual([r['BetMoney'] for r in result['Data']['ChildDatas']], [10]*3)
        self.assertEqual(self.row['BetMoney'], 10)

    def test_reject(self):
        for key in ('gameId', 'periodNo', 'betId', '_local_memberid'):
            query = dict(self.query)
            del query[key]
            self.assertEqual(sim.handle('/App/GetBetChildList', query, {})['Status'], 2)
        for change in (dict(MemberId=72), dict(IsCancel=True), dict(PackageCount=3),
                       dict(IsPackage=True), dict(BetNo=420101), dict(FailReason='failed')):
            with patch.dict(self.row, change):
                self.assertEqual(sim.handle('/App/GetBetChildList', self.query, {})['Status'], 2)

    def test_package_keeps_legacy_market_settlement(self):
        package = dict(self.row, PackageCount=2, IsPackage=True)
        package.pop('BetNo')
        children = sim._keno_serial_results(package, [1, 2, 4, 5, 6, 7, 8, 9], 5.75)
        self.assertEqual([x['ResultMoney'] for x in children], [57.5, 0, 0])
        self.assertIsNone(sim._keno_play(package))

    def test_inconsistent_snapshot(self):
        for change in (dict(ChildItem='1,2,4'), dict(TotalBetMoney=20), dict(Odds=0),
                       dict(ChildItems=['1,2', '2,1', '2,3']), dict(ChildItems=['1,2', '1,3', '1,4'])):
            with self.subTest(change=change), patch.dict(self.row, change):
                self.assertEqual(sim.api_bet_child_list(self.query)['Status'], 2)

    def test_go_account_never_reads_sim_children(self):
        with patch.dict(os.environ, DAXIN_GO_LEDGER_BASE='unused'), \
             patch.object(sim, '_go_wallet_eligible', return_value=True):
            self.assertEqual(sim.api_bet_child_list(self.query)['Status'], 2)

    def test_same_game_same_period_different_tickets(self):
        other = dict(self.row, BetId=82, TotalBetMoney=10, ChildItems=['07,08'])
        rows = [other, self.row]
        with patch.object(sim, '_bets', return_value=rows), patch.object(sim, '_bets_after_settlement', return_value=rows):
            query = dict(self.query, pagesize=['1'])
            self.assertEqual(sim.api_bet_child_list(query)['Data']['BetCount'], 3)
            self.assertEqual(sim.api_bet_child_list(dict(query, betId=['82']))['Data']['ChildItem'], '07,08')
            self.assertEqual(sim.api_bet_details(query)['Data']['TotalBetMoney'], 40)
            page = sim.api_bet_date_detail(query)['Data']['DataList']
            self.assertEqual([r['BetMoney'] for r in page], [10, 10, 40])


if __name__ == '__main__':
    unittest.main()
