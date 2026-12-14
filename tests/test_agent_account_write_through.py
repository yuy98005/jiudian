# -*- coding: utf-8 -*-
"""sim→Go 账户写穿：开户、资料/额度、状态 Go-first，失败不落本地。"""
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
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding


def enc(text):
    key = serialization.load_pem_private_key(open(os.path.join(sim.BASE, 'local_rsa_private.pem'), 'rb').read(), password=None).public_key()
    return key.encrypt(text.encode(), padding.PKCS1v15()).hex().upper()


def body(x):
    return {'Data': json.dumps(x, ensure_ascii=False)}


class _AccountGoStub(BaseHTTPRequestHandler):
    requests = []
    response_code = 200
    response_body = b'{"Status":1,"Data":{"memberId":9101,"parentMemberId":8101,"balance":100,"credit":100}}'

    def do_POST(self):
        length = int(self.headers.get('Content-Length') or 0)
        raw = self.rfile.read(length)
        _AccountGoStub.requests.append({
            'path': self.path,
            'token': self.headers.get('X-Admin-Token'),
            'body': json.loads(raw.decode('utf-8')),
        })
        self.send_response(_AccountGoStub.response_code)
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        self.wfile.write(_AccountGoStub.response_body)

    def log_message(self, *args):
        pass


class AccountWriteThroughTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(('127.0.0.1', 0), _AccountGoStub)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def setUp(self):
        self.state0 = copy.deepcopy(sim._state())
        _AccountGoStub.requests = []
        _AccountGoStub.response_code = 200
        _AccountGoStub.response_body = b'{"Status":1,"Data":{"memberId":9101,"parentMemberId":8101,"balance":100,"credit":100}}'
        self._env0 = {k: os.environ.get(k) for k in ('DAXIN_GO_BASE_URL', 'DAXIN_ADMIN_TOKEN', 'DAXIN_GO_CONFIG_SYNC')}
        os.environ['DAXIN_GO_BASE_URL'] = 'http://127.0.0.1:%d' % self.port
        os.environ['DAXIN_ADMIN_TOKEN'] = 'stub-token'
        os.environ.pop('DAXIN_GO_CONFIG_SYNC', None)
        parent = sim._agent_account_find(4327465)
        parent['Balance'] = 500
        sim._agent_account_replace(parent)

    def tearDown(self):
        sim._save_json(sim.STATE_FILE, self.state0)
        for k, v in self._env0.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def _create_payload(self, account='gwt001', amount='100'):
        return {
            'Info': enc(account + ',pw123456'),
            'ParentId': '4327465', 'MemberLevel': '3', 'Nickname': '写穿测试', 'AccountMemo': 'memo',
            'MoneyType': '1',
            'BalanceGroupSetting': [{'BalanceGroup': '1', 'TotalHoldRate': '30', 'ParentHoldRateQuick': '0', 'Amount': amount}],
            'CompetitionSetting': [], 'GameSetting': [], 'IsMultipleBet': True,
            'HoldSetting': [{'GameId': 2001, 'HoldRate': '5', 'InterceptHoldRate': '0', 'IsInterceptHold': False}],
        }

    def test_create_member_go_first_success(self):
        result = sim.api_agent_create_member(body(self._create_payload()))
        self.assertEqual(result['Status'], 1, result)
        self.assertEqual(len(_AccountGoStub.requests), 1)
        req = _AccountGoStub.requests[0]
        self.assertEqual(req['path'], '/api/manage/account/create')
        sent = req['body']
        self.assertEqual(sent['account'], 'gwt001')
        self.assertEqual(sent['password'], 'pw123456')
        self.assertEqual(sent['parentMemberId'], 0)
        self.assertEqual(sent['parentAccount'], 'zzk688')
        self.assertEqual(sent['memberLevel'], 3)
        self.assertEqual(sent['moneyType'], 1)
        self.assertEqual(sent['credit'], 100.0)
        self.assertEqual(sent['totalHoldRate'], 30.0)
        self.assertEqual(sent['holds'], [{'gameId': 2001, 'parentHoldRate': 5.0, 'interceptHoldRate': 0.0, 'isInterceptHold': False}])
        row = sim._agent_account_find(int(result['Data']))
        self.assertEqual(row['GoMemberId'], 9101)
        self.assertEqual(row['GoParentId'], 8101)
        self.assertEqual(row['Amount'], 100)
        self.assertEqual(row['Balance'], 100)
        self.assertEqual(row['TotalHoldRate'], 30)
        parent = sim._agent_account_find(4327465)
        self.assertEqual(parent['Balance'], 400)

    def test_create_member_go_failure_blocks_local_save(self):
        _AccountGoStub.response_code = 500
        before_count = len(sim._agent_account_rows())
        parent_before = copy.deepcopy(sim._agent_account_find(4327465))
        result = sim.api_agent_create_member(body(self._create_payload(account='gwt002')))
        self.assertEqual(result['Status'], 2)
        self.assertIn('开户写穿 Go 失败', result['Data'])
        self.assertEqual(len(sim._agent_account_rows()), before_count)
        self.assertIsNone(sim._agent_account_by_login('gwt002'))
        self.assertEqual(sim._agent_account_find(4327465)['Balance'], parent_before['Balance'])

    def test_update_member_setting_go_first_success(self):
        member = sim._agent_account_find(4327489)
        before_balance = float(member['Balance'])
        parent_before = float(sim._agent_account_find(4327465)['Balance'])
        payload = {
            'MemberId': str(member['MemberId']), 'Nickname': '写穿改名', 'AccountMemo': 'memo2',
            'IsMultipleBet': True, 'IsOverLevelSaveDraw': True,
            'BalanceGroupSetting': [{'Amount': str(int(member['Amount']) + 10)}],
            'HoldSetting': [{'GameId': 2001, 'HoldRate': '7', 'InterceptHoldRate': '0', 'IsInterceptHold': False}],
        }
        result = sim.api_agent_update_member_setting(body(payload))
        self.assertEqual(result, {'Status': 1, 'Data': None})
        self.assertEqual(len(_AccountGoStub.requests), 1)
        req = _AccountGoStub.requests[0]
        self.assertEqual(req['path'], '/api/manage/account/update')
        sent = req['body']
        self.assertEqual(sent['memberId'], 0)
        self.assertEqual(sent['account'], member['Account'])
        self.assertEqual(sent['nickname'], '写穿改名')
        self.assertEqual(sent['memo'], 'memo2')
        self.assertEqual(sent['credit'], float(member['Amount']) + 10.0)
        self.assertTrue(sent['isMultipleBet'])
        self.assertTrue(sent['overLevelSaveDraw'])
        self.assertEqual(sent['holds'][0]['parentHoldRate'], 7.0)
        after = sim._agent_account_find(member['MemberId'])
        self.assertEqual(after['Nickname'], '写穿改名')
        self.assertEqual(after['Amount'], int(member['Amount']) + 10)
        self.assertEqual(float(after['Balance']), before_balance + 10)
        self.assertEqual(after['GoMemberId'], 9101)
        self.assertEqual(float(sim._agent_account_find(4327465)['Balance']), parent_before - 10)

    def test_update_member_setting_go_failure_blocks_local_save(self):
        _AccountGoStub.response_code = 400
        _AccountGoStub.response_body = b'{"Data":"bad write","Status":2}'
        member_before = copy.deepcopy(sim._agent_account_find(4327489))
        parent_before = copy.deepcopy(sim._agent_account_find(4327465))
        payload = {
            'MemberId': str(member_before['MemberId']), 'Nickname': '不应保存',
            'BalanceGroupSetting': [{'Amount': str(int(member_before['Amount']) + 10)}],
            'HoldSetting': [{'GameId': 2001, 'HoldRate': '7'}],
        }
        result = sim.api_agent_update_member_setting(body(payload))
        self.assertEqual(result['Status'], 2)
        self.assertIn('账户写穿 Go 失败', result['Data'])
        self.assertEqual(sim._agent_account_find(4327489), member_before)
        self.assertEqual(sim._agent_account_find(4327465), parent_before)

    def test_status_write_through_success_and_failure(self):
        target = sim._agent_account_find(4329962)
        result = sim.api_agent_member_status_write({'MemberId': [str(target['MemberId'])]}, 'IsPaused', True)
        self.assertEqual(result, {'Status': 1, 'Data': None})
        self.assertEqual(_AccountGoStub.requests[-1]['path'], '/api/manage/account/status')
        self.assertEqual(_AccountGoStub.requests[-1]['body']['isPaused'], True)
        self.assertTrue(sim._agent_account_find(target['MemberId'])['IsPaused'])

        _AccountGoStub.response_code = 500
        before = copy.deepcopy(sim._agent_account_find(target['MemberId']))
        result = sim.api_agent_member_status_write({'MemberId': [str(target['MemberId'])]}, 'IsLocked', True)
        self.assertEqual(result['Status'], 2)
        self.assertIn('状态写穿 Go 失败', result['Data'])
        self.assertEqual(sim._agent_account_find(target['MemberId']), before)


if __name__ == '__main__':
    unittest.main()
