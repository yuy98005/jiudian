#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""RIZ-1291: supplemental browser evidence on a disposable group2 snapshot."""
import json
import os
import secrets
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

from verify_agent_u05_control_profit_settings_2001 import GROUP2, ROOT, endpoint, login, response_after

OUT = ROOT / 'capture-evidence/local-verification/agent-2001-u06-entry-operations'
OP_LIST = '/Operator/GetOperatorList'
OP_LOG = '/Operator/GetLoginLog'
LOGOUT = '/Member/Logout'


def seed_operator(sim):
    suffix = secrets.token_hex(3)
    account = 'u6' + suffix
    password = 'Qa' + secrets.token_hex(4)
    group = 'U06-' + suffix
    data = {'GroupName': group, 'PrivilegeId': [46], 'Remark': 'U06 fixture'}
    response = sim.api_operator_group_save({'Data': json.dumps(data)})
    if response['Status'] != 1:
        raise RuntimeError('could not seed restricted operator group')
    group_id = sim._operator_group_rows()[-1]['GroupId']
    rows = sim._operator_rows()
    mid = max((r['MemberId'] for r in rows), default=0) + 1
    rows.append({'MemberId': mid, 'Account': account, 'OperatorName': 'U06 QA',
                 'GroupId': group_id, 'GroupName': group, 'GameIds': [2001],
                 'IsDisabled': False, 'IsLocked': False, 'IsOnline': False,
                 'PasswordHash': sim._hash_local_password(password)})
    sim._operator_save_rows(rows)
    return account, password, mid, group


def verify(browser, base, operator, checks, evidence, shot):
    account, password, mid, group = operator
    blocked_hosts = set()

    def local_only(route):
        url = route.request.url
        if url.startswith(base + '/'):
            route.continue_()
        else:
            if host := urlsplit(url).hostname:
                blocked_hosts.add(host)
            route.abort()

    def context():
        ctx = browser.new_context(viewport={'width': 1560, 'height': 950})
        ctx.set_default_timeout(8000)
        ctx.route('**/*', local_only)
        return ctx

    ctx = context()
    page = ctx.new_page()
    login(page, base, account, password)
    nav = page.locator('#nav')
    visibility = {name: nav.locator(f'a[href="{href}"]').is_visible() for name, href in (
        ('operator', '#!operator'), ('group', '#!operator_group'), ('followbet', '#!followbet.list'))}
    evidence['restricted_menu'] = visibility
    allowed = nav.locator('a[name=stat]').is_visible()
    checks['restricted_operator_menu'] = allowed and not any(visibility.values())
    evidence['restricted_privileges'] = page.evaluate("""() => {
      const p = Global.Privileges;
      return {OperatorView: p.OperatorView, OperatorGroupView: p.OperatorGroupView,
              FollowBetView: p.FollowBetView, ProfitView: p.ProfitView};
    }""")
    shot(page, 'restricted-menu')

    logout_posts = []
    page.on('request', lambda r: logout_posts.append(r.method) if endpoint(r.url, LOGOUT) else None)
    page.locator('#btn_logout').click()
    confirm = page.locator('.layui-layer:visible').filter(has_text='确定退出吗').last
    expect(confirm).to_be_visible()
    shot(page, 'logout-confirm')
    confirm.locator('.layui-layer-btn1').click()
    expect(confirm).to_be_hidden()
    checks['logout_cancel_keeps_session'] = not logout_posts and endpoint(
        ctx.request.get(base + '/App/Index').url, '/App/Index')
    page.locator('#btn_logout').click()
    with page.expect_request(lambda r: r.is_navigation_request() and r.frame == page.main_frame) as navigation:
        r = response_after(page, LOGOUT, confirm.locator('.layui-layer-btn0').click, method='POST')
    evidence['logout_navigation_host'] = urlsplit(navigation.value.url).hostname
    redirect = ctx.request.get(base + '/App/Index')
    checks['logout_session_end'] = r.ok and not endpoint(redirect.url, '/App/Index')
    checks['logout_destination_local'] = evidence['logout_navigation_host'] == urlsplit(base).hostname
    ctx.close()

    ctx = context()
    page = ctx.new_page()
    login(page, base, 'zzkk688888')
    more = page.locator('#fn_more_notice')
    r = response_after(page, '/Notice/GetLatestNotices', more.click, query={'DataLimit': '4'})
    rows = r.json()['Data']['Details']
    dialog = page.locator('.layui-layer:visible').filter(has_text='公告').last
    expect(dialog.locator('tbody tr')).to_have_count(len(rows))
    checks['announcement_more_readback'] = bool(rows) and len(rows) <= 4 and (
        rows[0]['CreatedTime'] in dialog.inner_text())
    evidence['announcement_count'] = len(rows)
    shot(page, 'more-announcement')
    dialog.locator('.layui-layer-close').click()
    expect(dialog).to_be_hidden()

    nav = page.locator('#nav')
    nav.locator('a[href="#!operator_group"]').click()
    group_row = page.locator('#operator_group tbody tr').filter(has_text=group).first
    expect(group_row).to_be_visible()
    checks['restricted_group_listed'] = group in group_row.inner_text()
    nav.locator('a[href="#!operator"]').click()
    op = page.locator('#operator')
    expect(op.locator('input[name=keyword]')).to_be_visible()

    def search(term):
        op.locator('input[name=keyword]').fill(term)
        r = response_after(page, OP_LIST, op.locator('input[type=submit]').click, query={'keyword': term})
        return r.json()['Data']

    empty = search('no-' + account)
    expect(op.locator('#tbody')).to_contain_text('暂无数据')
    checks['operator_search_empty'] = empty['RecordCount'] == 0
    shot(page, 'operator-search-empty')
    hit = search(account)
    hit_row = op.locator('#tbody tr').filter(has_text=account)
    expect(hit_row).to_contain_text(group)
    checks['operator_search_hit'] = hit['RecordCount'] == 1 and hit['Data'][0]['MemberId'] == mid
    shot(page, 'operator-search-hit')

    r = response_after(page, OP_LOG, hit_row.locator('a[href^="#!operator.log"]').click)
    audit = r.json()['Data']
    log_row = page.locator('#memberlogin #tbody tr').first
    expect(log_row).to_contain_text('手动退出')
    record = audit['Data'][0]
    checks['operator_logout_audit_readback'] = (audit['RecordCount'] == 1 and bool(record['LoginTime'])
                                               and bool(record['LogoutTime']) and record['LogoutReason'] == '手动退出')
    evidence['operator_audit'] = {k: record[k] for k in ('LoginTime', 'LogoutTime', 'LogoutReason')}
    shot(page, 'operator-logout-audit')

    r = response_after(page, '/Htmls/net-test.html', page.locator('.fn-netspeed').click)
    speed_panel = page.locator('div').filter(has=page.locator('iframe[src^="/Htmls/net-test.html"]')).filter(
        has=page.locator('input.fn-close[value=X]')).last
    expect(speed_panel).to_be_visible()
    speed_panel.locator('input.fn-close[value=X]').click()
    expect(speed_panel).to_be_hidden()
    checks['speed_test_local_panel'] = r.ok
    evidence['blocked_external_hosts'] = sorted(blocked_hosts)
    ctx.close()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    evidence_dir = Path(tempfile.mkdtemp(prefix='run-', dir=OUT))
    result = {'checks': {}, 'evidence': {}, 'mode': 'disposable-group2-copy'}

    def shot(page, name):
        page.screenshot(path=str(evidence_dir / f'{name}.png'), animations='disabled')

    with tempfile.TemporaryDirectory(prefix='daxin-u06-') as tmp:
        copies = {name: (GROUP2 / name).read_bytes() for name in ('state.json', 'bets.json')}
        for name, blob in copies.items():
            (Path(tmp) / name).write_bytes(blob)
        os.environ.update(DAXIN_STATE_FILE=str(Path(tmp) / 'state.json'),
                          DAXIN_BETS_FILE=str(Path(tmp) / 'bets.json'),
                          DAXIN_STATE_ISOLATION_DIR=tmp, DAXIN_ISOLATE_STATE='1',
                          DAXIN_GO_CONTROL_SYNC='0', DAXIN_GO_ODDS_SYNC='0')
        os.environ.pop('DAXIN_AGENT_LOCAL', None)
        import local_sim_harness as harness
        import sim

        try:
            operator = seed_operator(sim)
            base = harness.base_url('agent')
            with sync_playwright() as p:
                browser = p.chromium.launch(args=['--no-sandbox'])
                verify(browser, base, operator, result['checks'], result['evidence'], shot)
                browser.close()
        except Exception as exc:
            result['error'] = str(exc)
        finally:
            harness.cleanup()
        result['group2_source_unchanged'] = all((GROUP2 / name).read_bytes() == blob for name, blob in copies.items())
    result['passed'] = 'error' not in result and bool(result['checks']) and all(result['checks'].values())
    path = evidence_dir / 'result.json'
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(path)
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
