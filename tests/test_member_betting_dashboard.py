#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""会员端下注盘口、顶部开奖与方式投回归。"""
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'shared'))
import daxin_test_isolation  # noqa: F401
import sim

MEMBER = os.path.join(ROOT, 'daxin-member')
STATE_FILE = sim.STATE_FILE


class MemberBettingDashboardTest(unittest.TestCase):
    def test_type1_guanyuan_has_sum_numbers_and_twoside(self):
        mt = json.dumps(['2001', '2002', '2003'])
        r = sim.api_bet_data({}, {'MarketTypeIds': mt}, 2001)
        rows = r['Data']['OddsDatas']
        by_no = {int(x['BetNo']): x for x in rows}
        for betno in range(200103, 200120):
            self.assertIn(betno, by_no)
            self.assertEqual(by_no[betno]['MarketTypeId'], 2001)
        self.assertEqual(by_no[200201]['MarketTypeId'], 2002)
        self.assertEqual(by_no[200202]['MarketTypeId'], 2002)
        self.assertEqual(by_no[200301]['MarketTypeId'], 2003)
        self.assertEqual(by_no[200302]['MarketTypeId'], 2003)
        self.assertEqual(len(rows), 21)

    def test_type1_blueprint_rows_are_merged_not_replaced(self):
        # 两面盘真实蓝本只有 54 行；合并基础盘口后仍要有 1~10 数字与冠亚数字。
        r = sim.api_bet_data({}, {}, 2001)
        rows = r['Data']['OddsDatas']
        mt = {int(x['MarketTypeId']) for x in rows}
        self.assertIn(2001, mt)  # 冠亚数字
        self.assertIn(2011, mt)  # 冠军数字
        self.assertIn(2021, mt)  # 亚军数字
        self.assertGreaterEqual(len(rows), 171)

    def test_latest_draw_schema_by_game_type(self):
        expected = {
            2001: (1, 10),
            2102: (2, 5),
            2202: (3, 8),
            2300: (4, 3),
        }
        for gid, (gtype, count) in expected.items():
            data = sim.api_latest_draw({'GameId': str(gid)}, gid)['Data']
            self.assertEqual(data['GameType'], gtype)
            self.assertEqual(data['GameName'], sim.game_config(gid)['GameName'])
            for i in range(1, count + 1):
                self.assertIn('Ball%d' % i, data)
            self.assertNotIn('Ball%d' % (count + 1), data)
            self.assertIn('SumValue', data)
            self.assertIn('BigSmall', data)
            self.assertIn('SingleDouble', data)
        self.assertIn('Code1DragonTiger', sim.api_latest_draw({}, 2001)['Data'])
        self.assertIn('FrontThree', sim.api_latest_draw({}, 2102)['Data'])
        self.assertIn('TailBigSmall', sim.api_latest_draw({}, 2202)['Data'])

    def test_game_status_template_is_dynamic_and_type_aware(self):
        fp = os.path.join(MEMBER, 'webroot', '_pages', 'game_status.html')
        html = open(fp, encoding='utf-8').read()
        self.assertNotIn('20261207020', html)  # 不再固化 capture 旧快照
        self.assertNotIn('ball-10', html)      # 不再硬编码单个赛车号码
        for cls in ('ball-pk10', 'ball-ssc', 'ball-klsf', 'ball-k3'):
            self.assertIn(cls, html)
        self.assertIn('Data.GameType == 1', html)
        self.assertIn('Data.GameType == 4', html)
        # 页面无 DOCTYPE，table/td 在 quirks 模式不会继承 .result-view 浅色；
        # 必须显式继承，否则顶部文案会变成黑色，和真实站不一致。
        self.assertIn('.result-view table,.result-view td', html)
        self.assertIn('color:inherit', html)

    def test_result_modules_refresh_immediately(self):
        fps = [os.path.join(MEMBER, 'webroot', 'g', 'Scripts', 'module.js')]
        fps += [os.path.join(MEMBER, 'webroot', 'game-assets', typ, 'Scripts', 'module.js')
                for typ in ('type1', 'type2', 'type3', 'type4')]
        for fp in fps:
            js = open(fp, encoding='utf-8').read()
            self.assertIn('t.get_data(),setInterval(function(){t.get_data()},5e3)', js, fp)


class MemberWaybetApiTest(unittest.TestCase):
    def setUp(self):
        self.old = ''
        if os.path.exists(STATE_FILE):
            self.old = open(STATE_FILE, encoding='utf-8').read()
        # 清出独立 waybet 状态，避免测试间污染。
        st = sim._state()
        st['waybet'] = {}
        sim._save_json(STATE_FILE, st)

    def tearDown(self):
        if self.old:
            open(STATE_FILE, 'w', encoding='utf-8').write(self.old)

    def test_empty_list_schema_matches_real_capture(self):
        r = sim.handle('/WayBet/List/', {}, {}, game_id=2001)
        self.assertEqual(r['Status'], 1)
        self.assertEqual(r['Data']['Settings'], [])
        self.assertEqual(r['Data']['GameId'], 2001)

    def test_position_crud_detail_and_status(self):
        payload = {
            'data': json.dumps({
                'SettingName': '回归方案',
                'MoneyMode': '0',
                'MoneyReturnMode': '1',
                'MoneyBetList': '1,2',
                'MaxWinMoney': '',
                'MaxLoseMoney': '',
                'Details': [{'Position': '1', 'BetOption': ['11', '13']}],
            }, ensure_ascii=False)
        }
        r = sim.handle('/WayBet/CreatePosition/', {}, payload, game_id=2001)
        self.assertEqual(r['Status'], 1)

        rows = sim.handle('/WayBet/List/', {}, {}, game_id=2001)['Data']['Settings']
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row['SettingName'], '回归方案')
        # 2026-12-09 真实非空证据：游戏内 List 行 GameId=0/GameName=null，
        # Position 行名为“指定位置”，IsEnabled 是 JSON boolean，BetMoney 是配置金额字符串。
        self.assertEqual(row['GameId'], 0)
        self.assertIsNone(row['GameName'])
        self.assertEqual(row['WayBetName'], '指定位置')
        self.assertIs(row['IsEnabled'], False)
        self.assertEqual(row['BetMoney'], '1')

        detail = sim.handle('/waybet/detail', {'Id': [str(row['SettingId'])]}, {}, game_id=2001)
        self.assertEqual(detail['Data'][0]['Position'], '冠军')
        self.assertEqual(detail['Data'][0]['Content'], '大、单')

        sw = sim.handle('/WayBet/SuspendOrRun/', {}, {
            'Status': ['1'], 'SettingIds': [json.dumps([row['SettingId']])]
        }, game_id=2001)
        self.assertEqual(sw['Status'], 1)
        row2 = sim.handle('/WayBet/List/', {}, {}, game_id=2001)['Data']['Settings'][0]
        self.assertIs(row2['IsEnabled'], True)

        edit = sim.handle('/WayBet/GetPositionDetail/', {'Id': [str(row['SettingId'])]}, {}, game_id=2001)
        self.assertEqual(edit['Data']['SettingId'], row['SettingId'])
        self.assertEqual(edit['Data']['Details'][0]['BetOption'], ['11', '13'])

        dele = sim.handle('/WayBet/Delete/', {}, {'SettingIds': [json.dumps([row['SettingId']])]}, game_id=2001)
        self.assertEqual(dele['Status'], 1)
        self.assertEqual(sim.handle('/WayBet/List/', {}, {}, game_id=2001)['Data']['Settings'], [])


class MemberUpstreamBoundaryTest(unittest.TestCase):
    def test_waybet_edit_detail_missing_id_matches_upstream_error(self):
        for kind in ('Position', 'Double', 'Dragon', 'Draw', 'Track'):
            r = sim.handle('/WayBet/Get%sDetail/' % kind, {}, {}, game_id=2001)
            self.assertEqual(r['Status'], 2)
            self.assertEqual(r['Data'], '参数错误(C1)')

    def test_history_summary_and_period_require_date_like_upstream(self):
        for path in ('/Member/GetBetDateSummary', '/Member/GetBetPeriodSummary'):
            r = sim.handle(path, {}, {}, game_id=2001)
            self.assertEqual(r['Status'], 2)
            self.assertEqual(r['Data'], '参数错误(C1)')
            ok = sim.handle(path, {'date': '2026-12-08'}, {}, game_id=2001)
            self.assertEqual(ok['Status'], 1)
            self.assertIn('Data', ok)

    def test_type2_guoguan_matches_upstream_business_error(self):
        mt = json.dumps(['1832', '1833', '1834', '1835', '1836', '1837', '1838', '1839', '1830', '1110', '1120', '1130', '1140'])
        for gid in (2102, 2103):
            r = sim.api_bet_data({'MarketTypeIds': [mt], 'Link': ['guoguan']}, {}, gid)
            self.assertEqual(r, {'Status': 2, 'Data': '获取号码赔率错误'})
        ok = sim.api_bet_data({'MarketTypeIds': [json.dumps(['1012'])], 'Link': ['zhengh']}, {}, 2102)
        self.assertEqual(ok['Status'], 1)


if __name__ == '__main__':
    unittest.main()
