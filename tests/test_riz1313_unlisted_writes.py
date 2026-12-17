#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""未列入契约的 POST 不得回业务成功包。

已支持业务和 S6 子路径保持成功。代理空表单在未设且未跳过安全码时仍返回 8。
未知报表 GET 保持 sim 原有回退；审计里的 404 由 Go 未注册路由负责。
"""
import importlib.util
import json
import os
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import daxin_test_isolation  # noqa: F401
import sim
from cryptography.hazmat.primitives.asymmetric import padding

ROOT = Path(__file__).resolve().parents[1]
BRIDGE_SECRET = 'riz1313-unlisted-write-bridge'
OPERATOR_A = 'Qa1313-Write'
UNSUPPORTED_WRITE = {'Status': 2, 'Data': '不支持此操作'}


def load_server(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def encrypt_login(account, password='x'):
    plain = ('%s,%s' % (urllib.parse.quote(account), urllib.parse.quote(password))).encode('utf-8')
    return sim._rsa_private_key().public_key().encrypt(plain, padding.PKCS1v15()).hex()


def file_bytes(path):
    with open(path, 'rb') as handle:
        return handle.read()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


OPENER = urllib.request.build_opener(NoRedirect)


def set_cookie_values(message):
    values = message.get_all('Set-Cookie') if hasattr(message, 'get_all') else None
    if values:
        return values
    return [value for key, value in message.items() if key.lower() == 'set-cookie']


def request(base, path, method='GET', cookie='', data=None):
    headers = {}
    if cookie:
        headers['Cookie'] = cookie
    if method == 'POST' and data is None:
        data = b''
    req = urllib.request.Request(base + path, data=data, headers=headers, method=method)
    try:
        with OPENER.open(req, timeout=5) as response:
            return response.status, set_cookie_values(response.headers), response.read()
    except urllib.error.HTTPError as err:
        return err.code, set_cookie_values(err.headers), err.read()


def cookie_header(set_cookies):
    return '; '.join(value.split(';', 1)[0] for value in set_cookies)


class ServerFixture:
    def __init__(self, module):
        self.module = module
        self.httpd = ThreadingHTTPServer(('127.0.0.1', 0), module.Handler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.base = 'http://127.0.0.1:%d' % self.httpd.server_address[1]

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


class UnlistedWriteTest(daxin_test_isolation.IsolatedSimTestCase):
    @classmethod
    def setUpClass(cls):
        os.environ['DAXIN_SESSION_BRIDGE_SECRET'] = BRIDGE_SECRET
        cls.servers = {
            'admin': ServerFixture(load_server('frontend_server_riz1313_write', 'daxin-frontend/server.py')),
            'agent': ServerFixture(load_server('agent_server_riz1313_write', 'daxin-agent/server.py')),
            'member': ServerFixture(load_server('member_server_riz1313_write', 'daxin-member/server.py')),
        }

    @classmethod
    def tearDownClass(cls):
        for fixture in cls.servers.values():
            fixture.close()
        os.environ.pop('DAXIN_SESSION_BRIDGE_SECRET', None)

    def setUp(self):
        super().setUp()
        self.assert_using_isolated_sim_files(sim)
        password = sim._hash_local_password('x')
        state = sim.state_snapshot() or {}
        state['company_operators'] = [{
            'MemberId': 9101315, 'Account': OPERATOR_A, 'PasswordHash': password,
            'IsDisabled': False, 'IsLocked': False,
        }]
        sim._save_json(sim.STATE_FILE, state)
        sim._state()
        self.cookies = {
            'admin': self.login('admin', OPERATOR_A),
            'agent': self.login('agent', 'zzk688'),
            'member': self.login('member', 'huiyuan1111'),
        }

    def login(self, end, account):
        status, headers, body = request(
            self.servers[end].base, '/Member/DoLogin', 'POST',
            data=urllib.parse.urlencode({'Info': encrypt_login(account)}).encode('utf-8'))
        payload = json.loads(body.decode('utf-8'))
        self.assertEqual(payload.get('Status'), 1, (end, status, payload))
        return cookie_header(headers)

    def test_unlisted_posts_are_explicit_failures_and_do_not_write_state(self):
        for end, fixture in self.servers.items():
            for prefix in ('', '/(S(synthetic))'):
                for area in ('Member', 'Monitor'):
                    path = '%s/%s/NotImplemented' % (prefix, area)
                    before_state = file_bytes(sim.STATE_FILE)
                    before_bets = file_bytes(sim.BETS_FILE)
                    status, _, body = request(fixture.base, path, 'POST', self.cookies[end])
                    payload = {}
                    try:
                        payload = json.loads(body.decode('utf-8'))
                    except ValueError:
                        payload = {}
                    app = payload.get('Status') if isinstance(payload, dict) else None
                    self.assertEqual(file_bytes(sim.STATE_FILE), before_state, path)
                    self.assertEqual(file_bytes(sim.BETS_FILE), before_bets, path)
                    self.assertNotEqual(payload, fixture.module.GENERIC_OK, (end, path, payload))
                    accepted = status in (400, 401, 403, 404, 405, 501) or (status == 200 and app in (0, 2))
                    self.assertTrue(accepted, (end, path, status, payload))
                    self.assertNotEqual(app, 1, (end, path, payload))

    def test_supported_business_and_s6_paths_still_succeed(self):
        cases = (
            ('admin', '/FollowBet/GetFollowBetList', 'Details'),
            ('agent', '/FollowBet/GetFollowBetList', 'Details'),
            ('member', '/FollowBet/GetFollowBetList', 'Details'),
            ('member', '/WayBet/List', 'Settings'),
            ('admin', '/Member/GetLoginLog', 'Data'),
            ('agent', '/Member/GetLoginLog', 'Data'),
            ('member', '/Member/GetLoginLog', 'Data'),
            ('admin', '/(S(synthetic))/FollowBet/GetFollowBetList', 'Details'),
            ('member', '/(S(synthetic))/WayBet/List', 'Settings'),
        )
        for end, path, key in cases:
            status, _, body = request(self.servers[end].base, path, 'POST', self.cookies[end])
            payload = json.loads(body.decode('utf-8'))
            self.assertEqual(status, 200, (end, path, payload))
            self.assertEqual(payload.get('Status'), 1, (end, path, payload))
            self.assertIsInstance(payload.get('Data'), dict, (end, path, payload))
            self.assertIn(key, payload['Data'], (end, path, payload))
            self.assertNotEqual(payload, UNSUPPORTED_WRITE)

    def test_unknown_report_get_keeps_existing_sim_fallback(self):
        for end, fixture in self.servers.items():
            for path in ('/Report/NotImplemented', '/(S(synthetic))/Report/NotImplemented'):
                before_state = file_bytes(sim.STATE_FILE)
                before_bets = file_bytes(sim.BETS_FILE)
                status, _, body = request(fixture.base, path, 'GET', self.cookies[end])
                payload = json.loads(body.decode('utf-8'))
                self.assertEqual(status, 200, (end, path, payload))
                self.assertEqual(payload.get('Status'), 1, (end, path, payload))
                self.assertEqual(file_bytes(sim.STATE_FILE), before_state, path)
                self.assertEqual(file_bytes(sim.BETS_FILE), before_bets, path)

    def test_agent_empty_dosavedraw_without_safe_code_stays_8(self):
        row = dict(sim._agent_account_find(4327465))
        original = dict(row)
        row['IsSafeCode'] = False
        row['SafeCodeSkipped'] = False
        row.pop('SafeCodeHash', None)
        sim._agent_account_replace(row)
        self.addCleanup(lambda: sim._agent_account_replace(original))
        sim._state()
        before_state = file_bytes(sim.STATE_FILE)
        before_bets = file_bytes(sim.BETS_FILE)
        result = sim.handle('/Member/DoSaveDraw', {'_local_memberid': ['4327465']}, {}, end='agent')
        self.assertEqual(result, {'Status': 8, 'Data': ''})
        self.assertEqual(file_bytes(sim.STATE_FILE), before_state)
        self.assertEqual(file_bytes(sim.BETS_FILE), before_bets)


if __name__ == '__main__':
    unittest.main()
