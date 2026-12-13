#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B10：代理端 stat 盈亏统计与共享注单对账回归。"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'shared'))

import daxin_test_isolation  # noqa: F401
import sim  # noqa: E402


class AgentStatReconciliationTest(unittest.TestCase):
    def setUp(self):
        self._files = {}
        for fp in (sim.STATE_FILE, sim.BETS_FILE):
            with open(fp, 'rb') as f:
                self._files[fp] = f.read()
        self._orig_period_info = sim.period_info
        real_info = sim.period_info(game_id=2001)
        self.info = dict(real_info)
        self.info.update({'is_closed': False, 'close_cd': 101, 'draw_cd': 128})
        sim.period_info = lambda ts=None, game_id=None: dict(self.info, game_id=game_id or 2001)
        sim._save_json(sim.STATE_FILE, {
            'open': True, 'paused': False, 'balance': 100000.0,
            'credit': 100000.0, 'adjust': {}, 'finance': {'stat_share_rate': 0.05},
        })

    def tearDown(self):
        sim.period_info = self._orig_period_info
        for fp, data in self._files.items():
            tmp = fp + '.restoretmp'
            with open(tmp, 'wb') as f:
                f.write(data)
            os.replace(tmp, fp)

    def seed_rows(self):
        period = str(self.info['period_no'])
        rows = [
            # 同一投注项两笔：验证注数、加权平均赔率、退水与最大赔付。
            {'BetId': 1, 'GameId': 2001, 'GameName': '英国赛车', 'PeriodNo': period,
             'BetNo': 201101, 'BetNoFullName': '冠军 1', 'BetMoney': 100, 'Odds': 9.0,
             'BetTime': '2026-12-08 10:00:00', 'Account': 'huiyuan111', 'IsCancel': False,
             'SettleStatus': 0, 'MemberReturnWaterRate': 1},
            {'BetId': 2, 'GameId': 2001, 'GameName': '英国赛车', 'PeriodNo': period,
             'BetNo': 201101, 'BetNoFullName': '冠军 1', 'BetMoney': 50, 'Odds': 10.0,
             'BetTime': '2026-12-08 10:01:00', 'Account': 'huiyuan111', 'IsCancel': False,
             'SettleStatus': 0, 'MemberReturnWaterRate': 1},
            {'BetId': 3, 'GameId': 2001, 'GameName': '英国赛车', 'PeriodNo': period,
             'BetNo': 201102, 'BetNoFullName': '冠军 2', 'BetMoney': 30, 'Odds': 9.5,
             'BetTime': '2026-12-08 10:02:00', 'Account': 'huiyuan111', 'IsCancel': False,
             'SettleStatus': 0},
            # 冠亚和计入第三个顶部货量，但不得出现在 2011 过滤行。
            {'BetId': 4, 'GameId': 2001, 'GameName': '英国赛车', 'PeriodNo': period,
             'BetNo': 200103, 'BetNoFullName': '冠亚和 3', 'BetMoney': 20, 'Odds': 40.0,
             'BetTime': '2026-12-08 10:03:00', 'Account': 'huiyuan111', 'IsCancel': False,
             'SettleStatus': 0},
            # 撤单/往期/其它游戏都必须排除。
            {'BetId': 5, 'GameId': 2001, 'PeriodNo': period, 'BetNo': 201101,
             'BetNoFullName': '冠军 1', 'BetMoney': 999, 'Odds': 9.0, 'IsCancel': True, 'SettleStatus': 0},
            {'BetId': 6, 'GameId': 2001, 'PeriodNo': str(self.info['prev_no']), 'BetNo': 201101,
             'BetNoFullName': '冠军 1', 'BetMoney': 999, 'Odds': 9.0, 'IsCancel': False, 'SettleStatus': 0},
            {'BetId': 7, 'GameId': 2300, 'PeriodNo': period, 'BetNo': 201101,
             'BetNoFullName': '串游戏噪音', 'BetMoney': 999, 'Odds': 9.0, 'IsCancel': False, 'SettleStatus': 0},
        ]
        sim._save_json(sim.BETS_FILE, rows)
        return rows

    def test_empty_current_period_matches_fresh_real_schema_baseline(self):
        sim._save_json(sim.BETS_FILE, [])
        payload = sim.api_stat_get_bet_data({'marketTypeIds': ['2011'], 'link': ['1']}, 2001)
        self.assertEqual(payload['Status'], 1)
        data = payload['Data']
        self.assertEqual(data['Level'], 2)
        self.assertIsNone(data['ProxyList'])
        self.assertFalse(data['IsOpenSellCompanyFunction'])
        self.assertFalse(data['IsAllowSell'])
        self.assertEqual(data['SumMoney'], [0.0, 0.0, 0.0])
        self.assertEqual(data['Datas'], [])
        self.assertEqual(data['CurrentPeriodNo'], int(self.info['period_no']))
        self.assertEqual(data['LastDrawPeriodNo'], int(self.info['prev_no']))
        self.assertEqual(len(data['LastDrawNumbers']), 10)
        self.assertIn('DoubleDragon', data)
        self.assertNotIn('RecentDrawResultData', data)

    def test_company_stat_level_is_stable_across_filter_and_refresh(self):
        self.seed_rows()
        for refresh in ('0', '1'):
            query = {'marketTypeIds': ['2011'], 'refresh': [refresh]}
            admin = sim.handle('/g/Stat/GetBetData', query, {}, game_id=2001, end='admin')['Data']
            agent = sim.handle('/Stat/GetBetData', query, {}, game_id=2001, end='agent')['Data']
            self.assertEqual(admin['Level'], 1)
            self.assertEqual(agent['Level'], 2)
            self.assertFalse(admin['IsAllowSell'])
            self.assertEqual(admin['SumMoney'], agent['SumMoney'])
            self.assertEqual(sum(row['BetMoney'] for row in admin['Datas']), 180)

    def test_stat_detail_filters_before_paging_and_uses_effective_stake(self):
        rows = self.seed_rows()
        rows[0]['TotalBetMoney'] = 200
        rows.extend([dict(rows[0], BetId=8, IsSell=True), dict(rows[0], BetId=9, IsCompanyOuterBet=True)])
        sim._save_json(sim.BETS_FILE, rows)
        query = {'betNo': ['201101'], 'action': ['stat.detail'], 'pageSize': ['1']}
        for page, stake in [(1, 200), (2, 50)]:
            detail = sim.api_monitor_bet_list(dict(query, pageIndex=[str(page)]), 2001)['Data']
            self.assertEqual((detail['RecordCount'], detail['PageCount'], detail['TotalBetMoney']), (2, 2, 250))
            self.assertEqual([r['BetMoney'] for r in detail['BetList']], [stake])
        monitor = sim.api_monitor_bet_list(dict(query, action=['monitor.detail']), 2001)['Data']
        self.assertEqual(monitor['BetList'][0]['BetMoney'], 100)

    def test_stat_rows_and_sum_money_reconcile_with_seeded_bets(self):
        self.seed_rows()
        payload = sim.api_stat_get_bet_data({'marketTypeIds': ['2011'], 'link': ['1']}, 2001)
        data = payload['Data']
        rows = {int(r['BetNo']): r for r in data['Datas']}
        self.assertEqual(sorted(rows), [201101, 201102])

        row = rows[201101]
        self.assertEqual(row['BetCount'], 2)
        self.assertEqual(row['BetMoney'], 150.0)
        self.assertEqual(row['RiskMoney'], 7.5)       # 150 * 5%
        self.assertEqual(row['WaterMoney'], -1.5)     # 两笔各 1% 退水
        self.assertAlmostEqual(row['AvgOdds'], (100 * 9.0 + 50 * 10.0) / 150.0, places=8)
        self.assertEqual(row['MaxLoss'], 70.0)        # 7.5 * 9.333333...
        self.assertEqual(row['ProfitMoney'], -62.5)   # 7.5 - 70
        # 同 MarketType 总占成 9.0，总退水 -1.5；本项 MaxLoss=70。
        self.assertEqual(row['PreProfitMoney'], -62.5)

        row2 = rows[201102]
        self.assertEqual(row2['BetCount'], 1)
        self.assertEqual(row2['BetMoney'], 30.0)
        self.assertEqual(row2['RiskMoney'], 1.5)
        self.assertEqual(row2['MaxLoss'], 14.25)
        self.assertEqual(row2['ProfitMoney'], -12.75)
        self.assertEqual(row2['PreProfitMoney'], -6.75)

        # 顶部货量：单码 180；两面 0；冠亚和 20。撤单/往期/跨游戏不计。
        self.assertEqual(data['SumMoney'], [180.0, 0.0, 20.0])

    def test_market_filter_can_show_liangmian_rows(self):
        period = str(self.info['period_no'])
        sim._save_json(sim.BETS_FILE, [
            {'BetId': 11, 'GameId': 2001, 'PeriodNo': period, 'BetNo': 201201,
             'BetNoFullName': '冠军 大', 'BetMoney': 100, 'Odds': 2.0, 'IsCancel': False, 'SettleStatus': 0},
            {'BetId': 12, 'GameId': 2001, 'PeriodNo': period, 'BetNo': 201202,
             'BetNoFullName': '冠军 小', 'BetMoney': 25, 'Odds': 1.8, 'IsCancel': False, 'SettleStatus': 0},
        ])
        payload = sim.api_stat_get_bet_data({'marketTypeIds': ['2012,2013,2014'], 'link': ['2']}, 2001)
        rows = {int(r['BetNo']): r for r in payload['Data']['Datas']}
        self.assertEqual(sorted(rows), [201201, 201202])
        # 同盘口总占成 6.25；冠军大 MaxLoss=10，预计盈亏=-3.75。
        self.assertEqual(rows[201201]['MaxLoss'], 10.0)
        self.assertEqual(rows[201201]['PreProfitMoney'], -3.75)
        self.assertEqual(rows[201202]['MaxLoss'], 2.25)
        self.assertEqual(rows[201202]['PreProfitMoney'], 4.0)
        self.assertEqual(payload['Data']['SumMoney'], [0.0, 125.0, 0.0])

    def test_sell_detail_error_and_explicit_sell_rows(self):
        self.assertEqual(sim.api_stat_sell_detail_initial({}, 2001), {'Status': 2, 'Data': '传入的期号错误：0'})
        period = int(self.info['period_no'])
        sim._save_json(sim.BETS_FILE, [
            {'BetId': 21, 'GameId': 2001, 'PeriodNo': str(period), 'BetNo': 201101,
             'BetNoFullName': '冠军 1', 'BetMoney': 100, 'Odds': 9.0, 'IsCancel': False,
             'SettleStatus': 0, 'Account': 'ordinary-member'},
            {'BetId': 22, 'GameId': 2001, 'PeriodNo': str(period), 'BetNo': 201101,
             'BetNoFullName': '冠军 1', 'BetMoney': 40, 'Odds': 9.0, 'IsCancel': False,
             'SettleStatus': 0, 'IsSell': True, 'BetWayName': '后台补货',
             'OperatorAccount': 'zzkk688888', 'SellAccount': 'company', 'HandicapName': 'A',
             'BetTime': '2026-12-08 10:05:00', 'MemberReturnWaterRate': 0.5},
        ])
        payload = sim.api_stat_sell_detail_initial({'periodNo': [str(period)], 'marketTypeIds': ['2011']}, 2001)
        self.assertEqual(payload['Status'], 1)
        data = payload['Data']
        self.assertIn('MarketCategorys', data)
        self.assertIn('Periods', data)
        self.assertEqual(len(data['Datas']), 1)
        row = data['Datas'][0]
        self.assertEqual(row['BetId'], 22)
        self.assertEqual(row['BetWayName'], '后台补货')
        self.assertEqual(row['BetMoney'], 40.0)
        self.assertEqual(row['MemberReturnWaterRate'], 0.5)
        self.assertEqual(row['MarketCategoryId'], 2011)
        # 补仓是 hedging/外补，不进入会员下注货量主表。
        stat = sim.api_stat_get_bet_data({'marketTypeIds': ['2011'], 'link': ['1']}, 2001)['Data']
        self.assertEqual(len(stat['Datas']), 1)
        self.assertEqual(stat['Datas'][0]['BetMoney'], 100.0)

    def test_type3_type4_schema_lengths_and_game_isolation(self):
        period = str(self.info['period_no'])
        sim._save_json(sim.BETS_FILE, [
            {'BetId': 31, 'GameId': 2202, 'PeriodNo': period, 'BetNo': 401101,
             'BetNoFullName': '第一球 1', 'BetMoney': 10, 'Odds': 18.0, 'IsCancel': False, 'SettleStatus': 0},
            {'BetId': 32, 'GameId': 2300, 'PeriodNo': period, 'BetNo': 1300104,
             'BetNoFullName': '点数 4', 'BetMoney': 20, 'Odds': 50.0, 'IsCancel': False, 'SettleStatus': 0},
        ])
        p3 = sim.api_stat_get_bet_data({'marketTypeIds': ['4011'], 'link': ['1']}, 2202)['Data']
        p4 = sim.api_stat_get_bet_data({'marketTypeIds': ['13001'], 'link': ['1']}, 2300)['Data']
        self.assertEqual(len(p3['SumMoney']), 7)
        self.assertEqual(len(p4['SumMoney']), 5)
        self.assertEqual([int(r['BetNo']) for r in p3['Datas']], [401101])
        self.assertEqual([int(r['BetNo']) for r in p4['Datas']], [1300104])
        self.assertEqual(p3['SumMoney'][0], 10.0)
        self.assertEqual(p4['SumMoney'][0], 20.0)
        self.assertIn('RecentDrawResult', p3)
        self.assertIn('RecentDrawResultData', p4)


if __name__ == '__main__':
    unittest.main(verbosity=2)
