#!/usr/bin/env python3
"""RIZ-1293: member PC security error/reset/cancel browser regression."""

import argparse
import hashlib
import json
import os
import sys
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


def find_visible(page, selector, timeout=6):
    deadline = time.time() + timeout
    while time.time() < deadline:
        found = visible_in_contexts(page, selector)
        if found is not None:
            return found
        time.sleep(0.1)
    raise TimeoutError('visible element not found: ' + selector)


def any_visible(page, selector):
    return visible_in_contexts(page, selector) is not None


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


def layer_texts(page):
    rows = []
    for ctx in [page] + list(page.frames):
        try:
            layers = ctx.locator('.layui-layer:visible')
            count = layers.count()
        except Exception:
            continue
        for index in range(count):
            try:
                layer = layers.nth(index)
                if layer.is_visible():
                    rows.append(' '.join((layer.inner_text() or '').split()))
            except Exception:
                pass
    return rows


def wait_layer_text(page, expected, timeout=3):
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
            count = layers.count()
        except Exception:
            continue
        for index in reversed(range(count)):
            try:
                layer = layers.nth(index)
                if expected not in (layer.inner_text() or ''):
                    continue
                button = layer.locator('.layui-layer-btn0, .layui-layer-close').first
                button.click(timeout=1500, force=True)
                return True
            except Exception:
                pass
    return False


def shot(page, out, name):
    path = out / name
    page.screenshot(path=str(path), full_page=True, timeout=6000, animations='disabled')
    return name


def security_snapshot(state_path):
    state = json.loads(state_path.read_text(encoding='utf-8'))
    password_hash = str(state.get('member_pc_password_hash') or '')
    return {
        'password_hash_sha256': hashlib.sha256(password_hash.encode()).hexdigest() if password_hash else None,
        'otp_bound': bool(state.get('member_otp_bound')),
        'otp_key_present': bool(state.get('member_otp_key')),
        'binding_ips': list(state.get('binding_ips') or []),
    }


def prepare_security_state(state_path):
    state = json.loads(state_path.read_text(encoding='utf-8'))
    state['binding_ips'] = []
    for key in ('member_otp_bound', 'member_otp_key', 'member_pc_password_hash'):
        state.pop(key, None)
    state_path.write_text(json.dumps(state, ensure_ascii=False), encoding='utf-8')


def response_is_expected(response, expected):
    payload = response.get('json') or {}
    return (response.get('status') == 200 and payload.get('Status') == 2
            and payload.get('Data') == expected)


def run_password(page, out, baseline, state_path, counts):
    row = {'passed': False}
    page.locator('#nav a[href="#!password"]').first.click(timeout=5000, force=True)
    old = find_visible(page, '#old_password')
    new = find_visible(page, '#new_pwd')
    confirm = find_visible(page, '#confirm_password')
    submit = find_visible(page, '#btn_submit')
    reset = find_visible(page, 'input[type=reset]')
    row['visibility'] = {
        'old_password': old.is_visible(), 'new_password': new.is_visible(),
        'confirm_password': confirm.is_visible(), 'submit': submit.is_visible(),
        'reset': reset.is_visible(),
    }
    old.fill('wrong-old-password')
    new.fill('newpass123')
    confirm.fill('newpass123')
    row['response'] = click_capture(page, ENDPOINTS['change_password'], lambda: submit.click(timeout=5000, force=True))
    row['error_visible'], row['error_layer_texts'] = wait_layer_text(page, '旧密码错误')
    row['screenshot_error'] = shot(page, out, 'password-error.png')
    row['error_closed'] = close_layer_with_text(page, '旧密码错误')
    row['state_unchanged_after_error'] = security_snapshot(state_path) == baseline

    old.fill('wrong-old-password')
    new.fill('newpass123')
    confirm.fill('newpass123')
    before_reset = counts['change_password']
    reset.click(timeout=5000, force=True)
    page.wait_for_timeout(150)
    row['reset_request_delta'] = counts['change_password'] - before_reset
    row['reset_cleared'] = (old.input_value() == '' and new.input_value() == ''
                            and confirm.input_value() == '')
    row['screenshot_reset'] = shot(page, out, 'password-reset.png')
    row['passed'] = (all(row['visibility'].values()) and response_is_expected(row['response'], '旧密码错误')
                     and row['error_visible'] and row['state_unchanged_after_error']
                     and row['reset_request_delta'] == 0 and row['reset_cleared'])
    return row


def run_otp(page, out, baseline, state_path, counts):
    row = {'passed': False}
    page.locator('#nav a[href="#!info"]').first.click(timeout=5000, force=True)
    bind = find_visible(page, '.fn-otp-bind')
    bind.click(timeout=5000, force=True)
    code = find_visible(page, '#GaOtpCode')
    key = find_visible(page, '#google2faKey')
    submit = find_visible(page, '#confirm')
    cancel = find_visible(page, '#giveup')
    row['visibility'] = {
        'qr_key': key.is_visible(), 'code': code.is_visible(),
        'submit': submit.is_visible(), 'cancel': cancel.is_visible(),
    }
    row['mock_key_visible'] = key.input_value() == 'MOCK2FAKEY234567'
    code.fill('12345')
    row['response'] = click_capture(page, ENDPOINTS['bind_otp'], lambda: submit.click(timeout=5000, force=True))
    row['error_visible'], row['error_layer_texts'] = wait_layer_text(page, '验证码错误')
    row['screenshot_error'] = shot(page, out, 'otp-error.png')
    row['error_closed'] = close_layer_with_text(page, '验证码错误')
    row['state_unchanged_after_error'] = security_snapshot(state_path) == baseline

    before_cancel = counts['bind_otp'] + counts['skip_otp']
    cancel.click(timeout=5000, force=True)
    page.wait_for_timeout(300)
    row['cancel_request_delta'] = counts['bind_otp'] + counts['skip_otp'] - before_cancel
    row['dialog_closed_after_cancel'] = not any_visible(page, '#GaOtpCode')
    row['screenshot_cancel'] = shot(page, out, 'otp-cancel.png')
    row['passed'] = (all(row['visibility'].values()) and row['mock_key_visible']
                     and response_is_expected(row['response'], '验证码错误')
                     and row['error_visible'] and row['state_unchanged_after_error']
                     and row['cancel_request_delta'] == 0 and row['dialog_closed_after_cancel'])
    return row


def run_ip(page, out, baseline, state_path, counts):
    row = {'passed': False}
    page.locator('#nav a[href="#!info"]').first.click(timeout=5000, force=True)
    bind = find_visible(page, '.fn-ip-bind-unbind')
    bind.click(timeout=5000, force=True)
    ip_input = find_visible(page, 'input.binding-ip')
    submit = find_visible(page, '#ip_bind_unbind input[type=submit]')
    row['visibility'] = {'ip_input': ip_input.is_visible(), 'submit': submit.is_visible()}
    ip_input.fill('999.999.999.999')
    row['response'] = click_capture(page, ENDPOINTS['add_ip'], lambda: submit.click(timeout=5000, force=True))
    row['error_visible'], row['error_layer_texts'] = wait_layer_text(page, 'IP格式错误', timeout=1.5)
    row['screenshot_error'] = shot(page, out, 'ip-error.png')
    row['error_closed'] = close_layer_with_text(page, 'IP格式错误')
    row['state_unchanged_after_error'] = security_snapshot(state_path) == baseline

    page.wait_for_timeout(900)
    page.locator('#nav a[href="#!info"]').first.click(timeout=5000, force=True)
    find_visible(page, '.fn-ip-bind-unbind').click(timeout=5000, force=True)
    reopened = find_visible(page, 'input.binding-ip')
    row['reopened_for_cancel'] = reopened.is_visible()
    before_cancel = counts['add_ip']
    close = find_visible(page, '.layui-layer:visible .layui-layer-close')
    close.click(timeout=5000, force=True)
    page.wait_for_timeout(300)
    row['cancel_request_delta'] = counts['add_ip'] - before_cancel
    row['dialog_closed_after_cancel'] = not any_visible(page, 'input.binding-ip')
    row['screenshot_cancel'] = shot(page, out, 'ip-cancel.png')
    row['passed'] = (all(row['visibility'].values()) and response_is_expected(row['response'], 'IP格式错误')
                     and row['error_visible'] and row['state_unchanged_after_error']
                     and row['reopened_for_cancel'] and row['cancel_request_delta'] == 0
                     and row['dialog_closed_after_cancel'])
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path, help='existing empty evidence directory')
    args = parser.parse_args()
    out = args.output.resolve()
    if not out.is_dir() or any(out.iterdir()):
        parser.error('--output must be an existing empty directory')

    overrides = ('DAXIN_MEMBER_LOCAL', 'DAXIN_STATE_FILE', 'DAXIN_BETS_FILE',
                 'DAXIN_STATE_ISOLATION_DIR', 'DAXIN_USE_SHARED_STATE')
    if any(os.environ.get(name) for name in overrides):
        raise RuntimeError('Run without endpoint, state or shared-state overrides')

    import local_sim_harness
    if local_sim_harness.PREEXISTING_URLS.get('member') or not local_sim_harness.ISOLATION_DIR:
        raise RuntimeError('Expected a disposable loopback member sim')

    prepare_security_state(local_sim_harness.STATE_PATH)
    baseline = security_snapshot(local_sim_harness.STATE_PATH)

    from playwright.sync_api import sync_playwright
    from verify_member_common_modules_d8_browser import BASE, login

    origin = urlsplit(BASE)
    if origin.scheme != 'http' or origin.hostname != '127.0.0.1':
        raise RuntimeError('Expected a loopback member sim')

    counts = {key: 0 for key in ENDPOINTS}
    result = {
        'ticket': 'RIZ-1293',
        'scope': 'disposable loopback member sim / Chromium PC / security negative and cancel states',
        'baseline_security_state': baseline,
        'scenarios': {},
        'endpoint_counts': counts,
        'off_origin_attempts': [],
        'page_errors': 0,
        'final_security_state': None,
        'security_state_unchanged': False,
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
        result['off_origin_attempts'].append({
            'method': request.method,
            'hostname': url.hostname if url.hostname in ('127.0.0.1', 'localhost') else '<redacted>',
            'path': path if url.hostname in ('127.0.0.1', 'localhost') else '<redacted>',
        })
        return route.abort()

    scenarios = (
        ('password_error_reset', run_password),
        ('otp_error_cancel', run_otp),
        ('ip_error_cancel', run_ip),
    )
    try:
        with sync_playwright() as playwright, playwright.chromium.launch(
            args=['--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1']
        ) as browser:
            for name, runner in scenarios:
                scenario = result['scenarios'][name] = {'passed': False}
                with browser.new_context(viewport={'width': 1450, 'height': 930},
                                         service_workers='block') as context:
                    context.route('**/*', guard)
                    page = context.new_page()
                    page.set_default_timeout(8000)
                    page.on('pageerror', lambda _: result.update(page_errors=result['page_errors'] + 1))
                    try:
                        login(page)
                        scenario.update(runner(page, out, baseline, local_sim_harness.STATE_PATH, counts))
                    except Exception as exc:
                        scenario['error_type'] = type(exc).__name__
                        scenario['error'] = str(exc).split('\n', 1)[0][:300]
    except Exception:
        result['fatal'] = traceback.format_exc(limit=6)

    result['final_security_state'] = security_snapshot(local_sim_harness.STATE_PATH)
    result['security_state_unchanged'] = result['final_security_state'] == baseline
    result['passed'] = (
        all(row.get('passed') for row in result['scenarios'].values())
        and len(result['scenarios']) == 3
        and result['security_state_unchanged']
        and counts['change_password'] == 1
        and counts['bind_otp'] == 1
        and counts['add_ip'] == 1
        and counts['delete_ip'] == 0
        and counts['skip_otp'] == 0
        and counts['do_bet'] == 0
        and not result['off_origin_attempts']
        and result['page_errors'] == 0
        and not result.get('fatal')
    )
    (out / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n',
                                    encoding='utf-8')
    print(json.dumps({'out': str(out), 'passed': result['passed'],
                      'scenarios': {key: value.get('passed') for key, value in result['scenarios'].items()}},
                     ensure_ascii=False, indent=2))
    return int(not result['passed'])


if __name__ == '__main__':
    raise SystemExit(main())
