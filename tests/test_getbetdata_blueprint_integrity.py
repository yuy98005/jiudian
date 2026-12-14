#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""A3：9 游戏 GetBetData 蓝图完整性/逐视图行数回归。"""
import json
import sys
import unittest
from pathlib import Path

from capture_reference import evidence_path, reference_path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'shared'))
import daxin_test_isolation  # noqa: F401
import sim

GAME_TYPES = {
    2001: 1, 2002: 1, 2003: 1,
    2102: 2, 2103: 2,
    2202: 3, 2203: 3,
    2300: 4, 2301: 4,
}
UNION_EXPECT = {
    1: {'rows': 171, 'market_types': 38},
    2: {'rows': 92, 'market_types': 21},
    3: {'rows': 320, 'market_types': 70},
    4: {'rows': 52, 'market_types': 8},
}
VIEW_ROWS = {
    1: {'liangm': 54, '1to10': 150, '1to5': 80, '6to10': 70, 'guany': 21},
    2: {'zhengh': 92, 'liangm': 27, 'first': 36, 'second': 36, 'third': 36, 'fourth': 36, 'fifth': 36},
    3: {'liangm': 78, 'first': 37, 'second': 37, 'third': 37, 'fourth': 37, 'fifth': 35, 'sixth': 35, 'seventh': 35, 'eighth': 35, 'zhengm': 26, 'lianm': 6},
    4: {'zhengh': 52, 'yuxx': 6},
}
TYPE2_ERROR_VIEWS = ('zongh', 'sebo', 'guoguan')


def load_bp(gid):
    return json.loads((ROOT / ('shared/game-blueprints/game%d_GetBetData.json' % gid)).read_text(encoding='utf-8'))


def gmap_bet_params(gid):
    gm = json.loads((evidence_path('member-pc', 'maps', 'pc-game%d-gmap.json' % gid)).read_text(encoding='utf-8'))
    out = {}
    for key, val in gm.items():
        if isinstance(val, dict) and val.get('json') == '/Bet/GetBetData':
            out[key] = json.loads((val.get('param') or {}).get('MarketTypeIds') or '[]')
    return out


class GetBetDataBlueprintIntegrityTest(unittest.TestCase):
    def test_blueprint_union_counts_markettypes_and_row_shape(self):
        for gid, gtype in GAME_TYPES.items():
            rows = load_bp(gid)['Data']['OddsDatas']
            expect = UNION_EXPECT[gtype]
            self.assertEqual(len(rows), expect['rows'], gid)
            self.assertEqual(len({r['BetNo'] for r in rows}), expect['rows'], gid)
            self.assertEqual(len({r['MarketTypeId'] for r in rows}), expect['market_types'], gid)
            self.assertEqual([r['BetNo'] for r in rows], sorted(r['BetNo'] for r in rows), gid)
            self.assertTrue(all(isinstance(r.get('Odds'), (int, float)) and r['Odds'] > 0 for r in rows), gid)
            if gtype == 4:
                self.assertTrue(all('OddsExtend' in r for r in rows), gid)
            else:
                self.assertTrue(all(set(r.keys()) == {'MarketTypeId', 'BetNo', 'Odds', 'IsPaused'} for r in rows), gid)

    def test_type1_blueprint_uses_real_rows_not_base_odds_placeholders(self):
        for gid in (2001, 2002, 2003):
            rows = {r['BetNo']: r for r in load_bp(gid)['Data']['OddsDatas']}
            self.assertEqual(rows[200103]['Odds'], 42.113, gid)
            self.assertEqual(rows[200119]['Odds'], 42.113, gid)
            self.assertEqual(rows[201101]['Odds'], 9.9135, gid)
            self.assertEqual(rows[201201]['Odds'], 1.9827, gid)

    def test_runtime_view_rows_all_nine_games(self):
        for gid, gtype in GAME_TYPES.items():
            params = gmap_bet_params(gid)
            for link, expected_count in VIEW_ROWS[gtype].items():
                mts = params[link]
                resp = sim.api_bet_data({'MarketTypeIds': json.dumps(mts), 'Link': link}, game_id=gid)
                self.assertEqual(resp.get('Status'), 1, (gid, link, resp.get('Data')))
                rows = resp['Data']['OddsDatas']
                self.assertEqual(len(rows), expected_count, (gid, link))
                self.assertEqual({int(r['MarketTypeId']) for r in rows}, set(int(x) for x in mts), (gid, link))
                self.assertEqual(len({r['BetNo'] for r in rows}), len(rows), (gid, link))

    def test_type2_unsupported_views_return_real_business_error(self):
        for gid in (2102, 2103):
            params = gmap_bet_params(gid)
            for link in TYPE2_ERROR_VIEWS:
                resp = sim.api_bet_data({'MarketTypeIds': json.dumps(params[link]), 'Link': link}, game_id=gid)
                self.assertEqual(resp, {'Status': 2, 'Data': '获取号码赔率错误'}, (gid, link))


if __name__ == '__main__':
    unittest.main(verbosity=2)
