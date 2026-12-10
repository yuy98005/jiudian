#!/usr/bin/env python3
"""重试代理子账号自定义账号设置：密码策略 8-12 位且含大小写字母和数字。"""
import json
import os
import secrets
import string
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, '/opt/workspaces/other-project/tools')
import real_evidence_capture as rec
import real_agent3_init_chain as h

OUT = h.BASE_OUT / ('agent3-custom-retry-' + h.DATE)


def strong_pw():
    while True:
        pw = (secrets.choice(string.ascii_uppercase) + secrets.choice(string.ascii_lowercase) +
              secrets.choice(string.digits) +
              ''.join(secrets.choice(string.ascii_letters + string.digits) for _ in range(7)))
        if 8 <= len(pw) <= 12 and any(c.isupper() for c in pw) and any(c.islower() for c in pw) and any(c.isdigit() for c in pw):
            return pw


def main():
    if OUT.exists():
        import shutil
        shutil.rmtree(OUT)
    store = rec.EvidenceStore(OUT)
    res = {'passed': False, 'steps': []}
    acct = h.secret('DAXIN_TEST_AGENT3_ORIGINAL_ACCOUNT')
    oldpw = h.secret('DAXIN_TEST_AGENT3_PASSWORD')
    custom = h.secret('DAXIN_TEST_AGENT3_CUSTOM_ACCOUNT_PENDING') or h.customgen()
    newpw = strong_pw()
    browser = ctx = page = None
    logged = False
    with sync_playwright() as p:
        try:
            browser, ctx, page = rec.login_flow(p, store, 'agent', 'pc', account_override=acct, password_override=oldpw)
            logged = 'Login' not in page.url
            h.step(store, res, 'login', url=page.url, logged=logged)
            if not logged:
                raise RuntimeError('login failed')
            if '/Member/ChangeCustomAccount' not in page.url:
                raise RuntimeError('not on ChangeCustomAccount: ' + page.url)
            h.upsert_secret('DAXIN_TEST_AGENT3_CUSTOM_ACCOUNT_PENDING', custom)
            for sel, val in [('#custom_account', custom), ('#old_password', oldpw),
                             ('#new_pwd', newpw), ('#confirm_password', newpw)]:
                page.locator(sel).fill(val)
            page.locator('#btn_submit').click()
            page.wait_for_timeout(9000)
            store.save_page('after-custom-submit', page.content())
            store.shot(page, 'after-custom-submit')
            taps = h.read_taps(OUT, 'SetCustomAccount')
            parsed = [dict(t, form=h.extract_form_data(t.get('post_data'))) for t in taps]
            store.save_json('setcustom-taps', parsed)
            final = parsed[-1].get('response_json') if parsed else None
            ok = bool(final and final.get('Status') == 1) or '/App/Index' in page.url
            h.step(store, res, 'result', final=final, after_url=page.url)
            if not ok:
                raise RuntimeError('SetCustomAccount still failing: %r' % (final,))
            h.upsert_secret('DAXIN_TEST_AGENT3_CUSTOM_ACCOUNT', custom)
            h.upsert_secret('DAXIN_TEST_AGENT3_CUSTOM_PASSWORD', newpw)
            txt = h.SECRET_FILE.read_text(encoding='utf-8')
            txt = '\n'.join(l for l in txt.splitlines()
                            if not l.startswith('DAXIN_TEST_AGENT3_CUSTOM_ACCOUNT_PENDING=')
                            and not l.startswith('DAXIN_TEST_AGENT3_CUSTOM_PASSWORD_PENDING=')) + '\n'
            h.SECRET_FILE.write_text(txt, encoding='utf-8')
            os.chmod(h.SECRET_FILE, 0o600)
            res.update({'passed': True, 'custom_account': custom})
        except Exception as e:  # noqa: BLE001
            h.step(store, res, 'exception', error=repr(e))
            res['exception'] = repr(e)
        finally:
            if logged and page is not None:
                try:
                    rec.logout(page, store)
                except Exception:  # noqa: BLE001
                    pass
            h.close_all(ctx, browser)
    (OUT / 'retry-result.json').write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'passed': res['passed'], 'custom_account': res.get('custom_account'),
                      'exception': res.get('exception')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
