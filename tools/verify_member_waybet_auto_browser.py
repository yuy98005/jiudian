#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""D9 浏览器证据：方式投启用后自动生成联动注单并反映到列表。

只打本地仿真隔离环境。真实站已取证固定金额指定位置自动生成/跨期续投；
本证据验证本地引擎与真实前端页面的联动，未取证的高级策略语义不冒充真实站行为。
"""
import json
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

import local_sim_harness  # noqa: F401

ROOT = Path('/opt/workspaces/other-project')
OUTDIR = ROOT / 'capture-evidence' / 'local-verification' / 'member-waybet-auto-d9-browser'
OUTDIR.mkdir(parents=True, exist_ok=True)
OUT = OUTDIR / 'summary.json'
BASE = local_sim_harness.base_url('member')
STATE = local_sim_harness.STATE_PATH
BETS = local_sim_harness.BETS_PATH
state0 = STATE.read_bytes() if STATE.exists() else None
bets0 = BETS.read_bytes() if BETS.exists() else b'[]'


def login(page):
    page.goto(BASE + '/')
    page.fill('input[name=SafeCode]', 'x')
    page.eval_on_selector('form[action="/App/TestSpeed"]','f=>f.removeAttribute("target")');page.click('input[type=submit]')
    page.wait_for_timeout(500)
    if page.locator('.fn-line-type[name="0"]').count():
        page.click('.fn-line-type[name="0"]')
        page.wait_for_timeout(200)
    if page.locator('.fn-device-type[name="0"]').count():
        page.click('.fn-device-type[name="0"]')
        page.wait_for_timeout(200)
    page.locator('a.url').first.click()
    page.wait_for_timeout(700)
    page.fill('input[name=account]', 'huiyuan1111')
    page.fill('input[name=password]', 'x')
    page.click('#btn_submit')
    page.wait_for_timeout(2400)
    if page.locator('.fn-agree').count():
        for _ in range(4):
            if not page.locator('.layui-layer:visible').count():
                break
            page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True)
            page.wait_for_timeout(300)
        page.locator('.fn-agree').first.click(force=True)
        page.wait_for_timeout(2600)
    for _ in range(5):
        if not page.locator('.layui-layer:visible').count():
            break
        page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True)
        page.wait_for_timeout(300)



def ui_click(locator):
    """优先真实鼠标点击；若前端把快捷入口放在 iframe 可视裁剪区外，退化为 DOM click。

    本地仿真 iframe 的高度由上游模板内联脚本计算，偶发比 Playwright viewport 大，
    此时即使 force click 也无法取得可视坐标。DOM click 仍走页面真实 click handler/hash 路由。
    """
    try:
        locator.click(force=True)
    except Exception as e:
        if 'outside of the viewport' not in str(e):
            raise
        locator.evaluate('(el) => el.click()')

def close_layer(fr):
    for _ in range(4):
        if not fr.locator('.layui-layer:visible').count():
            break
        layer = fr.locator('.layui-layer:visible').first
        if layer.locator('.layui-layer-btn0').count():
            layer.locator('.layui-layer-btn0').first.click(force=True)
        else:
            layer.locator('.layui-layer-close').first.click(force=True)
        fr.page.wait_for_timeout(450)


def confirm_layer(fr):
    fr.locator('.layui-layer:visible .layui-layer-btn0').first.click(force=True)
    fr.page.wait_for_timeout(900)


def read_bets():
    try:
        return json.loads(BETS.read_text(encoding='utf-8'))
    except Exception:
        return []


def read_state():
    try:
        return json.loads(STATE.read_text(encoding='utf-8'))
    except Exception:
        return {}


def step(res, name, ok, detail=None):
    item = {'name': name, 'passed': bool(ok)}
    if detail is not None:
        item['detail'] = detail
    res['steps'].append(item)
    print(('PASS' if ok else 'FAIL'), name, str(detail or '')[:260], flush=True)


def main():
    res = {
        'ticket': 'D9', 'module': 'member.waybet.auto-engine.browser',
        'started': time.strftime('%Y-%m-%d %H:%M:%S'), 'base': BASE,
        'isolation': local_sim_harness.isolation_info(),
        'truth_boundary': '本地浏览器联动证据。真实站已取证固定金额指定位置会自动生成注单、跨期续投和写/List 基础契约；五类策略细节、翻倍推进、止盈止损与注单联结字段仍以本地结构推断标注。',
        'steps': [], 'passed': False,
    }
    errors = []
    waybet_api = []
    try:
        st = read_state()
        st.update({'open': True, 'paused': False, 'balance': 1000.0, 'credit': 100000.0, 'waybet': {}, 'waybet_runtime': {'progress': {}, 'evaluated': {}}})
        STATE.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding='utf-8')
        BETS.write_text('[]', encoding='utf-8')
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
            page = browser.new_context(viewport={'width': 1600, 'height': 950}).new_page()
            page.set_default_timeout(6000)
            page.on('pageerror', lambda e: errors.append(str(e)))
            def on_response(resp):
                if '/WayBet/List' in resp.url:
                    try:
                        waybet_api.append({'url': resp.url, 'status': resp.status, 'json': json.loads(resp.body().decode('utf-8', 'replace'))})
                    except Exception as e:
                        waybet_api.append({'url': resp.url, 'status': resp.status, 'body_error': repr(e)})
            page.on('response', on_response)
            login(page)
            fr = next((f for f in page.frames if f.name == 'ifr_main'), None)
            step(res, 'open_game_iframe', bool(fr), {'url': fr.url if fr else None})
            ui_click(fr.locator('.waybet-link a').first)
            page.wait_for_timeout(1800)
            step(res, 'open_waybet_list', fr.locator('#waybet').count() > 0, {'hash': fr.evaluate('location.hash')})
            ui_click(fr.locator('#waybet .fn-add').first)
            page.wait_for_timeout(1800)
            step(res, 'open_add_form', fr.locator('#add_eidt_waybet').count() > 0, {'hash': fr.evaluate('location.hash')})

            name = '自动引擎浏览器证据'
            fr.locator('input[name="1_big_small"][value="11"]').first.check(force=True)
            fr.locator('.waybet-item[index="1"] [name=SettingName]').fill(name)
            fr.locator('.waybet-item[index="1"] [name=MoneyBetList]').fill('1')
            fr.locator('.waybet-item[index="1"] [name=MaxWinMoney]').fill('0')
            fr.locator('.waybet-item[index="1"] [name=MaxLoseMoney]').fill('0')
            fr.locator('.waybet-item[index="1"] input[type=submit]').click(force=True)
            page.wait_for_timeout(1200)
            alert_text = fr.locator('.layui-layer:visible').first.inner_text() if fr.locator('.layui-layer:visible').count() else ''
            step(res, 'create_success_alert', '保存成功' in alert_text, {'alert': alert_text})
            close_layer(fr)
            page.wait_for_timeout(1500)
            row = fr.locator('#waybet tbody tr', has_text=name)
            step(res, 'list_has_created_disabled_row', row.count() > 0, {'text': row.first.inner_text() if row.count() else ''})
            row_id = row.first.get_attribute('id') if row.count() else None
            step(res, 'created_row_id', bool(row_id), {'id': row_id})

            before_count = len(read_bets())
            ui_click(row.first.locator('.fn-status'))
            page.wait_for_timeout(600)
            confirm_layer(fr)
            page.wait_for_timeout(700)
            close_layer(fr)
            page.wait_for_timeout(1800)
            row = fr.locator('#waybet tbody tr', has_text=name)
            cls = row.first.locator('.fn-status').get_attribute('class') if row.count() else ''
            step(res, 'browser_enable_click_completed', row.count() > 0 and 'waybetoff' in (cls or ''), {'class': cls})

            generated = []
            deadline = time.time() + 24
            while time.time() < deadline:
                generated = [b for b in read_bets() if int(b.get('WayBetPkId') or 0) == int(row_id or 0)]
                if generated:
                    break
                page.wait_for_timeout(1000)
            step(res, 'engine_generated_linked_bet_after_enable', len(generated) == 1, {
                'before_count': before_count,
                'generated': [{
                    'BetId': b.get('BetId'), 'BetNo': b.get('BetNo'), 'BetMoney': b.get('BetMoney'),
                    'WayBetPkId': b.get('WayBetPkId'), 'WayBetMoney': b.get('WayBetMoney'),
                    'IsWayBet': b.get('IsWayBet'), 'PeriodNo': b.get('PeriodNo'),
                } for b in generated],
            })
            if generated:
                step(res, 'generated_bet_shape', int(generated[0].get('BetNo') or 0) == 201201 and float(generated[0].get('BetMoney') or 0) == 1.0 and bool(generated[0].get('IsWayBet')), generated[0])

            first_count = len(generated)
            page.wait_for_timeout(6500)
            generated2 = [b for b in read_bets() if int(b.get('WayBetPkId') or 0) == int(row_id or 0)]
            step(res, 'same_period_idempotent_no_duplicate', len(generated2) == first_count, {'first': first_count, 'after_wait': len(generated2)})

            # 回到列表 hash，触发一次列表 API/DOM 刷新，读取浏览器可见聚合行。
            try:
                fr.evaluate('() => window.G && G.util && G.util.setHash && G.util.setHash("#!waybet")')
            except Exception:
                pass
            page.wait_for_timeout(1800)
            row = fr.locator('#waybet tbody tr', has_text=name)
            row_text = row.first.inner_text() if row.count() else ''
            step(res, 'waybet_list_shows_configured_money_not_total', row.count() > 0 and '\t1\t' in row_text.replace(' ', ''), {'row_text': row_text})
            page.screenshot(path=str(OUTDIR / 'waybet-auto-enabled-list.png'), full_page=True)
            runtime = (read_state().get('waybet_runtime') or {}).get('evaluated') or {}
            step(res, 'runtime_evaluated_once_for_current_period', len(runtime) == 1 and list(runtime.values())[0].get('created') == 1, runtime)
            browser.close()

        res['waybet_api_samples'] = waybet_api[-4:]
        res['errors'] = errors
        res['passed'] = all(x['passed'] for x in res['steps']) and not errors
    except Exception as e:
        res['exception'] = repr(e)
        res['passed'] = False
    finally:
        if state0 is not None:
            STATE.write_bytes(state0)
        BETS.write_bytes(bets0)
        OUT.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'passed': res.get('passed'), 'steps': [(x['name'], x['passed']) for x in res['steps']], 'exception': res.get('exception'), 'errors': res.get('errors')}, ensure_ascii=False, indent=2), flush=True)
    return 0 if res.get('passed') else 1


if __name__ == '__main__':
    raise SystemExit(main())
