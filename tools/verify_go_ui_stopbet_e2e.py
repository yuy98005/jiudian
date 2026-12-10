#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""端到端：代理 UI 停押 → Go 下注拒单 → UI 恢复 → Go 下注成功。

真实链路：
1. 浏览器登录代理端 → 即时注单 → 点 #quickclose（快速关盘）
2. 检查 Go game_controls.is_open=false
3. 会员 Go /Bet/DoBet → 应被拒（该游戏已人工收盘）
4. 代理点 #quickopen（恢复）
5. 检查 Go game_controls.is_open=true
6. 会员 Go /Bet/DoBet → 应成功（扣款）
7. 恢复现场
"""
import json, subprocess, sys, time
from pathlib import Path
import urllib.request
from playwright.sync_api import sync_playwright

ROOT = Path('/opt/workspaces/other-project')
OUTDIR = ROOT / 'capture-evidence/local-verification/go-ui-stopbet-e2e'
OUTDIR.mkdir(parents=True, exist_ok=True)
AGENT = 'http://127.0.0.1:18083'
GO = 'http://127.0.0.1:19000'
GAME_ID = 2001
BET_NO = 200201
BET_MONEY = 2
ODDS = 2.1982


def load_env():
    env = {}
    for line in Path('/opt/ops/secrets/daxin.env').read_text(encoding='utf-8').splitlines():
        if '=' in line and not line.startswith('#'):
            k, v = line.split('=', 1)
            env[k.strip()] = v.strip()
    return env


ENV = load_env()


def go_api(method, path, token=None, body=None):
    headers = {'Content-Type': 'application/json'}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(GO + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode())
        except Exception:
            return e.code, {}


def psql(sql):
    r = subprocess.run(['sudo', '-u', 'postgres', 'psql', '-d', 'daxin', '-t', '-A', '-c', sql],
                       capture_output=True, text=True, timeout=15)
    return r.stdout.strip()


def go_open():
    return psql("SELECT is_open FROM game_controls WHERE game_id=%d;" % GAME_ID).strip().lower() == 't'


def st(steps, name, ok, **detail):
    d = {'name': name, 'passed': bool(ok)}
    d.update(detail)
    steps.append(d)
    print(('PASS' if ok else 'FAIL'), name, json.dumps(detail, ensure_ascii=False)[:300], flush=True)


def agent_login(page):
    page.goto(AGENT + '/')
    page.fill('input[name=SafeCode]', 'x')
    page.eval_on_selector('form[action="/App/TestSpeed"]', 'f=>f.removeAttribute("target")')
    page.click('input[type=submit]')
    page.wait_for_timeout(800)
    # 代理端选 name=1（代理线路，18083）；name=0 是会员线路。
    if page.locator('.fn-line-type[name="1"]').count():
        page.click('.fn-line-type[name="1"]')
        page.wait_for_timeout(1200)
    if page.locator('.fn-device-type[name="0"]').count():
        page.click('.fn-device-type[name="0"]')
        page.wait_for_timeout(900)
    page.wait_for_selector('a.url', timeout=15000)
    page.locator('a.url').first.click()
    page.wait_for_timeout(900)
    page.fill('input[name=account]', 'zzkk688888')
    page.fill('input[name=password]', 'x')
    page.click('#btn_submit')
    page.wait_for_timeout(2500)
    for _ in range(4):
        if not page.locator('.layui-layer:visible').count():
            break
        page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True)
        page.wait_for_timeout(300)


def main():
    result = {'passed': False, 'steps': [], 'game_id': GAME_ID}
    original_open = go_open()
    token = None
    try:
        status, login = go_api('POST', '/api/auth/login', body={'account': 'huiyuan1111', 'password': ENV.get('DAXIN_SIM_MEMBER_PASSWORD', '')})
        token = ((login or {}).get('Data') or {}).get('Token')
        st(result['steps'], 'go_login', bool(token))

        with sync_playwright() as p:
            br = p.chromium.launch(headless=True, args=['--no-sandbox'])
            page = br.new_context(viewport={'width': 1600, 'height': 950}).new_page()
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)[:200]))
            agent_login(page)
            # 进入即时注单
            try:
                page.locator('text=即时注单').first.click(timeout=3000)
                page.wait_for_timeout(2500)
            except Exception as e:
                st(result['steps'], 'agent_monitor_entry', False, error=repr(e)[:150])
            fr = next((f for f in page.frames if f.name == 'ifr_main'), None)
            st(result['steps'], 'agent_monitor_frame', bool(fr), url=(fr.url if fr else None))
            if not fr:
                raise RuntimeError('no agent monitor frame')
            # 真实站 App/Status 抓取与本地模板都没有 #quickclose 按钮（已核对）；
            # 用代理端会话内 fetch 触发 /Period/FastClose，仍是真实代理请求路径。
            st(result['steps'], 'go_before_ui_stop', go_open(), is_open=go_open())

            def agent_fetch(path):
                js = "async (path) => { const sid = (typeof SESSIONID !== 'undefined') ? SESSIONID : ''; " \
                     "const r = await fetch(sid + path, {method: 'POST', headers: {'X-Requested-With': 'XMLHttpRequest'}}); " \
                     "const t = await r.text(); try { return {status: r.status, json: JSON.parse(t)}; } " \
                     "catch(e) { return {status: r.status, text: t.slice(0,200)}; } }"
                return fr.evaluate(js, path)

            r_close = agent_fetch('/Period/FastClose')
            page.wait_for_timeout(2000)
            closed = not go_open()
            st(result['steps'], 'agent_session_stopclose_syncs_go', closed,
               agent_response=r_close.get('json'), go_is_open=go_open(), frame_url=fr.url)
            page.screenshot(path=str(OUTDIR / 'agent-after-close.png'), full_page=True)

            # Go 下注应被拒
            status, cur = go_api('GET', '/api/draw/current?game_id=%d' % GAME_ID, token=token)
            cur_data = (cur or {}).get('Data') or {}
            period_no = cur_data.get('PeriodNo')
            bal_raw = psql("SELECT balance FROM accounts WHERE member_id=4327489;")
            bal_before = float(bal_raw or 0)
            status, resp = go_api('POST', '/Bet/DoBet', token=token, body={
                'gameId': GAME_ID, 'periodNo': period_no,
                'betItems': [{'betNo': BET_NO, 'betNoFullName': '冠亚和 大', 'odds': ODDS, 'betMoney': BET_MONEY}],
            })
            msg = str((resp or {}).get('Data') or '')
            bal_after = float(psql("SELECT balance FROM accounts WHERE member_id=4327489;") or 0)
            st(result['steps'], 'go_rejects_after_ui_stop',
               (resp or {}).get('Status') == 2 and '人工收盘' in msg and abs(bal_after - bal_before) < 0.001,
               status=(resp or {}).get('Status'), message=msg[:120], before=bal_before, after=bal_after)

            # 恢复
            r_open = agent_fetch('/Period/FastOpen')
            page.wait_for_timeout(2000)
            st(result['steps'], 'agent_session_open_syncs_go', go_open(),
               agent_response=r_open.get('json'), go_is_open=go_open())
            page.screenshot(path=str(OUTDIR / 'agent-after-open.png'), full_page=True)
            br.close()

        # 恢复后 Go 下注应成功（等开盘）
        status, cur2 = go_api('GET', '/api/draw/current?game_id=%d' % GAME_ID, token=token)
        cur2_data = (cur2 or {}).get('Data') or {}
        period2 = cur2_data.get('PeriodNo')
        if cur2_data.get('IsClosed'):
            for _ in range(30):
                time.sleep(3)
                status, cur2 = go_api('GET', '/api/draw/current?game_id=%d' % GAME_ID, token=token)
                cur2_data = (cur2 or {}).get('Data') or {}
                if cur2_data.get('PeriodNo') and not cur2_data.get('IsClosed'):
                    period2 = cur2_data.get('PeriodNo')
                    break
        status, resp2 = go_api('POST', '/Bet/DoBet', token=token, body={
            'gameId': GAME_ID, 'periodNo': period2,
            'betItems': [{'betNo': BET_NO, 'betNoFullName': '冠亚和 大', 'odds': ODDS, 'betMoney': BET_MONEY}],
        })
        bal_after_bet = float(psql("SELECT balance FROM accounts WHERE member_id=4327489;") or 0)
        st(result['steps'], 'go_bet_succeeds_after_ui_open',
           (resp2 or {}).get('Status') == 1 and abs((bal_before - BET_MONEY) - bal_after_bet) < 0.001,
           status=(resp2 or {}).get('Status'), period=period2, before=bal_before, after=bal_after_bet)
    except Exception as e:
        result['exception'] = repr(e)
        print('EXCEPTION', repr(e), flush=True)
    finally:
        # 恢复原状态
        psql("UPDATE game_controls SET is_open=%s, updated_by='devin-ui-e2e', reason='restore' WHERE game_id=%d;"
             % ('true' if original_open else 'false', GAME_ID))
        result['restored_is_open'] = go_open()
    result['passed'] = all(x['passed'] for x in result['steps']) and not result.get('exception')
    (OUTDIR / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'passed': result['passed'],
                      'steps': [(x['name'], x['passed']) for x in result['steps']],
                      'exception': result.get('exception'),
                      'restored_is_open': result.get('restored_is_open')}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
