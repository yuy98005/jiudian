"""RIZ-1497: 管理端「管理员 / 管理员组」列绑定契约只读核对（隔离回环）。

真实站 2026-12-16 逐页梳理记录「管理员组的组列显示 1/2/0」。本驱动用真实管理端抓包
（`daxin-frontend/mock/data/Operator/GetOperatorList.json` 26 行、
`GetOperatorGroupList.json` 6 组，编号为 5 位大整数）作为隔离夹具，核对：

1. `/Operator/GetOperatorList` 行里是否存在 `GroupId` 字段（真实抓包没有）；
2. 管理员列表「管理员组」列渲染的是 `GroupName` 还是组编号；
3. 管理员组列表「编号 / 名称」两列分别绑定 `GroupId` / `GroupName`；
4. 本地默认种子与真实管理端数据量的差距（只记录，不改产品）。

只读：GET 之外仅放行登录 POST，任何业务写请求直接 abort。
"""

import json
import re
import secrets
import select
import socket
import subprocess
import sys
from datetime import date
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from traceback import extract_tb
from urllib.parse import parse_qs, urlsplit
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
OPERATOR_LIST = '/Operator/GetOperatorList'
GROUP_LIST = '/Operator/GetOperatorGroupList'
LOGIN = {'/Member/DoLogin', '/Member/GetLoginNonce'}
ACCOUNT = 'synthetic-admin-1497'
REAL_OPERATORS = ROOT / 'daxin-frontend' / 'mock' / 'data' / 'Operator' / 'GetOperatorList.json'
REAL_GROUPS = ROOT / 'daxin-frontend' / 'mock' / 'data' / 'Operator' / 'GetOperatorGroupList.json'
OPERATOR_TEMPLATE = ROOT / 'daxin-frontend' / 'webroot' / 'Htmls' / 'Operator' / 'list.html'
GROUP_TEMPLATE = ROOT / 'daxin-frontend' / 'webroot' / 'Htmls' / 'OperatorGroup' / 'list.html'

CHILD = r'''
import json
import os
import re
from urllib.parse import urlsplit
import server

sim = server.sim
seed = os.environ.get('RIZ1497_SEED', '')
if seed:
    data = json.load(open(seed, encoding='utf-8'))
    for row in data['operators']:
        if row['Account'] == os.environ.get('RIZ1497_LOGIN_ACCOUNT'):
            row['PasswordHash'] = sim._hash_local_password(os.environ['QA_PASSWORD'])
    state = sim.state_snapshot()
    state['operator_seed_version'] = sim._OPERATOR_SEED_VERSION
    state['operators'] = data['operators']
    state['operator_group_seed_version'] = sim._OPERATOR_GROUP_SEED_VERSION
    state['operator_groups'] = data['groups']
    sim._save_json(sim.STATE_FILE, state)


class Server(server.Handler):
    def route(self, method):
        path = re.sub(r'^/\(S\([^)]*\)\)', '', urlsplit(self.path).path).rstrip('/')
        api = path.removeprefix('/g') if path.startswith('/g/') else path
        login = ('/Member/DoLogin', '/Member/GetLoginNonce')
        if ((method == 'POST' and api not in login) or
            (method == 'GET' and server.is_api(path) and api not in login
             and not api.rsplit('/', 1)[-1].startswith('Get'))):
            self.send_error(405)
            return
        super().route(method)

    def send_error(self, code, message=None, explain=None):
        server.SimpleHTTPRequestHandler.send_error(self, code, message, explain)

with server.ThreadingHTTPServer(('127.0.0.1', 0), Server) as http:
    print(http.server_port, flush=True)
    http.serve_forever()
'''


def endpoint(url):
    return re.sub(r'^/\(S\([^)]*\)\)', '', urlsplit(url).path).rstrip('/')


def digest(value):
    return sha256(str(value).encode('utf-8')).hexdigest()[:12]


def account_digest(row):
    return {'account_sha256_12': digest(row.get('Account')), 'member_id': row.get('MemberId')}


def load_real_fixture():
    operators = json.loads(REAL_OPERATORS.read_text(encoding='utf-8'))['Data']['Data']
    groups = json.loads(REAL_GROUPS.read_text(encoding='utf-8'))['Data']['Data']
    return [dict(x) for x in operators], [dict(x) for x in groups]


def write_fixture(tmp):
    operators, groups = load_real_fixture()
    operators.append({
        'MemberId': 9101497, 'Account': ACCOUNT, 'IsCustomAccount': True,
        'OperatorName': 'Synthetic 1497', 'HideDigits': 0, 'IsDisabled': False,
        'IsLocked': False, 'IsOnline': False, 'IsBindingIp': False, 'IsBindingOtp': True,
        'GroupName': '1', 'UpdatedTime': '2026-12-16 18:30:00', 'LastLoginTime': '',
        'IsCanDelete': False, 'ViewCompany': None, 'PasswordHash': '',
    })
    fixture = Path(tmp) / 'fixture.json'
    fixture.write_text(json.dumps({'operators': operators, 'groups': groups}), encoding='utf-8')
    return fixture, operators, groups


def start_child(tmp, password, seed_path=None):
    state = Path(tmp) / 'state.json'
    bets = Path(tmp) / 'bets.json'
    state.write_text(json.dumps({'credit_reset_day': date.today().strftime('%Y%m%d')}))
    bets.write_text('[]')
    env = dict(DAXIN_STATE_FILE=str(state), DAXIN_BETS_FILE=str(bets), DAXIN_STATE_ISOLATED='1',
               DAXIN_DRAW_SOURCE='sim', PYTHONDONTWRITEBYTECODE='1',
               QA_PASSWORD=password, RIZ1497_LOGIN_ACCOUNT=ACCOUNT)
    if seed_path:
        env['RIZ1497_SEED'] = str(seed_path)
    child = subprocess.Popen([sys.executable, '-c', CHILD], cwd=ROOT / 'daxin-frontend', env=env,
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    assert select.select([child.stdout], [], [], 15)[0]
    return child, state, bets, f'http://127.0.0.1:{int(child.stdout.readline())}'


def read_api(base, path):
    with urlopen(base + path, timeout=10) as resp:
        return resp.status, json.loads(resp.read().decode('utf-8'))


def baseline(tmp, password, report):
    child, state, bets, base = start_child(tmp, password)
    try:
        status, body = read_api(base, OPERATOR_LIST + '?pageindex=1&pagesize=30&status=1')
        report['baseline']['operator_list'] = {
            'http': status, 'status': body['Status'], 'record_count': body['Data']['RecordCount'],
            'row_fields': sorted(body['Data']['Data'][0]) if body['Data']['Data'] else [],
            'rows': [account_digest(row) for row in body['Data']['Data']],
        }
        status, body = read_api(base, GROUP_LIST + '?pageindex=1&pagesize=30')
        report['baseline']['group_list'] = {
            'http': status, 'status': body['Status'], 'record_count': body['Data']['RecordCount'],
            'row_fields': sorted(body['Data']['Data'][0]) if body['Data']['Data'] else [],
            'group_ids': [row['GroupId'] for row in body['Data']['Data']],
            'group_names': [row['GroupName'] for row in body['Data']['Data']],
        }
    finally:
        child.terminate()
        child.wait(timeout=5)


def template_binding(report):
    report['assets'] = {}
    for name, path in (('operator_list', OPERATOR_TEMPLATE), ('operator_group_list', GROUP_TEMPLATE)):
        text = path.read_text(encoding='utf-8')
        block = text[text.index('{{each Data.Data as item i}}'):text.index('{{/each}}')]
        cells = []
        for raw in block.split('<td')[1:]:
            fields = re.findall(r'\{\{item\.(\w+)\}\}', raw.split('</td>')[0])
            cells.append(fields[0] if len(fields) == 1 else fields)
        report['assets'][name] = {
            'sha256': sha256(path.read_bytes()).hexdigest(),
            'relative_path': str(path.relative_to(ROOT)),
            'row_cells': cells,
        }
    operator_cells = report['assets']['operator_list']['row_cells']
    group_cells = report['assets']['operator_group_list']['row_cells']
    report['template_bindings'] = {
        'operator_group_column_is_group_name': operator_cells[3] == 'GroupName',
        'operator_row_has_no_group_id_field': 'GroupId' not in operator_cells,
        'group_list_id_column_is_group_id': group_cells[1] == 'GroupId',
        'group_list_name_column_is_group_name': group_cells[2] == 'GroupName',
    }


def run(page, base, password, report, state):
    report['phase'] = 'login'
    page.goto(base + '/Member/Login', wait_until='domcontentloaded')
    page.locator('[name=account]').fill(ACCOUNT)
    page.locator('[name=password]').fill(password)
    page.locator('#btn_submit').click()
    page.wait_for_url('**/App/Index**')
    agreement = page.locator('.fn-agree:visible')
    if agreement.count():
        agreement.first.click()
    report['native_login'] = True
    after_login = json.loads(state.read_text())

    def capture(name, action, path):
        report['phase'] = name
        with page.expect_response(lambda r: r.request.method == 'GET' and endpoint(r.url) == path) as pending:
            action()
        resp = pending.value
        params = parse_qs(urlsplit(resp.url).query, keep_blank_values=True)
        body = resp.json()
        record = {'step': name, 'endpoint': path, 'http': resp.status, 'status': body['Status'],
                  'query': {k: params[k][0] for k in ('pageindex', 'pagesize', 'status', 'keyword') if k in params}}
        report['reads'].append(record)
        assert resp.status == 200 and body['Status'] == 1
        return record, body['Data']

    report['phase'] = 'operator-list'
    rec, data = capture('admin-operator-list', lambda: page.locator('#nav a[href="#!operator"]').first.click(),
                        OPERATOR_LIST)
    module = page.locator('#main #operator')
    expect(module).to_be_visible()
    rows = data['Data']
    rec['row_fields'] = sorted(rows[0]) if rows else []
    rec['row_count'] = len(rows)
    rec['has_group_id_field'] = any('GroupId' in row for row in rows)
    rec['group_name_values'] = sorted({str(row.get('GroupName')) for row in rows})
    rendered = module.locator('#tbody tr td:nth-child(4)')
    expect(rendered).to_have_text([str(row.get('GroupName')) for row in rows])
    rec['ui_group_column'] = rendered.all_inner_texts()
    rec['page_member_level'] = data.get('MemberLevel')
    unbind = module.locator('#tbody .btn_reset_binding_otp')
    rec['otp_unbind_level_name'] = unbind.first.get_attribute('data-levelname') if unbind.count() else None

    report['phase'] = 'operator-detail'
    with page.expect_response(lambda r: r.request.method == 'GET'
                              and endpoint(r.url) == '/Operator/GetOperatorData') as pending:
        module.locator('#tbody a[href^="#!operator.edit"]').first.click()
    detail_resp = pending.value
    detail = detail_resp.json()['Data']
    edit = page.locator('#main #add_operator')
    expect(edit).to_be_visible()
    checked = edit.locator('input[name=group]:checked')
    report['detail'] = {
        'endpoint': '/Operator/GetOperatorData', 'http': detail_resp.status,
        'member_id_matches_clicked_row': detail.get('MemberId') == rows[0].get('MemberId'),
        'checked_count': checked.count(),
        'checked_group_id': checked.first.get_attribute('value') if checked.count() == 1 else None,
        'checked_group_label': checked.first.locator('xpath=..').inner_text().strip()
        if checked.count() == 1 else None,
        'groups': [{'GroupId': g['GroupId'], 'GroupName': g['GroupName'], 'IsChecked': g['IsChecked']}
                   for g in detail.get('Groups') or []],
    }
    page.locator('#nav a[href="#!operator"]').first.click()
    expect(page.locator('#main #operator')).to_be_visible()

    report['phase'] = 'operator-group-list'
    rec2, groups = capture('admin-operator-group-list',
                           lambda: page.locator('#nav a[href="#!operator_group"]').first.click(), GROUP_LIST)
    group_module = page.locator('#main #operator_group')
    expect(group_module).to_be_visible()
    group_rows = groups['Data']
    rec2['row_fields'] = sorted(group_rows[0]) if group_rows else []
    rec2['row_count'] = len(group_rows)
    expect(group_module.locator('#tbody tr td:nth-child(2)')).to_have_text(
        [str(row['GroupId']) for row in group_rows])
    expect(group_module.locator('#tbody tr td:nth-child(3)')).to_have_text(
        [str(row['GroupName']) for row in group_rows])
    rec2['ui_id_column'] = group_module.locator('#tbody tr td:nth-child(2)').all_inner_texts()
    rec2['ui_name_column'] = group_module.locator('#tbody tr td:nth-child(3)').all_inner_texts()

    group_ids = {str(row['GroupId']) for row in group_rows}
    expected_group = next(g for g in group_rows if g['GroupName'] == rows[0].get('GroupName'))
    report['conclusions'] = {
        'operator_list_has_no_group_id_field': not rec['has_group_id_field'],
        'operator_group_column_binds_group_name': rec['ui_group_column'] == [str(row.get('GroupName')) for row in rows],
        'operator_group_column_never_shows_group_id':
            not (set(rec['ui_group_column']) & group_ids),
        'group_list_id_column_is_group_id': rec2['ui_id_column'] == [str(row['GroupId']) for row in group_rows],
        'group_list_name_column_is_group_name': rec2['ui_name_column'] == [str(row['GroupName']) for row in group_rows],
        'group_ids_are_five_digit': all(re.fullmatch(r'\d{5}', x) for x in group_ids),
        'group_names_disjoint_from_group_ids': not (group_ids & {str(row['GroupName']) for row in group_rows}),
        'detail_checks_group_by_name': report['detail']['checked_group_id'] == str(expected_group['GroupId']),
        'detail_shows_group_name_label': report['detail']['checked_group_label'] == expected_group['GroupName'],
        'detail_single_group_checked': report['detail']['checked_count'] == 1,
    }
    return after_login, rows, group_rows


def main():
    assert {name for _, name in socket.if_nameindex()} == {'lo'}, 'must run on an isolated loopback namespace'
    report = {'reads': [], 'page_errors': 0, 'blocked_business': 0, 'blocked_external': 0,
              'baseline': {}, 'real_capture': {}}
    password = 'Qa' + secrets.token_hex(5)
    try:
        with TemporaryDirectory(prefix='riz1497-') as tmp:
            baseline(tmp, password, report)
            fixture, seeded_operators, seeded_groups = write_fixture(tmp)
            child, state, bets, base = start_child(tmp, password, fixture)
            try:
                before = json.loads(state.read_text())
                with sync_playwright() as p, p.chromium.launch(args=['--disable-background-networking']) as browser:
                    ctx = browser.new_context(service_workers='block')

                    def guard(route):
                        url = urlsplit(route.request.url)
                        path = endpoint(route.request.url).removeprefix('/g')
                        method = route.request.method
                        if url.scheme != 'http' or url.netloc != urlsplit(base).netloc:
                            report['blocked_external'] += 1
                            route.abort()
                        elif not (method in ('GET', 'HEAD') or method == 'POST' and path in LOGIN):
                            report['blocked_business'] += 1
                            route.abort()
                        else:
                            route.continue_()

                    ctx.route('**/*', guard)
                    page = ctx.new_page()
                    page.set_default_timeout(10000)
                    page.on('pageerror', lambda _: report.update(page_errors=report['page_errors'] + 1))
                    after_login, rows, group_rows = run(page, base, password, report, state)
                report['phase'] = 'verify-fixture'
                after = json.loads(state.read_text())
                login_fields = {'IsOnline', 'LastLoginTime'}
                business = lambda items: [{k: v for k, v in row.items()
                                           if row.get('Account') != ACCOUNT or k not in login_fields}
                                          for row in items]
                report['zero_write'] = {
                    'operators_unchanged_except_login_bootstrap':
                        business(before['operators']) == business(after['operators']),
                    'groups_unchanged': before['operator_groups'] == after['operator_groups'],
                    'operators_unchanged_after_login': after_login['operators'] == after['operators'],
                    'bets_unchanged': bets.read_text() == '[]',
                }
                assert all(report['zero_write'].values())
                report['real_capture'] = {
                    'operator_rows': len(seeded_operators),
                    'group_rows': len(seeded_groups),
                    'operator_capture_sha256': sha256(REAL_OPERATORS.read_bytes()).hexdigest(),
                    'group_capture_sha256': sha256(REAL_GROUPS.read_bytes()).hexdigest(),
                    'operator_accounts': [account_digest(row) for row in rows if row['Account'] != ACCOUNT],
                }
                assert all(report['conclusions'].values())
                real_level = json.loads(REAL_OPERATORS.read_text(encoding='utf-8'))['Data'].get('MemberLevel')
                level_names = dict(re.findall(r'(\d+):"([^"]+)"', re.search(
                    r'level_name:\{(.*?)\}', (ROOT / 'daxin-frontend' / 'webroot' / 'Scripts' / 'app.js')
                    .read_text(encoding='utf-8')).group(1)))
                observed_level = report['reads'][0]['page_member_level']
                report['divergences'] = {
                    'real_admin_member_level': real_level,
                    'local_member_level': observed_level,
                    'expected_otp_unbind_level_name': level_names.get(str(real_level)),
                    'observed_otp_unbind_level_name': report['reads'][0]['otp_unbind_level_name'],
                    'member_level_matches_real_admin': observed_level == real_level,
                    'visible_otp_unbind_label_matches_real':
                        report['reads'][0]['otp_unbind_level_name'] == level_names.get(str(real_level)),
                }
            finally:
                child.terminate()
                child.wait(timeout=5)
        template_binding(report)
        assert all(report['template_bindings'].values())
    except Exception as error:
        report['error'] = type(error).__name__
        report['failed_at'] = [f'{f.name}:{f.lineno}' for f in extract_tb(error.__traceback__)
                               if f.filename == __file__]
    report['passed'] = not (report.get('error') or report['page_errors'] or report['blocked_business'])
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return not report['passed']


if __name__ == '__main__':
    sys.exit(main())
