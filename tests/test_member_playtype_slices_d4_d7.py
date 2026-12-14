#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""D4-D7：会员 2002/2003/2102/2103/2202/2203/2300/2301 投注玩法 API 切片。"""
import json
import os
import sys
import unittest

from capture_reference import evidence_path, reference_path
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'shared'))
import daxin_test_isolation  # noqa: F401
import sim  # noqa: E402

GAMES = [2002, 2003, 2102, 2103, 2202, 2203, 2300, 2301]
TYPE2_ERROR_LINKS = ('zongh', 'sebo', 'guoguan')


def norm_no(v):
    try:
        return int(v)
    except Exception:
        return str(v)


class MemberPlaytypeSlicesD4D7Test(daxin_test_isolation.IsolatedSimTestCase):
    def load_case(self, gid, link):
        gm = json.load(open(str(evidence_path('member-pc', 'maps', 'pc-game%d-gmap.json' % gid)), encoding='utf-8'))
        bp = json.load(open(os.path.join(ROOT, 'shared/game-blueprints/game%d_GetBetData.json' % gid), encoding='utf-8'))['Data']['OddsDatas']
        item = gm[link]
        raw = item['param']['MarketTypeIds']
        mts = [int(x) for x in json.loads(raw)]
        expected = [r for r in bp if int(r['MarketTypeId']) in set(mts)]
        return item, raw, mts, expected

    def test_success_views_rows_markettypes_and_blueprint_odds(self):
        cases = 0
        for gid in GAMES:
            gm = json.load(open(str(evidence_path('member-pc', 'maps', 'pc-game%d-gmap.json' % gid)), encoding='utf-8'))
            for link, meta in gm.items():
                if not meta.get('json') == '/Bet/GetBetData' or not meta.get('param'):
                    continue
                if link in TYPE2_ERROR_LINKS and gid in (2102, 2103):
                    continue
                item, raw, mts, expected = self.load_case(gid, link)
                with self.subTest(game=gid, link=link):
                    resp = sim.api_bet_data({'Link': [link], 'MarketTypeIds': [raw]}, game_id=gid)
                    self.assertEqual(resp['Status'], 1)
                    rows = resp['Data']['OddsDatas']
                    self.assertEqual(len(rows), len(expected), '行数不符')
                    self.assertEqual({norm_no(r['BetNo']) for r in rows}, {norm_no(r['BetNo']) for r in expected}, 'BetNo 串行/缺行')
                    self.assertEqual({int(r['MarketTypeId']) for r in rows}, {int(r['MarketTypeId']) for r in expected}, 'MarketType 串行/缺失')
                    exp_by_no = {norm_no(r['BetNo']): r for r in expected}
                    for row in rows:
                        exp = exp_by_no[norm_no(row['BetNo'])]
                        self.assertEqual(int(row['MarketTypeId']), int(exp['MarketTypeId']))
                        self.assertAlmostEqual(float(row['Odds']), float(exp['Odds']), places=6)
                    cases += 1
        self.assertEqual(cases, 50)  # 2*5 + 2*7 + 2*11 + 2*2

    def test_type2_special_views_are_exact_upstream_business_errors(self):
        for gid in (2102, 2103):
            for link in TYPE2_ERROR_LINKS:
                item, raw, mts, expected = self.load_case(gid, link)
                with self.subTest(game=gid, link=link):
                    resp = sim.api_bet_data({'Link': [link], 'MarketTypeIds': [raw]}, game_id=gid)
                    self.assertEqual(resp, {'Status': 2, 'Data': '获取号码赔率错误'})

    def test_markettype_filter_does_not_cross_contaminate_default_views(self):
        # 同一游戏不同 Link 的 BetNo 集合差异必须保持；尤其 type2 first~fifth 共享部分总和市场但不能带其它球单码。
        for gid in (2102, 2103):
            item, raw, mts, expected = self.load_case(gid, 'first')
            rows = sim.api_bet_data({'Link': ['first'], 'MarketTypeIds': [raw]}, game_id=gid)['Data']['OddsDatas']
            first_ids = {norm_no(r['BetNo']) for r in rows}
            item2, raw2, mts2, expected2 = self.load_case(gid, 'second')
            rows2 = sim.api_bet_data({'Link': ['second'], 'MarketTypeIds': [raw2]}, game_id=gid)['Data']['OddsDatas']
            second_ids = {norm_no(r['BetNo']) for r in rows2}
            self.assertTrue(first_ids - second_ids, 'first/second 不应完全相同')
            self.assertTrue(second_ids - first_ids, 'second/first 不应完全相同')


if __name__ == '__main__':
    unittest.main(verbosity=2)
