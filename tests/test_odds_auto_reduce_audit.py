#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""A5 赔率波动/自动降赔审计回归：无随机波、三端基准一致、证据结论不回退。"""
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'shared'))

import daxin_test_isolation  # noqa: F401
import sim  # noqa: E402


class OddsAutoReduceAuditTest(unittest.TestCase):
    def setUp(self):
        with open(sim.STATE_FILE, 'rb') as f:
            self._state_backup = f.read()
        st = sim._state()
        st['adjust'] = {}
        sim._save_json(sim.STATE_FILE, st)

    def tearDown(self):
        tmp = sim.STATE_FILE + '.restoretmp'
        with open(tmp, 'wb') as f:
            f.write(self._state_backup)
        os.replace(tmp, sim.STATE_FILE)

    def test_current_odds_stable_across_periods_without_random_wave(self):
        first = {int(r['BetNo']): float(r['Odds']) for r in sim.current_odds('20261208001', 2001)}
        second = {int(r['BetNo']): float(r['Odds']) for r in sim.current_odds('20261208002', 2001)}
        self.assertEqual(first, second)
        for betno in (200103, 200104, 200201, 200301):
            self.assertIn(betno, first)
            self.assertGreater(first[betno], 1.0)

    def test_member_betdata_and_agent_monitor_share_same_odds_baseline(self):
        for gid, expected_count in ((2001, 171), (2102, 92), (2202, 320), (2300, 52)):
            bet_rows = sim.api_bet_data({}, game_id=gid)['Data']['OddsDatas']
            all_mts = sorted({int(r['MarketTypeId']) for r in sim.game_odds_rows(gid)})
            monitor_rows = sim.api_monitor_init({'MarketTypeIds': json.dumps(all_mts)}, game_id=gid)['Data']['MainData']['OddsData']
            self.assertEqual(len(bet_rows), expected_count, gid)
            self.assertEqual(len(monitor_rows), expected_count, gid)
            bet_odds = {int(r['BetNo']): float(r['Odds']) for r in bet_rows}
            monitor_odds = {int(r['BetNo']): float(r['Odds']) for r in monitor_rows}
            self.assertEqual(bet_odds, monitor_odds, gid)

    def test_audit_artifact_records_evidence_based_scope(self):
        fp = os.path.join(ROOT, 'docs/daxin-map/a5-odds-auto-reduce-audit.json')
        with open(fp, encoding='utf-8') as f:
            audit = json.load(f)
        self.assertEqual(audit['ticket'], 'A5')
        self.assertEqual(audit['capture_odds']['groups_with_changed_odds'], 0)
        self.assertGreaterEqual(audit['capture_odds']['groups'], 1000)
        self.assertEqual(audit['subcompany_configs']['is_enabled_values'], [0])
        endpoint_evidence = audit['subcompany_configs']['endpoint_evidence']
        self.assertGreaterEqual(int(endpoint_evidence['subcompany']['status_counts'].get('1', 0)), 4)
        self.assertEqual(endpoint_evidence['company_jump']['success_paths'], [])
        self.assertEqual(endpoint_evidence['company_auto_drop']['success_paths'], [])
        self.assertFalse(audit['local_behavior']['random_wave_present'])
        self.assertEqual(audit['local_behavior']['cross_period_changed_count'], 0)
        self.assertIn('非营业时间(4-8)', audit['static_rules']['business_hours']['text'])
        rules = audit['static_rules']['member_rule_business_hours']
        self.assertIn('game2001.html', rules)
        self.assertIn('每天上午09:00:00到凌晨04:00:00', rules['game2001.html'])
        notices = audit['static_rules']['member_rule_odds_floating_notice']
        self.assertIn('所有号码赔率将不时浮动', notices['game2001.html'])
        implemented = '；'.join(audit['conclusion']['implemented_scope'])
        self.assertIn('取消种子伪随机 ±1.5% 赔率波动', implemented)
        self.assertIn('人工调赔', implemented)
        self.assertIn('Details1/2 仅作前端渲染派生', implemented)
        self.assertTrue(audit['static_rules']['frontend_transform'])
        self.assertIn('delete e.Data.Details', ''.join(x['text'] for x in audit['static_rules']['frontend_transform']))
        not_implemented = '；'.join(audit['conclusion']['not_implemented_scope'])
        self.assertIn('未实现累计占成阶梯降赔推测算法', not_implemented)
        self.assertIn('未把 4-8 点账号配置约束当作赔率计算条件', not_implemented)


if __name__ == '__main__':
    unittest.main(verbosity=2)
