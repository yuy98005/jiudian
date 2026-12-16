#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""管理端登录 RSA 公钥本地化回归（一次性夹具）。

干净导出没有 gitignore 的 `shared/local_rsa_*.pem`，因此不再假设仓库 webroot
与某个开发密钥一致；改为验证夹具把 webroot 测试副本换成一次性公钥，并保留
仓库 webroot 的 RSAKeyPair 形状不变。
"""
import re
import unittest
from pathlib import Path

import daxin_test_isolation

ROOT = Path(__file__).resolve().parents[1]
ADMIN_APPS = ['Scripts/app.js', 'g/Scripts/app.js']
CALL_SECRET = re.compile(r'function callSecret\([^)]*\)\{setMaxDigits\(1290\);var\s+\w+=new RSAKeyPair\("010001","","([0-9A-Fa-f]{512})"\)')


class AdminRsaLocalizedTest(unittest.TestCase):
    def test_admin_callsecret_uses_ephemeral_fixture_key(self):
        webroot = daxin_test_isolation.webroot_copy()
        modulus = daxin_test_isolation.RSA_MODULUS
        for rel in ADMIN_APPS:
            with self.subTest(file=rel):
                text = (webroot / rel).read_text(encoding='utf-8')
                mods = CALL_SECRET.findall(text)
                self.assertEqual(len(mods), 1)
                self.assertEqual(mods[0].upper(), modulus)

    def test_committed_webroot_keeps_a_wellformed_keypair(self):
        for rel in ADMIN_APPS:
            with self.subTest(file=rel):
                text = (ROOT / 'daxin-frontend' / 'webroot' / rel).read_text(encoding='utf-8')
                mods = CALL_SECRET.findall(text)
                self.assertEqual(len(mods), 1)

    def test_missing_webroot_fails_fast(self):
        with self.assertRaises(RuntimeError) as caught:
            daxin_test_isolation.sim_ephemeral_fixture.copy_webroot(
                daxin_test_isolation.FIXTURE_ROOT,
                source=Path(daxin_test_isolation.FIXTURE_ROOT) / 'missing-webroot')
        self.assertIn('webroot', str(caught.exception))


if __name__ == '__main__':
    unittest.main()
