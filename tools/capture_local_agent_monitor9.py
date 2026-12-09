#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本地代理端 9 游戏即时注单截图：与真实基线同 viewport(1650x950)，供视觉配对。"""
import json, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path('/opt/workspaces/other-project')
OUT = ROOT / 'capture-evidence/local-visual/agent-monitor9'
OUT.mkdir(parents=True, exist_ok=True)
BASE = 'http://127.0.0.1:18083'
GAMES = [2001, 2002, 2003, 2102, 2103, 2202, 2203, 2300, 2301]

def login(page):
    page.goto(BASE + '/')
    page.fill('input[name=SafeCode]', 'x')
    page.eval_on_selector('form[action="/App/TestSpeed"]', 'f=>f.removeAttribute("target")')
    page.click('input[type=submit]'); page.wait_for_timeout(500)
    if page.locator('.fn-line-type[name="1"]').count():
        page.click('.fn-line-type[name="1"]'); page.wait_for_timeout(250)
    if page.locator('.fn-device-type[name="0"]').count():
        page.click('.fn-device-type[name="0"]'); page.wait_for_timeout(300)
    page.locator('a.url').first.click(); page.wait_for_timeout(700)
    page.fill('input[name=account]', 'zzkk688888'); page.fill('input[name=password]', 'x')
    page.click('#btn_submit'); page.wait_for_timeout(2800)
    if page.locator('.fn-agree').count():
        page.locator('.fn-agree').first.click(force=True); page.wait_for_timeout(2000)
    for _ in range(4):
        if not page.locator('.layui-layer:visible').count():
            break
        page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True)
        page.wait_for_timeout(300)

def frame(page):
    return next((f for f in page.frames if f.name == 'ifr_main'), None)

res = {}
with sync_playwright() as p:
    b = p.chromium.launch(headless=True, args=['--no-sandbox'])
    page = b.new_context(viewport={'width': 1650, 'height': 950}, device_scale_factor=1).new_page()
    login(page)
    page.locator('text=即时注单').first.click(timeout=3000)
    page.wait_for_timeout(3500)
    for gid in GAMES:
        try:
            page.locator('#lottery_list a.item[gameid="%d"]' % gid).first.click(timeout=3000)
            page.wait_for_timeout(3500)
            fr = frame(page)
            for _ in range(8):
                if fr and fr.evaluate('document.querySelectorAll("tr[name=betno]").length') > 5:
                    break
                page.wait_for_timeout(800)
                fr = frame(page)
            fp = OUT / ('agent-%d-monitor.png' % gid)
            page.screenshot(path=str(fp), full_page=False)
            info = fr.evaluate('''()=>({rows:document.querySelectorAll('tr[name=betno]').length,textlen:document.body.innerText.length})''') if fr else {'error': 'no frame'}
            res[str(gid)] = info
            print(gid, info, flush=True)
        except Exception as e:
            res[str(gid)] = {'error': str(e)[:150]}
            print(gid, 'FAIL', str(e)[:120], flush=True)
    b.close()
(OUT / 'result.json').write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding='utf-8')
