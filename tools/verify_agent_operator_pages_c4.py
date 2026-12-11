#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""C4 operator/operator_group 七页面本地浏览器业务验证。

启隔离端口和隔离 DAXIN_STATE_FILE；只做本地写仿真，不访问真实站。
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path('/opt/workspaces/other-project')
import local_sim_harness  # noqa: F401
STATE_WORK = local_sim_harness.STATE_FILE
sys.path.insert(0, str(ROOT / 'shared'))
import sim
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding
from playwright.sync_api import sync_playwright
from verify_agent_context_routes import login

OUT = ROOT / 'capture-evidence' / 'local-verification' / 'agent-operator-pages-c4'
OUT.mkdir(parents=True, exist_ok=True)


def enc(text):
    with open(os.path.join(sim.BASE, 'local_rsa_private.pem'), 'rb') as f:
        key = serialization.load_pem_private_key(f.read(), password=None).public_key()
    return key.encrypt(text.encode('utf-8'), padding.PKCS1v15()).hex().upper()


def seed_business_data():
    group_body = {'Data': json.dumps({'GroupName': 'C4浏览组', 'Remark': 'browser', 'PrivilegeId': [51, 52]}, ensure_ascii=False)}
    r = sim.api_operator_group_save(group_body, True)
    if r.get('Status') != 1:
        raise RuntimeError('seed group failed: %r' % r)
    gid = int(sim._operator_group_rows()[-1]['GroupId'])
    account = 'c4pageop01'
    payload = {
        'GroupId': [str(gid)], 'GameId': ['2001'], 'FirstName': '页面', 'LastName': '验收',
        'Telephone': '123', 'Remark': 'c4', 'HideDigits': '0', 'Info': enc(account + ',pwd123'),
    }
    r = sim.api_operator_create({'Data': json.dumps(payload, ensure_ascii=False)})
    if r.get('Status') != 1:
        raise RuntimeError('seed operator failed: %r' % r)
    row = sim._operator_rows()[-1]
    mid = int(row['MemberId'])
    login = sim.api_agent_do_login({'_client_ip': ['10.4.0.4']}, {'Info': enc(account + ',pwd123')})
    if login.get('Status') != 1:
        raise RuntimeError('seed operator login failed: %r' % login)
    sim.api_agent_logout({'_local_memberid': [str(mid)]})
    return {'groupid': gid, 'memberid': mid, 'account': account, 'operatorname': '页面 验收'}


def main():
    root_url = local_sim_harness.base_url('agent')
    base = root_url + '/App/Index'
    port = int(root_url.rsplit(':', 1)[-1])
    res = {'port': port, 'state_file': STATE_WORK, 'pages': [], 'api_errors': [], 'page_errors': [], 'seed': None, 'passed': False}
    try:
        res['base'] = base
        res['seed'] = seed_business_data()
        api_seen = []
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
            page = browser.new_context(viewport={'width': 1500, 'height': 920}).new_page()
            page.set_default_timeout(8000)
            page.on('pageerror', lambda e: res['page_errors'].append(str(e)))

            def on_response(resp):
                if '/Operator/' in resp.url:
                    item = {'url': resp.url, 'status': resp.status}
                    try:
                        obj = resp.json()
                        item['json_status'] = obj.get('Status')
                        data = obj.get('Data') or {}
                        if isinstance(data, dict):
                            item['record_count'] = data.get('RecordCount')
                            if '/GetPrivilegeList' in resp.url:
                                item['checked'] = [x.get('PrivilegeId') for x in (data.get('Privileges') or []) if x.get('IsChecked')]
                    except Exception:
                        pass
                    api_seen.append(item)
                    if resp.status != 200 or item.get('json_status') not in (None, 1):
                        res['api_errors'].append(item)
            page.on('response', on_response)

            login(page, root_url)
            page.wait_for_url('**/App/Index*')

            def open_page(name, hashv, required, shot):
                before = len(api_seen)
                page.evaluate('h => G.util.setHash(h)', hashv)
                page.wait_for_timeout(2600)
                main = page.locator('#main')
                text = main.inner_text() if main.count() else ''
                path = str(OUT / shot)
                page.screenshot(path=path, full_page=True)
                apis = api_seen[before:]
                item = {
                    'name': name, 'hash': hashv, 'location_hash': page.evaluate('location.hash'),
                    'text_head': text[:500], 'required': required,
                    'missing_text': [x for x in required if x not in text],
                    'api': apis, 'screenshot': os.path.relpath(path, str(ROOT)),
                }
                item['passed'] = not item['missing_text'] and not any(x in res['api_errors'] for x in apis)
                res['pages'].append(item)
                return item

            seed = res['seed']
            open_page('operator.operator', '#!operator.operator', ['管理员', 'zzkk68888', seed['account']], 'operator-list.png')
            open_page('operator.add', '#!operator.add', ['新增管理员', 'C4浏览组'], 'operator-add.png')
            open_page('operator.edit', '#!operator.edit?memberid=%s' % seed['memberid'], ['修改管理员信息', '修改管理员密码', '修改管理员权限', seed['account'], 'C4浏览组'], 'operator-edit.png')
            open_page('operator.log', '#!operator.log?memberid=%s&account=%s&operatorname=%s' % (seed['memberid'], seed['account'], seed['operatorname']), ['登入记录', '10.4.0.4', '手动退出'], 'operator-log.png')
            open_page('operator_group.operator_group', '#!operator_group.operator_group', ['管理员组', 'C4浏览组', '修改', '删除'], 'operator-group-list.png')
            open_page('operator_group.add', '#!operator_group.add', ['新增管理员组', '账户管理', '管理员', '管理员组'], 'operator-group-add.png')
            open_page('operator_group.edit', '#!operator_group.edit?groupid=%s' % seed['groupid'], ['修改管理员组', '账户管理', '管理员', '管理员组'], 'operator-group-edit.png')
            browser.close()

        priv_edit = []
        for pg in res['pages']:
            if pg['name'] == 'operator_group.edit':
                for api in pg['api']:
                    if '/GetPrivilegeList' in api['url']:
                        priv_edit = api.get('checked') or []
        res['checks'] = {
            'all_pages': all(x['passed'] for x in res['pages']),
            'no_page_errors': not res['page_errors'],
            'no_api_errors': not res['api_errors'],
            'group_edit_privileges_checked': sorted(priv_edit) == [51, 52],
        }
        res['passed'] = all(res['checks'].values())
    except Exception as e:
        res['exception'] = str(e)
    fp = OUT / 'result.json'
    json.dump(res, open(fp, 'w'), ensure_ascii=False, indent=2)
    print(json.dumps({'passed': res['passed'], 'checks': res.get('checks'), 'pages': len(res['pages']),
                      'page_errors': res['page_errors'], 'api_errors': res['api_errors'],
                      'result': str(fp)}, ensure_ascii=False, indent=2))
    return 0 if res['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
