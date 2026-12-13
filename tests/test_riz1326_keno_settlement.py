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
        day = date.today().isoformat()
        row = dict(GameId=game, PeriodNo='synthetic', BetNo=431000, BetId=1,
                   Account='qa_history_member', BetTime=f'{day} 12:00:00',
                   MarketTypeId=4310, BetMoney=2, TotalBetMoney=6, BetUnitCount=3,
                   Odds=5.8, MemberReturnWaterRate=1, SettleStatus=0)
        row['SubBetItem' if game == 2202 else 'ChildItems'] = ['01,02', '01,03', '02,03']
        with tempfile.TemporaryDirectory(prefix='riz1326-') as directory:
            state = Path(directory) / 'state.json'
            bets = Path(directory) / 'bets.json'
            state.write_text(json.dumps(dict(balance=94, credit_reset_day=day)))
            bets.write_text(json.dumps([row]))
            with patch.object(sim, 'STATE_FILE', str(state)), patch.object(sim, 'BETS_FILE', str(bets)), \
                 patch.object(sim, '_current_member_account', return_value=row['Account']), \
                 patch.object(sim, 'period_no_to_ts', return_value=1), \
                 patch.object(sim, 'draw_numbers', return_value=numbers):
                self.assertTrue(sim.settle_due_bets(ts=2))
                self.assertFalse(sim.settle_due_bets(ts=2))
                settled_bytes = bets.read_bytes()
                self.assert_history(game, day, payout, profit)
                self.assertEqual(bets.read_bytes(), settled_bytes)
            result = json.loads(settled_bytes)[0]
            self.assertEqual((result['SettleStatus'], result['ResultMoney'], result['MemberProfitMoney']),
                             (1, payout, profit))
            self.assertEqual(result['BetMoney'], 2)
            self.assertEqual(result['MemberWaterMoney'], .06)
            self.assertEqual(json.loads(state.read_bytes())['balance'], round(94 + payout + .06, 2))

    def assert_history(self, game, day, payout, profit):
        net_profit = round(profit + .06, 6)
        query = {'gameid': [str(game)], 'date': [day], 'period': ['synthetic']}
        weekly = sim.api_history(query)['Data']['BetHistory']
        day_row = next(row for row in weekly if row['Date'] == day)
        self.assertEqual((day_row['BetMoney'], day_row['ProfitMoney']), (6, net_profit))
        self.assertEqual(weekly[-1]['BetMoney'], 6)
        daily, = sim.api_bet_date_summary(query)['Data']['Data']
        self.assertEqual((daily['BetMoney'], daily['ResultMoney'], daily['ProfitMoney']),
                         (6, profit, net_profit))
        period = sim.api_bet_period_summary(query)['Data']
        self.assertEqual((period['Data'][0]['BetMoney'], period['SubTotalBetMoney'],
                          period['TotalBetMoney']), (6, 6, 6))
        bet, subtotal, total = sim.api_bet_date_detail(query)['Data']['DataList']
        self.assertEqual((bet['BetMoney'], bet['MemberResultMoney'], bet['MemberProfitMoney']),
                         (6, profit, net_profit))
        self.assertEqual(bet['MemberWaterMoney'], .06)
        self.assertEqual((subtotal['BetMoney'], total['BetMoney']), (6, 6))


if __name__ == '__main__':
    unittest.main(verbosity=2)
