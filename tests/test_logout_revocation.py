#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""真登出矩阵：登出撤销服务端会话、清 cookie、IsOnline 回 false；重复登录踢旧会话。"""
import os, subprocess, time, unittest, urllib.request, urllib.error, urllib.parse, http.cookiejar, json, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tests'))
sys.path.insert(0, os.path.join(ROOT, 'shared'))
import daxin_test_isolation  # noqa: F401
import entry_security, sim
from secrets import token_hex
from unittest.mock import patch


def free_port():
    import socket
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


class LogoutRevocationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bridge_secret = (os.environ['DAXIN_SESSION_BRIDGE_SECRET']
                             if os.environ.get('DAXIN_TEST_BRIDGE_GO_PORT') else token_hex())
        cls.port = free_port()
        cls.proc = subprocess.Popen(['python3', os.path.join(ROOT, 'daxin-member', 'server.py')],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    env=dict(os.environ, PORT=str(cls.port), DAXIN_SESSION_BRIDGE_SECRET=cls.bridge_secret))
        cls.base = 'http://127.0.0.1:%d' % cls.port
        for _ in range(50):
            try:
                urllib.request.urlopen(cls.base + '/', timeout=.5)
                break
            except Exception:
                time.sleep(.1)
        else:
            raise RuntimeError('server not ready')

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        try:
            cls.proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            cls.proc.kill()

    def login(self):
        """真实登录流程（RSA Info），返回 (cookie值, session_id, member_id)。"""
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import padding
        key = serialization.load_pem_private_key(
            open(os.path.join(ROOT, 'shared', 'local_rsa_private.pem'), 'rb').read(), password=None)
        plain = ('%s,%s' % (urllib.parse.quote('huiyuan1111'), urllib.parse.quote('x'))).encode('utf-8')
        info = key.public_key().encrypt(plain, padding.PKCS1v15()).hex()
        cj = http.cookiejar.CookieJar()
        op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj), NoRedirect)
        req = urllib.request.Request(self.base + '/Member/DoLogin', data=('Info=' + info).encode())
        r = op.open(req, timeout=3)
        obj = json.loads(r.read().decode())
        if obj.get('Status') != 1:
            return '', '', 0
        cookies = {c.name: c.value for c in cj}
        raw = cookies.get('daxin_agent_memberid', '')
        with patch.dict(os.environ, DAXIN_SESSION_BRIDGE_SECRET=self.bridge_secret):
            mid, sid = entry_security.parse_member_session(raw)
        bridge = cookies.get('daxin_go_session', '')
        self.assertTrue(bridge.split('.')[3:5] == ['member', sid], 'bridge must bind the same session')
        self.assertEqual(sim.state_snapshot()['member_sessions'][sid]['Issuer'], 'member')
        self.bridge = bridge
        return raw, sid, mid

    def probe_index(self, cookie):
        req = urllib.request.Request(self.base + '/App/Index')
        if cookie:
            req.add_header('Cookie', 'daxin_agent_memberid=' + cookie)
        op = urllib.request.build_opener(NoRedirect)
        try:
            return op.open(req, timeout=3).status
        except urllib.error.HTTPError as e:
            return e.code

    def test_login_issuing_session_cookie_and_logout_revokes(self):
        raw, sid, mid = self.login()
        self.assertTrue(raw, '登录必须成功签发 cookie')
        self.assertTrue(sid, 'cookie 应嵌入 session id')
        self.assertEqual(self.probe_index(raw), 200)
        # 登出
        op = urllib.request.build_opener(NoRedirect)
        req = urllib.request.Request(self.base + '/Member/Logout',
                                     data=b'', headers={'Cookie': 'daxin_agent_memberid=' + raw})
        r = op.open(req, timeout=3)
        self.assertIn('daxin_agent_memberid=;', r.headers.get('Set-Cookie', ''), '登出应清 cookie')
        self.assertTrue(any(h.startswith('daxin_go_session=;') for h in r.headers.get_all('Set-Cookie')))
        # 旧 cookie 立即失效
        self.assertEqual(self.probe_index(raw), 302)
        self.assertFalse(sim.session_active(sid, mid))
        row = sim._agent_account_find(mid)
        self.assertFalse(bool(row.get('IsOnline')), '登出后 IsOnline 应回 false')

    def test_logout_with_only_bridge_cookie_revokes_session(self):
        _, sid, mid = self.login()
        req = urllib.request.Request(self.base + '/Member/Logout',
                                     data=b'', headers={'Cookie': 'daxin_go_session=' + self.bridge})
        with urllib.request.urlopen(req, timeout=3) as response:
            self.assertEqual(json.load(response)['Status'], 1)
        self.assertFalse(sim.session_active(sid, mid))

    def test_isolated_go_history_after_logout(self):
        go = os.environ.get('DAXIN_TEST_BRIDGE_GO_PORT')
        if not go:
            self.skipTest('requires isolated Go sharing the test snapshot')

        def history(cookie):
            req = urllib.request.Request('http://127.0.0.1:%d/api/bet/history' % int(go),
                                         headers={'Cookie': 'daxin_go_session=' + cookie})
            try:
                with urllib.request.urlopen(req, timeout=3) as response:
                    return response.status
            except urllib.error.HTTPError as err:
                return err.code

        raw, _, _ = self.login()
        old = self.bridge
        self.assertEqual(history(old), 200)
        req = urllib.request.Request(self.base + '/Member/Logout', data=b'',
                                     headers={'Cookie': 'daxin_agent_memberid=' + raw})
        with urllib.request.urlopen(req, timeout=3) as response:
            self.assertEqual(json.load(response)['Status'], 1)
        self.assertEqual(history(old), 401)
        self.login()
        self.assertEqual(history(self.bridge), 200)
        self.assertEqual(history(old), 401)

    def test_relogin_revokes_previous_session(self):
        raw1, sid1, mid = self.login()
        raw2, sid2, _ = self.login()
        self.assertNotEqual(sid1, sid2)
        self.assertFalse(sim.session_active(sid1, mid), '重复登录应撤销旧会话')
        self.assertTrue(sim.session_active(sid2, mid))
        self.assertEqual(self.probe_index(raw1), 302)
        self.assertEqual(self.probe_index(raw2), 200)


if __name__ == '__main__':
    unittest.main()
