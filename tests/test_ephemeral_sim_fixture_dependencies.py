#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""INFRA2：ephemeral sim 夹具必须复制 shared/sim.py 的跨目录读取依赖。

背景：RIZ-1489 预检中夹具只复制 shared 与被启动端目录，缺 docs/data 时
server.py 的 mock_api 吞掉异常回落静态 mock，静态 JSON 被当成引擎响应。
"""
import ast
import hashlib
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HARNESS = ROOT / 'tools' / 'local_sim_harness.py'
SHARED = ROOT / 'shared'

JOIN_BASE = re.compile(r"join\(\s*BASE\s*,\s*'\.\.'\s*,\s*'([^']+)'")
JOIN_DIRNAME = re.compile(r"join\(\s*os\.path\.dirname\(BASE\)\s*,\s*'([^']+)'")


def harness_constants():
    tree = ast.parse(HARNESS.read_text(encoding='utf-8'))
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            try:
                out[node.targets[0].id] = ast.literal_eval(node.value)
            except ValueError:
                continue
    return out


def cross_dir_reads():
    names = set()
    for path in sorted(SHARED.glob('*.py')):
        text = path.read_text(encoding='utf-8')
        names.update(JOIN_BASE.findall(text))
        names.update(JOIN_DIRNAME.findall(text))
    return names


class EphemeralFixtureDependencyTest(unittest.TestCase):
    def test_every_cross_dir_read_is_copied(self):
        deps = harness_constants()['FIXTURE_DEPENDENCIES']
        reads = cross_dir_reads()
        self.assertTrue(reads, 'shared/*.py 未解析到跨目录读取，检查扫描规则')
        for name in sorted(reads):
            self.assertTrue(
                any(dep == name or dep.startswith(name + '/') for dep in deps),
                'shared/*.py 读取 %s/，夹具依赖清单未覆盖' % name)

    def test_catalog_is_a_required_file(self):
        consts = harness_constants()
        self.assertIn('docs/data', consts['FIXTURE_DEPENDENCIES'])
        self.assertIn('docs/data/game-catalog.json', consts['FIXTURE_REQUIRED_FILES'])

    def test_real_tree_fixture_carries_catalog(self):
        sys.path.insert(0, str(ROOT / 'tools'))
        import local_sim_harness as harness

        work = Path(tempfile.mkdtemp(prefix='fixture-deps-'))
        try:
            fixture = work / 'fixture'
            fixture.mkdir()
            harness._copy_fixture_dependencies(fixture)
            source = ROOT / 'docs/data/game-catalog.json'
            copied = fixture / 'docs/data/game-catalog.json'
            self.assertTrue(copied.is_file())
            self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(),
                             hashlib.sha256(copied.read_bytes()).hexdigest())
            self.assertTrue((fixture / 'daxin-agent/mock').is_dir())
            self.assertTrue((fixture / 'daxin-member/mock').is_dir())
        finally:
            shutil.rmtree(str(work), ignore_errors=True)

    def test_missing_source_dependency_raises(self):
        sys.path.insert(0, str(ROOT / 'tools'))
        import local_sim_harness as harness

        work = Path(tempfile.mkdtemp(prefix='fixture-deps-missing-'))
        original = harness.ROOT
        try:
            stub = work / 'tree'
            for rel in harness.FIXTURE_DEPENDENCIES:
                (stub / rel).mkdir(parents=True)
            fixture = work / 'fixture'
            fixture.mkdir()
            harness.ROOT = stub
            with self.assertRaises(RuntimeError):
                harness._copy_fixture_dependencies(fixture)
        finally:
            harness.ROOT = original
            shutil.rmtree(str(work), ignore_errors=True)

    def test_tampered_fixture_catalog_raises(self):
        sys.path.insert(0, str(ROOT / 'tools'))
        import local_sim_harness as harness

        work = Path(tempfile.mkdtemp(prefix='fixture-deps-tamper-'))
        try:
            fixture = work / 'fixture'
            fixture.mkdir()
            harness._copy_fixture_dependencies(fixture)
            (fixture / 'docs/data/game-catalog.json').write_text('{"families": {}}\n', encoding='utf-8')
            with self.assertRaises(RuntimeError):
                harness._copy_fixture_dependencies(fixture)
        finally:
            shutil.rmtree(str(work), ignore_errors=True)

    def test_two_ends_share_one_complete_fixture(self):
        """先建依赖再建端目录时，第二个端不能被半成品目录骗过。"""
        sys.path.insert(0, str(ROOT / 'tools'))
        import local_sim_harness as harness

        work = Path(tempfile.mkdtemp(prefix='fixture-two-ends-'))
        original_state = harness.STATE_FILE
        try:
            harness.STATE_FILE = str(work / 'state.json')
            (work / 'state.json').write_text('{}', encoding='utf-8')
            admin = harness._copy_server_fixture('admin')
            agent = harness._copy_server_fixture('agent')
            self.assertTrue((admin / 'server.py').is_file())
            self.assertTrue((agent / 'server.py').is_file())
            self.assertTrue((work / 'ephemeral-sim-fixture/docs/data/game-catalog.json').is_file())
            self.assertTrue((work / 'ephemeral-sim-fixture/daxin-agent/mock').is_dir())
        finally:
            harness.STATE_FILE = original_state
            shutil.rmtree(str(work), ignore_errors=True)


if __name__ == '__main__':
    unittest.main(verbosity=2)
