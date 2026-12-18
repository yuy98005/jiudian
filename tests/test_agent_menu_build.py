"""The reviewed RIZ-1576 script must survive every agent shell rebuild."""
import hashlib
import runpy
import unittest
from pathlib import Path
from unittest.mock import patch


class AgentMenuBuildTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = Path(__file__).resolve().parents[1] / 'daxin-agent/build_pages.py'
        with patch.object(Path, 'mkdir'):
            module = runpy.run_path(str(source))
        cls.transform = staticmethod(module['shell_extra'])
        cls.left = module['_NAV_END']
        cls.right = module['_INFO_START']
        cls.block = module['_PERMISSION_SCRIPT']

    def test_insert_and_retain_once(self):
        self.assertEqual(hashlib.sha256(self.block.encode()).hexdigest(),
                         'dcbbbcda264116c8734d6621fdc0db332c34af724dee9dd1ba4a0382763cc4cb')
        expected = self.left + self.block + self.right
        self.assertEqual(self.transform(self.left + self.right), expected)
        self.assertEqual(self.transform(expected), expected)

    def test_invalid_context_fails(self):
        for invalid in (self.left, self.right, self.right + self.left,
                        (self.left + self.right) * 2):
            with self.subTest(length=len(invalid)), self.assertRaisesRegex(ValueError, 'permission'):
                self.transform(invalid)

    def test_conflicting_or_duplicate_script_fails(self):
        for gap in (self.block * 2, self.block.replace('false', 'true'), self.block[:100]):
            with self.subTest(length=len(gap)), self.assertRaisesRegex(ValueError, 'permission'):
                self.transform(self.left + gap + self.right)
        with self.assertRaisesRegex(ValueError, 'outside anchor'):
            self.transform(self.block + self.left + self.right)


if __name__ == '__main__':
    unittest.main()
