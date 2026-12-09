#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""F3：期号状态机业务效果——封盘精确拦截、开奖触发结算、跨期一致、04:00-09:00 休市。"""
import json
import os
import time
import unittest

import daxin_test_isolation  # noqa: F401
import sim

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def ts(s):
    return time.mktime(time.strptime(s, '%Y-%m-%d %H:%M:%S'))


def reset_bets():
    with open(os.environ['DAXIN_BETS_FILE'], 'w', encoding='utf-8') as f:
        json.dump([], f)


def valid_item(game_id=2001, money=1, ts=None):
    # 下注校验以用户当前可见 GetBetData 赔率为准；注入同一仿真时刻，避免测试跨封盘边界时赔率/期号漂移。
    query = {'_sim_ts': [str(int(ts))]} if ts is not None else {}
    row = sim.api_bet_data(query, {}, game_id)['Data']['OddsDatas'][0]
    return {'BetNo': row['BetNo'], 'Odds': row['Odds'], 'BetMoney': money, 'BetNoFullName': sim.betno_name(row['BetNo'])}


class F3PeriodBusinessEffectsTest(unittest.TestCase):
    def setUp(self):
        reset_bets()

    def test_close_boundary_accept_reject_and_auto_settle_at_draw(self):
        open_ts = ts('2026-12-08 12:00:00')
        info = sim.period_info(open_ts, 2001)
        close_ts = info['close_ts']
        draw_ts = info['draw_ts']
        self.assertGreaterEqual(close_ts - open_ts, 1)

        # 封盘前 1 秒仍可下注。
        ok = sim.place_bet([valid_item(2001, 1, close_ts - 1)], account='huiyuan1111', game_id=2001, ts=close_ts - 1)
        self.assertEqual(ok['Status'], 1, ok)
        self.assertEqual(ok['Data']['BetItems'][0]['Status'], 1)
        bet = sim._bets()[-1]
        self.assertEqual(bet['PeriodNo'], info['period_no'])
        self.assertEqual(int(bet.get('SettleStatus') or 0), 0)

        # 同一期的封盘时刻和封盘后均精确拒绝。
        for point in (close_ts, close_ts + 1, draw_ts - 1):
            deny = sim.place_bet([valid_item(2001, 1, point)], account='huiyuan1111', game_id=2001, ts=point)
            self.assertEqual(deny['Status'], 2, point)
            self.assertEqual(deny['Data'], '已封盘，停止投注')
        self.assertEqual(len(sim._bets()), 1)

        # 开奖时刻期号滚动；GetBetData 作为前端轮询入口会自动触到期结算。
        rolled = sim.api_bet_data({'_sim_ts': [str(int(draw_ts))]}, {}, 2001)['Data']
        self.assertEqual(str(rolled['PeriodNo']), sim.period_info(draw_ts, 2001)['period_no'])
        self.assertNotEqual(str(rolled['PeriodNo']), info['period_no'])
        bet = sim._bets()[0]
        self.assertEqual(int(bet.get('SettleStatus') or 0), 1)
        self.assertIn(bet['ResultStatus'], ('赢', '输', '和'))
        self.assertIn('ResultMoney', bet)
        self.assertIn('MemberWaterMoney', bet)

        # 幂等：重复触发不重复入账、不重复改写结算状态。
        settle_time = bet['SettleTime']
        self.assertFalse(sim.settle_due_bets(draw_ts + 1))
        self.assertEqual(sim._bets()[0]['SettleTime'], settle_time)

    def test_business_break_blocks_bets_and_betdata_closed(self):
        for when in ('2026-12-08 04:00:00', '2026-12-08 06:30:00', '2026-12-08 08:59:59'):
            now = ts(when)
            self.assertFalse(sim.is_business_open(now))
            deny = sim.place_bet([valid_item(2001, 1, now)], account='huiyuan1111', game_id=2001, ts=now)
            self.assertEqual(deny['Status'], 2, when)
            self.assertEqual(deny['Data'], '休市中，停止投注')
            data = sim.api_bet_data({'_sim_ts': [str(int(now))]}, {}, 2001)['Data']
            self.assertEqual(data['EnabledStatus'], 0, when)
            self.assertEqual(data['ActualCloseTime'], 0.0, when)
        self.assertEqual(sim._bets(), [])

        open_at = ts('2026-12-08 09:00:00')
        self.assertTrue(sim.is_business_open(open_at))
        ok = sim.place_bet([valid_item(2001, 1, open_at)], account='huiyuan1111', game_id=2001, ts=open_at)
        self.assertEqual(ok['Status'], 1, ok)
        data = sim.api_bet_data({'_sim_ts': [str(int(open_at))]}, {}, 2001)['Data']
        self.assertEqual(data['EnabledStatus'], 1)

    def test_cross_period_and_nine_game_consistency(self):
        # 三端共同调用 shared/sim.period_info/api_bet_data；这里直接验证共享状态机在
        # 九游戏跨期瞬间输出同一组期号，防止会员/代理/管理端分叉。
        for gid in sorted(sim.GAME_CONFIGS):
            base = ts('2026-12-08 12:00:00')
            info = sim.period_info(base, gid)
            draw_ts = info['draw_ts']
            before = sim.period_info(draw_ts - 1, gid)
            after = sim.period_info(draw_ts, gid)
            self.assertEqual(before['period_no'], info['period_no'], gid)
            self.assertNotEqual(after['period_no'], before['period_no'], gid)
            self.assertEqual(after['prev_no'], before['period_no'], gid)
            data = sim.api_bet_data({'_sim_ts': [str(int(draw_ts))]}, {}, gid)['Data']
            self.assertEqual(str(data['PeriodNo']), after['period_no'], gid)
            self.assertEqual(str(data['PrevPeriodNo']), before['period_no'], gid)


if __name__ == '__main__':
    unittest.main(verbosity=2)
