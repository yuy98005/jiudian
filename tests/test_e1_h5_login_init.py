#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E1：会员 H5 真实登录/初始化链回归。

覆盖：GetLoginNonce、严格 DoLogin、错误凭据拒绝、登录会话、初始化守卫、
H5 App 游戏列表/Token/SID、游戏 iframe 独立 game_sid 形状。
"""
import http.client
import json
import os
import re
import subprocess
import time
import unittest
import urllib.parse
import urllib.request
from pathlib import Path

import daxin_test_isolation  # noqa: F401
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding

ROOT = Path('/opt/workspaces/other-project')
PORT = daxin_test_isolation.free_port()
BASE = 'http://127.0.0.1:%d' % PORT
MEMBER_ID = 4327489


def rsa_info(account, password):
    key = serialization.load_pem_private_key(
        open('/opt/workspaces/other-project/shared/local_rsa_private.pem', 'rb').read(), password=None)
    plain = ('%s,%s' % (urllib.parse.quote(account), urllib.parse.quote(password))).encode('utf-8')
    return key.public_key().encrypt(plain, padding.PKCS1v15()).hex()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


NO_REDIRECT_OPENER = urllib.request.build_opener(NoRedirect)


def raw_req(path, method='GET', body=None, cookie=None):
    conn = http.client.HTTPConnection('127.0.0.1', PORT, timeout=3)
    headers = {}
    if cookie:
        headers['Cookie'] = cookie
    if isinstance(body, str):
        body = body.encode('utf-8')
    if body is not None:
        headers['Content-Type'] = 'application/x-www-form-urlencoded; charset=UTF-8'
    conn.request(method, path, body=body, headers=headers)
    resp = conn.getresponse()
    data = resp.read()
    out = (resp.status, dict(resp.getheaders()), data)
    conn.close()
    return out


def post_dologin(account, password, cookie=None):
    info = rsa_info(account, password)
    return raw_req('/H5/Member/DoLogin', 'POST', 'Info=' + info, cookie=cookie)


def load_state():
    return json.load(open(os.environ['DAXIN_STATE_FILE'], encoding='utf-8'))


def save_state(st):
    with open(os.environ['DAXIN_STATE_FILE'], 'w', encoding='utf-8') as f:
        json.dump(st, f, ensure_ascii=False, indent=2)


def set_member_flags(**flags):
    st = load_state()
    for row in st['agent_accounts']:
        if int(row.get('MemberId') or 0) == MEMBER_ID:
            row.update(flags)
    save_state(st)


class H5LoginInitTest(unittest.TestCase):
    proc = None
    log = None

    @classmethod
    def setUpClass(cls):
        cls.log = open('/opt/ops/tmp/test-e1-h5-login-init.log', 'wb')
        cls.proc = subprocess.Popen(['python3', 'server.py'], cwd=str(ROOT / 'daxin-member'),
                                    env=dict(os.environ, PORT=str(PORT)), stdout=cls.log, stderr=subprocess.STDOUT)
        for _ in range(60):
            try:
                urllib.request.urlopen(BASE + '/H5/Member/Login', timeout=0.3).read(1)
                return
            except Exception:
                time.sleep(0.1)
        raise RuntimeError('server did not start')

    @classmethod
    def tearDownClass(cls):
        if cls.proc:
            cls.proc.terminate()
            try:
                cls.proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                cls.proc.kill(); cls.proc.wait()
        if cls.log:
            cls.log.close()

    def login_cookie(self):
        status, headers, data = post_dologin('huiyuan1111', 'x')
        self.assertEqual(status, 200)
        obj = json.loads(data.decode('utf-8'))
        self.assertEqual(obj, {'Status': 1, 'Data': None})
        cookie = headers.get('Set-Cookie', '')
        self.assertRegex(cookie, r'daxin_agent_memberid=%d\.\d+\.[0-9a-f]{32}\.[0-9a-f]{64}' % MEMBER_ID)
        return cookie.split(';', 1)[0]

    def test_01_nonce_and_strict_dologin(self):
        status, headers, data = raw_req('/H5/Member/GetLoginNonce')
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(data.decode('utf-8')), {'Status': 1, 'Data': ''})

        status, headers, data = raw_req('/H5/Member/DoLogin', 'POST', 'Info=x')
        self.assertEqual(status, 200)
        obj = json.loads(data.decode('utf-8'))
        self.assertEqual(obj['Status'], 2)
        self.assertEqual(obj['Data'], '加密参数错误')
        self.assertNotIn('Set-Cookie', headers)

        status, headers, data = post_dologin('huiyuan1111', 'wrong-password')
        obj = json.loads(data.decode('utf-8'))
        self.assertEqual(obj['Status'], 2)
        self.assertIn('用户名或密码不正确', obj['Data'])
        self.assertNotIn('Set-Cookie', headers)

        cookie = self.login_cookie()
        self.assertTrue(cookie)

    def test_02_unauthenticated_and_initialized_chain(self):
        # 未登录访问 App/游戏跳转：服务端直接拒绝到 H5 登录页，而不是返回初始化 shell。
        for path in ('/H5/App/Index', '/Company/RedirectToGame/?device=1&GameId=2001'):
            status, headers, data = raw_req(path)
            self.assertEqual(status, 302, path)
            self.assertEqual(headers.get('Location'), '/H5/Member/Login')

        cookie = self.login_cookie()
        status, headers, data = raw_req('/H5/Member/GetAgreement', cookie=cookie)
        self.assertEqual(status, 200)
        text = data.decode('utf-8')
        self.assertIn('/Member/AcceptAgreement', text)
        self.assertIn('var latestNotices', text)

        status, headers, data = raw_req('/H5/App/Index', cookie=cookie)
        self.assertEqual(status, 200)
        html = data.decode('utf-8')
        self.assertIn('/_h5_assets/common/Scripts/bundle.js', html)
        self.assertRegex(html, r'var SID = "\(S\([a-z0-9]{24}\)\)"')
        self.assertRegex(html, r'Global\.TOKEN = "[0-9A-F]{224}"')
        m = re.search(r'Global\.ENABLE_GAMES = (\[.*?\]);', html, re.S)
        self.assertIsNotNone(m)
        games = json.loads(m.group(1))
        self.assertEqual([x['GameId'] for x in games], [2001, 2002, 2003, 2102, 2103, 2202, 2203, 2300, 2301])
        self.assertEqual([x['Sort'] for x in games], [2, 3, 4, 7, 8, 16, 17, 21, 22])
        self.assertTrue(all(x['BalanceGroup'] == 1 for x in games))
        bundle = (ROOT / 'daxin-member/webroot/_h5_assets/common/Scripts/bundle.js').read_text(encoding='utf-8')
        self.assertIn('contentWindow.Global.GameId', bundle)
        self.assertIn('contentWindow.SID', bundle)
        self.assertIn('SessionId=', bundle)

        status, headers, data = raw_req('/Company/RedirectToGame/?device=1&GameId=2300', cookie=cookie)
        self.assertEqual(status, 200)
        game_html = data.decode('utf-8')
        self.assertIn('/_h5_assets/type4/Scripts/bundle.js', game_html)
        outer_sid = re.search(r'var SID = "(\(S\([a-z0-9]{24}\)\))"', html).group(1)
        inner_sid = re.search(r'var SID = "/" \+ "(\(S\([a-z0-9]{24}\)\))"', game_html).group(1)
        self.assertNotEqual(inner_sid, outer_sid)
        self.assertIn('ENABLE_GAMES :parent.Global.ENABLE_GAMES', game_html)

    def test_03_incomplete_initialization_rejected(self):
        cookie = self.login_cookie()
        try:
            set_member_flags(AgreementDone=False)
            status, headers, data = raw_req('/H5/App/Index', cookie=cookie)
            self.assertEqual(status, 302)
            self.assertEqual(headers.get('Location'), '/H5/Member/GetAgreement')
            status, headers, data = raw_req('/H5/Member/GetAgreement', cookie=cookie)
            self.assertEqual(status, 200)

            set_member_flags(AgreementDone=True, OtpDone=False)
            for path in ('/H5/Member/GetAgreement', '/H5/App/Index'):
                status, headers, data = raw_req(path, cookie=cookie)
                self.assertEqual(status, 302, path)
                self.assertEqual(headers.get('Location'), '/Member/BindOtp')

            set_member_flags(OtpDone=True, CustomDone=False)
            status, headers, data = raw_req('/H5/App/Index', cookie=cookie)
            self.assertEqual(status, 302)
            self.assertEqual(headers.get('Location'), '/Member/ChangeCustomAccount')
        finally:
            set_member_flags(OtpDone=True, AgreementDone=True, CustomDone=True)


if __name__ == '__main__':
    unittest.main()
