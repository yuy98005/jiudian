"""Read-side game and market ID namespace regression."""
import copy
import unittest
from unittest.mock import patch

from daxin_test_isolation import IsolatedSimTestCase

import reporting
import sim


class CatalogSourceTest(IsolatedSimTestCase):
    def test_changed_catalog_controls_monitor_stat_and_report(self):
        families = copy.deepcopy(sim._game_catalog_families())
        racing = families['racing']
        next(m for m in racing['bet_markets'] if m['id'] == 2001)['id'] = 99101
        racing['games'][1]['name'] = 'Synthetic RIZ-1496 game name'
        sim._catalog_market_by_betno.cache_clear()
        self.addCleanup(sim._catalog_market_by_betno.cache_clear)
        with patch.object(sim, '_game_catalog_families', return_value=families):
            for gid in (2001, 2002):
                query = {'MarketTypeIds': ['["99101"]']}
                monitor = sim.handle('/Monitor/GetPageInit', query, {}, game_id=gid, end='admin')
                rows = monitor['Data']['MainData']['OddsData']
                self.assertEqual({r['BetNo'] for r in rows if r['MarketTypeId'] == 99101},
                                 set(range(200103, 200120)))
                self.assertTrue(all(r['MarketTypeId'] == 99101 for r in rows))
                self.assertEqual(next(r['MarketTypeId'] for r in sim._stat_game_odds(gid)
                                      if r['BetNo'] == 200103), 99101)
            self.assertEqual(reporting.selected_games({'gameIds': ['2001,2202'], **query}),
                             [2001, 2202])
            self.assertEqual(next(r['GameName'] for r in reporting.games() if r['GameId'] == 2002),
                             'Synthetic RIZ-1496 game name')

    def test_verified_namespaces_and_dictionary_scope(self):
        monitor = sim.handle('/Monitor/GetPageInit', {'MarketTypeIds': ['["2011"]']}, {},
                             game_id=2002, end='admin')
        rows = monitor['Data']['MainData']['OddsData']
        self.assertEqual({(r['BetNo'], r['MarketTypeId']) for r in rows},
                         {(number, 2011) for number in range(201101, 201111)})
        self.assertNotIn(2011, sim.catalog_games())
        path = '/SystemLog/GetSystemSettingTypes'
        read = lambda gid, end: sim.handle(path, {}, {}, game_id=gid, end=end)['Data']['List']
        self.assertEqual([r['SystemSettingTypeId'] for r in read(2001, 'admin')],
                         [1, 2, 3, 4, 5, 6, 7, 8, 10, 13, 14])
        for gid, end in [(2001, 'agent'), (2202, 'agent'), (2002, 'admin'), (2001, 'member')]:
            self.assertEqual(read(gid, end), [])


if __name__ == '__main__':
    unittest.main()
