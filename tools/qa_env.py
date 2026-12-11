#!/usr/bin/env python3
"""QA 隔离环境管理：三组独立 sim 实例，互不污染，可独立重置。

用法：
  python3 tools/qa_env.py start 1|2|3|all
  python3 tools/qa_env.py stop  1|2|3|all
  python3 tools/qa_env.py reset 1|2|3|all   # 停→回到基线→起
  python3 tools/qa_env.py status
  python3 tools/qa_env.py snapshot          # 把当前共享 state 固化为基线（含 QA 账号）

端口：g1 18182/18183/18184，g2 18282/18283/18284，g3 18382/18383/18384（admin/agent/member）
状态：/opt/ops/qa-env/groupN/（不放 /opt/ops/tmp，会被清理）
"""
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from contextlib import ExitStack

from qa_slot_lock import LEASE_FD, SlotBusy, slot_lease

ROOT = Path('/opt/workspaces/other-project')
ENV_ROOT = Path('/opt/ops/qa-env')
BASELINE = ENV_ROOT / 'baseline'
SHARED_STATE = ROOT / 'shared/state.json'
SHARED_BETS = ROOT / 'shared/bets.json'
ENDS = ('admin', 'agent', 'member')
END_DIR = {'admin': 'daxin-frontend', 'agent': 'daxin-agent', 'member': 'daxin-member'}


def ports_for(g):
    return {'admin': 18082 + g * 100, 'agent': 18083 + g * 100, 'member': 18084 + g * 100}


def group_dir(g):
    return ENV_ROOT / ('group%d' % g)


def pidfile(g, end):
    return group_dir(g) / ('%s.pid' % end)


def state_files(g):
    return group_dir(g) / 'state.json', group_dir(g) / 'bets.json'


def snapshot():
    BASELINE.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(SHARED_STATE, BASELINE / 'state.json')
    if SHARED_BETS.exists():
        shutil.copyfile(SHARED_BETS, BASELINE / 'bets.json')
    print('baseline snapshot saved from shared state')


def read_pid(g, end):
    fp = pidfile(g, end)
    try:
        return int(fp.read_text().strip())
    except Exception:  # noqa: BLE001
        return 0


def running(pid):
    if not pid:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def stop_group(g):
    for end in ENDS:
        pid = read_pid(g, end)
        if running(pid):
            try:
                os.kill(pid, signal.SIGTERM)
            except OSError:
                pass
    time.sleep(1.5)
    for end in ENDS:
        pid = read_pid(g, end)
        if running(pid):
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass
        try:
            pidfile(g, end).unlink()
        except OSError:
            pass


def seed_state(g):
    sf, bf = state_files(g)
    group_dir(g).mkdir(parents=True, exist_ok=True)
    src_state = BASELINE / 'state.json' if (BASELINE / 'state.json').exists() else SHARED_STATE
    src_bets = BASELINE / 'bets.json' if (BASELINE / 'bets.json').exists() else SHARED_BETS
    shutil.copyfile(src_state, sf)
    if src_bets.exists():
        shutil.copyfile(src_bets, bf)
    else:
        bf.write_text('[]')


def start_group(g):
    if not (BASELINE / 'state.json').exists():
        snapshot()
    sf, bf = state_files(g)
    if not sf.exists():
        seed_state(g)
    group_dir(g).mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    for line_file in ('/opt/ops/secrets/daxin-go-runtime.env', '/opt/ops/secrets/daxin.env'):
        fp = Path(line_file)
        if fp.exists():
            for line in fp.read_text().splitlines():
                if '=' in line and not line.startswith('#'):
                    k, v = line.split('=', 1)
                    env.setdefault(k.strip(), v.strip())
    env['DAXIN_STATE_FILE'] = str(sf)
    env['DAXIN_BETS_FILE'] = str(bf)
    env['DAXIN_ISOLATE_STATE'] = '1'
    for end in ENDS:
        if running(read_pid(g, end)):
            print('group%d %s already running pid=%d' % (g, end, read_pid(g, end)))
            continue
        env2 = dict(env)
        env2['PORT'] = str(ports_for(g)[end])
        log = open(group_dir(g) / ('%s.log' % end), 'ab')
        proc = subprocess.Popen(
            [sys.executable, str(ROOT / END_DIR[end] / 'server.py')],
            cwd=str(ROOT), env=env2, stdout=log, stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        pidfile(g, end).write_text(str(proc.pid))
    time.sleep(2.5)
    status_group(g)


def probe(port, path='/'):
    try:
        req = urllib.request.Request('http://127.0.0.1:%d%s' % (port, path),
                                     headers={'User-Agent': 'qa-env-probe'})
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status
    except Exception as e:  # noqa: BLE001
        return getattr(e, 'code', None) or type(e).__name__


def status_group(g):
    parts = []
    for end in ENDS:
        pid = read_pid(g, end)
        port = ports_for(g)[end]
        if running(pid):
            parts.append('%s:%d(pid=%d,http=%s)' % (end, port, pid, probe(port)))
        else:
            parts.append('%s:%d(down)' % (end, port))
    print('group%d  ' % g + '  '.join(parts))


def reset_group(g):
    stop_group(g)
    for fp in state_files(g):
        try:
            fp.unlink()
        except OSError:
            pass
    seed_state(g)
    start_group(g)


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'status'
    if cmd == 'snapshot':
        snapshot()
        return
    target = sys.argv[2] if len(sys.argv) > 2 else 'all'
    groups = (1, 2, 3) if target == 'all' else (int(target),)
    actions = {'start': start_group, 'stop': stop_group, 'reset': reset_group, 'status': status_group}
    if cmd not in actions:
        print(__doc__)
        sys.exit(1)
    try:
        with ExitStack() as leases:
            if cmd != 'status':
                inherited_fd = os.environ.get(LEASE_FD)
                for g in groups:
                    leases.enter_context(slot_lease(g, inherited_fd))
            for g in groups:
                actions[cmd](g)
                if cmd == 'stop':
                    print('group%d stopped' % g)
    except (SlotBusy, OSError, ValueError) as exc:
        sys.exit(str(exc))


if __name__ == '__main__':
    main()
