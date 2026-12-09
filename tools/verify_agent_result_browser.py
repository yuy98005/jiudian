#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""工单 B12 浏览器验收：代理端 9 游戏开奖结果页真实渲染与 /DrawResult/GetResultList 一致。"""
import json
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

import local_sim_harness  # noqa: F401
ROOT = Path('/opt/workspaces/other-project')
OUTDIR = ROOT / 'capture-evidence/local-verification/agent-result-b12'
OUTDIR.mkdir(parents=True, exist_ok=True)
BASE = local_sim_harness.base_url('agent')
GAMES = [2001, 2002, 2003, 2102, 2103, 2202, 2203, 2300, 2301]
TYPE = {2001: 1, 2002: 1, 2003: 1, 2102: 2, 2103: 2, 2202: 3, 2203: 3, 2300: 4, 2301: 4}
BALL = {1: ('ball-pk10', 10), 2: ('ball-ssc', 5), 3: ('ball-klsf', 8), 4: ('ball-k3', 3)}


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
    page.click('#btn_submit'); page.wait_for_timeout(2400)
    if page.locator('.fn-agree').count():
        page.locator('.fn-agree').first.click(force=True); page.wait_for_timeout(900)
    for _ in range(3):
        if not page.locator('.layui-layer:visible').count():
            break
        page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True)
        page.wait_for_timeout(250)


def frame(page):
    return next((f for f in page.frames if f.name == 'ifr_main'), None)


def click_game(page, gid):
    sel = ".item[domain*='GameId=%s']" % gid
    try:
        if not page.locator(sel).first.is_visible(timeout=700):
            try:
                page.locator('.link-more').first.click(force=True, timeout=1000)
                page.wait_for_timeout(300)
            except Exception:
                pass
        page.locator(sel).first.click(force=True, timeout=2200)
        return True
    except Exception:
        return False


def dom_state(fr):
    return fr.evaluate("""()=>{
      const rows=[...document.querySelectorAll('#result tbody.hover tr')];
      const first=rows[0];
      const cells=first?[...first.cells]:[];
      const ballCell=cells[2];
      const nums=ballCell?[...ballCell.querySelectorAll('span,i')].map(el=>{
        const m=(el.className||'').match(/ball-(\\d+)/); return m?Number(m[1]):null;
      }).filter(x=>x!==null):[];
      const ballClasses=ballCell?[...ballCell.querySelectorAll('span,i')].map(el=>el.className):[];
      return {
        hash: location.hash,
        gid: window.Global?Global.GameId:null,
        row_count: rows.length,
        cells: cells.map(x=>(x.innerText||'').trim()),
        nums: nums,
        ball_classes: ballClasses,
        headers: [...document.querySelectorAll('#result .bd th')].map(x=>(x.innerText||'').trim()),
        template_error: document.body?document.body.innerText.includes('Template Error'):false,
      }
    }""")


def compare(gid, api_row, dom):
    typ = TYPE[gid]
    cls, count = BALL[typ]
    errors = []
    if str(api_row['PeriodNo']) != (dom['cells'][0] if len(dom['cells']) > 0 else ''):
        errors.append('period')
    if api_row['DrawTime'] != (dom['cells'][1] if len(dom['cells']) > 1 else ''):
        errors.append('drawtime')
    want_nums = [api_row['Ball%d' % i] for i in range(1, count + 1)]
    if dom['nums'][:count] != want_nums:
        errors.append('balls')
    if not any(cls in c for c in dom['ball_classes']):
        errors.append('ball_class')
    def cell(i):
        return dom['cells'][i] if len(dom['cells']) > i else ''
    if cell(3) != str(api_row['SumValue']): errors.append('sum')
    if cell(4) != str(api_row['BigSmall']): errors.append('bigsmall')
    if cell(5) != str(api_row['SingleDouble']): errors.append('singledouble')
    if typ == 1:
        vals=[api_row['Code%dDragonTiger' % i] for i in range(1, 6)]
        if dom['cells'][6:11] != vals: errors.append('dragon_tiger')
    elif typ == 2:
        vals=[api_row['DragonTiger'], api_row['FrontThree'], api_row['MiddleThree'], api_row['BackThree']]
        if dom['cells'][6:10] != vals: errors.append('ssc_states')
    elif typ == 3:
        if cell(6) != api_row['TailBigSmall']: errors.append('tail')
        vals=[api_row['Code%dDragonTiger' % i] for i in range(1, 5)]
        if dom['cells'][7:11] != vals: errors.append('dragon_tiger')
    elif typ == 4:
        if len(dom['cells']) < 6: errors.append('fishcrab_cell')
    return errors


def main():
    result = {'games': [], 'errors': []}
    api_responses = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
        page = browser.new_context(viewport={'width': 1650, 'height': 950}).new_page()
        page.on('pageerror', lambda e: result['errors'].append(str(e)))
        def on_response(r):
            if '/DrawResult/GetResultList' in r.url:
                try:
                    api_responses.append({'url': r.url, 'json': r.json(), 'ts': time.time()})
                except Exception as exc:
                    api_responses.append({'url': r.url, 'error': str(exc), 'ts': time.time()})
        page.on('response', on_response)
        login(page)
        page.locator('a[name=result][target=ifr_main]').first.click()
        page.wait_for_timeout(3500)

        for gid in GAMES:
            before = len(api_responses)
            clicked = click_game(page, gid)
            deadline = time.time() + 10
            fr = None
            while time.time() < deadline:
                fr = frame(page)
                if fr and 'GameId=%s' % gid in fr.url and len(api_responses) > before:
                    try:
                        if fr.locator('#result tbody.hover tr').first.count():
                            break
                    except Exception:
                        pass
                page.wait_for_timeout(180)
            page.wait_for_timeout(500)
            fr = frame(page)
            entry = {'gid': gid, 'clicked': clicked, 'passed': False}
            try:
                dom = dom_state(fr)
                api = api_responses[-1]['json'] if api_responses and 'json' in api_responses[-1] else {}
                rows = ((api.get('Data') or {}).get('Details') or [])
                api_row = rows[0] if rows else {}
                entry.update({
                    'url': fr.url, 'hash': dom['hash'], 'api_url': api_responses[-1]['url'] if api_responses else '',
                    'api_row_count': len(rows), 'dom_row_count': dom['row_count'],
                    'api_first': api_row, 'dom_first_cells': dom['cells'], 'dom_first_nums': dom['nums'],
                    'headers': dom['headers'], 'template_error': dom['template_error'],
                })
                errs = compare(gid, api_row, dom) if api_row else ['api_empty']
                if dom['row_count'] != len(rows): errs.append('row_count')
                if dom['template_error']: errs.append('template_error')
                if str(dom.get('gid')) != str(gid): errs.append('gameid')
                entry['compare_errors'] = errs
                entry['passed'] = clicked and not errs
                shot = OUTDIR / ('game%s-result.png' % gid)
                page.screenshot(path=str(shot), full_page=False)
                entry['screenshot'] = str(shot)
            except Exception as exc:
                entry['exception'] = str(exc)
                entry['passed'] = False
            result['games'].append(entry)
        browser.close()
    result['passed'] = bool(result['games']) and all(x.get('passed') for x in result['games']) and not result['errors']
    (OUTDIR / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({
        'passed': result['passed'],
        'games': [{k: x.get(k) for k in ('gid', 'passed', 'api_row_count', 'dom_row_count', 'compare_errors')} for x in result['games']],
        'errors': result['errors'][:5],
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
