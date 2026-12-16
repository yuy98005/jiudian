#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""type4 即时注单 GetPageInit/GetPageRefresh 必须透传来源 OddsExtension。

真实证据 `daxin-agent/mock/data/type4/Monitor/GetPageInit.json` 每行都带
OddsExtension（46 行为 null），三同号六行另有两档扩展赔率。sim 组装 OddsData
时曾整体丢弃该字段，页面只能显示主赔率一档。
"""
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'shared'))

import daxin_test_isolation  # noqa: F401,E402
import sim  # noqa: E402

EVIDENCE = os.path.join(ROOT, 'daxin-agent/mock/data/type4/Monitor/GetPageInit.json')
TIER_BET_NOS = {1302100, 1302200, 1302300, 1302400, 1302500, 1302600}


class Type4MonitorOddsExtensionTest(unittest.TestCase):
    def rows(self, path, gid):
        payload = sim.handle(path, {}, {}, game_id=gid, end='agent')
        self.assertEqual(payload['Status'], 1)
        return payload['Data']['MainData']['OddsData']

    def test_type4_rows_pass_through_source_extension(self):
        with open(EVIDENCE, encoding='utf-8') as f:
            expected = json.load(f)['Data']['MainData']['OddsData']
        expected_ext = {
            (int(r['MarketTypeId']), int(r['BetNo'])): r.get('OddsExtension') for r in expected
        }
        for gid in (2300, 2301):
            with self.subTest(gid=gid):
                rows = self.rows('/Monitor/GetPageInit', gid)
                self.assertEqual(
                    [(r['MarketTypeId'], r['BetNo']) for r in rows],
                    [(r['MarketTypeId'], r['BetNo']) for r in expected],
                )
                for row in rows:
                    self.assertIn('OddsExtension', row)
                self.assertEqual(
                    {(r['MarketTypeId'], r['BetNo']): r['OddsExtension'] for r in rows},
                    expected_ext,
                )
                tiers = [r for r in rows if r['BetNo'] in TIER_BET_NOS]
                self.assertEqual(len(tiers), 6)
                for row in tiers:
                    self.assertEqual(row['Odds'], 1.9829)
                    self.assertEqual(row['OddsExtension'], [2.9829, 3.9829])

    def test_refresh_returns_same_extension_values(self):
        def vector(rows):
            return [(r['BetNo'], r['Odds'], r.get('OddsExtension')) for r in rows]

        init = self.rows('/Monitor/GetPageInit', 2301)
        refresh = self.rows('/Monitor/GetPageRefresh', 2301)
        self.assertEqual(vector(init), vector(refresh))

    def test_other_game_types_do_not_gain_the_field(self):
        # 真实 2003/2203 蓝图无该字段；共用序列化不得给非 type4 补键。
        for gid in (2003, 2203):
            with self.subTest(gid=gid):
                rows = self.rows('/Monitor/GetPageInit', gid)
                self.assertTrue(rows)
                self.assertFalse(any('OddsExtension' in r for r in rows))


if __name__ == '__main__':
    unittest.main(verbosity=2)
