#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""D9：方式投与注单字段/今日盈亏联动。"""
import json
import os
import sys
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'shared'))

import daxin_test_isolation  # noqa: F401
import sim  # noqa: E402


def body(payload):
    return {'data': [json.dumps(payload, ensure_ascii=False)]}


def position_payload():
    return {
        'SettingName': 'D9联动方案', 'MoneyMode': '0', 'MoneyReturnMode': '1',
        'MoneyBetList': '20', 'MaxWinMoney': '0', 'MaxLoseMoney': '0',
        'Details': [{'Position': '1', 'BetOption': ['11', '13']}],
    }


class WaybetBetLinkageD9Test(unittest.TestCase):
    def setUp(self):
        self.files = {}
        for fp in (sim.STATE_FILE, sim.BETS_FILE):
            with open(fp, 'rb') as fh:
                self.files[fp] = fh.read()
        self.orig_period_info = sim.period_info
        self.orig_biz = sim.is_business_open
        sim.is_business_open = lambda ts=None: True
        self.period = '20200101001'
        info = dict(sim.period_info())
        info.update({'period_no': self.period, 'prev_no': '20200101000', 'is_closed': False, 'close_cd': 100, 'draw_cd': 130})
        sim.period_info = lambda ts=None, game_id=None: dict(info)
        sim._save_json(sim.STATE_FILE, {
            'open': True, 'paused': False, 'balance': 1000.0, 'credit': 100000.0,
            'adjust': {}, 'waybet': {},
        })
        sim._save_json(sim.BETS_FILE, [])

    def tearDown(self):
        sim.period_info = self.orig_period_info
        sim.is_business_open = self.orig_biz
        for fp, data in self.files.items():
            tmp = fp + '.restoretmp'
            with open(tmp, 'wb') as fh:
                fh.write(data)
            os.replace(tmp, fp)

    def create_enabled_position_waybet(self):
        # 本测试验证“手工/既有注单字段联动”，不是自动引擎；保持方案停用，
        # 避免启用后引擎按新语义先自动下注，干扰这里的单笔对账。
        r = sim.handle('/WayBet/CreatePosition/', {}, body(position_payload()), game_id=2001)
        self.assertEqual(r, {'Status': 1, 'Data': None})
        return sim.handle('/WayBet/List/', {}, {}, game_id=2001)['Data']['Settings'][0]

    def bet_body(self, bet_no, odds, waybet_id=None):
        item = {'BetNo': bet_no, 'Odds': odds, 'BetMoney': 20}
        if waybet_id:
            item['WayBetPkId'] = waybet_id
            item['WayBetMoney'] = 20
        return {'betParams': [json.dumps({'BetItems': [item], 'PeriodNo': self.period}, ensure_ascii=False)]}

    def test_linked_bet_fields_and_today_profit_aggregate(self):
        waybet = self.create_enabled_position_waybet()
        nums = sim.draw_numbers(self.period, 2001)
        lose_num = (nums[0] % 10) + 1
        lose_no = 201100 + lose_num
        data = sim.api_bet_data({}, {}, 2001)['Data']
        odds_row = next(r for r in data['OddsDatas'] if int(r['BetNo']) == lose_no)

        r = sim.api_do_bet(self.bet_body(lose_no, odds_row['Odds'], waybet['SettingId']), game_id=2001)
        self.assertEqual(r['Status'], 1, r)
        item = r['Data']['BetItems'][0]
        self.assertEqual(item['WayBetPkId'], waybet['SettingId'])
        self.assertEqual(float(item['WayBetMoney']), 20.0)

        linked = sim._bets()[0]
        self.assertEqual(linked['WayBetPkId'], waybet['SettingId'])
        self.assertEqual(linked['WayBetMoney'], 20.0)
        self.assertTrue(linked['IsWayBet'])

        # 同期普通注单不纳入方式投聚合，验证不是简单按期汇总。
        r2 = sim.api_do_bet(self.bet_body(lose_no, odds_row['Odds']), game_id=2001)
        self.assertEqual(r2['Status'], 1, r2)
        normal = next(x for x in sim._bets() if not x.get('WayBetPkId'))
        self.assertFalse(normal['IsWayBet'])

        sim.settle_due_bets(time.time())
        linked = next(x for x in sim._bets() if int(x.get('WayBetPkId') or 0) == waybet['SettingId'])
        self.assertEqual(linked['SettleStatus'], 1)
        self.assertEqual(linked['ResultStatus'], '输')
        self.assertEqual(linked['MemberProfitMoney'], -20.0)
        self.assertEqual(linked['MemberWaterMoney'], 0.173)
        self.assertEqual(linked['MemberNetProfitMoney'], -19.827)

        listed = sim.handle('/WayBet/List/', {}, {}, game_id=2001)['Data']['Settings'][0]
        linked_count = sum(1 for x in sim._bets() if int(x.get('WayBetPkId') or 0) == waybet['SettingId'])
        self.assertEqual(linked_count, 1)
        self.assertEqual(listed['BetMoney'], '20')  # 真实非空证据：BetMoney 是配置金额字符串
        self.assertEqual(listed['TodayProfitMoney'], -19.827)

        all_row = next(x for x in sim.handle('/WayBet/AllList/', {}, {}, game_id=2001)['Data']['Settings']
                       if x['SettingId'] == waybet['SettingId'])
        self.assertEqual(all_row['TodayProfitMoney'], -19.827)

    def test_disabled_or_deleted_waybet_does_not_hide_existing_bet_linkage(self):
        waybet = self.create_enabled_position_waybet()
        nums = sim.draw_numbers(self.period, 2001)
        bet_no = 201100 + nums[0]
        data = sim.api_bet_data({}, {}, 2001)['Data']
        odds_row = next(r for r in data['OddsDatas'] if int(r['BetNo']) == bet_no)
        r = sim.api_do_bet(self.bet_body(bet_no, odds_row['Odds'], waybet['SettingId']), game_id=2001)
        self.assertEqual(r['Status'], 1, r)
        sim.settle_due_bets(time.time())
        self.assertTrue(sim._bets()[0]['IsWayBet'])

        sw = sim.handle('/WayBet/SuspendOrRun/', {}, {
            'Status': ['0'], 'SettingIds': [json.dumps([waybet['SettingId']])]
        }, game_id=2001)
        self.assertEqual(sw['Status'], 1)
        listed = sim.handle('/WayBet/List/', {}, {}, game_id=2001)['Data']['Settings'][0]
        self.assertIs(listed['IsEnabled'], False)  # 真实 List 输出 JSON boolean
        linked_count = sum(1 for x in sim._bets() if int(x.get('WayBetPkId') or 0) == waybet['SettingId'])
        self.assertEqual(linked_count, 1)
        self.assertGreater(listed['TodayProfitMoney'], 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
