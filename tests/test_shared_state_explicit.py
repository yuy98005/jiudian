"""Release-directory runs must reuse the shared state files without isolation."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SHARED = Path(__file__).resolve().parents[1] / 'shared'


def probe(env):
    code = ('import sim_isolation, json;'
            'print(json.dumps(sim_isolation.default_state_paths()))')
    base = {k: v for k, v in os.environ.items() if not k.startswith('DAXIN_')}
    base.update(env)
    out = subprocess.run([sys.executable, '-c', code], cwd=SHARED, env=base,
                         capture_output=True, text=True)
    return out


class SharedStateExplicitTest(unittest.TestCase):
    def test_explicit_shared_paths_are_not_isolated(self):
        with tempfile.TemporaryDirectory() as temp:
            state, bets = os.path.join(temp, 's.json'), os.path.join(temp, 'b.json')
            out = probe({'DAXIN_SHARED_STATE_EXPLICIT': '1', 'DAXIN_STATE_FILE': state, 'DAXIN_BETS_FILE': bets})
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertEqual(eval(out.stdout.replace('false', 'False')), [state, bets, False])

    def test_requires_both_absolute_paths(self):
        out = probe({'DAXIN_SHARED_STATE_EXPLICIT': '1', 'DAXIN_STATE_FILE': '/tmp/x.json'})
        self.assertNotEqual(out.returncode, 0)
        self.assertIn('requires', out.stderr)
        out = probe({'DAXIN_SHARED_STATE_EXPLICIT': '1', 'DAXIN_STATE_FILE': 's.json', 'DAXIN_BETS_FILE': 'b.json'})
        self.assertNotEqual(out.returncode, 0)
        self.assertIn('absolute', out.stderr)

    def test_explicit_files_without_flag_stay_isolated(self):
        with tempfile.TemporaryDirectory() as temp:
            state, bets = os.path.join(temp, 's.json'), os.path.join(temp, 'b.json')
            out = probe({'DAXIN_STATE_FILE': state, 'DAXIN_BETS_FILE': bets})
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertTrue(out.stdout.strip().endswith('true]'), out.stdout)

    def test_isolation_flag_wins(self):
        with tempfile.TemporaryDirectory() as temp:
            out = probe({'DAXIN_SHARED_STATE_EXPLICIT': '1', 'DAXIN_ISOLATE_STATE': '1',
                         'DAXIN_STATE_FILE': os.path.join(temp, 's.json'),
                         'DAXIN_BETS_FILE': os.path.join(temp, 'b.json')})
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertTrue(out.stdout.strip().endswith('true]'), out.stdout)


if __name__ == '__main__':
    unittest.main()
