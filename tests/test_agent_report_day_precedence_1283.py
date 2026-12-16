#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""RIZ-1283：代理报表单日下钻日期参数优先级 regression。"""
import os, shutil, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'shared'))
import daxin_test_isolation  # noqa: F401
import sim, reporting


def bet(bet_id, day, period):
    return {'BetId': bet_id, 'GameId': 2001, 'GameName': '英国赛车', 'PeriodNo': period,
            'BetNo': 203401, 'BetNoFullName': '第三名 龙', 'BetNoName': '第三名 龙',
            'Odds': 2.0, 'BetMoney': 100.0, 'TotalBetMoney': 100.0, 'BetTime': day + ' 10:00:00',
            'BetStatus': 1, 'IsCancel': False, 'SettleStatus': 1, 'ResultStatus': '赢',
            'MemberProfitMoney': 100.0, 'ResultMoney': 200.0, 'Account': 'huiyuan111',
            'MemberReturnWaterRate': 0.865, 'HandicapId': 1}


class DayPrecedenceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='report-day-1283-', dir='/opt/ops/tmp')
        self.old_state, self.old_bets = sim.STATE_FILE, sim.BETS_FILE
        sim.STATE_FILE = os.path.join(self.tmp, 'state.json')
        sim.BETS_FILE = os.path.join(self.tmp, 'bets.json')
        sim._save_json(sim.STATE_FILE, {'open': True, 'paused': False, 'balance': 1000, 'credit': 1000,
                                        'adjust': {}, 'finance': {'report_share_rate': 0.5},
                                        'member_settings': {'actual_hold_rate': {}, 'odds_gap': {},
                                                            'hold_money_discount': {}}})
        sim._save_json(sim.BETS_FILE, [bet(921001, '2026-12-09', '20261209001'),
                                       bet(921102, '2026-12-08', '20261208001')])

    def tearDown(self):
        sim.STATE_FILE, sim.BETS_FILE = self.old_state, self.old_bets
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_single_day_drilldown_wins_over_parent_range(self):
        # 真实客户端下钻单日时同时携带父范围 start/end 与单日 startDate/endDate（未补零）
        q = {'start': ['2026-12-08'], 'end': ['2026-12-09'],
             'startDate': ['2026-12-9'], 'endDate': ['2026-12-9'],
             'gameIds': ['2001'], 'settleStatus': ['1'], 'pageindex': ['1'], 'pagesize': ['100']}
        d = reporting.detail(q)['Data']
        self.assertEqual(d['RecordCount'], 1)
        self.assertEqual([r['BetId'] for r in d['DataList'] if r['BetId']], [921001])
        q2 = dict(q, pageindex=['2'], pagesize=['1'])
        self.assertEqual([r['BetId'] for r in reporting.detail(q2)['Data']['DataList'] if r['BetId']], [])

    def test_legacy_range_params_still_filter(self):
        q = {'start': ['2026-12-08'], 'end': ['2026-12-08'],
             'gameIds': ['2001'], 'settleStatus': ['1']}
        d = reporting.detail(q)['Data']
        self.assertEqual([r['BetId'] for r in d['DataList'] if r['BetId']], [921102])


if __name__ == '__main__':
    unittest.main()
