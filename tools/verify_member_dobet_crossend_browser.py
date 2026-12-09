#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""D2 跨端浏览器联动：会员 PC 2001 真实点击下注 → 余额/注单 → 代理即时注单可见。

只打本地仿真环境；开始备份 shared/state.json + shared/bets.json，结束恢复。
证据落 capture-evidence/local-verification/member-dobet-crossend-browser/。
"""
import json
import os
import urllib.parse
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

import local_sim_harness  # noqa: F401
ROOT = Path('/opt/workspaces/other-project')
OUTDIR = ROOT / 'capture-evidence' / 'local-verification' / 'member-dobet-crossend-browser'
OUTDIR.mkdir(parents=True, exist_ok=True)
OUT = OUTDIR / 'result.json'
MEMBER = local_sim_harness.base_url('member')
AGENT = local_sim_harness.base_url('agent')
STATE = local_sim_harness.STATE_PATH
BETS = local_sim_harness.BETS_PATH
BET_NO = '200201'
AMOUNT = 2

state0 = STATE.read_bytes() if STATE.exists() else None
bets0 = BETS.read_bytes() if BETS.exists() else b'[]'


def get_json(url):
    with urllib.request.urlopen(url, timeout=8) as r:
        return json.loads(r.read().decode())


def member_login(page):
    page.goto(MEMBER + '/')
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


def agent_login(page):
    page.goto(AGENT + '/')
    page.fill('input[name=SafeCode]', 'x')
    page.eval_on_selector('form[action="/App/TestSpeed"]','f=>f.removeAttribute("target")');page.click('input[type=submit]')
    page.wait_for_timeout(500)
    if page.locator('.fn-line-type[name="0"]').count():
        page.click('.fn-line-type[name="0"]')
        page.wait_for_timeout(250)
    if page.locator('.fn-device-type[name="0"]').count():
        page.click('.fn-device-type[name="0"]')
        page.wait_for_timeout(300)
    page.locator('a.url').first.click()
    page.wait_for_timeout(700)
    page.fill('input[name=account]', 'huiyuan1111')
    page.fill('input[name=password]', 'x')
    page.click('#btn_submit')
    page.wait_for_timeout(2800)
    if page.locator('.fn-agree').count():
        page.locator('.fn-agree').first.click(force=True)
        page.wait_for_timeout(1600)
    for _ in range(4):
        if not page.locator('.layui-layer:visible').count():
            break
        page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first.click(force=True)
        page.wait_for_timeout(300)


def main_frame(page):
    return next((f for f in page.frames if f.name == 'ifr_main'), None)


def step(rows, name, ok, detail=None):
    rows.append({'name': name, 'passed': bool(ok), 'detail': detail})
    print(name, 'OK' if ok else 'FAIL', (str(detail)[:220] if detail is not None else ''), flush=True)


def monitor_pageinit():
    # liangm 的 11 个 marketType 组拍平；本地 API 只按集合过滤，顺序无关紧要。
    groups = [["2012","2013"],["2032","2033"],["2052","2053"],["2072","2073"],["2092","2093"],
              ["2022","2023"],["2042","2043"],["2062","2063"],["2082","2083"],["2102","2103"],
              ["2002","2003","2014","2024","2034","2044","2054"]]
    mts = sorted({int(x) for group in groups for x in group})
    q = urllib.parse.urlencode({
        'GameId': 2001, 'statMoney': 1,
        'MarketTypeIds': json.dumps([str(x) for x in mts], separators=(',', ':')),
        'Link': 'liangm',
    })
    data = get_json(AGENT + '/Monitor/GetPageInit?' + q)
    return ((data.get('Data') or {}).get('MainData') or {})


def monitor_row_total(main, bet_no=BET_NO):
    for row in main.get('OddsData') or []:
        if str(row.get('BetNo')) == str(bet_no):
            return float(row.get('TotalMoney') or 0), row
    return None, None


def member_betdetails():
    q = urllib.parse.urlencode({'pageindex': 1, 'pagesize': 30, 'gameid': 2001, 'fail': 0})
    return get_json(MEMBER + '/App/GetBetDetails?' + q)


def main():
    result = {'steps': [], 'evidence_note': '本地仿真跨端联动；代理非空即时注单 schema 为本地推断，不冒充真实非空证据。'}
    errors = []
    try:
        before_info = get_json(MEMBER + '/Member/MemberInfo')['Data']
        before_balance = float(before_info.get('Balance') or 0)
        before_main = monitor_pageinit()
        before_total, before_row = monitor_row_total(before_main)
        before_total = before_total or 0.0
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
            ctx = browser.new_context(viewport={'width': 1650, 'height': 950})
            page = ctx.new_page()
            page.on('pageerror', lambda e: errors.append(str(e)))
            requests = []
            responses = []

            def on_request(req):
                if '/Bet/DoBet' in req.url:
                    requests.append({'url': req.url, 'method': req.method, 'post_data': req.post_data})

            def on_response(resp):
                if '/Bet/DoBet' in resp.url:
                    responses.append(resp)
            page.on('request', on_request)
            page.on('response', on_response)

            member_login(page)
            fr = main_frame(page)
            step(result['steps'], 'member_game_iframe_open', bool(fr and 'GameId=2001' in fr.url), {'url': fr.url if fr else None})

            opened = False
            for _ in range(23):
                try:
                    if fr.evaluate('window.G && G.instance && G.instance.bet && G.instance.bet.status === true'):
                        opened = True
                        break
                except Exception:
                    pass
                try:
                    if fr.locator('.fn-refresh-bet').count():
                        fr.locator('.fn-refresh-bet').first.click(force=True)
                except Exception:
                    pass
                page.wait_for_timeout(2000)
            step(result['steps'], 'member_wait_open_period', opened, None)

            item = fr.evaluate('''(betNo)=>{
              const el=document.getElementById(betNo);
              if(!el) return null;
              return {id:el.id, cls:el.className, text:el.innerText.trim().replace(/\s+/g,'|'), odds:(el.querySelector('.status1')||{}).innerText||''};
            }''', BET_NO)
            step(result['steps'], 'member_target_item_present', bool(item and item.get('odds')), item)

            if item:
                fr.locator('[id="%s"]' % BET_NO).first.click(force=True)
                page.wait_for_timeout(250)
                fr.fill('#betmoney', str(AMOUNT))
                fr.locator('#btn_orderconfirm').click(force=True)
                page.wait_for_timeout(900)
                order_text = fr.locator('#order').inner_text() if fr.locator('#order').count() else ''
                step(result['steps'], 'member_order_dialog_open', '注数' in order_text and '总金额' in order_text, {'text': order_text[:300]})
                fr.locator('#order #btn_submit').click(force=True)
                page.wait_for_timeout(1800)
                try:
                    page.screenshot(path=str(OUTDIR / 'member-after-submit.png'), full_page=True)
                except Exception:
                    pass

            step(result['steps'], 'member_browser_sent_real_shaped_request', bool(requests), requests)
            if requests:
                raw = requests[-1]['post_data'] or ''
                qs = urllib.parse.parse_qs(raw)
                payload = json.loads((qs.get('betParams') or [''])[0])
                bet_item = (payload.get('BetItems') or [{}])[0]
                shape_ok = (
                    str(bet_item.get('BetNo')) == BET_NO and
                    isinstance(bet_item.get('BetNo'), str) and
                    isinstance(bet_item.get('Odds'), str) and
                    isinstance(bet_item.get('BetMoney'), int) and
                    'MarketTypeId' not in bet_item and
                    str(payload.get('PeriodNo') or '') and isinstance(payload.get('PeriodNo'), str)
                )
                step(result['steps'], 'dobet_request_shape_matches_real_contract', shape_ok, {'decoded': payload})
            else:
                payload = {}

            response_json = None
            if responses:
                try:
                    response_json = responses[-1].json()
                except Exception as e:
                    response_json = {'parse_error': str(e)}
            item_resp = (((response_json or {}).get('Data') or {}).get('BetItems') or [{}])[0]
            outer_keys = {'BetWay','PeriodNo','BetItems','UseLastOdds','HandicapId','ThewaySettingId','ThewayTypeId','ThewayTypePkId','ThewayTypePkIds','PostTicks'}
            item_keys = {'BetId','SerialNo','BetNo','Odds','BetMoney','BetTime','Status','FailStatus','FailReason','SupposeWinMoney','CompareNumber','ChildItem','ChildItems','RefBetId','TargetBetId','SplitSerialNo','TargetBackendId','TargetCompanyId','FollowBetSettingId','WayBetPkId','WayBetMoney'}
            response_ok = bool(response_json) and set(((response_json or {}).get('Data') or {}).keys()) == outer_keys and set(item_resp.keys()) == item_keys
            value_ok = item_resp.get('Status') == 1 and item_resp.get('FailReason') == '已确定' and item_resp.get('BetNo') == int(BET_NO)
            step(result['steps'], 'dobet_response_schema_and_success', response_ok and value_ok, response_json)
            result['dobet_response'] = response_json

            feedback = ''
            try:
                if fr.locator('#bd_betitemlist').count():
                    feedback = fr.locator('#bd_betitemlist').inner_text()
            except Exception:
                pass
            feedback_ok = '注单号' in feedback and '可赢额' in feedback and str(item_resp.get('BetId') or '') in feedback
            step(result['steps'], 'member_feedback_contains_betid_and_profit', feedback_ok, {'text': feedback[:500]})

            after_info = get_json(MEMBER + '/Member/MemberInfo')['Data']
            after_balance = float(after_info.get('Balance') or 0)
            balance_ok = abs((before_balance - AMOUNT) - after_balance) < 0.0001
            latest = (after_info.get('BetData') or [{}])[0]
            latest_ok = float(latest.get('BetMoney') or 0) == AMOUNT and float(latest.get('Odds') or 0) == float(item_resp.get('Odds') or 0)
            step(result['steps'], 'member_balance_deducted_and_latest_betdata', balance_ok and latest_ok, {
                'before': before_balance, 'after': after_balance, 'latest': latest,
            })

            details = member_betdetails()
            rows = ((details.get('Data') or {}).get('BetDetails') or [])
            detail_row = next((x for x in rows if x.get('BetId') == item_resp.get('BetId')), None)
            detail_ok = bool(detail_row) and detail_row.get('MarketTypeName') == '冠亚和大小' and detail_row.get('BetNoFullName') is None and detail_row.get('BetNoName') == '冠亚和 大' and detail_row.get('MemberResultMoneyPossible') == 0 and detail_row.get('BetStatus') == '1' and detail_row.get('IsCancel') == 0
            if detail_row:
                detail_ok = detail_ok and abs(float(detail_row.get('MemberReturnWaterRate') or 0) - 0.00865) < 0.000001
                detail_ok = detail_ok and abs(float(detail_row.get('MemberProfitMoney') or 0) - float(item_resp.get('SupposeWinMoney') or 0)) < 0.000001
            step(result['steps'], 'member_betdetails_row_matches_real_contract', detail_ok, detail_row)
            result['betdetails_row'] = detail_row

            # 代理 API：同一期 liangm 的 200201 总注额应精确增加 2。
            after_main = monitor_pageinit()
            after_total, after_row = monitor_row_total(after_main)
            api_delta_ok = after_total is not None and abs((after_total - before_total) - AMOUNT) < 0.0001
            period_ok = str((after_main.get('CurrentPeriod') or {}).get('PeriodNo') or '') == str((((response_json or {}).get('Data') or {}).get('PeriodNo') or ''))
            step(result['steps'], 'agent_monitor_api_total_money_increased', api_delta_ok and period_ok, {
                'before_total': before_total, 'after_total': after_total, 'row': after_row,
                'period': (after_main.get('CurrentPeriod') or {}).get('PeriodNo'),
            })

            # 代理浏览器：真实点击“即时注单”和 liangm 标签，确认同一行在屏幕上非零可见。
            agent_page = ctx.new_page()
            agent_login(agent_page)
            try:
                agent_page.locator('text=即时注单').first.click(timeout=2000)
                agent_page.wait_for_timeout(1800)
            except Exception:
                pass
            afr = main_frame(agent_page)
            dom_ok = False
            dom_detail = {}
            if afr:
                navs = afr.locator('.subnav a.item')
                if navs.count() > 1:
                    navs.nth(1).click(force=True)
                    agent_page.wait_for_timeout(1600)
                    afr = main_frame(agent_page)
                dom_detail = afr.evaluate('''(betNo)=>{
                  const tr=document.querySelector('tr[name=betno][id="'+betNo+'"]');
                  const cell=tr?tr.querySelector('.TotalMoney'):null;
                  return {row:!!tr, total:cell?cell.innerText.trim():null, period:(document.getElementById('PeriodId')||{}).innerText||'', text:tr?tr.innerText.slice(0,300):''};
                }''', BET_NO)
                try:
                    dom_total = float(str(dom_detail.get('total') or '0').replace(',', ''))
                except Exception:
                    dom_total = -1
                dom_ok = bool(dom_detail.get('row')) and abs(dom_total - (after_total or 0)) < 0.0001
                try:
                    afr.screenshot(path=str(OUTDIR / 'agent-monitor-liangm.png'), full_page=True)
                except Exception:
                    pass
            step(result['steps'], 'agent_monitor_browser_row_visible', dom_ok, dom_detail)

            # 行详情弹窗也必须只显示本玩注明细，且出现会员账号/金额。
            detail_dialog = {}
            detail_dialog_ok = False
            try:
                if afr:
                    row = afr.locator('tr[id="%s"]' % BET_NO)
                    link = row.locator('.fn-view-detail').first if row.count() else None
                    if link and link.count():
                        link.click(force=True)
                        agent_page.wait_for_timeout(1600)
                        detail_dialog = afr.evaluate('''()=>{
                          const d=document.querySelector('#dialog_betlist, .dialog-betlist, [name=module][id=betdetail]');
                          return {found:!!d,text:d?(d.innerText||'').slice(0,1000):''};
                        }''')
                        detail_dialog_ok = detail_dialog.get('found') and 'huiyuan111' in detail_dialog.get('text','') and ('冠亚和' in detail_dialog.get('text',''))
                        try:
                            afr.screenshot(path=str(OUTDIR / 'agent-detail-dialog.png'), full_page=True)
                        except Exception:
                            pass
            except Exception as e:
                detail_dialog = {'error': str(e)}
            step(result['steps'], 'agent_monitor_detail_dialog_shows_member_bet', detail_dialog_ok, detail_dialog)

            browser.close()
    except Exception as e:
        result['exception'] = str(e)
        step(result['steps'], 'exception', False, str(e))
    finally:
        if state0 is not None:
            tmp = str(STATE) + '.crossend-restoretmp'
            open(tmp, 'wb').write(state0)
            os.replace(tmp, STATE)
        if bets0 is not None:
            tmp = str(BETS) + '.crossend-restoretmp'
            open(tmp, 'wb').write(bets0)
            os.replace(tmp, BETS)

    result['errors'] = errors
    result['passed'] = all(x['passed'] for x in result['steps']) and not errors
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'passed': result['passed'], 'out': str(OUT), 'steps': [(x['name'], x['passed']) for x in result['steps']], 'errors': errors}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
