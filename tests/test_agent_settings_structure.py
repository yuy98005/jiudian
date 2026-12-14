#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""代理端系统设置 mock 结构回归。"""
import json
import os
import unittest

BASE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'daxin-agent', 'mock', 'data')

class AgentSettingsStructureTest(unittest.TestCase):
    def load(self, rel):
        with open(os.path.join(BASE, rel), encoding='utf-8') as f:
            return json.load(f)['Data']

    def test_manual_odds_reduce_shape(self):
        d = self.load('SettingOddsReduce/GetSettingOddsReduce.json')
        self.assertGreaterEqual(len(d['Main']), 2)
        self.assertIn('MarketCategoryId', d['Main'][0])
        # API 原始契约是 Main+Details；Details1/Details2 是浏览器 G.format.oddsreduce
        # 按 ItemValue 分组后的渲染模型，不应出现在接口 mock 里。
        self.assertGreaterEqual(len(d['Details']), 10)
        self.assertNotIn('Details1', d)
        self.assertNotIn('Details2', d)
        self.assertGreaterEqual(len(d['SyncGameList']), 1)

    def test_auto_odds_reduce_shape(self):
        d = self.load('SettingOddsReduce/GetSettingOddsAutoReduce.json')
        self.assertEqual(len(d['TypeDatas']), 2)
        self.assertEqual(len(d['TypeDatas'][0]['Details']), 25)
        self.assertIn('SyncGameList', d)

    def test_subcompany_odds_reduce_shape(self):
        d = self.load('SettingSubCompanyOddsReduce/GetSubCompanySettingOddsReduce.json')
        # 2026-12-08 B9 真实站九游戏取证：接口返回扁平 Details；Details1/Details2
        # 是前端 G.format.oddsreduce 渲染前临时拆分出来的结构，不属于服务端 schema。
        self.assertGreaterEqual(len(d['Main']), 2)
        self.assertIn('MarketCategoryId', d['Main'][0])
        self.assertIn('HoldMoney', d['Main'][0])
        self.assertIn('OddsReduce', d['Main'][0])
        self.assertGreaterEqual(len(d['Details']), 10)
        self.assertIn('ItemType', d['Details'][0])
        self.assertIn('ItemValue', d['Details'][0])
        self.assertIn('IsEnabled', d)
        self.assertIn('SyncGameList', d)
        self.assertNotIn('Details1', d)
        self.assertNotIn('Details2', d)

    def test_account_returnwater_shape(self):
        d = self.load('Member/GetMemberQuickLimitWater.json')
        # 2026-12-08 已拿到真实成功初始化响应；MemberLevel/MarketTypeSubFlag/quicklimit_name
        # 是早期推断字段，真实 schema 不包含，不能再按旧口径要求。
        for key in (
            'MemberId', 'CompanyId', 'GameId', 'GameType', 'CompetitionId',
            'Competitions', 'MemberAvailableGames', 'SameTypeGames', 'BalanceGroup',
            'WaterMode', 'WaterStep', 'IsDefaultSource',
            'IsHaveSevenStarGame', 'IsCanNotModifyWater', 'IsCanModifyBetLimit',
            'IsCanModifyWelfareRate', 'EarnWaterHandicap', 'QuickLimitWaterSettings',
            'SevenStarLimitWaterSetting', 'LimitWaterSetting',
        ):
            self.assertIn(key, d)
        self.assertGreaterEqual(len(d['MemberAvailableGames']), 1)
        self.assertGreaterEqual(len(d['EarnWaterHandicap']), 1)
        self.assertGreaterEqual(len(d['LimitWaterSetting']), 1)
        earn = d['EarnWaterHandicap'][0]
        for key in ('BalanceGroup', 'BalanceGroupName', 'ParentEarnWater', 'HandicapIds', 'ParentHandicapIds'):
            self.assertIn(key, earn)
        setting = d['LimitWaterSetting'][0]
        for key in (
            'MarketTypeId', 'MarketTypeName', 'MarketTypeSubName',
            'OneBetMin', 'OneBetMax', 'OneItemMax',
            'ParentOneBetMin', 'ParentOneBetMax', 'ParentOneItemMax',
            'WaterRowSpanCount', 'WaterSettingList',
        ):
            self.assertIn(key, setting)
        self.assertGreaterEqual(len(setting['WaterSettingList']), 1)
        water = setting['WaterSettingList'][0]
        for key in ('HandicapId', 'MarketTypeId', 'MarketTypeName', 'ReturnWaterRate', 'ReturnWaterRateLimit'):
            self.assertIn(key, water)

if __name__ == '__main__':
    unittest.main()
