#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""RIZ-1290 browser evidence against a disposable copy of group2, never port 18283."""
import hashlib
import json
import os
import re
import secrets
import tempfile
import time
import urllib.parse
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
GROUP2 = Path('/opt/ops/qa-env/group2')
SECRETS = Path('/opt/ops/secrets/daxin-sim-test-accounts.env')
OUT = ROOT / 'capture-evidence/local-verification/agent-2001-u05-control-profit-settings'
ODDS_WRITE = '/Monitor/UpdateOdds'
SETTING_READ = '/SettingSubCompanyOddsReduce/GetSubCompanySettingOddsReduce'
SETTING_WRITE = '/SettingSubCompanyOddsReduce/UpdateSubCompanySettingOddsReduce'
MARKET_WRITE = '/Monitor/UpdateStatus'


def endpoint(url, path):
    return urllib.parse.urlsplit(url).path.lower().rstrip('/').endswith(path.lower())


def login(page, base, account='dxqa02', password=None, *, wait_for_game=True):
    if password is None:
        password = 'x'  # Local-only sim demo login for the Level 2 fixture.
        if account == 'dxqa02':
            password = next(line.partition('=')[2].strip() for line in SECRETS.read_text().splitlines()
                            if line.startswith('DAXIN_TEST_DXQA02_PASSWORD='))
    page.goto(base, wait_until='domcontentloaded')
    page.fill('input[name=SafeCode]', 'x')
    page.eval_on_selector('form[action="/App/TestSpeed"]', 'f=>f.removeAttribute("target")')
    page.click('input[type=submit]')
    page.locator('.fn-line-type[name="0"]').click()
    device = page.locator('.fn-device-type[name="0"]')
    if device.is_visible():
        device.click()
    page.locator('a.url:visible').first.click()
    page.fill('input[name=account]', account)
    page.fill('input[name=password]', password)
    page.locator('#btn_submit,input[type=submit]').first.click()
    page.locator('#nav').wait_for()
    prompt = page.locator('.layui-layer:visible .layui-layer-btn0').first
    if prompt.is_visible():
        prompt.click()
    if not wait_for_game:
        return
    # Shell startup can still replace the initial iframe after the navigation bar appears.
    page.wait_for_function("""() => {
      const frame = document.querySelector('#ifr_main');
      const win = frame?.contentWindow;
      return !!document.querySelector('#lottery_list .item.active[SessionID]')
        && win?.location.pathname === '/g/App/Index' && !!win.G?.hashFn?.oddslog
        && !!window.G?.instance?.header;
    }""", timeout=10000)


def response_after(page, path, action, *, method='GET', query=None):
    def matches(r):
        params = urllib.parse.parse_qs(urllib.parse.urlsplit(r.url).query)
        return (endpoint(r.url, path) and r.request.method == method
                and (query is None or all(params.get(k) == [v] for k, v in query.items())))

    with page.expect_response(matches, timeout=10000) as wait:
        action()
    return wait.value


def number(text):
    return float(text.strip().replace(',', ''))


def run(page, base, state_file, bets_file, result, shot):
    checks = result['checks']
    posted = []
    page.on('request', lambda r: posted.append(r.url) if r.method == 'POST' else None)

    def count(path):
        return sum(endpoint(url, path) for url in posted)

    def status(game):
        r = page.request.get(f'{base}/g/App/GetStatus?GameId={game}')
        return r.json()['Data']

    login(page, base)
    fr = page.frame(name='ifr_main')
    sf = page.frame_locator('iframe[name=ifr_period_status]')
    sf.locator('#member-online-count').wait_for()
    opened, closed = sf.locator('#quickopen'), sf.locator('#quickclose')
    has_controls = bool(opened.count() and closed.count())
    initial = status(2001)['IsGameFastClosed']
    other = status(2002)['IsGameFastClosed']
    result['period_status'] = {'initial': status(2001), 'other_initial': other,
                               'has_controls': has_controls, 'mode': 'browser' if has_controls else 'API-only'}
    if not has_controls:
        shot(page, 'status-controls-absent')
    for target in (not initial, initial):
        button, inactive = (closed, opened) if target else (opened, closed)
        path = '/Period/FastClose' if target else '/Period/FastOpen'
        opposite = '/Period/FastOpen' if target else '/Period/FastClose'
        before = count(opposite)
        if has_controls:
            expect(inactive).to_have_class(re.compile(r'\bdisabled\b'))
            inactive.click()
            r = response_after(page, path, button.click, method='POST')
        else:
            r = page.request.post(base + '/g' + path + '?GameId=2001')
        data = status(2001)
        if has_controls:
            expect(button).to_have_class(re.compile(r'\bdisabled\b'))
        checks[path] = (r.json()['Status'] == 1 and data['IsGameFastClosed'] is target
                        and count(opposite) == before and status(2002)['IsGameFastClosed'] is other)
        result['period_status'][path] = {'response': r.json(), 'readback': data}
        if has_controls:
            shot(page, 'closed' if target else 'opened')
        alert = page.locator('.layui-layer:visible .layui-layer-btn0').first
        if alert.is_visible():
            alert.click()

    page.locator('#nav a[name=monitor]').click()
    row = fr.locator('tr[name=betno][id="200201"]')
    odds = row.locator('.Odds').first
    odds.wait_for()
    editor = fr.locator('#monitor_changeodds')
    field = editor.locator('[name=afterOdds]')
    submit = editor.locator('#btn_submit_changeodds')
    before = count(ODDS_WRITE)
    odds.click()
    original = number(field.input_value())
    field.fill(f'{original + .005:.4f}')
    shot(page, 'odds-editor')
    editor.locator('.fn-close-dialog-odds').click()
    expect(editor).to_be_hidden()
    checks['odds_cancel_no_write'] = count(ODDS_WRITE) == before and number(odds.inner_text()) == original
    odds.click()
    field.fill('')
    submit.click()
    expect(fr.get_by_text('这是必填字段', exact=True).first).to_be_visible()
    checks['odds_required_no_write'] = count(ODDS_WRITE) == before and editor.is_visible()
    shot(page, 'odds-required')
    delta = .005
    updated = round(original + delta, 4)
    field.fill(f'{updated:.4f}')
    r = response_after(page, ODDS_WRITE, submit.click, method='POST')
    payload = urllib.parse.parse_qs(r.request.post_data or '')
    expect(editor).to_be_hidden()
    expect(odds).to_have_text(re.compile(r'^' + re.escape(f'{updated:.4f}'.rstrip('0').rstrip('.')) + r'(?:\.?0*)$'))
    log = json.loads(state_file.read_bytes())['odds_adjust_logs'][-1]
    checks['odds_save_readback'] = (
        r.json()['Status'] == 1 and float(payload['oddsDelta'][0]) == delta
        and json.loads(payload['betNos'][0]) in ([200201], ['200201'])
        and log['BetNo'] == 200201 and log['ChangeValue'] == delta and log['AfterValue'] == updated)
    result['odds'] = {'before': original, 'after': updated, 'post': payload,
                      'response': r.json(), 'log': log, 'rendered_class': odds.get_attribute('class')}
    shot(page, 'odds-readback')

    def market_readback(market_ids):
        data = page.request.get(base + '/g/Monitor/GetPageInit?GameId=2001').json()['Data']['MainData']
        return {r['BetNo']: r['IsPaused'] for r in data['OddsData'] if r['MarketTypeId'] in market_ids}

    # Market-level buttons are distinct from the period-status iframe controls.
    market_close = fr.locator('.fn-status[name="1"]')
    checks['market_control_readback'] = False
    if market_close.is_visible():
        selection = fr.locator('#closeMarketType').input_value()
        market_ids = {int(x) for x in selection.split(',') if x.strip()}
        market_before = market_readback(market_ids)
        r = response_after(page, MARKET_WRITE, market_close.click, method='POST')
        market_after = market_readback(market_ids)
        result['market_control'] = {
            'market_ids': sorted(market_ids), 'close_status': r.json()['Status'],
            'before_paused': sum(market_before.values()), 'after_paused': sum(market_after.values()),
            'rows': len(market_after),
            'close_request': urllib.parse.parse_qs(r.request.post_data or ''),
            'dom_stopped_rows': fr.locator('tr.status-stop').count(),
        }
        fr.locator('#openMarketType').select_option(selection)
        r = response_after(page, MARKET_WRITE, fr.locator('.fn-status[name="0"]').click, method='POST')
        reopened = market_readback(market_ids)
        result['market_control'].update(open_status=r.json()['Status'], reopened_paused=sum(reopened.values()))
        checks['market_control_readback'] = (
            bool(market_before) and market_before.keys() == market_after.keys() == reopened.keys()
            and not any(market_before.values()) and all(market_after.values()) and not any(reopened.values())
            and result['market_control']['close_status'] == r.json()['Status'] == 1)

    # The seeded ledger uses the current period seen by the control page; no member bet is placed.
    period = fr.locator('#PeriodId').inner_text().strip()
    bets = [{'BetId': 910100 + i, 'GameId': 2001, 'PeriodNo': period, 'BetNo': bet,
             'BetMoney': money, 'Odds': price, 'Account': 'hyqa02', 'IsCancel': False, 'SettleStatus': 0}
            for i, (bet, money, price) in enumerate([(201101, 100, 9), (201102, 80, 10), (200103, 20, 40)])]
    bets_file.write_text(json.dumps(bets))
    state = json.loads(state_file.read_bytes())
    state.setdefault('finance', {})['stat_share_rate'] = .05
    state_file.write_text(json.dumps(state))
    r = response_after(page, '/Stat/GetBetData', page.locator('#nav a[name=stat]').click)
    data = r.json()['Data']
    expect(fr.locator('#bd_stat_body tr.betnos')).to_have_count(2)
    sums = [number(text) for text in fr.locator('.subnav .summoney').all_inner_texts()]
    rows = {x['BetNo']: (x['BetMoney'], x['PreProfitMoney']) for x in data['Datas']}
    rendered = {}
    for item in fr.locator('#bd_stat_body tr.betnos').all():
        cells = item.locator('td').all_inner_texts()
        rendered[int(item.get_attribute('id'))] = (number(cells[3]), number(cells[8]))
    checks['profit_rows_and_totals'] = (rows == rendered == {201101: (100, -36), 201102: (80, -31)}
                                       and data['SumMoney'] == sums == [180, 0, 20])
    handicap = fr.locator('#liability select[name=handicapId]')
    r = response_after(page, '/Stat/GetBetData', lambda: handicap.select_option('2'), query={'handicapId': '2'})
    checks['profit_handicap_request'] = r.json()['Status'] == 1 and handicap.input_value() == '2'
    result['profit'] = {'period': period, 'rendered_sums': sums, 'rendered_rows': rendered, 'api_rows': data['Datas'],
                        'handicap_response_sums': r.json()['Data']['SumMoney']}
    shot(page, 'profit-handicap-b')

    result['level3_menu'] = {name: page.locator(f'#nav a[name="{name}"]').is_visible()
                             for name in ('setting.blank', 'oddslog')}
    checks['level3_menu_restricted'] = not any(result['level3_menu'].values())
    shot(page, 'level3-menu')


def verify_level2(page, base, state_file, result, shot):
    checks = result['checks']
    # Start from a known safe-code state in the disposable fixture, not on the source account.
    state = json.loads(state_file.read_bytes())
    senior = next(row for row in state['agent_accounts'] if row['MemberId'] == 4327465)
    senior.update(IsSafeCode=False, SafeCodeSkipped=False)
    senior.pop('SafeCodeHash', None)
    state_file.write_text(json.dumps(state))
    posted = []
    page.on('request', lambda r: posted.append(r.url) if r.method == 'POST' and endpoint(r.url, SETTING_WRITE) else None)
    login(page, base, 'zzkk688888')
    fr = page.frame(name='ifr_main')

    log = result['odds']['log']
    try:
        response_after(page, '/SystemLog/GetDataPeriods', page.locator('#nav a[name=oddslog]').click)
    except Exception:
        result['oddslog_navigation'] = {
            'frame_path': urllib.parse.urlsplit(fr.url).path,
            'frame_hash': urllib.parse.urlsplit(fr.url).fragment,
            'modules': fr.locator('[name=module]').evaluate_all('els => els.map(el => el.id)'),
            'menu_target': page.evaluate('window.__daxinNavModule || null'),
        }
        raise
    periods = fr.locator('#oddslog select#PeriodId')
    periods.select_option('0')
    fr.locator('#SearchForm input[type=submit]').click()
    log_row = fr.locator('#LogContainer tbody tr').filter(has_text=str(log['PeriodNo'])).filter(
        has_text=log['BetNoName']).filter(has_text=str(log['ChangeValue'])).first
    expect(log_row).to_be_visible()
    result['odds']['rendered_log'] = log_row.locator('td').all_inner_texts()
    checks['odds_change_log_rendered'] = len(result['odds']['rendered_log']) == 7
    shot(page, 'odds-change-log')

    setting_nav = page.locator('#nav a[name="setting.blank"]')
    r = response_after(page, SETTING_READ, setting_nav.click)
    tab = fr.locator('#oddsreduce')
    expect(tab.locator('.aside .item.active a')).to_have_attribute('href', re.compile(r'setting\.oddsreduce2'))
    option = tab.locator('input[name=OddsReduce]').first
    original = number(option.input_value())
    api_value = float(r.json()['Data']['Main'][0]['OddsReduce'])
    checks['setting_tab_matches_api'] = original == api_value
    result['settings'] = {'tabs': tab.locator('.aside a').all_inner_texts(), 'first_value': original,
                          'sync_games': tab.locator('input[name=SyncGameIds]').count()}
    shot(page, 'setting-oddsreduce')
    before = len(posted)
    option.fill('')
    tab.locator('#btn_submit').click()
    expect(fr.get_by_text('这是必填字段', exact=True).first).to_be_visible()
    checks['setting_required_no_write'] = len(posted) == before and option.input_value() == ''
    shot(page, 'setting-empty-step')
    expected = round(original + .005, 4)
    option.fill(f'{expected:.4f}')
    r = response_after(page, SETTING_WRITE, tab.locator('#btn_submit').click, method='POST')
    result['settings']['initial_save_status'] = r.json()['Status']
    def safe_layer():
        for scope in (fr, page):
            layer = scope.locator('.layui-layer:visible:not(.layer-anim-close)').filter(
                has=scope.locator('input[name=infos]')).last
            if layer.is_visible():
                return scope.locator('#' + layer.get_attribute('id'))
        return None

    def wait_layer():
        for _ in range(40):
            if layer := safe_layer():
                return layer
            page.wait_for_timeout(100)
        raise RuntimeError('setting safe-code dialog missing')

    setup = wait_layer()
    expect(setup).to_be_visible()
    shot(page, 'setting-security-prompt')
    setup.locator('.layui-layer-close:visible, .layui-layer-btn1:visible').first.click()
    expect(setup).to_be_hidden()

    def readback():
        return float(page.request.get(base + '/g' + SETTING_READ + '?GameId=2001').json()['Data']['Main'][0]['OddsReduce'])

    checks['setting_security_cancel_no_retry'] = r.json()['Status'] == 8 and len(posted) == before + 1 and readback() == original
    r = response_after(page, SETTING_WRITE, tab.locator('#btn_submit').click, method='POST')
    setup = wait_layer()
    code = 'Qa' + secrets.token_hex(4)
    with page.expect_response(lambda r: endpoint(r.url, '/Member/SetSafeCode'), timeout=10000) as set_code:
        setup.locator('input[name=infos]').fill(code)
        setup.locator('input[type=submit]').click()
    result['settings']['set_code_status'] = set_code.value.json()['Status']
    verify = wait_layer()
    if '设定安全设置密码' in verify.inner_text():
        expect(setup).to_be_hidden()
        verify = wait_layer()
    r = response_after(page, SETTING_WRITE, lambda: (
        verify.locator('input[name=infos]').fill(code), verify.locator('input[type=submit]').click()), method='POST')
    form = urllib.parse.parse_qs(r.request.post_data or '')
    attempted = float(json.loads(form['Data'][0])['Main'][0]['OddsReduce'])
    saved = readback()
    result['settings'].update(save_status=r.json()['Status'], attempted=attempted, readback=saved,
                              response_keys=sorted(r.json().get('Data') or {}) if isinstance(r.json().get('Data'), dict) else [])
    checks['setting_save_persisted'] = r.json()['Status'] == 1 and saved == attempted == expected
    shot(page, 'setting-save-response')


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='daxin-u05-') as work:
        inputs = {name: (GROUP2 / name).read_bytes() for name in ('state.json', 'bets.json')}
        state_file, bets_file = (Path(work) / name for name in inputs)
        for name, blob in inputs.items():
            (Path(work) / name).write_bytes(blob)
        os.environ.update(DAXIN_STATE_FILE=str(state_file), DAXIN_BETS_FILE=str(bets_file),
                          DAXIN_STATE_ISOLATION_DIR=work, DAXIN_ISOLATE_STATE='1',
                          DAXIN_GO_CONTROL_SYNC='0', DAXIN_GO_ODDS_SYNC='0')
        os.environ.pop('DAXIN_AGENT_LOCAL', None)
        import local_sim_harness as harness

        evidence = Path(tempfile.mkdtemp(prefix='run-', dir=OUT))
        result = {'source': str(GROUP2), 'game': 2001, 'accounts': ['dxqa02', 'zzk688'], 'checks': {},
                  'mode': 'disposable-group2-copy', 'go_write_through': 'disabled', 'screenshots': []}

        def shot(page, name):
            path = evidence / f'{name}.png'
            page.screenshot(path=str(path), animations='disabled')
            result['screenshots'].append(path.name)

        try:
            import sim

            # A natural period close also sets IsPaused; freeze only this copy in an open period.
            current = sim.period_info(ts=time.time(), game_id=2001)
            fixture = json.loads(state_file.read_bytes())
            frozen = current['period_start'] + 5
            fixture.setdefault('time_freeze_by_game', {})['2001'] = frozen
            state_file.write_text(json.dumps(fixture))
            result['fixture_frozen_open_period'] = current['period_no']
            base = harness.base_url('agent')
            result['base'] = base
            with sync_playwright() as p:
                browser = p.chromium.launch(args=['--no-sandbox'])
                def new_page():
                    context = browser.new_context(viewport={'width': 1560, 'height': 950})
                    context.route('**/*', lambda route: route.continue_()
                                  if route.request.url.startswith(base + '/') else route.abort())
                    return context.new_page()

                page = new_page()
                try:
                    run(page, base, state_file, bets_file, result, shot)
                    page.context.close()
                    page = new_page()
                    verify_level2(page, base, state_file, result, shot)
                except Exception:
                    shot(page, 'failure')
                    raise
                browser.close()
        except Exception as exc:
            result['error'] = str(exc)
        finally:
            harness.cleanup()
            result['group2_source_unchanged'] = {
                name: hashlib.sha256((GROUP2 / name).read_bytes()).digest() == hashlib.sha256(blob).digest()
                for name, blob in inputs.items()
            }
    result['snapshot_removed'] = not Path(work).exists()
    result['passed'] = 'error' not in result and bool(result['checks']) and all(result['checks'].values())
    (evidence / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(evidence / 'result.json')
    print(json.dumps({k: result[k] for k in ('passed', 'checks', 'error') if k in result}, ensure_ascii=False))
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
