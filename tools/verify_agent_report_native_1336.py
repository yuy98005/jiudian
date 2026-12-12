#!/usr/bin/env python3
"""Capture the RIZ-1336 baseline or verify native multi-level return for RIZ-1328."""
import argparse
import json
import os
import socket
import tempfile
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import expect, sync_playwright

from verify_agent_report_back_1328 import describe_nodes, location, verify
from verify_agent_u05_control_profit_settings_2001 import GROUP2, ROOT, login, response_after

ARCHIVE = ROOT / 'capture-evidence/line-report-lv1-20261210-204159/maps'
OUT = ROOT / 'capture-evidence/local-verification/agent-report-native-1336'
GAME = 2001
FIXTURE_BET_NUMBERS = {2001: 203401, 2102: 101101, 2202: 400202, 2300: 1300101}


def shape(data):
    return {
        'nodes': [[n['NodeLevel'], n['IsLink'], n['ChildType']] for n in describe_nodes(data)],
        'row_child_types': [r['ChildType'] for r in data.get('DataList', []) if r.get('ChildType')],
        'child_level': data.get('ChildLevel'),
    }


def verify_hierarchy(page, day, agent_id, member_id, out, result, *, gid=GAME, mixed_tabs=False):
    start_day = (date.fromisoformat(day) - timedelta(days=1)).isoformat()
    gids = (GAME, 2300) if mixed_tabs else (gid,)

    def click(step, endpoint, action, module, parent=None, child_type=None):
        response = response_after(page, '/Report/' + endpoint, action)
        query = parse_qs(urlsplit(response.url).query)
        body = response.json()
        data = body['Data']
        result[step] = {'location': location(page), 'context': shape(data)}
        assert body['Status'] == 1 and data['RecordCount'] > 0, step
        assert query.get('gameIds', [''])[0].split(',') == list(map(str, gids)), step
        expected_start = day if step == 'detail' else start_day
        assert (query.get('startDate') or query.get('start')) == [expected_start], step
        assert (query.get('endDate') or query.get('end')) == [day], step
        if parent is not None:
            assert query.get('parentid') == [str(parent)], step
            assert query.get('childtype') == [str(child_type)], step
        page.wait_for_function("""([module, parent]) => {
          const [path, query] = decodeURIComponent(location.hash).split('?');
          const params = new URLSearchParams(query);
          return path === module && (parent === null || params.get('parentid') === String(parent));
        }""", arg=[module, parent])
        result[step]['location'] = location(page)
        assert result[step]['location']['reportType'] == '0', step
        return data

    def row(data, parent, child_type):
        assert any(str(r.get('ChildId')) == str(parent) and str(r.get('ChildType')) == str(child_type)
                   for r in data['DataList']), f'missing row: target {parent}, ChildType={child_type}'
        return report.locator(
            f'tbody a.fn-view-report[param*=\'"parentid":{parent},\'][param*=\'"childtype":{child_type},\']')

    def back_button(panel, data, target, child_type):
        button = panel.locator('.fn-path-back')
        links = [n for n in describe_nodes(data) if str(n['IsLink']) in ('1', 'True')]
        assert links, 'response has no clickable breadcrumb'
        assert (str(links[-1]['NodeId']), str(links[-1]['ChildType'])) == (
            str(target), str(child_type)), 'response points to the wrong breadcrumb target'
        return button

    game = page.locator(f'#lottery_list .item[gameid="{gid}"]')
    if not game.evaluate("el => el.classList.contains('active')"):
        game.click()
    page.wait_for_function("""gid => Number(document.querySelector(
        '#ifr_main')?.contentWindow?.Global?.GameId) === gid""", arg=gid)
    page.locator('#nav a[href="#!report"]').click()
    report = page.locator('#report')
    selected_game = report.locator(f'#game_lottery_type{gid}')
    expect(selected_game).to_be_visible()
    others = ''.join(f':not([value="{game_id}"])' for game_id in gids)
    for box in report.locator(f'.checkbox_game:checked{others}').all()[::-1]:
        box.uncheck()
    for game_id in gids:
        report.locator(f'#game_lottery_type{game_id}').check()
    expect(report.locator('.checkbox_game:checked')).to_have_count(len(gids))
    report.locator('input[name=startDate]').fill(start_day)
    report.locator('input[name=endDate]').fill(day)
    report.locator('input[name=endDate]').press('Tab')

    total = click('total', 'GetReportSummary', report.locator('input[type=submit]').click, '#!report.list')
    try:
        agent_link = row(total, agent_id, 1)
    except AssertionError as exc:
        result['blocked_at'] = 'total-to-agent'
        result['reason'] = str(exc)
        page.screenshot(path=str(out / 'total-to-agent-blocked.png'))
        return False
    agent = click('agent', 'GetReportSummary', agent_link.click, '#!report.list', agent_id, 1)
    members = click('members', 'GetReportSummary', row(agent, agent_id, 2).click,
                    '#!report.list', agent_id, 2)
    daily = click('daily', 'GetReportMemberSummary', row(members, member_id, 6).click,
                  '#!report.member_summary', member_id, 6)
    detail = click('detail', 'GetReportBetDetail', report.locator('tbody a.fn-view-report').click,
                   '#!report.detail', member_id, 5)
    detail_panel = page.locator('#report_detail')
    detail_rows = [[int(r['BetId']), int(r['GameId'])] for r in detail['DataList'] if r.get('BetId')]
    result['detail']['bet_ids_and_games'] = detail_rows
    assert sorted(detail_rows) == [[910000 + g, g] for g in gids], 'detail contains wrong or extra bets'
    expect(detail_panel).to_contain_text(str(910000 + gid))
    page.screenshot(path=str(out / 'detail.png'))
    if mixed_tabs and not verify_mixed_tabs(page, detail_panel, day, member_id, gids, detail_rows, out, result):
        return False
    returned = click('detail_back', 'GetReportMemberSummary', back_button(detail_panel, detail, member_id, 6).click,
                     '#!report.member_summary', member_id, 6)
    expect(report.locator('tbody a.fn-view-report')).to_contain_text(day)
    page.screenshot(path=str(out / 'detail-back.png'))
    click('daily_back', 'GetReportSummary', back_button(report, returned, agent_id, 1).click,
          '#!report.list', agent_id, 1)
    expect(row(agent, agent_id, 2)).to_be_visible()
    page.screenshot(path=str(out / 'daily-back.png'))
    return True


def verify_mixed_tabs(page, panel, day, member_id, gids, original, out, result):
    endpoint = '/Report/GetReportBetDetail'
    tabs = panel.locator('#game_list')
    rendered = panel.locator('#tbody tr[gameid]:not([gameid=""])')
    expect(tabs.locator('.item.active')).to_have_attribute('id', '0')

    def select(game_id):
        old_row = rendered.first.element_handle()
        response = response_after(page, endpoint, tabs.locator(f'.item[id="{game_id}"]').click)
        query = parse_qs(urlsplit(response.url).query)
        body = response.json()
        assert body['Status'] == 1
        data = body['Data']
        rows = [[int(r['BetId']), int(r['GameId'])] for r in data['DataList'] if r.get('BetId')]
        assert query.get('gameId') == [str(game_id)]
        assert query.get('gameIds') == [','.join(map(str, gids))]
        assert query.get('parentid') == [str(member_id)] and query.get('pageindex') == ['1']
        assert (query.get('startDate') or query.get('start')) == [day]
        assert (query.get('endDate') or query.get('end')) == [day]
        expect(tabs.locator('.item.active')).to_have_attribute('id', str(game_id))
        page.wait_for_function('(row) => !row.isConnected', arg=old_row)
        expect(rendered).to_have_count(len(rows))
        dom_rows = rendered.evaluate_all('rows => rows.map(r => [Number(r.cells[0].textContent), Number(r.getAttribute("gameid"))])')
        assert dom_rows == rows
        return {'gameId': game_id, 'current_game_id': data['CurrentGameId'],
                'bet_ids_and_games': rows, 'rendered_bet_ids_and_games': dom_rows}

    result['single_tab'] = select(gids[-1])
    all_requests = []
    page.on('request', lambda req: all_requests.append(
        parse_qs(urlsplit(req.url).query).get('gameId'))
        if urlsplit(req.url).path.endswith(endpoint) else None)
    try:
        result['all_tab'] = select(0)
    except PlaywrightTimeout:
        result['all_tab'] = {'requests': all_requests, 'active_tab': tabs.locator('.item.active').get_attribute('id')}
        page.screenshot(path=str(out / 'all-tab-blocked.png'))
        return False
    page.screenshot(path=str(out / 'all-tab-restored.png'))
    assert result['single_tab']['current_game_id'] == gids[-1], 'selected tab not reflected by backend'
    assert result['single_tab']['bet_ids_and_games'] == [[910000 + gids[-1], gids[-1]]], 'single tab leaks other games'
    return result['all_tab']['current_game_id'] == 0 and result['all_tab']['bet_ids_and_games'] == original


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--acceptance', action='store_true', help='require the complete multi-level click path')
    parser.add_argument('--game', type=int, choices=FIXTURE_BET_NUMBERS, default=GAME)
    parser.add_argument('--mixed-tabs', action='store_true', help='check 2001/2300 mixed detail, then reset to All')
    args = parser.parse_args()
    if args.mixed_tabs and (not args.acceptance or args.game != GAME):
        parser.error('--mixed-tabs requires --acceptance with the default shell game')
    if not args.acceptance and args.game != GAME:
        parser.error('--game other than 2001 requires --acceptance')
    if {name for _, name in socket.if_nameindex()} != {'lo'}:
        raise SystemExit("Run with: unshare --net sh -c 'ip link set lo up && python3 tools/verify_agent_report_native_1336.py'")
    files = {name: (GROUP2 / name).read_bytes() for name in ('state.json', 'bets.json')}
    accounts = {a['Account']: a for a in json.loads(files['state.json'])['agent_accounts']}
    root, agent, member = (accounts[name] for name in ('zzk688', 'dxqa02', 'hyqa02'))
    assert [a['MemberLevel'] for a in (root, agent, member)] == [2, 3, 11]
    assert agent['ParentId'] == root['MemberId'] and member['ParentId'] == agent['MemberId']
    day = (date.today() - timedelta(days=1)).isoformat()
    result = {'source': 'disposable group2 sim',
              'mode': 'mixed-tabs' if args.mixed_tabs else 'acceptance' if args.acceptance else 'baseline',
              'game': args.game, 'day': day, 'archive_game': GAME,
              'seeded_tree_levels': [2, 3, 11], 'native_responses': {}, 'clicks': {}}
    result['archived_shapes'] = {
        name: shape(json.loads((ARCHIVE / f'{name}.json').read_text())['resp']['Data'])
        for name in ('summary-0', 'summary-1', 'summary-2', 'member-summary', 'bet-detail')
    }
    OUT.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix='run-', dir=OUT))
    with tempfile.TemporaryDirectory(prefix='daxin-riz1336-') as directory:
        state, bets = Path(directory) / 'state.json', Path(directory) / 'bets.json'
        state.write_bytes(files['state.json'])
        bets.write_text(json.dumps([
            {'BetId': 910000 + gid, 'GameId': gid, 'PeriodNo': day.replace('-', '') + '001',
             'BetNo': bet_no, 'Odds': 2, 'BetMoney': 100, 'TotalBetMoney': 100,
             'BetTime': day + ' 10:00:00', 'BetStatus': 1, 'SettleStatus': 1,
             'MemberProfitMoney': 100, 'ResultMoney': 200, 'Account': member['Account'],
             'MemberId': member['MemberId'], 'HandicapId': 1}
            for gid, bet_no in FIXTURE_BET_NUMBERS.items() if args.acceptance or gid == GAME
        ]))
        os.environ.update(DAXIN_STATE_FILE=str(state), DAXIN_BETS_FILE=str(bets),
                          DAXIN_STATE_ISOLATION_DIR=directory, DAXIN_ISOLATE_STATE='1',
                          DAXIN_GO_CONTROL_SYNC='0', DAXIN_GO_ODDS_SYNC='0')
        os.environ.pop('DAXIN_AGENT_LOCAL', None)
        import local_sim_harness as harness

        endpoints = {'GetReportSummary', 'GetReportMemberSummary', 'GetReportBetDetail'}

        def record(response):
            endpoint = urlsplit(response.url).path.rsplit('/', 1)[-1]
            if endpoint in endpoints and response.ok:
                body = response.json()
                if body.get('Status') == 1:
                    result['native_responses'].setdefault(endpoint, shape(body['Data']))

        try:
            base = harness.base_url('agent')
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(args=['--no-sandbox'])
                page = browser.new_page(viewport={'width': 1560, 'height': 950})
                page.set_default_timeout(7000)
                page.route('**/*', lambda route: route.continue_()
                           if route.request.url.startswith(base + '/') else route.abort())
                page.on('response', record)
                login(page, base, 'zzkk688888')
                if args.acceptance:
                    clicks = result['clicks']
                    try:
                        clicks['passed'] = verify_hierarchy(
                            page, day, agent['MemberId'], member['MemberId'], out, clicks,
                            gid=args.game, mixed_tabs=args.mixed_tabs)
                    except (AssertionError, PlaywrightTimeout) as exc:
                        clicks.update(passed=False, error=str(exc).split('\n', 1)[0])
                        page.screenshot(path=str(out / 'acceptance-error.png'))
                else:
                    verify(page, GAME, day, out, result['clicks'])
                browser.close()
        finally:
            harness.cleanup()
    result['group2_source_unchanged'] = all((GROUP2 / name).read_bytes() == blob
                                            for name, blob in files.items())
    path = out / 'result.json'
    path.write_text(json.dumps(result, indent=2) + '\n')
    print(path)
    assert result['group2_source_unchanged']
    if not args.acceptance:
        assert endpoints == result['native_responses'].keys()
    return 0 if result['clicks']['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
