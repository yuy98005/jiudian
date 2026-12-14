#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""type3 快乐彩真实 GetBetData 蓝图完整性回归。"""
import json
import os
import sys
import unittest
from pathlib import Path

from capture_reference import evidence_path, reference_path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'shared'))
import daxin_test_isolation  # noqa: F401
import sim

GAMES = (2202, 2203)
LINK_MTS = {
    'liangm': [4002, 4003, 4006, 4012, 4013, 4016, 4017, 4014, 4022, 4023, 4026, 4027, 4024, 4032, 4033, 4036, 4037, 4034, 4042, 4043, 4046, 4047, 4044, 4052, 4053, 4056, 4057, 4062, 4063, 4066, 4067, 4072, 4073, 4076, 4077, 4082, 4083, 4086, 4087],
    'first': [4011, 4012, 4013, 4016, 4017, 4018, 4019, 4014],
    'second': [4021, 4022, 4023, 4026, 4027, 4028, 4029, 4024],
    'third': [4031, 4032, 4033, 4036, 4037, 4038, 4039, 4034],
    'fourth': [4041, 4042, 4043, 4046, 4047, 4048, 4049, 4044],
    'fifth': [4051, 4052, 4053, 4056, 4057, 4058, 4059],
    'sixth': [4061, 4062, 4063, 4066, 4067, 4068, 4069],
    'seventh': [4071, 4072, 4073, 4076, 4077, 4078, 4079],
    'eighth': [4081, 4082, 4083, 4086, 4087, 4088, 4089],
    'zhengm': [4201, 4002, 4003, 4006],
    'lianm': [4310, 4320, 4330, 4340, 4350, 4360],
}
EXPECTED_ROWS = {
    'liangm': 78,
    'first': 37,
    'second': 37,
    'third': 37,
    'fourth': 37,
    'fifth': 35,
    'sixth': 35,
    'seventh': 35,
    'eighth': 35,
    'zhengm': 26,
    'lianm': 6,
}


def slim_rows(rows):
    return [(r['MarketTypeId'], r['BetNo'], r['Odds']) for r in rows]


class Type3BetDataBlueprintTest(unittest.TestCase):
    def test_blueprint_union_contains_zhengm_and_all_ball_singles(self):
        for gid in GAMES:
            bp = json.loads((ROOT / ('shared/game-blueprints/game%d_GetBetData.json' % gid)).read_text(encoding='utf-8'))
            rows = bp['Data']['OddsDatas']
            self.assertEqual(len(rows), 320, gid)
            self.assertEqual(len({r['BetNo'] for r in rows}), 320, gid)

            zhengm = [r for r in rows if r['MarketTypeId'] == 4201]
            self.assertEqual([r['BetNo'] for r in zhengm], list(range(420101, 420121)), gid)
            self.assertTrue(all(r['Odds'] == 2.378 for r in zhengm), gid)

            for mt in (4011, 4021, 4031, 4041, 4051, 4061, 4071, 4081):
                ball_rows = [r for r in rows if r['MarketTypeId'] == mt]
                self.assertEqual([r['BetNo'] for r in ball_rows], [mt * 100 + n for n in range(1, 21)], (gid, mt))
                self.assertTrue(all(r['Odds'] == 19.808 for r in ball_rows), (gid, mt))

            for mt in (4018, 4028, 4038, 4048, 4058, 4068, 4078, 4088):
                self.assertEqual(len([r for r in rows if r['MarketTypeId'] == mt]), 4, (gid, mt))
            for mt in (4019, 4029, 4039, 4049, 4059, 4069, 4079, 4089):
                self.assertEqual(len([r for r in rows if r['MarketTypeId'] == mt]), 3, (gid, mt))
            for mt in (4310, 4320, 4330, 4340, 4350, 4360):
                self.assertEqual(len([r for r in rows if r['MarketTypeId'] == mt]), 1, (gid, mt))

    def test_filtered_api_rows_match_real_evidence_exactly(self):
        for gid in GAMES:
            for link, mts in LINK_MTS.items():
                got = sim.api_bet_data({'MarketTypeIds': json.dumps(mts), 'Link': link}, game_id=gid)['Data']['OddsDatas']
                evidence_file = evidence_path('type3-getbetdata-a1', 'responses', 'game%s_%s_GetBetData.real.json' % (gid, link))
                evidence = json.loads(evidence_file.read_text(encoding='utf-8'))['Data']['OddsDatas']
                self.assertEqual(len(got), EXPECTED_ROWS[link], (gid, link))
                self.assertEqual(slim_rows(got), slim_rows(evidence), (gid, link))
                self.assertEqual({r['MarketTypeId'] for r in got}, set(mts), (gid, link))

    def test_monitor_uses_complete_type3_rows_for_both_games(self):
        for gid in GAMES:
            for link in ('zhengm', 'first', 'eighth'):
                mts = LINK_MTS[link]
                rows = sim.api_monitor_init({'MarketTypeIds': json.dumps(mts)}, game_id=gid)['Data']['MainData']['OddsData']
                self.assertEqual(len(rows), EXPECTED_ROWS[link], (gid, link))
                self.assertEqual({r['MarketTypeId'] for r in rows}, set(mts), (gid, link))


if __name__ == '__main__':
    unittest.main(verbosity=2)
