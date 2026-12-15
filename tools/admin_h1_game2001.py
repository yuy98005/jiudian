"""Read-only 2001 browser flows and non-identifying evidence projection."""

from collections import Counter
from datetime import date
import json
import re
from urllib.parse import parse_qs, unquote, urlsplit

from playwright.sync_api import expect

STAT = '/stat/getbetdata'
DETAIL = '/stat/selldetailinitial'
COMPANY = '/systemlog/getoddschangedata'
AGENT = '/systemlog/getsubcompanyadjustoddsdata'
READS = {STAT: 'stat', DETAIL: 'deposit_detail', COMPANY: 'company_log', AGENT: 'agent_log'}
STAT_READS = {STAT, DETAIL, '/htmls/stat/stat.html', '/htmls/stat/detail.html',
              '/htmls/stat/periodinfo.html'}
LOG_READS = {
    COMPANY, AGENT, '/htmls/oddslog/oddslog.html', '/systemlog/getdataperiods',
    '/systemlog/getplaytypes', '/systemlog/getsystemsettingtypes', '/systemlog/getallowadjustoddssubcompany',
}
BOOTSTRAP = {'/g/app/index', '/g/app/status', '/company/redirecttogame'}
ASSET = re.compile(r'^/(?:g/)?(?:scripts|styles|images|css|fonts|content)/[a-z0-9_./@-]+'
                   r'\.(?:js|css|woff2?|ttf|png|gif|jpe?g|ico|svg)$', re.I)


def raw_path(url):
    return re.sub(r'^/\(s\([a-z0-9_-]+\)\)(?=/)', '',
                  unquote(urlsplit(url).path).lower()).rstrip('/')


def path(url):
    raw = raw_path(url)
    return raw[2:] if raw.startswith('/g/') else raw


def params(url):
    values = {}
    for key, vals in parse_qs(urlsplit(url).query, keep_blank_values=True).items():
        values.setdefault(key.lower(), []).extend(vals)
    return {k: v[0] for k, v in values.items() if len(v) == 1}


def allowed_read(url, state, mode, resource_type):
    raw = raw_path(url)
    if '..' in raw.split('/') or '\\' in raw:
        return False
    if state in ('login', 'agreement', 'shell'):
        return resource_type == 'document'
    if raw in BOOTSTRAP:
        values = parse_qs(urlsplit(url).query.lower(), keep_blank_values=True)
        return resource_type == 'document' and values.get('gameid', ['2001']) == ['2001']
    if ASSET.fullmatch(raw):
        return resource_type in ('script', 'stylesheet', 'font', 'image')
    return resource_type in ('xhr', 'fetch') and path(url) in (
        (STAT_READS if mode == 'deposit-detail' else LOG_READS) | SHELL_READS
    )


SHELL_READS = {
    '/htmls/lastnews.html', '/notice/getlatestnotices', '/notice/getupdatedata',
    '/games/getoddschanged', '/games/getholdmoney', '/app/getstatus',
}


def positive_number(value):
    if not re.fullmatch(r'[1-9][0-9]{0,14}', value):
        raise ValueError('expected a positive numeric selector')
    return value


def valid_date(value):
    try:
        return date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def read(page, endpoint, action, result, name, required=None):
    result['phase'] = name
    with page.expect_response(lambda r: r.request.method == 'GET' and path(r.url) == endpoint
                              and all(params(r.url).get(k) == v for k, v in (required or {}).items())) as pending:
        action()
    response = pending.value
    payload = response.json()
    status = payload.get('Status')
    row = {'step': name, 'endpoint': READS[endpoint], 'http': response.status,
           'status_ok': type(status) is int and status == 1}
    result['rows'].append(row)
    data = payload.get('Data')
    if not (response.ok and row['status_ok'] and isinstance(data, dict)):
        raise ValueError('read failed')
    return data, row


def frame_for(page):
    frame = page.frame_locator('iframe[name="ifr_main"]')
    expect(frame.locator('body')).to_be_attached()
    if frame.locator('body').evaluate('() => Number(window.Global?.GameId)') != 2001:
        raise ValueError('unexpected game')
    return frame


def deposit(page, result):
    initial, _ = read(page, STAT, page.locator('#nav a[name="stat"]').click, result, 'open-stat')
    frame = frame_for(page)
    stats = frame.locator('#liability')
    expect(stats).to_be_visible()
    control = stats.locator('.fn-sell-detail:visible')
    result['entry_visible'] = control.count() > 0
    if not result['entry_visible']:
        return 'detail_not_visible'
    detail, row = read(page, DETAIL, control.click, result, 'open-detail')
    detail_view = frame.locator('#selldetail')
    expect(detail_view).to_be_visible()
    period = str(initial['CurrentPeriodNo'])
    expect(detail_view.locator('select#PeriodId')).to_have_value(period)
    row['period_matches'] = str(detail['PeriodNo']) == period
    row['data_rows'] = len(detail['Datas'])
    expect(detail_view.locator('#tbody tr:has(td:nth-child(2))')).to_have_count(row['data_rows'])
    returned, _ = read(page, STAT, detail_view.locator('a[onclick="history.back()"]').click, result, 'return-stat')
    expect(detail_view).to_have_count(0)
    expect(stats).to_be_visible()
    expect(control).to_be_visible()
    result['returned_to_same_period'] = str(returned['CurrentPeriodNo']) == period
    return 'complete' if row['period_matches'] and result['returned_to_same_period'] else 'capture_incomplete'


def choose_date(frame, field, sample_date):
    current = date.fromisoformat(field.input_value())
    wanted = date.fromisoformat(sample_date)
    months = (wanted.year - current.year) * 12 + wanted.month - current.month
    if abs(months) > 1:
        raise ValueError('sample outside the two visible months')
    field.click()
    calendar = frame.locator('.date_selector:visible')
    if months:
        calendar.locator('.month_nav .next' if months > 0 else '.month_nav .prev').click()
    calendar.locator(f'td.selectable_day[date="{sample_date}"]').click()


def operation_log(page, cohort, result):
    day, period, market, agent = cohort
    read(page, COMPANY, page.locator('#nav a[name="oddslog"]').click, result, 'open-log')
    frame = frame_for(page)
    log = frame.locator('#oddslog')
    expect(log).to_be_visible()
    category = log.locator('#RecordType')
    expect(category).to_have_value('1')
    field = log.locator('#Date')
    controls = {'date': day, 'period': period, 'markettype': market}

    def observe(endpoint, name, action, required):
        data, row = read(page, endpoint, action, result, name, required)
        details = data['Details']
        rows = log.locator('#LogContainer tbody tr:has(td:nth-child(2))')
        expect(rows).to_have_count(len(details))
        records = data['RecordCount']
        if type(records) is not int or records < len(details):
            raise ValueError('invalid record count')
        row.update(records=records, data_rows=len(details), matched_requested_filters=True)
        return records, details

    def bind(endpoint, label):
        if field.input_value() != day:
            read(page, endpoint, lambda: choose_date(frame, field, day), result,
                 label + '-date', {'date': day})
        read(page, endpoint, lambda: log.locator('#PeriodId').select_option(value=period),
             result, label + '-period', {'date': day, 'period': period})
        return observe(endpoint, label, lambda: log.locator('#MarketType').select_option(value=market), controls)

    agent_control = log.locator('#SubCompanyId')
    expect(agent_control).to_be_hidden()
    company_total, _ = bind(COMPANY, 'company-baseline')
    read(page, AGENT, lambda: category.select_option('10'), result, 'select-agent-category')
    expect(agent_control).to_be_visible()
    expect(agent_control).to_have_value(re.compile(r'^(?:0)?$'))
    all_total, all_rows = bind(AGENT, 'agent-baseline')
    agent_control.select_option(value=agent)
    filtered_total, filtered_rows = observe(
        AGENT, 'agent-filtered', log.locator('input[type="submit"]').click,
        {**controls, 'subcompanyid': agent},
    )
    expect(agent_control).to_have_value(agent)
    # Rows stay in memory. Only compare identities when the unfiltered page contains the entire cohort.
    identities = lambda rows: Counter(json.dumps(row, sort_keys=True) for row in rows)
    result['filtered_rows_match_baseline'] = (
        not (identities(filtered_rows) - identities(all_rows)) if all_total == len(all_rows) else None
    )
    result['filter_reduces_count'] = 0 < filtered_total < all_total
    if not (company_total and all_total and filtered_total and filtered_rows):
        return 'nonempty_sample_missing'
    if not result['filter_reduces_count'] or result['filtered_rows_match_baseline'] is False:
        return 'filter_not_demonstrated'
    return 'complete'


MODES = ('deposit-detail', 'operation-log')


def capture(page, mode, cohort, result):
    result['game'] = 2001
    return deposit(page, result) if mode == 'deposit-detail' else operation_log(page, cohort, result)
