#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""RIZ-1278：报表占成率保持小数，管理端公司即时注单给出快速调赔和一级代理。"""
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'shared'))

import daxin_test_isolation  # noqa: F401
import reporting  # noqa: E402
import sim  # noqa: E402


def _level(row):
    try:
        return int(row.get('MemberLevel') or 0)
    except Exception:
        return 0


class HoldRateFractionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='riz1278-rate-', dir='/opt/ops/tmp')
        self.old_state = sim.STATE_FILE
        self.old_bets = sim.BETS_FILE
        sim.STATE_FILE = os.path.join(self.tmp, 'state.json')
        sim.BETS_FILE = os.path.join(self.tmp, 'bets.json')
        sim._save_json(sim.STATE_FILE, {
            'open': True, 'paused': False, 'balance': 1000, 'credit': 1000, 'adjust': {},
            'finance': {'report_share_rate': 0.9},
        })
        sim._save_json(sim.BETS_FILE, [{
            'BetId': 910001, 'GameId': 2001, 'GameName': '英国赛车', 'PeriodNo': '20261208001',
            'BetNo': 203401, 'BetNoFullName': '第三名 龙', 'BetNoName': '第三名 龙',
            'Odds': 2.0, 'BetMoney': 100.0, 'TotalBetMoney': 100.0,
            'BetTime': '2026-12-08 10:00:00', 'BetStatus': 1, 'IsCancel': False,
            'SettleStatus': 1, 'ResultStatus': '赢', 'MemberProfitMoney': 100.0,
            'ResultMoney': 200.0, 'Account': 'huiyuan111', 'MemberReturnWaterRate': 0.865,
            'HandicapId': 1,
        }])

    def tearDown(self):
        sim.STATE_FILE = self.old_state
        sim.BETS_FILE = self.old_bets
        shutil.rmtree(self.tmp, ignore_errors=True)

    def query(self):
        return {'start': ['2026-12-08'], 'end': ['2026-12-08'], 'gameIds': ['2001'], 'settleStatus': ['1']}

    def test_summary_hold_rates_are_fractions_for_percent_template(self):
        row = next(item for item in reporting.summary(self.query())['Data']['DataList']
                   if not item.get('_total_kind'))
        rate = reporting.share_rate()
        self.assertEqual(rate, 0.9)
        # format_value_general:-2 multiplies by 100. 0.9 must display as 90%, not 9000%.
        for key in ('ParentHoldMoneyRate', 'ChildHoldMoneyTurnOverRate', 'ActualHoldRateHoldRate'):
            self.assertEqual(row[key], rate)
            self.assertEqual(round(row[key] * 100, 2), 90)


class CompanyMonitorPayloadTest(unittest.TestCase):
    def setUp(self):
        self._files = {}
        for fp in (sim.STATE_FILE, sim.BETS_FILE):
            with open(fp, 'rb') as fh:
                self._files[fp] = fh.read()

    def tearDown(self):
        for fp, data in self._files.items():
            tmp = fp + '.restoretmp'
            with open(tmp, 'wb') as fh:
                fh.write(data)
            os.replace(tmp, fp)

    def test_admin_company_pageinit_lists_level1_agents_and_quick_odds(self):
        accounts = sim._agent_account_rows()
        expected = sorted(
            (
                int(row['MemberId']),
                row.get('CustomAccount') or row.get('Account') or str(int(row['MemberId'])),
            )
            for row in accounts
            if _level(row) == 2 and int(row.get('MemberId') or 0) > 0
        )
        self.assertTrue(expected)
        data = sim.handle('/Monitor/GetPageInit', {}, {}, game_id=2001, end='admin')['Data']
        self.assertEqual(data['Level'], 1)
        self.assertIs(data['IsUseQuickOdds'], True)
        got = [(item['Key'], item['Value']) for item in data['ProxyList']]
        self.assertEqual(got, expected)
        self.assertTrue(all(_level(row) != 2 or (int(row['MemberId']), row.get('CustomAccount') or row.get('Account')) in got
                            for row in accounts))
        deeper = {int(row['MemberId']) for row in accounts if _level(row) not in (0, 2)}
        self.assertTrue(deeper.isdisjoint(item['Key'] for item in data['ProxyList']))

    def test_agent_without_parent_keeps_empty_proxy_list_and_hides_quick_odds(self):
        top = next(row for row in sim._agent_account_rows() if _level(row) == 2 and not int(row.get('ParentId') or 0))
        data = sim.handle(
            '/Monitor/GetPageInit',
            {'_local_memberid': [str(top['MemberId'])]},
            {},
            game_id=2001,
            end='agent',
        )['Data']
        self.assertEqual(data['Level'], 2)
        self.assertIs(data['IsUseQuickOdds'], False)
        self.assertIsNone(data['ProxyList'])

    def test_agent_proxy_list_stays_parent_chain(self):
        child = next(row for row in sim._agent_account_rows() if _level(row) == 3 and int(row.get('ParentId') or 0))
        parent = next(row for row in sim._agent_account_rows() if int(row['MemberId']) == int(child['ParentId']))
        data = sim.handle(
            '/Monitor/GetPageInit',
            {'_local_memberid': [str(child['MemberId'])]},
            {},
            game_id=2001,
            end='agent',
        )['Data']
        self.assertIs(data['IsUseQuickOdds'], False)
        self.assertEqual(data['ProxyList'], [{
            'Key': int(parent['MemberId']),
            'Value': parent.get('CustomAccount') or parent.get('Account') or str(int(parent['MemberId'])),
        }])


if __name__ == '__main__':
    unittest.main()
