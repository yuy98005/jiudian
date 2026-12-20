#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""RIZ-1310 三分流测试门禁：sim / Go+PostgreSQL / 浏览器混合路由。

每条 lane 独立落证据；Go 用 `go test -json` 解析 pass/fail/skip，
配置要求的集成用例必须真实执行并通过（skip/missing 都视为门禁失败）。
sim 和 Go 由受保护的预检入口下发，浏览器 QA 沿独立槽位执行。
"""
import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from qa_slot_lock import LEASE_FD, SlotBusy, slot_lease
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
    ap.add_argument('--lanes', required=True, help='seven 正式预检，sim/go 隔离复验，browser 单独运行')
    ap.add_argument('--precheck-chain', nargs=5,
                    metavar=('TRIAL', 'BASE', 'CANDIDATE', 'TREE', 'PATCH_SHA256'))
    ap.add_argument('--outdir', default=str(DEFAULT_OUTDIR))
    ap.add_argument('--isolated-go-revision', metavar='COMMIT',
                    help='Run the Go lane from a Git commit against temporary PostgreSQL')
    args = ap.parse_args()
    selected = [x.strip() for x in args.lanes.split(',') if x.strip()]
    manifest = load_json(MANIFEST)
    if args.precheck_chain or args.isolated_go_revision or {'seven', 'sim', 'go'} & set(selected):
        if not args.precheck_chain or args.outdir != str(DEFAULT_OUTDIR):
            ap.error('guarded lanes require --precheck-chain and private output')
        if args.isolated_go_revision and ('go' not in selected or
                                          args.isolated_go_revision != args.precheck_chain[0]):
            ap.error('isolated Go revision must equal the trial commit')
        if selected == ['seven']:
            mode, lanes = 'formal', []
        elif selected and set(selected) <= {'sim', 'go'}:
            mode = 'rehearse'
            lanes = [manifest['lanes'][x]['precheck_lane'] for x in selected]
            if lanes != [{'sim': 'full', 'go': 'go'}[x] for x in selected]:
                ap.error('invalid guarded lane mapping')
        else:
            ap.error('shared QA is separate from the isolated precheck')
        # Dispatch before creating any output or reading a shared database env.
        entry = ROOT / 'tools/precheck/next.sh'
        os.execv('/bin/bash', ['bash', str(entry), mode, *args.precheck_chain, *lanes])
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
        if name == "browser":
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
