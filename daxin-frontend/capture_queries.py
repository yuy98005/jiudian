#!/usr/bin/env python3
"""补录查询类接口（v5）：单次登录、低速、只读查询操作、结束登出。
目标：报表/日志/编辑弹窗等需要提交表单或点击才触发的 GET 接口。"""
import json, os, re, sys, time, urllib.parse
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT = Path('/opt/workspaces/other-project/daxin-frontend/mock/data')
ENTRY = 'https://kkf2258.net'
SAFE, ACCOUNT, PASSWORD = os.environ.get('MIRROR_SAFE_CODE'), os.environ.get('MIRROR_ACCOUNT'), os.environ.get('MIRROR_PASSWORD')
STEP = 5.0

def sanitize(obj):
    if isinstance(obj, dict): return {k: sanitize(v) for k, v in obj.items()}
    if isinstance(obj, list): return [sanitize(x) for x in obj]
    if isinstance(obj, str):
        return re.sub(r'\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b', '0.0.0.0', obj).replace('cat66666', 'demo001').replace('cat6666', 'demo001')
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
        if fp.exists():
            try:
                if json.loads(fp.read_text(encoding='utf-8')).get('Status') == 1:
                    return  # 已有成功数据不覆盖
            except Exception: pass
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
            document.querySelectorAll('.layui-layer-close, .layui-layer-close1').forEach(b => b.click());
        }''')
    except Exception: pass

def shell_hash(page, h):
    page.evaluate(f'() => {{ location.hash = "#!{h}"; }}')
    time.sleep(STEP)
    close_popups(page)

def click_main_query(page):
    """点 shell #main 里的查询按钮（只读）"""
    try:
        page.evaluate('''() => {
            const btn = document.querySelector('#main input[type="submit"], #main .btn[type="submit"], #main .fn-search');
            if (btn) btn.click();
        }''')
        time.sleep(STEP)
    except Exception: pass

def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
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
        if '/App/Index' not in page.url:
            print('LOGIN FAILED - abort', flush=True)
            browser.close()
            return 1
        print('logged in ok', flush=True)
        page.wait_for_timeout(5000)
        close_popups(page)

        # —— shell 报表类：进页后点查询 ——
        for h in ['report', 'trading_backend_report', 'profit_report', 'total_report']:
            shell_hash(page, h)
            click_main_query(page)

        # —— shell 日志类 ——
        for h in ['log.memberlogin', 'log.membermanage', 'log']:
            shell_hash(page, h)

        # —— shell 账户父级（编辑弹窗数据） ——
        shell_hash(page, 'account.parent?MemberLevel=1&create_level=2&pagesize=20&gameid=2001')

        # —— iframe 内 monitor 明细 tab（注单列表） ——
        for h in ['monitor', 'stat']:
            try:
                page.evaluate(f'''() => {{
                    const f = document.getElementById('ifr_main');
                    if (f && f.contentWindow) f.contentWindow.location.hash = "#!{h}";
                }}''')
                time.sleep(STEP)
                # 注单列表 tab
                page.evaluate('''() => {
                    const f = document.getElementById('ifr_main');
                    const doc = f.contentWindow.document;
                    const tab = Array.from(doc.querySelectorAll('a')).find(a => a.textContent.indexOf('注单列表') >= 0);
                    if (tab) tab.click();
                }''')
                time.sleep(STEP)
                close_popups(page)
            except Exception as e:
                print('ifr err', h, str(e)[:60], flush=True)

        # —— 登出 ——
        try:
            page.evaluate('''() => {
                const out = document.querySelector('#btn_logout');
                if (out) out.click();
            }''')
            time.sleep(2)
            page.evaluate('''() => { document.querySelectorAll('.layui-layer-btn0').forEach(b => b.click()); }''')
            time.sleep(3)
        except Exception: pass

        browser.close()
    print('captured total:', len(saved), flush=True)
    return 0

if __name__ == '__main__':
    sys.exit(main())
