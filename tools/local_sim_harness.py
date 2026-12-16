# -*- coding: utf-8 -*-
"""verify_*.py 本地仿真隔离公共骨架。

用法（必须在使用 BASE/启动浏览器前）：

    import local_sim_harness
    BASE = local_sim_harness.base_url('agent')      # 或 member/admin/frontend

导入时立即准备隔离 state/bets；base_url() 首次调用时在空闲端口启动对应
server，server 子进程继承同一套 DAXIN_STATE_FILE/DAXIN_BETS_FILE。未显式
设置 DAXIN_AGENT_LOCAL/DAXIN_MEMBER_LOCAL 时，不再默认打 18083/18084 生产态
共享服务。显式设置这些变量仍可用于人工指定的兼容场景。
"""
import atexit
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT / 'shared'
OWNER = os.environ.get('DX_OWNER_WORKSPACE')
if OWNER:
    if Path(OWNER).resolve() != ROOT:
        raise RuntimeError('owner workspace does not match the harness')
    for key in ('DAXIN_STATE_FILE', 'DAXIN_BETS_FILE', 'DAXIN_STATE_ISOLATION_DIR'):
        if not os.environ.get(key) or not Path(os.environ[key]).resolve().is_relative_to(ROOT / '.devin'):
            raise RuntimeError('owner QA paths must be private: ' + key)
    os.environ.update(DAXIN_GO_CONTROL_SYNC='0', DAXIN_GO_ODDS_SYNC='0')
if str(SHARED) not in sys.path:
    sys.path.insert(0, str(SHARED))

import sim_isolation  # noqa: E402

if str(ROOT / 'tools') not in sys.path:
    sys.path.insert(0, str(ROOT / 'tools'))
import sim_ephemeral_fixture  # noqa: E402

ISOLATION = sim_isolation.prepare_isolated_state(prefix='verify')
STATE_FILE = ISOLATION['state_file']
BETS_FILE = ISOLATION['bets_file']
ISOLATION_DIR = ISOLATION.get('isolation_dir')
STATE_PATH = Path(STATE_FILE)
BETS_PATH = Path(BETS_FILE)
SHARED_STATE_FILE = sim_isolation.SHARED_STATE_FILE
SHARED_BETS_FILE = sim_isolation.SHARED_BETS_FILE

SERVER_DIRS = {
    'admin': 'daxin-frontend',  # 管理端仿真本体在 daxin-frontend；daxin-admin 仅存真实站 capture 证据
    'frontend': 'daxin-frontend',
    'agent': 'daxin-agent',
    'member': 'daxin-member',
}
ENV_NAMES = {
    'admin': 'DAXIN_ADMIN_LOCAL',
    'frontend': 'DAXIN_FRONTEND_LOCAL',
    'agent': 'DAXIN_AGENT_LOCAL',
    'member': 'DAXIN_MEMBER_LOCAL',
}
# 只尊重 harness 导入前已经存在的显式地址；harness 自己写回的不算。
PREEXISTING_URLS = {end: os.environ.get(name) for end, name in ENV_NAMES.items() if os.environ.get(name) and not OWNER}

_started = {}
_procs = []
_log_handles = []
_cleaned = False


def free_port():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _wait_ready(proc, port, timeout=10):
    url = 'http://127.0.0.1:%d/' % port
    end = time.time() + timeout
    while time.time() < end:
        if proc.poll() is not None:
            raise RuntimeError('isolated mock server exited early: rc=%s port=%s' % (proc.returncode, port))
        try:
            with urllib.request.urlopen(url, timeout=1) as r:
                if r.status == 200:
                    return url
        except Exception:
            pass
        time.sleep(0.15)
    raise RuntimeError('isolated mock server not ready on port %s' % port)


def _copy_shared_fixture(fixture_root):
    """Copy sim code into the private fixture and generate a one-run RSA key."""
    return sim_ephemeral_fixture.copy_shared(fixture_root)


# 跨目录依赖与公钥替换的唯一实现在 tools/sim_ephemeral_fixture.py。
# 这里保留原函数名，供 RIZ-1491 的夹具测试和 DAXIN_SIM_EPHEMERAL_FIXTURE 调用。
FIXTURE_DEPENDENCIES = (
    'docs/data',
    'daxin-agent/mock',
    'daxin-agent/webroot/game-assets',
    'daxin-frontend/mock',
    'daxin-member/mock',
)
FIXTURE_REQUIRED_FILES = ('docs/data/game-catalog.json',)
if (FIXTURE_DEPENDENCIES != sim_ephemeral_fixture.FIXTURE_DEPENDENCIES
        or FIXTURE_REQUIRED_FILES != sim_ephemeral_fixture.FIXTURE_REQUIRED_FILES):
    raise RuntimeError('local_sim_harness fixture manifest drifted from sim_ephemeral_fixture')
RSA_MODULUS_HEX_CHARS = sim_ephemeral_fixture.RSA_MODULUS_HEX_CHARS
RSA_HEX_RE = sim_ephemeral_fixture.RSA_HEX_RE
RSA_INLINE_RE = sim_ephemeral_fixture.RSA_INLINE_RE
RSA_ASSIGN_RE = sim_ephemeral_fixture.RSA_ASSIGN_RE
RSA_CALL_RE = sim_ephemeral_fixture.RSA_CALL_RE
LOGIN_ENTRY_SCRIPTS = sim_ephemeral_fixture.LOGIN_ENTRY_SCRIPTS


def _copy_fixture_dependencies(fixture_root):
    return sim_ephemeral_fixture.copy_dependencies(
        fixture_root, FIXTURE_DEPENDENCIES, FIXTURE_REQUIRED_FILES, root=ROOT)


def _replace_rsa_modulus(data, modulus):
    """把脚本里打包的公钥换成一次性夹具公钥，返回 (body, 逐写法计数)。"""
    return sim_ephemeral_fixture.replace_rsa_modulus(data, modulus)


def _stale_rsa_moduli(data, modulus):
    return sim_ephemeral_fixture.stale_rsa_moduli(data, modulus)


def _assert_fixture_modulus(where, data, modulus):
    return sim_ephemeral_fixture.assert_fixture_modulus(where, data, modulus)


def _write_rsa_fixture_manifest(fixture_root, end, modulus, replaced):
    return sim_ephemeral_fixture.write_rsa_fixture_manifest(
        fixture_root, end, modulus, replaced)


def _bundled_key_entry_scripts(end):
    """仓库里该端登录入口脚本中确实带打包公钥的相对路径。"""
    return sim_ephemeral_fixture.bundled_key_entry_scripts(end, SERVER_DIRS, ROOT)


def _verify_served_rsa_fixture(end, url, fixture_root):
    """启动后按登录入口取回脚本，确认服务出去的字节就是夹具公钥。"""
    return sim_ephemeral_fixture.verify_served_rsa_fixture(
        end, url, fixture_root, SERVER_DIRS)


def _copy_server_fixture(end):
    # 端目录每次重抄，公钥替换与 server.py 改写每次重做，不能只在首次执行。
    fixture_root = Path(STATE_FILE).resolve().parent / 'ephemeral-sim-fixture'
    return sim_ephemeral_fixture.prepare_end_fixture(end, fixture_root, SERVER_DIRS, root=ROOT)


def start_server(end):
    end = str(end).lower()
    if end in PREEXISTING_URLS:
        return PREEXISTING_URLS[end].rstrip('/')
    if end in _started:
        return _started[end]['url']
    if end not in SERVER_DIRS:
        raise KeyError('unknown local sim end: %r' % end)
    fixture_root = None
    if sim_isolation.truthy(os.environ.get('DAXIN_SIM_EPHEMERAL_FIXTURE')):
        server_dir = _copy_server_fixture(end)
        fixture_root = server_dir.parent
    else:
        server_dir = ROOT / SERVER_DIRS[end]
    if not (server_dir / 'server.py').exists():
        raise RuntimeError('missing server.py: %s' % server_dir)
    port = free_port()
    log_dir = ISOLATION_DIR if OWNER else '/opt/ops/tmp'
    log_fp = os.path.join(log_dir, 'daxin-isolated-%s-%d-%d.log' % (end, os.getpid(), port))
    logfh = open(log_fp, 'w')
    env = dict(os.environ)
    env['PORT'] = str(port)
    # 显式隔离文件由 prepare_isolated_state() 写入 os.environ，子进程原样继承。
    proc = subprocess.Popen(
        [sys.executable, 'server.py'], cwd=str(server_dir), env=env,
        stdout=logfh, stderr=subprocess.STDOUT,
    )
    try:
        url = _wait_ready(proc, port)
        if fixture_root is not None:
            _verify_served_rsa_fixture(end, url, fixture_root)
    except Exception:
        try:
            proc.terminate(); proc.wait(timeout=2)
        except Exception:
            try: proc.kill()
            except Exception: pass
        logfh.close()
        raise
    row = {'end': end, 'port': port, 'url': url.rstrip('/'), 'proc': proc, 'log': log_fp}
    _started[end] = row
    _procs.append(proc)
    _log_handles.append(logfh)
    os.environ[ENV_NAMES[end]] = row['url']
    return row['url']


def base_url(end):
    return start_server(end)


def isolation_info():
    return {
        'state_file': STATE_FILE,
        'bets_file': BETS_FILE,
        'isolation_dir': ISOLATION_DIR,
        'servers': {k: {'port': v['port'], 'url': v['url'], 'log': v['log']} for k, v in _started.items()},
        'preexisting_urls': dict(PREEXISTING_URLS),
    }


def cleanup():
    global _cleaned
    if _cleaned:
        return
    _cleaned = True
    for proc in list(_procs):
        try:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=3)
        except Exception:
            try: proc.kill()
            except Exception: pass
    for fh in list(_log_handles):
        try: fh.close()
        except Exception: pass
    # 只清理 harness 自己在隔离根目录下创建的 state/bets 目录；server 日志保留。
    try:
        if ISOLATION_DIR and ISOLATION_DIR.startswith(sim_isolation.ISOLATED_ROOT + os.sep) and os.path.isdir(ISOLATION_DIR):
            if not sim_isolation.truthy(os.environ.get('DAXIN_KEEP_ISOLATED_STATE')):
                shutil.rmtree(ISOLATION_DIR)
    except Exception:
        pass


atexit.register(cleanup)
