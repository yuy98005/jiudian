#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""公网密码硬化矩阵：演示密码 x 仅本机直连有效；强密码全端可用；经代理 x 拒绝。"""
import os, subprocess, time, unittest, urllib.request, urllib.error, urllib.parse, json, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tests'))
sys.path.insert(0, os.path.join(ROOT, 'shared'))
import daxin_test_isolation  # noqa: F401
import sim


def free_port():
    import socket
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


def rsa_info(account, password):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import padding
    key = serialization.load_pem_private_key(
        open(os.path.join(ROOT, 'shared', 'local_rsa_private.pem'), 'rb').read(), password=None)
    plain = ('%s,%s' % (urllib.parse.quote(account), urllib.parse.quote(password))).encode('utf-8')
    return key.public_key().encrypt(plain, padding.PKCS1v15()).hex()


class PublicPasswordHardeningTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # 隔离 state 里给主号写强密码 hash（模拟共享 state 硬化后的样子）
        st = json.load(open(os.environ['DAXIN_STATE_FILE'], encoding='utf-8'))
        cls.strong = 'DaxTestStrong99!'
        for r in st['agent_accounts']:
            if int(r.get('MemberId') or 0) == 4327489:
                r['PasswordHash'] = sim._hash_local_password(cls.strong)
        json.dump(st, open(os.environ['DAXIN_STATE_FILE'], 'w'), ensure_ascii=False)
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

    def login(self, account, password, proxied=False):
        headers = {}
        if proxied:
            headers['X-Forwarded-For'] = '1.2.3.4'
            headers['X-Real-IP'] = '1.2.3.4'
        req = urllib.request.Request(self.base + '/Member/DoLogin',
                                     data=('Info=' + rsa_info(account, password)).encode(),
                                     headers=headers)
        try:
            r = urllib.request.urlopen(req, timeout=3)
            return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            return json.loads(e.read().decode())

    def test_demo_x_works_direct_localhost(self):
        obj = self.login('huiyuan1111', 'x')
        self.assertEqual(obj.get('Status'), 1, obj)

    def test_demo_x_rejected_when_proxied(self):
        obj = self.login('huiyuan1111', 'x', proxied=True)
        self.assertEqual(obj.get('Status'), 2, obj)

    def test_strong_password_works_direct(self):
        obj = self.login('huiyuan1111', self.strong)
        self.assertEqual(obj.get('Status'), 1, obj)

    def test_strong_password_works_proxied(self):
        obj = self.login('huiyuan1111', self.strong, proxied=True)
        self.assertEqual(obj.get('Status'), 1, obj)

    def test_wrong_password_rejected(self):
        obj = self.login('huiyuan1111', 'whatever-wrong')
        self.assertEqual(obj.get('Status'), 2)


if __name__ == '__main__':
    unittest.main()
