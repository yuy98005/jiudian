#!/usr/bin/env python3
"""收尾：member3 只需自定义账号+验证；member4 全链路。"""
import importlib
import json
import subprocess
import sys
import time

sys.path.insert(0, '/opt/workspaces/other-project/tools')
from playwright.sync_api import sync_playwright  # noqa: E402
import real_agent2_init_chain as h  # noqa: E402


def custom_and_verify(suffix):
    out = {}
    proc = subprocess.run([sys.executable, 'tools/real_member1%s_init.py' % suffix],
                          capture_output=True, text=True, timeout=600)
    try:
        out['custom'] = json.loads(proc.stdout.strip().splitlines()[-1])
    except Exception:  # noqa: BLE001
        out['custom'] = {'parse': 'failed', 'stdout': proc.stdout[-200:], 'stderr': proc.stderr[-200:]}
    if not out['custom'].get('passed'):
        return out
    time.sleep(8)
    with sync_playwright() as p:
        chain = importlib.import_module('real_member1%s_chain' % suffix)
        v = chain.member_init(p, h.secret('DAXIN_TEST_MEMBER%s_CUSTOM_ACCOUNT' % suffix),
                              h.secret('DAXIN_TEST_MEMBER%s_CUSTOM_PASSWORD' % suffix), True)
    out['verify'] = {'passed': v.get('passed'), 'exception': v.get('exception')}
    return out


def full_member(suffix):
    chain = importlib.import_module('real_member1%s_chain' % suffix)
    resume = importlib.import_module('real_member1%s_resume' % suffix)
    out = {}
    with sync_playwright() as p:
        sess = chain.create_rw(p)
        out['create'] = {'passed': sess.get('passed'), 'account': sess.get('account'),
                         'member_id': sess.get('member_id'), 'exception': sess.get('exception')}
        if not h.secret('DAXIN_TEST_MEMBER%s_MEMBER_ID' % suffix):
            out['exception'] = 'no MEMBER_ID secret after create_rw'
            return out
        time.sleep(8)
        rw = resume.returnwater(p)
        out['returnwater'] = {'passed': rw.get('passed'), 'exception': rw.get('exception')}
    if not rw.get('passed'):
        return out
    time.sleep(8)
    out.update(custom_and_verify(suffix))
    return out


results = {}
print('MEMBER3 finish: custom+verify', flush=True)
results['member3'] = custom_and_verify('3')
print('MEMBER3 ' + json.dumps(results['member3'], ensure_ascii=False)[:300], flush=True)
time.sleep(8)
print('MEMBER4 full chain', flush=True)
results['member4'] = full_member('4')
print('MEMBER4 ' + json.dumps(results['member4'], ensure_ascii=False)[:400], flush=True)
print('FINISH_RESULT ' + json.dumps(results, ensure_ascii=False, default=str)[:1200], flush=True)
