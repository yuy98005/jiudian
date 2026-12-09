#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""D1 会员 2001 浏览器验证器自身的关键契约回归。"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))

import verify_member_2001_playtypes as verifier


class FakeResponse(object):
    def __init__(self, payload):
        self.payload = payload

    def json(self):
        return self.payload


class Member2001BrowserVerifierTest(unittest.TestCase):
    def test_tab_and_quickselect_contract_constants(self):
        self.assertEqual(verifier.TAB_ORDER, ['liangm', '1to10', '1to5', '6to10', 'guany'])
        self.assertEqual(verifier.EXPECTED_ROWS, {'liangm': 54, '1to10': 150, '1to5': 80, '6to10': 70, 'guany': 21})
        self.assertEqual([qid for qid, _ in verifier.EXPECTED_QUICKSELECT_NAMES], list(range(1, 15)) + [23021, 23022])
        self.assertEqual(verifier.EXPECTED_QUICKSELECT_NAMES[-2:], [(23021, '长龙>=2 追同'), (23022, '长龙>=2 追反')])

    def test_response_body_is_hydrated_outside_playwright_event_callback(self):
        source = (ROOT / 'tools/verify_member_2001_playtypes.py').read_text(encoding='utf-8')
        response_block = source[source.index('    def _response(self, response):'):source.index('    def clear_bet(self):')]
        self.assertNotIn('response.json()', response_block)
        self.assertIn("'_response': response", response_block)
        self.assertIn('recorder.page.wait_for_timeout(200)', source)
        item = {'url': 'http://local/(S(mock))/Member/GetQuickSelectBetOddsData?quickSelectId=1', '_response': FakeResponse({
            'Status': 1,
            'Data': {'BetNoOddsData': [{'BetNo': 200202, 'MarketTypeId': 2002, 'Odds': 1.7817, 'IsPaused': 0}]},
        })}
        verifier.hydrate_api_item(item)
        self.assertEqual(item['json_status'], 1)
        self.assertEqual(item['row_count'], 1)
        self.assertEqual(item['rows'][0]['BetNo'], 200202)
        self.assertNotIn('_response', item)

    def test_dom_row_query_excludes_guany_empty_placeholders_and_uses_page_screenshot(self):
        source = (ROOT / 'tools/verify_member_2001_playtypes.py').read_text(encoding='utf-8')
        self.assertIn("#bet .item:not([name=empty])", source)
        self.assertIn('page.screenshot(path=str(shot), full_page=True)', source)
        self.assertNotIn('fr.screenshot(', source)

    def test_dynamic_reverse_mapping_flips_two_side_tail(self):
        self.assertEqual(verifier.reverse_two_side_betno(201401), 201402)
        self.assertEqual(verifier.reverse_two_side_betno(201402), 201401)
        self.assertEqual(verifier.reverse_two_side_betno(200301), 200302)

    def test_static_quickselect_map_matches_verifier_fixed_contract(self):
        mp = json.loads((ROOT / 'shared/quickselect_map.json').read_text(encoding='utf-8'))
        self.assertEqual(sorted(int(x) for x in mp), list(range(1, 15)))
        for qid in range(1, 15):
            self.assertEqual(mp[str(qid)], verifier.FIXED_QUICKSELECT[qid])


if __name__ == '__main__':
    unittest.main(verbosity=2)
