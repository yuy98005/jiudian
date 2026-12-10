#!/usr/bin/env python3
# 本地会员端子页面对照截图（等开盘态）：guany/zhengh/yuxx/waybet
import sys, time, json
from pathlib import Path
sys.path.insert(0, '/opt/workspaces/other-project/tools')
from playwright.sync_api import sync_playwright
import local_sim_harness

ROOT = Path('/opt/workspaces/other-project')
OUT = ROOT / 'capture-evidence/local-visual/member-subpages-b7'
OUT.mkdir(parents=True, exist_ok=True)
BASE = local_sim_harness.base_url('member')

def close_layers(page):
    for _ in range(4):
        if not page.locator('.layui-layer:visible').count(): break
        try:
            page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True)
        except Exception: pass
        page.wait_for_timeout(300)

with sync_playwright() as p:
    browser = p.chromium.launch(args=['--no-sandbox'])
    page = browser.new_page(viewport={'width': 1650, 'height': 950})
    page.goto(BASE + '/', wait_until='domcontentloaded', timeout=10000)
    page.fill('input[name=SafeCode]', 'x')
    page.eval_on_selector('form[action="/App/TestSpeed"]','f=>f.removeAttribute("target")');page.click('input[type=submit]')
    page.wait_for_timeout(500)
    page.click('.fn-line-type[name="0"]')
    page.wait_for_timeout(250)
    if page.locator('.fn-device-type').count():
        page.click('.fn-device-type[name="0"]')
        page.wait_for_timeout(350)
    page.locator('a.url').first.click()
    page.wait_for_timeout(600)
    page.fill('input[name=account]', 'huiyuan1111')
    page.fill('input[name=password]', 'x')
    page.click('#btn_submit')
    page.wait_for_timeout(2800)
    for _ in range(4):
        if not page.locator('.layui-layer').count():
            break
        btn = page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first
        if btn.count():
            btn.click(force=True)
        page.wait_for_timeout(250)
    if page.locator('.fn-agree').count():
        page.locator('.fn-agree').first.click(force=True)
        page.wait_for_timeout(2400)
    close_layers(page)

    def switch_game(gid):
        sel = '#lottery_list a.item[id="%s"]' % gid
        try:
            if not page.locator(sel).first.is_visible():
                page.locator('#lottery_list .link-more').first.hover(timeout=1200)
                page.wait_for_timeout(300)
        except Exception: pass
        page.locator(sel).first.click(timeout=4000)
        page.wait_for_timeout(3000)
        close_layers(page)
        return next((f for f in page.frames if f.name == 'ifr_main'), None)

    def wait_open(fr, tries=20):
        for _ in range(tries):
            try:
                st = fr.evaluate('''()=>{
                    const t = document.body.innerText||'';
                    const odds = document.querySelectorAll('#bet .odds, #bet .price, #bet td.odds').length;
                    return {closed: t.includes('封盘状态') || t.includes('已封盘'), hint: t.slice(0,50)};
                }''')
                # 开盘判定：倒计时元素显示"距封盘"且不是 00分00秒
                txt = fr.evaluate('(document.querySelector("#bd_periodinfo")||document.body).innerText.slice(0,200)')
                if '距封盘' in txt and '封盘状态' not in txt:
                    return True
            except Exception: pass
            page.wait_for_timeout(1500)
        return False

    # 2001 guany
    fr = switch_game(2001)
    ok_open = wait_open(fr)
    loc = fr.locator('#nav a[name="guany"]')
    if loc.count():
        loc.first.click(timeout=3000)
        page.wait_for_timeout(2800)
        ok_open2 = wait_open(fr, 8)
        page.screenshot(path=str(OUT / 'local-2001-guany.png'), full_page=True)
        print('2001 guany shot, open:', ok_open2)
    # waybet
    try:
        fr.locator('.waybet-link a').first.click(force=True)
        page.wait_for_timeout(2200)
        page.screenshot(path=str(OUT / 'local-2001-waybet.png'), full_page=True)
        fr.evaluate('history.back()'); page.wait_for_timeout(1200)
        print('2001 waybet shot')
    except Exception as e: print('waybet fail', e)

    # 2300 zhengh/yuxx
    fr = switch_game(2300)
    wait_open(fr)
    for link in ('zhengh', 'yuxx'):
        loc = fr.locator('#nav a[name="%s"]' % link)
        if loc.count():
            loc.first.click(timeout=3000)
            page.wait_for_timeout(2800)
            page.screenshot(path=str(OUT / ('local-2300-%s.png' % link)), full_page=True)
            print('2300', link, 'shot')
    try:
        fr.locator('.waybet-link a').first.click(force=True)
        page.wait_for_timeout(2200)
        page.screenshot(path=str(OUT / 'local-2300-waybet.png'), full_page=True)
        print('2300 waybet shot')
    except Exception as e: print('waybet fail', e)
    browser.close()
print('done')
