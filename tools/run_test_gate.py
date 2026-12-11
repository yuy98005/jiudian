#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""RIZ-1310 三分流测试门禁：sim / Go+PostgreSQL / 浏览器混合路由。

每条 lane 独立落证据；Go 用 `go test -json` 解析 pass/fail/skip，
配置要求的集成用例必须真实执行并通过（skip/missing 都视为门禁失败）。
secrets 只注入子进程环境，不写入结果。
"""
import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from qa_slot_lock import LEASE_FD, SlotBusy, slot_lease

ROOT = Path('/opt/workspaces/other-project')
MANIFEST = ROOT / 'tools' / 'test_gate_manifest.json'
DEFAULT_OUTDIR = ROOT / 'capture-evidence' / 'local-verification' / 'test-gate'
CLEAN_KEYS = (
    'DAXIN_STATE_FILE', 'DAXIN_BETS_FILE', 'DAXIN_STATE_ISOLATED',
    'DAXIN_STATE_ISOLATION_DIR', 'DAXIN_ISOLATE_STATE',
    'DAXIN_AGENT_LOCAL', 'DAXIN_MEMBER_LOCAL', 'DAXIN_ADMIN_LOCAL', 'DAXIN_FRONTEND_LOCAL',
)


def load_json(fp):
    return json.loads(Path(fp).read_text())


def clean_env():
    env = dict(os.environ)
    for key in CLEAN_KEYS:
        env.pop(key, None)
    return env


def load_env_file(fp):
    out = {}
    path = Path(fp)
    if not path.exists():
        return out
    for line in path.read_text().splitlines():
        if '=' in line and not line.startswith('#'):
            key, value = line.split('=', 1)
            out[key.strip()] = value.strip().strip('"').strip("'")
    return out


def run_process(command, cwd, env, timeout, stdout_fp, stderr_fp, pass_fds=()):
    start = time.time()
    proc = subprocess.Popen(
        command, cwd=str(cwd), env=env,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, pass_fds=pass_fds,
    )
    try:
        out, err = proc.communicate(timeout=timeout)
        timed_out = False
    except subprocess.TimeoutExpired:
        proc.kill()
        out, err = proc.communicate()
        timed_out = True
    stdout_fp.write_bytes(out)
    stderr_fp.write_bytes(err)
    return {
        'returncode': proc.returncode,
        'timed_out': timed_out,
        'duration_seconds': round(time.time() - start, 3),
        'stdout': str(stdout_fp),
        'stderr': str(stderr_fp),
    }


def rel(path):
    try:
        return str(Path(path).relative_to(ROOT))
    except Exception:
        return str(path)


def parse_go_json(stdout_fp):
    tests = {}
    packages = {}
    output_lines = 0
    for line in Path(stdout_fp).read_text(errors='replace').splitlines():
        if not line.startswith('{'):
            continue
        try:
            row = json.loads(line)
        except Exception:
            continue
        output_lines += 1
        package = row.get('Package') or ''
        test = row.get('Test') or ''
        action = row.get('Action') or ''
        if test and action in ('pass', 'fail', 'skip'):
            tests[(package, test)] = action
        elif not test and action in ('pass', 'fail'):
            packages[package] = action
    counts = {'pass': 0, 'fail': 0, 'skip': 0}
    for action in tests.values():
        counts[action] += 1
    skipped = sorted({'%s/%s' % key for key, action in tests.items() if action == 'skip'})
    failed = sorted({'%s/%s' % key for key, action in tests.items() if action == 'fail'})
    return {
        'event_lines': output_lines,
        'test_counts': counts,
        'package_results': packages,
        'skipped_tests': skipped,
        'failed_tests': failed,
        'test_actions': {'%s/%s' % key: action for key, action in sorted(tests.items())},
    }


def lane_command(lane_cfg, lane_output):
    return [str(x).replace('{lane_output}', str(lane_output)) for x in lane_cfg['command']]


def run_sim(cfg, lane_dir):
    lane_output = lane_dir / 'sim-regression.json'
    cmd = lane_command(cfg, lane_output)
    env = clean_env()
    proc = run_process(cmd, ROOT, env, int(cfg.get('timeout', 180)), lane_dir / 'stdout.txt', lane_dir / 'stderr.txt')
    result = {'title': cfg.get('title'), 'command': cmd, 'process': proc, 'passed': proc['returncode'] == 0 and not proc['timed_out']}
    if lane_output.exists():
        data = load_json(lane_output)
        rows = data.get('results') or []
        by_name = {x.get('test'): x for x in rows}
        required = []
        for req in cfg.get('required_python_tests') or []:
            row = by_name.get(req['file'])
            required.append({
                'id': req['id'], 'file': req['file'], 'why': req.get('why'),
                'present': bool(row), 'passed': bool(row and row.get('passed')),
                'duration': (row or {}).get('duration'),
            })
        result['regression'] = {
            'result_file': rel(lane_output), 'total': data.get('total'), 'passed': data.get('passed'),
            'failed': data.get('failed'), 'duration_seconds': data.get('duration_seconds'),
            'failed_test_files': [x.get('test') for x in rows if not x.get('passed')],
        }
        result['required_checks'] = required
        result['passed'] = bool(result['passed'] and all(x['present'] and x['passed'] for x in required))
    else:
        result['regression'] = {'result_file': rel(lane_output), 'missing': True}
        result['passed'] = False
    return result


def run_go(cfg, lane_dir):
    cmd = lane_command(cfg, lane_dir / 'go-test.jsonl')
    env = clean_env()
    if cfg.get('env_file'):
        env.update(load_env_file(cfg['env_file']))
    env.update(cfg.get('env') or {})
    proc = run_process(cmd, ROOT / cfg.get('cwd', '.'), env, int(cfg.get('timeout', 240)), lane_dir / 'stdout.jsonl', lane_dir / 'stderr.txt')
    parsed = parse_go_json(lane_dir / 'stdout.jsonl')
    required = []
    for req in cfg.get('required_go_tests') or []:
        key = '%s/%s' % (req['package'], req['test'])
        action = parsed['test_actions'].get(key)
        required.append({
            'id': req['id'], 'package': req['package'], 'test': req['test'], 'why': req.get('why'),
            'action': action or 'missing', 'passed': action == 'pass',
        })
    result = {
        'title': cfg.get('title'), 'command': cmd, 'process': proc,
        'go': parsed, 'required_checks': required,
        'passed': proc['returncode'] == 0 and not proc['timed_out'] and all(x['passed'] for x in required),
    }
    (lane_dir / 'go-summary.json').write_text(json.dumps({'go': parsed, 'required_checks': required}, ensure_ascii=False, indent=2), encoding='utf-8')
    return result


def run_browser(cfg, lane_dir):
    try:
        with slot_lease(cfg['qa_group']) as fd:
            return run_browser_with_lease(cfg, lane_dir, fd)
    except SlotBusy as exc:
        return {'passed': False, 'error': str(exc), 'setup': None, 'teardown': None, 'scripts': []}


def run_browser_with_lease(cfg, lane_dir, fd):
    scripts = []
    all_ok = True
    env = clean_env()
    env.update(cfg.get('env') or {})
    lifecycle_env = dict(env, **{LEASE_FD: str(fd)})
    setup = None
    teardown = None
    setup_ok = True
    try:
        if cfg.get('setup_command'):
            setup = run_process(cfg['setup_command'], ROOT, lifecycle_env, int(cfg.get('timeout', 240)),
                                lane_dir / 'setup.stdout.txt', lane_dir / 'setup.stderr.txt', pass_fds=(fd,))
            setup_ok = setup['returncode'] == 0 and not setup['timed_out']
        if setup_ok:
            for script in cfg.get('scripts') or []:
                script_dir = lane_dir / script['id']
                script_dir.mkdir(parents=True, exist_ok=True)
                cmd = script['command']
                proc = run_process(cmd, ROOT / script.get('cwd', '.'), env, int(script.get('timeout', cfg.get('timeout', 240))),
                                   script_dir / 'stdout.txt', script_dir / 'stderr.txt', pass_fds=(fd,))
                row = {'id': script['id'], 'why': script.get('why'), 'command': cmd, 'process': proc,
                       'passed': proc['returncode'] == 0 and not proc['timed_out']}
                result_fp = ROOT / script.get('result', '')
                if script.get('result') and result_fp.exists():
                    try:
                        data = load_json(result_fp)
                        row['evidence'] = {'result_file': rel(result_fp), 'passed': data.get('passed'), 'summary': data.get('summary')}
                    except Exception as exc:
                        row['evidence'] = {'result_file': rel(result_fp), 'parse_error': repr(exc)}
                        row['passed'] = False
                elif script.get('result'):
                    row['evidence'] = {'result_file': rel(result_fp), 'missing': True}
                    row['passed'] = False
                scripts.append(row)
                all_ok = all_ok and row['passed']
        else:
            all_ok = False
    finally:
        if cfg.get('teardown_command'):
            teardown = run_process(cfg['teardown_command'], ROOT, lifecycle_env, int(cfg.get('timeout', 240)),
                                   lane_dir / 'teardown.stdout.txt', lane_dir / 'teardown.stderr.txt', pass_fds=(fd,))
    teardown_ok = not teardown or (teardown['returncode'] == 0 and not teardown['timed_out'])
    return {
        'title': cfg.get('title'), 'isolation': cfg.get('isolation'),
        'setup': setup, 'teardown': teardown, 'env_keys': sorted((cfg.get('env') or {}).keys()),
        'scripts': scripts, 'passed': bool(scripts) and all_ok and teardown_ok,
    }


def git_info():
    def run(args):
        proc = subprocess.run(['git'] + args, cwd=str(ROOT), capture_output=True, text=True, timeout=10)
        return proc.stdout.strip()
    return {'head': run(['rev-parse', '--short', 'HEAD']), 'status_short': run(['status', '--short'])}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--lanes', default='sim,go,browser', help='逗号分隔：sim,go,browser')
    ap.add_argument('--outdir', default=str(DEFAULT_OUTDIR))
    ap.add_argument('--isolated-go-revision', metavar='COMMIT',
                    help='Run the Go lane from a Git commit against temporary PostgreSQL')
    args = ap.parse_args()
    selected = [x.strip() for x in args.lanes.split(',') if x.strip()]
    manifest = load_json(MANIFEST)
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    started = time.strftime('%Y-%m-%d %H:%M:%S')
    lanes = {}
    for name in selected:
        cfg = (manifest.get('lanes') or {}).get(name)
        if not cfg:
            lanes[name] = {'passed': False, 'error': 'unknown lane'}
            continue
        lane_dir = outdir / name
        lane_dir.mkdir(parents=True, exist_ok=True)
        if name == 'sim':
            lanes[name] = run_sim(cfg, lane_dir)
        elif name == 'go':
            if args.isolated_go_revision:
                cfg = dict(cfg, command=['bash', 'tools/verify_draw_recovery_1312.sh',
                                        'isolated-go-tests', args.isolated_go_revision],
                           cwd='.', env_file=None, env={})
            lanes[name] = run_go(cfg, lane_dir)
        elif name == 'browser':
            lanes[name] = run_browser(cfg, lane_dir)
        else:
            lanes[name] = {'passed': False, 'error': 'runner not implemented'}
        (lane_dir / 'lane-result.json').write_text(json.dumps(lanes[name], ensure_ascii=False, indent=2), encoding='utf-8')
        print('%s %s' % ('PASS' if lanes[name].get('passed') else 'FAIL', name), flush=True)

    payload = {
        'started': started,
        'manifest': rel(MANIFEST),
        'git': git_info(),
        'lanes': lanes,
        'passed': bool(lanes) and all(x.get('passed') for x in lanes.values()),
    }
    payload['summary'] = {name: {'passed': lane.get('passed')} for name, lane in lanes.items()}
    result_fp = outdir / 'gate-result.json'
    result_fp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'passed': payload['passed'], 'lanes': payload['summary'], 'result': str(result_fp)}, ensure_ascii=False, indent=2))
    return 0 if payload['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
