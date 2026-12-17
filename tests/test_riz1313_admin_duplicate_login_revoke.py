#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""管理端同一公司操作员再次登录必须撤销自己的旧桥接。

桥接主体仍是公司 id 0、账号名为空。另一操作员、未标记的管理会话、
代理和会员会话保持有效。管理员目录仍报 MemberLevel=1。
"""
import importlib.util
import json
import os
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import daxin_test_isolation  # noqa: F401
import sim

from cryptography.hazmat.primitives.asymmetric import padding, rsa

ROOT = Path(__file__).resolve().parents[1]
OPERATOR_A = 'Qa1313-Operator-A'
OPERATOR_B = 'Qa1313-Operator-B'


def load_frontend_server():
    spec = importlib.util.spec_from_file_location(
        'frontend_server_riz1313', ROOT / 'daxin-frontend' / 'server.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class AdminDuplicateLoginRevokeTest(daxin_test_isolation.IsolatedSimTestCase):
    @classmethod
    def setUpClass(cls):
        cls.server_module = load_frontend_server()

    def setUp(self):
        super().setUp()
        self.assert_using_isolated_sim_files(sim)
        self.server_module.ADMIN_OPERATOR_SESSIONS.clear()
        self.addCleanup(self.server_module.ADMIN_OPERATOR_SESSIONS.clear)
        rows = [
            {'MemberId': 9101313, 'Account': OPERATOR_A,
             'PasswordHash': sim._hash_local_password('x')},
            {'MemberId': 9101314, 'Account': OPERATOR_B,
             'PasswordHash': sim._hash_local_password('x')},
        ]
        sim._save_json(sim.STATE_FILE, {
            'credit_reset_day': __import__('time').strftime('%Y%m%d'),
            'operators': [dict(row) for row in rows],
            'company_operators': [dict(row) for row in rows],
            'operator_seed_version': sim._OPERATOR_SEED_VERSION,
            'member_sessions': {},
        })
        sim._save_json(sim.BETS_FILE, [])
        self.addCleanup(os.environ.pop, 'DAXIN_SESSION_BRIDGE_SECRET', None)
        os.environ['DAXIN_SESSION_BRIDGE_SECRET'] = 'riz1313-admin-revoke-secret'
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        previous = sim._RSA_PRIV
        sim._RSA_PRIV = self.key
        self.addCleanup(setattr, sim, '_RSA_PRIV', previous)
        self.httpd = ThreadingHTTPServer(('127.0.0.1', 0), self.server_module.Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        self.base = 'http://127.0.0.1:%d' % self.httpd.server_address[1]

    def encrypt(self, account):
        return self.key.public_key().encrypt(
            ('%s,x' % account).encode(), padding.PKCS1v15()).hex()

    def login(self, account):
        body = urlencode({'Info': self.encrypt(account)}).encode()
        with urlopen(Request(self.base + '/Member/DoLogin', data=body)) as response:
            payload = json.loads(response.read().decode('utf-8'))
            cookies = [value for key, value in response.headers.items()
                       if key.lower() == 'set-cookie']
        self.assertEqual(payload.get('Status'), 1)
        self.assertNotIn('_local_operator', payload)
        self.assertNotIn('_local_operator_account', payload)
        bridge = next((value.split(';', 1)[0] for value in cookies
                       if value.startswith('daxin_go_session=')), '')
        self.assertTrue(bridge)
        raw = bridge.split('=', 1)[1]
        parts = raw.split('.')
        self.assertEqual(parts[0], '0')
        self.assertEqual(parts[1], '')
        self.assertEqual(parts[3], 'admin')
        return raw, parts[4]

    def shell_account(self, bridge):
        _, html = self.read('/App/Index', 'daxin_go_session=' + bridge)
        return html.split('Account: "', 1)[1].split('"', 1)[0]

    def read(self, path, cookie):
        with urlopen(Request(self.base + path, headers={'Cookie': cookie})) as response:
            return response.headers, response.read().decode('utf-8')

    def test_same_operator_relogin_revokes_only_that_bridge(self):
        member_sid = sim.session_create(8801313, 'member')
        agent_sid = sim.session_create(8801314, 'agent')
        untagged_sid = sim.session_create(0, 'admin')
        first, first_sid = self.login(OPERATOR_A)
        other, other_sid = self.login(OPERATOR_B)
        second, second_sid = self.login(OPERATOR_A.lower())

        self.assertNotEqual(first_sid, second_sid)
        self.assertFalse(sim.session_active(first_sid, 0))
        self.assertEqual(
            sim.state_snapshot()['member_sessions'][first_sid].get('RevokeReason'), '重复登录')
        self.assertTrue(sim.session_active(second_sid, 0))
        self.assertTrue(sim.session_active(other_sid, 0))
        self.assertTrue(sim.session_active(untagged_sid, 0))
        self.assertTrue(sim.session_active(member_sid, 8801313))
        self.assertTrue(sim.session_active(agent_sid, 8801314))
        self.assertEqual(self.shell_account(first), 'cat6666')
        self.assertEqual(self.shell_account(second), OPERATOR_A)
        self.assertEqual(self.shell_account(other), OPERATOR_B)

        listed = sim.handle('/Operator/GetOperatorList', {'status': ['0']}, {}, end='admin')
        self.assertEqual(listed['Status'], 1)
        self.assertEqual(listed['Data']['MemberLevel'], 1)
        accounts = sorted(row['Account'] for row in listed['Data']['Data'])
        self.assertEqual(accounts, [OPERATOR_A, OPERATOR_B])


if __name__ == '__main__':
    unittest.main(verbosity=2)
