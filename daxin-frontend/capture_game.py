#!/usr/bin/env python3
"""定向补录：游戏 iframe 内部接口 + 报表/日志正确参数。
只读操作，限速。"""
import json, os, re, sys, time, urllib.parse
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT = Path('/opt/workspaces/other-project/daxin-frontend/mock/data')
ENTRY = os.environ.get('MIRROR_ENTRY_URL', 'https://kkf2258.net')
SAFE, ACCOUNT, PASSWORD = os.environ.get('MIRROR_SAFE_CODE'), os.environ.get('MIRROR_ACCOUNT'), os.environ.get('MIRROR_PASSWORD')
DELAY = float(os.environ.get('CAPTURE_DELAY', '4'))

def sanitize(obj):
    if isinstance(obj, dict): return {k: sanitize(v) for k, v in obj.items()}
    if isinstance(obj, list): return [sanitize(x) for x in obj]
    if isinstance(obj, str):
        return re.sub(r'\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b', '0.0.0.0', obj)
    return obj

saved = []
def handle(response):
    try:
        url = response.url
        if '/NetTest' in url: return
        p = urllib.parse.urlsplit(url)
        path = re.sub(r'^/\(S\([^)]*\)\)', '', p.path).strip('/')
        if path.count('/') < 1 or not re.match(r'^[A-Za-z]+/', path): return
        if path.startswith(('Scripts', 'Htmls', 'Images', 'Styles', 'Member/Login', 'App/Index', 'App/Status', 'Company')): return
        try:
            body = response.json()
        except Exception:
            return
        if not isinstance(body, dict) or 'Status' not in body: return
        fp = OUT / (path + '.json')
        if fp.exists(): return
        # 只保留成功响应；2=业务错误 3=未登录
        if body.get('Status') != 1:
            print('SKIP status', body.get('Status'), path)
            return
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_text(json.dumps(sanitize(body), ensure_ascii=False, indent=1), encoding='utf-8')
        print('CAPTURED', path)
        saved.append(path)
    except Exception:
        pass

def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        mobile = browser.new_context(user_agent='Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1', ignore_https_errors=True)
        pg = mobile.new_page()
        pg.goto(ENTRY, wait_until='domcontentloaded', timeout=30000)
        pg.locator('input[name="SafeCode"]').fill(SAFE)
        pg.evaluate('() => { const f=document.querySelector("form"); if (f) f.target="_self"; }')
        time.sleep(DELAY)
        with pg.expect_navigation(wait_until='domcontentloaded', timeout=30000):
            pg.locator('input[type="submit"]').click()
        pg.wait_for_timeout(1000)
        data = pg.evaluate('() => ({token: window.token, urls: window.urls})')
        hosts = data['urls'].get('2') or list(data['urls'].values())[0]
        host = hosts[1] if len(hosts) > 1 else hosts[0]
        login_url = f'https://{host}/Member/Login?Token={urllib.parse.quote(data["token"])}&device=0'
        pg.close(); mobile.close()

        desktop = browser.new_context(user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/150.0.0.0 Safari/537.36', viewport={'width':1500,'height':950}, ignore_https_errors=True)
        page = desktop.new_page()
        page.on('response', handle)
        page.goto(login_url, wait_until='domcontentloaded', timeout=30000)
        page.locator('input[name="account"]').fill(ACCOUNT)
        page.locator('input[name="password"]').fill(PASSWORD)
        time.sleep(DELAY)
        page.locator('#btn_submit').click()
        page.wait_for_timeout(8000)
        if 'Login' in page.url:
            print('first login attempt failed, retrying once…')
            time.sleep(DELAY)
            page.locator('input[name="password"]').fill(PASSWORD)
            page.locator('#btn_submit').click()
            page.wait_for_timeout(8000)
        print('logged in, walking game iframe menus…')

        # 等 iframe 就绪后，通过 shell 菜单切换（只读页面）
        for nav, wait in [('account.list', 6), ('monitor', 6), ('stat', 6), ('oddslog', 5), ('result', 5)]:
            try:
                page.evaluate(f'''() => {{
                    const a = document.querySelector('#nav a[name="{nav}"]');
                    if (a) a.click();
                }}''')
                time.sleep(wait)
            except Exception as e:
                print('nav err', nav, str(e)[:80])

        # iframe 内部的子 tab（monitor 的两面/球号切换等）不点——避免写操作；result 里再补一个期号查询
        browser.close()
    print('captured', len(saved), saved)
    return 0

if __name__ == '__main__':
    sys.exit(main())
