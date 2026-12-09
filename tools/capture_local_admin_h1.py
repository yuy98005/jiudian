#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""H1 批次 1 本地管理端视觉基线截图：与真实站同路由同视口，隔离 state/bets harness。"""
import argparse, json, shutil, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path('/opt/workspaces/other-project')
sys.path.insert(0, str(ROOT / 'tools'))
import local_sim_harness
import h1_admin_visual_lib as h1lib

BASE = local_sim_harness.base_url('admin')


def login(page):
    page.goto(BASE + '/')
    page.fill('input[name=SafeCode]', 'x')
    page.eval_on_selector('form[action="/App/TestSpeed"]','f=>f.removeAttribute("target")');page.click('input[type=submit]')
    page.wait_for_timeout(500)
    if page.locator('.fn-line-type[name="0"]').count():
        page.click('.fn-line-type[name="0"]')
        page.wait_for_timeout(250)
    if page.locator('.fn-device-type[name="0"]').count():
        page.click('.fn-device-type[name="0"]')
        page.wait_for_timeout(300)
    page.locator('a.url').first.click()
    page.wait_for_timeout(700)
    page.fill('input[name=account]', 'zzkk688888')
    page.fill('input[name=password]', 'x')
    page.click('#btn_submit')
    page.wait_for_timeout(2800)
    if page.locator('.fn-agree').count():
        page.locator('.fn-agree').first.click(force=True)
        page.wait_for_timeout(2000)
    for _ in range(4):
        if not page.locator('.layui-layer:visible').count():
            break
        page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True)
        page.wait_for_timeout(300)
    # 本地 mock 无登录态强制（shell/模块 API 不要求会话）；管理端 RSA 登录链路未实现时直进 shell。
    # 这是本地仿真口径事实，不冒充真实登录验证。
    if '/App/Index' not in page.url:
        page.goto(BASE + '/App/Index', wait_until='domcontentloaded')
        page.wait_for_timeout(2500)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=str(ROOT / 'capture-evidence/local-visual/admin-h1'))
    args = ap.parse_args()
    out = Path(args.out)
    if out.exists():
        shutil.rmtree(out)
    (out / 'shots').mkdir(parents=True)
    res = {'passed': False, 'scope': 'local-admin-h1-batch1', 'viewport': h1lib.VIEWPORT,
           'base': BASE, 'rows': [], 'pageerrors': []}
    events = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
        page = browser.new_context(viewport=h1lib.VIEWPORT, device_scale_factor=1).new_page()
        page.on('pageerror', lambda e: res['pageerrors'].append(str(e)[:200]))

        def shoot(name):
            fp = out / 'shots' / (name + '.png')
            page.screenshot(path=str(fp), full_page=False)
            return 'shots/' + name + '.png'

        def emit(kind, **kw):
            kw['kind'] = kind
            events.append(kw)

        login(page)
        page.wait_for_timeout(1500)
        res['shell'] = {'url': page.url, 'title': page.title()}
        shoot('shell-open')

        # 一次真实菜单点击证明 shell 导航链
        menu_proof = {'clicked': False}
        try:
            page.locator('text=报表').first.click(timeout=4000)
            page.wait_for_timeout(2500)
            menu_proof = {'clicked': True, 'hash_after': page.evaluate('()=>location.hash')}
        except Exception as exc:
            menu_proof = {'clicked': False, 'error': repr(exc)[:160]}
        res['menu_click_proof'] = menu_proof

        rows = h1lib.capture_routes(page, h1lib.BATCH1_ROUTES, shoot, emit)
        res['rows'] = rows
        browser.close()

    total = len(res['rows']); passed = sum(1 for x in res['rows'] if x.get('passed'))
    res['summary'] = {'total': total, 'passed': passed, 'failed': total - passed}
    res['passed'] = total > 0 and passed == total
    res['events'] = events[:50]
    (out / 'result.json').write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'passed': res['passed'], 'summary': res['summary'],
                      'rows': [(r['key'], r.get('text_len'), r.get('passed')) for r in res['rows']],
                      'menu_click_proof': menu_proof}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
