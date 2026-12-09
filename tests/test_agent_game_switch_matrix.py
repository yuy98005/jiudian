#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""代理端 9 游戏两两切换矩阵的契约回归。"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'shared'))
sys.path.insert(0, str(ROOT / 'tools'))

import daxin_test_isolation  # noqa: F401
import sim
import verify_agent_game_switch_business as verifier

EXPECTED_GAME_IDS = ['2001', '2002', '2003', '2102', '2103', '2202', '2203', '2300', '2301']
DEFAULT_MARKET_TYPE_IDS = {
    1: [2001, 2002, 2003],
    2: [1012, 1013, 1011, 1042, 1043, 1041, 1022, 1023, 1021, 1052, 1053, 1051,
        1032, 1033, 1031, 1002, 1003, 1014, 1125, 1135, 1145],
    3: [4201, 4002, 4003, 4006],
    4: [13001, 13002, 13003, 13011, 13010, 13021, 13030, 13037],
}


class AgentGameSwitchMatrixTest(unittest.TestCase):
    def test_matrix_scope_covers_all_nine_games_exactly_once_per_pair(self):
        self.assertEqual(verifier.GAME_IDS, EXPECTED_GAME_IDS)
        pairs = verifier.matrix_pairs()
        self.assertEqual(len(pairs), 36)
        self.assertEqual(len(set(pairs)), 36)
        self.assertEqual({x for pair in pairs for x in pair}, set(EXPECTED_GAME_IDS))
        for a, b in pairs:
            self.assertLess(EXPECTED_GAME_IDS.index(a), EXPECTED_GAME_IDS.index(b))
        self.assertEqual({gid: verifier.GAME_TYPES[gid] for gid in EXPECTED_GAME_IDS}, {
            '2001': 1, '2002': 1, '2003': 1,
            '2102': 2, '2103': 2,
            '2202': 3, '2203': 3,
            '2300': 4, '2301': 4,
        })

    def test_default_tab_contracts_are_type_specific(self):
        self.assertEqual({k: len(v) for k, v in verifier.TYPE_TABS.items()}, {1: 4, 2: 1, 3: 11, 4: 1})
        self.assertEqual({k: v['row_count'] for k, v in verifier.DEFAULT_EXPECT.items()}, {1: 21, 2: 92, 3: 26, 4: 52})
        self.assertEqual(verifier.NONDEFAULT_TABS[1]['row_count'], 80)
        self.assertEqual(verifier.NONDEFAULT_TABS[3]['row_count'], 37)
        self.assertNotIn(2, verifier.NONDEFAULT_TABS)
        self.assertNotIn(4, verifier.NONDEFAULT_TABS)

    def test_monitor_api_default_rows_match_type_blueprints_for_all_games(self):
        for gid in EXPECTED_GAME_IDS:
            gtype = sim.game_config(int(gid))['GameType']
            mts = DEFAULT_MARKET_TYPE_IDS[gtype]
            rows = sim.api_monitor_init({'MarketTypeIds': json.dumps([str(x) for x in mts])}, game_id=int(gid))['Data']['MainData']['OddsData']
            self.assertEqual(len(rows), verifier.DEFAULT_EXPECT[gtype]['row_count'], gid)
            self.assertEqual({str(r['BetNo']) for r in rows}, verifier.DEFAULT_EXPECT[gtype]['betnos'], gid)
            self.assertEqual({int(r['MarketTypeId']) for r in rows}, set(mts), gid)

    def test_module_level_hash_contract(self):
        self.assertTrue(verifier.module_level_hash_ok('#!monitor?subCompanyId=0'))
        self.assertTrue(verifier.module_level_hash_ok('#!monitor%3FsubCompanyId%3D0'))
        self.assertFalse(verifier.module_level_hash_ok('#!monitor'))
        self.assertFalse(verifier.module_level_hash_ok('#!monitor.1to5%7C1to5%3Flink%3D1to5%26subCompanyId%3D0'))
        self.assertFalse(verifier.module_level_hash_ok('#!monitor.first%3Flink%3Dfirst%26subCompanyId%3D0'))

    def test_more_games_dropdown_state_is_fixed_in_source_and_generated_shell(self):
        source = (ROOT / 'daxin-agent/build_pages.py').read_text(encoding='utf-8')
        generated = (ROOT / 'daxin-agent/webroot/_pages/index.html').read_text(encoding='utf-8')
        for text in (source, generated):
            self.assertIn("linkMore.classList.add('active')", text)
            self.assertIn("moreName.innerHTML = '更多游戏'", text)
            self.assertIn("document.getElementById('more_game_name')", text)

    def test_business_matrix_evidence_uses_page_screenshots(self):
        source = (ROOT / 'tools/verify_agent_game_switch_business.py').read_text(encoding='utf-8')
        self.assertIn('page.screenshot(path=str(fp), full_page=False)', source)
        self.assertNotIn('fr.screenshot(', source)


if __name__ == '__main__':
    unittest.main(verbosity=2)
