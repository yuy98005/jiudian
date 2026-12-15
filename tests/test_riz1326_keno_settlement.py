"""Reconcile sim pick-two placement, settlement, and member history."""

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

import daxin_test_isolation
import sim


class KenoSettlementTest(daxin_test_isolation.IsolatedSimTestCase):
    groups = ['01,02', '01,03', '02,03']

    def test_pick_two_partial_all_and_none(self):
        cases = (
            ('partial', [1, 2, 4, 5, 6, 7, 8, 9], (True, False, False), 11.6, 5.6),
            ('all', [1, 2, 3, 4, 5, 6, 7, 8], (True, True, True), 34.8, 28.8),
            ('none', [4, 5, 6, 7, 8, 9, 10, 11], (False, False, False), 0, -6),
        )
        for game in (2202, 2203):
            for label, numbers, wins, payout, profit in cases:
                with self.subTest(game=game, outcome=label):
                    self.replay(game, numbers, wins, payout, profit)

    def replay(self, game, numbers, wins, payout, profit):
        self.assert_using_isolated_sim_files(sim)
        account = 'riz1326_fixture'
        period = '202001010001'
        quote = dict(MarketTypeId=4310, Odds=5.8)
        child_field = 'SubBetItem' if game == 2202 else 'ChildItems'
        item = {'BetNo': 431000, 'BetMoney': 2, 'Odds': 5.8, child_field: self.groups}
        state_data = dict(balance=100, credit_reset_day=date.today().isoformat(),
                          draw_overrides={f'{game}:{period}': numbers})
        with tempfile.TemporaryDirectory(prefix='riz1326-') as directory:
            state = Path(directory) / 'state.json'
            bets = Path(directory) / 'bets.json'
            state.write_text(json.dumps(state_data))
            bets.write_text('[]')
            with patch.object(sim, 'STATE_FILE', str(state)), patch.object(sim, 'BETS_FILE', str(bets)), \
                 patch.object(sim, '_current_member_account', return_value=account):
                with patch.object(sim, 'period_info', return_value={'is_closed': False, 'period_no': period}), \
                     patch.object(sim, 'is_business_open', return_value=True), \
                     patch.object(sim, '_current_odds_map', return_value=({'431000': quote}, {})):
                    placed = sim.place_bet([item], account=account, game_id=game)
                self.assertEqual(placed['Data']['BetItems'][0]['Status'], 1)
                row, = json.loads(bets.read_bytes())
                self.assertEqual((row['BetMoney'], row['TotalBetMoney'], row['BetUnitCount']), (2, 6, 3))
                self.assertEqual(json.loads(state.read_bytes())['balance'], 94)
                self.assertTrue(sim.settle_due_bets())
                settled_bets, settled_state = bets.read_bytes(), state.read_bytes()
                water = .0519
                with patch.object(sim, 'draw_numbers', side_effect=AssertionError('settled draw reread')):
                    self.assertFalse(sim.settle_due_bets())
                    self.assertEqual(state.read_bytes(), settled_state)
                    detail = self.assert_history(game, sim._bet_date(row), payout, profit, period, water)
                self.assertEqual(bets.read_bytes(), settled_bets)
                self.assertEqual(json.loads(state.read_bytes())['balance'], round(94 + payout + water, 6))
                self.assertEqual(detail['ResultStatus'], '赢' if any(wins) else '输')
                self.assertEqual(detail['ChildItems'], self.groups)
                self.assertEqual(detail['SubBetItem'], self.groups)
                self.assertEqual(detail['ChildDatas'], [
                    dict(ChildItem=group, BetMoney=2, ResultStatus='赢' if win else '输',
                         ResultMoney=11.6 if win else 0, MemberResultMoney=9.6 if win else -2)
                    for group, win in zip(self.groups, wins)
                ])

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

    def assert_history(self, game, day, payout, profit, period='synthetic', water=.06):
        net_profit = round(profit + water, 6)
        query = {'gameid': [str(game)], 'date': [day], 'period': [period]}
        weekly = sim.api_history(query)['Data']['BetHistory']
        day_index = next(i for i, row in enumerate(weekly) if row['Date'] == day)
        day_row = weekly[day_index]
        self.assertEqual((day_row['BetMoney'], day_row['ProfitMoney']), (6, net_profit))
        self.assertEqual(weekly[day_index // 8 * 8 + 7]['BetMoney'], 6)
        daily, = sim.api_bet_date_summary(query)['Data']['Data']
        self.assertEqual((daily['BetMoney'], daily['ResultMoney'], daily['ProfitMoney']),
                         (6, profit, net_profit))
        period = sim.api_bet_period_summary(query)['Data']
        self.assertEqual((period['Data'][0]['BetMoney'], period['SubTotalBetMoney'],
                          period['TotalBetMoney']), (6, 6, 6))
        bet, subtotal, total = sim.handle('/Member/GetBetDateDetail', query, {}, game_id=game,
                                          end='member')['Data']['DataList']
        self.assertEqual((bet['BetMoney'], bet['MemberResultMoney'], bet['MemberProfitMoney']),
                         (6, profit, net_profit))
        self.assertEqual((bet['ResultMoney'], bet['MemberWaterMoney']), (payout, water))
        self.assertEqual((subtotal['BetMoney'], total['BetMoney']), (6, 6))
        return bet


if __name__ == '__main__':
    unittest.main(verbosity=2)
