# -*- coding: utf-8 -*-
"""RIZ-1370 sim→Go 配置写穿：退水/限额与占成 Go-first，失败不静默、不落本地。"""
import copy
import json
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'shared'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import daxin_test_isolation  # noqa: F401
import sim


def body(x):
    return {'Data': json.dumps(x, ensure_ascii=False)}


class _StubGoHandler(BaseHTTPRequestHandler):
    requests = []
    response_code = 200
    response_body = b'{"Status":1}'

    def do_POST(self):
        length = int(self.headers.get('Content-Length') or 0)
        raw = self.rfile.read(length)
        _StubGoHandler.requests.append({
            'path': self.path,
            'token': self.headers.get('X-Admin-Token'),
            'body': json.loads(raw.decode('utf-8')),
        })
        self.send_response(_StubGoHandler.response_code)
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        data = json.loads(raw)
        change = data.get('plate')
        if change and self.response_code == 200 and self.response_body == b'{"Status":1}':
            for item in data['items']:
                rates = {w['handicapId']: w['waterRate'] for w in item['water']}
                item['water'] = [{'handicapId': h, 'waterRate': rates.get(h, 0)} for h in range(1, 10)]
            data.update(requestId=change['requestId'], memberId=data['memberId'] or 123,
                        version=change['expectedVersion']+1, handicapId=change['handicapId'],
                        confirmed=change['confirm'])
            self.wfile.write(json.dumps({'Status': 1, 'Data': data}).encode())
        else:
            self.wfile.write(_StubGoHandler.response_body)

    def log_message(self, *args):
        pass


class ConfigWriteThroughTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(('127.0.0.1', 0), _StubGoHandler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        self.state0 = copy.deepcopy(sim._state())
        _StubGoHandler.requests = []
        _StubGoHandler.response_code = 200
        _StubGoHandler.response_body = b'{"Status":1}'
        self._env0 = {k: os.environ.get(k) for k in ('DAXIN_GO_BASE_URL', 'DAXIN_ADMIN_TOKEN', 'DAXIN_GO_CONFIG_SYNC')}
        os.environ['DAXIN_GO_BASE_URL'] = 'http://127.0.0.1:%d' % self.port
        os.environ['DAXIN_ADMIN_TOKEN'] = 'stub-token'
        os.environ.pop('DAXIN_GO_CONFIG_SYNC', None)
        rows = sim._agent_account_rows()
        self.row0 = copy.deepcopy(rows)
        self.member = [r for r in rows if int(r.get('MemberLevel') or 0) == 11][0]

    def tearDown(self):
        sim._save_json(sim.STATE_FILE, self.state0)
        sim._agent_account_save(self.row0)
        for k, v in self._env0.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def _limit_water_payload(self):
        return {
            'MemberId': self.member['MemberId'], 'GameId': 2001,
            'EarnWaterHandicap': [{'HandicapIds': [3]}],
            'LimitWaterSetting': [{
                'MarketTypeId': 21002, 'MarketTypeName': '1~10两面',
                'OneBetMin': 5, 'OneBetMax': 100, 'OneItemMax': 150,
                'WaterSetting': [{'HandicapId': 3, 'WaterRate': 1.5}],
            }],
        }

    def test_limit_water_write_through_success(self):
        result = sim.api_agent_update_member_limit_water(body(self._limit_water_payload()))
        self.assertEqual(result, {'Status': 1, 'Data': None})
        self.assertEqual([r['body']['plate']['confirm'] for r in _StubGoHandler.requests], [False, True])
        req = _StubGoHandler.requests[0]
        self.assertEqual(req['path'], '/api/manage/member/limit-water')
        self.assertEqual(req['token'], 'stub-token')
        self.assertEqual(req['body']['memberId'], 0)
        self.assertEqual(req['body']['account'], self.member['Account'])
        self.assertEqual(req['body']['gameId'], 2001)
        item = req['body']['items'][0]
        self.assertEqual(item['settingMarketId'], 21002)
        self.assertEqual((item['oneBetMin'], item['oneBetMax'], item['oneItemMax']), (5.0, 100.0, 150.0))
        self.assertEqual(item['water'], [{'handicapId': 3, 'waterRate': 1.5}])
        row = sim._agent_account_find(self.member['MemberId'])
        self.assertIn('2001', row.get('LimitWaterSettings') or {})

    def test_member_plate_rejects_bad_receipts_and_stale_form(self):
        before = sim._agent_account_find(self.member['MemberId'])
        stale = dict(self._limit_water_payload(), PlateVersion=99)
        self.assertEqual(sim.api_agent_update_member_limit_water(body(stale))['Status'], 2)
        self.assertFalse(_StubGoHandler.requests)
        for response in (b'{"Status":0}', b'{"Status":1,"Data":{}}', b'[]'):
            _StubGoHandler.response_body = response
            result = sim.api_agent_update_member_limit_water(body(self._limit_water_payload()))
            self.assertEqual(result['Status'], 2)
            self.assertEqual(sim._agent_account_find(self.member['MemberId']), before)

    def test_limit_water_go_failure_blocks_local_save(self):
        _StubGoHandler.response_code = 500
        before = copy.deepcopy(sim._agent_account_find(self.member['MemberId']))
        result = sim.api_agent_update_member_limit_water(body(self._limit_water_payload()))
        self.assertEqual(result['Status'], 2)
        self.assertIn('写穿', result['Data'])
        after = sim._agent_account_find(self.member['MemberId'])
        self.assertEqual(before.get('LimitWaterSettings'), after.get('LimitWaterSettings'))

    def test_hold_write_through_success(self):
        holds = [{'GameId': 2001, 'GameName': 'x', 'BalanceGroup': 1, 'HoldRate': 25, 'InterceptHoldRate': 0, 'IsInterceptHold': False}]
        payload = {'MemberId': self.member['MemberId'], 'HoldSetting': holds, 'Info': None}
        result = sim.api_agent_update_member_setting(body(payload))
        self.assertEqual(result, {'Status': 1, 'Data': None})
        hold_reqs = [r for r in _StubGoHandler.requests if r['path'] == '/api/manage/account/update']
        self.assertEqual(len(hold_reqs), 1)
        self.assertEqual(hold_reqs[0]['body']['account'], self.member['Account'])
        item = hold_reqs[0]['body']['holds'][0]
        self.assertEqual((item['gameId'], item['parentHoldRate']), (2001, 25.0))

    def test_hold_go_failure_blocks_local_save(self):
        _StubGoHandler.response_code = 400
        _StubGoHandler.response_body = b'{"Status":0,"Message":"x"}'
        before = copy.deepcopy(sim._agent_account_find(self.member['MemberId']))
        holds = [{'GameId': 2001, 'GameName': 'x', 'BalanceGroup': 1, 'HoldRate': 30, 'InterceptHoldRate': 0, 'IsInterceptHold': False}]
        result = sim.api_agent_update_member_setting(body({'MemberId': self.member['MemberId'], 'HoldSetting': holds}))
        self.assertEqual(result['Status'], 2)
        self.assertIn('写穿', result['Data'])
        after = sim._agent_account_find(self.member['MemberId'])
        self.assertEqual(before.get('HoldSetting'), after.get('HoldSetting'))

    def test_isolated_without_base_url_skips_sync_by_design(self):
        os.environ.pop('DAXIN_GO_BASE_URL', None)
        result = sim.api_agent_update_member_limit_water(body(self._limit_water_payload()))
        self.assertEqual(result, {'Status': 1, 'Data': None})
        self.assertEqual(len(_StubGoHandler.requests), 0)

    def test_config_save_routes_enforce_agent_branch_before_write(self):
        actor, child, sibling = 900010, 900011, 900012
        sim._agent_account_save(self.row0 + [
            dict(self.member, MemberId=900000, MemberLevel=2, ParentId=0, Account='cw-root'),
            dict(self.member, MemberId=actor, MemberLevel=3, ParentId=900000,
                 Account='cw-agent', SafeCodeSkipped=True, IsSafeCode=False, SafeCodeHash=''),
            dict(self.member, MemberId=child, ParentId=actor, Account='cw-child'),
            dict(self.member, MemberId=sibling, MemberLevel=3, ParentId=900000, Account='cw-sibling'),
        ])
        query = {'_local_memberid': [str(actor)]}
        saves = (
            ('/g/Member/UpdateMemberLimitWater/', self._limit_water_payload()),
            ('/Member/UpdateMemberSetting', {'HoldSetting': [{'GameId': 2001, 'HoldRate': 25}]}),
        )
        for path, data in saves:
            before = copy.deepcopy(sim._state())
            _StubGoHandler.requests.clear()
            for end, target in (('agent', sibling), ('agent', actor), ('member', child)):
                with self.subTest(path=path, end=end, target=target):
                    result = sim.handle(path, query, body(dict(data, MemberId=target)), end=end)
                    self.assertEqual(result['Status'], 2)
                    self.assertEqual(sim._state(), before)
                    self.assertEqual(_StubGoHandler.requests, [])
            for end, target in (('agent', child), ('admin', sibling)):
                with self.subTest(path=path, end=end, target=target):
                    result = sim.handle(path, query, body(dict(data, MemberId=target)), end=end)
                    self.assertEqual(result['Status'], 1, result)
            self.assertEqual([r['body']['account'] for r in _StubGoHandler.requests],
                             ['cw-child', 'cw-child', 'cw-sibling'] if 'LimitWater' in path else ['cw-child', 'cw-sibling'])


class LimitWaterMergeTest(unittest.TestCase):
    """owner-review-1 缺陷回归：sim 按玩法合并而非整游戏替换。"""

    def setUp(self):
        self.state0 = copy.deepcopy(sim._state())
        rows = sim._agent_account_rows()
        self.row0 = copy.deepcopy(rows)
        self.member = [r for r in rows if int(r.get('MemberLevel') or 0) == 11][0]
        os.environ.pop('DAXIN_GO_BASE_URL', None)  # 隔离态不写穿，纯本地合并语义

    def tearDown(self):
        sim._save_json(sim.STATE_FILE, self.state0)
        sim._agent_account_save(self.row0)

    def _payload(self, mtid, rate):
        return {
            'MemberId': self.member['MemberId'], 'GameId': 2001,
            'EarnWaterHandicap': [{'HandicapIds': [3]}],
            'LimitWaterSetting': [{
                'MarketTypeId': mtid, 'MarketTypeName': 'm%d' % mtid,
                'OneBetMin': 5, 'OneBetMax': 100, 'OneItemMax': 150,
                'WaterSetting': [{'HandicapId': h, 'WaterRate': rate} for h in range(1, 10)],
            }],
        }

    def test_second_save_other_market_preserves_first(self):
        r1 = sim.api_agent_update_member_limit_water(body(self._payload(21002, 1.5)))
        self.assertEqual(r1, {'Status': 1, 'Data': None})
        r2 = sim.api_agent_update_member_limit_water(body(self._payload(21003, 2.0)))
        self.assertEqual(r2, {'Status': 1, 'Data': None})
        row = sim._agent_account_find(self.member['MemberId'])
        saved = row['LimitWaterSettings']['2001']['LimitWaterSetting']
        mtids = sorted(int(x['MarketTypeId']) for x in saved)
        self.assertEqual(mtids, [21002, 21003], '未提交玩法的既有配置必须保留（合并而非替换）')

    def test_second_save_same_market_replaces_in_place(self):
        sim.api_agent_update_member_limit_water(body(self._payload(21002, 1.5)))
        sim.api_agent_update_member_limit_water(body(self._payload(21003, 2.0)))
        sim.api_agent_update_member_limit_water(body(self._payload(21002, 1.25)))
        row = sim._agent_account_find(self.member['MemberId'])
        saved = row['LimitWaterSettings']['2001']['LimitWaterSetting']
        self.assertEqual(len(saved), 2)
        m2 = [x for x in saved if int(x['MarketTypeId']) == 21002][0]
        rates = {int(w['HandicapId']): w['WaterRate'] for w in m2['WaterSetting']}
        self.assertEqual(rates[3], 1.25)
        m3 = [x for x in saved if int(x['MarketTypeId']) == 21003][0]
        self.assertEqual(m3['WaterSetting'][0]['WaterRate'], 2.0)

    def test_merge_helper_without_previous_returns_payload(self):
        payload = self._payload(21002, 1.5)
        self.assertIs(sim._merge_limit_water_payload(None, payload), payload)
        self.assertIs(sim._merge_limit_water_payload({}, payload), payload)


class HoldSettingMergeTest(unittest.TestCase):
    """owner-review-2 缺陷回归：sim 占成按 GameId 合并而非整体替换。"""

    def setUp(self):
        self.state0 = copy.deepcopy(sim._state())
        rows = sim._agent_account_rows()
        self.row0 = copy.deepcopy(rows)
        self.member = [r for r in rows if int(r.get('MemberLevel') or 0) == 11][0]
        os.environ.pop('DAXIN_GO_BASE_URL', None)  # 隔离态不写穿，纯本地合并语义

    def tearDown(self):
        sim._save_json(sim.STATE_FILE, self.state0)
        sim._agent_account_save(self.row0)

    def _save(self, holds):
        payload = {'MemberId': self.member['MemberId'], 'HoldSetting': holds}
        return sim.api_agent_update_member_setting(body(payload))

    def _hold(self, gid, rate):
        return {'GameId': gid, 'GameName': 'g%d' % gid, 'BalanceGroup': 1,
                'HoldRate': rate, 'InterceptHoldRate': 0, 'IsInterceptHold': False}

    def test_second_partial_save_preserves_unsubmitted_game(self):
        r1 = self._save([self._hold(2001, 25), self._hold(2002, 30)])
        self.assertEqual(r1, {'Status': 1, 'Data': None})
        r2 = self._save([self._hold(2002, 40)])
        self.assertEqual(r2, {'Status': 1, 'Data': None})
        row = sim._agent_account_find(self.member['MemberId'])
        # 未提交的 2001 必须保留显式 25（整体替换语义下会回退 TotalHoldRate）。
        self.assertEqual(sim._finance_hold_rate_percent(row, 2001), 25.0)
        self.assertEqual(sim._finance_hold_rate_percent(row, 2002), 40.0)

    def test_merge_helper_appends_new_game(self):
        merged = sim._merge_hold_setting(
            [self._hold(2001, 25)],
            [self._hold(2001, 28), self._hold(2002, 30)])
        rates = {int(x['GameId']): x['HoldRate'] for x in merged}
        self.assertEqual(rates, {2001: 28, 2002: 30})

    def test_merge_helper_without_previous_returns_submitted(self):
        rows = [self._hold(2001, 25)]
        self.assertEqual(sim._merge_hold_setting(None, rows), rows)
        self.assertEqual(sim._merge_hold_setting([], rows), rows)



class StrictValidationTest(unittest.TestCase):
    """RIZ-1370 owner-review-3：非数值输入写穿前显式拒绝，双侧不落盘。"""

    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(('127.0.0.1', 0), _StubGoHandler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        self.state0 = copy.deepcopy(sim._state())
        _StubGoHandler.requests = []
        _StubGoHandler.response_code = 200
        _StubGoHandler.response_body = b'{"Status":1}'
        self._env0 = {k: os.environ.get(k) for k in ('DAXIN_GO_BASE_URL', 'DAXIN_ADMIN_TOKEN', 'DAXIN_GO_CONFIG_SYNC')}
        os.environ['DAXIN_GO_BASE_URL'] = 'http://127.0.0.1:%d' % self.port
        os.environ['DAXIN_ADMIN_TOKEN'] = 'stub-token'
        os.environ.pop('DAXIN_GO_CONFIG_SYNC', None)
        self.row0 = copy.deepcopy(sim._agent_account_rows())
        self.member = [r for r in self.row0 if int(r.get('MemberLevel') or 0) == 11][0]

    def tearDown(self):
        sim._save_json(sim.STATE_FILE, self.state0)
        sim._agent_account_save(self.row0)
        for k, v in self._env0.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def _save(self, holds):
        payload = {'MemberId': self.member['MemberId'], 'HoldSetting': holds}
        return sim.api_agent_update_member_setting(body(payload))

    def _hold(self, gid, rate):
        return {'GameId': gid, 'GameName': 'g%d' % gid, 'BalanceGroup': 1,
                'HoldRate': rate, 'InterceptHoldRate': 0, 'IsInterceptHold': False}

    def _limit_water_payload(self):
        return {
            'MemberId': self.member['MemberId'], 'GameId': 2001,
            'EarnWaterHandicap': [{'HandicapIds': [3]}],
            'LimitWaterSetting': [{
                'MarketTypeId': 21002, 'MarketTypeName': '1~10两面',
                'OneBetMin': 1, 'OneBetMax': 100, 'OneItemMax': 500,
                'WaterSetting': [{'HandicapId': i, 'WaterRate': 1.0} for i in range(1, 10)],
            }],
        }
    # ---- RIZ-1370 owner-review-3：非数值转换不得静默转零，写穿前显式拒绝 ----

    def test_nonnumeric_hold_rate_rejected_no_write_no_save(self):
        before = copy.deepcopy(sim._agent_account_find(self.member['MemberId']))
        holds = [self._hold(2002, 'not-a-rate')]
        result = self._save(holds)
        self.assertEqual(result['Status'], 2)
        self.assertIn(u'数值', result['Data'])
        # 零 HTTP 写穿：非法输入在 api 边界即被拒，连 stub 都不该收到请求。
        self.assertEqual(_StubGoHandler.requests, [])
        after = sim._agent_account_find(self.member['MemberId'])
        self.assertEqual(before.get('HoldSetting'), after.get('HoldSetting'))

    def test_explicit_zero_hold_rate_accepted(self):
        for zero in (0, 0.0, '0', '0.0'):
            _StubGoHandler.requests = []
            result = self._save([self._hold(2001, zero)])
            self.assertEqual(result, {'Status': 1, 'Data': None}, 'zero form %r must pass' % zero)
            item = _StubGoHandler.requests[-1]['body']['holds'][0]
            self.assertEqual(item['parentHoldRate'], 0.0)

    def test_numeric_string_hold_rate_accepted(self):
        result = self._save([self._hold(2001, '25')])
        self.assertEqual(result, {'Status': 1, 'Data': None})
        item = _StubGoHandler.requests[-1]['body']['holds'][0]
        self.assertEqual(item['parentHoldRate'], 25.0)

    def test_non_finite_and_missing_hold_rate_rejected(self):
        for bad in ('nan', 'inf', '-inf', None):
            _StubGoHandler.requests = []
            result = self._save([self._hold(2001, bad)])
            self.assertEqual(result['Status'], 2, 'bad value %r must reject' % bad)
            self.assertEqual(_StubGoHandler.requests, [])
        entry = self._hold(2001, 10)
        del entry['HoldRate']
        _StubGoHandler.requests = []
        self.assertEqual(self._save([entry])['Status'], 2)
        self.assertEqual(_StubGoHandler.requests, [])

    def test_invalid_game_id_in_hold_rejected(self):
        for bad in ('abc', '', None):
            entry = self._hold(2001, 10)
            entry['GameId'] = bad
            _StubGoHandler.requests = []
            self.assertEqual(self._save([entry])['Status'], 2, 'GameId %r' % bad)
            self.assertEqual(_StubGoHandler.requests, [])

    def test_nonnumeric_limit_rejected_no_write_no_save(self):
        payload = self._limit_water_payload()
        payload['LimitWaterSetting'][0]['OneBetMax'] = 'not-a-limit'
        before = copy.deepcopy(sim._agent_account_find(self.member['MemberId']))
        result = sim.api_agent_update_member_limit_water(body(payload))
        self.assertEqual(result['Status'], 2)
        self.assertIn(u'数值', result['Data'])
        self.assertEqual(_StubGoHandler.requests, [])
        after = sim._agent_account_find(self.member['MemberId'])
        self.assertEqual(before.get('LimitWaterSettings'), after.get('LimitWaterSettings'))

    def test_nonnumeric_water_rate_rejected_no_write_no_save(self):
        payload = self._limit_water_payload()
        payload['LimitWaterSetting'][0]['WaterSetting'][0]['WaterRate'] = 'abc'
        result = sim.api_agent_update_member_limit_water(body(payload))
        self.assertEqual(result['Status'], 2)
        self.assertEqual(_StubGoHandler.requests, [])

    def test_blank_limit_fields_default_zero_accepted(self):
        payload = self._limit_water_payload()
        for field in ('OneBetMin', 'OneBetMax', 'OneItemMax'):
            payload['LimitWaterSetting'][0][field] = ''
        result = sim.api_agent_update_member_limit_water(body(payload))
        self.assertEqual(result, {'Status': 1, 'Data': None})
        item = _StubGoHandler.requests[-1]['body']['items'][0]
        self.assertEqual((item['oneBetMin'], item['oneBetMax'], item['oneItemMax']), (0.0, 0.0, 0.0))

    def test_sync_level_strictness_without_http(self):
        # 直接调用写穿函数：非法输入必须在发 HTTP 前失败（防御深度，不经 api 也安全）。
        attempted, ok, err = sim._go_hold_sync(self.member['MemberId'], [self._hold(2002, 'garbage')])
        self.assertTrue(attempted)
        self.assertFalse(ok)
        self.assertIn(u'数值', err)
        self.assertEqual(_StubGoHandler.requests, [])
        attempted, ok, err = sim._go_limit_water_sync(self.member['MemberId'], 2001, {
            'LimitWaterSetting': [{'MarketTypeId': 21002, 'OneBetMax': 'xyz', 'WaterSetting': []}]})
        self.assertTrue(attempted)
        self.assertFalse(ok)
        self.assertEqual(_StubGoHandler.requests, [])

    def test_validation_applies_even_when_sync_blocked(self):
        # QA 隔离不写穿时，非法输入同样被拒——校验在 api 边界而非仅写穿路径。
        os.environ['DAXIN_GO_CONFIG_SYNC'] = '0'
        result = self._save([self._hold(2002, 'not-a-rate')])
        self.assertEqual(result['Status'], 2)
        self.assertIn(u'数值', result['Data'])




if __name__ == '__main__':
    unittest.main()
