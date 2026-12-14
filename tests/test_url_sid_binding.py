#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""URL SID 真绑定矩阵：随机会话绑定、cookieless 认证、每游戏独立、登出失效。"""
import os, subprocess, time, unittest, urllib.request, urllib.error, urllib.parse, json, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tests'))
sys.path.insert(0, os.path.join(ROOT, 'shared'))
import daxin_test_isolation  # noqa: F401
import entry_security, sim


def free_port():
    import socket
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def rsa_login(base):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import padding
    key = serialization.load_pem_private_key(
        open(os.path.join(ROOT, 'shared', 'local_rsa_private.pem'), 'rb').read(), password=None)
    plain = ('%s,%s' % (urllib.parse.quote('huiyuan1111'), urllib.parse.quote('x'))).encode('utf-8')
    info = key.public_key().encrypt(plain, padding.PKCS1v15()).hex()
    req = urllib.request.Request(base + '/Member/DoLogin', data=('Info=' + info).encode())
    r = urllib.request.urlopen(req, timeout=3)
    obj = json.loads(r.read().decode())
    assert obj.get('Status') == 1, obj
    return r.headers.get('Set-Cookie', '')


class UrlSidBindingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = free_port()
        cls.proc = subprocess.Popen(['python3', os.path.join(ROOT, 'daxin-member', 'server.py')],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    env=dict(os.environ, PORT=str(cls.port)))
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

    def probe(self, path):
        op = urllib.request.build_opener(NoRedirect)
        try:
            return op.open(urllib.request.Request(self.base + path), timeout=3).status
        except urllib.error.HTTPError as e:
            return e.code

    def test_url_sid_random_per_session_and_per_game(self):
        row = sim._agent_account_by_login('huiyuan1111')
        mid = row['MemberId']
        rsa_login(self.base)
        main1 = sim.session_url_sid(mid, 0)
        g1 = sim.session_url_sid(mid, 2001)
        g2 = sim.session_url_sid(mid, 2102)
        self.assertEqual(len(main1), 24)
        self.assertNotEqual(main1, g1, '游戏 iframe SID 应与外层不同（真实证据）')
        self.assertNotEqual(g1, g2)
        self.assertEqual(g1, sim.session_url_sid(mid, 2001), '同会话同游戏 SID 稳定')
        # 重复登录（踢旧会话）后 SID 全部更换
        rsa_login(self.base)
        self.assertNotEqual(main1, sim.session_url_sid(mid, 0), '新会话 SID 必须随机更换')

    def test_url_sid_alone_authenticates_cookieless(self):
        row = sim._agent_account_by_login('huiyuan1111')
        mid = row['MemberId']
        rsa_login(self.base)
        sid = sim.session_url_sid(mid, 0)
        # 纯 URL SID 无 cookie 可访问（ASP.NET cookieless 语义）
        self.assertEqual(self.probe('/(S(%s))/App/Index' % sid), 200)
        # 伪造 SID 不行
        self.assertEqual(self.probe('/(S(%s))/App/Index' % ('0' * 24)), 302)

    def test_logout_kills_url_sid(self):
        row = sim._agent_account_by_login('huiyuan1111')
        mid = row['MemberId']
        setcookie = rsa_login(self.base)
        sid = sim.session_url_sid(mid, 0)
        self.assertEqual(self.probe('/(S(%s))/App/Index' % sid), 200)
        cookie_val = setcookie.split('daxin_agent_memberid=', 1)[-1].split(';')[0]
        req = urllib.request.Request(self.base + '/Member/Logout', data=b'',
                                     headers={'Cookie': 'daxin_agent_memberid=' + cookie_val})
        urllib.request.urlopen(req, timeout=3)
        self.assertEqual(self.probe('/(S(%s))/App/Index' % sid), 302, '登出后 URL SID 必须失效')
        self.assertEqual(sim.session_member_by_url_sid(sid), 0)


if __name__ == '__main__':
    unittest.main()
