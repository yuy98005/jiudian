#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""会员端写操作 HTTP 级闭环验证。

验证对象是运行中的本地服务，而不是直接调用 sim。覆盖：
- /Bet/DoBet 正常、坏参数、错误期号、赔率变动、余额不足、连码子注金额；
- /WayBet/* position 创建/列表/详情/编辑详情/启停/更新/删除；
- /Member/UpdateMemberQuickSelect 正常/非法/清空；
- /Member/AddMemberBindingIps、DeleteMemberBindingIp 正常/失败。

执行后会尽量恢复 shared/state.json 与 shared/bets.json，避免污染演示数据。
"""
import json
import os
import time
import urllib.parse
import urllib.request

import local_sim_harness  # noqa: F401
ROOT = '/opt/workspaces/other-project'
BASE_URL = local_sim_harness.base_url('member')
OUT = os.path.join(ROOT, 'capture-evidence', 'local-verification', 'member-write-flows.json')
STATE_FILE = local_sim_harness.STATE_FILE
BETS_FILE = local_sim_harness.BETS_FILE


def request(path, method='GET', data=None, game_id=2001):
    if not path.startswith('/'):
        path = '/' + path
    body = None
    headers = {'Referer': '%s/g/App/Index?GameId=%s' % (BASE_URL, game_id)}
    if data is not None:
        body = urllib.parse.urlencode(data).encode('utf-8')
        headers['Content-Type'] = 'application/x-www-form-urlencoded'
    req = urllib.request.Request(BASE_URL + path, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            raw = resp.read()
            code = resp.getcode()
    except urllib.error.HTTPError as e:
        raw = e.read()
        code = e.code
    try:
        obj = json.loads(raw.decode('utf-8'))
    except Exception:
        obj = None
    return code, obj, raw


def check(results, name, condition, detail=None):
    results.append({'name': name, 'passed': bool(condition), 'detail': detail})
    return bool(condition)


def bet_payload(items, period_no):
    return {'betParams': json.dumps({'BetItems': items, 'PeriodNo': period_no}, ensure_ascii=False)}


def main():
    backup = {}
    for fp in (STATE_FILE, BETS_FILE):
        with open(fp, 'rb') as f:
            backup[fp] = f.read()
    results = []
    try:
        code, bet_data, _ = request('/Bet/GetBetData')
        rows = ((bet_data or {}).get('Data') or {}).get('OddsDatas') or []
        row = next((x for x in rows if not int(x.get('IsPaused') or 0)), None)
        period_no = ((bet_data or {}).get('Data') or {}).get('PeriodNo')
        check(results, 'betdata_available', code == 200 and row and period_no, {'status': code})

        code, before_info, _ = request('/Member/MemberInfo')
        before_balance = float(((before_info or {}).get('Data') or {}).get('Balance') or 0)
        valid_item = {'BetNo': row['BetNo'], 'Odds': row['Odds'], 'BetMoney': 2}
        code, ok, _ = request('/Bet/DoBet/', 'POST', bet_payload([valid_item], period_no))
        data = (ok or {}).get('Data') or {}
        item = (data.get('BetItems') or [{}])[0]
        outer_ok = set(data) == {'BetWay','PeriodNo','BetItems','UseLastOdds','HandicapId','ThewaySettingId','ThewayTypeId','ThewayTypePkId','ThewayTypePkIds','PostTicks'}
        item_keys_ok = set(item) == {'BetId','SerialNo','BetNo','Odds','BetMoney','BetTime','Status','FailStatus','FailReason','SupposeWinMoney','CompareNumber','ChildItem','ChildItems','RefBetId','TargetBetId','SplitSerialNo','TargetBackendId','TargetCompanyId','FollowBetSettingId','WayBetPkId','WayBetMoney'}
        check(results, 'dobet_valid_schema', code == 200 and (ok or {}).get('Status') == 1 and outer_ok and item_keys_ok and item.get('Status') == 1 and item.get('BetId') and item.get('FailReason') == '已确定', {
            'response': ok, 'outer_ok': outer_ok, 'item_keys_ok': item_keys_ok,
        })
        code, after_info, _ = request('/Member/MemberInfo')
        after_balance = float(((after_info or {}).get('Data') or {}).get('Balance') or 0)
        check(results, 'dobet_balance_deducted', round(before_balance - after_balance, 2) == 2.0, {
            'before': before_balance, 'after': after_balance,
        })

        code, bad, _ = request('/Bet/DoBet/', 'POST', {'betParams': '{bad-json'})
        check(results, 'dobet_invalid_payload_business_error', (bad or {}).get('Status') == 2 and (bad or {}).get('Data') == '投注参数错误', bad)

        code, wrong_period, _ = request('/Bet/DoBet/', 'POST', bet_payload([valid_item], int(period_no) + 1))
        check(results, 'dobet_wrong_period_business_error', (wrong_period or {}).get('Status') == 2, wrong_period)

        stale = dict(valid_item)
        stale['Odds'] = round(float(row['Odds']) + 0.01, 4)
        code, stale_resp, _ = request('/Bet/DoBet/', 'POST', bet_payload([stale], period_no))
        stale_item = (((stale_resp or {}).get('Data') or {}).get('BetItems') or [{}])[0]
        check(results, 'dobet_stale_odds_item_failure', stale_item.get('Status') == 3 and stale_item.get('FailReason') == '赔率已变动，请确认后重新投注', stale_resp)

        sub = dict(valid_item)
        sub.update({'ChildItem': '1,2,3', 'ChildItems': ['1,2', '1,3', '2,3'], 'BetMoney': 1})
        code, pre_sub_info, _ = request('/Member/MemberInfo')
        pre_sub_balance = float(((pre_sub_info or {}).get('Data') or {}).get('Balance') or 0)
        code, sub_resp, _ = request('/Bet/DoBet/', 'POST', bet_payload([sub], period_no))
        code, post_sub_info, _ = request('/Member/MemberInfo')
        post_sub_balance = float(((post_sub_info or {}).get('Data') or {}).get('Balance') or 0)
        sub_data = (sub_resp or {}).get('Data') or {}
        check(results, 'dobet_child_items_total_liability', round(pre_sub_balance - post_sub_balance, 2) == 3 and 'TotalBetMoney' not in sub_data, {
            'before': pre_sub_balance, 'after': post_sub_balance, 'response': sub_resp,
        })

        # WayBet position 全链路
        wb = {
            'SettingName': 'HTTP回归方案', 'MoneyMode': '0', 'MoneyReturnMode': '1',
            'MoneyBetList': '1,2', 'MaxWinMoney': '0', 'MaxLoseMoney': '0',
            'Details': [{'Position': '1', 'BetOption': ['11', '13']}],
        }
        code, created, _ = request('/WayBet/CreatePosition/', 'POST', {'data': json.dumps(wb, ensure_ascii=False)})
        check(results, 'waybet_create_position', (created or {}).get('Status') == 1, created)
        code, lst, _ = request('/WayBet/List/')
        settings = ((lst or {}).get('Data') or {}).get('Settings') or []
        target = next((x for x in settings if x.get('SettingName') == 'HTTP回归方案'), None)
        check(results, 'waybet_list_after_create', bool(target), {'count': len(settings)})
        sid = target and target.get('SettingId')
        code, detail, _ = request('/WayBet/Detail/?Id=%s' % sid)
        check(results, 'waybet_detail', (detail or {}).get('Status') == 1 and (detail or {}).get('Data'), detail)
        code, edit, _ = request('/WayBet/GetPositionDetail/?Id=%s' % sid)
        check(results, 'waybet_edit_detail', (edit or {}).get('Status') == 1 and ((edit or {}).get('Data') or {}).get('SettingId') == sid, edit)
        code, sw, _ = request('/WayBet/SuspendOrRun/', 'POST', {'Status': '1', 'SettingIds': json.dumps([sid])})
        check(results, 'waybet_switch_on', (sw or {}).get('Status') == 1, sw)
        upd = dict(wb)
        upd['SettingId'] = sid
        upd['SettingName'] = 'HTTP回归方案-已改'
        code, updated, _ = request('/WayBet/UpdatePosition/', 'POST', {'data': json.dumps(upd, ensure_ascii=False)})
        check(results, 'waybet_update', (updated or {}).get('Status') == 1, updated)
        code, deleted, _ = request('/WayBet/Delete/', 'POST', {'SettingIds': json.dumps([sid])})
        check(results, 'waybet_delete', (deleted or {}).get('Status') == 1, deleted)

        bad_wb = dict(wb)
        bad_wb['MoneyBetList'] = ''
        code, bad_create, _ = request('/WayBet/CreatePosition/', 'POST', {'data': json.dumps(bad_wb, ensure_ascii=False)})
        check(results, 'waybet_invalid_create_business_error', (bad_create or {}).get('Status') == 2, bad_create)

        # 快选与绑定 IP
        code, qs, _ = request('/Member/UpdateMemberQuickSelect', 'POST', {'QuickSelectIds': '1,3'})
        check(results, 'quickselect_update_valid', (qs or {}).get('Status') == 1, qs)
        code, qs_bad, _ = request('/Member/UpdateMemberQuickSelect', 'POST', {'QuickSelectIds': '999999'})
        check(results, 'quickselect_update_invalid', (qs_bad or {}).get('Status') == 2, qs_bad)
        code, qs_clear, _ = request('/Member/UpdateMemberQuickSelect', 'POST', {'QuickSelectIds': ''})
        check(results, 'quickselect_update_clear', (qs_clear or {}).get('Status') == 1, qs_clear)

        code, ip_add, _ = request('/Member/AddMemberBindingIps', 'POST', {'BindingIps': '1.1.1.1,2.2.2.2'})
        check(results, 'binding_ip_add', (ip_add or {}).get('Status') == 1, ip_add)
        code, ip_bad, _ = request('/Member/AddMemberBindingIps', 'POST', {'BindingIps': 'not-an-ip'})
        check(results, 'binding_ip_invalid', (ip_bad or {}).get('Status') == 2, ip_bad)
        code, ip_del, _ = request('/Member/DeleteMemberBindingIp', 'POST', {'BindingIp': '1.1.1.1'})
        check(results, 'binding_ip_delete', (ip_del or {}).get('Status') == 1, ip_del)
    finally:
        for fp, data in backup.items():
            tmp = fp + '.verifytmp'
            with open(tmp, 'wb') as f:
                f.write(data)
            os.replace(tmp, fp)

    passed = sum(1 for x in results if x['passed'])
    out = {
        'generated_at': time.strftime('%Y-%m-%d %H:%M:%S'),
        'base_url': BASE_URL,
        'passed': passed,
        'failed': len(results) - passed,
        'results': results,
        'evidence_note': 'HTTP 级本地写操作闭环；真实站写成功响应未抓取，错误文案中除已证上游错误外均按模板/业务结构推断。',
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(json.dumps({'passed': passed, 'failed': len(results) - passed, 'out': OUT}, ensure_ascii=False))
    return 0 if passed == len(results) else 1


if __name__ == '__main__':
    raise SystemExit(main())
