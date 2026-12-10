#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""批次7：会员 PC 子页面真实视觉基线（方式投/冠亚军组合/鱼虾蟹/整合盘）。
单会话、低频、只读（不建方案不下注）、抓完登出。
取证目标：
  - 2001 冠亚军组合(guany) tab 截图+GetBetData
  - 2300 整合盘(zhengh)+鱼虾蟹(yuxx) tab 截图+GetBetData
  - 4 族代表游戏方式投列表空态截图
"""
import json, time, re, sys, shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
sys.path.insert(0, '/opt/workspaces/other-project/tools')
import real_evidence_capture as rec

ROOT = Path('/opt/workspaces/other-project')
OUT = ROOT / 'capture-evidence/member-subpages-b7-20261210'
if OUT.exists(): shutil.rmtree(OUT)
OUT.mkdir(parents=True, exist_ok=True)

captured = {}
res = {'steps': [], 'passed': False}

def step(name, ok, extra=None):
    res['steps'].append({'name': name, 'passed': bool(ok), 'detail': extra})
    print(name, 'OK' if ok else 'FAIL', str(extra or '')[:100], flush=True)

class Store:
    def emit(self, **kw): pass
    def save_page(self, *a, **k): pass
    def save_json(self, *a, **k): pass
    def shot(self, *a, **k): pass
    def save_response(self, r, tag):
        try:
            if '/Bet/GetBetData' in r.url or '/WayBet/' in r.url:
                try: body = r.json()
                except Exception: return
                key = '%s_%s' % (r.url.split('?')[0].rstrip('/').split('/')[-1], re.search(r'link=(\w+)', r.url).group(1) if re.search(r'link=(\w+)', r.url) else 'x')
                import hashlib
                sha = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()[:12]
                fp = OUT / ('api-%s-%s.json' % (key, sha))
                if not fp.exists():
                    fp.write_text(json.dumps({'url': r.url[:160], 'body': body}, ensure_ascii=False, indent=1), encoding='utf-8')
        except Exception: pass

store = Store()

def close_layers(page):
    for _ in range(4):
        if not page.locator('.layui-layer:visible').count(): break
        try:
            page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True)
        except Exception: pass
        page.wait_for_timeout(300)

def switch_game(page, gid):
    sel = '#lottery_list .item[domain*="GameId=%s"]' % gid
    try:
        if not page.locator(sel).first.is_visible():
            page.locator('.link-more').first.hover(timeout=1500)
            page.wait_for_timeout(400)
    except Exception:
        try: page.locator('.link-more').first.hover(timeout=1200)
        except Exception: pass
    try: page.locator(sel).first.click(timeout=2500)
    except Exception: page.eval_on_selector(sel, 'e=>e.click()')
    page.wait_for_timeout(3500)
    close_layers(page)
    return next((f for f in page.frames if f.name == 'ifr_main'), None)

with sync_playwright() as p:
    browser = ctx = page = None
    logged = False
    try:
        browser, ctx, page = rec.login_flow(p, store, 'member', 'pc')
        logged = 'Login' not in page.url
        step('login', logged, page.url[:80])
        if not logged:
            raise RuntimeError('login failed; no retry per discipline')
        page.wait_for_timeout(2500)
        close_layers(page)

        # 1) 2001 冠亚军组合
        fr = switch_game(page, 2001)
        if fr:
            try:
                loc = fr.locator('#nav a[name="guany"]')
                if loc.count():
                    loc.first.click(timeout=3000)
                    page.wait_for_timeout(3000)
                    page.screenshot(path=str(OUT / 'real-2001-guany.png'), full_page=True)
                    rows = fr.evaluate('document.querySelectorAll("#bet tr[item]").length')
                    step('2001_guany', rows > 0, {'rows': rows})
                else:
                    step('2001_guany', False, 'nav entry missing')
            except Exception as e:
                step('2001_guany', False, repr(e)[:100])
            time.sleep(2)
            # 方式投列表
            try:
                fr.locator('.waybet-link a').first.click(force=True)
                page.wait_for_timeout(2500)
                page.screenshot(path=str(OUT / 'real-2001-waybet.png'), full_page=True)
                has = fr.evaluate('document.querySelector("#waybet") !== null')
                txt = fr.evaluate('(document.querySelector("#waybet")||{innerText:""}).innerText.slice(0,120)') if has else ''
                step('2001_waybet', has, {'text': txt[:60]})
                fr.evaluate('history.back()')
                page.wait_for_timeout(1500)
            except Exception as e:
                step('2001_waybet', False, repr(e)[:100])
        time.sleep(2.5)

        # 2) 2300 整合盘+鱼虾蟹+方式投
        fr = switch_game(page, 2300)
        if fr:
            for link in ('zhengh', 'yuxx'):
                try:
                    loc = fr.locator('#nav a[name="%s"]' % link)
                    if loc.count():
                        loc.first.click(timeout=3000)
                        page.wait_for_timeout(3000)
                        page.screenshot(path=str(OUT / ('real-2300-%s.png' % link)), full_page=True)
                        rows = fr.evaluate('document.querySelectorAll("#bet tr[item], #bet .item").length')
                        step('2300_%s' % link, rows > 0, {'rows': rows})
                    else:
                        step('2300_%s' % link, False, 'nav entry missing')
                except Exception as e:
                    step('2300_%s' % link, False, repr(e)[:100])
                time.sleep(2)
            try:
                fr.locator('.waybet-link a').first.click(force=True)
                page.wait_for_timeout(2500)
                page.screenshot(path=str(OUT / 'real-2300-waybet.png'), full_page=True)
                has = fr.evaluate('document.querySelector("#waybet") !== null')
                step('2300_waybet', has)
                fr.evaluate('history.back()')
                page.wait_for_timeout(1500)
            except Exception as e:
                step('2300_waybet', False, repr(e)[:100])
        time.sleep(2.5)

        # 3) 2102/2202 方式投列表（补全 4 族）
        for gid in (2102, 2202):
            fr = switch_game(page, gid)
            if fr:
                try:
                    fr.locator('.waybet-link a').first.click(force=True)
                    page.wait_for_timeout(2500)
                    page.screenshot(path=str(OUT / ('real-%d-waybet.png' % gid)), full_page=True)
                    has = fr.evaluate('document.querySelector("#waybet") !== null')
                    step('%d_waybet' % gid, has)
                except Exception as e:
                    step('%d_waybet' % gid, False, repr(e)[:100])
            time.sleep(2.5)
    except Exception as e:
        res['exception'] = repr(e)
        print('FATAL', repr(e)[:150], flush=True)
    finally:
        try:
            if logged and page is not None: rec.logout(page, store); step('logout', True)
        except Exception: pass
        try:
            if ctx: ctx.close()
            if browser: browser.close()
        except Exception: pass

res['passed'] = all(s['passed'] for s in res['steps'] if s['name'] not in ('logout',))
(OUT / 'result.json').write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps({'passed': res['passed'], 'steps': len(res['steps'])}))
