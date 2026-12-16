#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""RIZ-1491：ephemeral sim 夹具必须把每个登录入口脚本的打包公钥换成一次性公钥。

背景：H5 Areas/H5/Scripts/Secret/Secret.js 先把公钥赋给 const pk 再传入
RSAKeyPair，旧夹具只匹配 RSAKeyPair(...) 参数里的内联公钥，H5 替换 0 次；
PC 已替换使总数非零，旧检查不报错，H5 登录停在登录页。
"""
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))

import local_sim_harness as harness  # noqa: E402

BUNDLED = b'a' * 512
FIXTURE = b'b' * 512
OLD_INLINE_ONLY = re.compile(rb'(RSAKeyPair\([^)]*?)[0-9a-fA-F]{512}')

INLINE_JS = (b'function callSecret(info){var key = new RSAKeyPair("010001","",'
             + BUNDLED + b');return encryptedString(key,info);}')
VARIABLE_JS = (b'function callSecret(info){\n const pke = "010001";\n const pk = "'
               + BUNDLED + b'";\n setMaxDigits(1290);\n'
               b' const key = new RSAKeyPair(pke, "", pk);\n'
               b' return encryptedString(key, info);\n}')
UNSUPPORTED_JS = (b'function callSecret(info){var pk = ["' + BUNDLED + b'"][0];'
                  b'var key=new RSAKeyPair("010001","",pk);'
                  b'return encryptedString(key,info);}')
UNUSED_JS = b'var checksum = "' + BUNDLED + b'";\n'


class EphemeralRsaFixtureTest(unittest.TestCase):
    def test_inline_modulus_replaced(self):
        body, counts = harness._replace_rsa_modulus(INLINE_JS, FIXTURE)
        self.assertEqual(counts, {'inline': 1, 'variable': 0})
        self.assertIn(FIXTURE, body)
        self.assertEqual(harness._stale_rsa_moduli(body, FIXTURE), [])

    def test_variable_modulus_replaced(self):
        body, counts = harness._replace_rsa_modulus(VARIABLE_JS, FIXTURE)
        self.assertEqual(counts, {'inline': 0, 'variable': 1})
        self.assertEqual(harness._stale_rsa_moduli(body, FIXTURE), [])
        self.assertIn(b'const pk = "' + FIXTURE + b'"', body)

    def test_old_inline_only_rule_misses_variable_form(self):
        """负对照：旧规则在 H5 写法上匹配 0 次，PC 写法上匹配 1 次。"""
        body, count = OLD_INLINE_ONLY.subn(lambda m: m[1] + FIXTURE, VARIABLE_JS)
        self.assertEqual(count, 0)
        self.assertEqual(body, VARIABLE_JS)
        _, count_inline = OLD_INLINE_ONLY.subn(lambda m: m[1] + FIXTURE, INLINE_JS)
        self.assertEqual(count_inline, 1)

    def test_unknown_packing_fails_fast(self):
        body, counts = harness._replace_rsa_modulus(UNSUPPORTED_JS, FIXTURE)
        self.assertEqual(counts, {'inline': 0, 'variable': 0})
        with self.assertRaises(RuntimeError):
            harness._assert_fixture_modulus('synthetic', body, FIXTURE)

    def test_assignment_not_passed_to_rsakeypair_is_not_touched(self):
        body, counts = harness._replace_rsa_modulus(UNUSED_JS, FIXTURE)
        self.assertEqual(counts, {'inline': 0, 'variable': 0})
        with self.assertRaises(RuntimeError):
            harness._assert_fixture_modulus('synthetic', body, FIXTURE)

    def test_real_login_entry_scripts_are_all_replaced(self):
        for end, rels in harness.LOGIN_ENTRY_SCRIPTS.items():
            webroot = ROOT / harness.SERVER_DIRS[end] / 'webroot'
            for rel in rels:
                script = webroot / rel
                self.assertTrue(script.is_file(), '%s 登录入口脚本缺失：%s' % (end, rel))
            bundled = harness._bundled_key_entry_scripts(end)
            self.assertTrue(bundled, '%s 登录入口脚本未找到打包公钥，检查清单' % end)
            for rel in bundled:
                data = (webroot / rel).read_bytes()
                body, counts = harness._replace_rsa_modulus(data, FIXTURE)
                self.assertGreater(counts['inline'] + counts['variable'], 0,
                                   '%s 登录入口 %s 未被替换' % (end, rel))
                self.assertEqual(harness._stale_rsa_moduli(body, FIXTURE), [],
                                 '%s 登录入口 %s 残留打包公钥' % (end, rel))

    def test_h5_secret_js_uses_variable_form(self):
        secret = ROOT / 'daxin-member/webroot/Areas/H5/Scripts/Secret/Secret.js'
        body, counts = harness._replace_rsa_modulus(secret.read_bytes(), FIXTURE)
        self.assertEqual(counts['variable'], 1)
        self.assertEqual(harness._stale_rsa_moduli(body, FIXTURE), [])

    def test_member_fixture_replaces_h5_login_entry(self):
        work = Path(tempfile.mkdtemp(prefix='fixture-rsa-member-'))
        original_state = harness.STATE_FILE
        try:
            harness.STATE_FILE = str(work / 'state.json')
            (work / 'state.json').write_text('{}', encoding='utf-8')
            target = harness._copy_server_fixture('member')
            # 再次进入会整目录重抄端目录，替换必须重做（否则打包公钥被抄回来）。
            target = harness._copy_server_fixture('member')
            fixture_root = target.parent
            modulus = (fixture_root / 'shared/local_rsa_public.hex').read_bytes().strip()
            secret = target / 'webroot/Areas/H5/Scripts/Secret/Secret.js'
            self.assertEqual(harness._stale_rsa_moduli(secret.read_bytes(), modulus), [])
            self.assertIn(b'const pk = "' + modulus + b'"', secret.read_bytes())
            manifest = json.loads((fixture_root / 'rsa-fixture.json').read_text(encoding='utf-8'))
            replaced = manifest['ends']['member']['replaced']
            self.assertIn('Areas/H5/Scripts/Secret/Secret.js', replaced)
            self.assertEqual(replaced['Areas/H5/Scripts/Secret/Secret.js']['variable'], 1)
            self.assertIn('Scripts/app.js', replaced)
        finally:
            harness.STATE_FILE = original_state
            shutil.rmtree(str(work), ignore_errors=True)


if __name__ == '__main__':
    unittest.main(verbosity=2)
