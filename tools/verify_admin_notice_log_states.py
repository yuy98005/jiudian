#!/usr/bin/env python3
"""RIZ-1287: distinguish browser replay of an empty log from native group1 denial."""
import argparse
from datetime import date, timedelta
import json
from pathlib import Path
import sys
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

from qa_slot_lock import slot_lease
from verify_admin_2001_interactions import login
from verify_admin_2001_stat_result_oddslog import select_date
from verify_admin_game_entries import ORIGIN
from verify_visual_resources_2001 import PC, ROOT, Resources, git, path

sys.path.insert(0, str(ROOT / 'daxin-frontend'))
from verify_notice_log_empty import DATE_FIELD, EMPTY_TEXT, FIXTURE, LOG_PATH, is_log_response, paged_fixture
from verify_notice_log_empty import check as replay_empty


def check_native(browser, out):
    page = browser.new_page(viewport=PC, service_workers='block')
    resources = Resources(page, ORIGIN, 'daxin-frontend')
    result = {'source': 'group1-native', 'fixture_enabled': False}
    try:
        result['authentication'] = login(page, ORIGIN, allow_fallback=False)['authentication_status']
        assert result['authentication'] == 'dologin-reached-shell'
        resources.phase = 'native-notice-log'
        with page.expect_response(is_log_response) as loaded:
            page.locator('#nav a[href="#!log"]').first.click()
        response = loaded.value
        body = response.json()
        result.update(http=response.status, status=body.get('Status'))
        assert response.status == 200 and body.get('Status') == 2
        assert isinstance(body.get('Data'), str) and '没有操作权限' in body['Data']
        denial = page.locator('.layui-layer:visible').filter(has_text='没有操作权限')
        expect(denial).to_be_visible()
        expect(page.locator('#main #notice[use="SystemLog/log"] #tbody tr')
               .filter(has_text='暂无数据')).to_have_count(0)
        result.update(permission_alert_visible=True, empty_table_visible=False)
        denial.screenshot(path=out / 'native-permission-alert.png')
    except Exception as exc:
        result['error'] = type(exc).__name__
    finally:
        page.context.close()
    result.update(blocked_writes=resources.blocked, page_errors=dict(resources.page_errors))
    result['passed'] = (result.get('permission_alert_visible') is True and not resources.blocked
                        and not resources.page_errors and 'error' not in result)
    return result


def check_populated_to_empty(browser, out):
    page = browser.new_page(viewport=PC, service_workers='block')
    resources = Resources(page, ORIGIN, 'daxin-frontend')
    empty = json.loads(FIXTURE.read_bytes())
    populated = None
    result = {'source': 'browser-only synthetic fixture', 'requests': []}

    def replay_log(route):
        if route.request.method != 'GET':
            return route.fallback()
        query = parse_qs(urlsplit(route.request.url).query)
        payload = paged_fixture(query) if query.get('Date') == [populated] else empty
        data = payload['Data']
        result['requests'].append({'date': query.get('Date', []), 'page': query.get('pageindex', []),
                                   'status': payload['Status'], 'total': data['RecordCount'],
                                   'rows': len(data['Details'])})
        route.fulfill(json=payload)

    def get_log(control):
        with page.expect_response(is_log_response) as loaded:
            control.click()
        assert loaded.value.status == 200 and loaded.value.json()['Status'] == 1

    try:
        result['authentication'] = login(page, ORIGIN, allow_fallback=False)['authentication_status']
        assert result['authentication'] == 'dologin-reached-shell'
        resources.phase = 'notice-log-transition'
        page.route(lambda url: urlsplit(url).netloc == resources.origin and path(url) == LOG_PATH,
                   replay_log)
        get_log(page.locator('#nav a[href="#!log"]').first)
        module = page.locator('#main #notice[use="SystemLog/log"]')
        form = module.locator('input[type=submit]')
        pager = module.locator('#pager')
        table = module.locator('table').nth(1)
        rows = module.locator('#tbody tr')
        expect(rows).to_have_text([EMPTY_TEXT])
        today = date.fromisoformat(page.locator(DATE_FIELD).input_value())
        populated = (today - timedelta(days=1)).isoformat()
        different = (today - timedelta(days=2)).isoformat()
        result.update(populated_date=populated, empty_date=different)
        select_date(page, DATE_FIELD, populated)
        get_log(form)
        expect(rows).to_have_count(30)
        expect(pager.locator('.pagecount')).to_have_text('2')
        get_log(pager.locator('.btn-next'))
        expect(pager.locator('.pageindex')).to_have_text('2')
        expect(rows).to_have_count(1)
        expect(rows.first.locator('td').nth(1)).to_have_text('qa-log-31')
        table.screenshot(path=out / 'populated-page-2.png')

        select_date(page, DATE_FIELD, different)
        get_log(form)
        expect(rows).to_have_text([EMPTY_TEXT])
        expect(rows.first).to_be_visible()
        expect(pager.get_by_text('2', exact=True)).to_have_count(0)
        expect(page.locator('.layui-layer:visible')).to_have_count(0)
        assert [(r['date'], r['page'], r['total'], r['rows']) for r in result['requests'][1:]] == [
            ([populated], ['1'], 31, 30), ([populated], ['2'], 31, 1), ([different], ['1'], 0, 0)]
        table.screenshot(path=out / 'empty-after-date-change.png')
        result['stale_rows_and_page_removed'] = True
    except Exception as exc:
        result['error'] = type(exc).__name__
    finally:
        page.context.close()
    result.update(blocked_writes=resources.blocked, page_errors=dict(resources.page_errors))
    result['passed'] = (result.get('stale_rows_and_page_removed') is True and not resources.blocked
                        and not resources.page_errors and 'error' not in result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path, help='New evidence directory')
    parser.add_argument('--populated-to-empty', action='store_true',
                        help='Verify changing the date from populated page 2 to an empty page 1')
    args = parser.parse_args()
    args.out.mkdir()
    with slot_lease(1), sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
        try:
            if args.populated_to_empty:
                transition = check_populated_to_empty(browser, args.out)
                checks = {'transition': transition}
            else:
                checks = {'native': check_native(browser, args.out),
                          'replay': replay_empty(browser, args.out)}
        finally:
            browser.close()
    passed = all(check['passed'] for check in checks.values())
    result = {'checkout': git('rev-parse', 'HEAD'), 'origin': ORIGIN,
              **checks, 'passed': passed}
    (args.out / 'result.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'out': str(args.out), 'passed': passed}))
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(main())
