#!/usr/bin/env python3
"""Replay the RIZ-1326 sim history checks without services or runtime config."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix='verify-sim-keno-') as directory:
        env = {
            'PATH': os.defpath,
            'TMPDIR': directory,
            'DAXIN_STATE_ISOLATION_DIR': directory,
            'DAXIN_ISOLATE_STATE': '1',
        }
        result = subprocess.run(
            [sys.executable, '-B', 'tests/test_riz1326_keno_settlement.py', '-v'],
            cwd=root, env=env,
        )
    raise SystemExit(result.returncode)
