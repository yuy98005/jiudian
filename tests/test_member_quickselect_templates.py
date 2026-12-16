#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""会员端快选/下注弹窗模板与快选接口结构回归。"""
import hashlib
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'shared'))
import daxin_test_isolation  # noqa: F401
import sim

ASSETS = os.path.join(ROOT, 'daxin-member', 'webroot', 'game-assets')
STATE_FILE = sim.STATE_FILE


def sha(fp):
    with open(fp, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


class MemberQuickselectTemplateTest(unittest.TestCase):
    def test_order_template_isolated_by_game_type(self):
        p1 = os.path.join(ASSETS, 'type1', 'Htmls', 'Bet', 'order.html')
        p2 = os.path.join(ASSETS, 'type2', 'Htmls', 'Bet', 'order.html')
        p3 = os.path.join(ASSETS, 'type3', 'Htmls', 'Bet', 'order.html')
        p4 = os.path.join(ASSETS, 'type4', 'Htmls', 'Bet', 'order.html')
        for fp in (p1, p2, p3, p4):
            self.assertTrue(os.path.exists(fp), fp)
            self.assertGreater(os.path.getsize(fp), 6000, fp)
        # 赛车/时时彩实测同版；快乐彩/快三实测不同版。
        self.assertEqual(sha(p1), sha(p2))
        self.assertNotEqual(sha(p1), sha(p3))
        self.assertNotEqual(sha(p1), sha(p4))
        self.assertNotEqual(sha(p3), sha(p4))

    def test_quick_set_template_shared_and_present(self):
        hashes = []
        for typ in ('type1', 'type2', 'type3', 'type4'):
            fp = os.path.join(ASSETS, typ, 'Htmls', 'Bet', 'quick-set.html')
            self.assertTrue(os.path.exists(fp), fp)
            self.assertGreater(os.path.getsize(fp), 2000, fp)
            hashes.append(sha(fp))
        self.assertEqual(len(set(hashes)), 1)

    def test_quickselect_ssc_and_happy8_not_empty(self):
        ssc = sim.api_quickselect({'quickSelectId': '1'}, 2102)['Data']['BetNoOddsData']
        self.assertEqual(len(ssc), 5)
        self.assertEqual(ssc[0]['BetNo'], 101201)
        self.assertEqual(ssc[0]['MarketTypeId'], 1012)

        happy = sim.api_quickselect({'quickSelectId': '1'}, 2202)['Data']['BetNoOddsData']
        self.assertEqual(len(happy), 8)
        self.assertEqual(happy[0]['BetNo'], 401201)
        self.assertEqual(happy[0]['MarketTypeId'], 4012)

        dragon = sim.api_quickselect({'quickSelectId': '9'}, 2202)['Data']['BetNoOddsData']
        self.assertEqual(len(dragon), 4)
        self.assertEqual(dragon[0]['BetNo'], 401401)

    def test_quickselect_type4_empty_and_update_persists(self):
        empty = sim.api_quickselect({'quickSelectId': '1'}, 2300)['Data']['BetNoOddsData']
        self.assertEqual(empty, [])

        old = ''
        if os.path.exists(STATE_FILE):
            with open(STATE_FILE, encoding='utf-8') as f:
                old = f.read()
        try:
            r = sim.api_update_member_quickselect({'QuickSelectIds': '1,2,4'}, 2102)
            self.assertEqual(r['Status'], 1)
            with open(STATE_FILE, encoding='utf-8') as f:
                st = json.load(f)
            key = sim._member_setting_key(sim._member_context(None))
            self.assertEqual(st['quickselect_enabled'][key]['2102'], ['1', '2', '4'])
        finally:
            if old:
                with open(STATE_FILE, 'w', encoding='utf-8') as f:
                    f.write(old)


if __name__ == '__main__':
    unittest.main()
