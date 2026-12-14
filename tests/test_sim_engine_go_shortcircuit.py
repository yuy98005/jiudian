#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R1/R2：sim 结算/信用重置双引擎对 Go 管辖账户短路。

账户级裁决口径：`_go_ledger` 用 gid=0 判定钱包归属，钱包是账户级金丝雀——
因此 sim 侧账户级资金引擎（结算入账、信用日重置）必须对同一判定口径短路：
- 裁决明确 go：sim 不重置该行、不结算该账户注单
- 裁决 sim/None/异常：保持 legacy 行为（不确定时不引入新故障模式）
"""
import json
import os
import sys
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'shared'))

import daxin_test_isolation  # noqa: F401
import sim  # noqa: E402


def _state_with(rows, reset_day='absent'):
    s = {'open': True, 'balance': 0.0, 'credit': 100000.0, 'agent_accounts': rows}
    if reset_day != 'absent':
        s['credit_reset_day'] = reset_day
    return s


class CreditResetShortCircuitTest(unittest.TestCase):
    def setUp(self):
        self.files = {}
        for fp in (sim.STATE_FILE, sim.BETS_FILE):
            with open(fp, 'rb') as fh:
                self.files[fp] = fh.read()
        sim._save_json(sim.STATE_FILE, {'open': True, 'adjust': {}, 'agent_accounts': []})
        self.orig = sim._go_read_source

    def tearDown(self):
        sim._go_read_source = self.orig
        for fp, data in self.files.items():
            tmp = fp + '.restoretmp'
            with open(tmp, 'wb') as fh:
                fh.write(data)
            os.replace(tmp, fp)

    def _yesterday(self):
        return time.strftime('%Y%m%d', time.localtime(time.time() - 86400))

    def test_reset_skips_go_managed_row(self):
        sim._go_read_source = lambda account, gid: 'go' if account == 'canarymember' else 'sim'
        rows = [
            {'Account': 'canarymember', 'MoneyType': 1, 'Balance': 500.0, 'Credit': 100000.0, 'MemberId': 4330042},
            {'Account': 'simmember', 'MoneyType': 1, 'Balance': 500.0, 'Credit': 100000.0, 'MemberId': 4330099},
        ]
        out = sim._credit_daily_reset(_state_with(rows, reset_day=self._yesterday()))
        accs = {a['Account']: a for a in out['agent_accounts']}
        self.assertEqual(accs['canarymember']['Balance'], 500.0, 'Go 管辖账户 sim 不得重置')
        self.assertEqual(accs['simmember']['Balance'], 100000.0, 'sim 账户照常重置')

    def test_reset_skip_writes_no_audit_for_go_row(self):
        sim._go_read_source = lambda account, gid: 'go'
        rows = [{'Account': 'canarymember', 'MoneyType': 1, 'Balance': 500.0, 'Credit': 100000.0, 'MemberId': 4330042}]
        out = sim._credit_daily_reset(_state_with(rows, reset_day=self._yesterday()))
        logs = out.get('member_manage_logs') or []
        self.assertFalse([x for x in logs if x.get('MemberId') == 4330042], 'Go 管辖账户不得产生 sim 重置审计')

    def test_reset_failopen_on_read_source_error(self):
        def boom(account, gid):
            raise RuntimeError('go down')
        sim._go_read_source = boom
        rows = [{'Account': 'canarymember', 'MoneyType': 1, 'Balance': 500.0, 'Credit': 100000.0}]
        out = sim._credit_daily_reset(_state_with(rows, reset_day=self._yesterday()))
        self.assertEqual(out['agent_accounts'][0]['Balance'], 100000.0, '裁决异常时保持 legacy 重置（fail-open）')

    def test_reset_ungated_when_read_source_none(self):
        sim._go_read_source = lambda account, gid: None
        rows = [{'Account': 'canarymember', 'MoneyType': 1, 'Balance': 500.0, 'Credit': 100000.0}]
        out = sim._credit_daily_reset(_state_with(rows, reset_day=self._yesterday()))
        self.assertEqual(out['agent_accounts'][0]['Balance'], 100000.0, '裁决关闭时行为不变')


class SettleShortCircuitTest(unittest.TestCase):
    def setUp(self):
        self.files = {}
        for fp in (sim.STATE_FILE, sim.BETS_FILE):
            with open(fp, 'rb') as fh:
                self.files[fp] = fh.read()
        self.orig_rs = sim._go_read_source
        self.orig_dn = sim.draw_numbers
        self.orig_pts = sim.period_no_to_ts
        self.period = '20200101001'
        sim.draw_numbers = lambda period_no, game_id=None: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
        sim.period_no_to_ts = lambda period_no, game_id=None: time.time() - 60  # 已开奖
        sim._save_json(sim.STATE_FILE, {
            'open': True, 'balance': 100000.0, 'credit': 100000.0, 'adjust': {},
            'agent_accounts': [
                {'Account': 'canarymember', 'MoneyType': 1, 'Balance': 1000.0, 'Credit': 100000.0, 'MemberId': 4330042},
                {'Account': 'simmember', 'MoneyType': 1, 'Balance': 1000.0, 'Credit': 100000.0, 'MemberId': 4330099},
            ],
        })
        sim._go_read_source = lambda account, gid: 'go' if account == 'canarymember' else 'sim'

    def tearDown(self):
        sim._go_read_source = self.orig_rs
        sim.draw_numbers = self.orig_dn
        sim.period_no_to_ts = self.orig_pts
        for fp, data in self.files.items():
            tmp = fp + '.restoretmp'
            with open(tmp, 'wb') as fh:
                fh.write(data)
            os.replace(tmp, fp)

    def _seed_bet(self, account, bet_id):
        return {
            'BetId': bet_id, 'Account': account, 'GameId': 2001, 'PeriodNo': self.period,
            'BetNo': 200201, 'BetNoFullName': '冠亚 大', 'Odds': 2.0, 'BetMoney': 10.0,
            'TotalBetMoney': 10.0, 'BetUnitCount': 1, 'SettleStatus': 0,
            'BetTime': '2020-01-01 00:00:00',
        }

    def test_settle_skips_go_managed_bet(self):
        bets = [self._seed_bet('canarymember', 101), self._seed_bet('simmember', 102)]
        sim._save_json(sim.BETS_FILE, bets)
        sim.settle_due_bets(time.time())
        out = {b['BetId']: b for b in sim._bets()}
        self.assertEqual(int(out[101].get('SettleStatus') or 0), 0, 'Go 管辖账户注单 sim 不得结算')
        self.assertNotEqual(int(out[102].get('SettleStatus') or 0), 0, 'sim 账户注单照常结算')

    def test_settle_skip_no_wallet_credit_for_go_bet(self):
        # 用必赢注（200202 在号码 1..10 下为赢）确保派彩非零——只要结算发生钱包必动。
        bet = self._seed_bet('canarymember', 101)
        bet['BetNo'] = 200202
        sim._save_json(sim.BETS_FILE, [bet])
        sim.settle_due_bets(time.time())
        st = sim._state()
        row = [a for a in st.get('agent_accounts', []) if a.get('Account') == 'canarymember'][0]
        self.assertEqual(float(row.get('Balance') or 0), 1000.0, '短路不得触碰会员行余额')
        self.assertEqual(float(st.get('balance') or 0), 100000.0, '短路不得触碰 legacy 钱包')

    def test_settle_failopen_on_read_source_error(self):
        def boom(account, gid):
            raise RuntimeError('go down')
        sim._go_read_source = boom
        bets = [self._seed_bet('canarymember', 101)]
        sim._save_json(sim.BETS_FILE, bets)
        sim.settle_due_bets(time.time())
        out = sim._bets()[0]
        self.assertNotEqual(int(out.get('SettleStatus') or 0), 0, '裁决异常时保持 legacy 结算（fail-open）')


if __name__ == '__main__':
    unittest.main()
