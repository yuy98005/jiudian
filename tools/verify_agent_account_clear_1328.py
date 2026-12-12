#!/usr/bin/env python3
"""RIZ-1328: clear a no-match account filter and restore the member list."""
import json
import secrets
import socket
import subprocess
import tempfile
import traceback
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import Error, expect, sync_playwright

from verify_agent_2102_module_timing import ROOT, sim_server
from verify_agent_u05_control_profit_settings_2001 import endpoint, login

OUT = ROOT / 'capture-evidence/local-verification/coordinator/RIZ-1328'
LIST = '/Member/GetMemberList'
MISS = 'no_match_riz1328'
FIXTURE_MEMBER = 'qa_timing_member'


def verify(page, base, password, result):
    def local_reads(route):
        req = route.request
        if not req.url.startswith(base + '/'):
            route.abort()
        elif endpoint(req.url, '/Bet/DoBet') or (
            req.method not in ('GET', 'HEAD') and not any(
                endpoint(req.url, path) for path in ('/App/TestSpeed', '/Member/DoLogin')
            )
        ):
            result['blocked_business_writes'] += 1
            route.abort()
        else:
            route.continue_()

    page.route('**/*', local_reads)
    login(page, base, 'qa_timing_agent', password)
    game = page.frame(name='ifr_main')
    assert game is not None
    account = game.locator('#account')
    field = account.locator('input[name=account]')
    submit = account.locator('input[type=submit][value="查询"]')
    rows = account.locator('#tbody .account-list-link')
    empty = account.locator('#tbody').get_by_text('暂无数据!', exact=True)

    def read(step, control, token=None):
        row = {'step': step}
        result['steps'].append(row)

        def matches(req):
            if req.frame != game or req.method != 'GET' or not endpoint(req.url, LIST):
                return False
            query = parse_qs(urlsplit(req.url).query, keep_blank_values=True)
            return token is None or query.get('account', [''])[0] == token

        with page.expect_request_finished(matches) as event:
            control.click()
        req = event.value
        response = req.response()
        body = response.json()
        query = parse_qs(urlsplit(req.url).query, keep_blank_values=True)
        data = body.get('Data') or {}
        model = data.get('SearchModel') or {}
        names = [item['Account'] for item in data.get('MemberList', [])]
        row.update(http=response.status, status=body.get('Status'), request_finished=True,
                   api_count=len(names), api_level=model.get('MemberLevel'),
                   query_has_keyword=bool(query.get('account', [''])[0]),
                   response_has_keyword=bool(model.get('Account')),
                   query_has_game=any(key.lower() == 'gameid' for key in query))
        assert row['http'] == 200 and row['status'] == 1
        assert not row['query_has_game']
        return row, names

    read('open-account', page.locator('#nav a[name="account.list"]'))
    before, original = read('select-members', account.locator('#member_level').get_by_text('会员', exact=True))
    expect(rows).to_have_text(original)
    assert FIXTURE_MEMBER in original and before['api_level'] == 11

    field.fill(MISS)
    missing, names = read('search-no-match', submit, MISS)
    expect(empty).to_be_visible()
    expect(rows).to_have_count(0)
    assert not names and missing['api_level'] == 11
    missing['empty_visible'] = True

    field.clear()
    restored, names = read('clear-and-submit', submit, '')
    expect(rows).to_have_text(original)
    expect(empty).to_have_count(0)
    expect(field).to_have_value('')
    expect(account.locator('input[name=MemberLevel]')).to_have_value('11')
    restored.update(dom_count=rows.count(), original_list_restored=names == original,
                    empty_removed=True, field_cleared=True, dom_member_level=11,
                    shell_active=page.locator('#nav a[name="account.list"]').evaluate(
                        "a => a.classList.contains('active')"),
                    context=game.evaluate("""() => ({
                        game: Number(Global.GameId), level: Number(Global.Level),
                        route: decodeURIComponent(location.hash).split('?')[0]
                    })"""))
    assert restored['context'] == {'game': 2001, 'level': 3, 'route': '#!account.list'}
    assert restored['shell_active'] and restored['original_list_restored']
    assert restored['api_level'] == 11 and not restored['response_has_keyword']
    assert not result['blocked_business_writes']


def main():
    if {name for _, name in socket.if_nameindex()} != {'lo'}:
        raise SystemExit('loopback-only network namespace required')
    OUT.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix='account-clear-', dir=OUT))
    password = secrets.token_hex(8)
    result = {'revision': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
              'source': 'disposable loopback sim with synthetic accounts', 'steps': [],
              'blocked_business_writes': 0, 'passed': False}
    with tempfile.TemporaryDirectory(prefix='daxin-riz1328-clear-') as tmp, sim_server(Path(tmp), password) as base:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(args=['--no-sandbox'])
            page = browser.new_page(viewport={'width': 1560, 'height': 950}, service_workers='block')
            page.set_default_timeout(7000)
            try:
                verify(page, base, password, result)
                result['passed'] = True
            except (AssertionError, Error, KeyError, ValueError) as exc:
                result.update(error_type=type(exc).__name__,
                              failed_line=traceback.extract_tb(exc.__traceback__)[-1].lineno)
            finally:
                browser.close()
    path = out / 'result.json'
    path.write_text(json.dumps(result, indent=2) + '\n')
    print(path)
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
