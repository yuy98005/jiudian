#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""标准 404 HTML 误存成静态资源时，本地不得再以 200 返回。"""
import hashlib
import os
import subprocess
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

import daxin_test_isolation
import session_cookie_helper  # noqa: F401
ROOT = Path('/opt/workspaces/other-project')


class Static404PlaceholderTest(unittest.TestCase):
    def run_server_case(self, dirname, port, path):
        log = open('/opt/ops/tmp/test-static-404-%s.log' % dirname, 'wb')
        proc = subprocess.Popen(
            ['python3', 'server.py'],
            cwd=str(ROOT / dirname),
            env=dict(os.environ, PORT=str(port)),
            stdout=log, stderr=subprocess.STDOUT,
        )
        try:
            base = 'http://127.0.0.1:%d' % port
            for _ in range(40):
                try:
                    urllib.request.urlopen(base + '/App/Index', timeout=0.3).read(1)
                    break
                except Exception:
                    time.sleep(0.1)
            else:
                self.fail('%s test server did not start' % dirname)

            try:
                _ck = session_cookie_helper.session_cookie('member' if dirname == 'daxin-member' else 'agent')
                urllib.request.urlopen(urllib.request.Request(base + path, headers={'Cookie': _ck}), timeout=2)
                self.fail('%s %s unexpectedly returned 200' % (dirname, path))
            except urllib.error.HTTPError as e:
                self.assertEqual(e.code, 404, '%s %s got %s' % (dirname, path, e.code))
                return e.read()
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill(); proc.wait()
            log.close()


    def run_server_ok(self, dirname, port, path, size):
        log = open('/opt/ops/tmp/test-static-ok-%s.log' % dirname, 'wb')
        proc = subprocess.Popen(
            ['python3', 'server.py'], cwd=str(ROOT / dirname),
            env=dict(os.environ, PORT=str(port)), stdout=log, stderr=subprocess.STDOUT,
        )
        try:
            base = 'http://127.0.0.1:%d' % port
            for _ in range(40):
                try:
                    urllib.request.urlopen(base + '/App/Index', timeout=0.3).read(1)
                    break
                except Exception:
                    time.sleep(0.1)
            else:
                self.fail('%s test server did not start' % dirname)
            _ck = session_cookie_helper.session_cookie('member' if dirname == 'daxin-member' else 'agent')
            body = urllib.request.urlopen(urllib.request.Request(base + path, headers={'Cookie': _ck}), timeout=2).read()
            self.assertEqual(len(body), size, '%s %s' % (dirname, path))
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill(); proc.wait()
            log.close()

    def test_member_shell_fake_bline_returns_404(self):
        self.run_server_case('daxin-member', daxin_test_isolation.free_port(), '/Images/Default/bline.png')

    def test_agent_real_ai_icon_returns_200(self):
        # 早期误存的 934 字节 404 HTML 已用真实 285 字节 PNG 证据替换。
        self.run_server_ok('daxin-agent', daxin_test_isolation.free_port(), '/Images/AI/ico_good.png', 285)

    def test_admin_fake_ai_icon_returns_404(self):
        self.run_server_case('daxin-frontend', daxin_test_isolation.free_port(), '/Images/AI/ico_good.png')

    def test_agent_account_add_edit_return_exact_upstream_404(self):
        for path in ('/Htmls/Account/add.html', '/Htmls/Account/edit.html', '/g/Htmls/Report/betpackagelist.html', '/g/Htmls/Monitor/zongh.html'):
            body = self.run_server_case('daxin-agent', daxin_test_isolation.free_port(), path)
            self.assertEqual(len(body), 934, path)
            self.assertEqual(hashlib.sha256(body).hexdigest(), '80336972220ab12c30531bf3c2141dd7f03c4a39d3a342136cd735a6a0e19da1', path)

    def test_member_upstream_404_templates_return_exact_body(self):
        for path in ('/g/Htmls/Bet/betpackagelist.html', '/g/Htmls/Bet/betprint.html'):
            body = self.run_server_case('daxin-member', daxin_test_isolation.free_port(), path)
            self.assertEqual(len(body), 934, path)
            self.assertEqual(hashlib.sha256(body).hexdigest(), '80336972220ab12c30531bf3c2141dd7f03c4a39d3a342136cd735a6a0e19da1', path)

    def test_agent_oddschange_marquee_matches_real_404_all_games(self):
        body = self.run_server_case('daxin-agent', daxin_test_isolation.free_port(), '/SystemLog/GetOddsChangeMarquee?isLatest=0')
        self.assertEqual(len(body), 934)
        self.assertEqual(hashlib.sha256(body).hexdigest(), '80336972220ab12c30531bf3c2141dd7f03c4a39d3a342136cd735a6a0e19da1')


if __name__ == '__main__':
    unittest.main()
