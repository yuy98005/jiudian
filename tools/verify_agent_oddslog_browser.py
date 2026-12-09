#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""代理端 B11 oddslog 浏览器闭环：空态渲染 → monitor 真实点击调赔 → 调赔记录回读上屏。"""
import json
import os
import sys
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

import local_sim_harness  # noqa: F401
ROOT = Path('/opt/workspaces/other-project')
OUTDIR = ROOT / 'capture-evidence/local-verification/agent-oddslog-b11'
OUTDIR.mkdir(parents=True, exist_ok=True)
BASE = local_sim_harness.base_url('agent')


def login(page):
    page.goto(BASE + '/')
    page.fill('input[name=SafeCode]', 'x')
    page.eval_on_selector('form[action="/App/TestSpeed"]','f=>f.removeAttribute("target")');page.click('input[type=submit]')
    page.wait_for_timeout(500)
    if page.locator('.fn-line-type[name="0"]').count():
        page.click('.fn-line-type[name="0"]'); page.wait_for_timeout(250)
    if page.locator('.fn-device-type[name="0"]').count():
        page.click('.fn-device-type[name="0"]'); page.wait_for_timeout(250)
    page.locator('a.url').first.click(); page.wait_for_timeout(700)
    page.fill('input[name=account]', 'zzkk688888'); page.fill('input[name=password]', 'x')
    page.click('#btn_submit'); page.wait_for_timeout(2800)
    if page.locator('.fn-agree').count():
        page.locator('.fn-agree').first.click(force=True); page.wait_for_timeout(1800)
    for _ in range(4):
        if not page.locator('.layui-layer:visible').count():
            break
        page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True)
        page.wait_for_timeout(300)


def game_frame(page):
    return next((f for f in page.frames if f.name == 'ifr_main'), None)


def click_shell_menu(page, text):
    page.locator('#nav a', has_text=text).first.click()
    page.wait_for_timeout(2200)


def oddslog_state(fr):
    return fr.evaluate("""() => {
      const q=(s)=>document.querySelector(s);
      const qa=(s)=>[...document.querySelectorAll(s)];
      return {
        hash: location.hash,
        has_module: !!q('#oddslog'),
        record_options: qa('#RecordType option').map(o=>({value:o.value,text:o.textContent.trim()})),
        date: (q('#Date')||{}).value || '',
        period: (q('#PeriodId')||{}).value || '',
        market_count: qa('#MarketType option').length,
        first_markets: qa('#MarketType option').slice(0,5).map(o=>({value:o.value,text:o.textContent.trim()})),
        headers: qa('#LogContainer thead th').map(x=>x.textContent.trim()),
        body_text: (q('#LogContainer tbody')||{innerText:''}).innerText.trim(),
        row_cells: qa('#LogContainer tbody tr').map(tr=>[...tr.querySelectorAll('td')].map(td=>td.textContent.trim())),
        recordcount: (q('#pager .recordcount')||{}).textContent || '',
        pagecount: (q('#pager .pagecount')||{}).textContent || '',
        template_error: document.body.innerText.includes('Template Error'),
      }
    }""")


def main():
    sys.path.insert(0, str(ROOT / 'shared'))
    import sim
    state_backup = open(sim.STATE_FILE, 'rb').read()
    # 从干净状态开始，避免历史本地实验数据污染空/有数据判定。
    st = sim._state()
    st['adjust'] = {}
    st['odds_adjust_logs'] = []
    sim._save_json(sim.STATE_FILE, st)

    result = {'steps': [], 'api_calls': [], 'errors': [], 'external_resource_noise': [], 'passed': False}
    def step(name, ok, detail=None):
        result['steps'].append({'name': name, 'passed': bool(ok), 'detail': detail})

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
            ctx = browser.new_context(viewport={'width': 1650, 'height': 950})
            page = ctx.new_page()
            page.on('pageerror', lambda e: result['errors'].append(str(e)))
            def on_console(m):
                if m.type != 'error':
                    return
                # 登录/测速页仍引用公网测速域名；离线环境 DNS noise 不属于本地 oddslog 缺陷。
                if 'ERR_NAME_NOT_RESOLVED' in m.text:
                    result['external_resource_noise'].append(m.text)
                else:
                    result['errors'].append('console:' + m.text)
            page.on('console', on_console)
            def on_response(r):
                if any(x in r.url for x in ('/SystemLog/', '/systemLog/', '/Monitor/UpdateOdds')):
                    result['api_calls'].append({'url': r.url, 'status': r.status, 'method': r.request.method})
            page.on('response', on_response)

            login(page)
            click_shell_menu(page, '调赔记录')
            fr = game_frame(page)
            if not fr:
                raise RuntimeError('ifr_main missing')
            fr.wait_for_selector('#oddslog', timeout=8000)
            empty = oddslog_state(fr)
            empty_ok = (
                empty['has_module'] and empty['record_options'] == [{'value': '10', 'text': '调赔记录'}]
                and empty['headers'] == ['日期/时间', '期数', '盘口归属', '操作者名称', '投注选项', '盘口', '变动值']
                and '暂无数据!' in empty['body_text'] and empty['recordcount'] == '0'
                and empty['market_count'] >= 39 and not empty['template_error']
            )
            step('empty_state_rendered', empty_ok, empty)
            try:
                page.screenshot(path=str(OUTDIR / 'oddslog-empty.png'), full_page=True)
                (OUTDIR / 'oddslog-empty.frame.html').write_text(fr.content(), encoding='utf-8')
            except Exception as e:
                result['errors'].append('empty evidence capture failed: %r' % e)

            click_shell_menu(page, '即时注单')
            fr = game_frame(page)
            fr.wait_for_selector('tr[name=betno]', timeout=8000)
            period = fr.evaluate("() => (document.getElementById('PeriodId')||{}).innerText || ''")
            before = fr.evaluate("""() => {
              const tr=document.querySelector('tr[name=betno][id="200201"]');
              const cell=tr && tr.querySelector('.Odds');
              return cell ? cell.textContent.trim() : '';
            }""")
            step('monitor_adjust_target_present', bool(period and before), {'period': period, 'before': before, 'betno': '200201'})

            before_calls = len(result['api_calls'])
            target = fr.locator('tr[name=betno][id="200201"] a.ico-oddsup').first
            target.click(force=True)
            page.wait_for_timeout(2200)
            update_calls = [x for x in result['api_calls'][before_calls:] if '/Monitor/UpdateOdds' in x['url'] and x['method'] == 'POST']
            after = fr.evaluate("""() => {
              const tr=document.querySelector('tr[name=betno][id="200201"]');
              const cell=tr && tr.querySelector('.Odds');
              return cell ? cell.textContent.trim() : '';
            }""")
            try:
                expected_after = round(float(before) + 0.005, 4)
                odds_changed = abs(float(after) - expected_after) < 0.000051
            except Exception:
                expected_after = None
                odds_changed = False
            step('browser_click_updateodds_posted', bool(update_calls), {'calls': update_calls})
            step('monitor_odds_changed', odds_changed, {'before': before, 'after': after, 'expected_after': expected_after})

            click_shell_menu(page, '调赔记录')
            fr = game_frame(page)
            fr.wait_for_selector('#oddslog', timeout=8000)
            page.wait_for_timeout(700)
            filled = oddslog_state(fr)
            first_row = filled['row_cells'][0] if filled['row_cells'] else []
            filled_ok = (
                filled['recordcount'] == '1' and '暂无数据!' not in filled['body_text']
                and len(first_row) == 7 and '冠亚大' in first_row[4]
                and first_row[5] == 'A' and first_row[6].startswith('0.005')
                and filled['headers'] == ['日期/时间', '期数', '盘口归属', '操作者名称', '投注选项', '盘口', '变动值']
                and not filled['template_error']
            )
            step('filled_state_record_on_screen', filled_ok, {'state': filled, 'first_row': first_row})
            try:
                page.screenshot(path=str(OUTDIR / 'oddslog-filled.png'), full_page=True)
                (OUTDIR / 'oddslog-filled.frame.html').write_text(fr.content(), encoding='utf-8')
            except Exception as e:
                result['errors'].append('filled evidence capture failed: %r' % e)
            browser.close()

        # 写接口响应契约另存证据；浏览器 POST 已经真实发生，这里不重复触发写操作。
        result['expected_updateodds_response_shape'] = {'Status': 1, 'Data': '调赔成功'}
    except Exception as e:
        result['exception'] = repr(e)
    finally:
        tmp = sim.STATE_FILE + '.restoretmp'
        with open(tmp, 'wb') as f:
            f.write(state_backup)
        os.replace(tmp, sim.STATE_FILE)

    result['passed'] = bool(result['steps']) and all(x['passed'] for x in result['steps']) and not result['errors'] and 'exception' not in result
    (OUTDIR / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({
        'passed': result['passed'],
        'steps': [(x['name'], x['passed']) for x in result['steps']],
        'errors': result['errors'],
        'exception': result.get('exception'),
        'out': str(OUTDIR / 'result.json'),
    }, ensure_ascii=False, indent=2))
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
