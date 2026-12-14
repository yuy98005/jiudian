#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import copy
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tools'))
import migrate_sim_to_go as mig


def rows():
    return [
        {'MemberId': 100, 'Account': 'rootagent', 'CustomAccount': 'rootalias', 'ParentId': 0, 'ParentLevel': 1,
         'MemberLevel': 2, 'MoneyType': 1, 'Amount': 500, 'Balance': '300', 'TotalHoldRate': 90},
        {'MemberId': 101, 'Account': 'member1', 'CustomAccount': 'memberalias', 'ParentId': 100, 'ParentLevel': 2,
         'MemberLevel': 11, 'MoneyType': 1, 'Amount': 200, 'Balance': '150', 'TotalHoldRate': 0},
    ]


class MigrateSimToGoTest(unittest.TestCase):
    def test_source_validation_rejects_duplicate_missing_parent_cycle_and_bad_money(self):
        bad = rows() + [copy.deepcopy(rows()[1])]
        bad[1]['ParentId'] = 999
        bad[2]['MemberId'] = 101
        errors = mig.validate_sim_rows(bad)
        self.assertTrue(any('parent 999 is missing' in x for x in errors), errors)
        self.assertTrue(any('duplicate sim member_id 101' in x for x in errors), errors)

        cyclic = rows()
        cyclic[0]['ParentId'] = 101
        cyclic[1]['ParentId'] = 100
        errors = mig.validate_sim_rows(cyclic)
        self.assertTrue(any('parent cycle' in x for x in errors), errors)

        bad_money = rows()
        bad_money[0]['Balance'] = 'nan'
        errors = mig.validate_sim_rows(bad_money)
        self.assertTrue(any('non-finite balance' in x for x in errors), errors)

    def test_sql_uses_mapped_go_ids_for_parentage_and_opening_logs(self):
        script = mig.build_migration_sql(rows(), [])
        self.assertIn('CREATE TEMP TABLE sim_account_map', script)
        self.assertIn('parent_id=(SELECT go_member_id FROM sim_account_map WHERE sim_member_id=100)', script)
        self.assertNotIn('parent_id=100', script)
        self.assertEqual(script.count("change_type='migration_opening'"), 2)
        self.assertIn('sim-migration-101', script)

    def test_existing_account_maps_by_account_not_numeric_member_id(self):
        existing = [{'member_id': 77, 'account': 'ROOTAGENT'}]
        script = mig.build_migration_sql(rows(), existing)
        self.assertIn('VALUES (100,77', script)
        self.assertIn('WITH ins AS', script, 'missing member still needs an insert')

    def test_preflight_refuses_unmarked_existing_account_and_live_ledger(self):
        sim_rows = rows()
        go_rows = [{'member_id': 77, 'account': 'rootagent', 'custom_account': '', 'migrated_from': '',
                    'balance': '0', 'credit': '0'}]
        errors = mig.preflight_target(sim_rows, go_rows, [], overwrite_existing=False)
        self.assertTrue(any('without migration marker' in x for x in errors), errors)

        go_rows[0]['migrated_from'] = mig.MIGRATION_TAG
        logs = [{'member_id': 77, 'change_type': 'bet', 'amount': '-1', 'balance_after': '-1'}]
        errors = mig.preflight_target(sim_rows, go_rows, logs, overwrite_existing=False)
        self.assertTrue(any('operational balance_logs' in x for x in errors), errors)

    def test_preflight_rejects_alias_collision_across_logical_accounts(self):
        sim_rows = rows()
        go_rows = [
            {'member_id': 77, 'account': 'rootagent', 'custom_account': '', 'migrated_from': mig.MIGRATION_TAG,
             'balance': '0', 'credit': '0'},
            {'member_id': 78, 'account': 'memberalias', 'custom_account': '', 'migrated_from': '',
             'balance': '0', 'credit': '0'},
        ]
        errors = mig.preflight_target(sim_rows, go_rows, [], overwrite_existing=True)
        self.assertTrue(any('account_name_collision' in x for x in errors), errors)



    def test_sql_migrates_hold_line_parent_hold_limit_and_water_with_mapped_ids(self):
        data = rows()
        data[0]['HoldSetting'] = [{'GameId': 2001, 'HoldRate': '20', 'InterceptHoldRate': '0'}]
        data[1]['LimitWaterSettings'] = {'2001': {'GameId': 2001, 'LimitWaterSetting': [{
            'MarketTypeId': 21002, 'OneBetMin': '5', 'OneBetMax': '100', 'OneItemMax': '150',
            'WaterSetting': [{'HandicapId': 3, 'WaterRate': '1.5'}],
        }]}}
        script = mig.build_migration_sql(data, [])
        self.assertIn('INSERT INTO account_hold_line', script)
        self.assertIn('INSERT INTO account_parent_hold', script)
        self.assertIn('parent_hold_rate,intercept_hold_rate', script)
        self.assertIn('INSERT INTO account_bet_limit', script)
        self.assertIn('INSERT INTO account_water', script)
        self.assertIn('WHERE sim_member_id=101', script)
        self.assertIn('1.5', script)

    def test_source_validation_rejects_invalid_hold_and_water_values(self):
        data = rows()
        data[0]['HoldSetting'] = [{'GameId': 2001, 'HoldRate': 'nan'}]
        data[1]['LimitWaterSettings'] = {'2001': {'GameId': 2001, 'LimitWaterSetting': [{
            'MarketTypeId': 21002, 'WaterSetting': [{'HandicapId': 10, 'WaterRate': '1.5'}],
        }]}}
        errors = mig.validate_sim_rows(data)
        self.assertTrue(any('non-finite HoldRate' in x for x in errors), errors)
        self.assertTrue(any('invalid water handicap' in x for x in errors), errors)


if __name__ == '__main__':
    unittest.main(verbosity=2)
