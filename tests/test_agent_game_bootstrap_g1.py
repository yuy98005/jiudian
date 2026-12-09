#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G1 代理游戏页 bootstrap 契约：空白根因与采集路径防回归。"""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class AgentGameBootstrapG1Test(unittest.TestCase):
    def test_capture_harness_uses_real_shell_click_path_not_iframe_goto(self):
        source = (ROOT / 'tools/capture_local_agent_g1_batch.py').read_text(encoding='utf-8')
        self.assertIn('flow.open_monitor(page)', source)
        self.assertIn('flow.click_game(page, gid)', source)
        self.assertIn('flow.wait_game_state(page, gid)', source)
        self.assertNotIn('fr.goto(', source)
        self.assertNotIn('iframe.goto(', source)
        self.assertNotIn('RedirectToGame/?GameId=', source)
        self.assertNotIn('&p=1', source)

    def test_agent_initial_blank_is_real_bootstrap_semantics_not_template_loss(self):
        agent_app = (ROOT / 'daxin-agent/webroot/g/Scripts/app.js').read_text(encoding='utf-8')
        member_app = (ROOT / 'daxin-member/webroot/g/Scripts/app.js').read_text(encoding='utf-8')
        agent_html = (ROOT / 'daxin-agent/webroot/_pages/games/game2001_index.html').read_text(encoding='utf-8')
        member_html = (ROOT / 'daxin-member/webroot/_pages/games/game2001_index.html').read_text(encoding='utf-8')

        # 代理端 InitHash 动态取游戏页第二个 nav；真实游戏骨架 header/nav 初始为空，
        # 所以无 hash 打开时不会加载业务模块。会员端则硬编码默认两面盘，这是两端真实差异。
        self.assertIn('InitHash=$("#nav li:eq(1) a").attr("href")', agent_app)
        self.assertIn('InitHash="#!liangm?link=liangm"', member_app)
        self.assertIn('class="header hide" name="module" id="header" use="Common/header"', agent_html)
        self.assertNotIn('id="nav"', agent_html)
        self.assertIn('id="nav"', member_html)

    def test_redirect_p_parameter_is_protocol_marker_not_homepage_or_page_selector(self):
        shell_header = (ROOT / 'daxin-agent/webroot/Scripts/Common/header.js').read_text(encoding='utf-8')
        self.assertIn('this.protocol = location.protocol.indexOf("https") == -1 ? 1 : 2', shell_header)
        self.assertIn('this.ifr_main.attr("src", this.active_game.attr("domain") + "&p=" + this.protocol)', shell_header)
        capture_source = (ROOT / 'tools/capture_local_agent_g1_batch.py').read_text(encoding='utf-8')
        self.assertIn('p 是协议标记', capture_source)

    def test_shell_navigation_bridge_injects_business_hash_into_game_iframe(self):
        build_source = (ROOT / 'daxin-agent/build_pages.py').read_text(encoding='utf-8')
        self.assertIn("G.util.setHash('#!' + name)", build_source)
        self.assertIn('window.__daxinNavModule = name', build_source)
        self.assertIn("tgt !== 'ifr_main'", build_source)


if __name__ == '__main__':
    unittest.main(verbosity=2)
