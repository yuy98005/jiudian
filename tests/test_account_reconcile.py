#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import copy
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tools'))
import reconcile_account_tree as recon


def fixture():
    sim_rows = [
        {'MemberId': 100, 'Account': 'zzk688', 'CustomAccount': '', 'ParentId': 0, 'ParentLevel': 0,
         'MemberLevel': 2, 'MoneyType': 1, 'Amount': 500, 'Balance': '300', 'TotalHoldRate': 90,
         'IsDisabled': False, 'IsLocked': False, 'IsPaused': False, 'GoMemberId': 1},
        {'MemberId': 101, 'Account': 'huiyuan111', 'CustomAccount': 'hyalias', 'ParentId': 100, 'ParentLevel': 2,
         'MemberLevel': 11, 'MoneyType': 1, 'Amount': 200, 'Balance': '150', 'TotalHoldRate': 0,
         'IsDisabled': False, 'IsLocked': False, 'IsPaused': False, 'GoMemberId': 2},
    ]
    go_rows = [
        {'member_id': 1, 'account': 'ZZK688', 'custom_account': '', 'parent_id': 0, 'parent_level': 0,
         'member_level': 2, 'money_type': 1, 'credit': '500', 'balance': '300', 'total_hold_rate': '90',
         'is_disabled': False, 'is_locked': False, 'is_paused': False},
        {'member_id': 2, 'account': 'huiyuan111', 'custom_account': 'hyalias', 'parent_id': 1, 'parent_level': 2,
         'member_level': 11, 'money_type': 1, 'credit': '200', 'balance': '150', 'total_hold_rate': '0',
         'is_disabled': False, 'is_locked': False, 'is_paused': False},
    ]
    logs = [
        {'id': 1, 'member_id': 1, 'change_type': 'migration_opening', 'amount': '500', 'balance_after': '500'},
        {'id': 2, 'member_id': 2, 'change_type': 'account_opening', 'amount': '200', 'balance_after': '200'},
        {'id': 3, 'member_id': 1, 'change_type': 'credit_assign', 'amount': '-200', 'balance_after': '300'},
        {'id': 4, 'member_id': 2, 'change_type': 'bet', 'amount': '-50', 'balance_after': '150'},
    ]
    return sim_rows, go_rows, logs


class AccountReconcileTest(unittest.TestCase):
    def test_consistent_tree_passes_even_when_sim_and_go_ids_differ(self):
        sim_rows, go_rows, logs = fixture()
        report = recon.reconcile_accounts(sim_rows, go_rows, logs)
        self.assertTrue(report['summary']['passed'], report)
        self.assertEqual(report['summary']['matched_count'], 2)
        self.assertEqual(report['summary']['ledger_mismatch_accounts'], 0)

    def test_detects_balance_credit_status_and_wrong_explicit_mapping(self):
        sim_rows, go_rows, logs = fixture()
        go_rows[1]['balance'] = '149'
        go_rows[1]['credit'] = '199'
        go_rows[1]['is_paused'] = True
        sim_rows[1]['GoMemberId'] = 999
        report = recon.reconcile_accounts(sim_rows, go_rows, logs)
        row = next(x for x in report['accounts'] if x['account'] == 'huiyuan111')
        self.assertEqual(row['status'], 'mismatch')
        self.assertIn('balance', row['diffs'])
        self.assertIn('credit', row['diffs'])
        self.assertIn('is_paused', row['diffs'])
        self.assertIn('go_member_id_mapping', row['diffs'])
        self.assertFalse(report['summary']['passed'])

    def test_parent_chain_is_compared_by_parent_account_not_numeric_id(self):
        sim_rows, go_rows, logs = fixture()
        sim_rows[0]['MemberId'] = 900
        sim_rows[1]['ParentId'] = 900
        # Go 数字 ID 不变；只要父账号链一致仍然通过。
        report = recon.reconcile_accounts(sim_rows, go_rows, logs)
        self.assertTrue(report['summary']['passed'], report)
        go_rows[1]['parent_id'] = 0
        go_rows[1]['parent_level'] = 0
        report = recon.reconcile_accounts(sim_rows, go_rows, logs)
        row = next(x for x in report['accounts'] if x['account'] == 'huiyuan111')
        self.assertIn('parent_account', row['diffs'])
        self.assertIn('parent_level', row['diffs'])

    def test_alias_collision_across_different_logical_accounts_is_global_issue(self):
        sim_rows, go_rows, logs = fixture()
        sim_rows.append({'MemberId': 102, 'Account': 'other', 'CustomAccount': 'hyalias', 'ParentId': 100,
                         'ParentLevel': 2, 'MemberLevel': 11, 'MoneyType': 1, 'Amount': 0, 'Balance': 0})
        report = recon.reconcile_accounts(sim_rows, go_rows, logs)
        kinds = [x['kind'] for x in report['global_issues']]
        self.assertIn('account_name_collision', kinds)
        self.assertFalse(report['summary']['passed'])

    def test_ledger_requires_opening_and_exact_running_balance(self):
        sim_rows, go_rows, logs = fixture()
        broken = copy.deepcopy(logs)
        broken[3]['amount'] = '-60'
        broken[3]['balance_after'] = '149'
        report = recon.reconcile_accounts(sim_rows, go_rows, broken)
        self.assertEqual(report['ledger']['huiyuan111']['status'], 'mismatch')
        kinds = [x['kind'] for x in report['ledger']['huiyuan111']['issues']]
        self.assertIn('running_balance_break', kinds)
        self.assertIn('ledger_balance_mismatch', kinds)

        no_opening = [x for x in logs if not (x['member_id'] == 2 and x['change_type'] == 'account_opening')]
        report = recon.reconcile_accounts(sim_rows, go_rows, no_opening)
        kinds = [x['kind'] for x in report['ledger']['huiyuan111']['issues']]
        self.assertIn('missing_opening_ledger', kinds)

    def test_missing_accounts_are_reported_on_both_sides(self):
        sim_rows, go_rows, logs = fixture()
        sim_rows = sim_rows[:1]
        go_rows = go_rows + [{'member_id': 3, 'account': 'goonly', 'custom_account': '', 'parent_id': 1,
                              'parent_level': 2, 'member_level': 11, 'money_type': 1, 'credit': '0',
                              'balance': '0', 'total_hold_rate': '0', 'is_disabled': False,
                              'is_locked': False, 'is_paused': False}]
        sim_rows.append({'MemberId': 102, 'Account': 'simonly', 'CustomAccount': '', 'ParentId': 100,
                         'ParentLevel': 2, 'MemberLevel': 11, 'MoneyType': 1, 'Amount': 0, 'Balance': 0})
        report = recon.reconcile_accounts(sim_rows, go_rows, logs)
        statuses = {x['account']: x['status'] for x in report['accounts']}
        self.assertEqual(statuses['huiyuan111'], 'missing_in_sim')
        self.assertEqual(statuses['simonly'], 'missing_in_go')
        self.assertEqual(statuses['goonly'], 'missing_in_sim')
        self.assertFalse(report['summary']['passed'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
