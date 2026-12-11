#!/usr/bin/env python3
"""RIZ-1286: group1 password template delivery through the real menu."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from qa_slot_lock import slot_lease
from verify_admin_2001_interactions import game_frame, login
from verify_admin_2001_settings_personal import click_dropdown_link
from verify_admin_game_entries import ORIGIN
from verify_visual_resources_2001 import PC, ROOT, Resources, git, path

TEMPLATE = '/Htmls/password.html'
FIELDS = ('OldPassword', 'NewPassword', 'ConfirmPassword')


def check(page, resources, out, report):
    report['authentication'] = login(page, ORIGIN, allow_fallback=False)['authentication_status']
    assert report['authentication'] == 'dologin-reached-shell'
    resources.phase = 'password-menu'
    with page.expect_response(lambda r: path(r.url) == TEMPLATE and r.request.method == 'GET') as loaded:
        click_dropdown_link(page, '个人中心', href_part='password')
    response = loaded.value
    content = response.body()
    built = (ROOT / 'daxin-frontend/webroot' / TEMPLATE.lstrip('/')).read_bytes()
    report['template'] = {'http': response.status, 'response_sha256': sha256(content).hexdigest(),
                          'local_sha256': sha256(built).hexdigest(), 'matches_local': content == built}
    assert response.status == 200 and content == built

    form = page.locator('#main #password form')
    expect(form).to_be_visible()
    fields = form.locator('input[type=password]')
    assert fields.evaluate_all('(fields) => fields.map(f => f.name)') == list(FIELDS)
    for field in fields.all():
        expect(field).to_have_value('')
        field.fill('qa-reset-placeholder')
    form.locator('input[type=reset]').click()
    for field in fields.all():
        expect(field).to_have_value('')
    report['reset_cleared_fields'] = list(FIELDS)
    form.screenshot(path=out / 'password-after-reset.png', mask=[fields])

    click_dropdown_link(page, '个人中心', link_name='info')
    expect(game_frame(page).get_by_text('基本信息', exact=True).first).to_be_visible()
    expect(form).to_be_hidden()
    report['returned_to_personal_info'] = True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path, help='New evidence directory')
    args = parser.parse_args()
    args.out.mkdir()
    report = {'source': 'group1-local-sim', 'checkout': git('rev-parse', 'HEAD'), 'viewport': PC}
    with slot_lease(1), sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
        page = browser.new_page(viewport=PC, service_workers='block')
        page.set_default_timeout(8000)
        resources = Resources(page, ORIGIN, 'daxin-frontend')
        try:
            check(page, resources, args.out, report)
        except Exception as exc:
            report['error'] = type(exc).__name__
        finally:
            browser.close()
        report.update(blocked_writes=resources.blocked, page_errors=dict(resources.page_errors))
    report['passed'] = (report.get('returned_to_personal_info') is True and not report['blocked_writes']
                        and not report['page_errors'] and 'error' not in report)
    (args.out / 'result.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
