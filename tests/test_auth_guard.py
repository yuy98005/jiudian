#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""登录守卫矩阵：无会话/跨端/伪造/禁用 不得访问受保护页面与 API。"""
import json, os, subprocess, time, unittest, urllib.request, urllib.error, sys
from pathlib import Path
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'shared'))
import daxin_test_isolation  # noqa: F401
import entry_security, sim


def free_port():
    import socket
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


class AuthGuardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.op = urllib.request.build_opener(NoRedirect)
        cls.servers = {}
        for end in ('member', 'agent'):
            port = free_port()
            proc = subprocess.Popen(['python3', os.path.join(ROOT, 'daxin-%s' % end, 'server.py')],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    env=dict(os.environ, PORT=str(port)))
            cls.servers[end] = (port, proc)
            for _ in range(50):
                try:
                    urllib.request.urlopen('http://127.0.0.1:%d/' % port, timeout=.5)
                    break
                except Exception:
                    time.sleep(.1)
            else:
                raise RuntimeError(end + ' server not ready')
        mrow = sim._agent_account_by_login('huiyuan1111')
        arow = sim._agent_account_by_login('zzkk688888')
        cls.mid = mrow['MemberId']
        cls.mcookie = entry_security.issue_member_session(cls.mid, sim.session_create(cls.mid))
        cls.acookie = entry_security.issue_member_session(arow['MemberId'], sim.session_create(arow['MemberId']))

    @classmethod
    def tearDownClass(cls):
        for _, proc in cls.servers.values():
            proc.terminate()
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()

    def probe(self, end, path, cookie=None):
        port = self.servers[end][0]
        req = urllib.request.Request('http://127.0.0.1:%d%s' % (port, path))
        if cookie:
            req.add_header('Cookie', 'daxin_agent_memberid=' + cookie)
        try:
            r = self.op.open(req, timeout=5)
            return r.status, '-'
        except urllib.error.HTTPError as e:
            return e.code, e.headers.get('Location', '-')

    def test_pc_pages_require_login(self):
        for end, paths in (('member', ('/App/Index', '/g/App/Index?GameId=2001', '/H5/App/Index')),
                           ('agent', ('/App/Index', '/g/App/Index?GameId=2001'))):
            for p in paths:
                s, loc = self.probe(end, p)
                self.assertEqual(s, 302, (end, p))
                self.assertIn('/Login', loc)

    def test_valid_session_passes_and_cross_end_rejected(self):
        self.assertEqual(self.probe('member', '/App/Index', self.mcookie)[0], 200)
        self.assertEqual(self.probe('agent', '/App/Index', self.acookie)[0], 200)
        self.assertEqual(self.probe('member', '/App/Index', self.acookie)[0], 302)
        self.assertEqual(self.probe('agent', '/App/Index', self.mcookie)[0], 302)

    def test_disabled_account_session_invalidated(self):
        row = sim._agent_account_find(self.mid)
        row['IsDisabled'] = True
        sim._agent_account_replace(row)
        try:
            self.assertEqual(self.probe('member', '/App/Index', self.mcookie)[0], 302)
        finally:
            row['IsDisabled'] = False
            sim._agent_account_replace(row)

    def test_market_status_rejection_does_not_reset_credit_during_http_auth(self):
        path = Path(sim.STATE_FILE)
        original = path.read_bytes()
        try:
            agent_id, _ = entry_security.parse_member_session(self.acookie)
            url_sid = sim.session_url_sid(agent_id)
            state = sim._state()
            state['credit_reset_day'] = '20000101'
            port = self.servers['agent'][0]
            agent = next(r for r in state['agent_accounts'] if r['MemberId'] == agent_id)
            for disabled in (False, True):
                agent['IsDisabled'] = disabled
                sim._save_json(sim.STATE_FILE, state)
                before = path.read_bytes()
                for prefix, headers in (('', {'Cookie': 'daxin_agent_memberid=' + self.acookie}),
                                        ('/(S(%s))' % url_sid, {})):
                    req = urllib.request.Request(
                        'http://127.0.0.1:%d%s/g/Monitor/UpdateStatus' % (port, prefix),
                        data=b'isPaused=1&marketTypeIds=%5B99999%5D', headers=headers,
                    )
                    if disabled:
                        with self.assertRaises(urllib.error.HTTPError) as caught:
                            self.op.open(req, timeout=5)
                        self.assertEqual(caught.exception.code, 302)
                    else:
                        with self.op.open(req, timeout=5) as response:
                            self.assertEqual(json.load(response)['Status'], 2)
                    self.assertEqual(path.read_bytes(), before)
        finally:
            path.write_bytes(original)

    def test_public_paths_open(self):
        for end, paths in (('member', ('/', '/Member/Login', '/e/Scripts/TestSpeedAI.js')),
                           ('agent', ('/', '/Member/Login'))):
            for p in paths:
                self.assertEqual(self.probe(end, p)[0], 200, (end, p))

    def test_forged_cookie_rejected(self):
        self.assertEqual(self.probe('member', '/App/Index', '4327489')[0], 302)
        self.assertEqual(self.probe('member', '/App/Index', '4327489.9999999999.fakesig')[0], 302)

    def test_api_without_session_redirects_to_entry(self):
        s, loc = self.probe('member', '/App/DoBet')
        self.assertEqual(s, 302)
        self.assertEqual(loc, '/')


if __name__ == '__main__':
    unittest.main()
