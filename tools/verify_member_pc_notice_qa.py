#!/usr/bin/env python3
"""RIZ-1293: click through member PC notices in a disposable loopback sim."""
import json
import os
import re
from pathlib import Path
from tempfile import mkdtemp
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import Error, expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE_ROOT = ROOT / 'capture-evidence/local-verification/member-pc-1293'

FORBIDDEN_WRITE_PATHS = {
    '/member/acceptagreement', '/member/changepassword', '/member/extendpassword',
    '/member/bindgaotpcode', '/member/dogaotplogin', '/member/skipotp',
    '/member/addmemberbindingips', '/member/deletememberbindingip', '/member/setcustomaccount',
    '/member/createmember', '/member/updatemembersetting',
    '/notice/createnoticedata', '/notice/updatenoticedata', '/notice/deletenoticedata',
    '/games/setmembergamesort', '/games/unmembergamesort', '/bet/dobet',
}


def norm_path(url):
    path = urlsplit(url).path.rstrip('/')
    path = re.sub(r'^(?:/\(S\([^)]*\)\))+', '', path) or '/'
    return path.lower()


def norm_text(value):
    return ' '.join(str(value or '').split())


def layer_rows(layer):
    raw = layer.locator('tbody tr').evaluate_all(
        """trs => trs.map(tr => Array.from(tr.children).map(td => td.innerText))"""
    )
    return [[norm_text(row[0] if len(row) > 0 else ''), norm_text(row[1] if len(row) > 1 else '')]
            for row in raw]


def center_hit(locator, page):
    box = locator.bounding_box()
    if not box:
        return {'hit': False, 'reason': 'no-bounding-box'}
    x = box['x'] + box['width'] / 2
    y = box['y'] + box['height'] / 2
    selector = locator.evaluate('''el => {
        const rect = el.getBoundingClientRect();
        const hit = document.elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2);
        return hit === el || el.contains(hit);
    }''')
    return {'hit': bool(selector), 'x': round(x, 1), 'y': round(y, 1),
            'width': round(box['width'], 1), 'height': round(box['height'], 1)}


def security_snapshot(state):
    row = next((x for x in state.get('agent_accounts', [])
                if int(x.get('MemberLevel') or 0) == 11), {})
    keys = ('AgreementDone', 'OtpDone', 'CustomDone', 'ReturnWaterDone', 'IsBindingIp', 'IsBindingOtp',
            'IsSafeCode', 'SafeCodeSkipped', 'PasswordHash', 'Amount', 'Balance', 'TotalHoldRate',
            'HoldSetting', 'LimitWaterSettings')
    return {
        'member': {key: row.get(key) for key in keys},
        'binding_ips': state.get('binding_ips'),
        'member_game_sort': state.get('member_game_sort'),
        'agent_notices': state.get('agent_notices'),
    }


def enter_agreement(page, base):
    page.goto(base + '/', wait_until='domcontentloaded')
    page.locator('input[name=SafeCode]').fill('x')
    form = page.locator('form[action="/App/TestSpeed"]')
    form.evaluate('form => form.removeAttribute("target")')
    form.locator('input[type=submit]').click()
    page.locator('.fn-line-type[name="0"]').click()
    page.locator('.fn-device-type[name="0"]').click()
    page.locator('a.url:visible').first.click()
    page.locator('input[name=account]').fill('huiyuan1111')
    page.locator('input[name=password]').fill('x')
    page.locator('#btn_submit').click()
    expect(page.locator('.fn-agree')).to_be_visible()
    expect(page.locator('.fn-disagree')).to_be_visible()


def notice_pred(path, limit=None):
    def hit(response):
        if norm_path(response.url) != path:
            return False
        if limit is None:
            return True
        return parse_qs(urlsplit(response.url).query).get('DataLimit') == [str(limit)]
    return hit


def notice_payload_row(response):
    payload = response.json()
    return {'path': norm_path(response.url), 'method': response.request.method, 'http': response.status,
            'query': parse_qs(urlsplit(response.url).query), 'status': payload.get('Status'),
            'details': (payload.get('Data') or {}).get('Details'),
            'record_count': (payload.get('Data') or {}).get('RecordCount')}


def main():
    overrides = ('DAXIN_MEMBER_LOCAL', 'DAXIN_STATE_FILE', 'DAXIN_BETS_FILE',
                 'DAXIN_STATE_ISOLATION_DIR', 'DAXIN_USE_SHARED_STATE', 'DAXIN_ENTRY_SAFE_CODE')
    if any(os.environ.get(key) for key in overrides):
        raise RuntimeError('Run without endpoint, state or entry-code overrides')

    import local_sim_harness

    base = local_sim_harness.base_url('member')
    origin = urlsplit(base)
    if origin.scheme != 'http' or origin.hostname != '127.0.0.1' or not local_sim_harness.ISOLATION_DIR:
        raise RuntimeError('Expected a disposable loopback member sim')
    out = Path(mkdtemp(prefix='pc-notice-independent-tester3-', dir=EVIDENCE_ROOT))
    result = {'scope': 'disposable loopback member sim / Chromium PC', 'passed': False,
              'evidence_dir': str(out.relative_to(ROOT)), 'notice_responses': [], 'notice_payloads': [],
              'forbidden_write_attempts': [], 'blocked_non_entry_posts': [],
              'off_origin_requests': [], 'external_hostname_attempts': [], 'page_errors': 0,
              'security_snapshot_changed': False}
    state_before = json.loads(local_sim_harness.STATE_PATH.read_text(encoding='utf-8'))

    def guard(route):
        request = route.request
        url = urlsplit(request.url)
        path = norm_path(request.url)
        same_origin = (url.scheme, url.netloc) == (origin.scheme, origin.netloc)
        if path in FORBIDDEN_WRITE_PATHS:
            result['forbidden_write_attempts'].append({'method': request.method, 'path': path})
            return route.abort()
        if not same_origin:
            row = {'method': request.method, 'hostname': url.hostname, 'port': url.port,
                   'path': path if url.hostname in ('127.0.0.1', 'localhost') else '<redacted>'}
            result['off_origin_requests'].append(row)
            if url.hostname not in ('127.0.0.1', 'localhost'):
                result['external_hostname_attempts'].append(row)
            return route.abort()
        if request.method not in ('GET', 'HEAD') and path != '/app/testspeed':
            result['blocked_non_entry_posts'].append({'method': request.method, 'path': path})
            return route.abort()
        return route.continue_()

    def on_response(response):
        path = norm_path(response.url)
        if path not in ('/notice/getlatestnotices', '/notice/getupdatedata'):
            return
        result['notice_responses'].append(
            {'path': path, 'method': response.request.method, 'http': response.status,
             'query': parse_qs(urlsplit(response.url).query)})

    with sync_playwright() as playwright, playwright.chromium.launch(
        args=['--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1']
    ) as browser:
        context = browser.new_context(viewport={'width': 1680, 'height': 900}, service_workers='block')
        context.route('**/*', guard)
        page = context.new_page()
        page.set_default_timeout(8000)
        page.on('response', on_response)
        page.on('pageerror', lambda _: result.update(page_errors=result['page_errors'] + 1))
        try:
            result['stage'] = 'login-agreement'
            enter_agreement(page, base)

            result['stage'] = 'initial-notice-content'
            initial_layer = page.locator('.layui-layer:visible').filter(has_text='公告').last
            expect(initial_layer).to_be_visible()
            initial_rows = layer_rows(initial_layer)
            result['initial_notice'] = {'row_count': len(initial_rows), 'rows': initial_rows}
            initial_layer.screenshot(path=str(out / 'initial-notice.png'))
            result['initial_close_hit'] = center_hit(initial_layer.locator('.layui-layer-close').first, page)

            result['stage'] = 'initial-notice-dismiss'
            initial_layer.locator('.layui-layer-close').first.click()
            expect(page.locator('.layui-layer:visible').filter(has_text='公告')).to_have_count(0)
            result['initial_notice']['dismissed_by_click'] = True

            result['stage'] = 'open-shell'
            app_url = page.url.replace('/Member/GetAgreement', '/App/Index')
            if app_url == page.url:
                raise RuntimeError('Could not derive shell URL from agreement URL')
            with page.expect_response(notice_pred('/notice/getlatestnotices', 1), timeout=12000) as latest_pending, \
                    page.expect_response(notice_pred('/notice/getupdatedata'), timeout=12000) as update_pending:
                page.goto(app_url, wait_until='domcontentloaded')
            latest_one = notice_payload_row(latest_pending.value)
            update_one = notice_payload_row(update_pending.value)
            result['notice_payloads'].extend([latest_one, update_one])
            result['startup_update'] = {'api_status': update_one['status'], 'detail_count': len(update_one['details'] or []),
                                        'record_count': update_one['record_count']}
            expect(page.locator('#lottery_list')).to_be_visible()
            expect(page.locator('#fn_more_notice')).to_be_visible()
            latest_details = latest_one.get('details') or []
            result['marquee'] = {'text': norm_text(page.locator('#mq').inner_text()),
                                 'latest_rows': len(latest_details)}
            if latest_details:
                result['marquee']['matches_latest_response'] = (
                    result['marquee']['text'] == norm_text(latest_details[0].get('NoticeContent')))

            result['stage'] = 'more-notice-click'
            more = page.locator('#fn_more_notice')
            result['more_click_hit'] = center_hit(more, page)
            before_latest4 = sum(1 for x in result['notice_responses']
                                 if x['path'] == '/notice/getlatestnotices'
                                 and x['query'].get('DataLimit') == ['4'])
            with page.expect_response(notice_pred('/notice/getlatestnotices', 4), timeout=8000) as latest4_pending:
                more.click()
            latest_four = notice_payload_row(latest4_pending.value)
            result['notice_payloads'].append(latest_four)
            after_latest4 = sum(1 for x in result['notice_responses']
                                if x['path'] == '/notice/getlatestnotices'
                                and x['query'].get('DataLimit') == ['4'])
            details = latest_four.get('details') or []
            more_layer = page.locator('.layui-layer:visible').filter(has_text='公告').last
            expect(more_layer).to_be_visible()
            expect(more_layer.locator('tbody tr')).to_have_count(len(details))
            dom_rows = layer_rows(more_layer)
            expected_rows = [[norm_text(x.get('CreatedTime')), norm_text(x.get('NoticeContent'))] for x in details]
            result['more_notice'] = {
                'row_count': len(dom_rows), 'rows': dom_rows, 'expected_rows': expected_rows,
                'rows_match_response': dom_rows == expected_rows,
                'latest4_response_delta': after_latest4 - before_latest4,
                'api_status': latest_four.get('status'), 'http': latest_four.get('http'),
                'request_method': latest_four.get('method'),
            }
            initial_expected = expected_rows[:len(initial_rows)]
            result['initial_notice']['rows_match_shell_response_prefix'] = initial_rows == initial_expected
            more_layer.screenshot(path=str(out / 'more-notices.png'))

            result['stage'] = 'more-notice-dismiss'
            close = more_layer.locator('.layui-layer-close').first
            result['more_close_hit'] = center_hit(close, page)
            close.click()
            expect(page.locator('.layui-layer:visible').filter(has_text='公告')).to_have_count(0)
            page.wait_for_timeout(400)
            result['more_notice']['dismissed_by_click'] = True
            page.screenshot(path=str(out / 'after-dismiss.png'))
        except (Error, AssertionError, ValueError, RuntimeError, TimeoutError) as exc:
            result['error_type'] = type(exc).__name__
            result['error'] = str(exc).split('\n')[0][:300]

        try:
            state_after = json.loads(local_sim_harness.STATE_PATH.read_text(encoding='utf-8'))
            result['security_snapshot_changed'] = security_snapshot(state_before) != security_snapshot(state_after)
        except Exception as exc:
            result['security_snapshot_error'] = type(exc).__name__

        response_ok = (all(x.get('http') == 200 and x.get('method') == 'GET'
                           for x in result['notice_responses'])
                       and all(x.get('http') == 200 and x.get('status') == 1 and x.get('method') == 'GET'
                               for x in result['notice_payloads']))
        result['passed'] = (
            not result.get('error_type') and result['page_errors'] == 0 and response_ok
            and result.get('initial_notice', {}).get('row_count') == 3
            and result.get('initial_notice', {}).get('dismissed_by_click') is True
            and result.get('initial_notice', {}).get('rows_match_shell_response_prefix') is True
            and result.get('initial_close_hit', {}).get('hit') is True
            and result.get('marquee', {}).get('matches_latest_response') is True
            and result.get('more_click_hit', {}).get('hit') is True
            and result.get('more_notice', {}).get('row_count') == 4
            and result.get('more_notice', {}).get('rows_match_response') is True
            and result.get('more_notice', {}).get('latest4_response_delta') == 1
            and result.get('more_notice', {}).get('dismissed_by_click') is True
            and result.get('more_close_hit', {}).get('hit') is True
            and not result['forbidden_write_attempts'] and not result['blocked_non_entry_posts']
            and not result['external_hostname_attempts'] and not result['security_snapshot_changed']
        )

    (out / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'out': str(out), 'passed': result['passed'], 'stage': result.get('stage'),
                      'error': result.get('error_type')}, ensure_ascii=False, indent=2))
    return int(not result['passed'])


if __name__ == '__main__':
    raise SystemExit(main())
