import json
import secrets
import unittest
import time
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding

from daxin_test_isolation import IsolatedSimTestCase
import sim


class MoneyModesDrill(IsolatedSimTestCase):
    def test_midnight_uses_configured_amount_for_new_credit_account(self):
        self.assert_using_isolated_sim_files(sim)
        state = {'credit_reset_day': '20260110', 'agent_accounts': [
            {'MemberId': 1, 'MoneyType': 1, 'Amount': 150, 'Balance': 140.09},
            {'MemberId': 2, 'ParentId': 1, 'MoneyType': 1, 'Amount': 40, 'Balance': 20},
        ]}
        with patch.object(time, 'strftime', return_value='20260111'), \
                patch.object(sim, '_save_json'):
            sim._credit_daily_reset(state)
        self.assertEqual(state['agent_accounts'][0]['Balance'], 110)
        self.assertEqual(state['agent_accounts'][1]['Balance'], 40)

    def test_open_adjust_bet_settle_and_cross_midnight(self):
        self.assert_using_isolated_sim_files(sim)
        original_state, original_bets = sim._state(), sim._bets()
        self.addCleanup(sim._save_json, sim.STATE_FILE, original_state)
        self.addCleanup(sim._save_json, sim.BETS_FILE, original_bets)

        clock = [datetime(2026, 1, 10, 23, 50).timestamp()]
        real_strftime = time.strftime
        # Explicit clock applies to date-based reset and to lazy settlement reads.
        with patch.object(time, 'time', side_effect=lambda: clock[0]), \
                patch.object(time, 'strftime', side_effect=lambda fmt, *args:
                             real_strftime(fmt, *(args or (time.localtime(clock[0]),)))):
            fixture = {'agent_accounts': sim._agent_account_rows(), 'open': True,
                       'finance': {'default_member_water_rate': 0.865}}
            sim._save_json(sim.STATE_FILE, fixture)
            sim._save_json(sim.BETS_FILE, [])

            def query(mid):
                return {'memberid': [str(mid)], '_local_memberid': [str(mid)]}

            def read(path, q, end):
                result = sim.handle(path, q, {}, game_id=2001, end=end)
                self.assertEqual(result['Status'], 1, path)
                return result['Data']

            key = serialization.load_pem_private_key(
                (Path(sim.BASE) / 'local_rsa_private.pem').read_bytes(), password=None).public_key()

            def create(account, kind, amount, parent=4327465, level=11):
                info = key.encrypt((account + ',' + secrets.token_hex(8)).encode(), padding.PKCS1v15()).hex()
                result = sim.api_agent_create_member({'Data': json.dumps({
                    'Info': info, 'ParentId': parent,
                    'MemberLevel': level, 'MoneyType': kind,
                    'BalanceGroupSetting': [{'Amount': amount}],
                })})
                self.assertEqual(result['Status'], 1)
                return int(result['Data'])

            parent = create('r1315parent', 2, 500, level=3)
            credit = create('r1315credit', 1, 100, parent)
            cash = create('r1315cash', 2, 0, parent)

            update = {'Data': json.dumps({'MemberId': credit, 'BalanceGroupSetting': [{'Amount': 150}]})}
            self.assertEqual(sim.api_agent_update_member_setting(update)['Status'], 1)
            audit = read('/Member/GetManageLog', query(credit), 'agent')['Details']
            self.assertTrue(any(row['Description'] == '修改会员额度' for row in audit))
            transfer_query = {'memberid': [str(cash)], '_local_memberid': [str(parent)]}
            token = read('/Member/GetSaveDraw', transfer_query, 'agent')['SaveToken']
            transfer = {'MemberId': cash, 'SaveToken': token, 'SaveDrawType': 1,
                        'AmountList': [{'BalanceGroup': 1, 'Amount': 100}]}
            self.assertEqual(sim.api_agent_do_save_draw(
                transfer_query, {'Data': json.dumps(transfer)})['Status'], 1)
            entry = read('/Member/GetSaveDrawLog', {}, 'agent')['ListData'][0]
            self.assertEqual((entry['MemberId'], entry['Amount'], entry['AfterBalance']), (cash, 100, 100))
            self.assertEqual(sim._agent_account_find(parent)['Balance'], 250)

            period = sim.period_info(clock[0], 2001)
            clock[0] = period['period_start'] + 5
            period_no = period['period_no']
            with patch.object(sim, 'draw_numbers', return_value=[1, 2, 3, 4, 5, 6, 7, 8, 9, 10]):
                bet_ids = []
                for mid, opening in ((credit, 150), (cash, 100)):
                    before = read('/Member/MemberInfo', query(mid), 'member')
                    self.assertEqual(before['Balance'], opening)
                    odds = next(row['Odds'] for row in sim.api_bet_data({}, {}, 2001)['Data']['OddsDatas']
                                if row['BetNo'] == 200201)
                    payload = {'PeriodNo': period_no, 'BetItems': [{'BetNo': 200201, 'Odds': odds, 'BetMoney': 10}]}
                    result = sim.handle('/Bet/DoBet', query(mid), {'betParams': [json.dumps(payload)]},
                                        game_id=2001, end='member')
                    self.assertEqual(result['Status'], 1)
                    row = result['Data']['BetItems'][0]
                    self.assertEqual(row['Status'], 1, row['FailReason'])
                    bet_ids.append(row['BetId'])
                    self.assertEqual(read('/Member/MemberInfo', query(mid), 'member')['Balance'], opening - 10)
                clock[0] = sim.period_no_to_ts(period_no, 2001) + 1
                for mid, opening in ((credit, 150), (cash, 100)):
                    self.assertAlmostEqual(read('/Member/MemberInfo', query(mid), 'member')['Balance'], opening - 9.9135)
                    history = read('/App/GetHistory', query(mid), 'member')['BetHistory']
                    day = next(row for row in history if row['Date'] == '2026-01-10')
                    self.assertEqual((day['BetCount'], day['BetMoney'], day['WaterMoney']), (1, 10, 0.0865))

                def report(end):
                    rows = read('/Report/GetReportBetDetail', {'periodNo': [period_no]}, end)['Details']
                    return {row['BetId']: (row['BetMoney'], row['MemberResultMoney'], row['MemberWaterMoney'])
                            for row in rows if row['BetId'] in bet_ids}

                expected = {bet_id: (10, -10, 0.0865) for bet_id in bet_ids}
                self.assertEqual(report('admin'), expected)
                self.assertEqual(report('agent'), expected)
                self.assertEqual({row['BetId']: (row['BetMoney'], row['MemberProfitMoney'], row['MemberWaterMoney'])
                                  for row in sim._bets()}, expected)
                print(f'\nperiod={period_no} sim reports match settlement for {len(bet_ids)} bets')

            clock[0] = datetime(2026, 1, 11, 0, 1).timestamp()
            credit_info = read('/App/GetPersonalInfo', query(credit), 'member')
            cash_info = read('/App/GetPersonalInfo', query(cash), 'member')
            self.assertEqual(cash_info['Balance'], 90.0865)
            self.assertEqual(credit_info['Credit'], 150)
            self.assertEqual(credit_info['Balance'], 150)
            audit = read('/Member/GetManageLog', query(credit), 'agent')['Details']
            resets = [r for r in audit if r['Description'] == '信用额度日重置']
            self.assertEqual(len(resets), 1)
            self.assertIn('140.0865', resets[0]['BeforeDescription'])
            self.assertIn('150', resets[0]['AfterDescription'])
            cash_audit = read('/Member/GetManageLog', query(cash), 'agent')['Details']
            self.assertFalse(any(r['Description'] == '信用额度日重置' for r in cash_audit))
            print(f'cross-midnight sim credit={credit_info["Balance"]}; cash={cash_info["Balance"]}')

            legacy = sim._agent_account_find(credit)
            legacy['Credit'] = 150
            legacy['Amount'] = 200
            sim._agent_account_replace(legacy)
            zero = {'Data': json.dumps({'MemberId': credit, 'BalanceGroupSetting': [{'Amount': 0}]})}
            self.assertEqual(sim.api_agent_update_member_setting(zero)['Status'], 1)
            self.assertEqual(read('/App/GetPersonalInfo', query(credit), 'member')['Balance'], 0)
            clock[0] = datetime(2026, 1, 12, 0, 1).timestamp()
            credit_info = read('/App/GetPersonalInfo', query(credit), 'member')
            self.assertEqual((credit_info['Credit'], credit_info['Balance']), (0, 0))


if __name__ == '__main__':
    unittest.main(verbosity=2)
