# -*- coding: utf-8 -*-
"""测试公共 state/bets 隔离骨架。

任何需要 import sim 的测试都应先 import 本模块：

    import daxin_test_isolation  # noqa: F401
    import sim

本模块在 sim 加载前准备隔离副本，并把 DAXIN_STATE_FILE/DAXIN_BETS_FILE
写回环境；因此同一测试进程再启动的 server 子进程也会继承同一套隔离文件。
"""
import os
import socket
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHARED = os.path.join(ROOT, 'shared')
if SHARED not in sys.path:
    sys.path.insert(0, SHARED)

import sim_isolation  # noqa: E402

ISOLATION = sim_isolation.prepare_isolated_state(prefix='test')
STATE_FILE = ISOLATION['state_file']
BETS_FILE = ISOLATION['bets_file']
ISOLATION_DIR = ISOLATION.get('isolation_dir')
SHARED_STATE_FILE = sim_isolation.SHARED_STATE_FILE
SHARED_BETS_FILE = sim_isolation.SHARED_BETS_FILE


def free_port():
    """返回当前空闲本地端口，供测试启动独立 server，避免固定端口互撞。"""
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
    s.close()
    return port


class IsolatedSimTestCase(unittest.TestCase):
    """新测试可继承的基类：默认已有隔离 state/bets。"""

    def assert_using_isolated_sim_files(self, sim):
        self.assertTrue(getattr(sim, 'STATE_ISOLATED', False))
        self.assertNotEqual(os.path.abspath(sim.STATE_FILE), os.path.abspath(SHARED_STATE_FILE))
        self.assertNotEqual(os.path.abspath(sim.BETS_FILE), os.path.abspath(SHARED_BETS_FILE))
        self.assertTrue(os.path.exists(sim.STATE_FILE), sim.STATE_FILE)
        self.assertTrue(os.path.exists(sim.BETS_FILE), sim.BETS_FILE)
