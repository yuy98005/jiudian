#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""RIZ-1580 B2：H5 快选请求键 QuickSelectId 与既有 quickSelectId 取同一个 id。"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'shared'))

import daxin_test_isolation  # noqa: F401
import sim  # noqa: E402

ROW_KEYS = ['MarketTypeId', 'BetNo', 'Odds', 'IsPaused']
OPEN_ROWS = [
    {'MarketTypeId': 2002, 'BetNo': 200202, 'Odds': 1.7817, 'IsPaused': 0},
    {'MarketTypeId': 2012, 'BetNo': 201202, 'Odds': 1.9827, 'IsPaused': 0},
    {'MarketTypeId': 2022, 'BetNo': 202202, 'Odds': 1.9827, 'IsPaused': 0},
]


class QuickSelectIdCaseTest(unittest.TestCase):
    def setUp(self):
        self._saved = {}
        for fp in (sim.STATE_FILE, sim.BETS_FILE):
            with open(fp, 'rb') as fh:
                self._saved[fp] = fh.read()
        self._orig_period_info = sim.period_info
        info = dict(sim.period_info(game_id=2001))
        info.update({'is_closed': False, 'close_cd': 100, 'draw_cd': 130})
        self.open_info = info
        sim.period_info = lambda ts=None, game_id=None: self.open_info
        sim._save_json(sim.STATE_FILE, {
            'open': True, 'paused': False, 'fast_closed': {}, 'paused_markets': {},
        })

    def tearDown(self):
        sim.period_info = self._orig_period_info
        for fp, data in self._saved.items():
            with open(fp, 'wb') as fh:
                fh.write(data)

    def _rows(self, query, via_route=False):
        if via_route:
            resp = sim.handle('/Member/GetQuickSelectBetOddsData', query, {}, game_id=2001)
        else:
            resp = sim.api_quickselect(query, 2001)
        self.assertEqual(resp.get('Status'), 1, resp)
        self.assertEqual(list(resp.get('Data', {}).keys()), ['BetNoOddsData'], resp)
        return resp['Data']['BetNoOddsData']

    def _assert_open_contract(self, rows):
        self.assertEqual(len(rows), 3, rows)
        for got, expected in zip(rows, OPEN_ROWS):
            self.assertEqual(list(got.keys()), ROW_KEYS, got)
            self.assertEqual(int(got['MarketTypeId']), expected['MarketTypeId'])
            self.assertEqual(int(got['BetNo']), expected['BetNo'])
            self.assertAlmostEqual(float(got['Odds']), expected['Odds'], places=6)
            self.assertEqual(int(got['IsPaused']), 0)

    def test_only_quickselect_id_matches_lowercase_when_open(self):
        lower = self._rows({'quickSelectId': '1'})
        self._assert_open_contract(lower)
        self.assertEqual(self._rows({'quickSelectId': ['1']}), lower)
        self.assertEqual(self._rows({'quickSelectId[]': ['1']}), lower)
        for query in (
            {'QuickSelectId': '1'},
            {'QuickSelectId': ['1']},
            {'QuickSelectId[]': ['1']},
        ):
            self.assertEqual(self._rows(query), lower, query)
        routed = self._rows({'QuickSelectId': ['1']}, via_route=True)
        self.assertEqual(routed, lower)

    def test_missing_or_invalid_id_stays_empty(self):
        for query in (
            {},
            {'QuickSelectId': ''},
            {'QuickSelectId': []},
            {'quickSelectId': ''},
            {'quickSelectId[]': []},
            {'QuickSelectId': 'abc'},
            {'quickSelectId': 'not-an-id'},
            {'GameId': ['2001']},
        ):
            self.assertEqual(self._rows(query), [], query)


if __name__ == '__main__':
    unittest.main(verbosity=2)
