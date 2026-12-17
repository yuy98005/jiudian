#!/usr/bin/env python3
"""会员自定义账号初始化 + 登录验证（真实站，只写 SetCustomAccount）。"""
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
import real_agent2_init_chain as h

PREF = 'DAXIN_TEST_MEMBER3_'
OUT = h.BASE_OUT / ('member13-custom-init-' + h.DATE)


def strong_pw():
    return (secrets.choice(string.ascii_uppercase) + secrets.choice(string.ascii_lowercase) +
            secrets.choice(string.digits) +
            ''.join(secrets.choice(string.ascii_letters + string.digits) for _ in range(7)))


def skip_otp_if_any(page, store, res):
    if '/Member/BindOtp' not in page.url:
        return
    page.locator('#giveup').click()
    page.wait_for_timeout(1500)
    page.locator('.layui-layer-btn a', has_text='暂不绑订').last.click()
    page.wait_for_timeout(1600)
    page.locator('.layui-layer-btn a', has_text='暂不绑订').last.click()
    page.wait_for_timeout(8000)
    store.save_page('after-otp-skip', page.content())
    h.step(store, res, 'after_otp_skip', url=page.url)


def accept_agreement_if_any(page, store, res):
    if 'GetAgreement' not in page.url:
        return
    info = page.evaluate('''()=>({text:document.body.innerText.slice(0,600),
      controls:[...document.querySelectorAll('input,button,a')].map(e=>({tag:e.tagName,type:e.type||'',id:e.id||'',cls:e.className||'',value:(e.value||'').slice(0,20),text:(e.innerText||'').trim().slice(0,20),visible:!!(e.offsetWidth||e.offsetHeight)})).filter(x=>x.visible)})''')
    store.save_json('agreement-page', info)
    h.step(store, res, 'agreement_page', text=info['text'][:300])
    clicked = page.evaluate('''()=>{
      const cands=[...document.querySelectorAll('input[type=submit],button,a')].filter(e=>e.offsetWidth||e.offsetHeight);
      const pref=cands.find(e=>/同意|确认|继续|确定/.test((e.value||'')+(e.innerText||'')));
      if(pref){(pref.click());return (pref.value||pref.innerText||pref.id||'').slice(0,20);}
      const sub=cands.find(e=>e.type==='submit');
      if(sub){sub.click();return 'submit-fallback';}
      return null;}''')
    h.step(store, res, 'agreement_clicked', clicked=clicked)
    page.wait_for_timeout(6000)


def set_custom(page, store, res, oldpw):
    custom = (os.environ.get('QA_LOCKED_CUSTOM') or
              h.secret(PREF + 'CUSTOM_ACCOUNT_PENDING') or h.customgen())
    newpw = strong_pw()
    h.upsert_secret(PREF + 'CUSTOM_ACCOUNT_PENDING', custom)
    fields = page.evaluate('''()=>[...document.querySelectorAll('input')].map(e=>({name:e.name,id:e.id,type:e.type}))''')
    store.save_json('custom-form-fields', fields)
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
    h.step(store, res, 'set_custom', final=final, after_url=page.url, account=custom)
    if not ok:
        raise RuntimeError('SetCustomAccount failed: %r' % (final,))
    h.upsert_secret(PREF + 'CUSTOM_ACCOUNT', custom)
    h.upsert_secret(PREF + 'CUSTOM_PASSWORD', newpw)
    txt = h.SECRET_FILE.read_text(encoding='utf-8')
    txt = '\n'.join(l for l in txt.splitlines()
                    if not l.startswith(PREF + 'CUSTOM_ACCOUNT_PENDING=')
                    and not l.startswith(PREF + 'CUSTOM_PASSWORD_PENDING=')) + '\n'
    h.SECRET_FILE.write_text(txt, encoding='utf-8')
    os.chmod(h.SECRET_FILE, 0o600)
    return custom


def main():
    if OUT.exists():
        import shutil
        shutil.rmtree(OUT)
    store = rec.EvidenceStore(OUT)
    res = {'passed': False, 'steps': []}
    acct = os.environ.get('QA_LOCKED_ORIGINAL') or h.secret(PREF + 'ORIGINAL_ACCOUNT')
    oldpw = h.secret(PREF + 'PASSWORD')
    with sync_playwright() as p:
        browser = ctx = page = None
        logged = False
        try:
            browser, ctx, page = rec.login_flow(p, store, 'member', 'pc', account_override=acct, password_override=oldpw)
            logged = 'Login' not in page.url
            h.step(store, res, 'login', url=page.url, logged=logged)
            if not logged:
                raise RuntimeError('member login failed: ' + page.url)
            store.save_page('after-login', page.content())
            skip_otp_if_any(page, store, res)
            accept_agreement_if_any(page, store, res)
            if '/Member/ChangeCustomAccount' not in page.url:
                raise RuntimeError('not on ChangeCustomAccount: ' + page.url)
            custom = set_custom(page, store, res, oldpw)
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
    (OUT / 'custom-init-result.json').write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'passed': res['passed'], 'custom_account': res.get('custom_account'),
                      'exception': res.get('exception')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
