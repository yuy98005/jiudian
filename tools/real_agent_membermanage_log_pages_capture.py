#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""C6 会员管理日志分页真实只读补抓：同一日志模块一次性读取分页，不写业务数据。"""
import hashlib
import json
import time
import urllib.parse
from pathlib import Path

from playwright.sync_api import sync_playwright

import real_evidence_capture as base


def shell_hash(page, key):
    page.evaluate('h => { if (window.G && G.util && G.util.setHash) G.util.setHash(h); else location.hash = h }', '#!' + key)


def save_manual_response(store, phase, url, status, body):
    raw = body.encode('utf-8')
    sha = hashlib.sha256(raw).hexdigest()
    fp = store.outdir / 'bodies' / sha
    if not fp.exists():
        fp.write_bytes(raw)
    store.emit(kind='response', phase=phase, url=url, status=status, method='GET',
               resource_type='xhr', content_type='application/json; charset=utf-8',
               bytes=len(raw), sha256=sha, body_file='bodies/' + sha)
    store.count += 1
    return 'bodies/' + sha


def main():
    outdir = Path('/opt/workspaces/other-project/capture-evidence/agent-membermanage-log-pages-c6-20261209')
    if outdir.exists():
        raise SystemExit('输出目录已存在；为避免重复取证覆盖，另选目录')
    store = base.EvidenceStore(outdir)
    sec = base.load_secrets()
    memberid = sec.get('DAXIN_TEST_MEMBER1_MEMBER_ID') or '4327489'
    account = sec.get('DAXIN_TEST_MEMBER1_ORIGINAL_ACCOUNT') or 'huiyuan111'
    store.emit(kind='plan', module='membermanage_log_pages_only', write_actions=False)
    rows = []
    with sync_playwright() as p:
        browser = ctx = page = None
        logged_in = False
        try:
            browser, ctx, page = base.login_flow(p, store, 'agent', 'pc')
            logged_in = ('/App/Index' in page.url and 'hhg5589.net' not in page.url)
            store.emit(kind='login_state', logged_in=logged_in, url=page.url)
            if not logged_in:
                print('登录失败，已终止，不重试', flush=True)
            else:
                page.wait_for_timeout(3500)
                key = 'log.membermanage?memberid=%s&account=%s&nickname=C6真实日志&gameid=2001' % (
                    urllib.parse.quote(memberid), urllib.parse.quote(account))
                shell_hash(page, key)
                page.wait_for_timeout(7000)
                store.save_page('membermanage-page1-rendered', page.content())
                store.shot(page, 'membermanage-page1-rendered')
                # 在同一登录会话、同一日志模块内顺序读取分页。只读 GET，不触发任何写操作。
                for pageindex in range(1, 7):
                    result = page.evaluate('''async ({memberid, pageindex}) => {
                      const m = location.pathname.match(/^(\\/\\(S\\([^)]+\\)\\))/);
                      const sid = m ? m[1] : '';
                      const url = sid + '/Member/GetManageLog?memberid=' + encodeURIComponent(memberid) +
                        '&pageindex=' + pageindex + '&pagesize=30&_=' + Date.now();
                      const r = await fetch(url, {headers: {'X-Requested-With': 'XMLHttpRequest'}});
                      const text = await r.text();
                      return {url: location.origin + url, status: r.status, text};
                    }''', {'memberid': memberid, 'pageindex': pageindex})
                    body_file = save_manual_response(store, 'membermanage-page%s' % pageindex,
                                                     result['url'], result['status'], result['text'])
                    try:
                        data = json.loads(result['text'])
                        body = data.get('Data') or {}
                        details = body.get('Details') or []
                        rows.append({'pageindex': pageindex, 'status': data.get('Status'), 'body_file': body_file,
                                     'record_count': body.get('RecordCount'), 'row_count': len(details),
                                     'descriptions': [x.get('Description') for x in details]})
                    except Exception as e:
                        rows.append({'pageindex': pageindex, 'parse_error': repr(e), 'body_file': body_file})
                    time.sleep(1.5)
                store.save_json('membermanage-pages-summary', rows)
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
    print(json.dumps({'out': str(outdir), 'pages': len(rows), 'responses': store.count,
                      'page_rows': [x.get('row_count') for x in rows]}, ensure_ascii=False))


if __name__ == '__main__':
    main()
