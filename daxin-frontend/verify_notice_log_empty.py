#!/usr/bin/env python3
"""RIZ-1287: replay the empty notice log and verify its date filter in group1."""
import argparse
import json
import sys
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import Error, expect, sync_playwright

FRONTEND = Path(__file__).resolve().parent
sys.path.insert(0, str(FRONTEND.parent / 'tools'))
from qa_slot_lock import slot_lease
from verify_admin_2001_interactions import DEFAULT_BASE, VIEWPORT, login, norm_path
from verify_admin_2001_stat_result_oddslog import select_date

LOG_PATH = '/SystemLog/GetNoticeLogs'
FIXTURE = FRONTEND / 'mock/data/SystemLog/GetNoticeLogs.json'
LOGIN_POSTS = {'/App/TestSpeed', '/Member/DoLogin', '/Member/GetLoginNonce', '/Member/GetAgreement'}
HEADERS = ('\u65e5\u671f/\u65f6\u95f4', '\u64cd\u4f5c\u8005\u540d\u79f0', '\u64cd\u4f5c',
           '\u4fee\u6539\u9879', '\u53d8\u52a8\u524d\u503c', '\u53d8\u52a8\u540e\u503c')
EMPTY_TEXT = '\u6682\u65e0\u6570\u636e'
DATE_FIELD = '#main #notice[use="SystemLog/log"] input[name="Date"]'


def is_log_response(response):
    return norm_path(response.url) == LOG_PATH and response.request.method == 'GET'


def check_date_filter(page, module, empty, out, result):
    field = page.locator(DATE_FIELD)
    initial = field.input_value()
    target = (date.fromisoformat(initial) - timedelta(days=1)).isoformat()
    previous_row = empty.element_handle()
    select_date(page, DATE_FIELD, target)
    expect(field).to_have_value(target)
    with page.expect_response(is_log_response) as filtered:
        module.locator('input[type="submit"]').click()
    response = filtered.value
    query = parse_qs(urlsplit(response.url).query)
    result['date_filter'] = {
        'initial_date': initial, 'selected_date': target, 'request_date': query.get('Date', []),
        'request_page_index': query.get('pageindex', []), 'method': response.request.method,
        'http_status': response.status, 'fixture_status': response.json()['Status'],
    }
    # An unchanged empty message would not prove the response refreshed the table.
    page.wait_for_function('(row) => !row.isConnected', arg=previous_row)
    expect(empty).to_have_count(1)
    expect(empty).to_have_text(EMPTY_TEXT)
    expect(empty).to_be_visible()
    expect(page.locator('.layui-layer:visible')).to_have_count(0)
    result['date_filter']['empty_table_refreshed'] = True
    module.locator('table').nth(1).screenshot(path=out / 'filtered-empty-table.png')
    return (query.get('Date') == [target] and query.get('pageindex') == ['1']
            and response.status == 200 and result['date_filter']['fixture_status'] == 1)


def check(browser, out):
    fixture = json.loads(FIXTURE.read_bytes())
    if fixture['Status'] != 1 or fixture['Data']['RecordCount'] != 0 or fixture['Data']['Details'] != []:
        raise ValueError('Expected a successful empty notice log fixture')
    result = {'origin': DEFAULT_BASE, 'source': str(FIXTURE.relative_to(FRONTEND)),
              'scope': 'browser-only fixture; not a backend permission test',
              'fixture_gets': 0, 'blocked_non_read_requests': 0, 'page_errors': 0}
    context = browser.new_context(viewport=VIEWPORT, service_workers='block')
    login_allowed = True

    def route_request(route):
        request = route.request
        method, path = request.method, norm_path(request.url)
        if urlsplit(request.url).netloc != urlsplit(DEFAULT_BASE).netloc:
            route.abort()
        elif method not in ('GET', 'HEAD') and not (
            login_allowed and method == 'POST' and path in LOGIN_POSTS
        ):
            result['blocked_non_read_requests'] += 1
            route.abort()
        elif method == 'GET' and path == LOG_PATH:
            result['fixture_gets'] += 1
            route.fulfill(json=fixture)
        else:
            route.continue_()

    context.route('**/*', route_request)
    page = context.new_page()
    filter_passed = False

    def record_page_error(_):
        result['page_errors'] += 1

    page.on('pageerror', record_page_error)
    try:
        info = login(page, DEFAULT_BASE, allow_fallback=False)
        login_allowed = False
        result['authenticated'] = info['authentication_status'] == 'dologin-reached-shell'
        if result['authenticated']:
            entry = page.locator('#nav a[href="#!log"]').first
            with page.expect_response(is_log_response) as logged:
                entry.click()
            result['fixture_http_status'] = logged.value.status
            result['fixture_status'] = logged.value.json()['Status']
            module = page.locator('#main #notice[use="SystemLog/log"]')
            expect(module.locator('table').nth(1).locator('thead td')).to_have_text(list(HEADERS))
            empty = module.locator('#tbody tr')
            expect(empty).to_have_count(1)
            expect(empty).to_have_text(EMPTY_TEXT)
            expect(empty).to_be_visible()
            expect(page.locator('.layui-layer:visible')).to_have_count(0)
            result['empty_table_visible'] = True
            module.locator('table').nth(1).screenshot(path=out / 'empty-table.png')
            filter_passed = check_date_filter(page, module, empty, out, result)
    except (Error, AssertionError, ValueError) as exc:
        result['check_error'] = type(exc).__name__
    finally:
        context.close()
    result['passed'] = (filter_passed and result.get('empty_table_visible') is True and result['fixture_gets'] == 2
                        and result['fixture_http_status'] == 200 and result['fixture_status'] == 1
                        and not result['blocked_non_read_requests'] and not result['page_errors']
                        and 'check_error' not in result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('outdir', type=Path, help='New evidence directory under an existing parent')
    args = parser.parse_args()
    with slot_lease(1), sync_playwright() as playwright:
        args.outdir.mkdir()
        browser = playwright.chromium.launch(headless=True, args=['--no-sandbox'])
        try:
            result = check(browser, args.outdir)
        finally:
            browser.close()
    print(json.dumps(result, indent=2))
    (args.outdir / 'result.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
