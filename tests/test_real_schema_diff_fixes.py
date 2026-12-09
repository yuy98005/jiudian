#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""真实证据 schema 比对修复固化：GetStatus / GetPackageBets。"""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'shared'))
import daxin_test_isolation  # noqa: F401
import sim


class RealSchemaDiffFixesTest(unittest.TestCase):
    def test_agent_getstatus_real_schema(self):
        for gid in (2001, 2102, 2202, 2300):
            r = sim.handle('/App/GetStatus', {'_local_memberid': ['4327465']}, {}, '', game_id=gid, end='agent')
            self.assertEqual(set((r.get('Data') or {}).keys()), {'MemberCount', 'IsGameFastClosed'}, gid)
            self.assertNotIn('IsOpen', r['Data'])
            self.assertNotIn('IsPaused', r['Data'])

    def test_member_package_bets_schema(self):
        for gid in (2001, 2103, 2202, 2301):
            r = sim.handle('/App/GetPackageBets', {'_local_memberid': ['4327489']}, {}, '', game_id=gid, end='member')
            self.assertEqual(r.get('Status'), 1, gid)
            want = {'PeriodNo', 'PackageCount', 'PageIndex', 'PageCount', 'RecordCount', 'Bets', 'BetMoneySum', 'ProfitMoneySum'}
            self.assertEqual(set((r.get('Data') or {}).keys()), want, gid)

    def test_agent_package_bets_not_fake_success(self):
        r = sim.handle('/App/GetPackageBets', {'_local_memberid': ['4327465']}, {}, '', game_id=2300, end='agent')
        # 代理端无真实成功证据：不得冒充成功 schema
        self.assertNotEqual((r or {}).get('Status'), 1)

    def test_games_hold_money_schema(self):
        r = sim.handle('/Games/GetHoldMoney', {'_local_memberid': ['4327465']}, {}, '', game_id=2001, end='agent')
        self.assertEqual(len(r['Data']), 17)
        for k in ('2001', '2103', '2401', '2109'):
            self.assertIn(k, r['Data'])

    def test_lower_member_count_has_current_level(self):
        r = sim.handle('/Member/GetLowerMemberCount', {'_local_memberid': ['4327465']}, {}, '', game_id=2001, end='agent')
        self.assertIn('CurrentMemberLevel', r['Data'])
        self.assertEqual(r['Data']['CurrentMemberLevel'], 2)
        self.assertIn('MemberCountList', r['Data'])

    def test_setting_sell_data_schema(self):
        want = {2001: 6, 2102: 9, 2202: 13, 2300: 7, 2003: 6, 2103: 9, 2203: 13, 2301: 7, 2002: 6}
        for gid, n in want.items():
            r = sim.handle('/SettingSell/GetSettingSellData', {'_local_memberid': ['4327465']}, {}, '', game_id=gid, end='agent')
            rows = (r or {}).get('Data', {}).get('SettingSellData') or []
            self.assertEqual(len(rows), n, gid)
            self.assertEqual(set(rows[0].keys()), {'MarketCategoryId', 'SettingValue', 'SellType'}, gid)

    def test_subcompany_odds_reduce_schema(self):
        want = {2001: 16, 2102: 16, 2202: 26, 2300: 20, 2203: 26, 2301: 20}
        for gid, n in want.items():
            r = sim.handle('/SettingSubCompanyOddsReduce/GetSubCompanySettingOddsReduce',
                           {'_local_memberid': ['4327465']}, {}, '', game_id=gid, end='agent')
            d = (r or {}).get('Data') or {}
            self.assertEqual(len(d.get('Main') or []), 2, gid)
            self.assertEqual(len(d.get('Details') or []), n, gid)
            self.assertEqual(set((d['Main'][0] or {}).keys()), {'MarketCategoryId', 'HoldMoney', 'OddsReduce'}, gid)
            self.assertEqual(set((d['Details'][0] or {}).keys()), {'ItemType', 'ItemValue', 'HoldMoney', 'OddsReduce'}, gid)
        # 真实取证值抽查：2202 Main 4011 = 25555/0.03
        r = sim.handle('/SettingSubCompanyOddsReduce/GetSubCompanySettingOddsReduce',
                       {'_local_memberid': ['4327465']}, {}, '', game_id=2202, end='agent')
        m0 = r['Data']['Main'][0]
        self.assertEqual((m0['MarketCategoryId'], m0['HoldMoney'], m0['OddsReduce']), (4011, 25555, 0.03))


if __name__ == '__main__':
    unittest.main()
