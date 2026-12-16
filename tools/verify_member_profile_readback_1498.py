#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""RIZ-1498 隔离验收：会员个人资讯回读代理端限额/退水，快选按会员隔离。

两名合成会员，各自独立 Chromium 上下文与合成会话；代理侧配置只经服务函数写入，
Go 写穿关闭。浏览器只放行本回环 GET 与会员本人保存快选的那一个 POST。
"""

import importlib.util
import json
import os
import sys
import tempfile
import time
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

root = Path.cwd()
sys.path.insert(0, str(root / 'tools'))
from verify_riz1367_pc_read_source import serve

out = Path(sys.argv[1]).resolve()
game = 2001
parent, first, second = 914980, 914981, 914982
account = lambda member: f'qa_profile_{member}'
fields = ('OneBetMin', 'OneBetMax', 'OneItemMax')
save_path = '/Member/UpdateMemberQuickSelect'
rates_a = (0.5, 1.25, 1.5, 0.5, 1.25, 1.5, 0.5, 1.25, 1.5)
rates_b = (0.6, 1.35, 1.6)

with tempfile.TemporaryDirectory(dir=root) as temp:
    state, bets = Path(temp) / 'state.json', Path(temp) / 'bets.json'
    for key in tuple(os.environ):
        if key.startswith('DAXIN_') or key.lower().endswith('_proxy'):
            del os.environ[key]
    state.write_text(json.dumps({
        'credit_reset_day': time.strftime('%Y%m%d'),
        'agent_accounts': [
            {'MemberId': parent, 'MemberLevel': 2, 'Account': account(parent)},
            *({'MemberId': mid, 'MemberLevel': 11, 'ParentId': parent,
               'Account': account(mid), 'CustomAccount': account(mid), 'Credit': 41,
               'MoneyType': 1, 'Handicaps': 'A,B,C', 'Balance': 41, 'ReturnWaterDone': True,
               'OtpDone': True, 'AgreementDone': True, 'CustomDone': True}
              for mid in (first, second)),
        ],
        'personal_info_quickselect_list': {'2001': [
            {'QuickSelectId': 98701, 'Name': 'QA configured choice A'},
            {'QuickSelectId': 98702, 'Name': 'QA configured choice B'},
        ]},
    }))
    bets.write_text('[]')
    os.environ.update(
        DAXIN_STATE_FILE=str(state), DAXIN_BETS_FILE=str(bets),
        DAXIN_ISOLATE_STATE='1', DAXIN_GO_CONFIG_SYNC='0',
        DAXIN_SESSION_BRIDGE_SECRET='synthetic-test-only',
    )
    spec = importlib.util.spec_from_file_location('profile_member', root / 'daxin-member/server.py')
    server = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(server)
    sim = server.sim
    assert sim.STATE_ISOLATED and Path(sim.STATE_FILE) == state and Path(sim.BETS_FILE) == bets

    class Member(server.Handler):
        def log_message(self, *_args):
            pass

        def send_error(self, code, message=None, explain=None):
            BaseHTTPRequestHandler.send_error(self, code, message, explain)

    result = {}
    denied_writes = []

    def write_agent_config(mid, market, limits, rates):
        settings = [{'MarketTypeId': market, 'OneBetMin': limits[0], 'OneBetMax': limits[1],
                     'OneItemMax': limits[2],
                     'WaterSetting': [{'HandicapId': i, 'WaterRate': rate}
                                      for i, rate in enumerate(rates, 1)]}]
        payload = {'MemberId': mid, 'GameId': game, 'LimitWaterSetting': settings}
        query = {'_local_memberid': parent, 'GameId': game, 'MemberId': mid}
        write = sim.api_agent_update_member_limit_water({'Data': json.dumps(payload)}, query)
        assert write['Status'] == 1, write
        return sim.api_agent_member_quick_limit_water(query)['Data']['LimitWaterSetting'][0]

    def open_profile(browser, origin, mid):
        context = browser.new_context(service_workers='block', viewport={'width': 1450, 'height': 930})

        def guard(route):
            req = route.request
            if req.url.startswith(origin + '/') and req.method == 'GET':
                return route.continue_()
            if req.method == 'POST' and urlsplit(req.url).path.endswith(save_path):
                return route.continue_()
            if req.method != 'GET':
                denied_writes.append(req.method)
            return route.abort()

        context.route('**/*', guard)
        cookie = server.entry_security.issue_member_session(mid, sim.session_create(mid, 'member'))
        context.add_cookies([{'name': 'daxin_agent_memberid', 'value': cookie, 'url': origin}])
        page = context.new_page()
        page.set_default_timeout(10000)
        page.goto(origin + '/App/Index', wait_until='domcontentloaded')
        frame = page.frame_locator('#ifr_main')
        expect(frame.locator('#PeriodId')).to_be_visible()
        return context, page, frame

    def read_profile(browser, origin, mid):
        context, page, frame = open_profile(browser, origin, mid)
        with context:
            with page.expect_response(lambda r: urlsplit(r.url).path.endswith('/App/GetPersonalInfo')) as pending:
                page.locator('#nav a[href="#!info"]').click()
            response = pending.value
            body = response.json()
            assert response.status == 200 and body['Status'] == 1
            data = body['Data']
            assert data['Account'] == account(mid) and data['GameType'] == 1
            info = frame.locator('#info')
            expect(info.get_by_text(account(mid), exact=True)).to_be_visible()
            expect(info.get_by_text('快选项目设置', exact=True)).to_be_visible()
            expect(info.get_by_text('单项最高', exact=True)).to_be_visible()
            rows = info.locator('tr.fn-change-value').evaluate_all(
                '(rows) => rows.map(r => Array.from(r.cells, c => c.innerText.trim()))')
            headers = info.locator('table:has(tr.fn-change-value) th').all_inner_texts()
            checks = info.locator('input[name=quickselect]').evaluate_all(
                '(boxes) => boxes.map(b => [b.value, b.parentElement.innerText.trim(), b.checked])')
            info.screenshot(path=str(out.with_name('pc-info-%s.png' % mid)), animations='disabled')
            assert checks == [[str(x['QuickSelectId']), x['Name'], x['IsSelected']]
                              for x in data['MemberQuickSelectList']]
            return {
                'account': data['Account'], 'limit_headers': headers,
                'limit_rows_dom': len(rows), 'limit_rows_api': len(data['LimitWaters']),
                'handicap_ids': data['HandicapIds'], 'handicap_names': data['HandicapNames'],
                'limit_waters': [
                    {'MarketTypeId': x['MarketTypeId'], 'limits': [x[k] for k in fields],
                     'water': [[w['HandicapId'], w['ReturnWaterRate']] for w in x['WaterSettingList']]}
                    for x in data['LimitWaters']],
                'rows': rows,
                'quickselect': checks,
            }

    def save_quickselect(browser, origin, mid, value):
        context, page, frame = open_profile(browser, origin, mid)
        with context:
            with page.expect_response(lambda r: urlsplit(r.url).path.endswith('/App/GetPersonalInfo')):
                page.locator('#nav a[href="#!info"]').click()
            box = frame.locator('input[name=quickselect][value="%s"]' % value)
            box.check()
            with page.expect_response(lambda r: urlsplit(r.url).path.endswith(save_path)) as pending:
                frame.locator('#btn_submit').click()
            saved = pending.value
            assert saved.status == 200 and saved.json() == {'Status': 1, 'Data': '保存成功'}, saved.text()

    with serve(Member) as origin, sync_playwright() as pw, pw.chromium.launch() as browser:
        result['agent_write_a'] = write_agent_config(first, 21002, (7, 123, 234), rates_a)
        result['agent_write_b'] = write_agent_config(second, 21003, (11, 222, 333), rates_b)

        a_before = read_profile(browser, origin, first)
        b_before = read_profile(browser, origin, second)
        row_a = next(x for x in a_before['limit_waters'] if x['MarketTypeId'] == 21002)
        row_b = next(x for x in b_before['limit_waters'] if x['MarketTypeId'] == 21003)
        assert row_a['limits'] == [7, 123, 234], row_a
        assert row_a['water'] == [[i, r] for i, r in enumerate(rates_a, 1)], row_a
        assert row_b['limits'] == [11, 222, 333], row_b
        assert row_b['water'] == [[i, r] for i, r in enumerate(rates_b, 1)], row_b
        assert a_before['handicap_ids'] == list(range(1, 10)) and a_before['handicap_names'] == 'A,B,C,D,E,F,G,H,I'
        assert b_before['handicap_ids'] == [1, 2, 3] and b_before['handicap_names'] == 'A,B,C'
        assert '退水A %' in a_before['limit_headers'] and '退水I %' in a_before['limit_headers']
        assert '退水C %' in b_before['limit_headers'] and '退水D %' not in b_before['limit_headers']
        a_row_dom = next(cells for cells in a_before['rows'] if cells[2:5] == ['7', '123', '234'])
        assert a_row_dom[5:] == ['0.5', '1.25', '1.5'] * 3, a_row_dom
        b_row_dom = next(cells for cells in b_before['rows'] if cells[2:5] == ['11', '222', '333'])
        assert b_row_dom[5:] == ['0.6', '1.35', '1.6'], b_row_dom
        assert [x[2] for x in a_before['quickselect']] == [False, False]
        assert [x[2] for x in b_before['quickselect']] == [False, False]

        save_quickselect(browser, origin, first, '98701')
        save_quickselect(browser, origin, second, '98702')
        a_after = read_profile(browser, origin, first)
        b_after = read_profile(browser, origin, second)
        assert [x[2] for x in a_after['quickselect']] == [True, False], a_after['quickselect']
        assert [x[2] for x in b_after['quickselect']] == [False, True], b_after['quickselect']

        result['member_a'] = {'before': a_before, 'after': a_after}
        result['member_b'] = {'before': b_before, 'after': b_after}
    result['browser_non_get_attempts_blocked'] = denied_writes
    result['bets_unchanged'] = bets.read_text() == '[]'
    assert not denied_writes and result['bets_unchanged']
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'ok': True, 'output': str(out), 'denied': denied_writes}, ensure_ascii=False))
