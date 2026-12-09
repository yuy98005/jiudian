#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""多游戏隔离回归：期号格式、开奖球型、真实赔率结构不得串游戏。"""
import json,os,sys,unittest
sys.path.insert(0,os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),'shared'))
import daxin_test_isolation  # noqa: F401
import sim

class MultiGameIsolationTest(unittest.TestCase):
    def test_period_digits_and_fast_intervals(self):
        self.assertEqual(len(str(sim.period_info(game_id=2001)['period_no'])),11)
        self.assertEqual(len(str(sim.period_info(game_id=2002)['period_no'])),12)
        self.assertEqual(sim.game_config(2002)['PeriodSeconds'],75)
        self.assertEqual(sim.game_config(2003)['PeriodSeconds'],300)

    def test_draw_shapes_by_game_type(self):
        p=sim.period_info()['prev_no']
        self.assertEqual(len(sim.draw_numbers(p,2001)),10)
        self.assertEqual(len(sim.draw_numbers(p,2102)),5)
        self.assertEqual(len(sim.draw_numbers(p,2202)),8)
        self.assertEqual(len(sim.draw_numbers(p,2300)),3)

    def test_real_blueprint_odds_counts(self):
        # type1 真实默认蓝本只有两面盘 54 项；为支持冠亚数字/1~10 单码，
        # api_bet_data 必须把真实蓝本叠加到完整赛车基础盘口上。
        self.assertEqual(len(sim.api_bet_data({},game_id=2001)['Data']['OddsDatas']),171)
        self.assertEqual(len(sim.api_bet_data({},game_id=2102)['Data']['OddsDatas']),92)
        self.assertEqual(len(sim.api_bet_data({},game_id=2202)['Data']['OddsDatas']),320)
        self.assertEqual(len(sim.api_bet_data({},game_id=2300)['Data']['OddsDatas']),52)

    def test_partial_monitor_pageinit_blueprint_is_completed(self):
        # 2003 的真实 monitor GetPageInit 蓝图只有首标签冠亚和 21 行；切到两面盘时
        # 必须并入完整赛车盘口，不能把首标签局部蓝图当全量导致空视图。
        def rows_for(gid,mts):
            q={'GameId':str(gid),'statMoney':'1','MarketTypeIds':json.dumps([str(x) for x in mts]),'Link':'x'}
            return sim.api_monitor_init(q)['Data']['MainData']['OddsData']
        lm=rows_for(2003,[2012,2013])
        self.assertEqual(len(lm),4)
        self.assertEqual({r['MarketTypeId'] for r in lm},{2012,2013})
        gy=rows_for(2003,[2001,2002,2003])
        self.assertEqual(len(gy),21)
        first=rows_for(2203,[4011,4012,4013,4016,4017,4018,4019,4014])
        self.assertEqual(len(first),37)

    def test_latest_draw_fields_are_type_specific(self):
        x2102=sim.api_latest_draw(game_id=2102)['Data']
        x2300=sim.api_latest_draw(game_id=2300)['Data']
        self.assertIn('FrontThree',x2102); self.assertNotIn('Ball10',x2102)
        self.assertIn('Ball3',x2300); self.assertNotIn('Ball4',x2300)

if __name__=='__main__': unittest.main(verbosity=2)
