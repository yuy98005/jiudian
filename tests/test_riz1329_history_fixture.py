#!/usr/bin/env python3
"""Offline validation for the fixed RIZ-1329 four-family history seed."""

import hashlib
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'shared'))
sys.path.insert(0, str(ROOT / 'tests'))

import daxin_test_isolation  # noqa: F401,E402
import riz1329_history_fixture as fixture  # noqa: E402
import sim  # noqa: E402


CANONICAL_SHA256 = 'e446f469a36d17aac16c5578fc8d11776f2ffdb327f3615763448d222acff195'
EXPECTED_ROWS = [
    (2001, '20261210001', 931001, 200201, 10),
    (2102, '20261210002', 931002, 100201, 20),
    (2202, '20261210003', 931003, 400201, 30),
    (2300, '20261210004', 931004, 1300104, 40),
]


class RIZ1329HistoryFixtureTest(daxin_test_isolation.IsolatedSimTestCase):
    def setUp(self):
        self.assert_using_isolated_sim_files(sim)
        self.original = {path: Path(path).read_bytes() for path in (sim.STATE_FILE, sim.BETS_FILE)}
        sim._save_json(sim.STATE_FILE, fixture.state())
        sim._save_json(sim.BETS_FILE, fixture.rows())

    def tearDown(self):
        for path, data in self.original.items():
            tmp = path + '.restoretmp'
            Path(tmp).write_bytes(data)
            os.replace(tmp, path)

    def query(self, game_id, **extra):
        query = {
            '_local_memberid': [str(fixture.MEMBER_ID)],
            'date': [fixture.DATE],
            'gameid': [str(game_id)],
            'SettleStatus': ['1'],
        }
        query.update({key: [str(value)] for key, value in extra.items()})
        return query

    def test_seed_is_fixed_and_repeatable(self):
        first = fixture.canonical()
        second = fixture.canonical()
        self.assertEqual(first, second)
        self.assertEqual(hashlib.sha256(first.encode()).hexdigest(), CANONICAL_SHA256)
        rows = fixture.rows()
        actual = [(row['GameId'], row['PeriodNo'], row['BetId'], row['BetNo'], row['BetMoney'])
                  for row in rows]
        self.assertEqual(actual, EXPECTED_ROWS)
        self.assertEqual(len({row['BetId'] for row in rows}), 4)
        self.assertEqual(len({row['PeriodNo'] for row in rows}), 4)
        self.assertTrue(all(row['BetTime'] == fixture.DATE + ' 10:00:00' for row in rows))
        self.assertTrue(all(row['SettleStatus'] == 1 and row['BetStatus'] == 1 for row in rows))
        forbidden = {'Password', 'PasswordHash', 'Session', 'SessionId', 'Token', 'Cookie'}
        self.assertTrue(all(not forbidden.intersection(row) for row in rows))
        self.assertFalse(forbidden.intersection(fixture.member()))

    def test_seed_digest_repeats_across_processes(self):
        code = (
            'import hashlib,sys;sys.path.insert(0,%r);'
            'import riz1329_history_fixture as f;'
            'print(hashlib.sha256(f.canonical().encode()).hexdigest())'
        ) % str(ROOT / 'tests')
        command = [sys.executable, '-B', '-c', code]
        first = subprocess.check_output(command, text=True, timeout=5).strip()
        second = subprocess.check_output(command, text=True, timeout=5).strip()
        self.assertEqual(first, second)
        self.assertEqual(first, CANONICAL_SHA256)

    def test_offline_history_read_model_matches_existing_api_checks(self):
        for row in fixture.rows():
            gid = row['GameId']
            period = row['PeriodNo']
            amount = row['BetMoney']
            with self.subTest(game_id=gid):
                home = sim.api_history(self.query(gid))['Data']['BetHistory']
                daily = sim.api_bet_date_summary(self.query(gid))['Data']['Data']
                periods = sim.api_bet_period_summary(self.query(gid))['Data']['Data']
                detail = sim.api_bet_date_detail(self.query(gid, period=period))['Data']
                empty = sim.api_bet_date_detail(
                    self.query(gid, period=period, WinLoseStatus=-1))['Data']

                self.assertEqual([(r['BetCount'], r['BetMoney']) for r in home if r['Date'] == fixture.DATE],
                                 [(1, amount)])
                self.assertEqual([(r['GameId'], r['SettleStatus'], r['BetCount'], r['BetMoney']) for r in daily],
                                 [(gid, 1, 1, amount)])
                self.assertEqual([(r['PeriodNo'], r['BetCount'], r['BetMoney']) for r in periods],
                                 [(period, 1, amount)])
                self.assertEqual(detail['RecordCount'], 1)
                self.assertEqual([
                    (r['GameId'], r['BetId'], r['SettleStatus'], r['MemberProfitMoney'])
                    for r in detail['DataList'] if r.get('BetId')
                ], [(gid, row['BetId'], 1, amount)])
                self.assertEqual(empty['RecordCount'], 0)
                self.assertEqual([r for r in empty['DataList'] if r.get('BetId')], [])

    def test_other_family_rows_do_not_leak_into_selected_game(self):
        for row in fixture.rows():
            gid = row['GameId']
            detail = sim.api_bet_date_detail(self.query(gid, period=row['PeriodNo']))['Data']
            self.assertEqual({r['GameId'] for r in detail['DataList'] if r.get('BetId')}, {gid})
        all_detail = sim.api_bet_date_detail(self.query(0, period=fixture.rows()[0]['PeriodNo']))['Data']
        self.assertEqual(all_detail['RecordCount'], 1)

    def test_history_detail_requires_matching_date_and_period_in_each_family(self):
        original = fixture.rows()
        other_date = '2026-12-11'
        other_rows = [
            dict(row, BetTime=other_date + ' 10:00:00', BetId=row['BetId'] + 10,
                 PeriodNo=other_date.replace('-', '') + row['PeriodNo'][8:])
            for row in original
        ]
        sim._save_json(sim.BETS_FILE, original + other_rows)

        # Each date and period exists for this member and game, but only in its own pair.
        for first, second in zip(original, other_rows):
            gid = first['GameId']
            for date_row in (first, second):
                date = date_row['BetTime'].split(' ', 1)[0]
                for period_row in (first, second):
                    period = period_row['PeriodNo']
                    expected = [date_row['BetId']] if date_row is period_row else []
                    with self.subTest(game_id=gid, date=date, period=period):
                        response = sim.api_bet_date_detail(self.query(gid, date=date, period=period))
                        self.assertEqual(response['Status'], 1)
                        data = response['Data']
                        self.assertEqual(data['CurrentGameId'], gid)
                        self.assertEqual(data['RecordCount'], len(expected))
                        self.assertEqual([row['BetId'] for row in data['DataList'] if row.get('BetId')],
                                         expected)
                        if not expected:
                            self.assertEqual(data['DataList'], [])


if __name__ == '__main__':
    unittest.main()
