#!/usr/bin/env python3
"""批量补齐真实站 QA 账号：1 个代理 + 2 个会员。

顺序串行（低频纪律），每步带证据。不使用任何删除/恢复流程。
- 代理：real_agent4_init_chain 四阶段全跑
- 会员 x2：chain(create_rw) → resume.returnwater → init(自定义账号) → verify
"""
import importlib
import json
import sys
import time

sys.path.insert(0, '/opt/workspaces/other-project/tools')
from playwright.sync_api import sync_playwright  # noqa: E402

results = {}


def run_member(p, suffix):
    out = {'suffix': suffix}
    chain = importlib.import_module('real_member1%s_chain' % suffix)
    resume = importlib.import_module('real_member1%s_resume' % suffix)
    init = importlib.import_module('real_member1%s_init' % suffix)

    print('MEMBER%s PHASE create_rw' % suffix, flush=True)
    sess = chain.create_rw(p)
    out['create'] = {'passed': sess.get('passed'), 'account': sess.get('account'),
                     'member_id': sess.get('member_id'), 'exception': sess.get('exception')}
    # create_rw 的退水内联保存已知会超时；只要 secrets 已落（账号已建）就继续。
    import real_agent2_init_chain as h
    if not h.secret('DAXIN_TEST_MEMBER%s_MEMBER_ID' % suffix):
        out['exception'] = 'member not created, no MEMBER_ID secret'
        return out
    time.sleep(8)

    print('MEMBER%s PHASE returnwater' % suffix, flush=True)
    rw = resume.returnwater(p)
    out['returnwater'] = {'passed': rw.get('passed'), 'exception': rw.get('exception')}
    if not rw.get('passed'):
        return out
    time.sleep(8)

    print('MEMBER%s PHASE custom_init' % suffix, flush=True)
    import subprocess
    proc = subprocess.run([sys.executable, 'tools/real_member1%s_init.py' % suffix],
                          capture_output=True, text=True, timeout=600)
    out['custom_init_stdout'] = proc.stdout.strip()[-200:]
    try:
        out['custom'] = json.loads(proc.stdout.strip().splitlines()[-1])
    except Exception:  # noqa: BLE001
        out['custom'] = {'parse': 'failed', 'stderr': proc.stderr[-200:]}
    if not out['custom'].get('passed'):
        return out
    time.sleep(8)

    print('MEMBER%s PHASE verify' % suffix, flush=True)
    v = chain.member_init(p, h.secret('DAXIN_TEST_MEMBER%s_CUSTOM_ACCOUNT' % suffix),
                          h.secret('DAXIN_TEST_MEMBER%s_CUSTOM_PASSWORD' % suffix), True)
    out['verify'] = {'passed': v.get('passed'), 'exception': v.get('exception')}
    return out


def main():
    import subprocess
    print('AGENT4 chain start', flush=True)
    proc = subprocess.run([sys.executable, 'tools/real_agent4_init_chain.py'],
                          capture_output=True, text=True, timeout=900)
    results['agent4_stdout_tail'] = proc.stdout[-600:]
    print('AGENT4 chain done rc=%d' % proc.returncode, flush=True)

    with sync_playwright() as p:
        for suffix in ('3', '4'):
            results['member' + suffix] = run_member(p, suffix)
            print('MEMBER%s done: %s' % (suffix, json.dumps(
                {k: v for k, v in results['member' + suffix].items() if k != 'custom_init_stdout'},
                ensure_ascii=False)[:400]), flush=True)
            time.sleep(8)

    print('BATCH_RESULT ' + json.dumps(results, ensure_ascii=False, default=str)[:1500], flush=True)


if __name__ == '__main__':
    main()
