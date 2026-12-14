#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""会员端入口三页去混用回归。"""
import hashlib
import os
import unittest

from capture_reference import evidence_path, reference_path
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MEMBER = os.path.join(ROOT, 'daxin-member')
AGENT = os.path.join(ROOT, 'daxin-agent')


def data(path):
    with open(path, 'rb') as f:
        return f.read()


class MemberEntryPagesTest(unittest.TestCase):
    def test_entry_three_pages_not_byte_identical_to_agent(self):
        for name in ('entry.html', 'testspeed.html', 'login.html'):
            m = data(os.path.join(MEMBER, 'webroot', '_pages', name))
            a = data(os.path.join(AGENT, 'webroot', '_pages', name))
            self.assertNotEqual(hashlib.sha256(m).hexdigest(), hashlib.sha256(a).hexdigest(), name)

    def test_login_uses_member_shell_skin_and_versions(self):
        html = data(os.path.join(MEMBER, 'webroot', '_pages', 'login.html')).decode('utf-8')
        self.assertIn('/Styles/ai.css?v=2610191356502V9', html)
        self.assertIn('var VERSION = "2610191356502V9"', html)
        self.assertIn('/Scripts/app.js?v=2610191358542V9', html)
        self.assertNotIn('ai_middle.css', html)
        self.assertNotIn('261028135740DrM', html)

    def test_frontend_assets_are_isolated_under_e(self):
        for name in ('entry.html', 'testspeed.html'):
            html = data(os.path.join(MEMBER, 'webroot', '_pages', name)).decode('utf-8')
            self.assertIn('/e/Styles/ai_frontend.css', html, name)
            self.assertIn('/e/Scripts/App/Libs/jquery.js', html, name)
        testspeed = data(os.path.join(MEMBER, 'webroot', '_pages', 'testspeed.html')).decode('utf-8')
        self.assertIn('/e/Scripts/TestSpeedAI.js', testspeed)
        self.assertIn('f1.hy9635599andapple.com', testspeed)
        self.assertIn('b1.zjs7769535andapple.com', testspeed)



    def test_nettest_html_matches_real_capture_byte_for_byte(self):
        capture = data(str(reference_path('daxin-agent', 'capture', 'static', 'shell', 'Htmls', 'net-test.html')))
        for dirname in ('daxin-agent', 'daxin-frontend'):
            fp = os.path.join(ROOT, dirname, 'webroot', 'Htmls', 'net-test.html')
            self.assertTrue(os.path.exists(fp), fp)
            self.assertEqual(hashlib.sha256(data(fp)).hexdigest(), hashlib.sha256(capture).hexdigest(), dirname)
        member = data(os.path.join(MEMBER, 'webroot', 'Htmls', 'net-test.html')).decode('utf-8')
        self.assertIn('本地环境不测试外部参考站点', member)
        self.assertIn('Refer_Line: []', member)
        self.assertIn('/Scripts/App/Libs/jquery.js', member)
        self.assertNotIn('ajax.aspnetcdn.com', member)

    def test_agent_entry_pages_use_agent_capture_versions(self):
        testspeed = data(os.path.join(AGENT, 'webroot', '_pages', 'testspeed.html')).decode('utf-8')
        self.assertIn('ai_frontend.css?v=261028135734xU3', testspeed)
        self.assertIn('TestSpeedAI.js?v=261206063022lOo', testspeed)
        login = data(os.path.join(AGENT, 'webroot', '_pages', 'login.html')).decode('utf-8')
        self.assertIn('/Styles/ai_middle.css?v=261028135738DrM', login)
        self.assertIn('var VERSION = "261028135740DrM"', login)

    def test_required_entry_assets_exist(self):
        required = [
            'e/Scripts/App/Libs/jquery.js',
            'e/Scripts/TestSpeedAI.js',
            'e/Styles/ai_frontend.css',
            'Styles/ai.css',
            'Images/AI/front/bg_pc.jpg',
            'Images/AI/front/kai-jiang.png',
            'Images/AI/front/logo.png',
            'Images/AI/kai-jiang-line.png',
        ]
        for rel in required:
            fp = os.path.join(MEMBER, 'webroot', rel)
            self.assertTrue(os.path.exists(fp), rel)
            self.assertGreater(os.path.getsize(fp), 100, rel)

if __name__ == '__main__':
    unittest.main()
