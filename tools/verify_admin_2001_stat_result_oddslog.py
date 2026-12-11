#!/usr/bin/env python3
"""RIZ-1288: click-only evidence against the local group1 admin simulator."""
import json
import re
from datetime import date
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import sync_playwright

import verify_admin_2001_interactions as base

MODULE = 'stat-result-oddslog'
STAT = '/stat/getbetdata'
SELL = '/stat/selldetailinitial'
RESULT = '/drawresult/getresultlist'
PERIODS = '/systemlog/getdataperiods'
ODDS = '/systemlog/getoddschangedata'
SUB_ODDS = '/systemlog/getsubcompanyadjustoddsdata'
SETTINGS = '/systemlog/getsystemsettingdata'
SETTING_TYPES = '/systemlog/getsystemsettingtypes'
PLAY_TYPES = '/systemlog/getplaytypes'
SUBCOMPANIES = '/systemlog/getallowadjustoddssubcompany'
CAPTURE = {STAT, SELL, RESULT, PERIODS, ODDS, SUB_ODDS, SETTINGS,
           SETTING_TYPES, PLAY_TYPES, SUBCOMPANIES}
HISTORICAL_DATE = '2026-12-10'
HISTORICAL_PERIOD = '20261210255'
SAFE_FIELDS = {
    'Status', 'Data', 'CurrentPeriodNo', 'CurrentPeriod', 'PeriodNo', 'PeriodStatus',
    'IsOpened', 'IsClosed', 'IsDrawed', 'IsSettled', 'Level', 'TodayProfit',
    'IsOpenSellCompanyFunction', 'IsAllowSell', 'IsReadOnly', 'SumMoney', 'Datas',
    'Details', 'List', 'Periods', 'RecordCount', 'PageCount', 'PageIndex', 'PageSize',
    'DrawTime', 'SumValue', 'BigSmall', 'SingleDouble', 'CreatedTimeString',
    'HandicapBelong', 'OperatorAccount', 'BetNoName', 'HandicapName', 'BeforeValue',
    'AfterValue', 'ChangeValue', 'SystemSettingTypeId', 'SystemSettingTypeName',
    'PlayTypeId', 'PlayTypeName', 'SubcompanyId', 'SubcompanyName',
} | {f'Ball{i}' for i in range(1, 11)} | {f'Code{i}DragonTiger' for i in range(1, 6)}


def path(url):
    return base.norm_path(url).rstrip('/').lower()


def safe_body(value):
    if isinstance(value, dict):
        return {key: safe_body(item) for key, item in value.items() if key in SAFE_FIELDS}
    if isinstance(value, list):
        return [safe_body(item) for item in value]
    return value


class Recorder(base.Recorder):
    def __init__(self):
        super().__init__()
        self.latest = {}

    def begin(self, module, step, writer):
        super().begin(module, step, writer)
        self.latest.clear()

    def on_response(self, scope, response):
        super().on_response(scope, response)
        entry, _ = self.responses[-1]
        entry['_writer'] = None  # Only persist projected JSON from explicit endpoints.

    def collect(self):
        pending = self.responses[self.cursor:]
        rows = super().collect()
        for entry, response in pending:
            endpoint = path(entry['url'])
            if (endpoint not in CAPTURE or entry['step'] != self.current['step'] or
                    entry['resource_type'] not in ('xhr', 'fetch')):
                continue
            payload = response.json()
            if not isinstance(payload, dict) or not isinstance(payload.get('Data'), dict):
                raise ValueError(f'{endpoint}: unexpected response envelope')
            data = safe_body(payload)
            self.latest[endpoint] = data['Data']
            entry['api_status'] = data.get('Status')
            entry['body_file'] = self.current['writer'].save_api_body(
                entry['step'], entry['url'], json.dumps(data, ensure_ascii=False, indent=2))
        return rows


def matches(url, endpoint, params):
    query = {key.lower(): val[-1] for key, val in parse_qs(
        urlsplit(url).query, keep_blank_values=True).items()}
    return path(url) == endpoint and all(query.get(k.lower()) == str(v) for k, v in params.items())


def select_date(frame, selector, target):
    field = frame.locator(selector)
    current = date.fromisoformat(field.input_value())
    wanted = date.fromisoformat(target)
    delta = (wanted.year - current.year) * 12 + wanted.month - current.month
    field.click()
    calendar = frame.locator('.date_selector:visible')
    for _ in range(abs(delta)):
        calendar.locator('.month_nav .next' if delta > 0 else '.month_nav .prev').click()
    calendar.locator(f'td.selectable_day[date="{target}"]').click()


def snapshot(frame, module):
    return frame.evaluate(r'''module => {
        const root = document.getElementById(module);
        const txt = el => el?.innerText.trim() ?? '';
        const vis = el => !!el?.getClientRects().length && getComputedStyle(el).visibility === 'visible';
        const body = root?.querySelector(
            {liability: '#bd_stat_body', oddslog: '#LogContainer tbody', result: '.bd tbody'}[module]);
        const rows = [...(body?.rows ?? [])].filter(row => row.cells.length > 1);
        return {
            hash: location.hash, game: window.Global?.GameId, level: window.Global?.Level,
            headers: [...(body?.closest('table').querySelectorAll('thead th') ?? [])].map(txt),
            empty: txt(body).includes('暂无数据'), rowCount: rows.length,
            rows: rows.slice(0, 3).map(row => [...row.cells].map(txt)),
            balls: rows.slice(0, 3).map(row => [...row.querySelectorAll('.ball-pk10')].map(
                el => Number([...el.classList].find(c => /^ball-\d+$/.test(c))?.slice(5)))),
            controls: [...(root?.querySelectorAll('select, input:not([type=password]):not([name=SafeCode])') ?? [])]
                .filter(vis).map(el => ({name: el.id || el.name, value: el.value,
                    options: el.options?.length ?? null, checked: el.type === 'radio' ? el.checked : null})),
            tabs: [...(root?.querySelectorAll('.subnav .item') ?? [])].map(
                el => ({text: txt(el), active: el.classList.contains('on')})),
            totals: [...(root?.querySelectorAll('.summoney') ?? [])].map(txt),
            period: module === 'liability' ? txt(root?.querySelector('#PeriodId')) : '',
            close: txt(root?.querySelector('#CloseTime')), draw: txt(root?.querySelector('#DrawTime')),
            profit: txt(root?.querySelector('#TodayProfit')),
            dragon: txt(root?.querySelector('#bd_doubledragondata .static-header')),
            pager: txt(root?.querySelector('#pager')),
            inventory: Object.fromEntries(['.fn-sell-detail', '.fn-itemodds', '.fn-sell',
                '.fn-company-sell', '.fn-view'].map(
                sel => [sel, [...(root?.querySelectorAll(sel) ?? [])].filter(vis).length])),
        };
    }''', module)


def result_matches(state, data):
    details = data['Details']
    if not details:
        return state['empty'] and not state['rowCount']
    if state['rowCount'] != len(details):
        return False
    for row, balls, item in zip(state['rows'], state['balls'], details):
        if balls != [item[f'Ball{i}'] for i in range(1, 11)] or sorted(balls) != list(range(1, 11)):
            return False
        keys = ['PeriodNo', 'DrawTime', 'SumValue', 'BigSmall', 'SingleDouble']
        keys += [f'Code{i}DragonTiger' for i in range(1, 6)]
        if row[:2] + row[3:] != [str(item[key]) for key in keys]:
            return False
    return True


def capture(page, rec, writer):
    def frame():
        return base.game_frame(page)

    def menu(name):
        page.locator(f'#nav a[name="{name}"]').click()

    def control(selector):
        return frame().locator(selector)

    def step(name, module, endpoint, action, params=None, check=None):
        row = base.start_step(rec, writer, MODULE, name)
        try:
            with page.expect_response(lambda r: matches(r.url, endpoint, params or {})):
                action()
            control(f'#{module}').wait_for()
            # Let this response's render callbacks and dependent requests settle.
            page.wait_for_timeout(450)
            row['state'] = snapshot(frame(), module)
            shot = f'{len(writer.steps) + 1:02d}-{name}.png'
            sensitive = 'input[type=password], input[name=SafeCode]'
            page.screenshot(path=str(writer.dir / 'shots' / shot), full_page=True,
                            mask=[page.locator(sensitive), frame().locator(sensitive)])
            row['screenshot'] = 'shots/' + shot
            row['network'] = rec.collect()
            hits = [n for n in row['network'] if n['step'] == name and
                    matches(n['url'], endpoint, params or {})]
            base.add_assert(row, 'expected_read_ok', bool(hits) and
                            all(n['status'] == 200 and n['api_status'] == 1 for n in hits), hits)
            base.add_assert(row, 'game_frame_2001', int(row['state']['game']) == 2001)
            base.add_assert(row, 'no_local_http_error', not any(
                n['status'] >= 400 and n['url'].startswith(base.DEFAULT_BASE + '/') for n in row['network']))
            if check:
                base.add_assert(row, 'rendered_state', check(row['state'], rec.latest[endpoint]))
        except Exception as exc:
            row['exception'] = str(exc)
        row['pageerrors'] = rec.errors_for(MODULE, name)
        row['requestfailed'] = rec.failures_for(MODULE, name)
        base.add_assert(row, 'no_page_error', not row['pageerrors'])
        row['passed'] = not row.get('exception') and all(a['passed'] for a in row['assertions'])
        writer.add_step(row)
        return row.get('state', {})

    def stat_ok(state, data):
        return (bool(re.fullmatch(r'\d+', state['period'])) and
                int(state['period']) == data['CurrentPeriodNo'] and len(state['tabs']) == 3 and
                len(state['totals']) == 3 and '预计盈亏' in state['headers'] and
                bool(state['close'] and state['draw'] and state['dragon']) and
                (state['empty'] if not data['Datas'] else state['rowCount'] > 0))

    state = step('stat-open', 'liability', STAT, lambda: menu('stat'), check=stat_ok)
    if state.get('inventory', {}).get('.fn-sell-detail'):
        step('stat-sell-detail', 'selldetail', SELL, lambda: control('.fn-sell-detail').click())
        step('stat-sell-detail-back', 'liability', STAT,
             lambda: frame().get_by_role('link', name='返回', exact=True).click(), check=stat_ok)
    step('stat-runner', 'liability', STAT,
         lambda: control('input[name=marketTypeIds][value="2021"]').check(),
         {'marketTypeIds': 2021}, lambda s, d: stat_ok(s, d) and any(
             c['name'] == 'marketTypeIds' and c['value'] == '2021' and c['checked'] for c in s['controls']))
    for index, market in enumerate(('2012,2013,2014', '2001,2002,2003', '2011')):
        tab = (index + 1) % 3
        step(f'stat-tab-{tab + 1}', 'liability', STAT,
             lambda: control('.subnav .item').nth(tab).click(), {'marketTypeIds': market},
             lambda s, d: stat_ok(s, d) and s['tabs'][tab]['active'])
    step('stat-handicap-b', 'liability', STAT,
         lambda: control('[name=handicapId]').select_option(index=1),
         {'refresh': 1}, lambda s, d: stat_ok(s, d) and
         next(c for c in s['controls'] if c['name'] == 'handicapId')['value'] == '2')
    step('stat-refresh', 'liability', STAT,
         lambda: control('.fn-refresh').click(), {'refresh': 1, 'handicapId': 2}, stat_ok)

    state = step('result-open', 'result', RESULT, lambda: menu('result'),
                 check=lambda s, d: bool(s['rows']) and result_matches(s, d))
    if state.get('rows'):
        period = state['rows'][0][0]
        current = control('#result [name=Date]').input_value()

        def draw_search(value):
            control('#result [name=PeriodNo]').fill(value)
            control('#result input[type=submit]').click()

        step('result-period-hit', 'result', RESULT, lambda: draw_search(period),
             {'Date': current, 'PeriodNo': period},
             lambda s, d: result_matches(s, d) and s['rowCount'] == 1)
        step('result-period-empty', 'result', RESULT, lambda: draw_search('99999999999'),
             {'Date': current, 'PeriodNo': '99999999999'},
             lambda s, d: result_matches(s, d) and s['empty'])

        def draw_history():
            select_date(frame(), '#result [name=Date]', HISTORICAL_DATE)
            draw_search('')

        step('result-date-history', 'result', RESULT, draw_history, {'Date': HISTORICAL_DATE},
             result_matches)

    def odds_rows(state, data):
        details = data.get('Details', [])
        if state['rowCount'] != len(details):
            return False
        if not details:
            return state['empty']
        keys = ('CreatedTimeString', 'PeriodNo', 'HandicapBelong', 'OperatorAccount',
                'BetNoName', 'HandicapName', 'BeforeValue', 'AfterValue', 'ChangeValue')
        return all(row == [str(item[k]) for k in keys] for row, item in zip(state['rows'], details))

    def log_date(endpoint, name):
        return step(name, 'oddslog', PERIODS,
                    lambda: select_date(frame(), '#oddslog #Date', HISTORICAL_DATE),
                    {'Date': HISTORICAL_DATE},
                    lambda s, d: HISTORICAL_PERIOD in map(str, d['Periods']) and
                    endpoint in rec.latest)

    def log_period(endpoint, name):
        return step(name, 'oddslog', endpoint,
                    lambda: control('#oddslog #PeriodId').select_option(HISTORICAL_PERIOD),
                    {'Date': HISTORICAL_DATE, 'Period': HISTORICAL_PERIOD}, odds_rows)

    step('oddslog-open', 'oddslog', ODDS, lambda: menu('oddslog'),
         check=lambda s, d: odds_rows(s, d) and len(s['headers']) == 9)
    log_date(ODDS, 'oddslog-calendar')
    log_period(ODDS, 'oddslog-company-history')
    step('oddslog-play-filter', 'oddslog', ODDS,
         lambda: control('#oddslog #MarketType').select_option('2001'),
         {'Date': HISTORICAL_DATE, 'Period': HISTORICAL_PERIOD, 'MarketType': 2001}, odds_rows)
    step('oddslog-system-settings', 'oddslog', SETTINGS,
         lambda: control('#RecordType').select_option('6'),
         check=lambda s, d: odds_rows(s, d) and
         any(c['name'] == 'SysSettingTypeId' for c in s['controls']))
    step('oddslog-subcompany-type', 'oddslog', SUB_ODDS,
         lambda: control('#RecordType').select_option('10'), check=odds_rows)
    log_date(SUB_ODDS, 'oddslog-subcompany-calendar')
    log_period(SUB_ODDS, 'oddslog-subcompany-history')
    for label, button, index in [('next', 'next', 2), ('previous', 'prev', 1)]:
        step(f'oddslog-{label}', 'oddslog', SUB_ODDS,
             lambda: control(f'#oddslog #pager .btn-{button}').click(), {'pageindex': index},
             lambda s, d: odds_rows(s, d) and d['PageIndex'] == index)
    def subcompany_search():
        control('#SubCompanyId').select_option('2439087')
        control('#oddslog input[type=submit]').click()

    step('oddslog-subcompany-filter', 'oddslog', SUB_ODDS, subcompany_search,
         {'SubCompanyId': 2439087}, odds_rows)


def main():
    writer = base.EvidenceWriter(MODULE)
    rec = Recorder()
    blocked = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
        page = browser.new_page(viewport=base.VIEWPORT)
        page.set_default_timeout(6000)
        rec.attach(page)
        login = base.login(page, base.DEFAULT_BASE, allow_fallback=False)
        login_ok = login['authentication_status'] == 'dologin-reached-shell' and rec.has_url('/Member/DoLogin')
        if login_ok:
            def guard(route):
                request = route.request
                endpoint = path(request.url)
                if urlsplit(request.url).netloc != urlsplit(base.DEFAULT_BASE).netloc:
                    return route.abort()
                action = endpoint.rsplit('/', 1)[-1]
                if (request.method not in ('GET', 'HEAD') or
                        action.startswith(('update', 'cancel', 'restore', 'reset', 'create',
                                           'delete', 'save', 'fastopen', 'fastclose', 'dobet'))):
                    blocked.append({'method': request.method, 'url': base.sanitize_url(request.url)})
                    return route.abort()
                return route.continue_()

            page.route('**/*', guard)
            capture(page, rec, writer)
        browser.close()
    total = len(writer.steps)
    passed = sum(step['passed'] for step in writer.steps)
    result = {'passed': login_ok and total == passed and not blocked and not rec.pageerrors,
              'partial': False, 'authentication': login['authentication_status'],
              'total': total, 'passedSteps': passed, 'write_events': len(blocked),
              'blocked_requests': blocked, 'pageerrors': rec.pageerrors}
    writer.write_result(result)
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
