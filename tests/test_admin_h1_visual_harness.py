#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""H1 管理端视觉取证 harness 静态契约回归。"""
import json, sys, unittest
from pathlib import Path
ROOT = Path('/opt/workspaces/other-project')
sys.path.insert(0, str(ROOT / 'tools'))
import h1_admin_visual_lib as h1lib


class AdminH1VisualHarnessTest(unittest.TestCase):
    def test_routes_use_shell_menu_hash_format_not_dotted_submodule(self):
        # 真实/本地菜单点击证据：报表点击后 hash 为 #!report 而非 #!report.report；
        # followbet.list 例外（菜单 href 证据）。
        for key, h, _ in h1lib.BATCH1_ROUTES:
            self.assertTrue(h.startswith('#!'), key)
            if key != 'followbet-list':
                self.assertNotIn('.', h[2:].split('?')[0], key)

    def test_probe_reads_main_document_not_only_iframes(self):
        # 管理端 shell 模块渲染在主文档 #main；只测 iframe 会全数误判为空。
        src = (ROOT / 'tools/h1_admin_visual_lib.py').read_text(encoding='utf-8')
        self.assertIn('main_text_len', src)
        self.assertIn("getElementById('main')", src.replace('"', "'"))

    def test_real_capture_has_write_endpoint_guard_and_no_secrets(self):
        src = (ROOT / 'tools/capture_real_admin_h1.py').read_text(encoding='utf-8')
        for w in ('Update', 'Create', 'Delete', 'Save', 'DoBet'):
            self.assertIn(w, src)
        self.assertIn('route.abort()', src)
        self.assertIn('rec.logout', src)
        self.assertNotIn('Aass', src)
        self.assertNotIn('DAXIN_ADMIN_PASSWORD=', src.replace("sec['DAXIN_ADMIN_PASSWORD']", ''))

    def test_local_capture_result_contract(self):
        fp = ROOT / 'capture-evidence/local-visual/admin-h1/result.json'
        if not fp.exists():
            self.skipTest('local capture not run yet')
        x = json.loads(fp.read_text(encoding='utf-8'))
        self.assertTrue(x['menu_click_proof'].get('clicked'))
        self.assertEqual(x['menu_click_proof'].get('hash_after'), '#!report')
        self.assertEqual(len(x['rows']), len(h1lib.BATCH1_ROUTES))
        self.assertTrue(all(r.get('shot') for r in x['rows']))


if __name__ == '__main__':
    unittest.main()
