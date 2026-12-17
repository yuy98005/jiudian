#!/usr/bin/env python3
"""RIZ-1550 agent PC OTP positive bind, relogin readback, and state recovery."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from urllib.parse import urlsplit

import verify_agent_pc_personal_security_entries_riz1550 as common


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
    common.prepare_security_state(local_sim_harness.STATE_PATH)
    baseline = common.security_snapshot(local_sim_harness.STATE_PATH)
    base = local_sim_harness.base_url('agent')
    origin = urlsplit(base)
    if origin.scheme != 'http' or origin.hostname != '127.0.0.1':
        raise RuntimeError('Expected a loopback agent sim')

    from playwright.sync_api import sync_playwright

    counts = {'bind_otp': 0, 'skip_otp': 0, 'do_bet': 0}
    result = {
        'ticket': 'RIZ-1550',
        'step': 'verify-agent-pc-otp-positive-relogin-independent',
        'scope': 'agent PC / Chromium / disposable loopback sim',
        'base': base,
        'isolation': local_sim_harness.isolation_info(),
        'baseline_security_state': baseline,
        'execution_completed': False,
        'response': None,
        'state_after_bind': None,
        'relogin_after_bind': False,
        'security_readback': None,
        'endpoint_counts': counts,
        'off_origin_attempts': [],
        'page_errors': 0,
        'defects': [],
        'final_security_state': None,
        'passed': False,
    }

    def guard(route):
        request = route.request
        url = urlsplit(request.url)
        path = url.path.rstrip('/').lower()
        if (url.scheme, url.netloc) == (origin.scheme, origin.netloc):
            for key in counts:
                if path.endswith(common.ENDPOINTS[key]):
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
            with browser.new_context(viewport={'width': 1450, 'height': 930}, service_workers='block') as context:
                context.route('**/*', guard)
                page = context.new_page()
                page.set_default_timeout(9000)
                page.on('pageerror', lambda _: result.update(page_errors=result['page_errors'] + 1))
                common.login(page, base)
                common.open_security(page)
                common.find_visible(page, '.fn-otp-bind').click(timeout=5000, force=True)
                key = common.find_visible(page, '#google2faKey')
                code = common.find_visible(page, '#GaOtpCode')
                confirm = common.find_visible(page, '#confirm')
                result['otp_form_visible'] = bool(key.input_value()) and code.is_visible() and confirm.is_visible()
                code.fill('123456')
                result['response'] = common.click_capture(
                    page, common.ENDPOINTS['bind_otp'], lambda: confirm.click(timeout=5000, force=True))
                key.evaluate('e=>e.value=""')
                code.evaluate('e=>e.value=""')
                common.mask_sensitive_fields(page)
                result['success_alert_closed'] = common.close_layer_with_text(page, '保存成功')
                result['state_after_bind'] = common.security_snapshot(local_sim_harness.STATE_PATH)
                page.wait_for_timeout(500)
                result['relogin_after_bind'] = common.relogin(page, base)
                common.open_security(page)
                security = common.visible_in_contexts(page, '#securityinfo')
                result['security_readback'] = {
                    'enabled_visible': '启用' in security.inner_text(),
                    'bind_button_visible': common.any_visible(page, '.fn-otp-bind'),
                }
                result['screenshot_readback'] = common.shot(page, out, 'otp-relogin-readback.png')
                result['execution_completed'] = True
    except Exception as exc:
        result['error_type'] = type(exc).__name__
        result['error'] = str(exc).split('\n', 1)[0][:300]
    finally:
        common.prepare_security_state(local_sim_harness.STATE_PATH)

    result['final_security_state'] = common.security_snapshot(local_sim_harness.STATE_PATH)
    result['security_state_restored'] = result['final_security_state'] == baseline
    response_ok = common.response_is_expected(result.get('response') or {}, 1, None)
    after = result.get('state_after_bind') or {}
    readback = result.get('security_readback') or {}
    if result['execution_completed'] and response_ok and not after.get('agent_otp_bound'):
        result['defects'].append({
            'id': 'agent_otp_bind_state_not_applied_to_agent_account',
            'first_divergence': 'BindGaOtpCode 返回成功后，代理账号 IsBindingOtp 仍为 false',
            'expected': '代理账号已绑定，重登后安全设置显示启用且不再显示开启验证',
            'actual': '仅通用 member_otp_bound 变为 true；代理账号未绑定，重登回读仍显示开启验证',
        })
    result['passed'] = (
        result['execution_completed'] and result.get('otp_form_visible') and response_ok
        and after.get('member_otp_bound') is True and after.get('agent_otp_bound') is True
        and result['relogin_after_bind'] and readback.get('enabled_visible') is True
        and readback.get('bind_button_visible') is False
        and result['security_state_restored'] and counts == {'bind_otp': 1, 'skip_otp': 0, 'do_bet': 0}
        and not result['off_origin_attempts'] and result['page_errors'] == 0
    )
    (out / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'out': str(out), 'execution_completed': result['execution_completed'],
                      'passed': result['passed'], 'defects': result['defects']}, ensure_ascii=False, indent=2))
    return int(not result['passed'])


if __name__ == '__main__':
    raise SystemExit(main())
