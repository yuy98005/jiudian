#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本地代理端初始化状态机浏览器验收。

覆盖：未退水拦截 → 上级退水完成 → 首次登录 BindOtp → 跳过 OTP → 强制自定义账号 → 新密码/自定义账号进后台。
只访问 127.0.0.1:18083；测试前后恢复 shared/state.json。
"""
import json, os, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding

import local_sim_harness  # noqa: F401
ROOT = Path('/opt/workspaces/other-project')
sys.path.insert(0, str(ROOT/'shared'))
import sim

BASE = local_sim_harness.base_url('agent')
OUT = ROOT/'capture-evidence'/'local-verification'/'agent-init-browser'
OUT.mkdir(parents=True, exist_ok=True)


def enc(text):
    key = serialization.load_pem_private_key(open(os.path.join(sim.BASE,'local_rsa_private.pem'),'rb').read(), password=None).public_key()
    return key.encrypt(text.encode(), padding.PKCS1v15()).hex().upper()


def create_account(account, password):
    payload = {
        'Info': enc(account + ',' + password), 'ParentId': '0', 'MemberLevel': '3',
        'Nickname': '初始化浏览器验收', 'AccountMemo': '', 'MoneyType': '1',
        'BalanceGroupSetting': [{'BalanceGroup': '1', 'TotalHoldRate': '0', 'ParentHoldRateQuick': '0', 'Amount': '0'}],
        'CompetitionSetting': [], 'IsParentHoldSell': True, 'IsMultipleBet': True,
        'HoldSetting': [{'GameId': gid, 'HoldRate': '0'} for gid in sim.GAME_CONFIGS],
    }
    r = sim.api_agent_create_member({'Data': json.dumps(payload, ensure_ascii=False)})
    if r.get('Status') != 1:
        raise RuntimeError('create failed: %r' % r)
    return int(r['Data'])


def finish_returnwater(mid):
    payload = {
        'MemberId': str(mid), 'GameId': '2001',
        'EarnWaterHandicap': [{'BalanceGroup': 1, 'CompetitionId': '', 'ParentEarnWater': '0', 'HandicapIds': ['1','2','3','4','5','6','7','8','9']}],
        'SyncLimitWaterGameIds': [], 'CompetitionId': None, 'IsDefaultSource': False,
        'LimitWaterSetting': [{
            'MarketTypeId': 21001, 'OneBetMin': '2', 'OneBetMax': '50000', 'OneItemMax': '300000',
            'WaterSetting': [{'HandicapId': str(h), 'MarketTypeId': '21001', 'WaterRate': '0.865'} for h in range(1, 10)],
        }],
    }
    r = sim.api_agent_update_member_limit_water({'Data': json.dumps(payload, ensure_ascii=False)})
    if r.get('Status') != 1:
        raise RuntimeError('returnwater failed: %r' % r)


def login(page, account, password):
    page.goto(BASE + '/Member/Login', wait_until='domcontentloaded', timeout=15000)
    page.wait_for_selector('input[name="account"]', timeout=10000)
    page.locator('input[name="account"]').fill(account)
    page.locator('input[name="password"]').fill(password)
    page.locator('#btn_submit,input[type="submit"]').first.click()
    page.wait_for_timeout(2500)


def main():
    state0 = open(sim.STATE_FILE, 'rb').read()
    suffix = str(int(time.time()))[-6:]
    account = 'e2e' + suffix
    oldpw = 'pw' + suffix
    custom = 'zc' + suffix
    newpw = 'np' + suffix
    res = {'passed': False, 'steps': [], 'account': account, 'custom_account': custom}
    def step(name, **kw):
        res['steps'].append(dict(name=name, **kw)); print('STEP', name, kw, flush=True)
    browser = None
    try:
        mid = create_account(account, oldpw)
        step('created', member_id=mid)
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
            ctx = browser.new_context(viewport={'width': 1400, 'height': 900})
            page = ctx.new_page()
            errors=[]; page.on('pageerror', lambda e: errors.append(str(e)))
            # 1. 未完成退水：登录必须被业务拦截。
            login(page, account, oldpw)
            txt1 = page.locator('body').inner_text()
            step('blocked_before_returnwater', seen='初始设置未完成' in txt1, text=txt1[-500:])
            if '初始设置未完成' not in txt1: raise RuntimeError('initial block not shown')
            # 2. 上级完成退水后，再登录进入 BindOtp。
            finish_returnwater(mid)
            login(page, account, oldpw)
            page.wait_for_url('**/Member/BindOtp*', timeout=12000)
            step('bind_otp_reached', url=page.url)
            page.wait_for_selector('#giveup', timeout=10000)
            page.screenshot(path=str(OUT/'bind-otp.png'), full_page=True)
            (OUT/'bind-otp.html').write_text(page.content(), encoding='utf-8')
            key = page.locator('#google2faKey').input_value()
            step('otp_qrcode_loaded', key_len=len(key), key_present=bool(key))
            page.locator('#giveup').click()
            page.wait_for_timeout(1000)
            (OUT/'otp-confirm-1.html').write_text(page.content(), encoding='utf-8')
            page.locator('.layui-layer-btn a', has_text='暂不绑订').last.click()
            page.wait_for_timeout(1200)
            (OUT/'otp-confirm-2.html').write_text(page.content(), encoding='utf-8')
            page.locator('.layui-layer-btn a', has_text='暂不绑订').last.click()
            page.wait_for_url('**/Member/ChangeCustomAccount*', timeout=12000)
            step('custom_page_reached', url=page.url)
            page.wait_for_selector('#custom_account', timeout=10000)
            page.screenshot(path=str(OUT/'custom-account.png'), full_page=True)
            # 3. 设置自定义账号，新密码立即生效。
            page.locator('#custom_account').fill(custom)
            page.locator('#old_password').fill(oldpw)
            page.locator('#new_pwd').fill(newpw)
            page.locator('#confirm_password').fill(newpw)
            page.locator('#btn_submit').click()
            page.wait_for_url('**/App/Index*', timeout=12000)
            page.wait_for_timeout(2500)
            step('app_after_custom', url=page.url)
            # 4. 用自定义账号 + 新密码重新登录验证。
            ctx2 = browser.new_context(viewport={'width': 1400, 'height': 900})
            page2 = ctx2.new_page()
            page2.on('pageerror', lambda e: errors.append(str(e)))
            login(page2, custom, newpw)
            page2.wait_for_url('**/App/Index*', timeout=12000)
            page2.wait_for_timeout(2500)
            step('custom_login_success', url=page2.url)
            row = sim._agent_account_find(mid)
            checks = {
                'returnwater_done': bool(row.get('ReturnWaterDone')),
                'otp_done': bool(row.get('OtpDone')),
                'custom_done': bool(row.get('CustomDone')),
                'custom_account': row.get('CustomAccount') == custom,
                'no_plain_password': oldpw not in json.dumps(row, ensure_ascii=False) and newpw not in json.dumps(row, ensure_ascii=False),
                'page_errors': not errors,
            }
            step('state_checks', **checks, errors=errors[:3])
            res['passed'] = all(checks.values())
            ctx2.close(); ctx.close()
    except Exception as e:
        step('exception', error=repr(e)); res['exception'] = repr(e)
    finally:
        try:
            if browser: browser.close()
        except Exception:
            pass
        tmp = sim.STATE_FILE + '.restoretmp'
        with open(tmp, 'wb') as f: f.write(state0)
        os.replace(tmp, sim.STATE_FILE)
    (OUT/'result.json').write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(res, ensure_ascii=False, indent=2))
    if not res['passed']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
