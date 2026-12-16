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
import hashlib
import json
import os
import re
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
    shared_dst = fixture_root / 'shared'
    if shared_dst.exists():
        return
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    def ignore_shared(_directory, names):
        blocked = {'__pycache__', 'state.json', 'bets.json',
                   'local_rsa_private.pem', 'local_rsa_public.hex'}
        return {name for name in names if name in blocked}

    shutil.copytree(SHARED, shared_dst, ignore=ignore_shared)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private = shared_dst / 'local_rsa_private.pem'
    private.write_bytes(key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ))
    private.chmod(0o600)
    modulus = format(key.public_key().public_numbers().n, 'x')
    (shared_dst / 'local_rsa_public.hex').write_text(modulus + '\n')

    sim_py = shared_dst / 'sim.py'
    body = sim_py.read_text()
    body = body.replace('/opt/ops/secrets/daxin.env', str(fixture_root / 'no-host-secrets.env'))
    sim_py.write_text(body)


# shared/sim.py 以 os.path.join(BASE, '..', ...) 读取跨端数据（游戏目录、代理端
# mock、游戏 app.js、会员个人资讯）。ephemeral 夹具原本只复制 shared 和被启动端
# 目录，缺这些依赖时 server.py 的 mock_api 会吞掉异常并回落到静态 JSON，让预检
# 把静态 mock 当成引擎响应。这里补齐依赖并逐项校验，缺一个就直接失败。
FIXTURE_DEPENDENCIES = (
    'docs/data',
    'daxin-agent/mock',
    'daxin-agent/webroot/game-assets',
    'daxin-member/mock',
)
FIXTURE_REQUIRED_FILES = ('docs/data/game-catalog.json',)


def _sha256_file(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as fp:
        for chunk in iter(lambda: fp.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _copy_fixture_dependencies(fixture_root):
    missing = []
    for rel in FIXTURE_DEPENDENCIES:
        source = ROOT / rel
        if not source.exists():
            missing.append(rel)
            continue
        target = fixture_root / rel
        if not target.exists():
            shutil.copytree(source, target, ignore=shutil.ignore_patterns('__pycache__'))
    for rel in FIXTURE_REQUIRED_FILES:
        source = ROOT / rel
        target = fixture_root / rel
        if not source.is_file() or not target.is_file():
            missing.append(rel)
        elif _sha256_file(source) != _sha256_file(target):
            raise RuntimeError('ephemeral sim fixture dependency differs from source: %s' % rel)
    if missing:
        raise RuntimeError('ephemeral sim fixture is missing dependencies: %s'
                           % ', '.join(sorted(set(missing))))
    catalog = fixture_root / 'docs/data/game-catalog.json'
    try:
        families = json.loads(catalog.read_text(encoding='utf-8')).get('families')
    except Exception as exc:
        raise RuntimeError('ephemeral sim fixture catalog is unreadable: %s' % exc)
    if not families:
        raise RuntimeError('ephemeral sim fixture catalog has no families')


def _copy_server_fixture(end):
    fixture_root = Path(STATE_FILE).resolve().parent / 'ephemeral-sim-fixture'
    fixture_root.mkdir(parents=True, exist_ok=True)
    _copy_shared_fixture(fixture_root)
    source = ROOT / SERVER_DIRS[end]
    target = fixture_root / SERVER_DIRS[end]
    # 依赖目录可能先建出 daxin-agent/ 等父目录，必须按 server.py 判断端目录是否完整。
    prepared = (target / 'server.py').exists()
    shutil.copytree(source, target, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns('__pycache__'))
    if not prepared:
        modulus = (fixture_root / 'shared/local_rsa_public.hex').read_bytes().strip()
        replacements = 0
        for script in (target / 'webroot').rglob('*.js'):
            data = script.read_bytes()
            body, count = re.subn(rb'(RSAKeyPair\([^)]*?)[0-9a-fA-F]{512}',
                                  lambda match: match[1] + modulus, data)
            if count:
                script.write_bytes(body)
                replacements += count
        if not replacements:
            raise RuntimeError('ephemeral sim fixture has no RSA public key to replace')

        server_py = target / 'server.py'
        body = server_py.read_text()
        body = body.replace('/opt/ops/tmp/mock-404.log', str(fixture_root / 'mock-404.log'))
        server_py.write_text(body)
    _copy_fixture_dependencies(fixture_root)
    return target


def start_server(end):
    end = str(end).lower()
    if end in PREEXISTING_URLS:
        return PREEXISTING_URLS[end].rstrip('/')
    if end in _started:
        return _started[end]['url']
    if end not in SERVER_DIRS:
        raise KeyError('unknown local sim end: %r' % end)
    if sim_isolation.truthy(os.environ.get('DAXIN_SIM_EPHEMERAL_FIXTURE')):
        server_dir = _copy_server_fixture(end)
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
