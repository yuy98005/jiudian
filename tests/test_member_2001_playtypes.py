#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""D1：会员 2001 五投注玩法的行数/MarketType/快选语义回归。"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'shared'))
import daxin_test_isolation  # noqa: F401
import sim

# 与会员 type1 app.js 的 G.marketTypeId 保持一致；这里显式展开，避免实现侧循环自证。
MT_GROUPS = {
    'liangm': [["2002", "2003"], ["2012", "2013", "2014"], ["2022", "2023", "2024"], ["2032", "2033", "2034"],
               ["2042", "2043", "2044"], ["2052", "2053", "2054"], ["2062", "2063"], ["2072", "2073"],
               ["2082", "2083"], ["2092", "2093"], ["2102", "2103"]],
    '1to10': [["2012", "2013", "2014", "2011"], ["2022", "2023", "2024", "2021"], ["2032", "2033", "2034", "2031"],
              ["2042", "2043", "2044", "2041"], ["2052", "2053", "2054", "2051"], ["2062", "2063", "2061"],
              ["2072", "2073", "2071"], ["2082", "2083", "2081"], ["2092", "2093", "2091"], ["2102", "2103", "2101"]],
    '1to5': [["2012", "2013", "2014", "2011"], ["2022", "2023", "2024", "2021"], ["2032", "2033", "2034", "2031"],
             ["2042", "2043", "2044", "2041"], ["2052", "2053", "2054", "2051"]],
    '6to10': [["2062", "2063", "2061"], ["2072", "2073", "2071"], ["2082", "2083", "2081"],
              ["2092", "2093", "2091"], ["2102", "2103", "2101"]],
    'guany': [["2001", "2002", "2003"]],
}
VIEW_ROWS = {'liangm': 54, '1to10': 150, '1to5': 80, '6to10': 70, 'guany': 21}
FIXED_QUICKSELECT = {
    1: [200202, 201202, 202202],
    2: [200201, 201201, 202201],
    3: [200301, 201301, 202301],
    4: [200302, 201302, 202302],
    5: [201202, 202202, 203202, 204202, 205202],
    6: [201201, 202201, 203201, 204201, 205201],
    7: [201301, 202301, 203301, 204301, 205301],
    8: [201302, 202302, 203302, 204302, 205302],
    9: [201401, 202401, 203401, 204401, 205401],
    10: [201402, 202402, 203402, 204402, 205402],
    11: [206202, 207202, 208202, 209202, 210202],
    12: [206201, 207201, 208201, 209201, 210201],
    13: [206301, 207301, 208301, 209301, 210301],
    14: [206302, 207302, 208302, 209302, 210302],
}


def flat(groups):
    return [int(x) for group in groups for x in group]


def blueprint_rows():
    data = json.loads((ROOT / 'shared/game-blueprints/game2001_GetBetData.json').read_text(encoding='utf-8'))
    return data['Data']['OddsDatas']


def reverse_two_side_betno(betno):
    tail = int(betno) % 100
    if tail == 1:
        return int(betno) + 1
    if tail == 2:
        return int(betno) - 1
    raise AssertionError('非两面类 BetNo 不能追反：%s' % betno)


class Member2001PlaytypeDataTest(unittest.TestCase):
    def test_five_views_exact_rows_markettypes_and_blueprint_odds(self):
        bp_rows = blueprint_rows()
        bp_by_no = {int(r['BetNo']): r for r in bp_rows}
        for link, count in VIEW_ROWS.items():
            mts = flat(MT_GROUPS[link])
            resp = sim.api_bet_data({'MarketTypeIds': json.dumps(mts), 'Link': link}, game_id=2001)
            self.assertEqual(resp.get('Status'), 1, (link, resp.get('Data')))
            rows = resp['Data']['OddsDatas']
            self.assertEqual(len(rows), count, link)
            self.assertEqual({int(r['MarketTypeId']) for r in rows}, set(mts), link)
            self.assertEqual(len({int(r['BetNo']) for r in rows}), count, link)
            for row in rows:
                bp = bp_by_no[int(row['BetNo'])]
                self.assertEqual(int(row['MarketTypeId']), int(bp['MarketTypeId']), (link, row['BetNo']))
                self.assertAlmostEqual(float(row['Odds']), float(bp['Odds']), places=6, msg=(link, row['BetNo']))

    def test_quickselect_fixed_1_to_14_exact_contract(self):
        bp_by_no = {int(r['BetNo']): r for r in blueprint_rows()}
        for qid, expected in FIXED_QUICKSELECT.items():
            resp = sim.api_quickselect({'quickSelectId': str(qid)}, 2001)
            self.assertEqual(resp['Status'], 1, qid)
            rows = resp['Data']['BetNoOddsData']
            self.assertEqual([int(r['BetNo']) for r in rows], expected, qid)
            for row in rows:
                bp = bp_by_no[int(row['BetNo'])]
                self.assertEqual(int(row['MarketTypeId']), int(bp['MarketTypeId']), (qid, row['BetNo']))
                self.assertAlmostEqual(float(row['Odds']), float(bp['Odds']), places=6, msg=(qid, row['BetNo']))

    def test_quickselect_long_dragon_follow_same_and_reverse(self):
        data = sim.api_bet_data({}, game_id=2001)['Data']
        dragons = data.get('DoubleDragons') or []
        self.assertGreater(len(dragons), 0)
        same_expected = [int(x['BetNo']) for x in dragons]
        reverse_expected = [reverse_two_side_betno(x['BetNo']) for x in dragons]

        same = sim.api_quickselect({'quickSelectId': '23021'}, 2001)['Data']['BetNoOddsData']
        reverse = sim.api_quickselect({'quickSelectId': '23022'}, 2001)['Data']['BetNoOddsData']
        self.assertEqual([int(r['BetNo']) for r in same], same_expected)
        self.assertEqual([int(r['BetNo']) for r in reverse], reverse_expected)
        self.assertTrue(all(int(r['MarketTypeId']) > 0 for r in same + reverse))
        self.assertTrue(all(float(r['Odds']) > 0 for r in same + reverse))

    def test_type1_quickselect_catalog_is_real_16_items(self):
        data = sim.api_bet_data({}, game_id=2001)['Data']
        got = [(int(x['QuickSelectId']), x['Name']) for x in data['QuickSelects']]
        self.assertEqual([x[0] for x in got], list(range(1, 15)) + [23021, 23022])
        self.assertEqual(got[-2:], [(23021, '长龙>=2 追同'), (23022, '长龙>=2 追反')])
        fallback = [(int(x['QuickSelectId']), x['Name']) for x in sim.quick_selects()]
        self.assertEqual(fallback, got)

    def test_static_quickselect_map_has_no_nonexistent_or_malformed_ids(self):
        mp = json.loads((ROOT / 'shared/quickselect_map.json').read_text(encoding='utf-8'))
        self.assertEqual(sorted(int(x) for x in mp), list(range(1, 15)))
        self.assertTrue(all(isinstance(v, list) for v in mp.values()))


if __name__ == '__main__':
    unittest.main(verbosity=2)
