#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E1 真实会员 H5 登录初始化链低频取证。

只登录一次、读取初始化响应/页面状态，不下注、不扫配置；结束登出 shell。
凭据只由 real_evidence_capture 从 secret 文件读取，脚本不打印不落盘。
"""
import json
import shutil
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

import sys
sys.path.insert(0, '/opt/workspaces/other-project/tools')
import real_evidence_capture as rec

ROOT = Path('/opt/workspaces/other-project')
OUT = ROOT / 'capture-evidence' / 'h5-login-init-e1-20261209'


def step(res, name, passed=True, **detail):
    row = {'name': name, 'passed': bool(passed)}
    row.update(detail)
    res['steps'].append(row)
    print(('PASS' if passed else 'FAIL') + ' ' + name + ' ' + json.dumps(detail, ensure_ascii=False), flush=True)


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    store = rec.EvidenceStore(OUT)
    res = {'phase': 'real_h5_login_init_e1', 'started_at': time.strftime('%Y-%m-%d %H:%M:%S'), 'passed': False, 'steps': []}
    browser = ctx = page = None
    logged = False
    try:
        with sync_playwright() as p:
            browser, ctx, page = rec.login_flow(p, store, 'member', 'h5')
            logged = '/H5/App/Index' in page.url
            step(res, 'h5_app_index_ready', logged, url=page.url)
            if not logged:
                raise RuntimeError('H5 login did not reach /H5/App/Index')

            outer = page.evaluate('''() => ({
              url: location.href,
              sid: (typeof SID !== 'undefined') ? SID : null,
              sessionid: (typeof SESSIONID !== 'undefined') ? SESSIONID : null,
              token: (window.Global && Global.TOKEN) || null,
              enable_games: (window.Global && Global.ENABLE_GAMES) || [],
              vue_game_id: (window.Vue && Vue.instance && Vue.instance.game_id) || null,
              vue_game_sid: (window.Vue && Vue.instance && Vue.instance.game_sid) || null,
              game_url: (window.Vue && Vue.instance && Vue.instance.game_url) || null,
              view_game: !!(window.Vue && Vue.instance && Vue.instance.view_game)
            })''')
            store.save_json('outer-init-state', outer)
            step(res, 'outer_enable_games', len(outer.get('enable_games') or []) == 9,
                 count=len(outer.get('enable_games') or []), game_ids=[x.get('GameId') for x in (outer.get('enable_games') or [])])
            step(res, 'outer_session_shape', bool(outer.get('sid') and outer.get('sessionid') and outer.get('token')),
                 sid=outer.get('sid'), sessionid=outer.get('sessionid'))

            fr = None
            deadline = time.time() + 20
            while time.time() < deadline:
                fr = next((f for f in page.frames if f.name == 'ifr_main'), None)
                if fr:
                    try:
                        probe = fr.evaluate('''() => ({
                          url: location.href,
                          sid: (typeof SID !== 'undefined') ? SID : null,
                          game_id: (window.Global && Global.GameId) || null,
                          game_type: (window.Global && Global.GameType) || null,
                          enable_games_count: ((window.Global && Global.ENABLE_GAMES) || []).length
                        })''')
                    except Exception:
                        probe = None
                    if probe and probe.get('game_id'):
                        break
                page.wait_for_timeout(600)
            if not fr:
                raise RuntimeError('h5 game iframe missing')
            inner = fr.evaluate('''() => ({
              url: location.href,
              sid: (typeof SID !== 'undefined') ? SID : null,
              game_id: (window.Global && Global.GameId) || null,
              game_type: (window.Global && Global.GameType) || null,
              enable_games_count: ((window.Global && Global.ENABLE_GAMES) || []).length
            })''')
            store.save_json('inner-game-init-state', inner)
            step(res, 'inner_game_session', inner.get('game_id') == 2001 and bool(inner.get('sid')), inner=inner)

            outer2 = page.evaluate('''() => (window.Vue && Vue.instance && Vue.instance.game_sid) || {}''')
            store.save_json('outer-game-sid-after-pageready', outer2)
            step(res, 'game_sid_recorded', bool(outer2.get(str(inner.get('game_id'))) or outer2.get(inner.get('game_id'))), game_sid=outer2)

            member_info = fr.evaluate('''async () => {
              const sid = (typeof SID !== 'undefined') ? SID : '';
              const r = await fetch(sid + '/Member/MemberInfo', {headers:{'X-Requested-With':'XMLHttpRequest'}});
              const text = await r.text();
              let json = null; try { json = JSON.parse(text) } catch(e) {}
              return {status:r.status, text:text, json:json};
            }''')
            store.save_json('inner-memberinfo', member_info)
            mi = (member_info.get('json') or {}).get('Data') or {}
            step(res, 'memberinfo_contract', all(k in mi for k in ('IsPaused', 'Credit', 'Balance', 'BetMoney', 'BetData')),
                 keys=sorted(mi.keys()), balance=mi.get('Balance'), credit=mi.get('Credit'))

            bet_data = fr.evaluate('''async () => {
              const sid = (typeof SID !== 'undefined') ? SID : '';
              const r = await fetch(sid + '/Bet/GetBetData', {headers:{'X-Requested-With':'XMLHttpRequest'}});
              const text = await r.text();
              let json = null; try { json = JSON.parse(text) } catch(e) {}
              return {status:r.status, text:text, json:json};
            }''')
            store.save_json('inner-getbetdata-default', bet_data)
            bd_json = bet_data.get('json') if isinstance(bet_data.get('json'), dict) else {}
            bd = bd_json.get('Data') if isinstance(bd_json.get('Data'), dict) else {}
            if bd:
                bd_ok = bool(bd.get('PeriodNo') and isinstance(bd.get('OddsDatas'), list))
                detail = {'period': bd.get('PeriodNo'), 'odds_count': len(bd.get('OddsDatas') or []), 'close': bd.get('CloseTime'), 'actual_close': bd.get('ActualCloseTime')}
            else:
                # 真实证据：未传 MarketTypeIds 时服务端返回 Status=2/Data=传入数据为空。
                bd_ok = bd_json.get('Status') == 2 and bd_json.get('Data') == '传入数据为空'
                detail = {'status': bd_json.get('Status'), 'data': bd_json.get('Data')}
            step(res, 'betdata_init_contract', bd_ok, **detail)

            res['summary'] = {
                'dologin_capture': 'maps/h5-dologin-route-response.json',
                'outer_game_count': len(outer.get('enable_games') or []),
                'inner_game_id': inner.get('game_id'),
                'memberinfo_keys': sorted(mi.keys()),
                'game_sid_keys': sorted(list(outer2.keys())) if isinstance(outer2, dict) else [],
            }
            res['passed'] = all(x['passed'] for x in res['steps'])
    except Exception as e:
        res['exception'] = repr(e)
        print('EXCEPTION ' + repr(e), flush=True)
    finally:
        try:
            if logged and page is not None:
                rec.logout(page, store)
        except Exception:
            pass
        try:
            if ctx: ctx.close()
            if browser: browser.close()
        except Exception:
            pass
        res['finished_at'] = time.strftime('%Y-%m-%d %H:%M:%S')
        store.save_json('result', res)
        (OUT / 'result.json').write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding='utf-8')
        print('RESULT ' + json.dumps({'passed': res.get('passed'), 'exception': res.get('exception'), 'steps': [(x['name'], x['passed']) for x in res['steps']]}, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
