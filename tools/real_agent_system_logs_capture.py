#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""代理端 C6 日志模块真实只读取证。

一次登录只打开四类日志 hash；不点击保存/删除/启停/写操作按钮。
默认使用既有真实会员/管理员 ID 只读查询，抓完正常登出。
"""
import argparse
import json
import time
import urllib.parse
from pathlib import Path

from playwright.sync_api import sync_playwright

import real_evidence_capture as base


def shell_hash(page, key):
    page.evaluate('h => { if (window.G && G.util && G.util.setHash) G.util.setHash(h); else location.hash = h }', '#!' + key)


def main_text(page):
    return page.evaluate('() => { let m=document.querySelector("#main"); return m ? (m.innerText||"") : (document.body ? document.body.innerText : "") }')


def auth_noise(text):
    for word in ('账号已经被锁定', '账号已被锁定', '账号已退出', '重新登录', '信息过期'):
        if word in text:
            return word
    return ''


def wait_render(page, store, name, key, wait_ms=7000):
    page.wait_for_timeout(wait_ms)
    html = page.content()
    store.save_page(name, html)
    store.shot(page, name)
    text = main_text(page)
    row = {
        'hash_key': key,
        'location_hash': page.evaluate('location.hash'),
        'text_len': len(text),
        'text_head': text[:260],
        'rendered_bytes': len(html.encode('utf-8')),
    }
    noise = auth_noise(text)
    if noise:
        row['auth_or_lock_visible'] = noise
    store.emit(kind='system_log_page', name=name, **row)
    return row


def summarize_api(store):
    terms = {
        'notice': 'SystemLog/GetNoticeLogs',
        'memberlogin': 'Member/GetLoginLog',
        'membermanage': 'Member/GetManageLog',
        'operator': 'Operator/GetLoginLog',
    }
    out = {}
    idx = store.outdir / 'index.jsonl'
    for line in idx.read_text(encoding='utf-8').splitlines():
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if rec.get('kind') != 'response':
            continue
        url = urllib.parse.unquote(rec.get('url') or '')
        for name, term in terms.items():
            if term not in url or not rec.get('body_file'):
                continue
            fp = store.outdir / rec['body_file']
            item = {'url': url, 'status': rec.get('status'), 'bytes': rec.get('bytes'), 'body_file': rec.get('body_file')}
            try:
                data = json.loads(fp.read_text(encoding='utf-8'))
                item['json_status'] = data.get('Status')
                body = data.get('Data') or {}
                item['data_keys'] = sorted(body.keys()) if isinstance(body, dict) else type(body).__name__
                if isinstance(body, dict):
                    item['pagination'] = {k: body.get(k) for k in ('PageIndex', 'PageSize', 'RecordCount', 'PageCount')}
                    rows = body.get('Data') if isinstance(body.get('Data'), list) else body.get('Details')
                    item['row_count'] = len(rows or [])
                    item['first_row_keys'] = sorted((rows or [{}])[0].keys()) if rows else []
                    item['first_row'] = (rows or [None])[0]
            except Exception as e:
                item['parse_error'] = repr(e)[:160]
            out.setdefault(name, []).append(item)
    store.save_json('c6-api-summary', out)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    ap.add_argument('--memberid', default='')
    ap.add_argument('--account', default='')
    ap.add_argument('--nickname', default='C6真实日志')
    ap.add_argument('--gameid', default='2001')
    ap.add_argument('--operator-memberid', default='4327790')
    args = ap.parse_args()
    # 默认使用真实链已创建/初始化过的测试会员；凭据文件只在本机读取，不把密码写入证据。
    try:
        sec = base.load_secrets()
    except Exception:
        sec = {}
    args.memberid = args.memberid or sec.get('DAXIN_TEST_MEMBER1_MEMBER_ID') or '4327489'
    args.account = args.account or sec.get('DAXIN_TEST_MEMBER1_ORIGINAL_ACCOUNT') or 'huiyuan111'
    outdir = Path(args.out)
    if outdir.exists():
        raise SystemExit('输出目录已存在；为避免重复取证覆盖，另选目录')
    store = base.EvidenceStore(outdir)
    store.emit(kind='plan', module='agent_system_logs_c6', write_actions=False,
               memberid=args.memberid, operator_memberid=args.operator_memberid)
    rows = []
    with sync_playwright() as p:
        browser = ctx = page = None
        logged_in = False
        try:
            browser, ctx, page = base.login_flow(p, store, 'agent', 'pc')
            logged_in = ('/App/Index' in page.url and 'hhg5589.net' not in page.url)
            store.emit(kind='login_state', logged_in=logged_in, url=page.url)
            if not logged_in:
                store.emit(kind='login_failed_abort', url=page.url)
                print('登录失败，已终止，不重试', flush=True)
            else:
                page.wait_for_timeout(3500)
                base.frame_dump(page, store, 'agent-system-logs-open')
                store.shot(page, 'agent-system-logs-open')
                steps = [
                    ('system-notice-log-rendered', 'log.log'),
                    ('member-login-log-rendered', 'log.memberlogin?memberid=%s&account=%s&nickname=%s&gameid=%s' % (
                        urllib.parse.quote(args.memberid), urllib.parse.quote(args.account),
                        urllib.parse.quote(args.nickname), urllib.parse.quote(args.gameid))),
                    ('member-manage-log-rendered', 'log.membermanage?memberid=%s&account=%s&nickname=%s&gameid=%s' % (
                        urllib.parse.quote(args.memberid), urllib.parse.quote(args.account),
                        urllib.parse.quote(args.nickname), urllib.parse.quote(args.gameid))),
                    ('operator-login-log-rendered', 'operator.log?memberid=%s&account=&operatorname=' % urllib.parse.quote(args.operator_memberid)),
                ]
                for name, key in steps:
                    shell_hash(page, key)
                    rows.append(wait_render(page, store, name, key))
                    if rows[-1].get('auth_or_lock_visible'):
                        store.emit(kind='auth_noise_abort', at=key)
                        break
                    time.sleep(1.8)
                store.save_json('system-log-capture-results', rows)
        except base.EntryIpLocked as e:
            store.emit(kind='fatal_abort', reason='ip_locked', error=str(e))
            print('入口 IP 已锁定，已终止，不重试', flush=True)
        finally:
            if logged_in and page is not None:
                base.logout(page, store)
            try:
                if ctx:
                    ctx.close()
                if browser:
                    browser.close()
            except Exception:
                pass
    summary = summarize_api(store)
    store.emit(kind='done', responses=store.count, api_terms=sorted(summary))
    print(json.dumps({'out': str(outdir), 'responses': store.count, 'api_terms': sorted(summary),
                      'api_nonempty': {k: bool((v or [{}])[0].get('row_count')) for k, v in summary.items()}}, ensure_ascii=False))


if __name__ == '__main__':
    main()
