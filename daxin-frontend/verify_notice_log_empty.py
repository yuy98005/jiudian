#!/usr/bin/env python3
"""RIZ-1287: verify notice log empty, date filter, and pagination states in group1."""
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
PAGE_SIZE = 30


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


def paged_fixture(query):
    date_value = query.get('Date', [''])[0]
    index = 2 if query.get('pageindex') == ['2'] else 1
    start = (index - 1) * PAGE_SIZE + 1
    total = PAGE_SIZE + 1
    details = [
        {'CreatedTime': f'{date_value} 10:00:00', 'CreatedAccount': f'qa-log-{i:02d}',
         'Operation': 'QA sample', 'UpdateItem': 'Example', 'BeforeValue': 'A', 'AfterValue': 'B'}
        for i in range(start, min(start + PAGE_SIZE, total + 1))
    ]
    return {'Status': 1, 'Data': {'Details': details, 'PageIndex': index, 'PageSize': PAGE_SIZE,
                                  'RecordCount': total, 'PageCount': 2}}


def check_pagination(page, module, out, result):
    field = page.locator(DATE_FIELD)
    target = (date.fromisoformat(field.input_value()) - timedelta(days=1)).isoformat()
    select_date(page, DATE_FIELD, target)
    pager = module.locator('#pager')
    rows = module.locator('#tbody tr')
    result['pagination'] = {'source': 'synthetic 31-record browser fixture', 'selected_date': target, 'steps': []}
    for action, control, index in (
        ('search', module.locator('input[type="submit"]'), 1),
        ('next', pager.locator('.btn-next'), 2),
        ('previous', pager.locator('.btn-prev'), 1),
    ):
        ids = range(1, PAGE_SIZE + 1) if index == 1 else (PAGE_SIZE + 1,)
        actors = [f'qa-log-{i:02d}' for i in ids]
        with page.expect_response(is_log_response) as loaded:
            control.click()
        response = loaded.value
        query = parse_qs(urlsplit(response.url).query)
        step = {'action': action, 'request_date': query.get('Date', []), 'page_index': query.get('pageindex', []),
                'page_size': query.get('pagesize', []), 'http_status': response.status}
        result['pagination']['steps'].append(step)
        if (step['request_date'] != [target] or step['page_index'] != [str(index)]
                or (action != 'search' and step['page_size'] != [str(PAGE_SIZE)])
                or response.status != 200 or response.json()['Status'] != 1):
            return False
        expect(field).to_have_value(target)
        expect(pager.locator('.pageindex')).to_have_text(str(index))
        expect(pager.locator('.pagecount')).to_have_text('2')
        expect(rows.locator('td:nth-child(2)')).to_have_text(actors)
        expect(page.locator('.layui-layer:visible')).to_have_count(0)
        step.update(visible_page=index, row_count=len(actors), first_actor=actors[0], passed=True)
        if action == 'next':
            module.locator('table').nth(1).screenshot(path=out / 'notice-log-page-2.png')
    return True


def check(browser, out, *, pagination=False):
    fixture = json.loads(FIXTURE.read_bytes())
    if fixture['Status'] != 1 or fixture['Data']['RecordCount'] != 0 or fixture['Data']['Details'] != []:
        raise ValueError('Expected a successful empty notice log fixture')
    result = {'origin': DEFAULT_BASE, 'source': str(FIXTURE.relative_to(FRONTEND)),
              'scope': 'browser-only fixture; not a backend permission test',
              'fixture_gets': 0, 'blocked_non_read_requests': 0, 'page_errors': 0}
    context = browser.new_context(viewport=VIEWPORT, service_workers='block')
    login_allowed = True
    pagination_active = False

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
            query = parse_qs(urlsplit(request.url).query)
            route.fulfill(json=paged_fixture(query) if pagination_active else fixture)
        else:
            route.continue_()

    context.route('**/*', route_request)
    page = context.new_page()
    interaction_passed = False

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
            if pagination:
                pagination_active = True
                interaction_passed = check_pagination(page, module, out, result)
            else:
                interaction_passed = check_date_filter(page, module, empty, out, result)
    except (Error, AssertionError, ValueError) as exc:
        result['check_error'] = type(exc).__name__
    finally:
        context.close()
    result['passed'] = (interaction_passed and result['fixture_gets'] == (4 if pagination else 2)
                        and result['fixture_http_status'] == 200 and result['fixture_status'] == 1
                        and not result['blocked_non_read_requests'] and not result['page_errors']
                        and 'check_error' not in result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('outdir', type=Path, help='New evidence directory under an existing parent')
    parser.add_argument('--pagination', action='store_true', help='Replay two pages after selecting a filter date')
    args = parser.parse_args()
    with slot_lease(1), sync_playwright() as playwright:
        args.outdir.mkdir()
        browser = playwright.chromium.launch(headless=True, args=['--no-sandbox'])
        try:
            result = check(browser, args.outdir, pagination=args.pagination)
        finally:
            browser.close()
    print(json.dumps(result, indent=2))
    (args.outdir / 'result.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
