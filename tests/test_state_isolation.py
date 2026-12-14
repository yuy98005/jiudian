#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""INFRA1：state/bets 默认隔离契约。"""
import hashlib
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'shared'))

import daxin_test_isolation  # noqa: F401
import sim  # noqa: E402
import sim_isolation  # noqa: E402


def sha256(fp):
    with open(fp, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


class StateIsolationTest(daxin_test_isolation.IsolatedSimTestCase):
    def test_test_entrypoint_uses_isolated_state_and_bets(self):
        self.assert_using_isolated_sim_files(sim)
        self.assertEqual(os.environ.get('DAXIN_STATE_FILE'), sim.STATE_FILE)
        self.assertEqual(os.environ.get('DAXIN_BETS_FILE'), sim.BETS_FILE)
        self.assertIn('daxin-state-isolation', sim.STATE_FILE)
        self.assertIn('daxin-state-isolation', sim.BETS_FILE)

    def test_writes_stay_in_isolated_copy(self):
        shared_state = sim_isolation.SHARED_STATE_FILE if os.path.exists(sim_isolation.SHARED_STATE_FILE) else sim_isolation.SEED_STATE_FILE
        shared_bets = sim_isolation.SHARED_BETS_FILE if os.path.exists(sim_isolation.SHARED_BETS_FILE) else sim_isolation.SEED_BETS_FILE
        shared_state_hash = sha256(shared_state)
        shared_bets_hash = sha256(shared_bets)

        st = sim._state()
        st['infra1_isolation_probe'] = 'pid-%s' % os.getpid()
        sim._save_json(sim.STATE_FILE, st)
        rows = sim._bets()
        rows.append({'BetId': 9899000000 + os.getpid(), 'Infra1IsolationProbe': True})
        sim._save_json(sim.BETS_FILE, rows)

        with open(sim.STATE_FILE, encoding='utf-8') as f:
            isolated_state = json.load(f)
        self.assertEqual(isolated_state.get('infra1_isolation_probe'), 'pid-%s' % os.getpid())
        with open(shared_state, encoding='utf-8') as f:
            shared_payload = json.load(f)
        self.assertNotIn('infra1_isolation_probe', shared_payload)
        self.assertEqual(sha256(shared_state), shared_state_hash)
        self.assertEqual(sha256(shared_bets), shared_bets_hash)

    def test_state_only_injection_derives_companion_bets_file(self):
        self.assertEqual(
            sim_isolation.companion_bets_path('/opt/ops/tmp/example-state.json'),
            '/opt/ops/tmp/example-state.bets.json',
        )

    def test_seed_files_are_canonical_and_cover_all_games(self):
        self.assertTrue(os.path.exists(sim_isolation.SEED_STATE_FILE))
        self.assertTrue(os.path.exists(sim_isolation.SEED_BETS_FILE))
        with open(sim_isolation.SEED_BETS_FILE, encoding='utf-8') as f:
            rows = json.load(f)
        games = {int(x.get('GameId') or 0) for x in rows if isinstance(x, dict)}
        self.assertEqual(set(sim.GAME_CONFIGS), games)


if __name__ == '__main__':
    unittest.main(verbosity=2)
