#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""RIZ-1498 返修隔离核对：盘口列按 HandicapId 对齐 + 非 2001 玩法名可显示。

两个 FIX 项来自 tester-2 在 2f7704d 上的独立复验：
① 代理按 C/A/B 顺序保存三盘，会员表头固定 A/B/C，行内退水必须按盘口号对齐；
② 2102 玩法 1002 只有 ID、玩法单元格空白，需补可展示的玩法名并让模板渲染。
两名合成会员、各自独立 Chromium 上下文与合成会话；代理配置只经服务函数写入。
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
parent, first, second = 914980, 914981, 914982
account = lambda member: f'qa_rework_{member}'
fields = ('OneBetMin', 'OneBetMax', 'OneItemMax')
# 代理端保存顺序 C/A/B：盘口 3 水 1.75、盘口 1 水 0.55、盘口 2 水 1.15
reversed_waters = [{'HandicapId': 3, 'WaterRate': 1.75},
                   {'HandicapId': 1, 'WaterRate': 0.55},
                   {'HandicapId': 2, 'WaterRate': 1.15}]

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
    }))
    bets.write_text('[]')
    os.environ.update(
        DAXIN_STATE_FILE=str(state), DAXIN_BETS_FILE=str(bets),
        DAXIN_ISOLATE_STATE='1', DAXIN_GO_CONFIG_SYNC='0',
        DAXIN_SESSION_BRIDGE_SECRET='synthetic-test-only',
    )
    spec = importlib.util.spec_from_file_location('rework_member', root / 'daxin-member/server.py')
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

    def write_agent_config(mid, game, market, limits, waters):
        payload = {'MemberId': mid, 'GameId': game, 'LimitWaterSetting': [{
            'MarketTypeId': market, 'OneBetMin': limits[0], 'OneBetMax': limits[1],
            'OneItemMax': limits[2], 'WaterSetting': waters}]}
        query = {'_local_memberid': parent, 'GameId': game, 'MemberId': mid}
        write = sim.api_agent_update_member_limit_water({'Data': json.dumps(payload)}, query)
        assert write['Status'] == 1, write
        return sim.api_agent_member_quick_limit_water(query)['Data']['LimitWaterSetting'][0]

    def read_profile(browser, origin, mid, game, game_type):
        context = browser.new_context(service_workers='block', viewport={'width': 1450, 'height': 930})

        def guard(route):
            req = route.request
            if req.url.startswith(origin + '/') and req.method == 'GET':
                return route.continue_()
            if req.method != 'GET':
                denied_writes.append(req.method)
            return route.abort()

        context.route('**/*', guard)
        cookie = server.entry_security.issue_member_session(mid, sim.session_create(mid, 'member'))
        context.add_cookies([{'name': 'daxin_agent_memberid', 'value': cookie, 'url': origin}])
        with context:
            page = context.new_page()
            page.set_default_timeout(10000)
            page.goto(origin + '/App/Index', wait_until='domcontentloaded')
            frame = page.frame_locator('#ifr_main')
            expect(frame.locator('#PeriodId')).to_be_visible()
            if game != 2001:
                page.locator('#lottery_list a.item[id="%d"]' % game).first.click(force=True)
                deadline = time.time() + 10
                while time.time() < deadline:
                    if any(f.name == 'ifr_main' and ('GameId=%d' % game) in f.url for f in page.frames):
                        break
                    page.wait_for_timeout(300)
            with page.expect_response(lambda r: urlsplit(r.url).path.endswith('/App/GetPersonalInfo')) as pending:
                page.locator('#nav a[href="#!info"]').click()
            response = pending.value
            body = response.json()
            assert response.status == 200 and body['Status'] == 1
            data = body['Data']
            assert data['GameType'] == game_type and data['Account'] == account(mid), (data['GameType'], data['Account'])
            info = frame.locator('#info')
            expect(info.get_by_text(account(mid), exact=True)).to_be_visible()
            rows = info.locator('tr.fn-change-value').evaluate_all(
                '(rows) => rows.map(r => Array.from(r.cells, c => c.innerText.trim()))')
            headers = info.locator('table:has(tr.fn-change-value) th').all_inner_texts()
            info.screenshot(path=str(out.with_name('pc-rework-%s-%s.png' % (mid, game))), animations='disabled')
            return {
                'account': data['Account'], 'game_type': data['GameType'], 'game_id': game,
                'limit_headers': headers, 'rows': rows,
                'handicap_ids': data['HandicapIds'], 'handicap_names': data['HandicapNames'],
                'limit_waters': [
                    {'MarketTypeId': int(x['MarketTypeId']),
                     'MarketTypeName': x.get('MarketTypeName'),
                     'MarketTypeSubName': x.get('MarketTypeSubName'),
                     'limits': [x[k] for k in fields],
                     'water': [[w['HandicapId'], w['ReturnWaterRate']] for w in x['WaterSettingList']]}
                    for x in data['LimitWaters']],
            }

    with serve(Member) as origin, sync_playwright() as pw, pw.chromium.launch() as browser:
        result['agent_write_a'] = write_agent_config(first, 2001, 21002, (7, 123, 234), reversed_waters)
        result['agent_write_b'] = write_agent_config(
            second, 2102, 1002, (19, 579, 689), [{'HandicapId': 1, 'WaterRate': 0.65}])

        a = read_profile(browser, origin, first, 2001, 1)
        row_a = next(x for x in a['limit_waters'] if x['MarketTypeId'] == 21002)
        assert a['handicap_ids'] == [1, 2, 3] and a['handicap_names'] == 'A,B,C', a
        assert [h for h in a['limit_headers'] if h.startswith('退水')] == ['退水A %', '退水B %', '退水C %'], a['limit_headers']
        assert row_a['water'] == [[1, 0.55], [2, 1.15], [3, 1.75]], row_a
        row_a_dom = next(cells for cells in a['rows'] if cells[2:5] == ['7', '123', '234'])
        assert row_a_dom[5:] == ['0.55', '1.15', '1.75'], row_a_dom

        b = read_profile(browser, origin, second, 2102, 2)
        row_b = b['limit_waters'][0]
        assert row_b['MarketTypeId'] == 1002, row_b
        assert row_b['MarketTypeName'] == '总和大小' and row_b['MarketTypeSubName'] == '', row_b
        assert row_b['limits'] == [19, 579, 689] and row_b['water'] == [[1, 0.65]], row_b
        assert b['handicap_ids'] == [1] and b['handicap_names'] == 'A', b
        assert b['rows'] and b['rows'][0][0] == '总和大小', b['rows']

        result['member_a_2001'] = a
        result['member_b_2102'] = b
    result['browser_non_get_attempts_blocked'] = denied_writes
    result['bets_unchanged'] = bets.read_text() == '[]'
    assert not denied_writes and result['bets_unchanged']
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'ok': True, 'output': str(out), 'denied': denied_writes}, ensure_ascii=False))
