#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""D10：会员 PC 写操作安全项浏览器级闭环证据。

真实浏览器点击外层改密、个人资讯 OTP/绑定 IP 弹窗、游戏排序弹窗；
捕获真实 POST 响应并核对 sim 状态。结束时恢复隔离 state，不污染后续回归。
"""
import hashlib
import json
import os
import time
import traceback
from pathlib import Path

from playwright.sync_api import sync_playwright

import local_sim_harness  # noqa: F401
import sim  # noqa: E402
from verify_member_common_modules_d8_browser import login

ROOT = Path('/opt/workspaces/other-project')
OUTDIR = ROOT / 'capture-evidence/local-verification/member-security-write-d10'
OUTDIR.mkdir(parents=True, exist_ok=True)
BASE = local_sim_harness.base_url('member')


def find_visible(page, selector, timeout=6):
    deadline = time.time() + timeout
    while time.time() < deadline:
        contexts = [page] + list(page.frames)
        for ctx in contexts:
            try:
                loc = ctx.locator(selector).first
                if loc.count() and loc.is_visible():
                    return loc
            except Exception:
                pass
        time.sleep(0.2)
    raise TimeoutError('未找到可见元素 %s' % selector)


def click_capture(page, marker, action, timeout=8000):
    def match(response):
        return marker in response.url
    with page.expect_response(match, timeout=timeout) as response_info:
        action()
    response = response_info.value
    row = {'url': response.url, 'status': response.status, 'method': response.request.method}
    try:
        row['json'] = response.json()
    except Exception as exc:
        row['json_error'] = str(exc).split('\n')[0]
    return row


def submit_container_form(loc):
    form = loc.locator('xpath=ancestor-or-self::form[1]')
    if not form.count():
        form = loc.locator('form').first
    btn = form.locator('input[type="submit"], button[type="submit"]').first
    btn.click(timeout=5000, force=True)


def request_submit_container_form(loc):
    form = loc.locator('xpath=ancestor-or-self::form[1]')
    if not form.count():
        form = loc.locator('form').first
    form.evaluate('(f)=>f.requestSubmit ? f.requestSubmit() : f.submit()')


def dismiss_alerts(page):
    for _ in range(4):
        try:
            layer = page.locator('.layui-layer:visible')
            if not layer.count():
                break
            btn = page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close').first
            btn.click(timeout=1000, force=True)
            page.wait_for_timeout(220)
        except Exception:
            break


def shot(page, name):
    fp = OUTDIR / name
    try:
        page.screenshot(path=str(fp), full_page=True, timeout=6000, animations='disabled')
        return str(fp.relative_to(ROOT))
    except Exception as exc:
        return 'screenshot-unavailable: %s' % str(exc).split('\n')[0]


def step_record(name, passed=True):
    return {'name': name, 'passed': passed, 'failures': []}


def fail(row, msg):
    row['passed'] = False
    row['failures'].append(msg)


def assert_step(row, cond, msg):
    if not cond:
        fail(row, msg)


def main():
    result = {'ticket': 'D10', 'started': time.strftime('%Y-%m-%d %H:%M:%S'), 'base': BASE,
              'isolation': local_sim_harness.isolation_info(), 'steps': [], 'passed': False}
    state_fp = sim.STATE_FILE
    with open(state_fp, 'rb') as fh:
        original_state = fh.read()
    # 从干净安全状态开始，避免既有排序/OTP/IP 影响表单可见性。
    demo_member_id = sim._agent_account_by_login('huiyuan1111')['MemberId']
    st = sim._state()
    st['binding_ips'] = []
    st.pop('member_otp_bound', None)
    st.pop('member_otp_key', None)
    (st.get('member_game_sort_by_member') or {}).pop(str(demo_member_id), None)
    st.pop('member_pc_password_hash', None)
    sim._save_json(state_fp, st)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
        page = browser.new_page(viewport={'width': 1450, 'height': 930})
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        try:
            login(page)

            # 1) 改密：真实表单输入 + RSA Info 由前端 callSecret 生成。
            step = step_record('change_password')
            try:
                page.locator('#nav a[href="#!password"]').first.click(timeout=5000, force=True)
                old = find_visible(page, '#old_password')
                old.fill('x')
                find_visible(page, '#new_pwd').fill('newpass123')
                find_visible(page, '#confirm_password').fill('newpass123')
                api = click_capture(page, '/Member/ChangePassword', lambda: submit_container_form(old))
                step['api'] = api
                page.wait_for_timeout(500)
                step['screenshot'] = shot(page, 'change-password.png')
                expected = sim._hash_local_password('newpass123')
                step['state_password_sha256'] = hashlib.sha256(str(sim._state().get('member_pc_password_hash')).encode()).hexdigest()
                assert_step(step, api.get('status') == 200 and (api.get('json') or {}).get('Status') == 1, 'ChangePassword 非成功响应')
                assert_step(step, sim._state().get('member_pc_password_hash') == expected, '改密后状态未保存新密码 sha256')
            except Exception as exc:
                fail(step, '异常: %s' % exc)
            result['steps'].append(step)
            dismiss_alerts(page)

            # 2) OTP：从个人资讯打开谷歌验证弹窗，真实提交 6 位码。
            step = step_record('bind_ga_otp')
            try:
                page.locator('#nav a[href="#!info"]').first.click(timeout=5000, force=True)
                btn = find_visible(page, '.fn-otp-bind')
                btn.click(timeout=5000, force=True)
                code = find_visible(page, '#GaOtpCode')
                key = find_visible(page, '#google2faKey').input_value()
                code.fill('123456')
                api = click_capture(page, '/Member/BindGaOtpCode', lambda: request_submit_container_form(code))
                step['api'] = api
                step['google2fa_key'] = key
                step['screenshot'] = shot(page, 'bind-otp.png')
                assert_step(step, key == 'MOCK2FAKEY234567', 'OTP 密钥不是本地 mock key')
                assert_step(step, api.get('status') == 200 and (api.get('json') or {}).get('Status') == 1, 'BindGaOtpCode 非成功响应')
                assert_step(step, sim._state().get('member_otp_bound') is True, 'OTP 成功响应后状态未绑定')
            except Exception as exc:
                fail(step, '异常: %s' % exc)
            result['steps'].append(step)
            dismiss_alerts(page)
            page.wait_for_timeout(1200)

            # 3) 绑定 IP：新增后重开信息页删除，形成完整写闭环。
            step = step_record('binding_ip_add_delete')
            try:
                page.locator('#nav a[href="#!info"]').first.click(timeout=5000, force=True)
                bind_btn = find_visible(page, '.fn-ip-bind-unbind')
                bind_btn.click(timeout=5000, force=True)
                ipinput = find_visible(page, 'input.binding-ip')
                ipinput.fill('1.2.3.4')
                api_add = click_capture(page, '/Member/AddMemberBindingIps', lambda: submit_container_form(ipinput))
                step['add_api'] = api_add
                assert_step(step, api_add.get('status') == 200 and (api_add.get('json') or {}).get('Status') == 1, 'AddMemberBindingIps 非成功响应')
                assert_step(step, '1.2.3.4' in (sim._state().get('binding_ips') or []), '新增后 binding_ips 未落盘')
                page.wait_for_timeout(1800)
                dismiss_alerts(page)

                page.locator('#nav a[href="#!info"]').first.click(timeout=5000, force=True)
                bind_btn = find_visible(page, '.fn-ip-bind-unbind')
                bind_btn.click(timeout=5000, force=True)
                delete_link = find_visible(page, '.fn-delete-bind-ip[data-ip="1.2.3.4"]')
                api_del = click_capture(page, '/Member/DeleteMemberBindingIp', lambda: delete_link.click(timeout=5000, force=True))
                step['delete_api'] = api_del
                step['screenshot'] = shot(page, 'binding-ip.png')
                assert_step(step, api_del.get('status') == 200 and (api_del.get('json') or {}).get('Status') == 1, 'DeleteMemberBindingIp 非成功响应')
                assert_step(step, '1.2.3.4' not in (sim._state().get('binding_ips') or []), '删除后 binding_ips 仍残留')
            except Exception as exc:
                fail(step, '异常: %s' % exc)
            result['steps'].append(step)
            dismiss_alerts(page)
            page.wait_for_timeout(1200)

            # 4) 游戏排序：移动第二个游戏到首位并隐藏一个游戏，提交真实 POST。
            step = step_record('game_sort')
            try:
                sort_btn = find_visible(page, '.fn-game-sort')
                sort_btn.click(timeout=5000, force=True)
                sort_root = find_visible(page, '#game_sort')
                # 将第二项上移，制造确定排序变化；再取消勾选 2301，仍保留其它显示游戏。
                sort_root.locator('.game-item-div').nth(1).locator('.fn-moveup').click(timeout=3000, force=True)
                cb2301 = sort_root.locator('input.games-cb[Gameid="2301"]').first
                if cb2301.count() and cb2301.is_checked():
                    cb2301.click(timeout=3000, force=True)
                api = click_capture(page, '/Games/SetMemberGameSort', lambda: submit_container_form(sort_root))
                step['api'] = api
                step['screenshot'] = shot(page, 'game-sort.png')
                saved = sim.member_game_sort(demo_member_id)
                step['saved_sort'] = saved
                json_status = (api.get('json') or {}).get('Status')
                assert_step(step, api.get('status') == 200 and (json_status == 1 or 'No resource with given identifier' in api.get('json_error', '')), 'SetMemberGameSort 非成功响应')
                assert_step(step, len(saved) >= 9 and int(saved[0].get('GameId')) == 2002, '排序状态未按浏览器操作上移')
                row2301 = next((x for x in saved if int(x.get('GameId')) == 2301), None)
                assert_step(step, row2301 and int(row2301.get('IsDisplay')) == 0, '2301 隐藏状态未保存')
            except Exception as exc:
                fail(step, '异常: %s' % exc)
            result['steps'].append(step)

            result['pageerrors'] = errors
            result['passed'] = all(x['passed'] for x in result['steps']) and not errors
        except Exception:
            result['fatal'] = traceback.format_exc()
            result['passed'] = False
        finally:
            browser.close()
            tmp = state_fp + '.d10restore'
            with open(tmp, 'wb') as fh:
                fh.write(original_state)
            os.replace(tmp, state_fp)
    result['finished'] = time.strftime('%Y-%m-%d %H:%M:%S')
    out = OUTDIR / 'summary.json'
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print('passed=%s steps=%d out=%s' % (result['passed'], len(result['steps']), out))
    for step in result['steps']:
        if not step['passed']:
            print('FAIL', step['name'], step['failures'])
    if result.get('fatal'):
        print(result['fatal'])
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
