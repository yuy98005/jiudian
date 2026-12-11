#!/usr/bin/env python3
"""RIZ-1336: capture the native 2001 baseline before hierarchy support.

The shared click probe follows the sim's direct-to-member path. This is not
the final acceptance test for the archived multi-level path.
"""
import json
import os
import socket
import tempfile
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

from verify_agent_report_back_1328 import describe_nodes, verify
from verify_agent_u05_control_profit_settings_2001 import GROUP2, ROOT, login

ARCHIVE = ROOT / 'capture-evidence/line-report-lv1-20261210-204159/maps'
OUT = ROOT / 'capture-evidence/local-verification/agent-report-native-1336'
GAME = 2001


def shape(data):
    return {
        'nodes': [[n['NodeLevel'], n['IsLink'], n['ChildType']] for n in describe_nodes(data)],
        'row_child_types': [r['ChildType'] for r in data.get('DataList', []) if r.get('ChildType')],
        'child_level': data.get('ChildLevel'),
    }


def main():
    if {name for _, name in socket.if_nameindex()} != {'lo'}:
        raise SystemExit("Run with: unshare --net sh -c 'ip link set lo up && python3 tools/verify_agent_report_native_1336.py'")
    files = {name: (GROUP2 / name).read_bytes() for name in ('state.json', 'bets.json')}
    accounts = {a['Account']: a for a in json.loads(files['state.json'])['agent_accounts']}
    root, agent, member = (accounts[name] for name in ('zzk688', 'dxqa02', 'hyqa02'))
    assert [a['MemberLevel'] for a in (root, agent, member)] == [2, 3, 11]
    assert agent['ParentId'] == root['MemberId'] and member['ParentId'] == agent['MemberId']
    day = (date.today() - timedelta(days=1)).isoformat()
    result = {'source': 'disposable group2 sim', 'game': GAME, 'day': day,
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
            {'BetId': 910000 + GAME, 'GameId': GAME, 'PeriodNo': day.replace('-', '') + '001',
             'BetNo': 203401, 'Odds': 2, 'BetMoney': 100, 'TotalBetMoney': 100,
             'BetTime': day + ' 10:00:00', 'BetStatus': 1, 'SettleStatus': 1,
             'MemberProfitMoney': 100, 'ResultMoney': 200, 'Account': member['Account'],
             'MemberId': member['MemberId'], 'HandicapId': 1}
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
    assert endpoints == result['native_responses'].keys()
    return 0 if result['clicks']['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
