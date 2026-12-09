#!/usr/bin/env python3
# 真实站会员 PC 视觉基线（G2）：复用 real_evidence_capture 登录骨架，单会话低频，
# 逐游戏真实点击、关弹窗、等开盘状态截图，同时抓 GetBetData/GetDrawResults/MemberInfo 供种子化。抓完登出。
import json, time, re, sys, shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
sys.path.insert(0, '/opt/workspaces/other-project/tools')
import real_evidence_capture as rec

ROOT = Path('/opt/workspaces/other-project')
OUT = ROOT / 'capture-evidence/real-member-pc-visual-g2'
if OUT.exists(): shutil.rmtree(OUT)
OUT.mkdir(parents=True, exist_ok=True)
GAMES = [2001, 2002, 2003, 2102, 2103, 2202, 2203, 2300, 2301]

captured = {}
res = {'games': {}, 'passed': False, 'errors': []}

def close_layers(page):
    for _ in range(5):
        if not page.locator('.layui-layer:visible').count(): break
        try:
            page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True)
        except Exception: pass
        page.wait_for_timeout(250)

class Store:
    def emit(self, **kw): pass
    def save_page(self, *a, **k): pass
    def save_json(self, *a, **k): pass
    def shot(self, *a, **k): pass
    def save_response(self, r, tag):
        try:
            url = r.url
            for key in ('/Bet/GetBetData', '/App/GetDrawResults', '/Member/MemberInfo', '/App/GetPersonalInfo'):
                if key in url:
                    m = re.search(r'GameId=(\d+)', url)
                    gid = m.group(1) if m else 'shell'
                    k = key.split('/')[-1]
                    try: body = r.json()
                    except Exception: continue
                    captured.setdefault(gid, {})[k] = {'ts': time.time(), 'body': body}
        except Exception: pass

store = Store()

with sync_playwright() as p:
    browser = ctx = page = None
    logged = False
    try:
        browser, ctx, page = rec.login_flow(p, store, 'member', 'pc')
        logged = 'Login' not in page.url
        res['logged_in'] = logged
        res['land_url'] = page.url
        if not logged:
            raise RuntimeError('PC login failed; aborting without retry')
        page.wait_for_timeout(2000)
        close_layers(page)
        page.screenshot(path=str(OUT / 'pc-open.png'), full_page=False)

        for gid in GAMES:
            g = {}
            try:
                sel = '#lottery_list .item[domain*="GameId=%s"]' % gid
                try:
                    if not page.locator(sel).first.is_visible():
                        page.locator('.link-more').first.hover(timeout=1500)
                        page.wait_for_timeout(300)
                except Exception:
                    try: page.locator('.link-more').first.hover(timeout=1200)
                    except Exception: pass
                try: page.locator(sel).first.click(timeout=2000)
                except Exception: page.eval_on_selector(sel, 'e=>e.click()')
                page.wait_for_timeout(2800)
                close_layers(page)
                fr = next((f for f in page.frames if f.name == 'ifr_main'), None)
                opened = False; probe = {}
                for _ in range(15):
                    if fr:
                        try:
                            probe = fr.evaluate('''()=>{
                              const items=[...document.querySelectorAll('.item')];
                              const openItems=items.filter(e=>!(e.className||'').match(/status-stop|close/)&&!(e.innerText||'').includes('封盘'));
                              return {hash:location.hash,items:items.length,openItems:openItems.length};
                            }''')
                            if probe.get('openItems', 0) > 0: opened = True; break
                        except Exception: pass
                    page.wait_for_timeout(2000)
                close_layers(page)
                fp = OUT / ('pc-game%d-open.png' % gid)
                page.screenshot(path=str(fp), full_page=False)
                g = {'screenshot': fp.name, 'opened': opened, 'probe': probe, 'capture_ts': time.time()}
            except Exception as e:
                g = {'error': repr(e)}
            res['games'][str(gid)] = g
            page.wait_for_timeout(1500)  # 低频
    except Exception as e:
        res['exception'] = repr(e)
    finally:
        try:
            if logged and page is not None: rec.logout(page, store); res['logout'] = True
        except Exception: pass
        try:
            if ctx: ctx.close()
            if browser: browser.close()
        except Exception: pass

nopen = sum(1 for v in res['games'].values() if v.get('opened'))
res['passed'] = res.get('logged_in') and nopen >= 7
(OUT / 'capture-seeds.json').write_text(json.dumps(captured, ensure_ascii=False), encoding='utf-8')
(OUT / 'result.json').write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps({'passed': res['passed'], 'logged_in': res.get('logged_in'), 'open_games': nopen,
                  'seeds_games': sorted(captured.keys()), 'exception': res.get('exception')}, ensure_ascii=False, indent=2))
