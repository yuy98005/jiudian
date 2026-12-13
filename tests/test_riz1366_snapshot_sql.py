# -*- coding: utf-8 -*-
"""Offline tests for the RIZ-1366 audit-SQL synthetic cross-check."""
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    'verify_riz1366_snapshot_sql',
    ROOT / 'tools' / 'verify_riz1366_snapshot_sql.py',
)
verifier = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(verifier)


class TestRiz1366SnapshotSql(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.paths, cls.texts = verifier.load_sources(ROOT)
        cls.fixture = verifier.synthetic_fixture()
        cls.sqlite_rows = {row['member_key']: row for row in verifier.sqlite_classifier(cls.fixture)}

    def test_static_checks_cover_native_audit_and_ledger_sources(self):
        checks = verifier.static_checks(self.paths, self.texts)
        self.assertEqual([check['id'] for check in checks if check['status'] == 'fail'], [])
        ids = {check['id'] for check in checks}
        self.assertIn('audit_case_precedence_matches_expected', ids)
        self.assertIn('ledger_returns_current_account_money_fields', ids)
        self.assertEqual(verifier.audit_case_order(self.texts['audit_sql']), verifier.EXPECTED_CASE_ORDER)

    def test_sqlite_rows_distinguish_required_categories(self):
        expected = {
            'S01_MATCHED': 'matched',
            'S02_EXPLAINED': 'explained_by_logs',
            'S03_NEW_SEED': 'missing_group_1',
            'S04_NEW_MIGRATION': 'missing_group_1',
            'S05_ZERO_CREDIT': 'matched',
            'S06_RESET_DAY_ONLY': 'matched',
            'S07_UNEXPLAINED_DOWN': 'unexplained',
            'S08_UNEXPLAINED_UP': 'unexplained',
            'S09_AMBIGUOUS_TS': 'ambiguous_timestamp',
            'S10_MULTIPLE_GROUPS': 'multiple_groups',
            'S11_MODIFIED_SNAPSHOT': 'modified_snapshot',
            'S12_RESET_LOG_EXPLAINED': 'explained_by_logs',
            'S13_BEFORE_LOG_UNEXPLAINED': 'unexplained',
            'S14_NULL_RESET_DISTINCT': 'matched',
        }
        self.assertEqual({key: row['result'] for key, row in self.sqlite_rows.items()}, expected)
        self.assertTrue(self.sqlite_rows['S05_ZERO_CREDIT']['zero_credit'])
        self.assertEqual(self.sqlite_rows['S02_EXPLAINED']['log_delta_after_opening'], -26)
        self.assertEqual(self.sqlite_rows['S12_RESET_LOG_EXPLAINED']['log_delta_after_opening'], 20)
        self.assertTrue(self.sqlite_rows['S09_AMBIGUOUS_TS']['same_time'])

    def test_strict_after_boundary_and_null_reset_distinct(self):
        before = self.sqlite_rows['S13_BEFORE_LOG_UNEXPLAINED']
        self.assertEqual(before['result'], 'unexplained')
        self.assertEqual(before['log_delta_after_opening'], 0)
        self.assertFalse(before['same_time'])
        null_reset = self.sqlite_rows['S14_NULL_RESET_DISTINCT']
        self.assertEqual(null_reset['result'], 'matched')
        self.assertTrue(null_reset['reset_diff'])

    def test_independent_python_and_sqlite_classifiers_match(self):
        python_rows = verifier.python_classifier(self.fixture)
        sqlite_rows = verifier.sqlite_classifier(self.fixture)
        self.assertEqual(verifier.comparable(python_rows), verifier.comparable(sqlite_rows))

    def test_count_matrix_matches_row_level_rows_without_identities(self):
        rows = verifier.sqlite_classifier(self.fixture)
        matrix = verifier.sqlite_aggregate(self.fixture)
        self.assertEqual(matrix, verifier.aggregate_from_rows(rows))
        self.assertEqual(sum(row['accounts'] for row in matrix), len(rows))
        for row in matrix:
            self.assertEqual(set(row), {'member_level', 'money_type', 'result', 'accounts',
                                        'zero_credit', 'credit_diffs', 'balance_diffs', 'reset_diffs'})

    def test_payload_is_deterministic_and_passes(self):
        first = verifier.build_verification(ROOT)
        second = verifier.build_verification(ROOT)
        self.assertEqual(first, second)
        self.assertEqual(first['overall']['status'], 'pass')
        self.assertTrue(first['repeat']['consistent'])
        self.assertEqual(len(first['repeat']['sha256']), 64)


if __name__ == '__main__':
    unittest.main()
