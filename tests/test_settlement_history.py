#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""开奖结算与账户历史接口测试。"""
import os
import sys
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'shared'))

import daxin_test_isolation  # noqa: F401
import sim  # noqa: E402


class SettlementHistoryTest(unittest.TestCase):
    def setUp(self):
        self._files = {}
        for fp in (sim.STATE_FILE, sim.BETS_FILE):
            with open(fp, 'rb') as f:
                self._files[fp] = f.read()
        self.period_no = sim.period_info()['prev_no']
        self.nums = sim.draw_numbers(self.period_no)
        self.date = '%s-%s-%s' % (self.period_no[:4], self.period_no[4:6], self.period_no[6:8])
        win_no = 201100 + self.nums[0]
        lose_num = (self.nums[0] % 10) + 1
        lose_no = 201100 + lose_num
        sim._save_json(sim.STATE_FILE, {'open': True, 'paused': False, 'balance': 980.0, 'credit': 100000.0, 'adjust': {}})
        sim._save_json(sim.BETS_FILE, [
            {'BetId': 920001, 'GameId': 2001, 'GameName': '英国赛车', 'EventName': '英国赛车', 'Account': 'huiyuan111',
             'PeriodNo': self.period_no, 'HandicapName': self.period_no + '期', 'BetNo': win_no,
             'BetNoFullName': sim.betno_name(win_no), 'BetNoName': sim.betno_name(win_no), 'Odds': 2.0,
             'BetMoney': 10.0, 'BetTime': self.date + ' 10:00:00', 'BetStatus': 1, 'IsCancel': False,
             'FailReason': '', 'ChildItem': [], 'ResultMoney': 0},
            {'BetId': 920002, 'GameId': 2001, 'GameName': '英国赛车', 'EventName': '英国赛车', 'Account': 'huiyuan111',
             'PeriodNo': self.period_no, 'HandicapName': self.period_no + '期', 'BetNo': lose_no,
             'BetNoFullName': sim.betno_name(lose_no), 'BetNoName': sim.betno_name(lose_no), 'Odds': 2.0,
             'BetMoney': 10.0, 'BetTime': self.date + ' 10:01:00', 'BetStatus': 1, 'IsCancel': False,
             'FailReason': '', 'ChildItem': [], 'ResultMoney': 0},
        ])
        self.win_no = win_no
        self.lose_no = lose_no

    def tearDown(self):
        for fp, data in self._files.items():
            tmp = fp + '.restoretmp'
            with open(tmp, 'wb') as f:
                f.write(data)
            os.replace(tmp, fp)

    def test_settlement_is_deterministic_and_idempotent(self):
        self.assertTrue(sim.betno_win(self.win_no, self.nums))
        self.assertFalse(sim.betno_win(self.lose_no, self.nums))
        sim.settle_due_bets()
        rows = {r['BetId']: r for r in sim._bets()}
        self.assertEqual(rows[920001]['ResultStatus'], '赢')
        self.assertEqual(rows[920001]['MemberProfitMoney'], 10.0)
        self.assertEqual(rows[920001]['ResultMoney'], 20.0)
        self.assertEqual(rows[920002]['ResultStatus'], '输')
        self.assertEqual(rows[920002]['MemberProfitMoney'], -10.0)
        self.assertEqual(rows[920002]['ResultMoney'], 0)
        # huiyuan111 真实退水率 0.865%：赢/输两注各返 0.0865，结算幂等不重复入账。
        self.assertEqual(rows[920001]['MemberWaterMoney'], 0.0865)
        self.assertEqual(rows[920002]['MemberWaterMoney'], 0.0865)
        self.assertEqual(rows[920001]['MemberNetProfitMoney'], 10.0865)
        self.assertEqual(rows[920002]['MemberNetProfitMoney'], -9.9135)
        self.assertEqual(sim._state()['balance'], 1000.173)
        sim.settle_due_bets()
        self.assertEqual(sim._state()['balance'], 1000.173)

    def test_settlement_preserves_four_decimal_payout_and_water_precision(self):
        sim._save_json(sim.STATE_FILE, {'open': True, 'paused': False, 'balance': 998.0, 'credit': 100000.0, 'adjust': {}})
        sim._save_json(sim.BETS_FILE, [
            {'BetId': 920003, 'GameId': 2001, 'GameName': '英国赛车', 'EventName': '英国赛车', 'Account': 'huiyuan111',
             'PeriodNo': self.period_no, 'HandicapName': self.period_no + '期', 'BetNo': self.win_no,
             'BetNoFullName': sim.betno_name(self.win_no), 'BetNoName': sim.betno_name(self.win_no), 'Odds': 1.9827,
             'BetMoney': 2.0, 'BetTime': self.date + ' 10:00:00', 'BetStatus': 1, 'IsCancel': False,
             'FailReason': '', 'ChildItem': [], 'ResultMoney': 0},
        ])
        sim.settle_due_bets()
        row = sim._bets()[0]
        self.assertEqual(row['ResultMoney'], 3.9654)
        self.assertEqual(row['MemberProfitMoney'], 1.9654)
        self.assertEqual(row['MemberWaterMoney'], 0.0173)
        self.assertEqual(row['MemberNetProfitMoney'], 1.9827)
        self.assertEqual(sim._state()['balance'], 1001.9827)

    def test_guanya_sum_eleven_is_tie_and_refunds_stake(self):
        nums = [5, 6, 1, 2, 3, 4, 7, 8, 9, 10]
        self.assertEqual(nums[0] + nums[1], 11)
        for bet_no in (200201, 200202, 200301, 200302):
            self.assertEqual(sim.betno_result(bet_no, nums), 'tie')
        self.assertEqual(sim.betno_result(200111, nums), 'win')

        info = sim.period_info()
        tie_period = None
        for back in range(1, 480):
            idx = info['index'] - back
            if idx < 1:
                break
            pno = '%s%03d' % (time.strftime('%Y%m%d'), idx)
            if sum(sim.draw_numbers(pno)[:2]) == 11:
                tie_period = pno
                break
        if not tie_period:
            self.skipTest('当天样本中未找到冠亚和 11 的期号')
        date = '%s-%s-%s' % (tie_period[:4], tie_period[4:6], tie_period[6:8])
        sim._save_json(sim.STATE_FILE, {'open': True, 'paused': False, 'balance': 990.0, 'credit': 100000.0, 'adjust': {}})
        sim._save_json(sim.BETS_FILE, [
            {'BetId': 920101, 'GameId': 2001, 'GameName': '英国赛车', 'EventName': '英国赛车', 'Account': 'huiyuan111',
             'PeriodNo': tie_period, 'HandicapName': tie_period + '期', 'BetNo': 200201,
             'BetNoFullName': '冠亚和 大', 'BetNoName': '冠亚和 大', 'Odds': 2.0,
             'BetMoney': 10.0, 'BetTime': date + ' 10:00:00', 'BetStatus': 1, 'IsCancel': False,
             'FailReason': '', 'ChildItem': [], 'ResultMoney': 0},
        ])
        sim.settle_due_bets()
        row = sim._bets()[0]
        self.assertEqual(row['ResultStatus'], '和')
        self.assertEqual(row['MemberProfitMoney'], 0.0)
        self.assertEqual(row['ResultMoney'], 10.0)
        self.assertEqual(row['MemberWaterMoney'], 0.0865)
        self.assertEqual(row['MemberNetProfitMoney'], 0.0865)
        self.assertEqual(sim._state()['balance'], 1000.0865)

    def test_history_summary_period_and_detail(self):
        date_rows = sim.api_bet_date_summary({'date': [self.date]})['Data']['Data']
        settled = next(r for r in date_rows if r['SettleStatus'] == 1)
        self.assertEqual(settled['BetCount'], 2)
        self.assertEqual(settled['BetMoney'], 20.0)
        self.assertEqual(settled['ResultMoney'], 0.0)
        self.assertEqual(settled['ProfitMoney'], 0.173)

        period = sim.api_bet_period_summary({'date': [self.date], 'gameid': ['2001'], 'SettleStatus': ['1']})['Data']['Data']
        row = next(r for r in period if str(r['PeriodNo']) == self.period_no)
        self.assertEqual(row['BetCount'], 2)
        self.assertEqual(row['BetMoney'], 20.0)
        self.assertEqual(row['ProfitMoney'], 0.173)

        detail = sim.api_bet_date_detail({'date': [self.date], 'gameid': ['2001'], 'SettleStatus': ['1']})['Data']
        self.assertEqual(detail['RecordCount'], 2)
        self.assertEqual(len(detail['DataList']), 4)  # 2 明细 + 小计 + 总计
        self.assertEqual(detail['DataList'][0]['ResultStatus'] in ('赢', '输'), True)
        self.assertEqual(detail['DataList'][-1]['ResultStatus'], '-')

        history = sim.api_history({})['Data']['BetHistory']
        today = time.strftime('%Y-%m-%d')
        if self.date == today:
            row = next(r for r in history if r['Date'] == today)
            self.assertEqual(row['BetCount'], 2)
            self.assertEqual(row['ProfitMoney'], 0.173)


class DemoHistoryContextCoverageTest(unittest.TestCase):
    """9 游戏账户历史上下文演示数据必须持续存在。"""

    def test_all_games_have_settled_history_on_demo_date(self):
        date = '2026-12-07'
        rows = sim.api_bet_date_summary({'date': [date]})['Data']['Data']
        settled = {int(r['GameId']) for r in rows if int(r['SettleStatus']) == 1}
        self.assertEqual(settled, set(sim.GAME_CONFIGS))
        for gid in sorted(sim.GAME_CONFIGS):
            data = sim.api_bet_period_summary({'date': [date], 'gameid': [str(gid)], 'SettleStatus': ['1']})['Data']
            self.assertGreaterEqual(data['RecordCount'], 1, gid)
            detail = sim.api_bet_date_detail({'date': [date], 'gameid': [str(gid)], 'SettleStatus': ['1']})['Data']
            self.assertGreaterEqual(detail['RecordCount'], 1, gid)


if __name__ == '__main__':
    unittest.main(verbosity=2)
