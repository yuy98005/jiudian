#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""真实代理端报表族 schema+视觉取证（批次2）：报表/盈亏统计/跟投。
风控纪律：单会话、低频、只读、抓完登出、失败不重试。"""
import json, os, sys, time, urllib.parse
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path('/opt/workspaces/other-project')
OUT = ROOT / 'capture-evidence/agent-reports-data-b5-20261210'
OUT.mkdir(parents=True, exist_ok=True)
(OUT / 'bodies').mkdir(exist_ok=True)
ENTRY = 'https://hhg5589.net'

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
assert SAFE and PASSWORD

result = {'steps': [], 'pages': {}}
index = open(OUT / 'index.jsonl', 'w', encoding='utf-8')
import hashlib

def save_response(resp):
    try:
        url = resp.url
        if not any(k in url for k in ('/Report/', '/ProfitReport/', '/FollowBet/', '/Member/', '/Games/')):
            return
        if resp.status != 200:
            return
        body = resp.body()
        sha = hashlib.sha256(body).hexdigest()
        fp = OUT / 'bodies' / sha
        if not fp.exists():
            fp.write_bytes(body)
        index.write(json.dumps({'kind': 'response', 'url': url, 'status': resp.status, 'body_file': 'bodies/' + sha}, ensure_ascii=False) + '\n')
        index.flush()
    except Exception:
        pass

def step(name, ok, extra=None):
    result['steps'].append({'name': name, 'passed': bool(ok), 'detail': extra})
    print(name, 'OK' if ok else 'FAIL', str(extra or '')[:120], flush=True)

NAVS = [
    ('profit_report', '盈亏统计'),
    ('report', '报表'),
    ('followbet', '跟投'),
]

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
        page.on('response', save_response)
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

        for name, label in NAVS:
            try:
                page.locator('text=%s' % label).first.click(timeout=4000)
                page.wait_for_timeout(5000)
                fr = frame()
                for _ in range(12):
                    if fr and fr.evaluate('document.body && document.body.innerText.length') > 400:
                        break
                    page.wait_for_timeout(1000)
                    fr = frame()
                fp = OUT / ('agent-%s.png' % name)
                page.screenshot(path=str(fp), full_page=False)
                info = {'error': 'no frame'}
                if fr:
                    (OUT / ('agent-%s.html' % name)).write_text(
                        fr.evaluate('document.documentElement.outerHTML'), encoding='utf-8')
                    info = fr.evaluate('''()=>({url:location.href.slice(0,110),textlen:document.body.innerText.length})''')
                result['pages'][name] = info
                step('shot_%s' % name, fp.exists() and info.get('textlen', 0) > 200, info)
                # 点击查询抓数据 API（只读）
                try:
                    fr = page
                    if fr:
                        clicked = None
                        for sel in ('input[value=查询]', 'input[type=button][value*=查]', 'button:has-text("查询")', 'a:has-text("查询")'):
                            try:
                                if fr.locator(sel).count():
                                    fr.locator(sel).first.click(timeout=2500)
                                    clicked = sel
                                    break
                            except Exception:
                                pass
                        page.wait_for_timeout(5000)
                        fr = page
                        if fr:
                            (OUT / ('agent-%s-queried.html' % name)).write_text(
                                fr.evaluate('document.documentElement.outerHTML'), encoding='utf-8')
                            fp2 = OUT / ('agent-%s-queried.png' % name)
                            page.screenshot(path=str(fp2), full_page=False)
                        step('query_%s' % name, bool(clicked), clicked)
                except Exception as e:
                    step('query_%s' % name, False, str(e)[:150])
            except Exception as e:
                step('shot_%s' % name, False, str(e)[:150])
            time.sleep(5)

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

    index.close()
    result['passed'] = all(x['passed'] for x in result['steps'] if x['name'] != 'logout')
    (OUT / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'passed': result['passed']}, ensure_ascii=False))

if __name__ == '__main__':
    main()
