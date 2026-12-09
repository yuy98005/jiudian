#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""代理端 operator / operator_group 单模块真实只读取证。

风控口径：一次登录只扫一个敏感权限模块；不点击保存/删除/启停/重置；
只通过 shell hash 打开列表、详情、日志/权限查看页；结束登出 shell。
"""
import argparse
import json
import re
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


def wait_render(page, store, name, key, wait_ms=6500):
    page.wait_for_timeout(wait_ms)
    html = page.content()
    store.save_page(name, html)
    text = main_text(page)
    row = {
        'hash_key': key,
        'location_hash': page.evaluate('location.hash'),
        'text_len': len(text),
        'text_head': text[:240],
        'rendered_bytes': len(html.encode('utf-8')),
    }
    noise = auth_noise(text)
    if noise:
        row['auth_or_lock_visible'] = noise
    store.emit(kind='operator_page', name=name, **row)
    return row


def extract_first_link(page, pattern):
    return page.evaluate('''(pat) => {
      const re = new RegExp(pat);
      const as = [...document.querySelectorAll('#main a[href]')].map(a => a.getAttribute('href') || '');
      return as.find(x => re.test(x)) || '';
    }''', pattern)


def capture_operator(page, store):
    rows = []
    shell_hash(page, 'operator.operator')
    row = wait_render(page, store, 'operator-list-rendered', 'operator.operator')
    rows.append(row)
    if row.get('auth_or_lock_visible'):
        return rows
    href = extract_first_link(page, r'operator\.edit\?memberid=\d+')
    store.emit(kind='operator_edit_link', href=href)
    if href:
        key = href[2:] if href.startswith('#!') else href.lstrip('#!')
        shell_hash(page, key)
        rows.append(wait_render(page, store, 'operator-edit-rendered', key, 7500))
    qs = {}
    try:
        qs = urllib.parse.parse_qs(urllib.parse.urlsplit(href.replace('#!', 'x://x/', 1)).query)
    except Exception:
        qs = {}
    memberid = (qs.get('memberid') or [''])[0]
    if memberid:
        # 账号/昵称只用于构造真实前端同款 hash 参数；列表文本可读，不涉及凭据。
        text = main_text(page)
        account = ''
        try:
            account = page.evaluate('''() => {
              const a=[...document.querySelectorAll('#main a[href]')].find(x=>/operator\\.edit\\?memberid=/.test(x.href||x.getAttribute('href')||''));
              if (!a) return '';
              const tr=a.closest('tr');
              const tds=tr?[...tr.querySelectorAll('td')]:[];
              return tds.length>1?(tds[1].innerText||'').trim():'';
            }''')
        except Exception:
            account = ''
        key = 'operator.log?memberid=%s&account=%s&operatorname=' % (
            urllib.parse.quote(memberid), urllib.parse.quote(account or ''))
        shell_hash(page, key)
        rows.append(wait_render(page, store, 'operator-loginlog-rendered', key, 7000))
    store.save_json('operator-capture-results', rows)
    return rows


def capture_operator_group(page, store):
    rows = []
    shell_hash(page, 'operator_group.operator_group')
    row = wait_render(page, store, 'operator-group-list-rendered', 'operator_group.operator_group')
    rows.append(row)
    if row.get('auth_or_lock_visible'):
        return rows
    href = extract_first_link(page, r'operator_group\.edit\?groupid=\d+')
    store.emit(kind='operator_group_edit_link', href=href)
    if href:
        key = href[2:] if href.startswith('#!') else href.lstrip('#!')
        shell_hash(page, key)
        # 权限树由前端再发 GetPrivilegeList，给足一次性慢速等待，不轮询重试。
        rows.append(wait_render(page, store, 'operator-group-edit-rendered', key, 9000))
    shell_hash(page, 'operator_group.add')
    rows.append(wait_render(page, store, 'operator-group-add-rendered', 'operator_group.add', 7000))
    store.save_json('operator-group-capture-results', rows)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--module', required=True, choices=('operator', 'operator_group'))
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    outdir = Path(args.out)
    if outdir.exists():
        raise SystemExit('输出目录已存在；为避免重复取证覆盖，另选目录')
    store = base.EvidenceStore(outdir)
    store.emit(kind='plan', module=args.module, write_actions=False, sensitive_single_module=True)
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
                base.frame_dump(page, store, 'agent-operator-open')
                if args.module == 'operator':
                    capture_operator(page, store)
                else:
                    capture_operator_group(page, store)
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
    store.emit(kind='done', responses=store.count)
    print(json.dumps({'out': str(outdir), 'responses': store.count}, ensure_ascii=False))


if __name__ == '__main__':
    main()
