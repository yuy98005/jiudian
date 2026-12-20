"""Shell account injection uses the captured demo snapshot as the replace target."""

from pathlib import Path
import runpy
import unittest

import daxin_test_isolation  # noqa: F401


ROOT = Path(__file__).resolve().parents[1] / 'daxin-member'


class MemberShellAccountTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.renderer = staticmethod(runpy.run_path(str(ROOT / 'server.py'))['render_member_shell_account'])
        cls.pc = (ROOT / 'webroot/_pages/index.html').read_text(encoding='utf-8')
        cls.h5 = (ROOT / 'webroot/_pages/h5/index.html').read_text(encoding='utf-8')

    def test_pc_shell_uses_original_account(self):
        rendered = self.renderer(self.pc, 'riz1298orig')
        self.assertIn('账户：<span class="bold">riz1298orig</span>', rendered)
        self.assertNotIn('账户：<span class="bold">huiyuan111</span>', rendered)

    def test_h5_shell_uses_original_account(self):
        rendered = self.renderer(self.h5, 'riz1298h5orig')
        self.assertIn('riz1298h5orig <span id="member_sts"', rendered)
        self.assertNotIn('huiyuan111 <span id="member_sts"', rendered)

    def test_html_special_characters_are_escaped(self):
        rendered = self.renderer(self.pc, 'a<b>&c')
        self.assertIn('账户：<span class="bold">a&lt;b&gt;&amp;c</span>', rendered)

    def test_empty_account_keeps_snapshot(self):
        self.assertEqual(self.renderer(self.pc, ''), self.pc)
        self.assertEqual(self.renderer(self.h5, None), self.h5)


if __name__ == '__main__':
    unittest.main()
