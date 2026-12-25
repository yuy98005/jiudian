"""Offline coverage for hidden first entries and per-member PC sort readback."""

from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
import re
import runpy
import unittest
from unittest.mock import Mock, patch

import daxin_test_isolation  # noqa: F401
import sim


ROOT = Path(__file__).resolve().parents[1] / 'daxin-member'
CATALOG = re.compile(r'Global\.ENABLE_GAMES\s*=\s*(\[[^\n]*\]);')


class MemberPcSortShellTest(unittest.TestCase):
    def test_hidden_first_preference_preserved_but_first_visible_game_opens(self):
        renderer = runpy.run_path(str(ROOT / 'server.py'))['render_pc_game_sort']
        template = (ROOT / 'webroot/_pages/index.html').read_text(encoding='utf-8')
        default_games = json.loads(CATALOG.search(template)[1])
        remaining = [row['GameId'] for row in default_games if row['GameId'] not in (2002, 2301)]
        order = [2002, 2301, *remaining]
        preferences = [
            {'GameId': gid, 'Sort': sort, 'IsDisplay': gid != 2002}
            for sort, gid in enumerate(order, 1)
        ]

        rendered = renderer(template, preferences)
        settings_games = json.loads(CATALOG.search(rendered)[1])
        self.assertEqual([(row['GameId'], row['IsDisplay']) for row in settings_games],
                         [(gid, gid != 2002) for gid in order])

        nav = rendered.split('id="lottery_list">', 1)[1].split('class="fn-game-sort"', 1)[0]
        self.assertEqual([int(gid) for gid in re.findall(r'class="item(?: active)?" id="(\d+)"', nav)],
                         order[1:])
        self.assertNotIn('class="item link-more"', nav)
        self.assertEqual(re.findall(r'class="item active" id="(\d+)"', nav), ['2301'])
        self.assertRegex(rendered, r'id="ifr_main"[^>]*src="/Company/RedirectToGame/\?GameId=2301&p=2"')

    def test_alternating_members_keep_opposite_orders_and_first_visible_games(self):
        server = runpy.run_path(str(ROOT / 'server.py'))
        template = (ROOT / 'webroot/_pages/index.html').read_text(encoding='utf-8')
        default_games = json.loads(CATALOG.search(template)[1])
        edge_games = (2002, 2301, 2102, 2003)
        remaining = [row['GameId'] for row in default_games if row['GameId'] not in edge_games]
        first_order = [2002, 2301, *remaining, 2102, 2003]
        orders = {910001: first_order, 910002: list(reversed(first_order))}
        preferences = {
            member_id: [
                {'GameId': gid, 'Sort': position, 'IsDisplay': position != 1}
                for position, gid in enumerate(order, 1)
            ]
            for member_id, order in orders.items()
        }

        state = {}

        def save_snapshot(_path, snapshot):
            state.clear()
            state.update(deepcopy(snapshot))

        with patch.multiple(sim, state_snapshot=lambda: deepcopy(state),
                            _save_json=save_snapshot, session_account_row=Mock(return_value=None)):
            for member_id, rows in preferences.items():
                result = sim.api_set_member_game_sort({'GameSort': json.dumps(rows)}, member_id)
                self.assertEqual(result['Status'], 1)

            for turn, member_id in enumerate((910001, 910002, 910001, 910002), 1):
                with self.subTest(turn=turn, member=member_id):
                    handler = object.__new__(server['Handler'])
                    handler.headers = {}
                    handler.client_address = None
                    handler.current_auth_member = Mock(return_value=member_id)
                    handler.send_response = Mock()
                    handler.send_header = Mock()
                    handler.end_headers = Mock()
                    handler.wfile = BytesIO()
                    handler.send_html(server['PAGE_ROUTES']['/App/Index'])
                    handler.send_response.assert_called_once_with(200)

                    rendered = handler.wfile.getvalue().decode('utf-8')
                    settings_games = json.loads(CATALOG.search(rendered)[1])
                    self.assertEqual(
                        [{key: row[key] for key in ('GameId', 'Sort', 'IsDisplay')} for row in settings_games],
                        preferences[member_id],
                    )
                    visible = orders[member_id][1:]
                    nav = rendered.split('id="lottery_list">', 1)[1].split('class="fn-game-sort"', 1)[0]
                    self.assertEqual(
                        [int(gid) for gid in re.findall(r'class="item(?: active)?" id="(\d+)"', nav)], visible,
                    )
                    self.assertEqual(re.findall(r'class="item active" id="(\d+)"', nav), [str(visible[0])])
                    self.assertEqual(
                        re.findall(r'id="ifr_main"[^>]*src="([^"]+)"', rendered),
                        [f'/Company/RedirectToGame/?GameId={visible[0]}&p=2'],
                    )
                    for saved_member, rows in preferences.items():
                        self.assertEqual(sim.member_game_sort(saved_member), rows)


if __name__ == '__main__':
    unittest.main()
