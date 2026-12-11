# -*- coding: utf-8 -*-
"""信用模式每日重置（用户定案 2026-12-09）：
跨自然日信用模式(MoneyType=1)账户 Balance 重置为 Credit；现金模式(MoneyType=2)不重置。
首次无 credit_reset_day 只初始化不重置（保护既有余额/测试种子）。"""
import time
import unittest
from unittest.mock import patch

import daxin_test_isolation  # noqa: F401
import sim


def _state_with(rows, reset_day='absent'):
    s = {'open': True, 'balance': 0.0, 'credit': 100000.0, 'agent_accounts': rows}
    if reset_day != 'absent':
        s['credit_reset_day'] = reset_day
    return s


class TestCreditDailyReset(unittest.TestCase):
    def test_first_init_only_marks_day_no_reset(self):
        rows = [{'Account': 'a1', 'MoneyType': 1, 'Balance': 500.0, 'Credit': 100000.0}]
        s = _state_with(rows)
        out = sim._credit_daily_reset(s)
        self.assertEqual(out['credit_reset_day'], time.strftime('%Y%m%d'))
        # 首次不重置既有余额
        self.assertEqual(out['agent_accounts'][0]['Balance'], 500.0)

    def test_same_day_no_reset(self):
        today = time.strftime('%Y%m%d')
        rows = [{'Account': 'a1', 'MoneyType': 1, 'Balance': 500.0, 'Credit': 100000.0}]
        s = _state_with(rows, reset_day=today)
        out = sim._credit_daily_reset(s)
        self.assertEqual(out['agent_accounts'][0]['Balance'], 500.0)

    def test_cross_day_credit_reset_cash_untouched(self):
        yesterday = time.strftime('%Y%m%d', time.localtime(time.time() - 86400))
        rows = [
            {'Account': 'credit1', 'MoneyType': 1, 'Balance': 500.0, 'Credit': 100000.0},
            {'Account': 'cash1', 'MoneyType': 2, 'Balance': 300.0, 'Credit': 100000.0},
        ]
        s = _state_with(rows, reset_day=yesterday)
        out = sim._credit_daily_reset(s)
        accs = {a['Account']: a for a in out['agent_accounts']}
        # 信用模式跨天重置为 Credit 额度
        self.assertEqual(accs['credit1']['Balance'], 100000.0)
        # 现金模式不重置
        self.assertEqual(accs['cash1']['Balance'], 300.0)
        # 重置日期更新为今天
        self.assertEqual(out['credit_reset_day'], time.strftime('%Y%m%d'))

    def test_credit_default_when_credit_missing(self):
        yesterday = time.strftime('%Y%m%d', time.localtime(time.time() - 86400))
        rows = [{'Account': 'c1', 'MoneyType': 1, 'Balance': 10.0}]  # 无 Credit 字段
        s = _state_with(rows, reset_day=yesterday)
        out = sim._credit_daily_reset(s)
        self.assertEqual(out['agent_accounts'][0]['Balance'], 100000.0)

    def test_explicit_zero_and_legacy_credit_priority(self):
        rows = [
            {'MoneyType': 1, 'Balance': 12, 'Amount': 0},
            {'MoneyType': 1, 'Balance': 12, 'Credit': 0, 'Amount': 80},
            {'MoneyType': 1, 'Balance': 12, 'Credit': 40, 'Amount': 80},
            {'MoneyType': 1, 'Balance': 12, 'Credit': '', 'Amount': 75},
            {'MoneyType': 2, 'Balance': 12, 'Amount': 0},
        ]
        with patch.object(time, 'strftime', return_value='20260111'):
            out = sim._credit_daily_reset(_state_with(rows, reset_day='20260110'))
        self.assertEqual([r['Balance'] for r in out['agent_accounts']], [0, 0, 40, 75, 12])


if __name__ == '__main__':
    unittest.main()
