#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""RIZ-1528：一次性 RSA 夹具统一入口。

覆盖密钥生成、依赖缺失点名、预导入失败、测试进程使用夹具密钥，
以及 harness 与入口清单是同一份。不读取、不生成仓库 shared/local_rsa_*。
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))

import sim_ephemeral_fixture as fixture  # noqa: E402


class RsaFixtureEntryTest(unittest.TestCase):
    def setUp(self):
        self.work = Path(tempfile.mkdtemp(prefix='rsa-entry-1528-'))
        self.addCleanup(shutil.rmtree, str(self.work), True)

    def test_keypair_matches_modulus_and_permissions(self):
        shared = self.work / 'shared'
        private, public, modulus = fixture.generate_keypair(shared)
        self.assertTrue(private.is_file() and public.is_file())
        self.assertEqual(os.stat(private).st_mode & 0o777, 0o600)
        self.assertRegex(modulus, r'^[0-9A-F]{512}$')
        self.assertEqual(public.read_text(encoding='utf-8').strip(), modulus)
        self.assertFalse((ROOT / 'shared' / 'local_rsa_private.pem').exists())
        self.assertFalse((ROOT / 'shared' / 'local_rsa_public.hex').exists())

    def test_missing_dependency_is_named(self):
        stub = self.work / 'tree'
        for rel in fixture.FIXTURE_DEPENDENCIES:
            if rel != 'daxin-member/mock':
                (stub / rel).mkdir(parents=True)
                (stub / rel / 'placeholder.txt').write_text('x', encoding='utf-8')
        (stub / 'docs/data/game-catalog.json').write_text(
            json.dumps({'families': {'1': {}}}), encoding='utf-8')
        target = self.work / 'fixture'
        target.mkdir()
        with self.assertRaises(RuntimeError) as caught:
            fixture.copy_dependencies(target, root=stub)
        self.assertIn('daxin-member/mock', str(caught.exception))

    def test_empty_dependency_is_named(self):
        stub = self.work / 'tree'
        for rel in fixture.FIXTURE_DEPENDENCIES:
            (stub / rel).mkdir(parents=True)
        (stub / 'docs/data/game-catalog.json').write_text(
            json.dumps({'families': {'1': {}}}), encoding='utf-8')
        target = self.work / 'fixture'
        target.mkdir()
        with self.assertRaises(RuntimeError) as caught:
            fixture.copy_dependencies(target, root=stub)
        message = str(caught.exception)
        self.assertIn('daxin-agent/mock (empty)', message)
        self.assertIn('daxin-member/mock (empty)', message)

    def test_missing_required_file_is_named(self):
        stub = self.work / 'tree'
        for rel in fixture.FIXTURE_DEPENDENCIES:
            (stub / rel).mkdir(parents=True)
            (stub / rel / 'placeholder.txt').write_text('x', encoding='utf-8')
        target = self.work / 'fixture'
        target.mkdir()
        with self.assertRaises(RuntimeError) as caught:
            fixture.copy_dependencies(target, root=stub)
        self.assertIn('docs/data/game-catalog.json', str(caught.exception))

    def test_variable_modulus_is_replaced_by_the_shared_entry(self):
        bundled = b'a' * 512
        one = b'b' * 512
        script = (b'function callSecret(info){\n const pk = "' + bundled
                  + b'";\n const key = new RSAKeyPair("010001", "", pk);\n}')
        body, counts = fixture.replace_rsa_modulus(script, one)
        self.assertEqual(counts, {'inline': 0, 'variable': 1})
        self.assertEqual(fixture.stale_rsa_moduli(body, one), [])
        self.assertIn(b'const pk = "' + one + b'"', body)

    def test_empty_webroot_fails_fast(self):
        empty = self.work / 'webroot'
        empty.mkdir()
        (empty / 'empty.js').write_text('var x = 1;\n', encoding='utf-8')
        with self.assertRaises(RuntimeError) as caught:
            fixture.replace_webroot_rsa(empty, 'A' * 512)
        self.assertIn('no RSA public key', str(caught.exception))

    def test_harness_uses_the_same_manifest(self):
        import local_sim_harness as harness
        self.assertEqual(tuple(harness.FIXTURE_DEPENDENCIES), tuple(fixture.FIXTURE_DEPENDENCIES))
        self.assertEqual(tuple(harness.FIXTURE_REQUIRED_FILES), tuple(fixture.FIXTURE_REQUIRED_FILES))
        self.assertIs(harness.LOGIN_ENTRY_SCRIPTS, fixture.LOGIN_ENTRY_SCRIPTS)
        body, counts = harness._replace_rsa_modulus(
            b'new RSAKeyPair("010001","",' + (b'c' * 512) + b')', b'd' * 512)
        self.assertEqual(counts['inline'], 1)
        self.assertIn(b'd' * 512, body)

    def test_sim_preimported_before_isolation_fails_fast(self):
        script = (
            'import sys\n'
            'sys.path.insert(0, %r)\n'
            'import sim\n'
            'sys.path.insert(0, %r)\n'
            'try:\n'
            '    import daxin_test_isolation\n'
            'except RuntimeError as exc:\n'
            '    assert "ephemeral RSA fixture not applied" in str(exc), exc\n'
            '    print("guarded")\n'
            'else:\n'
            '    raise SystemExit("guard did not fire")\n'
        ) % (str(ROOT / 'shared'), str(ROOT / 'tests'))
        proc = subprocess.run([sys.executable, '-c', script], capture_output=True, text=True,
                              cwd=str(ROOT), timeout=180)
        self.assertEqual(proc.returncode, 0, proc.stderr[-2000:])
        self.assertIn('guarded', proc.stdout)

    def test_test_isolation_sim_uses_fixture_key_and_leaves_repo_clean(self):
        script = (
            'import sys\n'
            'from pathlib import Path\n'
            'repo = Path(%r)\n'
            'sys.path.insert(0, %r)\n'
            'import daxin_test_isolation\n'
            'import sim\n'
            'from cryptography.hazmat.primitives import serialization\n'
            'from cryptography.hazmat.primitives.asymmetric import padding\n'
            'assert not (repo / "shared/local_rsa_private.pem").exists()\n'
            'assert not (repo / "shared/local_rsa_public.hex").exists()\n'
            'repo_secret = (repo / "shared/local_session_secret").read_bytes()\n'
            'fixture_secret = Path(sim.BASE, "local_session_secret").read_bytes()\n'
            'assert repo_secret == fixture_secret and repo_secret.strip()\n'
            'key = serialization.load_pem_private_key(open(sim.BASE + "/local_rsa_private.pem", "rb").read(), password=None)\n'
            'token = key.public_key().encrypt(b"probe,secret", padding.PKCS1v15()).hex()\n'
            'assert sim.decrypt_info(token) == "probe,secret"\n'
            'assert sim.BASE == daxin_test_isolation.FIXTURE_SHARED\n'
            'print("fixture-sim")\n'
        ) % (str(ROOT), str(ROOT / 'tests'))
        proc = subprocess.run([sys.executable, '-c', script], capture_output=True, text=True,
                              cwd=str(ROOT), timeout=180)
        self.assertEqual(proc.returncode, 0, proc.stderr[-2000:])
        self.assertIn('fixture-sim', proc.stdout)
        self.assertFalse((ROOT / 'shared' / 'local_rsa_private.pem').exists())


if __name__ == '__main__':
    unittest.main(verbosity=2)
