#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""工单 B12：代理端 9 游戏开奖结果列表与共享开奖引擎逐游戏一致。"""
import json
import os
import sys
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'shared'))
import daxin_test_isolation  # noqa: F401
import sim  # noqa: E402

GAMES = (2001, 2002, 2003, 2102, 2103, 2202, 2203, 2300, 2301)
GAME_TYPE = {2001: 1, 2002: 1, 2003: 1, 2102: 2, 2103: 2, 2202: 3, 2203: 3, 2300: 4, 2301: 4}
PERIOD_DIGITS = {2001: 3, 2002: 4, 2003: 3, 2102: 3, 2103: 4, 2202: 3, 2203: 4, 2300: 3, 2301: 4}
OPENING_INDEX = {2001: 181, 2002: 434, 2003: 108, 2102: 181, 2103: 433, 2202: 181, 2203: 434, 2300: 181, 2301: 433}
OPENING_TIME = {
    2001: '09:04:10', 2002: '09:02:15', 2003: '09:03:10',
    2102: '09:03:10', 2103: '09:00:30',
    2202: '09:03:10', 2203: '09:01:45',
    2300: '09:03:10', 2301: '09:00:30',
}
DRAWTIME_EVIDENCE = {
    2001: ('20261207285', '2026-12-07 14:16:10'),
    2002: ('202612070687', '2026-12-07 14:18:30'),
    2003: ('20261207171', '2026-12-07 14:18:10'),
    2102: ('20261207286', '2026-12-07 14:18:10'),
    2103: ('202612070689', '2026-12-07 14:20:30'),
    2202: ('20261207288', '2026-12-07 14:24:10'),
    2203: ('202612070692', '2026-12-07 14:24:15'),
    2300: ('20261207288', '2026-12-07 14:24:10'),
    2301: ('202612070433', '2026-12-07 09:00:30'),
}


def expected_keys(game_type):
    base = ['PeriodNo', 'DrawTime']
    if game_type == 1:
        return base + ['Ball%d' % i for i in range(1, 11)] + [
            'SumValue', 'BigSmall', 'SingleDouble',
        ] + ['Code%dDragonTiger' % i for i in range(1, 6)]
    if game_type == 2:
        return base + ['Ball%d' % i for i in range(1, 6)] + [
            'SumValue', 'BigSmall', 'SingleDouble', 'DragonTiger',
            'FrontThree', 'MiddleThree', 'BackThree',
            'FantanSum', 'FantanCode', 'SeBo', 'SiJi', 'WuXing',
        ]
    if game_type == 3:
        return base + ['Ball%d' % i for i in range(1, 9)] + [
            'SumValue', 'BigSmall', 'SingleDouble', 'TailBigSmall',
        ] + ['Code%dDragonTiger' % i for i in range(1, 5)]
    return base + ['Ball1', 'Ball2', 'Ball3', 'SumValue', 'BigSmall', 'SingleDouble']


class AgentDrawResultsAlignmentTest(unittest.TestCase):
    def fixed_now(self):
        return time.mktime(time.strptime('2026-12-07 14:20:26', '%Y-%m-%d %H:%M:%S'))

    def test_result_list_matches_latest_draw_for_all_9_games(self):
        with mock.patch('time.time', return_value=self.fixed_now()):
            for gid in GAMES:
                with self.subTest(gid=gid):
                    res = sim.api_draw_results({'GameId': [str(gid)]}, gid)
                    latest = sim.api_latest_draw({'GameId': [str(gid)]}, gid)
                    self.assertEqual(res['Status'], 1)
                    rows = res['Data']['Details']
                    self.assertTrue(rows)
                    first = rows[0]
                    self.assertEqual(first['PeriodNo'], latest['Data']['PeriodNo'])
                    for key, value in latest['Data'].items():
                        if key in ('GameName', 'GameType', 'PeriodNo'):
                            continue
                        self.assertEqual(first.get(key), value, key)
                    self.assertEqual(list(first.keys()), expected_keys(GAME_TYPE[gid]))
                    self.assertEqual(len(str(first['PeriodNo'])[8:]), PERIOD_DIGITS[gid])

    def test_result_list_covers_business_opening_and_descends_without_gaps(self):
        seconds = {1: 300, 2: 75, 3: 180, 4: 180}
        # 2003 是 300 秒，其它 type1 中 2001/普通游戏为 180；2002 为 75。
        seconds.update({2001: 180, 2002: 75, 2003: 300, 2102: 180, 2103: 75, 2202: 180, 2203: 75, 2300: 180, 2301: 75})
        with mock.patch('time.time', return_value=self.fixed_now()):
            for gid in GAMES:
                with self.subTest(gid=gid):
                    rows = sim.api_draw_results({'GameId': [str(gid)]}, gid)['Data']['Details']
                    self.assertGreater(len(rows), 20)
                    self.assertEqual(int(str(rows[-1]['PeriodNo'])[8:]), OPENING_INDEX[gid])
                    self.assertTrue(rows[-1]['DrawTime'].endswith(OPENING_TIME[gid]))
                    stamps = [time.mktime(time.strptime(r['DrawTime'], '%Y-%m-%d %H:%M:%S')) for r in rows]
                    for a, b in zip(stamps, stamps[1:]):
                        self.assertEqual(a - b, seconds[gid])

    def test_period_filter_returns_exact_period(self):
        with mock.patch('time.time', return_value=self.fixed_now()):
            rows = sim.api_draw_results({'GameId': ['2102']}, 2102)['Data']['Details']
            wanted = str(rows[4]['PeriodNo'])
            got = sim.api_draw_results({'GameId': ['2102'], 'PeriodNo': [wanted]}, 2102)['Data']['Details']
            self.assertEqual(len(got), 1)
            self.assertEqual(str(got[0]['PeriodNo']), wanted)
            self.assertEqual(got[0], rows[4])

    def test_period_draw_time_matches_existing_real_capture_evidence(self):
        for gid, (period_no, draw_time) in DRAWTIME_EVIDENCE.items():
            with self.subTest(gid=gid):
                ts = sim.period_no_to_ts(period_no, gid)
                self.assertEqual(time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(ts)), draw_time)

    def test_type_specific_fields_match_shared_latest_blueprints(self):
        for gid in GAMES:
            bp = sim.game_blueprint(gid, 'GetLatestDrawResult')
            self.assertIsNotNone(bp, gid)
            data = bp['Data']
            nums = [data['Ball%d' % i] for i in range(1, len([k for k in data if k.startswith('Ball')]) + 1)]
            calc = sim._type_draw_fields(nums, GAME_TYPE[gid])
            for key, value in data.items():
                if key in ('GameName', 'PeriodNo'):
                    continue
                with self.subTest(gid=gid, key=key):
                    self.assertEqual(calc.get(key), value)

    def test_ssc_three_kind_treats_901_as_cyclic_straight(self):
        fields = sim._type_draw_fields([0, 1, 9, 5, 8], 2)
        self.assertEqual(fields['FrontThree'], '顺子')
        fields = sim._type_draw_fields([8, 9, 0, 5, 8], 2)
        self.assertEqual(fields['FrontThree'], '顺子')

    def test_type1_guanya_eleven_is_small_by_real_rules(self):
        fields = sim._type_draw_fields([5, 6, 1, 2, 3, 4, 7, 8, 9, 10], 1)
        self.assertEqual(fields['SumValue'], 11)
        self.assertEqual(fields['BigSmall'], '冠亚小')

    def test_agent_drawresult_endpoint_is_dynamic(self):
        with mock.patch('time.time', return_value=self.fixed_now()):
            direct = sim.api_draw_results({'GameId': ['2300']}, 2300)
            routed = sim.handle('/DrawResult/GetResultList', {'GameId': ['2300']}, {}, game_id=2300)
            self.assertEqual(routed, direct)


if __name__ == '__main__':
    unittest.main(verbosity=2)
