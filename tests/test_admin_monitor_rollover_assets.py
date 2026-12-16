#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""管理端即时注单换期重载资产守卫。

真实管理端与代理端在 2e54297 时同源同字节；换期重载 `GetPageInit` 只回放页面参数，
不带当前盘口/实虚货选择。曾因 9f70c75/b0b5eea 注入 handicapId/statMoney 偏离真实契约，
此守卫要求管理端资源保持真实字节，防止再次注入。
"""
import hashlib
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADMIN = ROOT / 'daxin-frontend' / 'webroot' / 'g' / 'Scripts'
AGENT = ROOT / 'daxin-agent' / 'webroot' / 'g' / 'Scripts'
ASSETS = ('Monitor/monitor.js', 'module.js')


def sha(fp):
    return hashlib.sha256(Path(fp).read_bytes()).hexdigest()


class AdminMonitorRolloverAssetsTest(unittest.TestCase):
    def test_admin_monitor_assets_match_real_agent_bytes(self):
        for rel in ASSETS:
            self.assertEqual(sha(ADMIN / rel), sha(AGENT / rel), rel)

    def test_refresh_page_replays_page_param_without_filter_injection(self):
        source = (ADMIN / 'Monitor' / 'monitor.js').read_text(encoding='utf-8-sig')
        body = re.search(r'Monitor\.prototype\.doRefreshPage = function[\s\S]*?\n    \};', source)[0]
        self.assertIn('data: params,', body)
        self.assertNotRegex(body, r'handicapId|statMoney')

    def test_packed_module_keeps_uninjected_refresh_data(self):
        source = (ADMIN / 'module.js').read_text(encoding='utf-8-sig')
        self.assertIn('url:"/Monitor/GetPageInit",data:t,', source)
        self.assertNotIn('handicapId:this.handicap.val(),statMoney', source)


if __name__ == '__main__':
    unittest.main()
