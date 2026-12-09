#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""D9：方式投自动策略引擎 deterministic 回归。

说明：五类触发条件与金额模式来自真实前端“设置说明”；引擎调度与具体状态机
属于本地结构推断，测试只锁定这些明确声明的本地语义，不伪装成真实上游抓包事实。
"""
import copy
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


def base_payload(name, money='10,20,40', mode='0'):
    return {
        'SettingName': name, 'MoneyMode': mode, 'MoneyReturnMode': '1',
        'MoneyBetList': money, 'MaxWinMoney': '0', 'MaxLoseMoney': '0',
    }


class WaybetAutoEngineD9Test(unittest.TestCase):
    def setUp(self):
        self.files = {}
        for fp in (sim.STATE_FILE, sim.BETS_FILE):
            with open(fp, 'rb') as fh:
                self.files[fp] = fh.read()
        self.orig_period_info = sim.period_info
        self.orig_biz = sim.is_business_open
        sim.is_business_open = lambda ts=None: True
        self.orig_draw_numbers = sim.draw_numbers
        self.orig_period_no_to_ts = sim.period_no_to_ts
        self.period_index = 10
        self.draw_ts = time.time() + 3600
        self.nums = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]

        def fake_period_info(ts=None, game_id=None):
            info = dict(self.orig_period_info(ts, game_id=game_id))
            info.update({
                'period_no': '20200101%03d' % self.period_index,
                'prev_no': '20200101%03d' % (self.period_index - 1),
                'index': self.period_index,
                'is_closed': False,
                'close_cd': 100,
                'draw_cd': 130,
            })
            return info

        sim.period_info = fake_period_info
        sim.draw_numbers = lambda period_no, game_id=None: list(self.nums)
        sim.period_no_to_ts = lambda period_no, game_id=None: self.draw_ts
        sim._save_json(sim.STATE_FILE, {
            'open': True, 'paused': False, 'balance': 100000.0, 'credit': 100000.0,
            'adjust': {}, 'waybet': {},
        })
        sim._save_json(sim.BETS_FILE, [])

    def tearDown(self):
        sim.period_info = self.orig_period_info
        sim.is_business_open = self.orig_biz
        sim.draw_numbers = self.orig_draw_numbers
        sim.period_no_to_ts = self.orig_period_no_to_ts
        for fp, data in self.files.items():
            tmp = fp + '.restoretmp'
            with open(tmp, 'wb') as fh:
                fh.write(data)
            os.replace(tmp, fp)

    def reset_rows(self):
        st = sim._state()
        st['waybet'] = {}
        st['waybet_runtime'] = {'progress': {}, 'evaluated': {}}
        sim._save_json(sim.STATE_FILE, st)
        sim._save_json(sim.BETS_FILE, [])

    def create(self, kind, payload, gid=2001, enable=True):
        suffix = {'position': 'Position', 'double': 'Double', 'dragon': 'Dragon', 'draw': 'Draw', 'track': 'Track'}[kind]
        r = sim.handle('/WayBet/Create%s/' % suffix, {}, body(payload), game_id=gid)
        self.assertEqual(r, {'Status': 1, 'Data': None}, (kind, r))
        row = sim.handle('/WayBet/List/', {}, {}, game_id=gid)['Data']['Settings'][-1]
        if enable:
            sw = sim.handle('/WayBet/SuspendOrRun/', {}, {
                'Status': ['1'], 'SettingIds': [json.dumps([row['SettingId']])]
            }, game_id=gid)
            self.assertEqual(sw['Status'], 1, sw)
            row['IsEnabled'] = 1
        return row

    def run_engine(self, gid=2001):
        return sim.run_waybet_engine(gid, time.time())

    def betnos(self):
        return [int(b['BetNo']) for b in sim._bets() if b.get('IsWayBet')]

    def advance_period(self, step=1):
        self.period_index += step
        self.draw_ts = time.time() + 3600

    def settle_now(self):
        self.draw_ts = time.time() - 1
        self.assertTrue(sim.settle_due_bets(time.time()))

    def test_position_auto_generates_once_per_period_and_fixed_amount(self):
        p = base_payload('自动指定位置', money='10,20,40', mode='0')
        p['Details'] = [{'Position': '1', 'BetOption': ['11', '13']}]
        row = self.create('position', p)
        result = self.run_engine()
        self.assertEqual(result['generated'], 2)
        self.assertEqual(sorted(self.betnos()), [201201, 201301])
        for bet in sim._bets():
            self.assertEqual(bet['WayBetPkId'], row['SettingId'])
            self.assertEqual(bet['BetMoney'], 10.0)
            self.assertTrue(bet['IsWayBet'])
        again = self.run_engine()
        self.assertEqual((again['generated'], again['evaluated']), (0, 0))
        self.assertEqual(len(sim._bets()), 2)
        self.advance_period()
        third = self.run_engine()
        self.assertEqual(third['generated'], 2)
        self.assertEqual(len(sim._bets()), 4)
        self.assertEqual(len({b['PeriodNo'] for b in sim._bets()}), 2)

    def test_losing_doubling_progresses_per_betno_and_win_returns_to_first(self):
        p = base_payload('不中翻倍', money='10,20,40', mode='2')
        p['Details'] = [{'Position': '1', 'BetOption': ['11']}]
        row = self.create('position', p)
        # 冠军 1 是小，买大连续两期不中：10 → 20。
        self.nums[0] = 1
        self.run_engine()
        self.assertEqual(sim._bets()[0]['BetMoney'], 10.0)
        self.settle_now()
        self.advance_period()
        self.run_engine()
        self.assertEqual(sim._bets()[0]['BetMoney'], 20.0)
        self.settle_now()
        # 第三期改成大，中奖后 MoneyReturnMode=1 回第一个金额。
        self.nums[0] = 6
        self.advance_period()
        self.run_engine()
        self.assertEqual(sim._bets()[0]['BetMoney'], 40.0)
        self.settle_now()
        key = sim._waybet_progress_key(row['SettingId'], 201201)
        self.assertEqual((sim._state()['waybet_runtime']['progress']).get(key, 0), 0)
        self.advance_period()
        self.run_engine()
        self.assertEqual(sim._bets()[0]['BetMoney'], 10.0)

    def test_win_doubling_only_progresses_winning_item(self):
        p = base_payload('中翻倍', money='10,20', mode='1')
        p['Details'] = [{'Position': '1', 'BetOption': ['11', '13']}]
        self.create('position', p)
        # 冠军 6：大中、单双为双，因此只有“大”这一投注项升级。
        self.nums[0] = 6
        self.run_engine()
        self.settle_now()
        self.advance_period()
        self.run_engine()
        by_no = {int(b['BetNo']): b for b in sim._bets() if b['PeriodNo'] == '20200101%03d' % self.period_index}
        self.assertEqual(by_no[201201]['BetMoney'], 20.0)
        self.assertEqual(by_no[201301]['BetMoney'], 10.0)

    def test_daily_stop_loss_disables_without_canceling_existing_bets(self):
        p = base_payload('止损停止', money='10', mode='0')
        p['MaxLoseMoney'] = '9'
        p['Details'] = [{'Position': '1', 'BetOption': ['11']}]
        row = self.create('position', p)
        self.nums[0] = 1  # 买大不中，净亏约 9.83，达到止损 9。
        self.run_engine()
        self.assertEqual(len(sim._bets()), 1)
        self.settle_now()
        self.advance_period()
        result = self.run_engine()
        self.assertEqual(result['generated'], 0)
        stored = sim._waybet_find(row['SettingId'], 2001)
        self.assertEqual(stored['IsEnabled'], 0)
        self.assertEqual(stored.get('StoppedReason'), '达到当日止盈/止损金额')
        self.assertEqual(len(sim._bets()), 1)  # 已有注单不撤销，也不补新单

    def test_conditional_draw_track_and_follow_target_mapping(self):
        cases = []
        # 开某投某：上期冠军开大，则买冠军小与冠军 1。
        p4 = base_payload('开某投某', money='10')
        p4.update({'Position': '1', 'DrawResult': '11', 'BetOption': ['12', '1']})
        cases.append(('draw', p4, [201101, 201202]))
        # 追号：上期车号 1 在第三名，则在第三名投注 1/4 车。
        p5 = base_payload('追号', money='10')
        p5.update({'CarNo': '1', 'BetOption': ['1', '4']})
        cases.append(('track', p5, [203101, 203104]))
        # 跟上期两面：冠军 6 开大/双，正跟就是本期买大/双。
        p2 = base_payload('跟上期两面', money='10')
        p2['Details'] = [{'Position': '1', 'BetOption': ['1', '2'], 'IsPositiveBet': 'true'}]
        cases.append(('double', p2, [201201, 201302]))
        for kind, payload, expected in cases:
            with self.subTest(kind=kind):
                self.reset_rows()
                self.period_index = 10
                self.nums = [6, 2, 1, 4, 5, 6, 7, 8, 9, 10]
                self.create(kind, payload)
                result = self.run_engine()
                self.assertEqual(sorted(self.betnos()), expected, (kind, result, sim._bets()))
                self.assertEqual(result['generated'], len(expected))

    def test_draw_condition_negative_then_positive_next_period(self):
        p = base_payload('条件等待', money='10')
        p.update({'Position': '1', 'DrawResult': '11', 'BetOption': ['12']})
        self.create('draw', p)
        self.nums[0] = 1  # 开小，不满足“开大投小”
        result = self.run_engine()
        self.assertEqual((result['evaluated'], result['generated']), (1, 0))
        self.assertEqual(sim._bets(), [])
        self.nums[0] = 6
        self.advance_period()
        result = self.run_engine()
        self.assertEqual(result['generated'], 1)
        self.assertEqual(self.betnos(), [201202])

    def test_dragon_equal_or_greater_positive_and_exact_length_negative(self):
        p = base_payload('长龙正跟', money='10')
        p.update({'IsBetSame': '1', 'IsPositiveBet': True, 'MinLength': '2', 'LengthType': '2', 'DoubleType': ['1']})
        self.create('dragon', p)
        self.nums = [6, 7, 8, 9, 10, 6, 7, 8, 9, 10]  # deterministic 历史均为大，长龙长度远超 2
        result = self.run_engine()
        self.assertGreaterEqual(result['generated'], 10)
        self.assertIn(201201, self.betnos())
        self.assertIn(210201, self.betnos())

        self.reset_rows()
        self.period_index = 10
        p2 = base_payload('长龙等于2', money='10')
        p2.update({'IsBetSame': '1', 'IsPositiveBet': True, 'MinLength': '2', 'LengthType': '1', 'DoubleType': ['1']})
        self.create('dragon', p2)
        result = self.run_engine()
        self.assertEqual(result['generated'], 0)  # 长度 >2 不满足“只等于 2”
        self.assertEqual(sim._bets(), [])

    def test_manual_disable_and_delete_stop_future_generation_but_keep_existing_bets(self):
        p = base_payload('手动停止', money='10')
        p['Details'] = [{'Position': '1', 'BetOption': ['11']}]
        row = self.create('position', p)
        self.run_engine()
        self.assertEqual(len(sim._bets()), 1)
        sw = sim.handle('/WayBet/SuspendOrRun/', {}, {
            'Status': ['0'], 'SettingIds': [json.dumps([row['SettingId']])]
        }, game_id=2001)
        self.assertEqual(sw['Status'], 1)
        self.advance_period()
        self.assertEqual(self.run_engine()['generated'], 0)
        self.assertEqual(len(sim._bets()), 1)

        dele = sim.handle('/WayBet/Delete/', {}, {'SettingIds': [json.dumps([row['SettingId']])]}, game_id=2001)
        self.assertEqual(dele['Status'], 1)
        self.advance_period()
        self.assertEqual(self.run_engine()['generated'], 0)
        self.assertEqual(len(sim._bets()), 1)
        self.assertTrue(sim._bets()[0]['IsWayBet'])

    def test_structural_position_mapping_on_ssc_happy8_and_quick3(self):
        # 时时彩抽象 11/13 → 第一球大/单。
        self.reset_rows()
        self.nums = [6, 2, 3, 4, 5, 6, 7, 8, 9, 10]
        p = base_payload('时时彩位置', money='10')
        p['Details'] = [{'Position': '1', 'BetOption': ['11', '13']}]
        self.create('position', p, gid=2102)
        self.run_engine(2102)
        self.assertEqual(sorted(self.betnos()), [101201, 101301])
        self.settle_now()
        by_no = {int(b['BetNo']): b for b in sim._bets()}
        self.assertEqual(by_no[101201]['ResultStatus'], '赢')   # 第一球 6 为大
        self.assertEqual(by_no[101301]['ResultStatus'], '输')   # 第一球 6 非单

        # 快乐彩/快三模板直接提交完整 BetNo，引擎按当前赔率表校验后生成。
        for gid, betno in ((2202, 401201), (2300, 1300201)):
            with self.subTest(game_id=gid):
                self.reset_rows()
                p = base_payload('完整BetNo位置', money='10')
                p['Details'] = [{'Position': '1', 'BetOption': [str(betno)]}]
                self.create('position', p, gid=gid)
                self.run_engine(gid)
                self.assertEqual(self.betnos(), [betno])


if __name__ == '__main__':
    unittest.main(verbosity=2)
