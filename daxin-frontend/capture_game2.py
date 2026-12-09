#!/usr/bin/env python3
"""游戏 iframe 接口补录 v2：登录后先关弹窗，再直接驱动 iframe 路由。只读限速。"""
import json, os, re, sys, time, urllib.parse
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT = Path('/opt/workspaces/other-project/daxin-frontend/mock/data')
ENTRY = 'https://kkf2258.net'
SAFE, ACCOUNT, PASSWORD = os.environ.get('MIRROR_SAFE_CODE'), os.environ.get('MIRROR_ACCOUNT'), os.environ.get('MIRROR_PASSWORD')
DELAY = 4.0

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
        if path.startswith(('Scripts', 'Htmls', 'Images', 'Styles', 'Member/Login', 'App/Index', 'App/Status', 'Company', 'Member/DoLogin', 'Member/GetLoginNonce')): return
        try: body = response.json()
        except Exception: return
        if not isinstance(body, dict) or body.get('Status') != 1: return
        fp = OUT / (path + '.json')
        if fp.exists(): return
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_text(json.dumps(sanitize(body), ensure_ascii=False, indent=1), encoding='utf-8')
        print('CAPTURED', path, flush=True)
        saved.append(path)
    except Exception:
        pass

def close_popups(page):
    try:
        page.evaluate('''() => {
            document.querySelectorAll('.layui-layer-close, .layui-layer-btn0, .fn-close').forEach(b => b.click());
        }''')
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
        page.wait_for_timeout(9000)
        print('url now:', page.url[:60], flush=True)
        close_popups(page)
        time.sleep(1)

        # 直接驱动 iframe 内部 hash，覆盖游戏端主要只读页面
        game_hashes = [
            'monitor', 'monitor.liangm', 'monitor.1to5', 'monitor.6to10',
            'stat', 'oddslog', 'result',
            'account.list?pagesize=20', 'setting.basic', 'info', 'securityInfo',
        ]
        for h in game_hashes:
            try:
                page.evaluate(f'''() => {{
                    const f = document.getElementById('ifr_main');
                    if (f && f.contentWindow && f.contentWindow.G) {{
                        f.contentWindow.G.util.setHash("#!{h}");
                    }}
                }}''')
                time.sleep(DELAY)
                close_popups(page)
            except Exception as e:
                print('err', h, str(e)[:80], flush=True)
        browser.close()
    print('captured', len(saved))
    return 0

if __name__ == '__main__':
    sys.exit(main())
