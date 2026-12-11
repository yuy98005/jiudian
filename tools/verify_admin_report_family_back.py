#!/usr/bin/env python3
"""Check single-game report queries and the native return button on group1."""
import json
from datetime import datetime, timezone
from urllib.parse import parse_qs, unquote, urlsplit

from playwright.sync_api import expect, sync_playwright

from verify_admin_2001_interactions import fill_like_user, login
from verify_admin_game_entries import ORIGIN
from verify_visual_resources_2001 import PC, ROOT, Resources, git, path


CASES = ((2001, '2026-12-10'), (2102, '2026-12-10'), (2202, '2026-12-10'),
         (2300, '2026-12-10'), (2300, '2026-12-08'))
FORM = '#main input[type="submit"][value="查询"]'
GAME_INPUTS = '#main input[id^="game_lottery_type"]'


def report_case(page, out, gid, date):
    result = {'game': gid, 'date': date}
    step = 'open'
    try:
        if urlsplit(page.url).fragment != '!report':
            page.locator('#nav a[href="#!report"]').click()
        submit = page.locator(FORM)
        expect(submit).to_be_visible()
        expect(page.locator(GAME_INPUTS)).to_have_count(9)
        step = 'select'
        page.locator('#main .btn_select_none').click()
        expect(page.locator(GAME_INPUTS + ':checked')).to_have_count(0)
        page.locator(f'#game_lottery_type{gid}').click()
        selected = page.locator(GAME_INPUTS + ':checked').evaluate_all(
            '(els) => els.map(el => el.id.replace("game_lottery_type", ""))')
        result['selected'] = selected
        assert selected == [str(gid)]
        for name in ('startDate', 'endDate'):
            field = page.locator(f'#main input[name="{name}"]')
            fill_like_user(field, date)
            page.keyboard.press('Escape')
            expect(field).to_have_value(date)

        step = 'query'
        with page.expect_response(lambda r: path(r.url) == '/Report/GetReportSummary') as pending:
            submit.click()
        response = pending.value
        payload = response.json()
        query = parse_qs(urlsplit(response.url).query)
        result['request'] = {'path': path(response.url), 'method': response.request.method,
                             'http': response.status, 'status': payload.get('Status'),
                             'args': {key: query.get(key) for key in ('gameIds', 'startDate', 'endDate')}}
        assert response.status == 200 and payload['Status'] == 1
        assert query.get('gameIds') == [str(gid)]
        assert query.get('startDate') == query.get('endDate') == [date]
        result['summary_rows'] = len(payload['Data']['DataList'])
        result['list_route'] = unquote(urlsplit(page.url).fragment).split('?', 1)[0]
        back = page.locator('#main input.fn-path-back[value="返回"]')
        expect(back).to_be_visible()
        assert result['list_route'] == '!report.list'
        step = 'list'
        module = page.locator('#main #report')
        empty = module.get_by_text('暂无数据', exact=True)
        result['empty'] = result['summary_rows'] == 0
        if result['empty']:
            expect(empty).to_be_visible()
        else:
            expect(empty).to_have_count(0)
            expect(module.locator('tbody a.fn-view-report').first).to_be_visible()
        module.screenshot(path=str(out / f'{gid}-{date}.png'),
                          mask=[] if result['empty'] else [module.locator('tbody')],
                          mask_color='#b3b3b3')

        step = 'back'
        back.click()
        expect(submit).to_be_visible()
        expect(page.locator(GAME_INPUTS)).to_have_count(9)
        result['back_route'] = urlsplit(page.url).fragment
        assert result['back_route'] == '!report'
        result['dates_after_back'] = [page.locator(f'#main input[name="{name}"]').input_value()
                                      for name in ('startDate', 'endDate')]
        result['passed'] = True
    except Exception as exc:
        result.update(passed=False, failure={'step': step, 'type': type(exc).__name__})
    return result


def main():
    stamp = datetime.now(timezone.utc)
    out = ROOT / 'capture-evidence/local-verification/admin-report-family-back' / stamp.strftime('%Y%m%dT%H%M%S%fZ')
    out.mkdir(parents=True)
    report = {'checkout': git('rev-parse', 'HEAD'), 'source': 'group1 local direct', 'viewport': PC}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
        page = browser.new_context(viewport=PC, service_workers='block').new_page()
        page.set_default_timeout(8000)
        resources = Resources(page, ORIGIN, 'daxin-frontend')
        report['authentication'] = login(page, ORIGIN, allow_fallback=False)['authentication_status']
        report['cases'] = []
        if report['authentication'] == 'dologin-reached-shell':
            for gid, date in CASES:
                resources.phase = f'report-{gid}'
                report['cases'].append(report_case(page, out, gid, date))
        browser.close()
        report.update(blocked_writes=resources.blocked, page_errors=dict(resources.page_errors))
    report['passed'] = (len(report['cases']) == len(CASES) and all(row['passed'] for row in report['cases'])
                        and not report['blocked_writes'] and not report['page_errors'])
    (out / 'result.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(out)
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
