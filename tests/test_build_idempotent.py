#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_pages.py 幂等性测试：重建输出必须与当前 _pages 字节一致。"""
import hashlib
import importlib.util
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def load_module(name, fp):
    spec = importlib.util.spec_from_file_location(name, fp)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class BuildIdempotentTest(unittest.TestCase):
    def capture_build(self, subdir):
        sys.path.insert(0, str(ROOT / 'tools'))
        from precheck_guard import require_guard
        require_guard()
        base = ROOT / subdir
        bp = load_module('bp_' + subdir.replace('-', '_'), base / 'build_pages.py')
        writes = []
        orig_write_text = pathlib.Path.write_text

        def capture(self, data, encoding=None, errors=None, newline=None):
            writes.append((self, data, encoding or 'utf-8'))
            return len(data)

        pathlib.Path.write_text = capture
        try:
            bp.main()
        finally:
            pathlib.Path.write_text = orig_write_text
        return writes

    def assert_idempotent(self, subdir):
        diffs = []
        for fp, data, encoding in self.capture_build(subdir):
            current = fp.read_bytes() if fp.exists() else b''
            rebuilt = data.encode(encoding)
            if current != rebuilt:
                diffs.append('%s current=%s rebuilt=%s' % (
                    fp.name,
                    hashlib.sha256(current).hexdigest()[:10],
                    hashlib.sha256(rebuilt).hexdigest()[:10],
                ))
        self.assertEqual(diffs, [])

    def test_frontend_build_is_byte_idempotent(self):
        self.assert_idempotent('daxin-frontend')

    def test_agent_build_is_byte_idempotent(self):
        self.assert_idempotent('daxin-agent')

    def test_member_build_is_byte_idempotent(self):
        self.assert_idempotent('daxin-member')

    def test_member_history_assets_are_valid_png(self):
        import struct
        base = ROOT / 'daxin-member' / 'webroot' / 'Images' / 'Default'
        for name in ('history.png', 'history-on.png'):
            data = (base / name).read_bytes()
            self.assertTrue(data.startswith(b'\x89PNG\r\n\x1a\n'))
            width, height = struct.unpack('>II', data[16:24])
            self.assertEqual((width, height), (49, 21))


if __name__ == '__main__':
    unittest.main(verbosity=2)
