#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""代理游戏公开静态取证器的离线回归。"""
import importlib.util
import json
import unittest
from pathlib import Path

from capture_reference import evidence_path, reference_path
ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('fetch_static', ROOT / 'tools' / 'fetch_agent_game_public_static.py')
fetch_static = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fetch_static)


class AgentPublicStaticFetchTest(unittest.TestCase):
    def test_clean_static_path_accepts_only_static_evidence_paths(self):
        self.assertEqual(fetch_static.clean_static_path('/Scripts/app.js?v=1'), '/Scripts/app.js')
        self.assertEqual(fetch_static.clean_static_path('../Images/Default/ball-k3.png'), '/Images/Default/ball-k3.png')
        self.assertEqual(fetch_static.clean_static_path('Images/Default/ico.png#x'), '/Images/Default/ico.png')
        self.assertIsNone(fetch_static.clean_static_path('/Monitor/GetPageInit'))
        self.assertIsNone(fetch_static.clean_static_path('data:image/png;base64,abc'))
        self.assertIsNone(fetch_static.clean_static_path('/Images/../secret.png'))
        self.assertIsNone(fetch_static.clean_static_path('//cdn.example.com/Images/x.png'))

    def test_extract_refs_from_js_css_and_html(self):
        js_refs = fetch_static.extract_refs('/Scripts/app.js', b'var a="/Htmls/Setting/basic.html";var b="/Images/Default/ico.png";var api="/Member/GetMemberList";')
        self.assertIn('/Htmls/Setting/basic.html', js_refs)
        self.assertIn('/Images/Default/ico.png', js_refs)
        self.assertNotIn('/Member/GetMemberList', js_refs)

        css_refs = fetch_static.extract_refs('/Styles/default.css', b'.a{background:url(../Images/Default/ball-k3.png)}.b{background:url("/Images/Default/ico.png?x=1")}')
        self.assertEqual(css_refs, {'/Images/Default/ball-k3.png', '/Images/Default/ico.png'})

        html_refs = fetch_static.extract_refs('/Htmls/Monitor/monitor.html', b'<div>#include Monitor/guide-monitor</div>')
        self.assertEqual(html_refs, {'/Htmls/Monitor/guide-monitor.html'})

    def test_type4_core_public_refs_cover_templates_and_images(self):
        root = ROOT / 'daxin-agent' / 'webroot' / 'game-assets' / 'type4'
        refs = set()
        for rel in ('Scripts/app.js', 'Scripts/module.js', 'Styles/default.css'):
            refs |= fetch_static.extract_refs('/' + rel, (root / rel).read_bytes())
        for required in (
            '/Htmls/Setting/betlimit.html',
            '/Htmls/Setting/sell.html',
            '/Htmls/Monitor/monitor.html',
            '/Images/Default/ball-k3.png',
            '/Images/Default/ball-sb.png',
        ):
            self.assertIn(required, refs)
        self.assertFalse(any(x.startswith('/Member/') or x.startswith('/Monitor/Get') for x in refs))

    def test_public_static_capture_summaries_and_real_404s(self):
        expected = {
            'agent-2301-static-public-b3': (47, 46, 1),
            'agent-2003-static-public-b3': (48, 47, 1),
            'agent-2103-static-public-b3': (49, 46, 3),
            'agent-2203-static-public-b3': (48, 47, 1),
        }
        for cap, (responses, ok, not_found) in expected.items():
            summary_fp = evidence_path(cap, 'summary.json')
            self.assertTrue(summary_fp.exists(), str(summary_fp))
            summary = json.loads(summary_fp.read_text(encoding='utf-8'))
            self.assertEqual(summary['responses'], responses, cap)
            self.assertEqual(summary['ok'], ok, cap)
            self.assertEqual(summary['not_found'], not_found, cap)
            self.assertEqual(summary['errors'], 0, cap)
            rows = [json.loads(x) for x in (summary_fp.parent / 'index.jsonl').read_text(encoding='utf-8').splitlines() if x.strip()]
            missing = [r for r in rows if r.get('status') == 404]
            self.assertEqual(len(missing), not_found, cap)
            self.assertTrue(any('/Htmls/Report/betpackagelist.html' in r.get('url', '') for r in missing), cap)


if __name__ == '__main__':
    unittest.main()
