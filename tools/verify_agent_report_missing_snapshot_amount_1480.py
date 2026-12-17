#!/usr/bin/env python3
"""RIZ-1480: missing share-snapshot amounts render as — instead of 0.

Isolated rig, same shape as verify_agent_report_missing_snapshot_1480.py:
private PostgreSQL, Go report API, disposable agent sim, loopback nginx.
The fixture is daxin-server/cmd/audit1480fixture. DOM cells are asserted
against the rendered report, not against the API's numeric zeros.
"""
import json
import math
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import ExitStack
from datetime import date, timedelta
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import urlopen

from playwright.sync_api import sync_playwright

from verify_agent_u05_control_profit_settings_2001 import GROUP2, ROOT, login

EVIDENCE = ROOT / 'capture-evidence/local-verification/coordinator/RIZ-1480/missing-snapshot-amount'
MARKER = '缺分账快照'
PLACEHOLDER = '—'
PARENT_PLACEHOLDER = '-'
GO_PORT, REDIS_PORT, SIM_PORT, PROXY_PORT, PG_PORT = 19771, 19772, 19773, 19774, 55441
AGENT_ID, MEMBER_ID, AGENT2_ID = 4330041, 4330043, 4329962
AGENT_PURE, MEMBER_PURE = 9500010, 9500011
BET_NORMAL, BET_ZERO, BET_MISSING, BET_PURE = 920001, 920002, 920003, 920005


def js_round(value):
    return math.floor(value + 0.5)


def even_round(value, digits):
    value = 0.0 if not value else float(value)
    digits = digits or 0
    factor = 10 ** digits
    scaled = value * factor if digits else value
    scaled = float(format(scaled, '.10f'))
    whole = math.floor(scaled)
    fraction = scaled - whole
    if 0.5 - 1e-8 < fraction < 0.5 + 1e-8:
        rounded = whole if whole % 2 == 0 else whole + 1
    else:
        rounded = js_round(scaled)
    return rounded / factor if digits else rounded


def js_number_string(value):
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        return format(value, 'f').rstrip('0').rstrip('.')
    return str(value)


def thousands(value):
    text = js_number_string(value)
    sign = ''
    if text.startswith('-'):
        sign, text = '-', text[1:]
    whole, dot, frac = text.partition('.')
    while re.search(r'\d{4}', whole):
        whole = re.sub(r'(\d+)(\d{3})', r'\1,\2', whole)
    return sign + whole + (dot + frac if dot else '')


def fmt_money(value, digits=0):
    return thousands(even_round(value, digits))


def fmt_percent(value, digits):
    return js_number_string(even_round(float(value) * 100, digits)) + '%'


def _self_check_format():
    assert fmt_money(0, 2) == '0'
    assert fmt_money(-0.773, 2) == '-0.77'
    assert fmt_money(20, 0) == '20', fmt_money(20, 0)
    assert fmt_money(19.227, 0) == '19', fmt_money(19.227, 0)
    assert fmt_money(-7.9308, 0) == '-8', fmt_money(-7.9308, 0)
    assert fmt_percent(20 / 124, 2) == '16.13%', fmt_percent(20 / 124, 2)


_self_check_format()


def ready(url, process):
    for _ in range(100):
        if process.poll() is not None:
            raise RuntimeError('isolated process exited before readiness')
        try:
            with urlopen(url, timeout=1) as response:
                return response.read()
        except URLError:
            time.sleep(.1)
    raise RuntimeError('isolated process did not become ready')


def flat(text):
    return ' '.join((text or '').split())


def amount_shown(text, amount):
    """Stake cells keep the amount and may append the missing-snapshot marker."""
    if not text.startswith(amount):
        return False
    rest = text[len(amount):]
    return rest == '' or not rest[0].isdigit()


def headers_of(table):
    cells = table.locator('thead tr.bg1 td')
    return [flat(cells.nth(i).inner_text()) for i in range(cells.count())]


def column_index(table, predicate, cache):
    key = id(table)
    if key not in cache:
        cache[key] = headers_of(table)
    headers = cache[key]
    for index, text in enumerate(headers):
        if predicate(text):
            return index
    raise AssertionError('column not found in ' + json.dumps(headers, ensure_ascii=False))


def cell(row, index):
    return flat(row.locator('td').nth(index).text_content())


def row_by_parent(table, parent_id, child_type):
    matches = []
    anchors = table.locator('tbody a.fn-view-report')
    for i in range(anchors.count()):
        param = anchors.nth(i).get_attribute('param') or ''
        if '"parentid":%d,' % parent_id in param and '"childtype":%d,' % child_type in param:
            matches.append(anchors.nth(i))
    if len(matches) != 1:
        seen = []
        for i in range(anchors.count()):
            seen.append(anchors.nth(i).get_attribute('param'))
        raise AssertionError('links for %s/%s: %d %s' % (parent_id, child_type, len(matches), seen))
    return matches[0].locator('xpath=ancestor::tr[1]')


def row_labeled(table, label):
    rows = table.locator('tbody tr')
    found = []
    for i in range(rows.count()):
        row = rows.nth(i)
        texts = [flat(row.locator('td').nth(j).inner_text()) for j in range(row.locator('td').count())]
        if label in texts:
            found.append(row)
    if len(found) != 1:
        raise AssertionError('%s rows: %d' % (label, len(found)))
    return found[0]


def bet_row(table, bet_id):
    rows = table.locator('tbody tr')
    found = []
    token = str(bet_id)
    for i in range(rows.count()):
        row = rows.nth(i)
        texts = [flat(row.locator('td').nth(j).inner_text()) for j in range(min(row.locator('td').count(), 4))]
        if token in texts:
            found.append(row)
    if len(found) != 1:
        raise AssertionError('bet %s rows: %d' % (bet_id, len(found)))
    return found[0]


def run(work, out, source, result):
    pg = Path(subprocess.check_output(['pg_config', '--bindir'], text=True).strip())
    db = work / 'pg'
    db.mkdir(mode=0o700)
    work.chmod(0o711)
    owner = 'postgres' if os.getuid() == 0 else subprocess.check_output(['id', '-un'], text=True).strip()
    as_owner = ['runuser', '-u', owner, '--'] if os.getuid() == 0 else []
    if as_owner:
        shutil.chown(db, user=owner)
    env = {'PATH': os.environ['PATH'], 'HOME': str(Path.home()), 'NO_PROXY': '*'}

    def pg_run(tool, *args, **kwargs):
        kwargs.setdefault('cwd', '/')
        return subprocess.run([*as_owner, str(pg / tool), *args], env=env, check=True, **kwargs)

    def sql(*args, **kwargs):
        pg_run('psql', '-X', '-q', '-v', 'ON_ERROR_STOP=1', '-h', str(db), '-p', str(PG_PORT),
               '-d', 'postgres', *args, **kwargs)

    def start(args, **variables):
        log = resources.enter_context((work / f'{Path(args[0]).name}-{len(variables)}.log').open('wb'))
        process = subprocess.Popen(args, env={**env, **variables}, cwd=ROOT, stdout=log, stderr=log)

        def stop():
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()

        resources.callback(stop)
        return process

    checks = result['checks']

    def check(name, ok, **kw):
        checks.append({'name': name, 'passed': bool(ok), **kw})
        if not ok:
            result.setdefault('failures', []).append(name)
        return ok

    state, bets = work / 'state.json', work / 'bets.json'
    state.write_bytes(source['state.json'])
    state.chmod(0o600)
    bets.write_text('[]')
    day = result['day']
    bridge = secrets.token_hex(32)
    with ExitStack() as resources:
        pg_run('initdb', '-D', str(db / 'data'), '-A', 'trust', '--no-locale', '-E', 'UTF8',
               stdout=subprocess.DEVNULL)
        pg_run('pg_ctl', '-D', str(db / 'data'), '-l', str(db / 'server.log'), '-w', 'start',
               '-o', f"-c listen_addresses='' -c unix_socket_directories='{db}' -p {PG_PORT}",
               stdout=subprocess.DEVNULL)
        resources.callback(pg_run, 'pg_ctl', '-D', str(db / 'data'), '-m', 'fast', 'stop',
                           stdout=subprocess.DEVNULL)
        sql('-c', 'CREATE ROLE daxin LOGIN')
        for migration in sorted((ROOT / 'daxin-server/migrations').glob('*.sql')):
            sql(input=migration.read_bytes())
        catalog = work / 'catalog.sql'
        subprocess.run([sys.executable, str(ROOT / 'tools/import_catalog.py'), '--sql-only', str(catalog)],
                       check=True, cwd=ROOT, env=env)
        sql(input=catalog.read_bytes())
        fixture = subprocess.run(
            ['/usr/local/go/bin/go', 'run', './cmd/audit1480fixture', '-day', day],
            check=True, cwd=ROOT / 'daxin-server', capture_output=True, text=True,
            env={**env, 'GOPROXY': 'off', 'GOSUMDB': 'off', 'GOTOOLCHAIN': 'local'})
        if fixture.returncode != 0:
            raise RuntimeError(fixture.stderr)
        (work / 'fixture.sql').write_text(fixture.stdout)
        sql(input=fixture.stdout.encode('utf-8'))
        binary = work / 'daxin-go'
        subprocess.run(['/usr/local/go/bin/go', 'build', '-o', str(binary), './cmd/server'],
                       check=True, cwd=ROOT / 'daxin-server',
                       env={**env, 'GOPROXY': 'off', 'GOSUMDB': 'off', 'GOTOOLCHAIN': 'local'})
        start(['redis-server', '--bind', '127.0.0.1', '--port', str(REDIS_PORT),
               '--save', '', '--appendonly', 'no', '--dir', str(work)])
        go = start([str(binary)], DAXIN_ENV='dev', DAXIN_DRAW_SOURCE='local',
                   DAXIN_PORT=str(GO_PORT), DAXIN_REDIS_ADDR=f'127.0.0.1:{REDIS_PORT}',
                   DAXIN_DATABASE_URL=f'host={db} port={PG_PORT} user={owner} dbname=postgres sslmode=disable',
                   DAXIN_SESSION_BRIDGE_SECRET=bridge, DAXIN_BRIDGE_STATE_FILE=str(state))
        result['go_ready'] = json.loads(ready(f'http://127.0.0.1:{GO_PORT}/readyz', go))
        assert result['go_ready']['postgres'] and result['go_ready']['redis']
        sim = start([sys.executable, str(ROOT / 'daxin-agent/server.py')], PORT=str(SIM_PORT),
                    DAXIN_STATE_FILE=str(state), DAXIN_BETS_FILE=str(bets),
                    DAXIN_STATE_ISOLATION_DIR=str(work), DAXIN_ISOLATE_STATE='1',
                    DAXIN_GO_CONTROL_SYNC='0', DAXIN_GO_ODDS_SYNC='0', DAXIN_SESSION_BRIDGE_SECRET=bridge)
        ready(f'http://127.0.0.1:{SIM_PORT}/', sim)
        config = work / 'nginx.conf'
        config.write_text(r"""
pid nginx.pid;
error_log stderr;
daemon off;
events {}
http {
    access_log off;
    server {
        listen 127.0.0.1:%(proxy)d;
        proxy_set_header Host $http_host;
        location ~ ^/(?:\(S\([^)]+\)\)/)?Report/ {
            rewrite ^/\(S\([^)]+\)\)(/Report/.*)$ $1 break;
            add_header X-QA-Report-Source go always;
            proxy_pass http://127.0.0.1:%(go)d;
        }
        location / { proxy_pass http://127.0.0.1:%(sim)d; }
    }
}
""" % {'proxy': PROXY_PORT, 'go': GO_PORT, 'sim': SIM_PORT})
        base = f'http://127.0.0.1:{PROXY_PORT}'
        proxy = start(['nginx', '-p', f'{work}/', '-c', str(config)])
        ready(base + '/', proxy)
        header_cache = {}

        def response_after(page, path, action):
            def matches(response):
                return response.request.method == 'GET' and urlsplit(response.url).path.endswith(path)
            with page.expect_response(matches, timeout=20000) as wait:
                action()
            return wait.value

        def click(step, endpoint, action):
            response = response_after(page, '/Report/' + endpoint, action)
            body = response.json()
            result['report_http'].append({
                'path': endpoint, 'status': response.status,
                'source': response.headers.get('x-qa-report-source'), 'step': step})
            assert body['Status'] == 1, step
            result[step] = {'rows': [
                {'ChildId': row.get('ChildId'), 'BetId': row.get('BetId'),
                 'ChildType': row.get('ChildType'), 'BetCount': row.get('BetCount'),
                 'BetMoney': row.get('BetMoney'),
                 'MissingShareSnapshotCount': row.get('MissingShareSnapshotCount'),
                 'ParentHoldMoney': row.get('ParentHoldMoney'),
                 'YourResultResultMoney': row.get('YourResultResultMoney'),
                 'YourResultWaterMoney': row.get('YourResultWaterMoney')}
                for row in body['Data'].get('DataList', [])]}
            return body['Data']

        def money_column(table):
            return column_index(table, lambda text: text.endswith('占成') and '上缴' not in text and not text.endswith('%'), header_cache)

        def rate_column(table):
            return column_index(table, lambda text: text.endswith('占成%'), header_cache)

        def stake_column(table):
            return column_index(table, lambda text: text == '下注金额', header_cache)

        def member_profit_column(table):
            return column_index(table, lambda text: text == '会员盈亏', header_cache)

        def result_column(table):
            return column_index(table, lambda text: text == '您的结果', header_cache)

        def assert_placeholder_share(name, row, table):
            hold = cell(row, money_column(table))
            rate = cell(row, rate_column(table))
            stake = cell(row, stake_column(table))
            profit = cell(row, member_profit_column(table))
            amounts = row.locator('.missing-share-amount')
            texts = [flat(amounts.nth(i).text_content()) for i in range(amounts.count())]
            return check(name, hold == PLACEHOLDER and rate == PLACEHOLDER and texts
                         and all(item == PLACEHOLDER for item in texts)
                         and '0' not in hold and '0' not in rate
                         and stake not in ('', PLACEHOLDER) and any(ch.isdigit() for ch in stake)
                         and profit != PLACEHOLDER and any(ch.isdigit() for ch in profit),
                         hold=hold, rate=rate, stake=stake, profit=profit, placeholders=len(texts))

        def assert_known_share(name, row, table, api_row, incomplete):
            hold = cell(row, money_column(table))
            want = fmt_money(api_row.get('ParentHoldMoney') or 0, 0)
            marked = MARKER in (row.inner_text() or '')
            placeholders = row.locator('.missing-share-amount').count()
            return check(name, hold == want and marked == incomplete and placeholders == 0
                         and hold != PLACEHOLDER,
                         hold=hold, want=want, marked=marked, placeholders=placeholders)

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(args=['--no-sandbox'])
            page = browser.new_page(viewport={'width': 1560, 'height': 950})
            page.set_default_timeout(20000)
            page.route('**/*', lambda route: route.continue_() if route.request.url.startswith(base + '/') else route.abort())
            result['page'] = page
            try:
                login(page, base, 'zzkk688888')
            except Exception:
                page.screenshot(path=str(out / 'login-failure.png'))
                (out / 'login-failure.html').write_text(page.content())
                (out / 'login-failure-url.txt').write_text(page.url)
                raise
            check('bridge_cookie', any(c['name'] == 'daxin_go_session' for c in page.context.cookies()))

            gid = 2001
            game = page.locator(f'#lottery_list .item[gameid="{gid}"]')
            if not game.evaluate("el => el.classList.contains('active')"):
                game.click()
            page.wait_for_function("""gid => Number(document.querySelector(
                '#ifr_main')?.contentWindow?.Global?.GameId) === gid""", arg=gid)
            page.locator('#nav a[href="#!report"]').click()
            report = page.locator('#report')
            report.locator(f'#game_lottery_type{gid}').wait_for()
            for box in report.locator(f'.checkbox_game:checked:not([value="{gid}"])').all()[::-1]:
                box.uncheck()
            report.locator(f'#game_lottery_type{gid}').check()
            report.locator('input[name=startDate]').fill(day)
            report.locator('input[name=endDate]').fill(day)
            report.locator('input[name=endDate]').press('Tab')

            root = click('summary_root', 'GetReportSummary', report.locator('input[type=submit]').click)
            table = page.locator('#report table.t-1')
            by_id = {row.get('ChildId'): row for row in root['DataList']}
            pure_api = by_id[AGENT_PURE]
            mixed_api = by_id[AGENT_ID]
            other_api = by_id[AGENT2_ID]
            check('api_pure_row_wholly_missing',
                  pure_api.get('MissingShareSnapshotCount') == pure_api.get('BetCount') == 1
                  and pure_api.get('BetMoney') == 8 and pure_api.get('ParentHoldMoney') == 0)
            check('api_mixed_row_partial',
                  mixed_api.get('MissingShareSnapshotCount') == 1 and mixed_api.get('BetCount') == 3
                  and mixed_api.get('ParentHoldMoney') == 20)
            check('api_zero_line_unmarked',
                  'MissingShareSnapshotCount' not in other_api and other_api.get('ParentHoldMoney') == 10)
            check('api_root_footer_mixed',
                  root['DataList'][-1].get('MissingShareSnapshotCount') == 2
                  and root['DataList'][-1].get('BetCount') == 5
                  and root['DataList'][-1].get('ParentHoldMoney') == 30
                  and isinstance(root['DataList'][-1].get('ParentHoldMoney'), (int, float)))

            pure_row = row_by_parent(table, AGENT_PURE, 1)
            mixed_row = row_by_parent(table, AGENT_ID, 1)
            other_row = row_by_parent(table, AGENT2_ID, 1)
            assert_placeholder_share('dom_pure_line_placeholder', pure_row, table)
            assert_known_share('dom_mixed_line_known_amount', mixed_row, table, mixed_api, True)
            assert_known_share('dom_normal_line_amount', other_row, table, other_api, False)
            for label, api_row in (('小计', root['DataList'][-2]), ('总计', root['DataList'][-1])):
                assert_known_share('dom_root_' + label + '_known_incomplete',
                                   row_labeled(table, label), table, api_row, True)
            page.screenshot(path=str(out / 'summary-root.png'))

            pure_line = click('summary_pure_line', 'GetReportSummary',
                              row_by_parent(table, AGENT_PURE, 1).locator('a.fn-view-report').click)
            pure_table = page.locator('#report table.t-1')
            pure_data = [row for row in pure_line['DataList'] if row.get('ChildId')]
            check('api_pure_line_group',
                  len(pure_data) == 1 and pure_data[0].get('BetCount') == 1
                  and pure_data[0].get('MissingShareSnapshotCount') == 1
                  and pure_line['DataList'][-1].get('BetCount') == 1
                  and pure_line['DataList'][-1].get('MissingShareSnapshotCount') == 1
                  and pure_line['DataList'][-1].get('ParentHoldMoney') == 0)
            assert_placeholder_share('dom_pure_group_row_placeholder', row_by_parent(pure_table, AGENT_PURE, 2), pure_table)
            for label in ('小计', '总计'):
                footer = row_labeled(pure_table, label)
                hold = cell(footer, money_column(pure_table))
                check('dom_pure_' + label + '_placeholder_not_zero',
                      hold == PLACEHOLDER and '0' not in hold and MARKER in footer.inner_text()
                      and footer.locator('.missing-share-amount').count() > 0,
                      hold=hold)
            page.screenshot(path=str(out / 'summary-pure.png'))

            members = click('summary_pure_members', 'GetReportSummary',
                            row_by_parent(pure_table, AGENT_PURE, 2).locator('a.fn-view-report').click)
            member_table = page.locator('#report table.t-1')
            member_api = next(row for row in members['DataList'] if row.get('ChildId') == MEMBER_PURE)
            check('api_pure_member_wholly_missing',
                  member_api.get('BetCount') == member_api.get('MissingShareSnapshotCount') == 1)
            assert_placeholder_share('dom_pure_member_placeholder', row_by_parent(member_table, MEMBER_PURE, 6), member_table)
            for label in ('小计', '总计'):
                hold = cell(row_labeled(member_table, label), money_column(member_table))
                check('dom_pure_member_' + label + '_placeholder', hold == PLACEHOLDER and '0' not in hold, hold=hold)

            daily = click('member_summary_pure', 'GetReportMemberSummary',
                          row_by_parent(member_table, MEMBER_PURE, 6).locator('a.fn-view-report').click)
            daily_table = page.locator('#report table.t-1')
            day_row = next(row for row in daily['DataList'] if row.get('ReportDay') not in ('小计', '总计'))
            check('api_pure_daily_keeps_member_amounts',
                  day_row.get('BetMoney') == 8 and day_row.get('MissingShareSnapshotCount') == 1
                  and day_row.get('MemberProfitMoney') not in (0, None))
            daily_stake = cell(daily_table.locator('tbody tr').first, stake_column(daily_table))
            check('dom_pure_daily_stake_not_placeholder',
                  daily_stake == fmt_money(day_row['BetMoney'], 0)
                  and PLACEHOLDER not in daily_table.inner_text().replace(MARKER, ''),
                  stake=daily_stake)

            detail = click('bet_detail_pure', 'GetReportBetDetail',
                           daily_table.locator('tbody a.fn-view-report').first.click)
            detail_table = page.locator('#report_detail table.t-1')
            by_bet = {row.get('BetId'): row for row in detail['DataList']}
            pure_bet = by_bet[BET_PURE]
            check('api_pure_detail_amount_stays_numeric_zero',
                  pure_bet.get('MissingShareSnapshotCount') == 1
                  and pure_bet.get('YourResultResultMoney') == 0
                  and pure_bet.get('YourResultWaterMoney') == 0
                  and isinstance(pure_bet.get('YourResultResultMoney'), (int, float))
                  and all(parent.get('Id') in (0, None) for parent in pure_bet.get('Parents') or []))
            pure_dom = bet_row(detail_table, BET_PURE)
            result_text = cell(pure_dom, result_column(detail_table))
            parent_texts = [flat(pure_dom.locator('td.hide_hold').nth(i).text_content())
                            for i in range(pure_dom.locator('td.hide_hold').count())]
            pure_stake = cell(pure_dom, stake_column(detail_table))
            check('dom_pure_detail_result_placeholder',
                  result_text == PLACEHOLDER + ' ' + PLACEHOLDER and '0' not in result_text
                  and amount_shown(pure_stake, '8') and MARKER in pure_stake,
                  result=result_text, stake=pure_stake)
            check('dom_pure_detail_parents_not_zero',
                  parent_texts and all(text == PARENT_PLACEHOLDER for text in parent_texts)
                  and '0' not in parent_texts,
                  parents=parent_texts)
            for label in ('小计', '总计'):
                footer_result = cell(row_labeled(detail_table, label), result_column(detail_table))
                check('dom_pure_detail_' + label + '_placeholder',
                      footer_result == PLACEHOLDER + ' ' + PLACEHOLDER and '0' not in footer_result
                      and MARKER in row_labeled(detail_table, label).inner_text(),
                      result=footer_result)
            page.screenshot(path=str(out / 'detail-pure.png'))

            page.locator('#nav a[href="#!report"]').click()
            report = page.locator('#report')
            report.locator(f'#game_lottery_type{gid}').wait_for()
            for box in report.locator(f'.checkbox_game:checked:not([value="{gid}"])').all()[::-1]:
                box.uncheck()
            report.locator(f'#game_lottery_type{gid}').check()
            report.locator('input[name=startDate]').fill(day)
            report.locator('input[name=endDate]').fill(day)
            report.locator('input[name=endDate]').press('Tab')
            click('summary_root_again', 'GetReportSummary', report.locator('input[type=submit]').click)
            table = page.locator('#report table.t-1')
            line = click('summary_mixed_line', 'GetReportSummary',
                         row_by_parent(table, AGENT_ID, 1).locator('a.fn-view-report').click)
            line_table = page.locator('#report table.t-1')
            line_row = next(row for row in line['DataList'] if row.get('ChildId'))
            check('api_mixed_line_footer',
                  line['DataList'][-1].get('MissingShareSnapshotCount') == 1
                  and line['DataList'][-1].get('BetCount') == 3
                  and line['DataList'][-1].get('ParentHoldMoney') == line_row.get('ParentHoldMoney') == 50
                  and isinstance(line['DataList'][-1].get('ParentHoldMoney'), (int, float)))
            assert_known_share('dom_mixed_group_known_incomplete',
                               row_by_parent(line_table, AGENT_ID, 2), line_table, line_row, True)
            for label in ('小计', '总计'):
                assert_known_share('dom_mixed_line_' + label + '_known_incomplete',
                                   row_labeled(line_table, label), line_table, line['DataList'][-1], True)

            members = click('summary_mixed_members', 'GetReportSummary',
                            row_by_parent(line_table, AGENT_ID, 2).locator('a.fn-view-report').click)
            member_table = page.locator('#report table.t-1')
            daily = click('member_summary_mixed', 'GetReportMemberSummary',
                          row_by_parent(member_table, MEMBER_ID, 6).locator('a.fn-view-report').click)
            daily_table = page.locator('#report table.t-1')
            detail = click('bet_detail_mixed', 'GetReportBetDetail',
                           daily_table.locator('tbody a.fn-view-report').first.click)
            detail_table = page.locator('#report_detail table.t-1')
            by_bet = {row.get('BetId'): row for row in detail['DataList']}
            missing_api = by_bet[BET_MISSING]
            zero_api = by_bet[BET_ZERO]
            normal_api = by_bet[BET_NORMAL]
            check('api_detail_distinguishes_missing_from_zero',
                  missing_api.get('MissingShareSnapshotCount') == 1
                  and missing_api.get('YourResultResultMoney') == 0
                  and isinstance(missing_api.get('YourResultResultMoney'), (int, float))
                  and 'MissingShareSnapshotCount' not in zero_api
                  and zero_api.get('YourResultResultMoney') == 0
                  and zero_api.get('BetMoney') == 0
                  and 'MissingShareSnapshotCount' not in normal_api
                  and normal_api.get('YourResultResultMoney') == 20
                  and normal_api.get('BetMoney') == 100)
            missing_dom = bet_row(detail_table, BET_MISSING)
            zero_dom = bet_row(detail_table, BET_ZERO)
            normal_dom = bet_row(detail_table, BET_NORMAL)
            missing_result = cell(missing_dom, result_column(detail_table))
            missing_stake = cell(missing_dom, stake_column(detail_table))
            zero_result = cell(zero_dom, result_column(detail_table))
            normal_result = cell(normal_dom, result_column(detail_table))
            want_zero = fmt_money(zero_api['YourResultResultMoney'], 2) + ' ' + fmt_money(zero_api['YourResultWaterMoney'], 2)
            want_normal = fmt_money(normal_api['YourResultResultMoney'], 2) + ' ' + fmt_money(normal_api['YourResultWaterMoney'], 2)
            check('dom_missing_detail_placeholder',
                  missing_result == PLACEHOLDER + ' ' + PLACEHOLDER
                  and '0' not in missing_result
                  and amount_shown(missing_stake, '24') and MARKER in missing_stake,
                  result=missing_result, stake=missing_stake)
            check('dom_zero_detail_shows_zero',
                  zero_result == want_zero == '0 0'
                  and PLACEHOLDER not in zero_result
                  and MARKER not in zero_dom.inner_text()
                  and cell(zero_dom, stake_column(detail_table)) == '0',
                  result=zero_result, want=want_zero)
            check('dom_normal_detail_shows_amount',
                  normal_result == want_normal == '20 -0.77'
                  and PLACEHOLDER not in normal_result
                  and MARKER not in normal_dom.inner_text(),
                  result=normal_result, want=want_normal)
            zero_parents = ' '.join(flat(zero_dom.locator('td.hide_hold').nth(i).text_content())
                                    for i in range(zero_dom.locator('td.hide_hold').count()))
            check('dom_zero_parents_keep_real_levels', '%' in zero_parents and PARENT_PLACEHOLDER in zero_parents)
            footer_api_result = fmt_money(detail['DataList'][-1]['YourResultResultMoney'], 2)
            footer_api_water = fmt_money(detail['DataList'][-1]['YourResultWaterMoney'], 2)
            want_footer = footer_api_result + ' ' + footer_api_water
            check('api_mixed_detail_footer_known_sum',
                  detail['DataList'][-1].get('MissingShareSnapshotCount') == 1
                  and detail['DataList'][-2].get('MissingShareSnapshotCount') == 1
                  and want_footer == '20 -0.77')
            for label in ('小计', '总计'):
                footer = row_labeled(detail_table, label)
                footer_result = cell(footer, result_column(detail_table))
                check('dom_mixed_detail_' + label + '_known_incomplete',
                      footer_result == want_footer
                      and footer_result != PLACEHOLDER
                      and '0 0' not in footer_result
                      and MARKER in footer.inner_text()
                      and footer.locator('.missing-share-amount').count() == 0,
                      result=footer_result, want=want_footer)
            page.screenshot(path=str(out / 'detail-mixed.png'))
            browser.close()
            result.pop('page', None)


def main():
    if {name for _, name in socket.if_nameindex()} != {'lo'}:
        raise SystemExit("Run with: unshare --net sh -c 'ip link set lo up && "
                         "python3 tools/verify_agent_report_missing_snapshot_amount_1480.py'")
    source = {name: (GROUP2 / name).read_bytes() for name in ('state.json', 'bets.json')}
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix='run-', dir=EVIDENCE))
    result = {'audit': 'RIZ-1480 missing snapshot amount placeholder',
              'day': (date.today() - timedelta(days=1)).isoformat(),
              'checks': [], 'report_http': [], 'failures': []}
    error = None
    try:
        with tempfile.TemporaryDirectory(prefix='daxin-riz1480-amount-') as directory:
            run(Path(directory), out, source, result)
    except Exception as exc:
        error = repr(exc)
        result['error'] = error
        page = result.get('page')
        if page is not None:
            try:
                page.screenshot(path=str(out / 'failure.png'))
                (out / 'failure.html').write_text(page.content())
            except Exception as shot_error:
                result['screenshot_error'] = repr(shot_error)
    finally:
        result.pop('page', None)
        result['group2_source_unchanged'] = all(
            (GROUP2 / name).read_bytes() == data for name, data in source.items())
        passed = sum(1 for item in result['checks'] if item['passed'])
        failed = sum(1 for item in result['checks'] if not item['passed'])
        skipped = sum(1 for item in result['checks'] if item.get('skipped'))
        result['passed_count'] = passed
        result['failed_count'] = failed
        result['skipped_count'] = skipped
        result['passed'] = (error is None and result['group2_source_unchanged'] and failed == 0
                            and passed > 0 and bool(result['report_http'])
                            and all(item['source'] == 'go' and item['status'] == 200
                                    for item in result['report_http']))
        path = out / 'result.json'
        path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n')
        print('passed=%d failed=%d skipped=%d' % (passed, failed, skipped))
        print(path)
        if error:
            print(error, file=sys.stderr)
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
