# -*- coding: utf-8 -*-
"""测试公共 state/bets 隔离骨架。

任何需要 import sim 的测试都应先 import 本模块：

    import daxin_test_isolation  # noqa: F401
    import sim

本模块在 sim 加载前准备隔离副本，并把 DAXIN_STATE_FILE/DAXIN_BETS_FILE
写回环境；因此同一测试进程再启动的 server 子进程也会继承同一套隔离文件。

同时在私有目录构建一次性 RSA 夹具并预加载夹具里的 sim：干净 `git archive`
导出不含 gitignore 的 `shared/local_rsa_*.pem`，直接读取会让 RSA 写操作测试
在导出中环境性失败（RIZ-1528）。夹具入口统一为 tools/sim_ephemeral_fixture.py。
"""
import os
import secrets
import socket
import subprocess
import sys
import time
import unittest
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHARED = os.path.join(ROOT, 'shared')
TOOLS = os.path.join(ROOT, 'tools')
if SHARED not in sys.path:
    sys.path.insert(0, SHARED)

import sim_isolation  # noqa: E402

ISOLATION = sim_isolation.prepare_isolated_state(prefix='test')
STATE_FILE = ISOLATION['state_file']
BETS_FILE = ISOLATION['bets_file']
ISOLATION_DIR = ISOLATION.get('isolation_dir')
SHARED_STATE_FILE = sim_isolation.SHARED_STATE_FILE
SHARED_BETS_FILE = sim_isolation.SHARED_BETS_FILE

if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)
import sim_ephemeral_fixture  # noqa: E402

RSA_FIXTURE = sim_ephemeral_fixture.ensure_fixture(prefix='test-rsa-fixture-')
RSA_PRIVATE_PEM = str(RSA_FIXTURE['private_pem'])
RSA_PUBLIC_HEX = str(RSA_FIXTURE['public_hex'])
RSA_MODULUS = RSA_FIXTURE['modulus']
FIXTURE_SHARED = str(RSA_FIXTURE['shared'])
FIXTURE_ROOT = str(RSA_FIXTURE['root'])
while FIXTURE_SHARED in sys.path:
    sys.path.remove(FIXTURE_SHARED)
sys.path.insert(0, FIXTURE_SHARED)

# 干净导出没有 gitignore 的 shared/local_session_secret。若父进程在夹具目录
# 现造一把、子进程又在仓库 shared 现造另一把，会话签名对不上，受保护页面会
# 被重定向到登录页。进程内统一一把，子进程通过环境继承，不再写仓库文件。
if not os.environ.get('DAXIN_SESSION_BRIDGE_SECRET', '').strip():
    os.environ['DAXIN_SESSION_BRIDGE_SECRET'] = secrets.token_hex(32)

# 预加载夹具里的 sim，确保后续测试模块再 insert shared 路径也不会绕回
# 没有密钥的仓库 shared/。sim 的 state/bets 路径已由上面的隔离环境固定。
import sim  # noqa: E402,F401

# 若有模块在隔离环境之前就 import 了 sim，夹具密钥不会生效；这里点名失败，
# 不允许静默回落到仓库 shared/（RIZ-1528 的负对照要求）。
if os.path.realpath(sim.BASE) != os.path.realpath(FIXTURE_SHARED):
    raise RuntimeError('sim was imported before daxin_test_isolation; '
                       'ephemeral RSA fixture not applied: %s' % sim.BASE)


def webroot_copy():
    """返回带一次性公钥的 webroot 测试副本（不修改仓库 webroot）。"""
    return sim_ephemeral_fixture.copy_webroot(FIXTURE_ROOT)


def free_port():
    """返回当前空闲本地端口，供测试启动独立 server，避免固定端口互撞。"""
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
    s.close()
    return port


def start_isolated_server(end, extra_env=None, timeout=20, stdout=None):
    """从一次性夹具启动端 server，返回 (proc, base_url)。

    server 子进程使用夹具里的 sim 与一次性 RSA 密钥，继承当前隔离
    state/bets 环境；不读写仓库 shared/。
    """
    server_dir = sim_ephemeral_fixture.prepare_end_fixture(end, FIXTURE_ROOT)
    port = free_port()
    env = dict(os.environ)
    env['PORT'] = str(port)
    env.update(extra_env or {})
    proc = subprocess.Popen([sys.executable, 'server.py'], cwd=str(server_dir), env=env,
                            stdout=stdout or subprocess.DEVNULL,
                            stderr=subprocess.STDOUT if stdout else subprocess.DEVNULL)
    base = 'http://127.0.0.1:%d' % port
    deadline = time.time() + timeout
    ready = False
    while time.time() < deadline:
        try:
            urllib.request.urlopen(base + '/', timeout=0.5).read(1)
            ready = True
            break
        except Exception:
            if proc.poll() is not None:
                break
            time.sleep(0.1)
    if not ready:
        try:
            proc.kill()
        except Exception:
            pass
        raise RuntimeError('isolated %s server not ready' % end)
    try:
        sim_ephemeral_fixture.verify_served_rsa_fixture(end, base, FIXTURE_ROOT)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass
        raise
    return proc, base


class IsolatedSimTestCase(unittest.TestCase):
    """新测试可继承的基类：默认已有隔离 state/bets。"""

    def assert_using_isolated_sim_files(self, sim):
        self.assertTrue(getattr(sim, 'STATE_ISOLATED', False))
        self.assertNotEqual(os.path.abspath(sim.STATE_FILE), os.path.abspath(SHARED_STATE_FILE))
        self.assertNotEqual(os.path.abspath(sim.BETS_FILE), os.path.abspath(SHARED_BETS_FILE))
        self.assertTrue(os.path.exists(sim.STATE_FILE), sim.STATE_FILE)
        self.assertTrue(os.path.exists(sim.BETS_FILE), sim.BETS_FILE)
