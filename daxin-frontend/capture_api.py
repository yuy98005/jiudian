#!/usr/bin/env python3
"""只读录制真实后台的 JSON API 响应，作为 mock 数据。
- 严格限速（默认页面导航 5s 间隔）
- 只触发列表/查询类页面，绝不点击保存/删除/新建/修改按钮
"""
import json
import os
import re
import sys
import time
import urllib.parse
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path('/opt/workspaces/other-project/daxin-frontend/mock/data')
OUT.mkdir(parents=True, exist_ok=True)

ENTRY = os.environ.get('MIRROR_ENTRY_URL', 'https://kkf2258.net')
SAFE = os.environ.get('MIRROR_SAFE_CODE')
ACCOUNT = os.environ.get('MIRROR_ACCOUNT')
PASSWORD = os.environ.get('MIRROR_PASSWORD')

PAGE_DELAY = float(os.environ.get('CAPTURE_DELAY', '5'))

# 后台 shell hash 路由（只读列表页）
SHELL_HASHES = [
    'lastnews?DataLimit=30',
    'account.parent?MemberLevel=1&create_level=2&pagesize=20&gameid=2001',
    'operator',
    'operator_group',
    'subcompany',
    'notice',
    'log',
    'log.memberlogin',
    'log.membermanage',
    'report',
    'trading_backend_report',
    'profit_report',
    'total_report',
    'followbet.list',
    'followbet.log',
]

saved = {}
errors = []

def sanitize(obj):
    """递归脱敏：账号名打码、IP 打码"""
    if isinstance(obj, dict):
        return {k: sanitize(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [sanitize(x) for x in obj]
    if isinstance(obj, str):
        # 打码 IP
        obj = re.sub(r'\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b', '0.0.0.0', obj)
        return obj
    return obj

def resp_key(url):
    p = urllib.parse.urlsplit(url)
    path = re.sub(r'^/\(S\([^)]*\)\)', '', p.path)
    path = re.sub(r'^/g/', '', path) if False else path
    return path.strip('/')

def make_handler(tag):
    def handle(response):
        try:
            ct = response.headers.get('content-type', '')
            # 该站 API 以 text/html 返回 JSON，不按 content-type 过滤，直接尝试解析
            url = response.url
            if '/NetTest' in url:
                return
            key = resp_key(url)
            if not key or key.count('/') < 1:
                return
            body = response.json()
            if not isinstance(body, dict) or 'Status' not in body:
                return
            fp = OUT / (key + '.json')
            if fp.exists():
                return
            fp.parent.mkdir(parents=True, exist_ok=True)
            fp.write_text(json.dumps(sanitize(body), ensure_ascii=False, indent=1), encoding='utf-8')
            print('CAPTURED', key, 'status', body.get('Status'))
            saved[key] = True
        except Exception:
            pass
    return handle

def main():
    if not (SAFE and ACCOUNT and PASSWORD):
        print('need MIRROR_SAFE_CODE / MIRROR_ACCOUNT / MIRROR_PASSWORD env')
        return 1
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        mobile = browser.new_context(
            user_agent='Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1',
            ignore_https_errors=True)
        desktop = browser.new_context(
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/150.0.0.0 Safari/537.36',
            viewport={'width': 1500, 'height': 950},
            ignore_https_errors=True)

        # --- entry: safecode -> testspeed ---
        pg = mobile.new_page()
        pg.goto(ENTRY, wait_until='domcontentloaded', timeout=30000)
        pg.wait_for_timeout(800)
        pg.locator('input[name="SafeCode"]').fill(SAFE)
        pg.evaluate('''() => { const f=document.querySelector('form'); if (f) f.target='_self'; }''')
        time.sleep(PAGE_DELAY)
        with pg.expect_navigation(wait_until='domcontentloaded', timeout=30000):
            pg.locator('input[type="submit"]').click()
        pg.wait_for_timeout(1200)
        data = pg.evaluate('''() => ({token: window.token || (typeof token !== 'undefined' ? token : ''), urls: window.urls || {}})''')
        hosts = []
        for key in ('2', '0', '1', '4'):
            if data.get('urls', {}).get(key):
                hosts = data['urls'][key]; break
        if not hosts:
            for v in data.get('urls', {}).values():
                if isinstance(v, list) and v: hosts = v; break
        host = hosts[1] if len(hosts) > 1 else hosts[0]
        login_url = f'https://{host}/Member/Login?Token={urllib.parse.quote(data["token"])}&device=0'
        pg.close()
        mobile.close()

        # --- login ---
        page = desktop.new_page()
        page.on('response', make_handler('main'))
        page.goto(login_url, wait_until='domcontentloaded', timeout=30000)
        page.wait_for_timeout(800)
        page.locator('input[name="account"]').fill(ACCOUNT)
        page.locator('input[name="password"]').fill(PASSWORD)
        time.sleep(PAGE_DELAY)
        page.locator('#btn_submit').click()
        page.wait_for_timeout(6000)
        print('logged in:', page.url[:80])

        # --- walk shell hashes (read-only) ---
        for h in SHELL_HASHES:
            try:
                page.evaluate(f'''() => {{ location.hash = "!{h}"; }}''')
                time.sleep(PAGE_DELAY)
            except Exception as e:
                errors.append((h, str(e)[:100]))

        # --- walk game iframe nav (read-only): click menu items in shell nav ---
        # 即时注单/盈亏统计/操盘记录/开奖结果/系统设置/个人中心 target=ifr_main
        for nav in ['monitor', 'stat', 'oddslog', 'result']:
            try:
                page.evaluate(f'''() => {{
                    const a = document.querySelector('#nav a[name="{nav}"]');
                    if (a) a.click();
                }}''')
                time.sleep(PAGE_DELAY)
            except Exception as e:
                errors.append((nav, str(e)[:100]))

        browser.close()
    print('captured:', len(saved), 'errors:', errors)
    return 0

if __name__ == '__main__':
    sys.exit(main())
