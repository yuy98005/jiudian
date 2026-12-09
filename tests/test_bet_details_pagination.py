#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""会员端下注状况分页字段测试。"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'shared'))

import daxin_test_isolation  # noqa: F401
import sim  # noqa: E402


class BetDetailsPaginationTest(unittest.TestCase):
    def setUp(self):
        self._files = {}
        for fp in (sim.STATE_FILE, sim.BETS_FILE):
            with open(fp, 'rb') as f:
                self._files[fp] = f.read()
        st = sim._state()
        st.pop('member_login_account', None)
        sim._save_json(sim.STATE_FILE, st)
        rows = []
        for i in range(35):
            rows.append({
                'BetId': 910000 + i, 'GameId': 2001, 'Account': 'huiyuan111',
                'BetNo': 200201, 'BetNoFullName': '冠亚和 大', 'Odds': 1.95,
                'BetMoney': 2, 'PeriodNo': sim.period_info()['period_no'], 'IsCancel': False,
                'FailReason': '', 'ResultMoney': 0,
            })
        sim._save_json(sim.BETS_FILE, rows)

    def tearDown(self):
        for fp, data in self._files.items():
            tmp = fp + '.restoretmp'
            with open(tmp, 'wb') as f:
                f.write(data)
            os.replace(tmp, fp)

    def test_second_page_has_record_count_and_correct_rows(self):
        payload = sim.api_bet_details({'pageindex': ['2'], 'pagesize': ['20'], 'gameid': ['2001'], 'fail': ['0']})
        data = payload['Data']
        self.assertEqual(data['RecordCount'], 35)
        self.assertEqual(data['PageIndex'], 2)
        self.assertEqual(data['PageCount'], 2)
        self.assertEqual(len(data['BetDetails']), 15)
        self.assertEqual(data['TotalBetMoney'], 70)
        row = data['BetDetails'][0]
        self.assertEqual(row['MarketTypeName'], '冠亚和大小')
        self.assertEqual(row['MemberReturnWaterRate'], 0)
        self.assertAlmostEqual(row['MemberProfitMoney'], round(row['BetMoney'] * (row['Odds'] - 1), 2), places=2)
        self.assertEqual(row['MemberResultMoneyPossible'], 0)
        self.assertEqual(row['HandicapName'], 'A盘')
        self.assertIsNone(row['BetNoFullName'])
        self.assertEqual(row['BetNoName'], '冠亚和 大')
        self.assertEqual(row['MemberReturnWaterRate'], 0)
        self.assertIn('PageSize', data)


    def test_settled_rows_disappear_from_bet_status_list(self):
        """真实 2002 跨期证据：GetBetDetails 是“下注状况”，结算后不再显示。"""
        rows = sim._bets()
        rows[0]['SettleStatus'] = 1
        rows[1]['SettleStatus'] = 2
        sim._save_json(sim.BETS_FILE, rows)
        payload = sim.api_bet_details({'pageindex': ['1'], 'pagesize': ['50'], 'gameid': ['2001'], 'fail': ['0']})
        data = payload['Data']
        remaining_ids = {row['BetId'] for row in data['BetDetails']}
        self.assertNotIn(rows[0]['BetId'], remaining_ids)
        self.assertNotIn(rows[1]['BetId'], remaining_ids)
        self.assertEqual(data['RecordCount'], 33)

    def test_real_contract_row_shape_and_precision(self):
        row = {
            'BetId': 3260469, 'SerialNo': 13082249964327489, 'GameId': 2001,
            'GameName': '英国赛车', 'PeriodNo': sim.period_info()['period_no'], 'BetNo': 200201,
            'BetNoFullName': '冠亚和 大', 'BetNoName': '冠亚和 大', 'Odds': 2.1982,
            'BetMoney': 2, 'BetTime': '2026-12-09 03:08:22', 'BetStatus': 1,
            'IsCancel': False, 'FailReason': '', 'ResultMoney': 0,
            'Account': 'huiyuan111', 'MemberReturnWaterRate': 0.865,
        }
        sim._save_json(sim.BETS_FILE, [row])
        data = sim.api_bet_details({'pageindex': ['1'], 'pagesize': ['10'], 'gameid': ['2001'], 'fail': ['0']})['Data']
        got = data['BetDetails'][0]
        expected_keys = {'GameId','BetId','PeriodNo','GameName','HandicapName','BetTime','MarketTypeName','BetNoFullName','Odds','OddsExtend','OddsStr','BetMoney','MemberReturnWaterRate','MemberProfitMoney','MemberResultMoneyPossible','BetStatus','FailReason','IsSerial','BetNo','BetNoName','IsCancel','CanCancel','SerialNo','IsPrint','PrintTime','PackageCount','OddsStatus','EventId','EventName'}
        self.assertEqual(set(got), expected_keys)
        self.assertEqual(got['BetId'], 3260469)
        self.assertEqual(got['SerialNo'], 13082249964327489)
        self.assertEqual(got['PeriodNo'], int(sim.period_info()['period_no']))
        self.assertEqual(got['HandicapName'], 'A盘')
        self.assertEqual(got['MarketTypeName'], '冠亚和大小')
        self.assertIsNone(got['BetNoFullName'])
        self.assertEqual(got['OddsStr'], '2.1982')
        self.assertEqual(got['BetMoney'], 2)
        self.assertEqual(got['MemberReturnWaterRate'], 0.00865)
        self.assertEqual(got['MemberProfitMoney'], 2.3964)
        self.assertEqual(got['MemberResultMoneyPossible'], 0)
        self.assertEqual(got['BetStatus'], '1')
        self.assertIsNone(got['FailReason'])
        self.assertEqual(got['BetNoName'], '冠亚和 大')
        self.assertEqual(got['IsCancel'], 0)
        self.assertFalse(got['CanCancel'])
        self.assertEqual(data['TotalBetMoney'], 2)
        self.assertEqual(data['TotalProfitMoney'], 2.3964)
        self.assertEqual(data['WaterMode'], 0)
        self.assertEqual(data['IsEnablePackage'], 0)

    def test_fail_filter_empty_for_success_only_book(self):
        payload = sim.api_bet_details({'fail': ['1']})
        data = payload['Data']
        self.assertEqual(data['RecordCount'], 0)
        self.assertEqual(data['BetDetails'], [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
