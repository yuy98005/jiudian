#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""管理端登录 RSA 公钥本地化回归。"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCAL_RSA = (ROOT / 'shared' / 'local_rsa_public.hex').read_text().strip()
ADMIN_APPS = [
    ROOT / 'daxin-frontend' / 'webroot' / 'Scripts' / 'app.js',
    ROOT / 'daxin-frontend' / 'webroot' / 'g' / 'Scripts' / 'app.js',
]


class AdminRsaLocalizedTest(unittest.TestCase):
    def test_admin_callsecret_uses_local_sim_public_key(self):
        for fp in ADMIN_APPS:
            with self.subTest(file=fp):
                text = fp.read_text(encoding='utf-8')
                mods = re.findall(r'function callSecret\([^)]*\)\{setMaxDigits\(1290\);var\s+\w+=new RSAKeyPair\("010001","","([0-9A-F]{512})"\)', text)
                self.assertEqual(len(mods), 1)
                self.assertEqual(mods[0], LOCAL_RSA)


if __name__ == '__main__':
    unittest.main()
