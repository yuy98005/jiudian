import contextlib
import copy
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    'group_migration', ROOT / 'tools/migrate_operator_groups.py')
migration = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(migration)


def snapshot():
    return {
        'company_operator_groups': [
            {'GroupId': 91001, 'GroupName': 'same'},
            {'GroupId': '91017', 'GroupName': "O'Brien"},
        ],
        'operator_groups': [{'GroupId': 91001, 'GroupName': 'same'}],
    }


class OperatorGroupMigrationTest(unittest.TestCase):
    def test_preserves_codes_not_names_or_row_order(self):
        source = snapshot()
        before = copy.deepcopy(source)
        rows = migration.source_rows(source, ['admin', 'agent'])
        self.assertEqual(rows, [
            ('admin', 91001, 'same'), ('admin', 91017, "O'Brien"),
            ('agent', 91001, 'same'),
        ])
        self.assertEqual(source, before)

    def test_duplicate_codes_rejected_even_when_names_differ(self):
        source = snapshot()
        source['operator_groups'].append({'GroupId': 91001, 'GroupName': 'other'})
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            migration.source_rows(source, ['agent'])

    def test_invalid_codes_do_not_coerce_or_generate(self):
        for code in (None, 0, -1, True, 1.5, '1.5', ' 12', '01', 2**63, [], {}):
            with self.subTest(code=code):
                with self.assertRaises(ValueError):
                    migration.source_rows(
                        {'operator_groups': [{'GroupId': code, 'GroupName': 'qa'}]},
                        ['agent'])

    def test_missing_empty_and_malformed_catalogs_fail_closed(self):
        for source in ({}, {'operator_groups': []}, {'operator_groups': {}},
                       {'operator_groups': [None]}, [], None):
            with self.subTest(source=source):
                with self.assertRaises(ValueError):
                    migration.source_rows(source, ['agent'])

    def test_names_are_not_inferred_or_stringified(self):
        for name in (None, 1, True, 'a' * 65, 'qa\x00private'):
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    migration.source_rows(
                        {'operator_groups': [{'GroupId': 1, 'GroupName': name}]},
                        ['agent'])

    def test_selected_end_does_not_load_other_catalog(self):
        source = snapshot()
        source['company_operator_groups'] = 'not a catalog'
        self.assertEqual(migration.source_rows(source, ['agent']),
                         [('agent', 91001, 'same')])

    def test_unknown_or_duplicate_end_rejected(self):
        for ends in ([], ['company'], ['admin', 'admin']):
            with self.subTest(ends=ends):
                with self.assertRaises(ValueError):
                    migration.source_rows(snapshot(), ends)

    def call(self, args):
        output = io.StringIO()
        with patch.object(migration, 'execute') as execute:
            with patch.object(sys, 'argv', ['migrate_operator_groups.py', *args]):
                with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
                    try:
                        code = migration.main()
                    except SystemExit as exc:
                        code = exc.code
        return code, output.getvalue(), execute

    def test_dry_run_never_connects_or_leaks_payload(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'snapshot.json'
            source = snapshot()
            source['operator_groups'][0]['Password'] = 'do-not-log'
            path.write_text(json.dumps(source))
            before = path.read_bytes()
            code, output, execute = self.call(['--state', str(path), '--end', 'agent'])
            self.assertEqual(code, 0, output)
            execute.assert_not_called()
            for value in ('do-not-log', 'same', '91001'):
                self.assertNotIn(value, output)
            self.assertEqual(path.read_bytes(), before)

    def test_apply_requires_rehearsal_database_and_explicit_private_socket(self):
        for args in (
            ['--apply', '--db', 'daxin'],
            ['--apply', '--db', 'daxin_dev'],
            ['--apply', '--db', 'daxin_rehearsal_qa'],
            ['--apply', '--db', 'daxin_rehearsal_qa', '--socket-dir', '/var/run/postgresql'],
        ):
            with self.subTest(args=args):
                code, _, execute = self.call(
                    ['--state', 'not-read.json', '--end', 'admin', *args])
                self.assertEqual(code, 2)
                execute.assert_not_called()


if __name__ == '__main__':
    unittest.main()
