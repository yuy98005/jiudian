#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""真实取证器入口风控识别回归。"""
import importlib.util
import unittest
from pathlib import Path

ROOT = Path('/opt/workspaces/other-project')
spec = importlib.util.spec_from_file_location('real_evidence_capture', ROOT / 'tools' / 'real_evidence_capture.py')
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class CaptureRiskDetectionTest(unittest.TestCase):
    def test_detects_plain_ip_lock(self):
        got = mod.detect_entry_block('您的IP已被锁定(L:34.85.24.102)')
        self.assertEqual(got['type'], 'ip_locked')
        self.assertEqual(got['text'], '您的IP已被锁定(L:34.85.24.102)')

    def test_detects_html_ip_lock(self):
        got = mod.detect_entry_block('<html><body>您的IP已被锁定(L:34.85.24.102)</body></html>')
        self.assertEqual(got['type'], 'ip_locked')
        self.assertIn('34.85.24.102', got['text'])

    def test_normal_entry_is_not_blocked(self):
        self.assertIsNone(mod.detect_entry_block('<form><input name="SafeCode"></form>'))
        self.assertIsNone(mod.detect_entry_block(''))


if __name__ == '__main__':
    unittest.main()
