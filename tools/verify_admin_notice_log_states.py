#!/usr/bin/env python3
"""RIZ-1287: distinguish browser replay of an empty log from native group1 denial."""
import argparse
import json
from pathlib import Path
import sys

from playwright.sync_api import expect, sync_playwright

from qa_slot_lock import slot_lease
from verify_admin_2001_interactions import login
from verify_admin_game_entries import ORIGIN
from verify_visual_resources_2001 import PC, ROOT, Resources, git

sys.path.insert(0, str(ROOT / 'daxin-frontend'))
from verify_notice_log_empty import check as replay_empty, is_log_response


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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path, help='New evidence directory')
    args = parser.parse_args()
    args.out.mkdir()
    with slot_lease(1), sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
        try:
            native = check_native(browser, args.out)
            replay = replay_empty(browser, args.out)
        finally:
            browser.close()
    passed = native['passed'] and replay['passed']
    result = {'checkout': git('rev-parse', 'HEAD'), 'origin': ORIGIN,
              'native': native, 'replay': replay, 'passed': passed}
    (args.out / 'result.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'out': str(args.out), 'native_passed': native['passed'], 'replay_passed': replay['passed']}))
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(main())
