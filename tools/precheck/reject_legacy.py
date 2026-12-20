"""Check legacy calls on a disposable copy, without running anything on the host."""
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, '/')
import guard

guard.require_guard()
root = Path('/tmp/bare')
shutil.copytree('/work', root, ignore=shutil.ignore_patterns('capture', '.precheck-logs'))
old = 'official go full build rebuild basequote quote'.split()
calls = [
    (['python3', 'tools/run_test_gate.py', '--lanes', 'sim'], 'require --precheck-chain'),
    (['bash', 'tools/verify_draw_recovery_1312.sh', 'isolated-go-tests', 'HEAD'], 'wrong precheck lane'),
    (['python3', 'tools/verify_agent_report_go_empty_return_1336.py'], 'wrong precheck lane'),
    (['bash', 'tools/precheck/next.sh', *old], 'invalid choice'),
    (['python3', 'tools/verify_owner_integration.py', '--root', str(root), 'a' * 40, 'b' * 40],
     'invalid choice'),
    (['python3', 'tools/verify_owner_integration.py', '--manifest', 'fake', 'a' * 40],
     'invalid choice'),
    (['python3', 'tools/run_full_regression.py'], 'use tools/precheck_guard.py'),
    (['python3', 'tests/test_build_idempotent.py'], 'use tools/precheck_guard.py'),
    (['python3', 'tools/precheck_steps.py', 'rebuild'], 'use tools/precheck_guard.py'),
]
for script in ['tools/build_h5_assets.py', 'tools/build_agent_function_matrix.py',
               'tools/build_nine_game_coverage_matrix.py',
               *(f'daxin-{role}/build_pages.py' for role in ('agent', 'frontend', 'member'))]:
    calls.append((['python3', script], 'use tools/precheck_guard.py'))
for cmd, reason in calls:
    result = subprocess.run(cmd, cwd=root, timeout=15, capture_output=True, text=True)
    guard.require(result.returncode and reason in result.stderr, f'unexpected legacy result {cmd}')
    print('rejected', cmd, result.returncode, reason, flush=True)
guard.require(not (root / 'fake').exists() and not (root / '.precheck-logs').exists(),
              'unexpected bare results')
