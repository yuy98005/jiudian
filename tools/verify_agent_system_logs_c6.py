#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""C6 本地浏览器验收：真实写操作产生日志，四类日志页可查询回读。"""
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import local_sim_harness  # noqa: F401
ROOT = Path('/opt/workspaces/other-project')
sys.path.insert(0, str(ROOT / 'shared'))
import sim  # noqa: E402
from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import padding  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

BASE = local_sim_harness.base_url('agent')
OUT = ROOT / 'capture-evidence' / 'agent-system-logs-c6'
OUT.mkdir(parents=True, exist_ok=True)


def enc(text):
    key = serialization.load_pem_private_key(
        open(os.path.join(sim.BASE, 'local_rsa_private.pem'), 'rb').read(), password=None).public_key()
    return key.encrypt(text.encode('utf-8'), padding.PKCS1v15()).hex().upper()


def data_payload(obj):
    return {'Data': json.dumps(obj, ensure_ascii=False)}


def finish_returnwater(mid):
    payload = {'MemberId': str(mid), 'GameId': '2001', 'LimitWaterSetting': [
        {'MarketTypeId': 21001, 'OneBetMin': '2', 'OneBetMax': '50000', 'OneItemMax': '300000',
         'WaterSetting': [{'HandicapId': str(h), 'MarketTypeId': '21001', 'WaterRate': '0.865'} for h in range(1, 10)]}
    ], 'EarnWaterHandicap': [{'BalanceGroup': 1, 'CompetitionId': '', 'ParentEarnWater': '0', 'HandicapIds': ['1']}],
       'SyncLimitWaterGameIds': [], 'CompetitionId': None, 'IsDefaultSource': False}
    assert sim.api_agent_update_member_limit_water(data_payload(payload)) == {'Status': 1, 'Data': None}


def setup_business_rows():
    suffix = str(int(time.time()))[-6:]
    account = 'c6b' + suffix
    op_account = 'c6o' + suffix
    notice_text = 'C6浏览器验收' + suffix
    result = {'account': account, 'operator_account': op_account, 'notice_text': notice_text, 'operations': []}

    payload = {
        'Info': enc(account + ',pw123456'), 'ParentId': '0', 'MemberLevel': '3',
        'Nickname': 'C6浏览器', 'AccountMemo': '', 'MoneyType': '1',
        'BalanceGroupSetting': [{'BalanceGroup': '1', 'TotalHoldRate': '0', 'ParentHoldRateQuick': '0', 'Amount': '88'}],
        'CompetitionSetting': [], 'IsParentHoldSell': True, 'IsMultipleBet': True,
        'HoldSetting': [{'GameId': gid, 'HoldRate': '0'} for gid in sim.GAME_CONFIGS],
    }
    created = sim.api_agent_create_member(data_payload(payload))
    assert created['Status'] == 1, created
    mid = int(created['Data'])
    result['member_id'] = mid
    result['operations'].append('create_member')
    finish_returnwater(mid)
    result['operations'].append('update_returnwater')

    upd = {'MemberId': str(mid), 'Info': enc(str(mid) + ',newpw123'), 'MemberLevel': '3',
           'Nickname': 'C6浏览器改', 'BalanceGroupSetting': [{'Amount': '188'}]}
    assert sim.api_agent_update_member_setting(data_payload(upd)) == {'Status': 1, 'Data': None}
    result['operations'].append('update_member_setting')
    assert sim.api_agent_member_status_write({'MemberId': [str(mid)], 'GameId': ['2001']}, 'IsLocked', True) == {'Status': 1, 'Data': None}
    assert sim.api_agent_member_status_write({'MemberId': [str(mid)], 'GameId': ['2001']}, 'IsLocked', False) == {'Status': 1, 'Data': None}
    result['operations'].append('lock_unlock_member')

    login = sim.api_agent_do_login({'_client_ip': ['10.0.0.18']}, {'Info': enc(account + ',newpw123')})
    assert login['Status'] == 1, login
    sim.api_agent_logout({'_local_memberid': [str(mid)]})
    result['operations'].append('member_login_logout')

    st = sim._state(); old_notice_perm = st.get('agent_notice_write_enabled'); old_log_view = st.get('agent_system_notice_log_view_enabled')
    st['agent_notice_write_enabled'] = True; st['agent_system_notice_log_view_enabled'] = False; sim._save_json(sim.STATE_FILE, st)
    def notice_payload(**kw):
        row = {'NoticeContent': notice_text, 'ShowOrder': '2', 'IsUsed': 'true',
               'IsOperatorEnabled': 'true', 'IsMemberEnabled': 'true'}
        row.update(kw)
        return {'data': [json.dumps(row, ensure_ascii=False)]}
    assert sim.api_agent_notice_save(notice_payload(), create=True) == {'Status': 1, 'Data': '保存成功'}
    nrow = next(x for x in sim.api_agent_notice_list({})['Data']['Details'] if x['NoticeContent'] == notice_text)
    assert sim.api_agent_notice_save(notice_payload(NoticeId=nrow['NoticeId'], NoticeContent=notice_text + '改'), create=False) == {'Status': 1, 'Data': '保存成功'}
    assert sim.api_agent_notice_delete({'noticeid': [str(nrow['NoticeId'])]}) == {'Status': 1, 'Data': '删除成功'}
    st = sim._state(); st['agent_notice_write_enabled'] = old_notice_perm; st['agent_system_notice_log_view_enabled'] = False; sim._save_json(sim.STATE_FILE, st)
    result['operations'].append('notice_create_update_delete')

    group_id = str(sim._operator_group_rows()[0]['GroupId'])
    payload = {'GroupId': [group_id], 'GameId': ['2001'], 'FirstName': 'C6', 'LastName': '管理员',
               'Telephone': '', 'Remark': '', 'HideDigits': '0', 'Info': enc(op_account + ',pwd123')}
    assert sim.api_operator_create({'Data': json.dumps(payload, ensure_ascii=False)}) == {'Status': 1, 'Data': '保存成功'}
    op = next(x for x in sim._operator_rows() if x.get('Account') == op_account)
    opmid = int(op['MemberId'])
    result['operator_id'] = opmid
    login = sim.api_agent_do_login({'_client_ip': ['10.0.0.19']}, {'Info': enc(op_account + ',pwd123')})
    assert login['Status'] == 1 and int(login['_local_memberid']) == opmid, login
    sim.api_agent_logout({'_local_memberid': [str(opmid)]})
    result['operations'].append('operator_login_logout')
    return result


def http_json(path, params):
    url = BASE + path + '?' + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url, timeout=8) as r:
        return json.loads(r.read().decode('utf-8'))


def login_page(page):
    page.goto(BASE + '/')
    page.fill('input[name=SafeCode]', 'x'); page.eval_on_selector('form[action="/App/TestSpeed"]','f=>f.removeAttribute("target")');page.click('input[type=submit]'); page.wait_for_timeout(500)
    if page.locator('.fn-line-type[name="0"]').count():
        page.click('.fn-line-type[name="0"]'); page.wait_for_timeout(200)
    if page.locator('.fn-device-type[name="0"]').count():
        page.click('.fn-device-type[name="0"]'); page.wait_for_timeout(200)
    page.locator('a.url').first.click(); page.wait_for_timeout(700)
    page.fill('input[name=account]', 'zzkk688888'); page.fill('input[name=password]', 'x')
    page.click('#btn_submit'); page.wait_for_timeout(2600)
    if page.locator('.fn-agree').count():
        page.locator('.fn-agree').first.click(force=True); page.wait_for_timeout(1600)
    for _ in range(4):
        if not page.locator('.layui-layer:visible').count():
            break
        layer = page.locator('.layui-layer:visible').first
        if layer.locator('.layui-layer-btn0').count():
            layer.locator('.layui-layer-btn0').first.click(force=True)
        else:
            layer.locator('.layui-layer-close').first.click(force=True)
        page.wait_for_timeout(300)


def main():
    setup = setup_business_rows()
    notice_default = http_json('/SystemLog/GetNoticeLogs', {})
    st = sim._state(); st['agent_system_notice_log_view_enabled'] = True; sim._save_json(sim.STATE_FILE, st)
    api_checks = {
        'memberlogin': http_json('/Member/GetLoginLog', {'memberid': setup['member_id']}),
        'membermanage': http_json('/Member/GetManageLog', {'memberid': setup['member_id'], 'gameid': 2001}),
        'notice_default': notice_default,
        'notice': http_json('/SystemLog/GetNoticeLogs', {}),
        'operator': http_json('/Operator/GetLoginLog', {'memberid': setup['operator_id']}),
    }
    res = {'setup': setup, 'api_checks': api_checks, 'steps': [], 'errors': []}
    def step(name, ok, detail=None):
        res['steps'].append({'name': name, 'passed': bool(ok), 'detail': detail})

    step('api_memberlogin_row', api_checks['memberlogin']['Data']['RecordCount'] >= 1 and api_checks['memberlogin']['Data']['Data'][0]['LogoutReason'] == '手动退出')
    step('api_membermanage_rows', api_checks['membermanage']['Data']['RecordCount'] >= 5 and '修改会员额度' in json.dumps(api_checks['membermanage'], ensure_ascii=False))
    step('api_notice_permission_boundary', api_checks['notice_default'] == {'Status': 2, 'Data': '对不起，您没有操作权限。'}, api_checks['notice_default'])
    step('api_notice_rows', setup['notice_text'] in json.dumps(api_checks['notice'], ensure_ascii=False) and '删除公告' in json.dumps(api_checks['notice'], ensure_ascii=False))
    step('api_operator_row', api_checks['operator']['Data']['RecordCount'] >= 1 and api_checks['operator']['Data']['Data'][0]['ClientIp'] == '10.0.0.19')

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
        page = browser.new_context(viewport={'width': 1600, 'height': 950}).new_page()
        page.set_default_timeout(7000)
        page.on('pageerror', lambda e: res['errors'].append(str(e)))
        try:
            login_page(page)
            def open_hash(name, hashv, selector, must_text, shot):
                page.evaluate("G.util.setHash(%s)" % json.dumps(hashv))
                page.wait_for_timeout(5600)
                loc = page.locator(selector).first
                text = loc.inner_text() if loc.count() else ''
                page.screenshot(path=str(OUT / shot), full_page=False)
                return {
                    'hash': page.evaluate('location.hash'),
                    'rows': page.locator(selector + ' #tbody tr').count(),
                    'text': text[:600],
                    'ok': loc.count() > 0 and all(x in text for x in must_text) and '暂无数据' not in text,
                }

            d = open_hash('memberlogin', '#!log.memberlogin?memberid=%s&account=%s&nickname=C6浏览器&gameid=2001' % (setup['member_id'], setup['account']),
                          '#memberlogin', ['手动退出'], 'memberlogin.png')
            step('browser_memberlogin_readback', d['ok'], d)
            d = open_hash('membermanage', '#!log.membermanage?memberid=%s&account=%s&nickname=C6浏览器&gameid=2001' % (setup['member_id'], setup['account']),
                          '#membermanage', ['修改会员额度', '额度 88', '额度 188', '修改投注限制', '修改退水设定'], 'membermanage.png')
            step('browser_membermanage_readback', d['ok'], d)
            d = open_hash('notice', '#!log.log', '#notice', ['删除公告', setup['notice_text']], 'system-notice-log.png')
            step('browser_notice_log_readback', d['ok'], d)
            d = open_hash('operator', '#!operator.log?memberid=%s&account=%s&operatorname=C6管理员' % (setup['operator_id'], setup['operator_account']),
                          '#memberlogin', ['10.0.0.19', '手动退出'], 'operator-login-log.png')
            step('browser_operator_log_readback', d['ok'], d)
        except Exception as e:
            res['exception'] = str(e)
        browser.close()

    st = sim._state(); st['agent_system_notice_log_view_enabled'] = False; sim._save_json(sim.STATE_FILE, st)
    required = {'api_memberlogin_row', 'api_membermanage_rows', 'api_notice_permission_boundary', 'api_notice_rows', 'api_operator_row',
                'browser_memberlogin_readback', 'browser_membermanage_readback', 'browser_notice_log_readback', 'browser_operator_log_readback'}
    seen = {x['name'] for x in res['steps']}
    res['missing_steps'] = sorted(required - seen)
    res['passed'] = all(x['passed'] for x in res['steps']) and not res['errors'] and 'exception' not in res and not res['missing_steps']
    (OUT / 'result.json').write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'passed': res['passed'], 'steps': [(x['name'], x['passed']) for x in res['steps']],
                      'missing': res['missing_steps'], 'errors': res['errors'], 'exception': res.get('exception'),
                      'evidence': str(OUT)}, ensure_ascii=False, indent=2))
    return 0 if res['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
