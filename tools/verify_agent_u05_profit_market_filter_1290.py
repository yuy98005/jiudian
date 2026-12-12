#!/usr/bin/env python3
"""RIZ-1290: check the rendered 2001 winner/runner-up total market filter."""
import json
import secrets
import socket
import subprocess
import tempfile
import traceback
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import Error, expect, sync_playwright

from verify_agent_2102_module_timing import ROOT, sim_server
from verify_agent_u05_control_profit_settings_2001 import endpoint, login, number

OUT = ROOT / 'capture-evidence/local-verification/coordinator/RIZ-1290'
STAT = '/Stat/GetBetData'
TARGET = '2001,2002,2003'


def verify(page, base, work, password, result):
    def route_local(route):
        request = route.request
        if not request.url.startswith(base + '/'):
            route.abort()
        elif endpoint(request.url, '/Bet/DoBet') or (
            request.method not in ('GET', 'HEAD') and not any(
                endpoint(request.url, path) for path in ('/App/TestSpeed', '/Member/DoLogin')
            )
        ):
            result['blocked_write_requests'] += 1
            route.abort()
        else:
            route.continue_()

    page.route('**/*', route_local)
    login(page, base, 'qa_timing_agent', password)
    game = page.frame(name='ifr_main')
    assert game is not None
    panel = game.locator('#liability')

    def read_after(control, markets=None):
        def matches(request):
            query = parse_qs(urlsplit(request.url).query)
            return (request.frame == game and request.method == 'GET' and endpoint(request.url, STAT)
                    and (markets is None or query.get('marketTypeIds') == [markets]))

        with page.expect_request_finished(matches) as event:
            control.click()
        req = event.value
        response = req.response()
        body = response.json()
        assert response.status == 200 and body['Status'] == 1
        query = parse_qs(urlsplit(req.url).query)
        return body['Data'], {key: query.get(key, [None])[0] for key in ('link', 'marketTypeIds')}

    initial, _ = read_after(page.locator('#nav a[name=stat]'))
    expect(panel.locator('.subnav .item')).to_have_count(3)
    period = initial['CurrentPeriodNo']
    # Populate only the disposable fixture, without using a bet or control endpoint.
    (work / 'bets.json').write_text(json.dumps([
        {'BetId': 912900 + i, 'GameId': 2001, 'PeriodNo': str(period), 'BetNo': bet,
         'BetMoney': stake, 'Odds': odds, 'Account': 'qa_timing_member', 'MemberId': 880003,
         'IsCancel': False, 'SettleStatus': 0}
        for i, (bet, stake, odds) in enumerate(((201101, 100, 9), (201102, 80, 10), (200103, 20, 40)))
    ]))

    target = panel.locator('.subnav .item').filter(has_text='冠亚和')
    data, query = read_after(target, TARGET)
    row = result['filter'] = {
        'endpoint': STAT, 'method': 'GET', 'http': 200, 'status': 1, 'request_finished': True,
        'query': query, 'expected_period': period, 'response_period': data['CurrentPeriodNo'],
        'api_sums': data['SumMoney'],
        'api_rows': [[r['BetNo'], r['BetMoney'], r['PreProfitMoney']] for r in data['Datas']],
    }
    expect(panel.locator('.subnav .item.on')).to_contain_text('冠亚和')
    rendered = panel.locator('#bd_stat_body tr.betnos')
    expect(rendered).to_have_count(1)
    expect(rendered).to_have_attribute('id', '200103')
    cells = rendered.locator('td').all_inner_texts()
    row['dom_rows'] = [[int(rendered.get_attribute('id')), number(cells[3]), number(cells[8])]]
    row['dom_sums'] = [number(text) for text in panel.locator('.subnav .summoney').all_inner_texts()]
    row['dom_game'] = game.evaluate('Number(Global.GameId)')
    row['active_group'] = '冠亚和'
    assert query == {'link': '3', 'marketTypeIds': TARGET}
    assert row['dom_game'] == 2001 and row['expected_period'] == row['response_period']
    assert row['dom_rows'] == row['api_rows'] and row['dom_rows'][0][:2] == [200103, 20]
    assert row['dom_sums'] == row['api_sums'] == [180, 0, 20]
    assert not result['blocked_write_requests']


def main():
    if {name for _, name in socket.if_nameindex()} != {'lo'}:
        raise SystemExit('loopback-only network namespace required')
    OUT.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix='profit-market-filter-', dir=OUT))
    password = secrets.token_hex(8)
    result = {'revision': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
              'scope': 'disposable loopback sim; synthetic 2001 stakes',
              'blocked_write_requests': 0, 'passed': False}
    with tempfile.TemporaryDirectory(prefix='daxin-u05-read-') as tmp, sim_server(Path(tmp), password) as base:
        work = Path(tmp)
        state_file = work / 'state.json'
        state = json.loads(state_file.read_text())
        state['time_freeze_by_game'] = {'2001': datetime.fromisoformat('2026-12-11T10:00:05+08:00').timestamp()}
        state['finance'] = {'stat_share_rate': .05}
        state_file.write_text(json.dumps(state))
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(args=['--no-sandbox'])
            page = browser.new_page(viewport={'width': 1560, 'height': 950}, service_workers='block')
            page.set_default_timeout(7000)
            try:
                verify(page, base, work, password, result)
                result['passed'] = True
            except (AssertionError, Error, KeyError, ValueError, IndexError) as exc:
                result.update(error_type=type(exc).__name__,
                              failed_line=traceback.extract_tb(exc.__traceback__)[-1].lineno)
            finally:
                browser.close()
    path = out / 'result.json'
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(path)
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
