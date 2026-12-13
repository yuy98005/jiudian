"""Exercise real sim settlement using only synthetic stored bets and draw inputs."""

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

import daxin_test_isolation
import sim


class KenoSettlementTest(daxin_test_isolation.IsolatedSimTestCase):
    def test_pick_two_partial_all_and_none(self):
        cases = (
            ('partial', [1, 2, 4, 5, 6, 7, 8, 9], 11.6, 5.6),
            ('all', [1, 2, 3, 4, 5, 6, 7, 8], 34.8, 28.8),
            ('none', [4, 5, 6, 7, 8, 9, 10, 11], 0, -6),
        )
        for game in (2202, 2203):
            for label, numbers, payout, profit in cases:
                with self.subTest(game=game, outcome=label):
                    self.settle(game, numbers, payout, profit)

    def test_pick_two_excludes_extra_draw_number(self):
        self.settle(2202, [1, 4, 5, 6, 7, 8, 9, 10, 2], 0, -6)

    def settle(self, game, numbers, payout, profit):
        self.assert_using_isolated_sim_files(sim)
        row = dict(GameId=game, PeriodNo='synthetic', BetNo=431000,
                   MarketTypeId=4310, BetMoney=2, TotalBetMoney=6, BetUnitCount=3,
                   Odds=5.8, MemberReturnWaterRate=1, SettleStatus=0)
        row['SubBetItem' if game == 2202 else 'ChildItems'] = ['01,02', '01,03', '02,03']
        with tempfile.TemporaryDirectory(prefix='riz1326-') as directory:
            state = Path(directory) / 'state.json'
            bets = Path(directory) / 'bets.json'
            state.write_text(json.dumps(dict(balance=94, credit_reset_day=date.today().isoformat())))
            bets.write_text(json.dumps([row]))
            with patch.object(sim, 'STATE_FILE', str(state)), patch.object(sim, 'BETS_FILE', str(bets)), \
                 patch.object(sim, 'period_no_to_ts', return_value=1), \
                 patch.object(sim, 'draw_numbers', return_value=numbers):
                self.assertTrue(sim.settle_due_bets(ts=2))
                self.assertFalse(sim.settle_due_bets(ts=2))
            result = json.loads(bets.read_bytes())[0]
            self.assertEqual((result['SettleStatus'], result['ResultMoney'], result['MemberProfitMoney']),
                             (1, payout, profit))
            self.assertEqual(result['MemberWaterMoney'], .06)
            self.assertEqual(json.loads(state.read_bytes())['balance'], round(94 + payout + .06, 2))
