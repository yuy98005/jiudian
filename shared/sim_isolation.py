# -*- coding: utf-8 -*-
"""仿真 state/bets 隔离工具。

目标：
- 测试/验证器默认使用共享 state.json/bets.json 的隔离副本；
- 三端本地 server 生产态仍使用 shared/state.json 与 shared/bets.json；
- 通过 DAXIN_STATE_FILE/DAXIN_BETS_FILE 显式注入时优先使用注入路径；
- 只注入 state 时，bets 自动派生为同目录同名 ``*.bets.json``，避免半隔离。

本模块只负责路径选择与基线复制，不导入 sim，避免循环依赖。
"""
import os
import re
import shutil
import sys
import tempfile
import time

BASE = os.path.dirname(os.path.abspath(__file__))
SHARED_STATE_FILE = os.path.join(BASE, 'state.json')
SHARED_BETS_FILE = os.path.join(BASE, 'bets.json')
SEED_STATE_FILE = os.path.join(BASE, 'state.seed.json')
SEED_BETS_FILE = os.path.join(BASE, 'bets.seed.json')
ISOLATED_ROOT = '/opt/ops/tmp/daxin-state-isolation'


def truthy(value):
    return str(value or '').strip().lower() in ('1', 'true', 'yes', 'on')


def companion_bets_path(state_file):
    """从 state 路径派生配套 bets 路径；同目录同 stem，避免并发验证器撞名。"""
    root = re.sub(r'\.json$', '', str(state_file), flags=re.I)
    return root + '.bets.json'


def _copy_seed(src, dst, default_text):
    if os.path.exists(dst):
        return
    parent = os.path.dirname(dst)
    if parent and not os.path.isdir(parent):
        os.makedirs(parent)
    if src and os.path.exists(src):
        shutil.copyfile(src, dst)
    else:
        with open(dst, 'w') as f:
            f.write(default_text)


def _script_tag():
    name = os.path.basename(sys.argv[0] or 'python') or 'python'
    name = re.sub(r'[^A-Za-z0-9_.-]+', '-', name)
    return name[:48] or 'python'


def entrypoint_is_test_or_verifier():
    """直接执行 tests/test_*.py 或 tools/verify_*.py 时视为测试入口。"""
    name = os.path.basename(sys.argv[0] or '')
    return (name.startswith('test_') or name.startswith('verify_')) and name.endswith('.py')


def prepare_isolated_state(prefix='daxin'):
    """准备并激活一套隔离 state/bets。

    若调用前已经设置任一 DAXIN_*_FILE，则尊重显式路径；缺失的另一文件按
    state 路径派生或放入本次隔离目录。返回 dict 含路径与隔离目录。
    """
    state_file = os.environ.get('DAXIN_STATE_FILE')
    bets_file = os.environ.get('DAXIN_BETS_FILE')
    isolation_dir = os.environ.get('DAXIN_STATE_ISOLATION_DIR')

    if not state_file or not bets_file:
        if not isolation_dir:
            if not os.path.isdir(ISOLATED_ROOT):
                os.makedirs(ISOLATED_ROOT)
            stamp = time.strftime('%Y%m%d-%H%M%S')
            isolation_dir = tempfile.mkdtemp(
                prefix='%s-%s-%d-%s-' % (prefix, stamp, os.getpid(), _script_tag()),
                dir=ISOLATED_ROOT,
            )
        if not state_file:
            state_file = os.path.join(isolation_dir, 'state.json')
        if not bets_file:
            if state_file and os.environ.get('DAXIN_STATE_FILE'):
                bets_file = companion_bets_path(state_file)
            else:
                bets_file = os.path.join(isolation_dir, 'bets.json')

    state_seed = SEED_STATE_FILE if os.path.exists(SEED_STATE_FILE) else SHARED_STATE_FILE
    bets_seed = SEED_BETS_FILE if os.path.exists(SEED_BETS_FILE) else SHARED_BETS_FILE
    _copy_seed(state_seed, state_file, '{"open": true, "paused": false, "balance": 98500.0, "credit": 100000.0, "adjust": {}}')
    _copy_seed(bets_seed, bets_file, '[]')

    os.environ['DAXIN_STATE_FILE'] = state_file
    os.environ['DAXIN_BETS_FILE'] = bets_file
    os.environ['DAXIN_STATE_ISOLATED'] = '1'
    if isolation_dir:
        os.environ['DAXIN_STATE_ISOLATION_DIR'] = isolation_dir
    return {
        'state_file': state_file,
        'bets_file': bets_file,
        'isolation_dir': isolation_dir,
        'isolated': True,
    }


def default_state_paths():
    """计算 sim import 时应使用的 state/bets 路径，并把结果写回环境。

    显式 DAXIN_USE_SHARED_STATE=1 可强制共享；显式文件注入优先级最高。
    直接执行 test_*.py/verify_*.py，或设置 DAXIN_ISOLATE_STATE=1 时默认隔离。
    """
    explicit_file = bool(os.environ.get('DAXIN_STATE_FILE') or os.environ.get('DAXIN_BETS_FILE'))
    force_isolated = truthy(os.environ.get('DAXIN_ISOLATE_STATE'))
    # 发布目录运行共享服务：代码在发布目录，状态仍指向唯一的共享文件。
    # 必须同时给出两个文件，且不标记隔离，否则会关闭 Go 写穿。
    if truthy(os.environ.get('DAXIN_SHARED_STATE_EXPLICIT')) and not force_isolated:
        state_file = os.environ.get('DAXIN_STATE_FILE')
        bets_file = os.environ.get('DAXIN_BETS_FILE')
        if not state_file or not bets_file:
            raise RuntimeError('DAXIN_SHARED_STATE_EXPLICIT requires DAXIN_STATE_FILE and DAXIN_BETS_FILE')
        if not (os.path.isabs(state_file) and os.path.isabs(bets_file)):
            raise RuntimeError('shared state paths must be absolute')
        return state_file, bets_file, False
    force_shared = truthy(os.environ.get('DAXIN_USE_SHARED_STATE')) and not force_isolated and not explicit_file
    if not force_shared and (explicit_file or force_isolated or entrypoint_is_test_or_verifier()):
        info = prepare_isolated_state()
        return info['state_file'], info['bets_file'], True
    return SHARED_STATE_FILE, SHARED_BETS_FILE, False
