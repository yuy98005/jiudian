#!/usr/bin/env python3
"""RIZ-1552: native agent 分类账 against private Go/PostgreSQL.

The menu path is 报表 → 分类账. Settled and unsettled queries, one category
drill, history.back(), and a date with no bets must all hit
GET /Report/GetLedgerSummary on Go. A missing route is HTTP 404; an empty
business day is HTTP 200 with an empty DataList.
"""
import json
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
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from urllib.error import URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import urlopen

from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import expect, sync_playwright

from verify_agent_u05_control_profit_settings_2001 import GROUP2, ROOT, login

OUT = ROOT / 'capture-evidence/local-verification/backend/RIZ-1552/fix-agent-ledger-go-404-route-and-contract'
SHANGHAI = timezone(timedelta(hours=8))
GO_PORT, REDIS_PORT, SIM_PORT, NGINX_PORT = 19671, 19672, 19673, 19674
ROW_KEYS = (
    'CategoryName', 'MarketCategoryId', 'BetNo', 'ChildType', 'ChildId', 'GameId',
    'BetCount', 'BetMoney', 'MemberWaterMoney', 'MemberResultMoney', 'MemberProfitMoney',
    'ParentHoldMoney', 'ParentProfitMoney', 'TotalResult',
)


def business_day(now):
    shifted = now.astimezone(SHANGHAI) - timedelta(hours=4)
    return shifted.date()


def link_ignored_fixtures():
    """A linked worktree does not contain gitignored local RSA material."""
    common = Path(subprocess.check_output(['git', 'rev-parse', '--git-common-dir'], cwd=ROOT, text=True).strip())
    if not common.is_absolute():
        common = (ROOT / common).resolve()
    source = common.parent / 'shared'
    linked = []
    for name in ('local_rsa_private.pem', 'local_rsa_public.hex'):
        dest = ROOT / 'shared' / name
        if dest.exists():
            continue
        src = source / name
        if not src.is_file():
            raise RuntimeError('missing local RSA fixture ' + name)
        dest.symlink_to(src)
        linked.append(dest)
    return linked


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


def money(value):
    return Decimal(str(value))


def near(value, want):
    return money(value) == Decimal(want)


def query_of(response):
    return parse_qs(urlsplit(response.url).query)


def assert_query(qs, day, settle, market):
    assert qs.get('reportType') == ['1'], qs
    assert qs.get('settleStatus') == [str(settle)], qs
    assert (qs.get('gameIds') or [''])[0].split(',') == ['2001'], qs
    assert (qs.get('startDate') or qs.get('start')) == [day], qs
    assert (qs.get('endDate') or qs.get('end')) == [day], qs
    got = (qs.get('marketcategoryid') or qs.get('marketCategoryId') or ['0'])[0]
    assert got == str(market), qs


def slim(data):
    return {
        'CurrentLevel': data.get('CurrentLevel'),
        'ParentLevel': data.get('ParentLevel'),
        'ChildLevel': data.get('ChildLevel'),
        'RecordCount': data.get('RecordCount'),
        'ReportName': (data.get('PathInfo') or {}).get('ReportName'),
        'rows': [{key: row.get(key) for key in ROW_KEYS} for row in data.get('DataList') or []],
    }


def named_rows(data):
    return [row for row in data.get('DataList') or [] if row.get('CategoryName')]


def fixture_sql(day, root_id, agent_id, member_id, sibling_id):
    created = f'{day.isoformat()} 12:00:00+08'
    # A future period stays unsettled. The dev server settles due bets whose
    # period has already drawn, and that would fold the unsettled row into 已结.
    period = '20990101001'
    return f"""
SET client_encoding TO 'UTF8';
INSERT INTO accounts (member_id, account, member_level, parent_id)
VALUES ({root_id}, 'zzk688', 2, 0),
       ({agent_id}, 'dxqa02', 3, {root_id}),
       ({member_id}, 'hyqa02', 11, {agent_id}),
       ({sibling_id}, 'hyqa03', 11, {root_id});

INSERT INTO bet_item_setting_map
    (game_id, bet_no, bet_market_id, bet_market_name, item_name, setting_market_id)
VALUES
    (2001, 201101, 2011, '冠军', '冠军 1', 2011),
    (2001, 201201, 2012, '冠军大小', '冠军 大', 2012),
    (2001, 201301, 2013, '亚军', '亚军 1', 2013),
    (2300, 1300101, 13001, '三军', '三军 1', 13001)
ON CONFLICT (game_id, bet_no) DO UPDATE
SET bet_market_id = EXCLUDED.bet_market_id,
    bet_market_name = EXCLUDED.bet_market_name,
    item_name = EXCLUDED.item_name;

-- Synthetic rows for the isolated ledger. Never submitted through a betting endpoint.
INSERT INTO bets (id, member_id, game_id, period_no, bet_no, bet_no_name, market_type_id,
                  odds, bet_money, total_money, water_rate, settle_status, result_status,
                  result_money, water_money, profit_money, net_profit_money, created_at)
VALUES
    (1552001, {member_id}, 2001, '{period}', 201101, '冠军 1', 2011,
     1.9, 2, 2, 2, 1, '输', 0, 0.04, -2, -1.96, '{created}'),
    (1552002, {member_id}, 2001, '{period}', 201201, '冠军 大', 2012,
     1.9, 4, 4, 2, 1, '输', 0, 0.08, -4, -3.92, '{created}'),
    (1552003, {member_id}, 2001, '{period}', 201101, '冠军 1', 2011,
     1.9, 3, 3, 2, 0, '', 0, 0, 0, 0, '{created}'),
    (1552004, {sibling_id}, 2001, '{period}', 201301, '亚军 1', 2013,
     1.9, 10, 10, 2, 1, '输', 0, 0.2, -10, -9.8, '{created}'),
    (1552005, {member_id}, 2300, '{period}', 1300101, '三军 1', 13001,
     1.9, 7, 7, 2, 1, '输', 0, 0.14, -7, -6.86, '{created}');

INSERT INTO bet_shares (bet_id, level, member_id, hold_rate, upper_hold_sum, water_rate, odds)
VALUES
    (1552001, 3, {agent_id}, 50, 40, 3.865, 1.9),
    (1552001, 2, {root_id}, 40, 0, 3.865, 1.9),
    (1552002, 3, {agent_id}, 50, 40, 3.865, 1.9),
    (1552002, 2, {root_id}, 40, 0, 3.865, 1.9),
    (1552003, 3, {agent_id}, 50, 40, 3.865, 1.9),
    (1552003, 2, {root_id}, 40, 0, 3.865, 1.9),
    (1552004, 2, {root_id}, 50, 0, 3.865, 1.9),
    (1552005, 3, {agent_id}, 50, 40, 3.865, 1.9),
    (1552005, 2, {root_id}, 40, 0, 3.865, 1.9);

INSERT INTO bet_share_results (bet_id, level, profit, total_profit)
VALUES (1552001, 3, -0.98, -0.98), (1552002, 3, -1.96, -1.96);
""".encode()


def run(work, out, source, result):
    pg = Path(subprocess.check_output(['pg_config', '--bindir'], text=True).strip())
    db = work / 'pg'
    db.mkdir(mode=0o700)
    work.chmod(0o711)
    owner = 'postgres' if os.getuid() == 0 else subprocess.check_output(['id', '-un'], text=True).strip()
    if os.getuid() != 0:
        as_owner = []
    elif shutil.which('runuser'):
        as_owner = ['runuser', '-u', owner, '--']
    else:
        as_owner = ['sudo', '-n', '-E', '-u', owner, '--']
    env = {'PATH': os.environ['PATH'], 'HOME': str(Path.home()), 'NO_PROXY': '*',
           'PGCLIENTENCODING': 'UTF8', 'LANG': 'C.UTF-8'}
    if as_owner:
        shutil.chown(db, user=owner)

    def pg_run(tool, *args, **kwargs):
        kwargs.setdefault('cwd', '/tmp')
        return subprocess.run([*as_owner, str(pg / tool), *args], env=env, check=True, **kwargs)

    def sql(*args, **kwargs):
        pg_run('psql', '-X', '-q', '-v', 'ON_ERROR_STOP=1', '-h', str(db), '-p', '55432',
               '-d', 'postgres', *args, **kwargs)

    def start(args, **variables):
        log = resources.enter_context((work / f'{Path(args[0]).name}.log').open('wb'))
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

    accounts = {row['Account']: row for row in json.loads(source['state.json'])['agent_accounts']}
    root_id, agent_id, member_id, sibling_id = (
        int(accounts[name]['MemberId']) for name in ('zzk688', 'dxqa02', 'hyqa02', 'hyqa03'))
    day = business_day(datetime.now(SHANGHAI))
    empty_day = day - timedelta(days=3)
    result['day'] = day.isoformat()
    result['empty_day'] = empty_day.isoformat()
    bridge = secrets.token_hex(32)
    with ExitStack() as resources:
        for path in link_ignored_fixtures():
            resources.callback(path.unlink)
        try:
            pg_run('initdb', '-D', str(db / 'data'), '-A', 'trust', '--no-locale', '-E', 'UTF8',
                   stdout=subprocess.DEVNULL)
            pg_run('pg_ctl', '-D', str(db / 'data'), '-l', str(db / 'server.log'), '-w', 'start',
                   '-o', f"-c listen_addresses='' -c unix_socket_directories='{db}' -p 55432",
                   stdout=subprocess.DEVNULL)
            resources.callback(pg_run, 'pg_ctl', '-D', str(db / 'data'), '-m', 'fast', 'stop',
                               stdout=subprocess.DEVNULL)
            # Migrations assign later tables to the application role. A private
            # initdb does not have it; the shared database already does.
            sql(input=b"CREATE ROLE daxin LOGIN;\n")
            for migration in sorted((ROOT / 'daxin-server/migrations').glob('*.sql')):
                sql(input=migration.read_bytes())
            catalog = work / 'catalog.sql'
            subprocess.run([sys.executable, str(ROOT / 'tools/import_catalog.py'), '--sql-only', str(catalog)],
                           check=True, cwd=ROOT, env=env)
            sql(input=catalog.read_bytes())
            sql(input=fixture_sql(day, root_id, agent_id, member_id, sibling_id))
            state = work / 'state.json'
            state.write_bytes(source['state.json'])
            state.chmod(0o600)
            (work / 'bets.json').write_text('[]')
            binary = work / 'daxin-go'
            subprocess.run(['/usr/local/go/bin/go', 'build', '-o', str(binary), './cmd/server'],
                           check=True, cwd=ROOT / 'daxin-server',
                           env={**env, 'GOPROXY': 'off', 'GOSUMDB': 'off', 'GOTOOLCHAIN': 'local'})
            start(['redis-server', '--bind', '127.0.0.1', '--port', str(REDIS_PORT),
                   '--save', '', '--appendonly', 'no', '--dir', str(work)])
            go = start([str(binary)], DAXIN_ENV='dev', DAXIN_DRAW_SOURCE='local',
                       DAXIN_PORT=str(GO_PORT), DAXIN_REDIS_ADDR=f'127.0.0.1:{REDIS_PORT}',
                       DAXIN_DATABASE_URL=f'host={db} port=55432 user={owner} dbname=postgres sslmode=disable',
                       DAXIN_SESSION_BRIDGE_SECRET=bridge, DAXIN_BRIDGE_STATE_FILE=str(state))
            result['go_ready'] = json.loads(ready(f'http://127.0.0.1:{GO_PORT}/readyz', go))
            assert result['go_ready']['postgres'] and result['go_ready']['redis']
            sim = start([sys.executable, str(ROOT / 'daxin-agent/server.py')], PORT=str(SIM_PORT),
                        DAXIN_STATE_FILE=str(state), DAXIN_BETS_FILE=str(work / 'bets.json'),
                        DAXIN_STATE_ISOLATION_DIR=str(work), DAXIN_ISOLATE_STATE='1',
                        DAXIN_GO_CONTROL_SYNC='0', DAXIN_GO_ODDS_SYNC='0', DAXIN_SESSION_BRIDGE_SECRET=bridge)
            ready(f'http://127.0.0.1:{SIM_PORT}/', sim)
            config = work / 'nginx.conf'
            config.write_text(f"""
pid nginx.pid;
error_log stderr;
daemon off;
events {{}}
http {{
    access_log off;
    server {{
        listen 127.0.0.1:{NGINX_PORT};
        proxy_set_header Host $http_host;
        location ~ ^/(?:\\(S\\([^)]+\\)\\)/)?Report/ {{
            rewrite ^/\\(S\\([^)]+\\)\\)(/Report/.*)$ $1 break;
            add_header X-QA-Report-Source go always;
            proxy_pass http://127.0.0.1:{GO_PORT};
        }}
        location / {{ proxy_pass http://127.0.0.1:{SIM_PORT}; }}
    }}
}}
""")
            base = f'http://127.0.0.1:{NGINX_PORT}'
            proxy = start(['/usr/sbin/nginx', '-p', f'{work}/', '-c', str(config)])
            ready(base + '/', proxy)
            exercise(base, out, result)
        except Exception as exc:
            result['error'] = str(exc).split('\n', 1)[0]
            for log in work.glob('*.log'):
                if log.stat().st_size:
                    shutil.copy(log, out / log.name)
            raise


def ledger_response(page, action):
    def matches(response):
        return urlsplit(response.url).path.endswith('/Report/GetLedgerSummary') and response.request.method == 'GET'

    with page.expect_response(matches, timeout=20000) as waited:
        action()
    response = waited.value
    body = json.loads(response.text(), parse_float=Decimal)
    return response, body


def store(result, name, response, body):
    scenario = {
        'status': response.status,
        'source': response.headers.get('x-qa-report-source'),
        'query': query_of(response),
        'api_status': body.get('Status'),
        'data': slim(body.get('Data') or {}),
    }
    result['scenarios'][name] = scenario
    return scenario


def open_form(page, day, settle):
    page.locator('#nav a[href="#!report"]').click()
    report = page.locator('#report')
    game = report.locator('#game_lottery_type2001')
    expect(game).to_be_visible()
    for box in report.locator('.checkbox_game:checked:not([value="2001"])').all()[::-1]:
        box.uncheck()
    game.check()
    expect(report.locator('.checkbox_game:checked')).to_have_count(1)
    category = report.locator('input[name=reportType][value="1"]')
    expect(category).to_be_visible()
    category.check()
    report.locator(f'input[name=settleStatus][value="{settle}"]').check()
    report.locator('input[name=startDate]').fill(day)
    report.locator('input[name=endDate]').fill(day)
    report.locator('input[name=endDate]').press('Tab')
    period = report.locator('#periodNo')
    if period.locator('option[value="0"]').count():
        period.select_option('0')
    return report


def assert_ledger(response, body, day, settle, market):
    assert response.status == 200, response.status
    assert response.headers.get('x-qa-report-source') == 'go'
    assert body.get('Status') == 1, body.get('Message')
    data = body['Data']
    assert_query(query_of(response), day, settle, market)
    assert data.get('CurrentLevel') == 3, data.get('CurrentLevel')
    assert data.get('ChildLevel') == 11, data.get('ChildLevel')
    assert (data.get('PathInfo') or {}).get('ReportName') == '分类账'
    return data


def assert_category(row, name, market, count, stake, water, result_money, profit, hold, parent_profit, child_type, bet_no):
    assert row.get('CategoryName') == name, row
    assert row.get('MarketCategoryId') == market, row
    assert row.get('BetNo') == bet_no, row
    assert row.get('ChildType') == child_type, row
    assert row.get('ChildId') in (0, None), row
    assert row.get('GameId') == 2001, row
    assert row.get('ChildAccount') in (None, ''), row
    assert row.get('BetCount') == count, row
    assert near(row.get('BetMoney'), stake), row
    assert near(row.get('MemberWaterMoney'), water), row
    assert near(row.get('MemberResultMoney'), result_money), row
    assert near(row.get('MemberProfitMoney'), profit), row
    assert near(row.get('ParentHoldMoney'), hold), row
    assert near(row.get('ParentProfitMoney'), parent_profit), row


def exercise(base, out, result):
    result['scenarios'] = {}

    def record(response):
        path = re.sub(r'^/\(S\([^)]+\)\)', '', urlsplit(response.url).path)
        if path.startswith('/Report/'):
            result['report_http'].append({
                'path': path, 'status': response.status,
                'source': response.headers.get('x-qa-report-source'),
            })

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(args=['--no-sandbox'])
        page = browser.new_page(viewport={'width': 1560, 'height': 950})
        page.set_default_timeout(20000)
        page.route('**/*', lambda route: route.continue_() if route.request.url.startswith(base + '/') else route.abort())
        page.on('response', record)
        try:
            login(page, base, 'dxqa02', wait_for_game=False)
            result['bridge_cookie_present'] = any(cookie['name'] == 'daxin_go_session' for cookie in page.context.cookies())
            assert result['bridge_cookie_present']
            day = result['day']
            report = open_form(page, day, 1)
            response, body = ledger_response(page, report.locator('input[type=submit]').click)
            data = assert_ledger(response, body, day, 1, 0)
            store(result, 'settled', response, body)
            rows = {row['CategoryName']: row for row in named_rows(data)}
            assert set(rows) == {'冠军', '冠军大小'}, sorted(rows)
            assert data.get('RecordCount') == 2
            assert len(data.get('DataList') or []) == 4
            assert_category(rows['冠军'], '冠军', 2011, 1, '2', '0.04', '-2', '-1.96', '1', '-0.98', 10, 0)
            assert_category(rows['冠军大小'], '冠军大小', 2012, 1, '4', '0.08', '-4', '-3.92', '2', '-1.96', 10, 0)
            subtotal, total = data['DataList'][-2], data['DataList'][-1]
            assert subtotal.get('CategoryName') in (None, '') and total.get('CategoryName') in (None, '')
            assert subtotal.get('BetCount') == 2 and total.get('BetCount') == 2
            assert near(total.get('BetMoney'), '6') and near(total.get('MemberProfitMoney'), '-5.88')
            assert near(total.get('ParentHoldMoney'), '3')
            assert near(total.get('TotalResult'), '0')
            assert not near(subtotal.get('TotalResult'), '0')
            expect(page.locator('#report')).to_contain_text('冠军')
            expect(page.locator('#report')).to_contain_text('冠军大小')
            expect(page.locator('#report')).not_to_contain_text('暂无数据')
            expect(page.locator('#report')).not_to_contain_text('亚军')
            expect(page.locator('#report')).not_to_contain_text('三军')
            page.screenshot(path=str(out / 'settled.png'), full_page=True)

            link = page.locator('#report a.fn-view-ledger', has_text=re.compile(r'^\s*冠军\s*$'))
            expect(link).to_have_count(1)
            response, body = ledger_response(page, link.click)
            data = assert_ledger(response, body, day, 1, 2011)
            store(result, 'drill', response, body)
            drilled = named_rows(data)
            assert data.get('RecordCount') == 1 and len(drilled) == 1
            assert_category(drilled[0], '冠军 1', 2011, 1, '2', '0.04', '-2', '-1.96', '1', '-0.98', 12, 201101)
            expect(page.locator('#report')).to_contain_text('冠军 1')
            page.screenshot(path=str(out / 'drill.png'), full_page=True)

            response, body = ledger_response(page, page.locator('#report input[name=report][value="返回"]').click)
            data = assert_ledger(response, body, day, 1, 0)
            store(result, 'returned', response, body)
            assert {row['CategoryName'] for row in named_rows(data)} == {'冠军', '冠军大小'}
            expect(page.locator('#report')).to_contain_text('冠军大小')
            page.screenshot(path=str(out / 'returned.png'), full_page=True)

            report = open_form(page, day, 0)
            response, body = ledger_response(page, report.locator('input[type=submit]').click)
            data = assert_ledger(response, body, day, 0, 0)
            store(result, 'unsettled', response, body)
            rows = {row['CategoryName']: row for row in named_rows(data)}
            assert set(rows) == {'冠军'}, sorted(rows)
            assert data.get('RecordCount') == 1
            assert_category(rows['冠军'], '冠军', 2011, 1, '3', '0', '0', '0', '1.5', '0', 10, 0)
            expect(page.locator('#report')).not_to_contain_text('冠军大小')
            expect(page.locator('#report')).not_to_contain_text('亚军')
            page.screenshot(path=str(out / 'unsettled.png'), full_page=True)

            report = open_form(page, result['empty_day'], 1)
            response, body = ledger_response(page, report.locator('input[type=submit]').click)
            data = assert_ledger(response, body, result['empty_day'], 1, 0)
            store(result, 'empty', response, body)
            assert data.get('RecordCount') == 0
            assert data.get('DataList') == []
            expect(page.locator('#report')).to_contain_text('暂无数据')
            page.screenshot(path=str(out / 'empty.png'), full_page=True)
        except (AssertionError, PlaywrightTimeout) as exc:
            result['error'] = str(exc).split('\n', 1)[0]
            page.screenshot(path=str(out / 'blocked.png'), full_page=True)
            raise
        finally:
            browser.close()


def main():
    if {name for _, name in socket.if_nameindex()} != {'lo'}:
        raise SystemExit("Run with: unshare --net sh -c 'ip link set lo up && python3 tools/verify_riz1552_agent_ledger_go.py'")
    source = {name: (GROUP2 / name).read_bytes() for name in ('state.json', 'bets.json')}
    OUT.mkdir(parents=True, exist_ok=True)
    result = {
        'issue': 'RIZ-1552',
        'step': 'fix-agent-ledger-go-404-route-and-contract',
        'source': 'private Go + PostgreSQL + agent sim through loopback',
        'revision': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        'login_account': 'dxqa02',
        'scope': 'level-3 agent sees own-member plays and excludes the sibling member under the same level-1',
        'report_http': [],
    }
    try:
        with tempfile.TemporaryDirectory(prefix='daxin-riz1552-ledger-') as directory:
            run(Path(directory), OUT, source, result)
    except Exception as exc:
        result.setdefault('error', str(exc).split('\n', 1)[0])
    finally:
        result['group2_source_unchanged'] = all((GROUP2 / name).read_bytes() == data for name, data in source.items())
        http_ok = bool(result['report_http']) and all(
            row['source'] == 'go' and row['status'] == 200 for row in result['report_http'])
        result['passed'] = result['group2_source_unchanged'] and http_ok and 'error' not in result and set(result.get('scenarios') or {}) == {
            'settled', 'drill', 'returned', 'unsettled', 'empty'}
        path = OUT / 'result.json'
        path.write_text(json.dumps(result, indent=2, default=str) + '\n')
        print(path)
        if result.get('error'):
            print(result['error'])
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
