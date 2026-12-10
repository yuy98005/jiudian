#!/usr/bin/env python3
"""只读探针：会员首次登录后的协议页结构（不提交任何写操作）。"""
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, '/opt/workspaces/other-project/tools')
import real_evidence_capture as rec
import real_agent2_init_chain as h

OUT = h.BASE_OUT / ('member12-agreement-probe-' + h.DATE)


def main():
    if OUT.exists():
        import shutil
        shutil.rmtree(OUT)
    store = rec.EvidenceStore(OUT)
    acct = h.secret('DAXIN_TEST_MEMBER2_ORIGINAL_ACCOUNT')
    pw = h.secret('DAXIN_TEST_MEMBER2_PASSWORD')
    with sync_playwright() as p:
        browser = ctx = page = None
        try:
            browser, ctx, page = rec.login_flow(p, store, 'member', 'pc', account_override=acct, password_override=pw)
            page.wait_for_timeout(2500)
            store.save_page('after-login', page.content())
            store.shot(page, 'after-login')
            info = page.evaluate('''()=>({
              url: location.url || location.href,
              text: document.body.innerText.slice(0, 1500),
              controls: [...document.querySelectorAll('input,button,a,textarea')].map(e=>({
                tag:e.tagName, type:e.type||'', id:e.id||'', name:e.name||'', cls:e.className||'',
                value:(e.type==='password'?'<redacted>':(e.value||'')).slice(0,40),
                text:(e.innerText||'').trim().slice(0,30), visible:!!(e.offsetWidth||e.offsetHeight)
              })).filter(x=>x.visible)
            })''')
            store.save_json('agreement-page', info)
            print(json.dumps({'url': info['url'], 'text': info['text'][:400],
                              'controls': info['controls'][:25]}, ensure_ascii=False, indent=1))
        finally:
            try:
                if page is not None:
                    rec.logout(page, store)
            except Exception:  # noqa: BLE001
                pass
            h.close_all(ctx, browser)


if __name__ == '__main__':
    main()
