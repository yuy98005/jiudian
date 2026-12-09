#!/usr/bin/env python3
"""接口补录 v3：登录后在 shell/iframe 页面上下文直接 fetch 接口，绕过 UI 弹窗。只读。"""
import json, os, re, sys, time, urllib.parse
from pathlib import Path
from playwright.sync_api import sync_playwright

OUT = Path('/opt/workspaces/other-project/daxin-frontend/mock/data')
ENTRY = 'https://kkf2258.net'
SAFE, ACCOUNT, PASSWORD = os.environ.get('MIRROR_SAFE_CODE'), os.environ.get('MIRROR_ACCOUNT'), os.environ.get('MIRROR_PASSWORD')

def sanitize(obj):
    if isinstance(obj, dict): return {k: sanitize(v) for k, v in obj.items()}
    if isinstance(obj, list): return [sanitize(x) for x in obj]
    if isinstance(obj, str):
        return re.sub(r'\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b', '0.0.0.0', obj)
    return obj

def save(path, body):
    fp = OUT / (path + '.json')
    if fp.exists(): return False
    fp.parent.mkdir(parents=True, exist_ok=True)
    fp.write_text(json.dumps(sanitize(body), ensure_ascii=False, indent=1), encoding='utf-8')
    print('CAPTURED', path, flush=True)
    return True

GAME_APIS = [
    'Monitor/GetPageInit', 'Monitor/GetBetList', 'Monitor/GetRealBetList',
    'Monitor/GetQuickOdds', 'Monitor/GetSellOddsAndWater',
    'Stat/GetBetData', 'Stat/SellDetailInitial',
    'DrawResult/GetResultList',
    'Member/GetMemberList', 'Member/GetMemberSecurityInfo', 'Member/GetPersonalSettingInfo',
    'SettingBasic/GetBasicSetting', 'SettingBetLimit/GetSetting', 'SettingExtra/GetExtraSetting',
    'SettingOddsWater/GetSettingOdds', 'SettingSell/GetSettingSellData',
    'SettingOddsReduce/GetSettingOddsReduce', 'SettingOddsReduce/GetSettingOddsAutoReduce',
    'SettingSubCompanyOddsReduce/GetSubCompanySettingOddsReduce',
    'App/GetPackageBets', 'App/Rule',
]
SHELL_APIS = [
    'Report/GetReportLimitDays', 'TradingBackendReport/GetInit', 'ProfitReport/GetInit',
    'Member/GetLoginLog', 'Member/GetManageLog',
]

def fetch_in(frame, apis, tag):
    for api in apis:
        try:
            r = frame.evaluate('''async (api) => {
                try {
                    const base = location.pathname.replace(/\\/[^/]*$/, '/');
                    const resp = await fetch(base + api + '?_=' + Date.now(), {headers: {'X-Requested-With':'XMLHttpRequest'}});
                    const text = await resp.text();
                    try { return {ok: true, json: JSON.parse(text)}; } catch(e) { return {ok: false, ct: resp.headers.get('content-type'), head: text.slice(0, 120)}; }
                } catch(e) { return {ok: false, err: String(e)}; }
            }''', api)
            j = r.get('json')
            if r.get('ok') and isinstance(j, dict) and j.get('Status') == 1:
                save(api, j)
            elif isinstance(j, dict):
                print(' ', tag, api, 'status', j.get('Status'), str(j.get('Message') or j.get('Data') or '')[:60], flush=True)
            else:
                print(' ', tag, api, 'non-json', str(r)[:90], flush=True)
            time.sleep(1.2)
        except Exception as e:
            print(' ', tag, api, 'eval err', str(e)[:80], flush=True)

def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        mobile = browser.new_context(user_agent='Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1', ignore_https_errors=True)
        pg = mobile.new_page()
        pg.goto(ENTRY, wait_until='domcontentloaded', timeout=30000)
        pg.locator('input[name="SafeCode"]').fill(SAFE)
        pg.evaluate('() => { const f=document.querySelector("form"); if (f) f.target="_self"; }')
        time.sleep(3)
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
        page.goto(login_url, wait_until='domcontentloaded', timeout=30000)
        page.locator('input[name="account"]').fill(ACCOUNT)
        page.locator('input[name="password"]').fill(PASSWORD)
        time.sleep(3)
        page.locator('#btn_submit').click()
        page.wait_for_timeout(9000)
        print('logged:', page.url[:70], flush=True)
        time.sleep(3)

        frames = page.frames
        print('frames:', len(frames), flush=True)
        main_frame = page.main_frame
        # shell APIs from main frame
        fetch_in(main_frame, SHELL_APIS, 'shell')
        # game iframe frames (2001 host)
        for fr in frames:
            if fr != main_frame and 'GameId' in (fr.url or '') or (fr != main_frame and '/App/Index' in (fr.url or '') and fr != main_frame):
                print('game frame:', fr.url[:70], flush=True)
                fetch_in(fr, GAME_APIS, 'game')
        browser.close()
    return 0

if __name__ == '__main__':
    sys.exit(main())
