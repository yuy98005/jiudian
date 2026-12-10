#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""会员 H5 指定游戏下注验收（参数化版）。

用法: python3 tools/verify_h5_dobet_game.py <game_id>

真实执行：H5 登录 → picker 切到指定游戏 → 选赔率 → 底栏投注 →
弹层填金额 → 提交 → 核对 DoBet 合约/余额/未结明细/PC 注单/代理监控。
失败记录真实原因，不虚构通过。
"""
import json, sys, time, urllib.parse
from pathlib import Path
from playwright.sync_api import sync_playwright
sys.path.insert(0, '/opt/workspaces/other-project/tools')
import verify_member_dobet_crossend_browser as pc
import local_sim_harness
import verify_game_pages_runtime as V
import verify_h5_e2e4 as E4
import sim

ROOT = Path('/opt/workspaces/other-project')
GAME_ID = int(sys.argv[1]) if len(sys.argv) > 1 else 2001
OUTDIR = ROOT / ('capture-evidence/local-verification/h5-dobet-game-%d' % GAME_ID)
OUTDIR.mkdir(parents=True, exist_ok=True)
MEMBER = local_sim_harness.base_url('member')
AGENT = local_sim_harness.base_url('agent')


def h5_login(page):
    page.goto(MEMBER + '/H5/Member/Login?Token=x&device=1', wait_until='domcontentloaded', timeout=10000)
    page.fill('input[name=account]', 'huiyuan1111')
    page.fill('input[name=password]', 'x')
    page.click('#btn_submit')
    page.wait_for_timeout(1800)
    if page.locator('.notice .btn_close').count():
        page.locator('.notice .btn_close').first.click(force=True)
        page.wait_for_timeout(150)
    page.locator('button.agree_btn').click(timeout=5000)
    page.wait_for_timeout(2300)


def st(rows, name, ok, **detail):
    d = {'name': name, 'passed': bool(ok)}
    d.update(detail)
    rows.append(d)
    print(('PASS' if ok else 'FAIL'), name, json.dumps(detail, ensure_ascii=False)[:300], flush=True)


def member_betdetails_h5():
    return sim.api_bet_details({'pageindex': 1, 'pagesize': 30, 'gameid': GAME_ID, 'fail': 0})


def monitor_main():
    # 不传 MarketTypeIds：按该游戏全量盘口聚合，覆盖各游戏类型（赛车/时时彩/快乐彩/快三）。
    query = {'GameId': GAME_ID, 'statMoney': 1}
    return (sim.api_monitor_init(query, game_id=GAME_ID).get('Data') or {}).get('MainData') or {}


def click_h5_menu(f, page, label):
    """关闭残留遮罩/弹层后再点 H5 菜单。"""
    for selector in ('.van-dialog__confirm:visible', '.layui-layer:visible .layui-layer-btn0',
                     '.notice .btn_close:visible'):
        button = f.locator(selector).last
        if button.count():
            try:
                button.click(force=True, timeout=1500)
                page.wait_for_timeout(250)
            except Exception:
                pass
    # 关闭 van-overlay 遮挡
    if page.locator('.van-overlay:visible').count():
        try:
            page.locator('.van-overlay:visible').first.click(force=True, timeout=1000)
            page.wait_for_timeout(300)
        except Exception:
            pass
    f.locator('.ico_menu:visible').first.click(timeout=5000)
    page.wait_for_timeout(300)
    page.locator('.van-popup li:visible').filter(has_text=label).first.click(timeout=5000)
    page.wait_for_timeout(900)


def main():
    result = {'game_id': GAME_ID, 'passed': False, 'steps': [],
              'boundary': '本地隔离仿真 H5 写链验收；不冒充真实站 H5 DoBet 成功取证'}
    before_balance = float((sim.api_member_info(GAME_ID).get('Data') or {}).get('Balance') or 0)
    before_main = monitor_main()
    errors = []
    responses = []
    try:
        with sync_playwright() as p:
            br = p.chromium.launch(headless=True, args=['--no-sandbox'])
            ctx = br.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
            page = ctx.new_page()
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.on('response', lambda r: responses.append(r))
            h5_login(page)
            f = E4.game_frame(page)
            if GAME_ID != 2001:
                f = E4.switch_game(page, GAME_ID)
            cur_gid = f.evaluate('window.Global&&Global.GameId')
            st(result['steps'], 'h5_login_and_bet_ready',
               f.evaluate('location.hash') == '#/bet' and f.locator('.bet_group .item').count() > 0 and cur_gid == GAME_ID,
               game=cur_gid, expect=GAME_ID)

            # 等开盘：封盘时投注项显示“封盘”，最多等 100 秒覆盖一个周期。
            opened = False
            for _ in range(50):
                try:
                    txt = f.locator('.bet_group .item').first.inner_text()
                    cls = f.locator('.bet_group .item').first.get_attribute('class') or ''
                    if '封盘' not in txt and 'status-stop' not in cls:
                        opened = True
                        break
                except Exception:
                    pass
                page.wait_for_timeout(2000)
            st(result['steps'], 'h5_wait_open_period', opened,
               first_item=f.locator('.bet_group .item').first.inner_text()[:60] if f.locator('.bet_group .item').count() else None)

            item = f.locator('.bet_group .item').first
            betno_text = item.locator('.betno').inner_text().strip()
            odds = float(item.locator('.odds').inner_text().strip())
            item.click(timeout=5000)
            item.wait_for(state='attached', timeout=2000)
            page.wait_for_timeout(500)
            selected = 'selected' in (item.get_attribute('class') or '')
            st(result['steps'], 'h5_odds_item_selected', selected,
               betno_text=betno_text, item_class=item.get_attribute('class'))

            page.locator('.footer:visible .item').filter(has_text='投注').first.click(timeout=5000)
            page.wait_for_timeout(1000)
            popup = f.locator('.popup-order:visible')
            popup_ok = popup.count() > 0 and popup.first.locator('tbody input.input-text').count() >= 1
            if not popup_ok:
                page.screenshot(path=str(OUTDIR / 'order-popup-missing.png'), full_page=True)
            st(result['steps'], 'order_popup_opened', popup_ok,
               betno_text=betno_text, odds=odds, popup_count=popup.count())

            marker = len(responses)
            popup.first.locator('tbody input.input-text').first.fill('2', timeout=8000)
            page.wait_for_timeout(150)
            popup.first.locator('input.btn_confirm').first.click(timeout=5000)
            page.wait_for_timeout(2200)
            rr = next((r for r in reversed(responses[marker:]) if '/Bet/DoBet' in r.url), None)
            robj = None
            try:
                robj = rr.json() if rr else None
            except Exception:
                pass
            post = rr.request.post_data if rr else ''
            header = (rr.request.headers.get('x-aspnet-model') if rr else '')
            params = urllib.parse.parse_qs(post or '')
            payload = json.loads((params.get('betParams') or ['{}'])[0])
            items = payload.get('BetItems') or []
            ok = bool(rr and rr.status == 200 and robj and robj.get('Status') == 1 and header == '1'
                      and len(items) == 1 and float(items[0].get('BetMoney') or 0) == 2
                      and payload.get('PeriodNo'))
            st(result['steps'], 'h5_dobet_contract_success', ok,
               status=(robj or {}).get('Status'), header=header,
               payload_keys=sorted(payload.keys()), item_keys=sorted(items[0].keys()) if items else [],
               bet_items=len(items), post_prefix=post[:180])
            result['dobet_response'] = robj
            bet_no = 0
            if items:
                obj = items[0].get('Obj') or {}
                bet_no = int(obj.get('BetNo') or items[0].get('BetNo') or 0)
            result['bet_no'] = bet_no

            marker = len(responses)
            click_h5_menu(f, page, '未结明细')
            settle_response = next((r for r in reversed(responses[marker:]) if '/Member/GetBetDateDetail' in r.url), None)
            settle_json = None
            try:
                settle_json = settle_response.json() if settle_response else None
            except Exception:
                pass
            unsettled = ((settle_json or {}).get('Data') or {}).get('DataList') or []
            h5_bet_visible = any(float(x.get('BetMoney') or 0) == 2.0 for x in unsettled)
            st(result['steps'], 'h5_unsettle_route_data_visible', h5_bet_visible,
               http_status=settle_response.status if settle_response else None,
               row_count=len(unsettled), hash=f.evaluate('location.hash'))
            result['h5_unsettle_response'] = settle_json
            page.screenshot(path=str(OUTDIR / 'after-dobet.png'), full_page=True)
            br.close()
        after_balance = float((sim.api_member_info(GAME_ID).get('Data') or {}).get('Balance') or 0)
        st(result['steps'], 'member_balance_decreased', before_balance - after_balance == 2.0,
           before=before_balance, after=after_balance)
        detail = member_betdetails_h5()
        drows = (detail.get('Data') or {}).get('BetDetails') or []
        hit = next((x for x in drows if float(x.get('BetMoney') or 0) == 2.0), None)
        st(result['steps'], 'member_pc_betdetails_visible', bool(hit),
           betid=(hit or {}).get('BetId'), period=(hit or {}).get('PeriodNo'), raw_count=len(drows))
        after_main = monitor_main()
        def row_money(main, bn):
            for r in main.get('OddsData') or []:
                if str(r.get('BetNo')) == str(bn):
                    return float(r.get('TotalMoney') or 0)
            return 0.0
        before_row = row_money(before_main, result.get('bet_no'))
        after_row = row_money(after_main, result.get('bet_no'))
        st(result['steps'], 'agent_monitor_money_increased', after_row - before_row == 2.0,
           bet_no=result.get('bet_no'), before=before_row, after=after_row)
    except Exception as e:
        result['exception'] = repr(e)
        print('EXCEPTION', repr(e), flush=True)
    result['errors'] = errors
    result['passed'] = all(x['passed'] for x in result['steps']) and not errors and not result.get('exception')
    (OUTDIR / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'game_id': GAME_ID, 'passed': result['passed'],
                      'steps': [(x['name'], x['passed']) for x in result['steps']],
                      'errors': errors, 'exception': result.get('exception')}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
