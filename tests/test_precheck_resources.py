"""RIZ-1505. Exercise the real Git comparison without a parent checkout."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import precheck_resources as resources
import sim_ephemeral_fixture as fixture


class ResourceTests(unittest.TestCase):
    def test_manifest_covers_projections_and_sim(self):
        fixture.verify_resources(ROOT)
        lock = json.loads((ROOT / 'tools/fixture-sha256.json').read_text())
        self.assertEqual(set(lock), set(fixture.SIM_RESOURCES) | {
            str(p.relative_to(ROOT)) for p in (ROOT / 'tests/references').rglob('*') if p.is_file()
        } | {resources.REFERENCES[0]})

    def test_offline_fixture_rejects_changed_catalog(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ('tools/fixture-sha256.json', *fixture.SIM_RESOURCES):
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / name, root / name)
            catalog = root / 'docs/data/game-catalog.json'
            catalog.write_bytes(catalog.read_bytes() + b' ')
            with self.assertRaisesRegex(RuntimeError, 'differs.*game-catalog.json'):
                fixture.verify_resources(root, fixture.SIM_RESOURCES)

    def test_frozen_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in dict.fromkeys(resources.SIM_PATHS + resources.REFERENCES):
                src, dst = ROOT / name, root / name
                if src.is_dir():
                    shutil.copytree(src, dst)
                else:
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(src, dst)

            def git(*args):
                return subprocess.check_output(['git', '-C', tmp, *args]).decode().strip()

            git('init', '-q', '--object-format=sha1')
            git('add', '-f', '.')
            tree = git('write-tree')
            commit = git('-c', 'user.name=fixture', '-c', 'user.email=fixture@example.invalid',
                         'commit-tree', tree, '-m', 'test')
            check = resources.verify_export
            receipt = check(root, commit, tree, repo=root)
            name = 'daxin-frontend/webroot/Htmls/net-test.html'
            self.assertEqual(receipt['blobs'][name], git('rev-parse', tree + ':' + name))
            with self.assertRaisesRegex(ValueError, 'does not match tree'):
                check(root, commit, '0' * 40, repo=root)
            path = root / name
            path.write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError, 'differs.*net-test.html'):
                check(root, commit, tree, repo=root)
            path.unlink()
            with self.assertRaisesRegex(ValueError, 'missing.*net-test.html'):
                check(root, commit, tree, repo=root)
            path.symlink_to(ROOT / name)
            with self.assertRaisesRegex(ValueError, 'redirected.*net-test.html'):
                check(root, commit, tree, repo=root)


if __name__ == "__main__":
    unittest.main()
