#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""INFRA1 并发压力验证。

同时运行 8 个会写 state/bets 的测试、5 个测试入口路径探针、5 个独立
server/harness 写探针；断言全部通过、隔离路径互不相同且不是共享文件、
shared/state.json 与 shared/bets.json 字节级不被污染。
"""
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path('/opt/workspaces/other-project')
OUTDIR = ROOT / 'capture-evidence' / 'local-verification' / 'state-isolation-concurrency'
OUTDIR.mkdir(parents=True, exist_ok=True)
RESULT = OUTDIR / 'result.json'

WRITE_TESTS = [
    'test_state_isolation.py',
    'test_settlement_history.py',
    'test_dobet_write_flow.py',
    'test_f2_finance_chain.py',
    'test_agent_stat_reconciliation.py',
    'test_monitor_linkage.py',
    'test_waybet_write_flow.py',
    'test_member11_chain.py',
]


def sha256(fp):
    with open(str(fp), 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def env_without_injection():
    env = dict(os.environ)
    for key in ('DAXIN_STATE_FILE', 'DAXIN_BETS_FILE', 'DAXIN_STATE_ISOLATED', 'DAXIN_STATE_ISOLATION_DIR'):
        env.pop(key, None)
    return env


def collect_proc(proc, timeout):
    try:
        out, err = proc.communicate(timeout=timeout)
        timed_out = False
    except subprocess.TimeoutExpired:
        proc.kill()
        out, err = proc.communicate()
        timed_out = True
    return out.decode('utf-8', 'replace'), err.decode('utf-8', 'replace'), timed_out


def parse_json_probe(out, err, rc):
    row = {'returncode': rc, 'stderr': err[-800:]}
    try:
        row.update(json.loads(out.strip().splitlines()[-1]))
    except Exception:
        row['parse_error'] = out[-500:]
    return row


def main():
    env = env_without_injection()
    shared_state = ROOT / 'shared' / 'state.json'
    shared_bets = ROOT / 'shared' / 'bets.json'
    before = {'state_sha256': sha256(shared_state), 'bets_sha256': sha256(shared_bets)}
    started = time.time()

    test_jobs = []
    for name in WRITE_TESTS:
        test_jobs.append((name, subprocess.Popen(
            [sys.executable, str(ROOT / 'tests' / name)], cwd=str(ROOT), env=env,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )))
    test_rows = []
    for name, proc in test_jobs:
        one_start = time.time()
        out, err, timed_out = collect_proc(proc, 180)
        test_rows.append({
            'test': name,
            'returncode': proc.returncode,
            'timed_out': timed_out,
            'passed': proc.returncode == 0 and not timed_out,
            'duration': round(time.time() - one_start, 3),
            'stderr_tail': '\n'.join(err.splitlines()[-12:]),
            'stdout_tail': '\n'.join(out.splitlines()[-12:]),
        })

    probe_code = """
import json,sys
sys.path.insert(0, '/opt/workspaces/other-project/tests')
sys.path.insert(0, '/opt/workspaces/other-project/shared')
import daxin_test_isolation
import sim
print(json.dumps({'state': sim.STATE_FILE, 'bets': sim.BETS_FILE, 'isolated': sim.STATE_ISOLATED}, ensure_ascii=False))
"""
    probe_jobs = [subprocess.Popen([sys.executable, '-c', probe_code], cwd=str(ROOT), env=env,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE) for _ in range(5)]
    probe_rows = []
    for proc in probe_jobs:
        out, err, _ = collect_proc(proc, 30)
        probe_rows.append(parse_json_probe(out, err, proc.returncode))

    server_probe_code = """
import json,sys,urllib.request
sys.path.insert(0, '/opt/workspaces/other-project/tools')
import local_sim_harness as h
url = h.base_url('agent')
req = urllib.request.Request(url + '/Period/FastClose', data=b'', method='POST')
with urllib.request.urlopen(req, timeout=5) as r:
    payload = json.loads(r.read().decode('utf-8'))
print(json.dumps({'url': url, 'state': h.STATE_FILE, 'bets': h.BETS_FILE, 'write_status': payload.get('Status')}, ensure_ascii=False))
"""
    server_probe_jobs = [subprocess.Popen([sys.executable, '-c', server_probe_code], cwd=str(ROOT), env=env,
                                          stdout=subprocess.PIPE, stderr=subprocess.PIPE) for _ in range(5)]
    server_probe_rows = []
    for proc in server_probe_jobs:
        out, err, _ = collect_proc(proc, 45)
        server_probe_rows.append(parse_json_probe(out, err, proc.returncode))

    after = {'state_sha256': sha256(shared_state), 'bets_sha256': sha256(shared_bets)}
    state_paths = [x.get('state') for x in probe_rows]
    bets_paths = [x.get('bets') for x in probe_rows]
    checks = {
        'all_write_tests_passed': all(x['passed'] for x in test_rows),
        'write_test_count_at_least_5': len(test_rows) >= 5,
        'probes_passed': all(x.get('returncode') == 0 and x.get('isolated') for x in probe_rows),
        'probe_state_paths_unique': len(set(state_paths)) == len(probe_rows),
        'probe_bets_paths_unique': len(set(bets_paths)) == len(probe_rows),
        'probes_not_shared': all(p and p != str(shared_state) for p in state_paths) and all(p and p != str(shared_bets) for p in bets_paths),
        'server_probes_passed': all(x.get('returncode') == 0 and x.get('write_status') == 1 for x in server_probe_rows),
        'server_probe_urls_unique': len({x.get('url') for x in server_probe_rows}) == len(server_probe_rows),
        'server_probe_state_paths_unique': len({x.get('state') for x in server_probe_rows}) == len(server_probe_rows),
        'server_probe_bets_paths_unique': len({x.get('bets') for x in server_probe_rows}) == len(server_probe_rows),
        'shared_state_unmodified': before['state_sha256'] == after['state_sha256'],
        'shared_bets_unmodified': before['bets_sha256'] == after['bets_sha256'],
    }
    payload = {
        'started': time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(started)),
        'duration_seconds': round(time.time() - started, 3),
        'before': before,
        'after': after,
        'checks': checks,
        'passed': all(checks.values()),
        'write_tests': test_rows,
        'path_probes': probe_rows,
        'server_probes': server_probe_rows,
    }
    json.dump(payload, open(str(RESULT), 'w'), ensure_ascii=False, indent=2)
    print(json.dumps({'passed': payload['passed'], 'checks': checks, 'result': str(RESULT)}, ensure_ascii=False, indent=2))
    return 0 if payload['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
