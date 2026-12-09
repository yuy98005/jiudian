#!/usr/bin/env python3
"""一次性完整接口录制（v4）：
- 全程只登录一次，结束正常登出
- 被动捕获：通过设置 hash 让前端自己发正确请求，不直接构造参数
- 低频：每步 5-6 秒
"""
import json, os, re, sys, time, urllib.parse
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT = Path('/opt/workspaces/other-project/daxin-frontend/mock/data')
ENTRY = 'https://kkf2258.net'
SAFE, ACCOUNT, PASSWORD = os.environ.get('MIRROR_SAFE_CODE'), os.environ.get('MIRROR_ACCOUNT'), os.environ.get('MIRROR_PASSWORD')
STEP = 5.5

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
        if path.startswith(('Scripts', 'Htmls', 'Images', 'Styles', 'Member/Login', 'Member/DoLogin',
                            'Member/GetLoginNonce', 'App/Index', 'App/Status', 'Company')): return
        try: body = response.json()
        except Exception: return
        if not isinstance(body, dict) or 'Status' not in body: return
        fp = OUT / (path + '.json')
        # 已存在成功数据则跳过；但允许用成功响应覆盖之前录到的失败响应
        if fp.exists():
            try:
                if json.loads(fp.read_text(encoding='utf-8')).get('Status') == 1:
                    return
            except Exception:
                pass
        if body.get('Status') != 1:
            print('  skip status', body.get('Status'), path, flush=True)
            return
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_text(json.dumps(sanitize(body), ensure_ascii=False, indent=1), encoding='utf-8')
        print('CAPTURED', path, flush=True)
        saved.append(path)
    except Exception:
        pass

def close_popups(page):
    try:
        page.evaluate('''() => {
            document.querySelectorAll('.layui-layer-close, .layui-layer-close1, .layui-layer-btn0').forEach(b => b.click());
        }''')
    except Exception:
        pass

def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        # 第一步：手机 UA 过安全码拿 token/线路
        mobile = browser.new_context(user_agent='Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1', ignore_https_errors=True)
        pg = mobile.new_page()
        pg.goto(ENTRY, wait_until='domcontentloaded', timeout=30000)
        pg.locator('input[name="SafeCode"]').fill(SAFE)
        pg.evaluate('() => { const f=document.querySelector("form"); if (f) f.target="_self"; }')
        time.sleep(4)
        with pg.expect_navigation(wait_until='domcontentloaded', timeout=30000):
            pg.locator('input[type="submit"]').click()
        pg.wait_for_timeout(1500)
        data = pg.evaluate('() => ({token: window.token, urls: window.urls})')
        hosts = data['urls'].get('2') or list(data['urls'].values())[0]
        host = hosts[1] if len(hosts) > 1 else hosts[0]
        login_url = f'https://{host}/Member/Login?Token={urllib.parse.quote(data["token"])}&device=0'
        pg.close(); mobile.close()

        # 第二步：桌面 UA 登录后台
        desktop = browser.new_context(user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/150.0.0.0 Safari/537.36', viewport={'width':1500,'height':950}, ignore_https_errors=True)
        page = desktop.new_page()
        page.on('response', handle)
        page.goto(login_url, wait_until='domcontentloaded', timeout=30000)
        time.sleep(2)
        page.locator('input[name="account"]').fill(ACCOUNT)
        page.locator('input[name="password"]').fill(PASSWORD)
        time.sleep(4)
        page.locator('#btn_submit').click()
        page.wait_for_timeout(10000)
        url_now = page.url
        print('after login url:', url_now[:75], flush=True)
        if '/App/Index' not in url_now:
            print('LOGIN FAILED — aborting without retry to avoid lock', flush=True)
            browser.close()
            return 1

        # 等 iframe 完全初始化
        page.wait_for_timeout(6000)
        close_popups(page)

        # 第三步：shell 级 hash 页面（慢速逐个走）
        shell_hashes = [
            'account.parent?MemberLevel=1&create_level=2&pagesize=20&gameid=2001',
            'operator', 'operator_group', 'subcompany', 'notice',
            'log', 'report', 'trading_backend_report', 'profit_report', 'total_report',
            'followbet.list', 'followbet.log',
        ]
        for h in shell_hashes:
            try:
                page.evaluate(f'() => {{ location.hash = "#!{h}"; }}')
                time.sleep(STEP)
                close_popups(page)
            except Exception as e:
                print('shell nav err', h, str(e)[:80], flush=True)

        # 第四步：游戏 iframe hash（通过 iframe 内 location 驱动，前端自己发请求）
        game_hashes = [
            'monitor', 'monitor.liangm', 'monitor.1to5', 'monitor.6to10',
            'stat', 'oddslog', 'result',
            'account.list?pagesize=20',
            'setting.basic', 'setting.betlimit', 'setting.extra',
            'setting.odds', 'setting.sell', 'setting.oddsreduce',
            'info', 'securityInfo', 'rule',
        ]
        for h in game_hashes:
            try:
                ok = page.evaluate(f'''() => {{
                    const f = document.getElementById('ifr_main');
                    if (f && f.contentWindow) {{ f.contentWindow.location.hash = "#!{h}"; return true; }}
                    return false;
                }}''')
                if not ok:
                    print('no ifr_main for', h, flush=True)
                time.sleep(STEP)
                close_popups(page)
            except Exception as e:
                print('game nav err', h, str(e)[:80], flush=True)

        # 第五步：游戏 iframe 里的"游戏排序"等 shell 弹窗不碰；最后正常登出
        try:
            page.evaluate('''() => {
                const out = document.querySelector('#nav a[name="logout"], .fn-logout, a[href*="Logout"], a[href*="logout"]');
                if (out) out.click();
            }''')
            time.sleep(2)
            close_popups(page)
            # 确认登出弹窗（"确定"按钮）
            page.evaluate('''() => {
                document.querySelectorAll('.layui-layer-btn0').forEach(b => b.click());
            }''')
            time.sleep(3)
        except Exception as e:
            print('logout err', str(e)[:80], flush=True)

        browser.close()
    print('captured total:', len(saved), flush=True)
    return 0

if __name__ == '__main__':
    sys.exit(main())
