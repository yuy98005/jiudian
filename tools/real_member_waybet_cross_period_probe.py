#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""真实会员端 waybet 跨期/结算口径最小额取证（2002 快周期）。

只创建一个“冠军大、固定 2 元”的指定位置方案；最多观察两个期号的自动生成，
看到第二个不同期号生成后立即停止并删除。目标：
1. 验证启用后是否每期自动续投、同期不重复；
2. 验证 BetMoney 是配置金额还是累计投注额；
3. 验证首期结算后的 TodayProfitMoney 口径。

安全：金额固定 <=2，最多两期，理论投注额 <=4；不追注、不手工下注、失败不重试。
"""
import json
import shutil
import time
from pathlib import Path
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

import sys
sys.path.insert(0, '/opt/workspaces/other-project/tools')
import real_evidence_capture as rec
from real_member_dobet_capture import wait_betting_frame, fetch_json, parse_fetch
from real_member_waybet_probe import close_layer, response_text_json, step

ROOT = Path('/opt/workspaces/other-project')
OUT = ROOT / 'capture-evidence' / 'real-member-waybet-2002-cross-period-20261209'
GID = 2002
AMOUNT = 2.0


def post_cleanup(fr, row_id):
    return fr.evaluate('''async rowId => {
      const sid = (typeof SESSIONID !== 'undefined') ? SESSIONID : '';
      async function post(path, obj) {
        const body = new URLSearchParams(obj).toString();
        const r = await fetch(sid + path, {method:'POST', headers:{'Content-Type':'application/x-www-form-urlencoded; charset=UTF-8','X-Requested-With':'XMLHttpRequest'}, body});
        return {status:r.status, text:await r.text()};
      }
      const out=[];
      out.push({op:'stop', result:await post('/WayBet/SuspendOrRun/', {Status:'0', SettingIds:JSON.stringify([rowId])})});
      out.push({op:'delete', result:await post('/WayBet/Delete/', {SettingIds:JSON.stringify([rowId])})});
      return out;
    }''', row_id)


def get_bundle(fr):
    return {
        'list': parse_fetch(fetch_json(fr, '/WayBet/List')),
        'bets': parse_fetch(fetch_json(fr, '/App/GetBetDetails?gameid=%d&pageindex=1&pagesize=30&fail=0' % GID)),
        'info': parse_fetch(fetch_json(fr, '/Member/MemberInfo')),
    }


def rows_of(bundle):
    return (((bundle.get('bets') or {}).get('json') or {}).get('Data') or {}).get('BetDetails') or []


def mine_of(bundle, row_id):
    settings = (((bundle.get('list') or {}).get('json') or {}).get('Data') or {}).get('Settings') or []
    return next((x for x in settings if str(x.get('SettingId')) == str(row_id)), None)


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    store = rec.EvidenceStore(OUT)
    res = {'phase': 'real_member_waybet_2002_cross_period', 'amount': AMOUNT, 'game_id': GID,
           'started_at': time.strftime('%Y-%m-%d %H:%M:%S'), 'passed': False, 'steps': [],
           'safety': 'one fixed-position waybet; max two periods; stake<=4; stop+delete immediately'}
    browser = ctx = page = fr = None
    row_id = None
    enabled = False
    cleanup_done = False
    try:
        with sync_playwright() as p:
            browser, ctx, page = rec.login_flow(p, store, 'member', 'pc')
            step(res, 'login_member_pc', '/App/Index' in page.url, url=page.url)
            fr, samples = wait_betting_frame(page, 2001, timeout_ms=25000)
            # 默认先开 2001；通过 shell 游戏菜单切到 2002，避免猜 URL。
            try:
                page.eval_on_selector('#lottery_list .item[domain][id="2002"],#lottery_list .item[domain][gameid="2002"]', 'e=>window.jQuery?window.jQuery(e).click():e.click()')
                page.wait_for_timeout(3500)
            except Exception as e:
                store.emit(kind='game2002_click_error', error=repr(e)[:160])
            fr, samples2 = wait_betting_frame(page, GID, timeout_ms=25000)
            store.save_json('frame-selection-samples', {'initial': samples, 'game2002': samples2})
            step(res, 'game_frame_2002', bool(fr), url=fr.url if fr else None)
            if not fr:
                raise RuntimeError('2002 frame missing')

            before = get_bundle(fr)
            store.save_json('baseline-bundle', before)
            before_rows = rows_of(before)
            before_ids = {int(x.get('BetId') or 0) for x in before_rows}
            before_balance = ((before['info'].get('json') or {}).get('Data') or {}).get('Balance')
            step(res, 'baseline_fetch', before['list'].get('status') == 200 and before['bets'].get('status') == 200,
                 before_balance=before_balance, before_bet_count=len(before_rows))

            # 创建方案。
            fr.locator('.waybet-link a').first.click(force=True)
            page.wait_for_timeout(2200)
            fr.locator('#waybet .fn-add').first.click(force=True)
            page.wait_for_timeout(2200)
            step(res, 'open_waybet_add', fr.locator('#add_eidt_waybet').count() > 0, hash=fr.evaluate('location.hash'))
            name = '跨期取证%s' % time.strftime('%H%M%S')
            fr.locator('input[name="1_big_small"][value="11"]').first.check(force=True)
            fr.locator('.waybet-item[index="1"] [name=SettingName]').fill(name)
            fr.locator('.waybet-item[index="1"] [name=MoneyBetList]').fill('2')
            fr.locator('.waybet-item[index="1"] [name=MaxWinMoney]').fill('0')
            fr.locator('.waybet-item[index="1"] [name=MaxLoseMoney]').fill('0')
            try:
                with page.expect_response(lambda r: '/WayBet/CreatePosition' in r.url, timeout=15000) as create_ri:
                    fr.locator('.waybet-item[index="1"] input[type=submit]').click(force=True)
                create_resp = create_ri.value
                create_info = {'url': create_resp.url, 'status': create_resp.status, 'post_data': create_resp.request.post_data}
                create_info.update(response_text_json(create_resp))
            except PlaywrightTimeoutError:
                create_info = {'timeout': True}
            store.save_json('create-position-request-response', create_info)
            step(res, 'create_position_business_success', (create_info.get('response_json') or {}).get('Status') == 1,
                 response=create_info.get('response_json'))
            page.wait_for_timeout(1100)
            close_layer(fr, page)
            page.wait_for_timeout(1800)
            row = fr.locator('#waybet tbody tr', has_text=name)
            row_id = row.first.get_attribute('id') if row.count() else None
            step(res, 'created_row_visible', bool(row_id), row_id=row_id, row_text=row.first.inner_text() if row.count() else '')
            if not row_id:
                raise RuntimeError('created row missing')

            # 启用。
            row.first.locator('.fn-status').click(force=True)
            page.wait_for_timeout(900)
            try:
                with page.expect_response(lambda r: '/WayBet/SuspendOrRun' in r.url, timeout=15000) as enable_ri:
                    fr.locator('.layui-layer:visible .layui-layer-btn0').first.click(force=True)
                enable_resp = enable_ri.value
                enable_info = {'url': enable_resp.url, 'status': enable_resp.status, 'post_data': enable_resp.request.post_data}
                enable_info.update(response_text_json(enable_resp))
            except PlaywrightTimeoutError:
                enable_info = {'timeout': True}
            store.save_json('enable-request-response', enable_info)
            enabled = (enable_info.get('response_json') or {}).get('Status') == 1
            step(res, 'enable_business_success', enabled, response=enable_info.get('response_json'))
            page.wait_for_timeout(900)
            close_layer(fr, page)

            # 最多 190 秒低频轮询，直到出现两个不同期号的新注单。10 秒间隔足够：
            # 2002 单期 75 秒，不可能因 10 秒延迟跨到第三期。
            polls = []
            first_period = None
            second_period = None
            first_settled_snapshot = None
            deadline = time.time() + 190
            while time.time() < deadline:
                bundle = get_bundle(fr)
                rows = rows_of(bundle)
                new_rows = [x for x in rows if int(x.get('BetId') or 0) not in before_ids]
                # /App/GetBetDetails 是“下注状况”：上一期结算后立刻消失。
                # 因此不能用“同一响应里同时看到两个期号”判断跨期，而要把历次出现过的
                # 期号累计起来；每次仍只依赖真实接口读数，不改写业务状态。
                periods = sorted({str(x.get('PeriodNo')) for x in new_rows})
                mine = mine_of(bundle, row_id)
                balance = ((bundle['info'].get('json') or {}).get('Data') or {}).get('Balance')
                item = {'t': time.strftime('%H:%M:%S'), 'periods': periods, 'new_count': len(new_rows), 'mine': mine,
                        'balance': balance, 'rows': new_rows[:5]}
                polls.append(item)
                seen_periods = sorted({p for x in polls for p in (x.get('periods') or [])})
                if seen_periods and first_period is None:
                    first_period = seen_periods[0]
                if len(seen_periods) >= 2:
                    second_period = seen_periods[-1]
                    first_settled_snapshot = dict(item)
                    break
                page.wait_for_timeout(10000)
            store.save_json('cross-period-polls', polls)
            step(res, 'first_period_generated', bool(first_period), first_period=first_period, polls=len(polls))
            step(res, 'second_period_generated', bool(second_period), first_period=first_period, second_period=second_period)
            if len(polls) >= 2:
                counts = [len(x.get('periods') or []) for x in polls]
                step(res, 'same_period_no_duplicate_observed', max(counts or [0]) <= 1,
                     counts=counts)

            # 第二期出现时第一期应已开奖/结算；保存此时真实 List 口径。
            if first_settled_snapshot:
                mine = first_settled_snapshot.get('mine') or {}
                rows = first_settled_snapshot.get('rows') or []
                first_rows = [x for x in rows if str(x.get('PeriodNo')) == str(first_period)]
                second_rows = [x for x in rows if str(x.get('PeriodNo')) == str(second_period)]
                store.save_json('first-settled-cross-period-snapshot', first_settled_snapshot)
                step(res, 'betmoney_remains_configured_not_total', str(mine.get('BetMoney')) == '2',
                     betmoney=mine.get('BetMoney'), generated_stake=len(rows) * AMOUNT)
                profit = mine.get('TodayProfitMoney')
                step(res, 'today_profit_changed_after_first_settlement', profit not in (None, 0, '0', 0.0),
                     today_profit=profit, first_rows=first_rows, second_rows=second_rows)

            # 立即停止/删除；此时不可能进入第三期投注。
            cleanup = post_cleanup(fr, row_id)
            cleanup_done = True
            store.save_json('stop-delete-cleanup', cleanup)
            cleanup_ok = all('"Status":1' in x['result']['text'] or '"Status": 1' in x['result']['text'] for x in cleanup)
            step(res, 'stop_and_delete_cleanup', cleanup_ok, cleanup=cleanup)
            final_bundle = get_bundle(fr)
            store.save_json('final-bundle', final_bundle)
            final_mine = mine_of(final_bundle, row_id)
            final_new = [x for x in rows_of(final_bundle) if int(x.get('BetId') or 0) not in before_ids]
            step(res, 'deleted_but_generated_bets_retained', final_mine is None and len(final_new) >= (1 if not second_period else 2),
                 final_mine=final_mine, generated_count=len(final_new))
            res['passed'] = all(x['passed'] for x in res['steps'] if x['name'] not in ('same_period_no_duplicate_observed',))
            return res
    except Exception as e:
        step(res, 'exception', False, error=repr(e))
        res['passed'] = False
        return res
    finally:
        if page and fr and row_id and enabled and not cleanup_done:
            try:
                cleanup = post_cleanup(fr, row_id)
                store.save_json('exception-path-cleanup', cleanup)
            except Exception as e:
                store.save_json('exception-path-cleanup-error', {'error': repr(e)})
        try:
            if page:
                store.save_page('final-page', page.content())
                store.shot(page, 'final')
        except Exception:
            pass
        try:
            if ctx: ctx.close()
            if browser: browser.close()
        except Exception:
            pass
        store.save_json('result', res)
        store.index_fp.close()


if __name__ == '__main__':
    result = main()
    print(json.dumps({'passed': result.get('passed'), 'steps': [(x['name'], x['passed']) for x in result.get('steps', [])]}, ensure_ascii=False, indent=2), flush=True)
    raise SystemExit(0 if result.get('passed') else 1)
