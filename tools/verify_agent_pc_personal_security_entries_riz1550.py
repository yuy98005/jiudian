#!/usr/bin/env python3
"""RIZ-1550 agent PC security entries, negative states, and isolated IP recovery."""

from __future__ import annotations

import argparse
import json
import os
import time
import traceback
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
ENDPOINTS = {
    'change_password': '/member/changepassword',
    'bind_otp': '/member/bindgaotpcode',
    'add_ip': '/member/addmemberbindingips',
    'delete_ip': '/member/deletememberbindingip',
    'skip_otp': '/member/skipotp',
    'do_bet': '/bet/dobet',
}


def visible_in_contexts(page, selector):
    for ctx in [page] + list(page.frames):
        try:
            loc = ctx.locator(selector).first
            if loc.count() and loc.is_visible():
                return loc
        except Exception:
            pass
    return None


def any_visible(page, selector):
    return visible_in_contexts(page, selector) is not None


def find_visible(page, selector, timeout=8):
    deadline = time.time() + timeout
    while time.time() < deadline:
        found = visible_in_contexts(page, selector)
        if found is not None:
            return found
        time.sleep(0.1)
    raise TimeoutError('visible element not found: ' + selector)


def shot(page, out: Path, name: str):
    page.screenshot(path=str(out / name), full_page=True, timeout=8000, animations='disabled')
    return name


def layer_texts(page):
    rows = []
    for ctx in [page] + list(page.frames):
        try:
            layers = ctx.locator('.layui-layer:visible')
            for index in range(layers.count()):
                layer = layers.nth(index)
                if layer.is_visible():
                    rows.append(' '.join((layer.inner_text() or '').split()))
        except Exception:
            continue
    return rows


def wait_layer_text(page, expected, timeout=4):
    deadline = time.time() + timeout
    seen = []
    while time.time() < deadline:
        seen = layer_texts(page)
        if any(expected in text for text in seen):
            return True, seen
        time.sleep(0.05)
    return False, seen


def close_layer_with_text(page, expected):
    for ctx in [page] + list(page.frames):
        try:
            layers = ctx.locator('.layui-layer:visible')
            for index in reversed(range(layers.count())):
                layer = layers.nth(index)
                if expected not in (layer.inner_text() or ''):
                    continue
                layer.locator('.layui-layer-btn0, .layui-layer-close').first.click(timeout=1500, force=True)
                return True
        except Exception:
            pass
    return False


def click_capture(page, marker, action, timeout=8000):
    with page.expect_response(lambda response: marker in response.url.lower(), timeout=timeout) as pending:
        action()
    response = pending.value
    row = {'url_path': urlsplit(response.url).path, 'status': response.status,
           'method': response.request.method}
    try:
        payload = response.json()
        row['json'] = {'Status': payload.get('Status'), 'Data': payload.get('Data')}
    except Exception as exc:
        row['json_error'] = str(exc).split('\n', 1)[0][:160]
    return row


def response_is_expected(response, status, data):
    payload = response.get('json') or {}
    return response.get('status') == 200 and payload.get('Status') == status and payload.get('Data') == data


def security_snapshot(state_path: Path):
    state = json.loads(state_path.read_text(encoding='utf-8'))
    row = next((r for r in state.get('agent_accounts', [])
                if int(r.get('MemberId') or 0) == 4327465), {})
    return {
        'password_hash_present': bool(row.get('PasswordHash')),
        'agent_otp_bound': bool(row.get('IsBindingOtp')),
        'member_otp_bound': bool(state.get('member_otp_bound')),
        'otp_key_present': bool(state.get('member_otp_key')),
        'binding_ip_count': len(state.get('binding_ips') or []),
    }


def prepare_security_state(state_path: Path):
    state = json.loads(state_path.read_text(encoding='utf-8'))
    state['binding_ips'] = []
    for key in ('member_otp_bound', 'member_otp_key'):
        state.pop(key, None)
    for row in state.get('agent_accounts', []):
        if int(row.get('MemberId') or 0) == 4327465:
            row.pop('PasswordHash', None)
            row['IsBindingOtp'] = False
    state_path.write_text(json.dumps(state, ensure_ascii=False), encoding='utf-8')


def login(page, base):
    page.goto(base + '/Member/Login', wait_until='domcontentloaded', timeout=15000)
    page.wait_for_timeout(400)
    if page.locator('input[name=account]').count():
        page.fill('input[name=account]', 'zzkk688888')
        page.fill('input[name=password]', 'x')
        captcha = page.locator('input[name=captcha]')
        if captcha.count() and captcha.is_visible():
            captcha.fill('8888')
        page.locator('input[type=submit],button[type=submit],#btn_submit').first.click()
        page.wait_for_timeout(1200)
    page.goto(base + '/(S(mock))/App/Index', wait_until='domcontentloaded', timeout=15000)
    page.wait_for_timeout(1000)
    find_visible(page, '#nav .item[name="个人中心"]')
    for _ in range(3):
        layers = page.locator('.layui-layer:visible .layui-layer-btn0, .layui-layer:visible .layui-layer-close')
        if not layers.count():
            break
        layers.first.click(timeout=1500, force=True)
        page.wait_for_timeout(200)


def open_personal_entry(page, name):
    menu = find_visible(page, '#nav .item[name="个人中心"]')
    menu.hover(timeout=5000)
    link = page.locator('#nav a[name="%s"]' % name) if name != 'password' else page.locator('#nav a[href="#!password"]')
    link.first.click(timeout=5000, force=True)
    page.wait_for_timeout(700)


def open_security(page):
    open_personal_entry(page, 'securityInfo')
    find_visible(page, '#securityinfo')
    find_visible(page, '.fn-ip-bind-unbind')


def mask_sensitive_fields(page):
    for ctx in [page] + list(page.frames):
        try:
            ctx.add_style_tag(content='''
                input.binding-ip, div.binding-ip, #google2faKey, #GaOtpCode,
                #old_password, #new_pwd, #confirm_password {
                    color: transparent !important;
                    text-shadow: none !important;
                    caret-color: transparent !important;
                }
                #google2fa-qrcode { visibility: hidden !important; }
            ''')
        except Exception:
            pass


def run_entry_catalog(page, out, base):
    rows = []

    def add(entry_id, container, visible, notes, screenshot=None):
        rows.append({'id': entry_id, 'container': container, 'visible': bool(visible),
                     'notes': notes, 'screenshot': screenshot})

    menu = find_visible(page, '#nav .item[name="个人中心"]')
    menu.hover()
    add('shell_nav_personal_info', '个人中心 submenu', page.locator('#nav a[name="info"]').count() == 1,
        '个人资讯入口')
    add('shell_nav_security_info', '个人中心 submenu', page.locator('#nav a[name="securityInfo"]').count() == 1,
        '安全设置入口', shot(page, out, 'shell-personal-menu.png'))
    add('shell_nav_change_password', '个人中心 submenu', page.locator('#nav a[href="#!password"]').count() == 1,
        '修改密码入口；成功写契约归 RIZ-1501')
    nav_text = page.locator('#nav').inner_text()
    add('shell_nav_login_alias', '个人中心 submenu', '别名' in nav_text or '自定义' in nav_text,
        'shell 无独立别名菜单；强制初始化路由另验')
    add('shell_nav_password_extension', 'App/Index shell DOM', '延期' in nav_text,
        '无密码延期入口，不记产品缺陷')

    open_personal_entry(page, 'info')
    add('personal_info_page', 'g/Htmls/info iframe', any_visible(page, '#info'),
        '个人资讯 iframe 可达')
    open_personal_entry(page, 'password')
    password_visible = all(any_visible(page, selector) for selector in
                           ('#old_password', '#new_pwd', '#confirm_password', '#btn_submit'))
    add('change_password_form', '#!password module', password_visible,
        '修改密码表单控件可达', shot(page, out, 'password-form.png'))

    open_security(page)
    otp_present = any_visible(page, '.fn-otp-bind')
    ip_present = any_visible(page, '.fn-ip-bind-unbind')
    add('security_otp_entry', 'SecurityInfo iframe', otp_present, '未绑定状态显示开启验证')
    add('security_ip_entry', 'SecurityInfo iframe', ip_present, '绑订/解绑 IP 按钮',
        shot(page, out, 'security-info.png'))

    find_visible(page, '.fn-otp-bind').click(timeout=5000, force=True)
    key = find_visible(page, '#google2faKey')
    add('otp_bind_dialog', 'layui dialog / BindOtp', all(any_visible(page, s) for s in
        ('#google2faKey', '#GaOtpCode', '#confirm', '#giveup')),
        'OTP 表单可见；只记录种子是否存在，不记录值')
    mask_sensitive_fields(page)
    add('otp_key_present', 'BindOtp dialog', bool(key.input_value()), '不记录种子或验证码')
    shot(page, out, 'otp-dialog-redacted.png')
    find_visible(page, '#giveup').click(timeout=5000, force=True)
    page.wait_for_timeout(250)

    find_visible(page, '.fn-ip-bind-unbind').click(timeout=5000, force=True)
    add('ip_bind_dialog', 'layui dialog / binding IP form',
        any_visible(page, 'input.binding-ip') and any_visible(page, '#ip_bind_unbind input[type=submit]'),
        '空表单截图，不记录 IP 值', shot(page, out, 'ip-dialog-empty.png'))
    find_visible(page, '.layui-layer:visible .layui-layer-close').click(timeout=5000, force=True)

    page.goto(base + '/Member/ChangeCustomAccount', wait_until='domcontentloaded', timeout=12000)
    page.wait_for_timeout(500)
    add('login_alias_forced_route', '/Member/ChangeCustomAccount',
        any_visible(page, '#custom_account') and any_visible(page, '#old_password'),
        '登录别名初始化强制页；不提交真实或隔离写', shot(page, out, 'custom-account-route.png'))
    page.goto(base + '/Member/BindOtp', wait_until='domcontentloaded', timeout=12000)
    page.wait_for_timeout(500)
    add('otp_forced_route', '/Member/BindOtp', any_visible(page, '#GaOtpCode'),
        'OTP 初始化强制路由', None)
    mask_sensitive_fields(page)
    shot(page, out, 'bind-otp-route-redacted.png')

    required = {'shell_nav_personal_info', 'shell_nav_security_info', 'shell_nav_change_password',
                'personal_info_page', 'change_password_form', 'security_otp_entry', 'security_ip_entry',
                'otp_bind_dialog', 'otp_key_present', 'ip_bind_dialog', 'login_alias_forced_route',
                'otp_forced_route'}
    by_id = {row['id']: row for row in rows}
    passed = all(by_id[name]['visible'] for name in required)
    passed = passed and not by_id['shell_nav_login_alias']['visible'] and not by_id['shell_nav_password_extension']['visible']
    return {'entries': rows, 'passed': passed}


def run_password_negative(page, out, baseline, state_path, counts):
    row = {'passed': False}
    open_personal_entry(page, 'password')
    old = find_visible(page, '#old_password')
    new = find_visible(page, '#new_pwd')
    confirm = find_visible(page, '#confirm_password')
    submit = find_visible(page, '#btn_submit')
    reset = find_visible(page, 'input[type=reset]')
    row['visibility'] = {'form': all(x.is_visible() for x in (old, new, confirm, submit, reset))}
    old.fill('wrong-old-password')
    new.fill('newpass123')
    confirm.fill('newpass123')
    row['response'] = click_capture(page, ENDPOINTS['change_password'], lambda: submit.click(timeout=5000, force=True))
    row['error_visible'], row['error_layer_texts'] = wait_layer_text(page, '旧密码错误')
    old.fill(''); new.fill(''); confirm.fill('')
    row['screenshot_error'] = shot(page, out, 'password-error-redacted.png')
    row['error_closed'] = close_layer_with_text(page, '旧密码错误')
    row['state_unchanged_after_error'] = security_snapshot(state_path) == baseline
    old.fill('wrong-old-password'); new.fill('newpass123'); confirm.fill('newpass123')
    before = counts['change_password']
    reset.click(timeout=5000, force=True)
    page.wait_for_timeout(150)
    row['reset_request_delta'] = counts['change_password'] - before
    row['reset_cleared'] = old.input_value() == '' and new.input_value() == '' and confirm.input_value() == ''
    row['passed'] = (row['visibility']['form'] and response_is_expected(row['response'], 2, '旧密码错误')
                     and row['error_visible'] and row['state_unchanged_after_error']
                     and row['reset_request_delta'] == 0 and row['reset_cleared'])
    return row


def run_otp_negative(page, out, baseline, state_path, counts):
    row = {'passed': False}
    open_security(page)
    find_visible(page, '.fn-otp-bind').click(timeout=5000, force=True)
    key = find_visible(page, '#google2faKey')
    code = find_visible(page, '#GaOtpCode')
    submit = find_visible(page, '#confirm')
    cancel = find_visible(page, '#giveup')
    row['visibility'] = {'form': all(x.is_visible() for x in (key, code, submit, cancel)),
                         'key_present': bool(key.input_value())}
    code.fill('12345')
    row['response'] = click_capture(page, ENDPOINTS['bind_otp'], lambda: submit.click(timeout=5000, force=True))
    row['error_visible'], row['error_layer_texts'] = wait_layer_text(page, '验证码错误')
    key.evaluate('e=>e.value=""'); code.evaluate('e=>e.value=""')
    mask_sensitive_fields(page)
    row['screenshot_error'] = shot(page, out, 'otp-error-redacted.png')
    row['error_closed'] = close_layer_with_text(page, '验证码错误')
    row['state_unchanged_after_error'] = security_snapshot(state_path) == baseline
    before = counts['bind_otp'] + counts['skip_otp']
    cancel.click(timeout=5000, force=True)
    page.wait_for_timeout(250)
    row['cancel_request_delta'] = counts['bind_otp'] + counts['skip_otp'] - before
    row['dialog_closed_after_cancel'] = not any_visible(page, '#GaOtpCode')
    row['passed'] = (all(row['visibility'].values()) and response_is_expected(row['response'], 2, '验证码错误')
                     and row['error_visible'] and row['state_unchanged_after_error']
                     and row['cancel_request_delta'] == 0 and row['dialog_closed_after_cancel'])
    return row


def run_ip_negative(page, out, baseline, state_path, counts):
    row = {'passed': False}
    open_security(page)
    find_visible(page, '.fn-ip-bind-unbind').click(timeout=5000, force=True)
    ip_input = find_visible(page, 'input.binding-ip')
    submit = find_visible(page, '#ip_bind_unbind input[type=submit]')
    row['visibility'] = {'form': ip_input.is_visible() and submit.is_visible()}
    ip_input.fill('invalid')
    row['response'] = click_capture(page, ENDPOINTS['add_ip'], lambda: submit.click(timeout=5000, force=True))
    row['error_visible'], row['error_layer_texts'] = wait_layer_text(page, 'IP格式错误')
    ip_input.fill('')
    row['screenshot_error'] = shot(page, out, 'ip-error-redacted.png')
    row['error_closed'] = close_layer_with_text(page, 'IP格式错误')
    row['state_unchanged_after_error'] = security_snapshot(state_path) == baseline
    page.wait_for_timeout(700)
    open_security(page)
    find_visible(page, '.fn-ip-bind-unbind').click(timeout=5000, force=True)
    find_visible(page, 'input.binding-ip')
    before = counts['add_ip']
    find_visible(page, '.layui-layer:visible .layui-layer-close').click(timeout=5000, force=True)
    page.wait_for_timeout(250)
    row['cancel_request_delta'] = counts['add_ip'] - before
    row['dialog_closed_after_cancel'] = not any_visible(page, 'input.binding-ip')
    row['passed'] = (row['visibility']['form'] and response_is_expected(row['response'], 2, 'IP格式错误')
                     and row['error_visible'] and row['state_unchanged_after_error']
                     and row['cancel_request_delta'] == 0 and row['dialog_closed_after_cancel'])
    return row


def relogin(page, base):
    page.locator('#btn_logout').click(timeout=5000, force=True)
    page.wait_for_timeout(400)
    login(page, base)
    return '/App/Index' in page.url


def run_ip_success_recovery(page, out, base, baseline, state_path):
    row = {'passed': False}
    open_security(page)
    find_visible(page, '.fn-ip-bind-unbind').click(timeout=5000, force=True)
    ip_input = find_visible(page, 'input.binding-ip')
    submit = find_visible(page, '#ip_bind_unbind input[type=submit]')
    ip_input.fill('192.0.2.10')
    row['add_response'] = click_capture(page, ENDPOINTS['add_ip'], lambda: submit.click(timeout=5000, force=True))
    deadline = time.time() + 5
    while time.time() < deadline and security_snapshot(state_path)['binding_ip_count'] != 1:
        page.wait_for_timeout(100)
    row['add_state_applied'] = security_snapshot(state_path)['binding_ip_count'] == 1
    row['success_alert_closed'] = close_layer_with_text(page, '保存成功')
    page.wait_for_timeout(700)
    row['relogin_after_add'] = relogin(page, base)
    open_security(page)
    find_visible(page, '.fn-ip-bind-unbind').click(timeout=5000, force=True)
    row['add_readback_count'] = visible_in_contexts(page, '#ip_bind_unbind').locator('div.binding-ip').count()
    delete = None
    for ctx in [page] + list(page.frames):
        candidate = ctx.locator('.fn-delete-bind-ip[data-ip]:not([data-ip=""])').first
        if candidate.count():
            delete = candidate
            break
    if delete is None:
        raise RuntimeError('bound IP delete control not found')
    row['delete_response'] = click_capture(page, ENDPOINTS['delete_ip'], lambda: delete.click(timeout=5000, force=True))
    deadline = time.time() + 5
    while time.time() < deadline and security_snapshot(state_path)['binding_ip_count'] != 0:
        page.wait_for_timeout(100)
    row['delete_state_restored'] = security_snapshot(state_path) == baseline
    close_layer_with_text(page, '保存成功')
    page.wait_for_timeout(700)
    row['relogin_after_delete'] = relogin(page, base)
    open_security(page)
    find_visible(page, '.fn-ip-bind-unbind').click(timeout=5000, force=True)
    dialog = visible_in_contexts(page, '#ip_bind_unbind')
    row['restored_readback_empty'] = dialog.locator('div.binding-ip').count() == 0 and dialog.locator('input.binding-ip').count() == 3
    mask_sensitive_fields(page)
    row['screenshot_restored'] = shot(page, out, 'ip-restored-empty.png')
    row['passed'] = (response_is_expected(row['add_response'], 1, '保存成功')
                     and response_is_expected(row['delete_response'], 1, '保存成功')
                     and row['add_state_applied'] and row['relogin_after_add'] and row['add_readback_count'] == 1
                     and row['delete_state_restored'] and row['relogin_after_delete'] and row['restored_readback_empty'])
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        parser.error('--output must be empty')

    overrides = ('DAXIN_AGENT_LOCAL', 'DAXIN_STATE_FILE', 'DAXIN_BETS_FILE',
                 'DAXIN_STATE_ISOLATION_DIR', 'DAXIN_USE_SHARED_STATE')
    if any(os.environ.get(name) for name in overrides):
        raise RuntimeError('Run without endpoint, state or shared-state overrides')

    import local_sim_harness
    if local_sim_harness.PREEXISTING_URLS.get('agent') or not local_sim_harness.ISOLATION_DIR:
        raise RuntimeError('Expected a disposable loopback agent sim')
    prepare_security_state(local_sim_harness.STATE_PATH)
    baseline = security_snapshot(local_sim_harness.STATE_PATH)
    base = local_sim_harness.base_url('agent')
    origin = urlsplit(base)
    if origin.scheme != 'http' or origin.hostname != '127.0.0.1':
        raise RuntimeError('Expected a loopback agent sim')

    from playwright.sync_api import sync_playwright

    counts = {key: 0 for key in ENDPOINTS}
    result = {
        'ticket': 'RIZ-1550',
        'step': 'verify-agent-pc-personal-security-entries-residual',
        'scope': 'agent PC / Chromium / disposable loopback sim',
        'base': base,
        'isolation': local_sim_harness.isolation_info(),
        'baseline_security_state': baseline,
        'entry_catalog': None,
        'scenarios': {},
        'endpoint_counts': counts,
        'off_origin_attempts': [],
        'page_errors': 0,
        'final_security_state': None,
        'passed': False,
    }

    def guard(route):
        request = route.request
        url = urlsplit(request.url)
        path = url.path.rstrip('/').lower()
        same_origin = (url.scheme, url.netloc) == (origin.scheme, origin.netloc)
        if same_origin:
            for key, marker in ENDPOINTS.items():
                if path.endswith(marker):
                    counts[key] += 1
                    if key == 'do_bet':
                        return route.abort()
            return route.continue_()
        result['off_origin_attempts'].append({'method': request.method, 'hostname': '<redacted>', 'path': '<redacted>'})
        return route.abort()

    def run_scenario(browser, name, runner):
        scenario = result['scenarios'][name] = {'passed': False}
        with browser.new_context(viewport={'width': 1450, 'height': 930}, service_workers='block') as context:
            context.route('**/*', guard)
            page = context.new_page()
            page.set_default_timeout(9000)
            page.on('pageerror', lambda _: result.update(page_errors=result['page_errors'] + 1))
            try:
                login(page, base)
                scenario.update(runner(page))
            except Exception as exc:
                scenario['error_type'] = type(exc).__name__
                scenario['error'] = str(exc).split('\n', 1)[0][:300]

    try:
        with sync_playwright() as playwright, playwright.chromium.launch(
            args=['--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1']
        ) as browser:
            with browser.new_context(viewport={'width': 1450, 'height': 930}, service_workers='block') as context:
                context.route('**/*', guard)
                page = context.new_page()
                page.set_default_timeout(9000)
                page.on('pageerror', lambda _: result.update(page_errors=result['page_errors'] + 1))
                try:
                    login(page, base)
                    result['entry_catalog'] = run_entry_catalog(page, out, base)
                except Exception:
                    result['entry_catalog_error'] = traceback.format_exc(limit=8)

            run_scenario(browser, 'password_error_reset', lambda page: run_password_negative(
                page, out, baseline, local_sim_harness.STATE_PATH, counts))
            run_scenario(browser, 'otp_error_cancel', lambda page: run_otp_negative(
                page, out, baseline, local_sim_harness.STATE_PATH, counts))
            run_scenario(browser, 'ip_error_cancel', lambda page: run_ip_negative(
                page, out, baseline, local_sim_harness.STATE_PATH, counts))
            run_scenario(browser, 'ip_add_relogin_delete_restore', lambda page: run_ip_success_recovery(
                page, out, base, baseline, local_sim_harness.STATE_PATH))
    except Exception:
        result['fatal'] = traceback.format_exc(limit=6)

    result['final_security_state'] = security_snapshot(local_sim_harness.STATE_PATH)
    result['security_state_unchanged'] = result['final_security_state'] == baseline
    result['passed'] = (
        bool((result.get('entry_catalog') or {}).get('passed'))
        and len(result['scenarios']) == 4
        and all(row.get('passed') for row in result['scenarios'].values())
        and result['security_state_unchanged']
        and counts['change_password'] == 1 and counts['bind_otp'] == 1
        and counts['add_ip'] == 2 and counts['delete_ip'] == 1
        and counts['skip_otp'] == 0 and counts['do_bet'] == 0
        and not result['off_origin_attempts'] and result['page_errors'] == 0 and not result.get('fatal')
    )
    (out / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'out': str(out), 'passed': result['passed'],
                      'entry_catalog': bool((result.get('entry_catalog') or {}).get('passed')),
                      'scenarios': {key: value.get('passed') for key, value in result['scenarios'].items()}},
                     ensure_ascii=False, indent=2))
    return int(not result['passed'])


if __name__ == '__main__':
    raise SystemExit(main())
