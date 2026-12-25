"""Exercise successive H5 shell renders with synthetic account lookups."""

from io import BytesIO
from pathlib import Path
import runpy
import sys
from tempfile import TemporaryDirectory
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, call, patch


SERVER = Path(__file__).resolve().parents[1] / 'daxin-member/server.py'
H5_SHELL = '_pages/h5/index.html'
SHELL_PREFIX = '<main>'
SHELL_SUFFIX = ' <span id="member_sts"></span></main>'
TEMPLATE = SHELL_PREFIX + 'huiyuan111' + SHELL_SUFFIX


class MemberShellAccountSequenceTest(unittest.TestCase):
    def test_h5_account_switch_then_anonymous_escapes_once(self):
        account_rows = {
            101: {'Account': 'synthetic-old<&'},
            202: {'Account': 'synthetic-new>"\'&lt;'},
        }
        sim = SimpleNamespace(
            h5_session_id=Mock(return_value='(S(synthetic))'),
            h5_enabled_games=Mock(return_value=[]),
            h5_session_token=Mock(return_value='synthetic'),
            session_account_row=Mock(side_effect=lambda mid, role: account_rows[mid]),
        )
        with patch.object(sys, 'path', sys.path.copy()), patch.dict(sys.modules, {
            'entry_security': ModuleType('entry_security'),
            'sim': sim,
        }):
            handler_class = runpy.run_path(str(SERVER))['Handler']

        with TemporaryDirectory() as webroot:
            page = Path(webroot) / H5_SHELL
            page.parent.mkdir(parents=True)
            page.write_text(TEMPLATE, encoding='utf-8')
            with patch.dict(handler_class.send_html.__globals__, {'ROOT': webroot}):
                for member_id, expected_account in (
                    (101, 'synthetic-old&lt;&amp;'),
                    (202, 'synthetic-new&gt;&quot;&#x27;&amp;lt;'),
                    (0, 'huiyuan111'),
                ):
                    with self.subTest(member_id=member_id):
                        handler = object.__new__(handler_class)
                        handler.headers = {}
                        handler.client_address = None
                        handler.current_member_cookie = Mock(return_value=member_id)
                        handler.current_auth_member = Mock(return_value=member_id)
                        handler.host_game_id = Mock(return_value=0)
                        handler.send_response = Mock()
                        handler.send_header = Mock()
                        handler.end_headers = Mock()
                        handler.wfile = BytesIO()

                        handler.send_html(H5_SHELL)

                        handler.send_response.assert_called_once_with(200)
                        expected = SHELL_PREFIX + expected_account + SHELL_SUFFIX
                        self.assertEqual(handler.wfile.getvalue().decode('utf-8'), expected)

        self.assertEqual(sim.session_account_row.call_args_list, [
            call(101, 'member'), call(202, 'member'),
        ])


if __name__ == '__main__':
    unittest.main()
