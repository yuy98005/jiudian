import json
import sys
import tempfile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import capture_real_member_direct_bets_1511 as driver


LEDGER_FIXTURE = '''# 台账

## 逐笔账（新发生的写这里，最新在最上）

| 日期 | 账号 | 游戏/期号 | 注额 | 用途/工单 | 证据路径 | 结算盈亏 | 净成本 |
|---|---|---|---|---|---|---|---|
| 2026-12-17 | huiyuan1111 | 2002 / 202612170185 | 2 元 | RIZ-1541 会员 PC 手工直注，BetId 15298504 | `old.json` | 待结算 | 待结算 |
'''


class Riz1511DriverTest(unittest.TestCase):
    def test_contracts_cover_exactly_seven_games(self):
        self.assertEqual(set(driver.GAME_CONTRACTS), {2003, 2102, 2103, 2202, 2203, 2300, 2301})
        self.assertEqual(driver.GAME_CONTRACTS[2003]['link'], 'liangm')
        self.assertEqual(driver.GAME_CONTRACTS[2203]['link'], 'liangm')
        for gid in (2102, 2103, 2300, 2301):
            self.assertEqual(driver.GAME_CONTRACTS[gid]['link'], 'zhengh')

    def test_scrub_redacts_credentials_sessions_and_urls(self):
        source = {
            'Token': 'secret-token',
            'Nested': {'SessionId': 'session-value', 'Balance': 500},
            'amount': Decimal('2'),
            'url': 'https://example.invalid/(S(abc123))/App/Index?Token=abc123&Info=abc123&device=0',
        }
        clean = driver.scrub(source)
        self.assertEqual(clean['Token'], '[redacted]')
        self.assertEqual(clean['Nested']['SessionId'], '[redacted]')
        self.assertEqual(clean['Nested']['Balance'], 500)
        self.assertEqual(clean['amount'], '2')
        self.assertEqual(clean['url'], 'https://example.invalid/(S(REDACTED))/App/Index?Token=REDACTED&Info=REDACTED&device=0')
        self.assertNotIn('abc123', json.dumps(clean))

    def test_safe_store_omits_pages_and_redacts_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = driver.SafeStore(Path(tmp))
            store.save_page('login', '<html>secret</html>')
            store.save_json('sample', {'Token': 'abc', 'Status': 1})
            store.close() if hasattr(store, 'close') else store.index_fp.close()
            self.assertFalse(list((Path(tmp) / 'pages').glob('*')))
            saved = json.loads((Path(tmp) / 'maps/sample.json').read_text())
            self.assertEqual(saved, {'Token': '[redacted]', 'Status': 1})

    def test_ledger_insert_is_idempotent_and_settles_same_bet(self):
        entry = {
            'date': '2026-12-17', 'game_id': 2003, 'period': '202612170001',
            'amount': '2', 'bet_id': 16000001, 'evidence': 'run/maps/game-2003-dobet.json',
        }
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Path(tmp) / 'ledger.md'
            ledger.write_text(LEDGER_FIXTURE, encoding='utf-8')
            self.assertTrue(driver.append_ledger(entry, ledger))
            self.assertFalse(driver.append_ledger(entry, ledger))
            driver.settle_ledger(16000001, '-2', '0', '0', '2', ledger)
            text = ledger.read_text(encoding='utf-8')
            self.assertEqual(text.count('BetId 16000001'), 1)
            self.assertIn('| 盈亏 -2；未含水输赢 0；退水 0 | 2 元 |', text)
            self.assertIn('BetId 15298504', text)

    def test_week_stake_counts_only_current_week(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Path(tmp) / 'ledger.md'
            ledger.write_text(LEDGER_FIXTURE + '| 2026-12-09 | qa | 2001 / old | 2 元 | old | `old` | 0 | 0 |\n', encoding='utf-8')
            self.assertEqual(driver.week_stake(ledger, date(2026, 12, 17)), Decimal('2'))

    def test_settlement_net_cost_uses_net_profit_when_present(self):
        row = {
            'MemberProfitMoney': '1.9654', 'MemberResultMoney': '3.9654',
            'MemberWaterMoney': '0.0173', 'MemberNetProfitMoney': '1.9827',
        }
        self.assertEqual(driver.settlement_values(row), ('1.9654', '3.9654', '0.0173', '-1.9827'))

    def test_real_history_profit_already_includes_water(self):
        row = {
            'MemberProfitMoney': '1.9827', 'MemberResultMoney': '1.9654',
            'MemberWaterMoney': '0.0173',
        }
        self.assertEqual(driver.settlement_values(row), ('1.9827', '1.9654', '0.0173', '-1.9827'))

    def test_accepted_item_requires_business_and_item_success(self):
        self.assertIsNone(driver.accepted_item({'Status': 0, 'Data': {'BetItems': []}}))
        payload = {'Status': 1, 'Data': {'BetItems': [{'Status': 1, 'BetId': 1}]}}
        self.assertEqual(driver.accepted_item(payload)['BetId'], 1)


if __name__ == '__main__':
    unittest.main()
