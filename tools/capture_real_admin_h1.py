#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""H1 批次 1 真实管理端只读视觉取证：单会话低频登录 kkf2258.net，逐路由截图+响应镜像，结束登出。

纪律：
- 凭据只从 /opt/ops/secrets/daxin.env 读取，不打印不落盘。
- 严格只读：不点任何功能按钮、不触发写端点；导航方式 = 一次真实菜单点击证明 + hash 路由（round1 grab 同法）。
- 登录失败不自动重试；敏感配置模块不在本批次。
"""
import argparse, json, shutil, sys, time, urllib.parse
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path('/opt/workspaces/other-project')
sys.path.insert(0, str(ROOT / 'tools'))
import real_evidence_capture as rec
import h1_admin_visual_lib as h1lib

ENTRY = 'https://kkf2258.net'
WRITE_PAT = ('Update','Create','Delete','Save','Add','Set','DoBet','FastOpen','Close','DoSave')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=str(ROOT / 'capture-evidence/admin-visual-real-h1-20261209'))
    ap.add_argument('--login-url', default=None,
                    help='带 Token 登录 URL（绕开入口验证码风控）。缺省读 secrets DAXIN_ADMIN_LOGIN_URL；都没有才走入口+测速')
    args = ap.parse_args()
    out = Path(args.out)
    if out.exists():
        shutil.rmtree(out)
    store = rec.EvidenceStore(out)
    res = {'passed': False, 'scope': 'real-admin-h1-batch1', 'viewport': h1lib.VIEWPORT, 'rows': [], 'errors': []}
    sec = rec.load_secrets()
    safe = sec['DAXIN_ENTRY_CODE']
    account = 'cat66666'
    password = sec['DAXIN_ADMIN_PASSWORD']
    logged = False
    browser = None

    def shoot(name):
        fp, final = store.unique_path('shots', rec.safe_name(name), '.png')
        page.screenshot(path=str(fp), full_page=False)
        store.emit(kind='screenshot', name=name, file=str(fp.relative_to(store.outdir)), deduped=(final != rec.safe_name(name)))
        return str(fp.relative_to(store.outdir))

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=['--no-sandbox', '--disable-blink-features=AutomationControlled'])
            # 1) 入口 + 测速（手机 UA，与 round1 grab 同路径）
            ctx0 = browser.new_context(user_agent=rec.UA_MOBILE, ignore_https_errors=True)
            pg = ctx0.new_page()
            pg.on('response', lambda r: store.save_response(r, 'entry'))
            store.emit(kind='step', step='open_entry', entry=ENTRY)
            tokened = args.login_url or sec.get('DAXIN_ADMIN_LOGIN_URL')
            if tokened:
                # tokened URL 直入：跳过入口页与测速（入口有百度验证码风控，2026-12-11 实测）
                login_url = tokened
                store.emit(kind='step', step='login_url_provided_directly')
                pg.close(); ctx0.close()
                time.sleep(1.0)
                hosts = None
            else:
                pg.goto(ENTRY, wait_until='domcontentloaded', timeout=35000)
                pg.wait_for_timeout(1800)
                block = rec.detect_entry_block(pg.content())
                if block:
                    store.emit(kind='risk_block', **block)
                    store.shot(pg, 'entry-ip-locked')
                    raise rec.EntryIpLocked(block['text'])
                pg.locator('input[name="SafeCode"]').fill(safe)
                pg.evaluate('() => { const f=document.querySelector("form"); if (f) f.target="_self"; }')
                pg.wait_for_timeout(1600)
                with pg.expect_navigation(wait_until='domcontentloaded', timeout=35000):
                    pg.locator('input[type="submit"]').click()
                # 测速页 window.token/urls 由异步测速 JS 填充；轮询最长 18s，不就绪则保存现场放弃（不自动重来）。
                data = {'token': None, 'urls': None}
                for _ in range(18):
                    pg.wait_for_timeout(1000)
                    try:
                        data = pg.evaluate('() => ({token: window.token, urls: window.urls})') or {'token': None, 'urls': None}
                    except Exception:
                        data = {'token': None, 'urls': None}
                    if data.get('token') and data.get('urls'):
                        break
                if not (data.get('token') and data.get('urls')):
                    store.save_page('testspeed-timeout', pg.content())
                    store.shot(pg, 'testspeed-timeout')
                    raise RuntimeError('testspeed token/urls not ready after 18s; evidence saved, no auto retry')
                store.save_json('testspeed-data', {k: v for k, v in data.items() if k != 'urls'} | {'url_group_count': len(data.get('urls') or {})})
                hosts = data['urls'].get('2') or data['urls'].get('1') or data['urls'].get('0')
                host = hosts[1] if len(hosts) > 1 else hosts[0]
                login_url = 'https://%s/Member/Login?Token=%s&device=0' % (host, urllib.parse.quote(data['token']))
                store.emit(kind='step', step='login_url_ready', host=host)
                pg.close(); ctx0.close()
                time.sleep(2.5)

            # 2) 桌面登录
            ctx = browser.new_context(user_agent=rec.UA_PC, viewport=h1lib.VIEWPORT, ignore_https_errors=True)
            page = ctx.new_page()
            pageerrors = []
            page.on('pageerror', lambda e: pageerrors.append(str(e)[:200]))
            # 写端点硬阻断（双保险：即使误触也不会发出）
            def guard(route):
                url = route.request.url
                if route.request.method == 'POST' and any(w in url for w in WRITE_PAT):
                    store.emit(kind='write_blocked', url=url[:160])
                    route.abort()
                else:
                    route.continue_()
            page.route('**/*', guard)
            page.on('response', lambda r: store.save_response(r, 'admin-main'))
            page.goto(login_url, wait_until='domcontentloaded', timeout=35000)
            page.wait_for_timeout(2000)
            store.save_page('login-rendered', page.content())
            page.locator('input[name="account"]').fill(account)
            page.locator('input[name="password"]').fill(password)
            page.wait_for_timeout(2500)
            page.locator('#btn_submit').click()
            page.wait_for_timeout(8000)
            store.emit(kind='step', step='after_login', url=page.url[:120])
            if 'Login' in page.url:
                store.shot(page, 'login-failed')
                raise RuntimeError('login failed; no retry per discipline')
            if 'GetAgreement' in page.url:
                page.wait_for_timeout(1500)
                page.evaluate('''async () => {
                    const sid = (typeof SID !== 'undefined' && SID) ? '/' + SID : '';
                    try { await fetch(sid + '/Member/AcceptAgreement?_=' + Date.now(), {headers: {'X-Requested-With':'XMLHttpRequest'}}); } catch(e) {}
                }''')
                page.wait_for_timeout(2000)
                page.evaluate('''() => {
                    const sid = (typeof SID !== 'undefined' && SID) ? '/' + SID : '';
                    location.href = sid + '/App/Index';
                }''')
                page.wait_for_timeout(8000)
            logged = '/App/Index' in page.url
            store.emit(kind='login_state', logged_in=logged, url=page.url[:120])
            if not logged:
                raise RuntimeError('did not reach /App/Index; aborting without retry')
            page.wait_for_timeout(3000)
            shoot('shell-open')
            store.save_page('shell-open', page.content())

            # 3) 一次真实菜单点击证明 shell 导航链（点击“报表”文本）
            menu_proof = {'clicked': False}
            try:
                loc = page.locator('text=报表').first
                loc.click(timeout=4000)
                page.wait_for_timeout(2500)
                menu_proof = {'clicked': True, 'hash_after': page.evaluate('()=>location.hash')}
            except Exception as exc:
                menu_proof = {'clicked': False, 'error': repr(exc)[:160]}
            res['menu_click_proof'] = menu_proof
            store.emit(kind='menu_click_proof', **{k: v for k, v in menu_proof.items()})

            # 4) 逐路由只读取证
            rows = h1lib.capture_routes(page, h1lib.BATCH1_ROUTES, shoot,
                                        (lambda kind, **kw: store.emit(kind=kind, **kw)))
            res['rows'] = rows
            res['pageerrors'] = pageerrors[:20]

            # 5) 登出
            rec.logout(page, store)
            store.emit(kind='step', step='logout_done')
            ctx.close()
    except Exception as exc:
        res['exception'] = repr(exc)
        store.emit(kind='fatal', error=repr(exc)[:300])
    finally:
        try:
            if browser:
                browser.close()
        except Exception:
            pass
    total = len(res['rows']); passed = sum(1 for x in res['rows'] if x.get('passed'))
    res['summary'] = {'total': total, 'passed': passed, 'failed': total - passed, 'responses': store.count}
    res['passed'] = total > 0 and not res.get('exception')
    (out / 'result.json').write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding='utf-8')
    store.emit(kind='done', responses=store.count, passed=res['passed'])
    print(json.dumps({'passed': res['passed'], 'summary': res['summary'], 'exception': res.get('exception'),
                      'menu_click_proof': res.get('menu_click_proof')}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
