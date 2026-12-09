#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""H5 静态资产、页面路由和游戏分型回归。"""
import json
import os
import subprocess
import time
import unittest
import urllib.request
from pathlib import Path

import daxin_test_isolation  # noqa: F401
ROOT = Path('/opt/workspaces/other-project')
PORT = daxin_test_isolation.free_port()


class H5AssetsTest(unittest.TestCase):
    def test_h5_assets_exist(self):
        web = ROOT / 'daxin-member/webroot'
        for rel in (
            'Areas/H5/Scripts/Libs/vue.min.js',
            'Areas/H5/Scripts/Libs/vant.min.js',
            'Areas/H5/Scripts/Libs/vant-icon-6ae417.woff2',
            'Areas/H5/Styles/app.css',
            '_h5_assets/common/Scripts/bundle.js',
            '_h5_assets/type1/Scripts/bundle.js',
            '_h5_assets/type2/Scripts/bundle.js',
            '_h5_assets/type3/Scripts/bundle.js',
            '_h5_assets/type4/Scripts/bundle.js',
            '_pages/h5/login.html',
            '_pages/h5/agreement.html',
            '_pages/h5/index.html',
        ):
            self.assertTrue((web / rel).is_file(), rel)

    def test_h5_routes_and_type_bundle(self):
        log = open('/opt/ops/tmp/test-h5-assets.log', 'wb')
        proc = subprocess.Popen(['python3', 'server.py'], cwd=str(ROOT / 'daxin-member'),
                                env=dict(os.environ, PORT=str(PORT)), stdout=log, stderr=subprocess.STDOUT)
        try:
            base = 'http://127.0.0.1:%d' % PORT
            for _ in range(40):
                try:
                    urllib.request.urlopen(base + '/H5/Member/Login', timeout=0.3).read(1)
                    break
                except Exception:
                    time.sleep(0.1)
            else:
                self.fail('server did not start')
            login = urllib.request.urlopen(base + '/H5/Member/Login?Token=x', timeout=2).read().decode('utf-8')
            self.assertIn('登录', login)
            # H5 App/游戏链路现在有真实登录守卫；详细初始化契约由 test_e1_h5_login_init.py 覆盖。
            # 未登录时不能再用任意 Info=x mock 成功，也不能直接进入 App/游戏 shell。
            req = urllib.request.Request(base + '/H5/Member/DoLogin', data=b'Info=x', method='POST')
            data = json.loads(urllib.request.urlopen(req, timeout=2).read().decode('utf-8'))
            self.assertEqual(data['Status'], 2)
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill(); proc.wait()
            log.close()


if __name__ == '__main__':
    unittest.main()
