#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""真实会员端 waybet 最小额单次取证。

安全纪律：
- 凭据只读 /opt/ops/secrets/daxin.env；不写密码/进入码。
- 默认 dry-run；只有显式 --execute 才创建/启用/停止/删除真实方式投。
- 只创建“冠军大”单个投注项、固定金额 <=2 元；启用后只观察当前期，立即停用并删除。
- 不追注、不连扫、不重试失败写操作。
"""
import argparse
import json
import shutil
import time
from pathlib import Path
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

import sys
sys.path.insert(0, '/opt/workspaces/other-project/tools')
import real_evidence_capture as rec
from real_member_dobet_capture import wait_betting_frame, fetch_json, parse_fetch

ROOT = Path('/opt/workspaces/other-project')
OUT = ROOT / 'capture-evidence' / 'real-member-waybet-2001-20261209'


def step(res, name, passed=True, **detail):
    item = {'name': name, 'passed': bool(passed)}
    item.update(detail)
    res['steps'].append(item)
    print(('PASS' if passed else 'FAIL') + ' ' + name + (' ' + json.dumps(detail, ensure_ascii=False)[:800] if detail else ''), flush=True)
    return bool(passed)


def close_layer(fr, page):
    for _ in range(5):
        if not fr.locator('.layui-layer:visible').count():
            break
        layer = fr.locator('.layui-layer:visible').first
        if layer.locator('.layui-layer-btn0').count():
            layer.locator('.layui-layer-btn0').first.click(force=True)
        else:
            layer.locator('.layui-layer-close').first.click(force=True)
        page.wait_for_timeout(650)


def response_text_json(resp):
    try:
        text = resp.body().decode('utf-8', errors='replace')
    except Exception as e:
        return {'body_error': repr(e)}
    try:
        return {'response_text': text, 'response_json': json.loads(text)}
    except Exception:
        return {'response_text': text}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--execute', action='store_true', help='真实创建/启用/停止/删除一个最小额方式投')
    ap.add_argument('--amount', type=float, default=2.0)
    args = ap.parse_args()
    if args.amount <= 0 or args.amount > 2:
        raise SystemExit('只允许 0 < amount <= 2')
    if OUT.exists():
        shutil.rmtree(OUT)
    store = rec.EvidenceStore(OUT)
    res = {
        'phase': 'real_member_waybet_2001_minimal_probe',
        'execute': bool(args.execute),
        'amount': args.amount,
        'started_at': time.strftime('%Y-%m-%d %H:%M:%S'),
        'passed': False,
        'steps': [],
        'safety': 'single fixed position waybet, one option, amount<=2, stop+delete immediately after observation',
    }
    browser = ctx = page = None
    created_row_id = None
    enabled = False
    stopped = False
    deleted = False
    fr = None
    write_taps = []
    try:
        with sync_playwright() as p:
            browser, ctx, page = rec.login_flow(p, store, 'member', 'pc')
            step(res, 'login_member_pc', '/App/Index' in page.url, url=page.url)

            def tap(resp):
                if '/WayBet/' not in resp.url:
                    return
                try:
                    req = resp.request
                    item = {'url': resp.url, 'status': resp.status, 'method': req.method, 'post_data': req.post_data}
                    item.update(response_text_json(resp))
                    write_taps.append(item)
                except Exception as e:
                    write_taps.append({'url': resp.url, 'capture_error': repr(e)})
            page.on('response', tap)

            fr, samples = wait_betting_frame(page, 2001, timeout_ms=25000)
            store.save_json('frame-selection-samples', samples)
            step(res, 'game_frame_2001', bool(fr), url=fr.url if fr else None)
            if not fr:
                raise RuntimeError('2001 frame missing')

            # 基线：方式投列表、注单、余额。
            before_list = parse_fetch(fetch_json(fr, '/WayBet/List'))
            before_bets = parse_fetch(fetch_json(fr, '/App/GetBetDetails?gameid=2001&pageindex=1&pagesize=20&fail=0'))
            before_info = parse_fetch(fetch_json(fr, '/Member/MemberInfo'))
            store.save_json('waybet-list-before', before_list)
            store.save_json('betdetails-before', before_bets)
            store.save_json('memberinfo-before', before_info)
            before_rows = (((before_bets.get('json') or {}).get('Data') or {}).get('BetDetails') or [])
            before_ids = {int(x.get('BetId') or 0) for x in before_rows}
            before_balance = ((before_info.get('json') or {}).get('Data') or {}).get('Balance')
            step(res, 'baseline_fetch', before_list.get('status') == 200 and before_bets.get('status') == 200, before_balance=before_balance, before_bet_count=len(before_rows))

            if not args.execute:
                step(res, 'dry_run_no_write', True, note='pass --execute for one authorized minimal write probe')
                res['passed'] = all(x['passed'] for x in res['steps'])
                return res

            # 进入方式投添加页。
            fr.locator('.waybet-link a').first.click(force=True)
            page.wait_for_timeout(2200)
            step(res, 'open_waybet_list', fr.locator('#waybet').count() > 0, hash=fr.evaluate('location.hash'))
            fr.locator('#waybet .fn-add').first.click(force=True)
            page.wait_for_timeout(2200)
            step(res, 'open_waybet_add', fr.locator('#add_eidt_waybet').count() > 0, hash=fr.evaluate('location.hash'))
            store.shot(page, 'waybet-add-form')

            # UI 创建：只选冠军大，固定单个金额。
            name = '取证自动投%s' % time.strftime('%H%M%S')
            fr.locator('input[name="1_big_small"][value="11"]').first.check(force=True)
            fr.locator('.waybet-item[index="1"] [name=SettingName]').fill(name)
            fr.locator('.waybet-item[index="1"] [name=MoneyBetList]').fill(str(args.amount).rstrip('0').rstrip('.'))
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
            create_json = create_info.get('response_json') or {}
            step(res, 'create_position_business_success', create_json.get('Status') == 1, response=create_json)
            page.wait_for_timeout(1200)
            close_layer(fr, page)
            page.wait_for_timeout(1800)

            row = fr.locator('#waybet tbody tr', has_text=name)
            row_text = row.first.inner_text() if row.count() else ''
            created_row_id = row.first.get_attribute('id') if row.count() else None
            step(res, 'created_row_visible', bool(created_row_id), row_id=created_row_id, row_text=row_text)
            store.shot(page, 'waybet-created-list')
            if not created_row_id:
                raise RuntimeError('created waybet row missing; stop before enable')

            # 启用：点击行内开关，再同意“立即开始投注”协议。只点击一次。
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
            enable_json = enable_info.get('response_json') or {}
            enabled = enable_json.get('Status') == 1
            step(res, 'enable_business_success', enabled, response=enable_json)
            page.wait_for_timeout(1000)
            close_layer(fr, page)

            # 低频轮询当前期是否自动生成注单；不提交任何额外注单。
            polls = []
            new_rows = []
            after_list = None
            after_info = None
            deadline = time.time() + 45
            while time.time() < deadline:
                bets = parse_fetch(fetch_json(fr, '/App/GetBetDetails?gameid=2001&pageindex=1&pagesize=20&fail=0'))
                lst = parse_fetch(fetch_json(fr, '/WayBet/List'))
                info = parse_fetch(fetch_json(fr, '/Member/MemberInfo'))
                rows = (((bets.get('json') or {}).get('Data') or {}).get('BetDetails') or [])
                new_rows = [x for x in rows if int(x.get('BetId') or 0) not in before_ids]
                settings = (((lst.get('json') or {}).get('Data') or {}).get('Settings') or [])
                mine = next((x for x in settings if str(x.get('SettingId')) == str(created_row_id)), None)
                bal = ((info.get('json') or {}).get('Data') or {}).get('Balance')
                polls.append({'t': time.strftime('%H:%M:%S'), 'new_count': len(new_rows), 'mine': mine, 'balance': bal,
                              'new_rows': new_rows[:2]})
                if new_rows:
                    after_list, after_info = lst, info
                    break
                page.wait_for_timeout(2500)
            store.save_json('auto-generation-polls', polls)
            if after_list is None:
                after_list = parse_fetch(fetch_json(fr, '/WayBet/List'))
                after_info = parse_fetch(fetch_json(fr, '/Member/MemberInfo'))
            store.save_json('waybet-list-after-enable', after_list)
            store.save_json('memberinfo-after-enable', after_info)
            step(res, 'auto_bet_generated_without_manual_dobet', len(new_rows) == 1, rows=new_rows[:2], poll_count=len(polls))
            if new_rows:
                one = new_rows[0]
                step(res, 'auto_bet_shape_matches_single_position_big', int(one.get('BetNo') or 0) == 201201 and float(one.get('BetMoney') or 0) == float(args.amount), row=one)
            page.wait_for_timeout(1200)
            store.shot(page, 'waybet-after-enable')

            # 停止并删除，避免跨期继续真实下注。
            stop_info = delete_info = {'skipped': True}
            try:
                row = fr.locator('#waybet tbody tr', has_text=name)
                row.first.locator('.fn-status').click(force=True)
                page.wait_for_timeout(800)
                with page.expect_response(lambda r: '/WayBet/SuspendOrRun' in r.url, timeout=12000) as stop_ri:
                    fr.locator('.layui-layer:visible .layui-layer-btn0').first.click(force=True)
                stop_resp = stop_ri.value
                stop_info = {'url': stop_resp.url, 'status': stop_resp.status, 'post_data': stop_resp.request.post_data}
                stop_info.update(response_text_json(stop_resp))
                page.wait_for_timeout(900)
                close_layer(fr, page)
                page.wait_for_timeout(1000)
            except Exception as e:
                stop_info = {'error': repr(e)}
            store.save_json('stop-request-response', stop_info)
            stopped = (stop_info.get('response_json') or {}).get('Status') == 1
            step(res, 'stop_after_probe', stopped, response=stop_info.get('response_json'), raw=stop_info if 'error' in stop_info else None)

            try:
                row = fr.locator('#waybet tbody tr', has_text=name)
                row.first.locator('.fn-remove').click(force=True)
                page.wait_for_timeout(800)
                with page.expect_response(lambda r: '/WayBet/Delete' in r.url, timeout=12000) as del_ri:
                    fr.locator('.layui-layer:visible .layui-layer-btn0').first.click(force=True)
                del_resp = del_ri.value
                delete_info = {'url': del_resp.url, 'status': del_resp.status, 'post_data': del_resp.request.post_data}
                delete_info.update(response_text_json(del_resp))
                page.wait_for_timeout(900)
                close_layer(fr, page)
            except Exception as e:
                delete_info = {'error': repr(e)}
            store.save_json('delete-request-response', delete_info)
            deleted = (delete_info.get('response_json') or {}).get('Status') == 1
            step(res, 'delete_after_probe', deleted, response=delete_info.get('response_json'), raw=delete_info if 'error' in delete_info else None)

            final_list = parse_fetch(fetch_json(fr, '/WayBet/List'))
            final_bets = parse_fetch(fetch_json(fr, '/App/GetBetDetails?gameid=2001&pageindex=1&pagesize=20&fail=0'))
            store.save_json('waybet-list-final', final_list)
            store.save_json('betdetails-final', final_bets)
            final_settings = (((final_list.get('json') or {}).get('Data') or {}).get('Settings') or [])
            still_there = [x for x in final_settings if str(x.get('SettingId')) == str(created_row_id)]
            final_rows = (((final_bets.get('json') or {}).get('Data') or {}).get('BetDetails') or [])
            generated_still = [x for x in final_rows if int(x.get('BetId') or 0) not in before_ids]
            step(res, 'deleted_but_generated_bet_not_cancelled', not still_there and (not new_rows or bool(generated_still)), still_there=still_there, generated_still=generated_still[:2])
            store.save_json('waybet-write-taps', write_taps)
            res['passed'] = all(x['passed'] for x in res['steps'])
            if not res['passed']:
                res['failed_steps'] = [x['name'] for x in res['steps'] if not x['passed']]
            return res
    except Exception as e:
        step(res, 'exception', False, error=repr(e))
        res['passed'] = False
        return res
    finally:
        # 异常路径也必须尽最大努力停止/删除，避免真实方式投跨期继续下注。
        cleanup_results = []
        if page and created_row_id and enabled and (not stopped or not deleted):
            try:
                target_fr = fr
                if not target_fr or target_fr not in page.frames:
                    target_fr = next((f for f in page.frames if f.name == 'ifr_main'), None)
                if target_fr:
                    cleanup_results = target_fr.evaluate('''async ({sid_row, needStop, needDelete}) => {
                      const out = [];
                      const sid = (typeof SESSIONID !== 'undefined') ? SESSIONID : '';
                      async function post(path, obj) {
                        const body = new URLSearchParams(obj).toString();
                        const r = await fetch(sid + path, {method:'POST', headers:{'Content-Type':'application/x-www-form-urlencoded; charset=UTF-8','X-Requested-With':'XMLHttpRequest'}, body});
                        return {status:r.status, text:await r.text()};
                      }
                      if (needStop) out.push({op:'stop', result:await post('/WayBet/SuspendOrRun/', {Status:'0', SettingIds:JSON.stringify([sid_row])})});
                      if (needDelete) out.push({op:'delete', result:await post('/WayBet/Delete/', {SettingIds:JSON.stringify([sid_row])})});
                      return out;
                    }''', {'sid_row': created_row_id, 'needStop': not stopped, 'needDelete': not deleted})
                    store.save_json('exception-path-cleanup', cleanup_results)
            except Exception as e:
                try:
                    store.save_json('exception-path-cleanup-error', {'error': repr(e)})
                except Exception:
                    pass
        try:
            if page:
                store.save_page('final-page', page.content())
                store.shot(page, 'final')
        except Exception:
            pass
        try:
            if ctx:
                ctx.close()
            if browser:
                browser.close()
        except Exception:
            pass
        store.save_json('result', res)
        store.index_fp.close()


if __name__ == '__main__':
    result = main()
    print(json.dumps({'passed': result.get('passed'), 'steps': [(x['name'], x['passed']) for x in result.get('steps', [])]}, ensure_ascii=False, indent=2), flush=True)
    raise SystemExit(0 if result.get('passed') else 1)
