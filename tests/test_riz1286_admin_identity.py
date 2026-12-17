"""RIZ-1286: 管理端外壳与个人资讯必须使用同一登录操作员身份。

真实站由服务端会话渲染外壳 Global.Account 与 /Member/GetPersonalSettingInfo。
本地外壳和个人资讯来自抓取快照（cat6666 / demo001），登录后必须按会话回填，
未登录时保留快照，登出后恢复快照。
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

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

ROOT = Path(__file__).resolve().parents[1]
ACCOUNT = 'qa1286-identity'
SHELL_ACCOUNT = 'cat6666'
PERSONAL_ACCOUNT = 'demo001'


def load_frontend_server():
    spec = importlib.util.spec_from_file_location('frontend_server_riz1286', ROOT / 'daxin-frontend' / 'server.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class AdminIdentityTest(daxin_test_isolation.IsolatedSimTestCase):
    @classmethod
    def setUpClass(cls):
        cls.server_module = load_frontend_server()

    def setUp(self):
        super().setUp()
        self.assert_using_isolated_sim_files(sim)
        self.server_module.ADMIN_OPERATOR_SESSIONS.clear()
        self.addCleanup(self.server_module.ADMIN_OPERATOR_SESSIONS.clear)
        row = {'MemberId': 9101286, 'Account': ACCOUNT,
               'PasswordHash': sim._hash_local_password('x')}
        # Admin DoLogin reads company_operators once the request end is admin.
        state = {'operators': [dict(row)], 'company_operators': [dict(row)],
                 'operator_seed_version': sim._OPERATOR_SEED_VERSION}
        sim._save_json(sim.STATE_FILE, state)
        self.addCleanup(os.environ.pop, 'DAXIN_SESSION_BRIDGE_SECRET', None)
        os.environ['DAXIN_SESSION_BRIDGE_SECRET'] = 'riz1286-identity-secret'
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        previous = sim._RSA_PRIV
        sim._RSA_PRIV = key
        self.addCleanup(setattr, sim, '_RSA_PRIV', previous)
        self.encrypted = key.public_key().encrypt(f'{ACCOUNT},x'.encode(), padding.PKCS1v15()).hex()
        self.httpd = ThreadingHTTPServer(('127.0.0.1', 0), self.server_module.Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        self.base = 'http://127.0.0.1:%d' % self.httpd.server_address[1]

    def read(self, path, cookie='', data=None):
        headers = {'Cookie': cookie} if cookie else {}
        body = urlencode(data).encode() if data else None
        with urlopen(Request(self.base + path, data=body, headers=headers)) as response:
            return response.headers, response.read().decode('utf-8')

    def login(self):
        headers, body = self.read('/Member/DoLogin', data={'Info': self.encrypted})
        self.assertEqual(json.loads(body)['Status'], 1)
        cookies = [value for key, value in headers.items() if key.lower() == 'set-cookie']
        bridge = next((value.split(';')[0] for value in cookies if value.startswith('daxin_go_session=')), '')
        self.assertTrue(bridge)
        return bridge

    def shell_account(self, cookie=''):
        _, html = self.read('/App/Index', cookie)
        return html.split('Account: "', 1)[1].split('"', 1)[0]

    def game_shell_account(self, cookie=''):
        _, html = self.read('/g/App/Index?GameId=2001', cookie)
        return html.split('Account: "', 1)[1].split('"', 1)[0]

    def personal_account(self, cookie=''):
        _, body = self.read('/Member/GetPersonalSettingInfo', cookie)
        payload = json.loads(body)
        self.assertEqual(payload['Status'], 1)
        return payload['Data']['Account']

    def test_login_identity_reaches_shell_and_personal_info(self):
        cookie = self.login()
        self.assertEqual(self.shell_account(cookie), ACCOUNT)
        self.assertEqual(self.game_shell_account(cookie), ACCOUNT)
        self.assertEqual(self.personal_account(cookie), ACCOUNT)

    def test_snapshot_kept_without_session(self):
        self.assertEqual(self.shell_account(), SHELL_ACCOUNT)
        self.assertEqual(self.game_shell_account(), 'mock')
        self.assertEqual(self.personal_account(), PERSONAL_ACCOUNT)

    def test_logout_drops_identity(self):
        cookie = self.login()
        self.read('/Member/Logout', cookie)
        self.assertEqual(self.shell_account(cookie), SHELL_ACCOUNT)
        self.assertEqual(self.game_shell_account(cookie), 'mock')
        self.assertEqual(self.personal_account(cookie), PERSONAL_ACCOUNT)

    def test_revoked_session_drops_identity(self):
        cookie = self.login()
        sim.session_revoke(cookie.split('=', 1)[1].split('.')[4])
        self.assertEqual(self.shell_account(cookie), SHELL_ACCOUNT)
        self.assertEqual(self.personal_account(cookie), PERSONAL_ACCOUNT)


if __name__ == '__main__':
    unittest.main()
