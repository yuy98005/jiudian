#!/usr/bin/env python3
"""RIZ-1550 member H5 two-layout security entries and password negative replay."""

from __future__ import annotations

import argparse
import json
import os
import re
import traceback
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import Error, expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
ENDPOINTS = {
    'change_password': '/member/changepassword',
    'bind_otp': '/member/bindgaotpcode',
    'add_ip': '/member/addmemberbindingips',
    'delete_ip': '/member/deletememberbindingip',
    'skip_otp': '/member/skipotp',
    'set_alias': '/member/setcustomaccount',
    'do_bet': '/bet/dobet',
}
FORBIDDEN_MENU_MARKERS = ('谷歌', 'OTP', '绑订 IP', '绑定 IP', '解绑', '别名', '自定义', '延期')


def login(page, base):
    page.goto(base + '/H5/Member/Login?Token=x&device=1', wait_until='domcontentloaded', timeout=12000)
    page.fill('input[name=account]', 'huiyuan1111')
    page.fill('input[name=password]', 'x')
    page.locator('#btn_submit').tap()
    page.wait_for_timeout(1500)
    notice = page.locator('.notice .btn_close:visible')
    if notice.count():
        notice.first.tap()
        page.wait_for_timeout(150)
    agree = page.locator('button.agree_btn:visible')
    if agree.count():
        agree.tap()
        page.wait_for_timeout(1500)
    expect(page.frame_locator('#ifr_main').locator('.bet_group .item:visible').first).to_be_visible()


def switch_layout(page):
    page.frame_locator('#ifr_main').locator('.ico_menu:visible').tap()
    page.locator('.van-popup.nav li:visible').get_by_text('盘面切换', exact=True).tap()
    expect(page.locator('#app')).to_have_class('Layout_2')
    page.touchscreen.tap(page.viewport_size['width'] - 4, 300)
    expect(page.locator('.van-popup.nav:visible')).to_have_count(0)


def open_menu(page):
    menu = page.locator('.van-popup.nav:visible')
    if menu.count():
        return menu
    page.frame_locator('#ifr_main').locator('.ico_menu:visible').tap()
    expect(menu).to_be_visible()
    return menu


def open_menu_entry(page, label):
    menu = open_menu(page)
    menu.locator('li:visible').get_by_text(label, exact=True).tap()
    expect(page.locator('.van-popup.nav:visible')).to_have_count(0)


def mask_sensitive_fields(page):
    for ctx in [page] + list(page.frames):
        try:
            ctx.add_style_tag(content='''
                .password input[type=password], #old_password, #new_pwd, #confirm_password,
                #google2faKey, #GaOtpCode {
                    color: transparent !important;
                    text-shadow: none !important;
                    caret-color: transparent !important;
                }
                #google2fa-qrcode { visibility: hidden !important; }
            ''')
        except Exception:
            pass


def shot(page, out, name):
    page.screenshot(path=str(out / name), full_page=True, timeout=8000, animations='disabled')
    return name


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


def security_snapshot(state_path):
    state = json.loads(state_path.read_text(encoding='utf-8'))
    return {
        'password_hash_present': bool(state.get('member_pc_password_hash')),
        'otp_bound': bool(state.get('member_otp_bound')),
        'otp_key_present': bool(state.get('member_otp_key')),
        'binding_ip_count': len(state.get('binding_ips') or []),
    }


def prepare_security_state(state_path):
    state = json.loads(state_path.read_text(encoding='utf-8'))
    state['binding_ips'] = []
    for key in ('member_otp_bound', 'member_otp_key', 'member_pc_password_hash'):
        state.pop(key, None)
    state_path.write_text(json.dumps(state, ensure_ascii=False), encoding='utf-8')


def run_layout(page, layout, out, baseline, state_path, counts):
    row = {'passed': False, 'entries': [], 'password_negative': {'passed': False}}
    if layout == 'Layout_2':
        switch_layout(page)
    expect(page.locator('#app')).to_have_class(layout)

    menu = open_menu(page)
    labels = [' '.join(text.split()) for text in menu.locator('li:visible').all_inner_texts()]
    menu_text = '\n'.join(labels)

    def add(entry_id, container, visible, expected, notes, screenshot=None):
        row['entries'].append({'id': entry_id, 'container': container, 'visible': bool(visible),
                               'expected_visible': expected, 'notes': notes, 'screenshot': screenshot})

    add('menu_personal_info', 'H5 nav popup', '个人资讯' in labels, True, '日常菜单入口')
    add('menu_change_password', 'H5 nav popup', '修改密码' in labels, True, '日常菜单入口',
        shot(page, out, f'{layout}-menu.png'))
    for entry_id, markers, notes in (
        ('menu_otp', ('谷歌', 'OTP'), 'H5 无 OTP 日常菜单'),
        ('menu_ip', ('绑订 IP', '绑定 IP', '解绑'), 'H5 无 IP 绑订/解绑日常菜单'),
        ('menu_login_alias', ('别名', '自定义'), 'H5 无登录别名日常菜单'),
        ('menu_password_extension', ('延期',), 'H5 无密码延期入口，不记产品缺陷'),
    ):
        add(entry_id, 'H5 nav popup', any(marker in menu_text for marker in markers), False, notes)

    open_menu_entry(page, '个人资讯')
    frame = page.frame_locator('#ifr_main')
    info = frame.locator('.info:visible')
    expect(info).to_be_visible()
    expect(info).to_contain_text('投注限制')
    page.wait_for_function("document.getElementById('ifr_main')?.contentWindow.location.hash === '#/info'")
    info_text = info.inner_text()
    add('personal_info_page', 'H5 #/info .info', True, True, '个人资讯实际路由与容器')
    add('personal_info_security_actions', 'H5 #/info .info',
        any(marker in info_text for marker in FORBIDDEN_MENU_MARKERS)
        or frame.locator('.fn-otp-bind, .fn-ip-bind-unbind').count() > 0,
        False, '资讯页不混推 PC 安全操作', shot(page, out, f'{layout}-info.png'))

    open_menu_entry(page, '修改密码')
    form = page.locator('.password:visible')
    fields = form.locator('input[type=password]')
    expect(fields).to_have_count(3)
    reset = form.get_by_role('button', name='重置', exact=True)
    submit = form.get_by_role('button', name='确定', exact=True)
    expect(reset).to_be_visible()
    expect(submit).to_be_visible()
    page.wait_for_function("location.hash === '#/password'")
    add('change_password_form', 'H5 #/password .password', True, True,
        '三密码框、重置和确定可达', shot(page, out, f'{layout}-password-empty.png'))
    row['entry_catalog_passed'] = all(entry['visible'] == entry['expected_visible'] for entry in row['entries'])

    negative = row['password_negative']
    fields.nth(0).fill('wrong-old-password')
    fields.nth(1).fill('newpass123')
    fields.nth(2).fill('newpass123')
    negative['response'] = click_capture(page, ENDPOINTS['change_password'],
                                         lambda: submit.tap(timeout=5000))
    dialog = page.locator('.van-dialog:visible').filter(has_text='旧密码错误').last
    expect(dialog).to_be_visible()
    negative['error_visible'] = True
    negative['error_text'] = ' '.join(dialog.inner_text().split())
    for field in fields.all():
        field.evaluate('e=>e.value=""')
    mask_sensitive_fields(page)
    negative['screenshot_error'] = shot(page, out, f'{layout}-password-error-redacted.png')
    dialog.locator('.van-dialog__confirm:visible').tap()
    expect(page.locator('.van-popup.nav:visible')).to_have_count(0)
    negative['state_unchanged_after_error'] = security_snapshot(state_path) == baseline
    fields.nth(0).fill('wrong-old-password')
    fields.nth(1).fill('newpass123')
    fields.nth(2).fill('newpass123')
    before = counts['change_password']
    reset.tap()
    page.wait_for_timeout(150)
    negative['reset_request_delta'] = counts['change_password'] - before
    negative['reset_cleared'] = all(field.input_value() == '' for field in fields.all())
    negative['passed'] = (
        negative['response'].get('status') == 200
        and (negative['response'].get('json') or {}) == {'Status': 2, 'Data': '旧密码错误'}
        and negative['error_visible'] and negative['state_unchanged_after_error']
        and negative['reset_request_delta'] == 0 and negative['reset_cleared']
    )
    row['passed'] = row['entry_catalog_passed'] and negative['passed']
    return row


def check_common_forced_routes(page, base, out):
    rows = []
    page.goto(base + '/Member/ChangeCustomAccount', wait_until='domcontentloaded', timeout=12000)
    page.wait_for_timeout(400)
    alias_visible = page.locator('#custom_account').is_visible() and page.locator('#old_password').is_visible()
    rows.append({'route': '/Member/ChangeCustomAccount', 'visible': alias_visible,
                 'notes': '通用初始化页直达，不是 H5 日常菜单；不提交',
                 'screenshot': shot(page, out, 'common-custom-account-route.png')})
    page.goto(base + '/Member/BindOtp', wait_until='domcontentloaded', timeout=12000)
    page.wait_for_timeout(400)
    otp_visible = page.locator('#GaOtpCode').is_visible()
    mask_sensitive_fields(page)
    rows.append({'route': '/Member/BindOtp', 'visible': otp_visible,
                 'notes': '通用初始化页直达，不是 H5 日常菜单；种子和二维码遮蔽',
                 'screenshot': shot(page, out, 'common-bind-otp-route-redacted.png')})
    return {'routes': rows, 'passed': all(row['visible'] for row in rows)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        parser.error('--output must be empty')

    overrides = ('DAXIN_MEMBER_LOCAL', 'DAXIN_STATE_FILE', 'DAXIN_BETS_FILE',
                 'DAXIN_STATE_ISOLATION_DIR', 'DAXIN_USE_SHARED_STATE')
    if any(os.environ.get(name) for name in overrides):
        raise RuntimeError('Run without endpoint, state or shared-state overrides')

    import local_sim_harness
    if local_sim_harness.PREEXISTING_URLS.get('member') or not local_sim_harness.ISOLATION_DIR:
        raise RuntimeError('Expected a disposable loopback member sim')
    prepare_security_state(local_sim_harness.STATE_PATH)
    baseline = security_snapshot(local_sim_harness.STATE_PATH)
    base = local_sim_harness.base_url('member')
    origin = urlsplit(base)
    if origin.scheme != 'http' or origin.hostname != '127.0.0.1':
        raise RuntimeError('Expected a loopback member sim')

    counts = {key: 0 for key in ENDPOINTS}
    result = {
        'ticket': 'RIZ-1550',
        'step': 'verify-member-h5-personal-security-entries-residual',
        'scope': 'member H5 Layout_1/Layout_2 / Chromium touch / disposable loopback sim',
        'base': base,
        'isolation': local_sim_harness.isolation_info(),
        'baseline_security_state': baseline,
        'layouts': {},
        'common_forced_routes': None,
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
        if (url.scheme, url.netloc) == (origin.scheme, origin.netloc):
            for key, marker in ENDPOINTS.items():
                if path.endswith(marker):
                    counts[key] += 1
                    if key == 'do_bet':
                        return route.abort()
            return route.continue_()
        result['off_origin_attempts'].append({'method': request.method, 'resource_type': request.resource_type})
        return route.abort()

    try:
        with sync_playwright() as playwright, playwright.chromium.launch(
            args=['--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1']
        ) as browser:
            for layout in ('Layout_1', 'Layout_2'):
                row = result['layouts'][layout] = {'passed': False}
                with browser.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True,
                                         has_touch=True, service_workers='block') as context:
                    context.route('**/*', guard)
                    page = context.new_page()
                    page.set_default_timeout(9000)
                    page.on('pageerror', lambda _: result.update(page_errors=result['page_errors'] + 1))
                    try:
                        login(page, base)
                        row.update(run_layout(page, layout, out, baseline, local_sim_harness.STATE_PATH, counts))
                        if layout == 'Layout_2':
                            result['common_forced_routes'] = check_common_forced_routes(page, base, out)
                    except (Error, AssertionError, ValueError, KeyError) as exc:
                        row['error_type'] = type(exc).__name__
                        row['error'] = re.sub(r'https?://\S+', '<redacted>', str(exc).split('\n', 1)[0])[:300]
                        row['traceback'] = re.sub(r'https?://\S+', '<redacted>', traceback.format_exc(limit=5))
    except Exception:
        result['fatal'] = traceback.format_exc(limit=6)

    result['final_security_state'] = security_snapshot(local_sim_harness.STATE_PATH)
    result['security_state_unchanged'] = result['final_security_state'] == baseline
    result['passed'] = (
        len(result['layouts']) == 2 and all(row.get('passed') for row in result['layouts'].values())
        and bool((result.get('common_forced_routes') or {}).get('passed'))
        and result['security_state_unchanged']
        and counts['change_password'] == 2 and counts['bind_otp'] == 0
        and counts['add_ip'] == 0 and counts['delete_ip'] == 0 and counts['skip_otp'] == 0
        and counts['set_alias'] == 0 and counts['do_bet'] == 0
        and not result['off_origin_attempts'] and result['page_errors'] == 0 and not result.get('fatal')
    )
    (out / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'out': str(out), 'passed': result['passed'],
                      'layouts': {key: value.get('passed') for key, value in result['layouts'].items()},
                      'common_forced_routes': bool((result.get('common_forced_routes') or {}).get('passed'))},
                     ensure_ascii=False, indent=2))
    return int(not result['passed'])


if __name__ == '__main__':
    raise SystemExit(main())
