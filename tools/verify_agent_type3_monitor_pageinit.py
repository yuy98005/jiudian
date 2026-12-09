#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""A2 浏览器验收：代理 type3(2202/2203) monitor 首标签与 11 个玩法分组行数。"""
import json, time
from pathlib import Path
from playwright.sync_api import sync_playwright

import local_sim_harness  # noqa: F401
ROOT = Path('/opt/workspaces/other-project')
OUTDIR = ROOT / 'capture-evidence/local-verification/agent-type3-monitor-pageinit'
OUTDIR.mkdir(parents=True, exist_ok=True)
BASE = local_sim_harness.base_url('agent')
TABS = [
    ('zhengm', '正码', 26), ('liangm', '两面盘', 78), ('first', '第一球', 37),
    ('second', '第二球', 37), ('third', '第三球', 37), ('fourth', '第四球', 37),
    ('fifth', '第五球', 35), ('sixth', '第六球', 35), ('seventh', '第七球', 35),
    ('eighth', '第八球', 35), ('other', '其他', 6),
]


def login(page):
    page.goto(BASE + '/')
    page.fill('input[name=SafeCode]', 'x')
    page.eval_on_selector('form[action="/App/TestSpeed"]','f=>f.removeAttribute("target")');page.click('input[type=submit]')
    page.wait_for_timeout(450)
    if page.locator('.fn-line-type[name="0"]').count():
        page.click('.fn-line-type[name="0"]'); page.wait_for_timeout(220)
    if page.locator('.fn-device-type[name="0"]').count():
        page.click('.fn-device-type[name="0"]'); page.wait_for_timeout(250)
    page.locator('a.url').first.click(); page.wait_for_timeout(650)
    page.fill('input[name=account]', 'zzkk688888'); page.fill('input[name=password]', 'x')
    page.click('#btn_submit'); page.wait_for_timeout(2600)
    if page.locator('.fn-agree').count():
        page.locator('.fn-agree').first.click(force=True); page.wait_for_timeout(1500)
    for _ in range(4):
        if not page.locator('.layui-layer:visible').count():
            break
        page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True)
        page.wait_for_timeout(250)


def frame(page):
    return next((f for f in page.frames if f.name == 'ifr_main'), None)


def click_game(page, gid):
    sel = ".item[domain*='GameId=%s']" % gid
    if not page.locator(sel).first.is_visible(timeout=700):
        try:
            page.locator('.link-more').first.click(force=True, timeout=900)
            page.wait_for_timeout(300)
        except Exception:
            pass
    page.locator(sel).first.click(force=True, timeout=2500)


def wait_game_ready(page, gid, timeout=14):
    end = time.time() + timeout
    while time.time() < end:
        fr = frame(page)
        if fr:
            try:
                if str(fr.evaluate('window.Global && Global.GameId')) == str(gid) and fr.locator('.subnav a.item').count() > 0:
                    return fr
            except Exception:
                pass
        page.wait_for_timeout(300)
    return frame(page)


def state(fr):
    return fr.evaluate("""()=>{
      const rows=[...document.querySelectorAll('tr[name=betno]')];
      const navs=[...document.querySelectorAll('.subnav a.item')].map((a,i)=>({i,text:(a.innerText||'').trim().split('\\n')[0],on:a.classList.contains('on')}));
      return {gid: window.Global?Global.GameId:null, gtype: window.Global?Global.GameType:null,
        row_count: rows.length, unknown_count: rows.filter(r=>!((window.G&&G.betnoMapping)||{})[r.id]).length,
        navs, hash: location.hash, template_error: document.body?document.body.innerText.includes('Template Error'):false,
        stat_names: [...document.querySelectorAll('#bd_totalcountdata tbody a')].map(a=>(a.innerText||'').trim()).slice(0,18)};
    }""")


def wait_rows(fr, expected, timeout=7):
    end = time.time() + timeout
    st = state(fr)
    while time.time() < end:
        try:
            st = state(fr)
            if st['row_count'] == expected:
                return st
        except Exception:
            pass
        time.sleep(0.3)
    return st


def main():
    result = {'games': [], 'errors': [], 'api_calls': []}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
        page = browser.new_context(viewport={'width': 1650, 'height': 950}).new_page()
        page.on('pageerror', lambda e: result['errors'].append(str(e)))
        page.on('response', lambda r: result['api_calls'].append({'url': r.url, 'status': r.status}) if '/Monitor/GetPage' in r.url else None)
        login(page)
        try:
            page.locator('text=即时注单').first.click(timeout=1800)
            page.wait_for_timeout(1300)
        except Exception:
            pass
        for gid in (2202, 2203):
            click_game(page, gid)
            fr = wait_game_ready(page, gid)
            game_result = {'game': gid, 'tabs': [], 'passed': False}
            if not fr:
                game_result['error'] = 'ifr_main missing'
                result['games'].append(game_result)
                continue
            for idx, (key, label, expected) in enumerate(TABS):
                try:
                    navs = fr.locator('.subnav a.item')
                    if navs.count() != len(TABS):
                        raise RuntimeError('nav count %s' % navs.count())
                    navs.nth(idx).click(force=True)
                    page.wait_for_timeout(500)
                    st = wait_rows(fr, expected)
                    active = next((n for n in st['navs'] if n['on']), {})
                    checks = {
                        'rows': st['row_count'] == expected,
                        'active_label': active.get('text') == label,
                        'nav_count': len(st['navs']) == len(TABS),
                        'unknown_zero': st['unknown_count'] == 0,
                        'no_template_error': not st['template_error'],
                        'game_id': str(st['gid']) == str(gid),
                    }
                    tab = {'key': key, 'label': label, 'expected_rows': expected, 'actual_rows': st['row_count'],
                           'active': active, 'checks': checks, 'hash': st['hash'],
                           'passed': all(checks.values())}
                    if idx == 0:
                        tab['first_tab_evidence'] = {'active_text': active.get('text'), 'rows': st['row_count'], 'stat_names': st['stat_names'][:8]}
                        try:
                            fr.screenshot(path=str(OUTDIR / ('game%s-zhengm.png' % gid)))
                        except Exception:
                            pass
                    game_result['tabs'].append(tab)
                    page.wait_for_timeout(220)
                except Exception as exc:
                    game_result['tabs'].append({'key': key, 'label': label, 'expected_rows': expected, 'passed': False, 'error': str(exc)})
            game_result['passed'] = bool(game_result['tabs']) and all(t.get('passed') for t in game_result['tabs'])
            result['games'].append(game_result)
        browser.close()
    result['passed'] = len(result['games']) == 2 and all(g.get('passed') for g in result['games']) and not result['errors']
    (OUTDIR / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({
        'passed': result['passed'],
        'games': [{'game': g['game'], 'passed': g.get('passed'), 'tabs': [(t.get('key'), t.get('actual_rows'), t.get('passed')) for t in g.get('tabs', [])]} for g in result['games']],
        'errors': result['errors'][:5],
        'evidence': str(OUTDIR / 'result.json'),
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
