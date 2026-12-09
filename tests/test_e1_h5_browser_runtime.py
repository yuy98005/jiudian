#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E1 浏览器运行时：真实 H5 登录页 → 协议 → 外层 shell → 内层游戏 iframe/game_sid。"""
import json
import os
import subprocess
import time
import unittest
import urllib.request
from pathlib import Path

import daxin_test_isolation  # noqa: F401
from playwright.sync_api import sync_playwright

ROOT = Path('/opt/workspaces/other-project')
PORT = daxin_test_isolation.free_port()
BASE = 'http://127.0.0.1:%d' % PORT


class H5BrowserRuntimeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.log = open('/opt/ops/tmp/test-e1-h5-browser-runtime.log', 'wb')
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
        cls.proc.terminate()
        try:
            cls.proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            cls.proc.kill(); cls.proc.wait()
        cls.log.close()

    def test_h5_login_init_runtime(self):
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
            ctx = browser.new_context(viewport={'width': 430, 'height': 900},
                                      user_agent='Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148')
            page = ctx.new_page()
            page.goto(BASE + '/H5/Member/Login?Token=localtest&device=1', wait_until='domcontentloaded')
            page.fill('input[name="account"]', 'huiyuan1111')
            page.fill('input[name="password"]', 'x')
            page.locator('#btn_submit').click()
            page.wait_for_url('**/H5/Member/GetAgreement**', timeout=10000)
            try:
                close = page.locator('.notice .btn_close')
                if close.count() and close.first.is_visible():
                    close.first.click()
            except Exception:
                pass
            page.locator('.agree_btn').first.click()
            page.wait_for_url('**/H5/App/Index**', timeout=10000)
            page.wait_for_selector('#ifr_main', timeout=10000)

            outer = page.evaluate('''() => ({
              sid: SID, sessionid: SESSIONID, token: Global.TOKEN,
              games: Global.ENABLE_GAMES.map(x => x.GameId),
              view_game: Vue.instance.view_game,
              game_url: Vue.instance.game_url
            })''')
            self.assertEqual(outer['games'], [2001, 2002, 2003, 2102, 2103, 2202, 2203, 2300, 2301])
            self.assertEqual(len(outer['token']), 224)
            self.assertIn('/Company/RedirectToGame/', outer['game_url'])
            self.assertIn('device=1', outer['game_url'])
            self.assertIn('GameId=2001', outer['game_url'])

            fr = None
            deadline = time.time() + 12
            while time.time() < deadline:
                fr = next((f for f in page.frames if f.name == 'ifr_main'), None)
                if fr:
                    try:
                        probe = fr.evaluate('''() => ({sid: (typeof SID !== 'undefined') ? SID : '', game_id: window.Global && Global.GameId, vue: !!window.Vue})''')
                    except Exception:
                        probe = None
                    if probe and probe.get('game_id') == 2001 and probe.get('vue'):
                        break
                page.wait_for_timeout(300)
            self.assertIsNotNone(fr, 'game iframe missing')
            inner = fr.evaluate('''() => ({sid: SID, game_id: Global.GameId, game_type: Global.GameType, enable_count: Global.ENABLE_GAMES.length})''')
            self.assertEqual(inner['game_id'], 2001)
            self.assertEqual(inner['game_type'], 1)
            self.assertEqual(inner['enable_count'], 9)
            self.assertTrue(inner['sid'].startswith('/(S('), inner['sid'])
            self.assertNotEqual(inner['sid'], outer['sessionid'])

            page.wait_for_timeout(1200)
            game_sid = page.evaluate('() => Vue.instance.game_sid')
            self.assertEqual(game_sid.get('2001'), inner['sid'])

            # 内层游戏真实初始化 API：MemberInfo 和带 MarketTypeIds 的 GetBetData 均应返回业务契约。
            mi = fr.evaluate('''async () => {
              const r = await fetch(SID + '/Member/MemberInfo', {headers:{'X-Requested-With':'XMLHttpRequest'}});
              return {status:r.status, json:await r.json()};
            }''')
            self.assertEqual(mi['status'], 200)
            self.assertEqual(mi['json']['Status'], 1)
            self.assertIn('Balance', mi['json']['Data'])
            bd = fr.evaluate('''async () => {
              const r = await fetch(SID + '/Bet/GetBetData?MarketTypeIds=' + encodeURIComponent('[1]'), {headers:{'X-Requested-With':'XMLHttpRequest'}});
              return {status:r.status, json:await r.json()};
            }''')
            self.assertEqual(bd['status'], 200)
            self.assertEqual(bd['json']['Status'], 1)
            self.assertIn('PeriodNo', bd['json']['Data'])
            self.assertIn('OddsDatas', bd['json']['Data'])
            ctx.close(); browser.close()


if __name__ == '__main__':
    unittest.main()
