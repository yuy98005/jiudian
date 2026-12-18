# -*- coding: utf-8 -*-
"""分离 worktree 全量回归的路径纪律。"""
import os
import re
import unittest
from pathlib import Path

import capture_reference

ROOT = Path(__file__).resolve().parents[1]


class WorktreePathResolutionTest(unittest.TestCase):
    def test_source_root_is_current_worktree(self):
        self.assertEqual(ROOT, capture_reference.ROOT)
        self.assertEqual(Path(__file__).resolve().parent, ROOT / 'tests')

    def test_tests_do_not_hardcode_main_repository_source_root(self):
        pattern = re.compile(r'/opt/workspaces/other-project(?:/|[\'"])')
        offenders = []
        for test in sorted((ROOT / 'tests').glob('test_*.py')):
            text = test.read_text(encoding='utf-8')
            if pattern.search(text):
                offenders.append(test.name)
        self.assertEqual(offenders, [])

    def test_capture_reference_stays_in_export(self):
        self.assertTrue(capture_reference.MAIN_EVIDENCE.is_absolute())
        self.assertEqual(capture_reference.evidence_path('member-pc', 'maps', 'pc-game2001-gmap.json').name,
                         'pc-game2001-gmap.json')
        self.assertTrue(capture_reference.reference_path('member-pc').is_relative_to(ROOT))
        with self.assertRaises(FileNotFoundError):
            capture_reference.reference_path('..', 'capture_reference.py')


if __name__ == '__main__':
    unittest.main(verbosity=2)
