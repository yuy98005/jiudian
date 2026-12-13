"""Offline coverage for a hidden first entry in the PC sort readback."""

import json
from pathlib import Path
import re
import runpy
import unittest

import daxin_test_isolation  # noqa: F401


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


if __name__ == '__main__':
    unittest.main()
