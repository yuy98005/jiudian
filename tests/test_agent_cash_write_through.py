# -*- coding: utf-8 -*-
"""F6 现金存取款/剩余额度回收 Go-first 写穿。"""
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


class _StubHandler(BaseHTTPRequestHandler):
    requests = []
    response_code = 200
    response_body = b'{"Status":1,"Data":{"balance":"200","operatorBalance":"300"}}'

    def do_POST(self):
        n = int(self.headers.get('Content-Length') or 0)
        _StubHandler.requests.append({
            'path': self.path,
            'token': self.headers.get('X-Admin-Token'),
            'body': json.loads(self.rfile.read(n).decode('utf-8')),
        })
        preview = self.path == '/api/manage/account/save-draw-balances'
        self.send_response(200 if preview else _StubHandler.response_code)
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        self.wfile.write(b'{"Status":1,"Data":{"balance":"10.123456","operatorBalance":"500"}}'
                         if preview else _StubHandler.response_body)

    def log_message(self, *args):
        pass


class CashWriteThroughTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(('127.0.0.1', 0), _StubHandler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def setUp(self):
        self.state0 = copy.deepcopy(sim._state())
        self.rows0 = copy.deepcopy(sim._agent_account_rows())
        rows = [x for x in self.rows0 if int(x.get('MemberId') or 0) not in (49996000, 900001, 900002)]
        rows.append({'MemberId': 900001, 'ParentId': 4327465, 'ParentLevel': 1, 'MoneyType': 2, 'Account': 'cashparent', 'CustomAccount': '', 'Nickname': '现金上级', 'MemberLevel': 3, 'Amount': 500, 'Balance': 500, 'TotalHoldRate': 0})
        rows.append({'MemberId': 900002, 'ParentId': 900001, 'ParentLevel': 2, 'MoneyType': 2, 'Account': 'cashmember', 'CustomAccount': '', 'Nickname': '现金会员', 'MemberLevel': 11, 'Amount': 0, 'Balance': 0, 'TotalHoldRate': 0, 'IsCanSaveDraw': True})
        company = dict(sim._agent_account_find(4327465))
        company.update({'MemberId': 49996000, 'MemberLevel': 0, 'Account': 'companyx', 'CustomAccount': 'companyx'})
        rows.append(company)
        sim._agent_account_save(rows)
        _StubHandler.requests = []
        _StubHandler.response_code = 200
        _StubHandler.response_body = b'{"Status":1,"Data":{"balance":"200","operatorBalance":"300"}}'
        self.env0 = {k: os.environ.get(k) for k in ('DAXIN_GO_BASE_URL', 'DAXIN_ADMIN_TOKEN',
                                                    'DAXIN_GO_CONFIG_SYNC', 'DAXIN_GO_READ_SOURCE')}
        os.environ['DAXIN_GO_BASE_URL'] = 'http://127.0.0.1:%d' % self.port
        os.environ['DAXIN_ADMIN_TOKEN'] = 'cash-stub-token'
        os.environ.pop('DAXIN_GO_CONFIG_SYNC', None)
        os.environ.pop('DAXIN_GO_READ_SOURCE', None)

    def tearDown(self):
        sim._save_json(sim.STATE_FILE, self.state0)
        sim._agent_account_save(self.rows0)
        for k, v in self.env0.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def _token(self):
        got = sim.api_agent_get_save_draw({'memberid': '900002', '_local_memberid': '900001'})
        self.assertEqual(got['Status'], 1, got)
        return got['Data']['SaveToken']

    def _deposit(self, token, amount=200):
        return sim.api_agent_do_save_draw({'memberid': '900002', '_local_memberid': '900001'}, body({
            'MemberId': '900002', 'SaveToken': token, 'SaveDrawType': '1',
            'AmountList': [{'Amount': str(amount), 'BalanceGroup': 1}],
        }))

    def test_cash_deposit_go_first_payload_and_local_mirror(self):
        parent = sim._agent_account_find(900001)
        parent['Balance'] = 1
        sim._agent_account_replace(parent)
        form = sim.api_agent_get_save_draw({'memberid': '900002', '_local_memberid': '900001'})
        self.assertEqual(form['Status'], 1, form)
        balances = form['Data']['BalanceList'][0]
        self.assertEqual((balances['ParentBalance'], balances['Balance']), (500, 10.123456))
        token = form['Data']['SaveToken']
        self.assertEqual(self._deposit(token), {'Status': 1, 'Data': None})
        reqs = [x for x in _StubHandler.requests if x['path'] == '/api/manage/account/save-draw']
        self.assertEqual(len(reqs), 1)
        req = reqs[0]
        self.assertEqual(req['token'], 'cash-stub-token')
        self.assertEqual(req['body']['memberId'], 0)
        self.assertEqual(req['body']['account'], 'cashmember')
        self.assertEqual(req['body']['operatorAccount'], 'cashparent')
        self.assertEqual(req['body']['saveDrawType'], 1)
        self.assertEqual(req['body']['saveToken'], token)
        self.assertEqual(req['body']['amountList'], [{'balanceGroup': 1, 'amount': 200.0}])
        self.assertEqual(float(sim._agent_account_find(900001)['Balance']), 300.0)
        self.assertEqual(float(sim._agent_account_find(900002)['Balance']), 200.0)

    def test_cash_go_failure_blocks_local_transfer(self):
        token = self._token()
        _StubHandler.response_code = 500
        result = self._deposit(token)
        self.assertEqual(result['Status'], 2)
        self.assertIn('写穿', result['Data'])
        self.assertEqual(float(sim._agent_account_find(900001)['Balance']), 500.0)
        self.assertEqual(float(sim._agent_account_find(900002)['Balance']), 0.0)

    def test_cash_replay_does_not_overwrite_local_or_add_log(self):
        token = self._token()
        row = sim._agent_account_find(900001); row['Balance'] = 380; sim._agent_account_replace(row)
        row = sim._agent_account_find(900002); row['Balance'] = 120; sim._agent_account_replace(row)
        before_logs = len(sim._savedraw_log_rows())
        _StubHandler.response_body = b'{"Status":1,"Data":{"replayed":true,"balance":118,"operatorBalance":382}}'
        self.assertEqual(self._deposit(token), {'Status': 1, 'Data': None})
        self.assertEqual(float(sim._agent_account_find(900001)['Balance']), 380.0)
        self.assertEqual(float(sim._agent_account_find(900002)['Balance']), 120.0)
        self.assertEqual(len(sim._savedraw_log_rows()), before_logs)

    def test_recycle_go_first_payload_and_local_mirror(self):
        row = sim._agent_account_find(900002); row['MoneyType'] = 1; row['Amount'] = 100; row['Balance'] = 40; sim._agent_account_replace(row)
        parent_before = float(sim._agent_account_find(900001)['Balance'])
        result = sim.api_agent_recycle_balance({'_local_memberid': '49996000'}, body({'MemberId': '900002'}))
        self.assertEqual(result, {'Status': 1, 'Data': None})
        reqs = [x for x in _StubHandler.requests if x['path'] == '/api/manage/account/recycle']
        self.assertEqual(len(reqs), 1)
        self.assertEqual(reqs[0]['body']['account'], 'cashmember')
        row = sim._agent_account_find(900002)
        self.assertEqual((float(row['Balance']), float(row['Amount'])), (0.0, 60.0))
        self.assertEqual(float(sim._agent_account_find(900001)['Balance']), parent_before + 40.0)

    def test_recycle_go_failure_blocks_local_recycle(self):
        row = sim._agent_account_find(900002); row['MoneyType'] = 1; row['Amount'] = 100; row['Balance'] = 40; sim._agent_account_replace(row)
        parent_before = float(sim._agent_account_find(900001)['Balance'])
        _StubHandler.response_code = 500
        result = sim.api_agent_recycle_balance({'_local_memberid': '49996000'}, body({'MemberId': '900002'}))
        self.assertEqual(result['Status'], 2)
        self.assertIn('写穿', result['Data'])
        row = sim._agent_account_find(900002)
        self.assertEqual((float(row['Balance']), float(row['Amount'])), (40.0, 100.0))
        self.assertEqual(float(sim._agent_account_find(900001)['Balance']), parent_before)


if __name__ == '__main__':
    unittest.main(verbosity=2)
