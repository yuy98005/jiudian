#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""大信 tests/test_*.py 全量回归运行器（无 pytest 依赖）。

默认每个测试独立子进程执行，并清除外部 DAXIN_STATE_FILE/DAXIN_BETS_FILE，
迫使测试走默认隔离副本；--jobs 可用于并行回归以验证顺序/并发无关性。
"""
import argparse
import concurrent.futures
import glob
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTDIR = ROOT / '.precheck-logs' / 'full-regression'


def clean_env():
    env = dict(os.environ)
    for key in ('DAXIN_STATE_FILE', 'DAXIN_BETS_FILE', 'DAXIN_STATE_ISOLATED', 'DAXIN_STATE_ISOLATION_DIR'):
        env.pop(key, None)
    return env


def run_one(test, env, timeout):
    start = time.time()
    proc = subprocess.Popen(
        [sys.executable, str(test)],
        cwd=str(ROOT), env=env,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    try:
        out, err = proc.communicate(timeout=timeout)
        timed_out = False
    except subprocess.TimeoutExpired:
        proc.kill()
        out, err = proc.communicate()
        timed_out = True
    duration = time.time() - start
    return {
        'test': test.name,
        'path': str(test),
        'returncode': proc.returncode,
        'timed_out': timed_out,
        'passed': proc.returncode == 0 and not timed_out,
        'duration': round(duration, 3),
        'stdout': out.decode('utf-8', 'replace'),
        'stderr': err.decode('utf-8', 'replace'),
    }


def silent_unittest_files(tests):
    """unittest 文件没有入口时会以 0 秒/0 退出码“假通过”；运行前先拒绝。"""
    missing = []
    case_re = re.compile(r'^class\s+\w+\([^)]*(?:TestCase|IsolatedSimTestCase)[^)]*\):', re.M)
    for test in tests:
        source = test.read_text(encoding='utf-8')
        if case_re.search(source) and 'unittest.main' not in source and 'pytest.main' not in source:
            missing.append(test.name)
    return missing


def main():
    sys.path.insert(0, str(ROOT / 'tools'))
    from precheck_guard import require_guard
    require_guard()
    ap = argparse.ArgumentParser()
    ap.add_argument('--jobs', type=int, default=1, help='并行 worker 数；1 为串行')
    ap.add_argument('--timeout', type=int, default=180, help='单测试超时秒数')
    ap.add_argument('--keep-env', action='store_true', help='保留外部显式 DAXIN_*_FILE（默认清除以验证自动隔离）')
    ap.add_argument('--output', help='结果 JSON 路径')
    args = ap.parse_args()

    tests = [Path(x) for x in sorted(glob.glob(str(ROOT / 'tests' / 'test_*.py')))]
    if not tests:
        raise SystemExit('no tests found')
    missing_entrypoints = silent_unittest_files(tests)
    if missing_entrypoints:
        raise SystemExit('unittest files without unittest.main: ' + ', '.join(missing_entrypoints))
    env = dict(os.environ) if args.keep_env else clean_env()
    started = time.time()
    if args.jobs <= 1:
        rows = [run_one(t, env, args.timeout) for t in tests]
    else:
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as ex:
            rows = list(ex.map(lambda t: run_one(t, env, args.timeout), tests))
    duration = time.time() - started

    passed = sum(1 for x in rows if x['passed'])
    failed = [x for x in rows if not x['passed']]
    OUTDIR.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime('%Y%m%d-%H%M%S')
    out = Path(args.output) if args.output else OUTDIR / ('regression-%s-j%s.json' % (stamp, args.jobs))
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        'started': time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(started)),
        'jobs': args.jobs,
        'total': len(rows),
        'passed': passed,
        'failed': len(failed),
        'duration_seconds': round(duration, 3),
        'keep_env': bool(args.keep_env),
        'results': rows,
    }
    json.dump(payload, open(str(out), 'w'), ensure_ascii=False, indent=2)
    print('total=%d passed=%d failed=%d jobs=%d duration=%.2fs' % (len(rows), passed, len(failed), args.jobs, duration))
    for row in rows:
        print('%s %-52s %.2fs rc=%s' % ('PASS' if row['passed'] else 'FAIL', row['test'], row['duration'], row['returncode']))
        if not row['passed']:
            tail = (row['stderr'] or row['stdout'] or '').strip().splitlines()[-12:]
            for line in tail:
                print('  | ' + line)
    print('result=%s' % out)
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
