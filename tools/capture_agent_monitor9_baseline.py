#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""真实代理端 9 游戏即时注单视觉基线补拍（批次1）。
风控纪律：单会话、低频(每步间隔3-6s)、只读截图、抓完登出、失败不重试。
凭据只走 /opt/ops/secrets/daxin.env，不落盘。
"""
import json, os, sys, time, urllib.parse
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path('/opt/workspaces/other-project')
OUT = ROOT / 'capture-evidence/agent-monitor9-visual-20261210'
OUT.mkdir(parents=True, exist_ok=True)
ENTRY = 'https://hhg5589.net'
GAMES = [2001, 2002, 2003, 2102, 2103, 2202, 2203, 2300, 2301]

def load_env():
    env = {}
    for line in open('/opt/ops/secrets/daxin.env', encoding='utf-8'):
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        k, v = line.split('=', 1)
        env[k.strip()] = v.strip().strip('"').strip("'")
    return env

ENV = load_env()
SAFE = ENV.get('DAXIN_ENTRY_CODE')
ACCOUNT = ENV.get('DAXIN_AGENT_USERNAME') or 'zzkk688888'
PASSWORD = ENV.get('DAXIN_AGENT_PASSWORD')
assert SAFE and PASSWORD, 'missing creds'

result = {'steps': [], 'games': {}}

def step(name, ok, extra=None):
    result['steps'].append({'name': name, 'passed': bool(ok), 'detail': extra})
    print(name, 'OK' if ok else 'FAIL', str(extra or '')[:120], flush=True)

def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
        mobile = browser.new_context(
            user_agent='Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1',
            ignore_https_errors=True)
        pg = mobile.new_page()
        pg.goto(ENTRY, wait_until='domcontentloaded', timeout=30000)
        pg.locator('input[name="SafeCode"]').fill(SAFE)
        pg.evaluate('() => { const f=document.querySelector("form"); if (f) f.target="_self"; }')
        time.sleep(3)
        with pg.expect_navigation(wait_until='domcontentloaded', timeout=30000):
            pg.locator('input[type="submit"]').click()
        pg.wait_for_timeout(1200)
        data = pg.evaluate('() => ({token: window.token, urls: window.urls})')
        hosts = data['urls'].get('1') or list(data['urls'].values())[0]
        host = hosts[1] if len(hosts) > 1 else hosts[0]
        login_url = 'https://%s/Member/Login?Token=%s&device=0' % (host, urllib.parse.quote(data['token']))
        pg.close(); mobile.close()
        step('entry_token', bool(data['token']))
        time.sleep(4)

        desktop = browser.new_context(
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/150.0.0.0 Safari/537.36',
            viewport={'width': 1650, 'height': 950}, ignore_https_errors=True)
        page = desktop.new_page()
        page.goto(login_url, wait_until='domcontentloaded', timeout=30000)
        page.locator('input[name="account"]').fill(ACCOUNT)
        page.locator('input[name="password"]').fill(PASSWORD)
        time.sleep(2)
        page.locator('#btn_submit').click()
        page.wait_for_timeout(3500)
        for _ in range(4):
            if page.locator('.fn-agree').count():
                page.locator('.fn-agree').first.click(force=True)
                page.wait_for_timeout(2000)
            if not page.locator('.layui-layer:visible').count():
                break
            page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True)
            page.wait_for_timeout(800)
        step('login', page.locator('#lottery_list').count() > 0 or page.locator('#nav').count() > 0)
        time.sleep(3)

        def frame():
            return next((f for f in page.frames if f.name == 'ifr_main'), None)

        # 进即时注单
        try:
            page.locator('text=即时注单').first.click(timeout=4000)
            page.wait_for_timeout(5000)
        except Exception as e:
            step('open_monitor', False, str(e)[:150])
        step('open_monitor', True)
        time.sleep(2)

        for gid in GAMES:
            try:
                # 点击左侧游戏列表切换
                page.locator('#lottery_list a.item[gameid="%d"]' % gid).first.click(timeout=4000)
                page.wait_for_timeout(5000)
                fr = frame()
                for _ in range(8):
                    if fr and fr.evaluate('document.querySelectorAll("tr[name=betno]").length') > 5:
                        break
                    page.wait_for_timeout(1000)
                    fr = frame()
                fp = OUT / ('agent-%d-monitor.png' % gid)
                page.screenshot(path=str(fp), full_page=False)
                info = {'error': 'no frame'}
                if fr:
                    (OUT / ('agent-%d-monitor.html' % gid)).write_text(
                        fr.evaluate('document.documentElement.outerHTML'), encoding='utf-8')
                    info = fr.evaluate('''()=>({url:location.href.slice(0,120),rows:document.querySelectorAll('tr[name=betno]').length,textlen:document.body.innerText.length})''')
                result['games'][str(gid)] = info
                step('shot_%d' % gid, fp.exists() and info.get('rows', 0) > 5, info)
            except Exception as e:
                step('shot_%d' % gid, False, str(e)[:150])
            time.sleep(4)

        # 登出
        try:
            page.evaluate('''()=>{const b=document.querySelector('#btn_logout');if(b)b.click()}''')
            page.wait_for_timeout(1200)
            if page.locator('.layui-layer:visible .layui-layer-btn0').count():
                page.locator('.layui-layer:visible .layui-layer-btn0').first.click(force=True)
            page.wait_for_timeout(2000)
            step('logout', True)
        except Exception as e:
            step('logout', False, str(e)[:120])
        browser.close()

    result['passed'] = all(x['passed'] for x in result['steps'] if x['name'] != 'logout')
    (OUT / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'passed': result['passed'],
                      'shots': sum(1 for x in result['steps'] if x['name'].startswith('shot_') and x['passed'])},
                     ensure_ascii=False))

if __name__ == '__main__':
    main()
