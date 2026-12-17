#!/usr/bin/env python3
"""Verify the two repaired RIZ-1286 admin settings reads through the native UI."""

import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import socket
from traceback import extract_tb
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright

import verify_admin_company_notice_fixture as fixture
from verify_admin_2001_interactions import norm_path


ROOT = Path(__file__).resolve().parents[1]
AUTO_REDUCE = '/SettingOddsReduce/GetSettingOddsAutoReduce'
EXTRA = '/SettingExtra/GetExtraSetting'
# Fail closed if the fixture loads the shared worktree instead of this export.
CHECK_SOURCE = """
import server
from pathlib import Path

assert Path(server.__file__).resolve() == Path.cwd() / 'server.py'
assert Path(server.sim.__file__).resolve() == Path.cwd().parent / 'shared/sim.py'
assert server.sim.STATE_ISOLATED
"""


def read(page, endpoint, action, result):
    with page.expect_response(lambda response: response.request.method == 'GET'
                              and norm_path(response.url).removeprefix('/g') == endpoint) as pending:
        action()
    response = pending.value
    payload = response.json()
    requested = parse_qs(urlsplit(response.url).query).get('SubCompanyId', [None])[0]
    result.update(http=response.status, status=payload['Status'], requested_company=requested)
    assert response.ok and payload['Status'] == 1
    return payload['Data']


def check_auto_reduce(page, frame, report):
    module = frame.locator('[use="Setting/oddsdrop"]')
    selector = module.locator('select[name=SubCompanyId]')
    tab = frame.locator('.aside .item a').get_by_text('\u81ea\u964d\u8d54\u7387', exact=True)
    for phase, selected, requested, action in (
        ('company-default', '1', None, tab.click),
        ('first-level-agent', '2', '2', lambda: selector.select_option('2')),
        ('company-return', '1', '1', lambda: selector.select_option('1')),
    ):
        result = report['cases'][phase] = {}
        data = read(page, AUTO_REDUCE, action, result)
        result.update(response_company=data.get('SubCompanyId'), has_type_datas='TypeDatas' in data,
                      has_sub_companys='SubCompanys' in data)
        assert result['requested_company'] == requested and str(data['SubCompanyId']) == selected
        expect(selector).to_have_value(selected)
        expect(selector.locator('option')).to_have_count(2)
        if requested is not None:
            expect(module.locator('#SubCompanyId')).to_have_value(selected)
        group = module.locator('[data-typedata]')
        expect(group).to_have_count(1)
        expect(group).to_be_visible()
        expect(group).to_have_attribute('data-typedata', '1')
        expect(group.locator('input[name=SettingStatus1][value="0"]')).to_be_checked()
        columns = group.locator('.mt10 > div:has(input[name=NumOfPeriod])')
        expect(columns).to_have_count(2)
        assert [column.locator('input[name=NumOfPeriod]').count() for column in columns.all()] == [13, 12]
        rows = group.locator('.item:has(input[name=NumOfPeriod])')
        expect(rows).to_have_count(25)
        periods = [row.locator('span.bold').inner_text() for row in rows.all()]
        assert periods == [str(period) for period in range(1, 26)]
        for name in ('MissOutOddsReduce', 'RepeatOddsReduce'):
            controls = group.locator(f'input[name={name}]')
            expect(controls).to_have_count(25)
            assert all(control.input_value() == '0' and control.is_visible() for control in controls.all())
        result.update(rendered_periods=periods, column_rows=[13, 12],
                      selector_value=selector.input_value(), stopped=True, zero_rates=True, passed=True)
    return module


def check_misc(page, frame, report):
    result = report['cases']['misc'] = {}
    tab = frame.locator('.aside .item a').get_by_text('\u6742\u9879', exact=True)
    data = read(page, EXTRA, tab.click, result)
    module = frame.locator('[use="Setting/other"]')
    assert data['IsUseSafePassword'] is False
    for field, expected in (('CompanyReportQueryLimitDays', 45), ('MiddleReportQueryLimitDays', 30),
                            ('MemberLockForNonLoginDays', 15)):
        assert data[field] == expected
        control = module.locator(f'[name={field}]')
        expect(control).to_be_visible()
        expect(control).to_have_value(str(expected))
        result[field] = control.input_value()
    lock = module.locator('[name=MemberLockForNonLoginDays]')
    expect(lock.locator('option:checked')).to_have_text('15')
    result['passed'] = True
    return module


def screenshot(page, module, output, name):
    path = output.with_name(f'{output.stem}-{name}.png')
    box = module.locator('form').bounding_box()
    assert box is not None
    x, y = max(0, box['x']), max(0, box['y'])
    clip = {'x': x, 'y': y,
            'width': min(box['x'] + box['width'], page.viewport_size['width']) - x,
            'height': min(box['y'] + box['height'], page.viewport_size['height']) - y}
    image = page.screenshot(clip=clip)
    with path.open('xb') as stream:
        stream.write(image)


def record_error(result, error):
    result['error'] = type(error).__name__
    result['failed_at'] = [f'{entry.name}:{entry.lineno}' for entry in extract_tb(error.__traceback__)
                           if entry.filename == __file__]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, help='New JSON file with an existing parent directory')
    args = parser.parse_args()
    if {name for _, name in socket.if_nameindex()} != {'lo'}:
        parser.error('run through tools/run_loopback.py')
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error('output must be new and its parent must exist')

    report = fixture.profile_result('admin-2001-settings-render')
    report.update(ticket='RIZ-1286', network='loopback-only', response_replacement=False, cases={},
                  sources={name: sha256((ROOT / name).read_bytes()).hexdigest()
                           for name in ('shared/sim.py', 'daxin-frontend/server.py')})
    state = {'fixture_account': 'qa1286-readonly', 'credit_reset_day': date.today().strftime('%Y%m%d')}
    try:
        with patch.multiple(fixture, ROOT=ROOT, CHILD=CHECK_SOURCE + fixture.CHILD), \
                fixture.server_for(state) as (base, _), sync_playwright() as p, \
                p.chromium.launch(headless=True, args=['--disable-background-networking']) as browser, \
                fixture.fixture_page(browser, base, report) as page:
            # This local fixture exercises settings clicks, not the RSA login contract.
            page.goto(base + '/App/Index', wait_until='domcontentloaded')
            page.wait_for_function("""() => {
                const frame = document.querySelector('#ifr_main')?.contentWindow;
                return frame?.Global?.GameId == 2001 && frame.document.readyState === 'complete';
            }""")
            frame = page.frame_locator('#ifr_main')
            report.update(native_login=False, entry='synthetic-shell-direct', game=2001)
            parent = page.locator('#nav span.item').filter(has=page.locator('a[name="setting.blank"]'))
            parent.hover()
            parent.locator('a[name="setting.blank"]').click()
            report['capture_errors'] = {}
            for name, check in (('auto-reduce', check_auto_reduce), ('misc', check_misc)):
                try:
                    screenshot(page, check(page, frame, report), args.output, name)
                except Exception as error:
                    record_error(report['capture_errors'].setdefault(name, {}), error)
    except Exception as error:
        record_error(report, error)
    report['passed'] = (len(report['cases']) == 4
                        and all(case.get('passed') for case in report['cases'].values())
                        and not (report.get('error') or report.get('capture_errors')
                                 or report['page_errors'] or report['blocked_business_posts']))
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2)
        stream.write('\n')
    print(json.dumps({'passed': report['passed'], 'output': str(args.output)}))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
