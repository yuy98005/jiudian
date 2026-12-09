#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B9：setting.oddsreduce2 / setting.sell 九游戏真实成功 schema 与 game 级分发回归。"""
import json
import os
import subprocess
import time
import unittest
import urllib.request
from pathlib import Path

import daxin_test_isolation  # noqa: F401
import session_cookie_helper
SESSION = session_cookie_helper.session_cookie('agent')
ROOT = Path('/opt/workspaces/other-project')
DATA = ROOT / 'daxin-agent/mock/data'
PORT = daxin_test_isolation.free_port()
GAMES = [2001, 2002, 2003, 2102, 2103, 2202, 2203, 2300, 2301]
TYPE_BY_GAME = {2001: 1, 2002: 1, 2003: 1, 2102: 2, 2103: 2, 2202: 3, 2203: 3, 2300: 4, 2301: 4}
ENDPOINTS = {
    '/SettingSubCompanyOddsReduce/GetSubCompanySettingOddsReduce': 'SettingSubCompanyOddsReduce/GetSubCompanySettingOddsReduce.json',
    '/SettingSell/GetSettingSellData': 'SettingSell/GetSettingSellData.json',
}


def load(fp):
    return json.loads(Path(fp).read_text(encoding='utf-8'))


class AgentSettingsB9MockDataTest(unittest.TestCase):
    def test_game_level_files_are_real_success_schema(self):
        for gid in GAMES:
            for endpoint, rel in ENDPOINTS.items():
                fp = DATA / ('game%d' % gid) / rel
                self.assertTrue(fp.exists(), 'missing %s' % fp)
                obj = load(fp)
                self.assertEqual(obj.get('Status'), 1, '%s %s' % (gid, endpoint))
                self.assertIsInstance(obj.get('Data'), dict, '%s %s' % (gid, endpoint))
                self.assertTrue(obj.get('Data'), '%s %s' % (gid, endpoint))

    def test_oddsreduce2_schema_and_sync_game_closure(self):
        for gid in GAMES:
            fp = DATA / ('game%d' % gid) / ENDPOINTS['/SettingSubCompanyOddsReduce/GetSubCompanySettingOddsReduce']
            data = load(fp)['Data']
            self.assertGreaterEqual(len(data.get('Main') or []), 2, gid)
            self.assertGreaterEqual(len(data.get('Details') or []), 10, gid)
            self.assertNotIn('Details1', data)
            self.assertNotIn('Details2', data)
            self.assertIn('IsEnabled', data)
            sync = data.get('SyncGameList') or []
            sync_ids = sorted(x.get('GameId') for x in sync)
            want = sorted(x for x in GAMES if TYPE_BY_GAME[x] == TYPE_BY_GAME[gid] and x != gid)
            self.assertEqual(sync_ids, want, 'gid=%s sync=%s want=%s' % (gid, sync_ids, want))
            self.assertNotIn(gid, sync_ids)
            for row in data['Main']:
                for key in ('MarketCategoryId', 'HoldMoney', 'OddsReduce'):
                    self.assertIn(key, row)
            for row in data['Details']:
                for key in ('ItemType', 'ItemValue', 'HoldMoney', 'OddsReduce'):
                    self.assertIn(key, row)

    def test_sell_schema_shape(self):
        want_ids = {
            1: [2011, 2012, 2014, 2002, 2003, 2001],
            2: [1011, 1012, 1014, 1015, 1125, 1126, 1127, 1128, 1129],
            3: [4011, 4012, 4018, 4019, 4014, 4201, 4002, 4310, 4320, 4330, 4340, 4350, 4360],
            4: [13001, 13002, 13010, 13011, 13021, 13030, 13037],
        }
        for gid in GAMES:
            fp = DATA / ('game%d' % gid) / ENDPOINTS['/SettingSell/GetSettingSellData']
            data = load(fp)['Data']
            rows = data.get('SettingSellData') or []
            self.assertGreater(len(rows), 0, gid)
            self.assertEqual([r.get('MarketCategoryId') for r in rows], want_ids[TYPE_BY_GAME[gid]], 'gid=%s' % gid)
            for row in rows:
                for key in ('MarketCategoryId', 'SettingValue', 'SellType'):
                    self.assertIn(key, row, 'gid=%s row=%s' % (gid, row))

    def test_type_fallbacks_exist_for_all_four_types(self):
        rel = ENDPOINTS['/SettingSubCompanyOddsReduce/GetSubCompanySettingOddsReduce']
        for typ in (1, 2, 3, 4):
            if typ == 1:
                fp = DATA / rel
            else:
                fp = DATA / ('type%d' % typ) / rel
            self.assertTrue(fp.exists(), 'missing fallback %s' % fp)
            obj = load(fp)
            self.assertEqual(obj.get('Status'), 1)
            self.assertTrue(obj.get('Data'))

    def test_server_uses_game_level_before_type_and_generic(self):
        log = open('/opt/ops/tmp/test-agent-settings-b9-mock.log', 'wb')
        proc = subprocess.Popen(['python3', 'server.py'], cwd=str(ROOT / 'daxin-agent'), env=dict(os.environ, PORT=str(PORT)), stdout=log, stderr=subprocess.STDOUT)
        try:
            base = 'http://127.0.0.1:%d' % PORT
            for _ in range(40):
                try:
                    urllib.request.urlopen(base + '/App/Index', timeout=0.3).read(1)
                    break
                except Exception:
                    time.sleep(0.1)
            else:
                self.fail('server did not start')
            for gid in GAMES:
                for endpoint, rel in ENDPOINTS.items():
                    req = urllib.request.Request(base + endpoint, headers={'Cookie': SESSION + '; daxin_game_id=%d' % gid})
                    got = json.loads(urllib.request.urlopen(req, timeout=2).read().decode('utf-8'))
                    expected = load(DATA / ('game%d' % gid) / rel)
                    self.assertEqual(got, expected, 'gid=%s endpoint=%s' % (gid, endpoint))
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill(); proc.wait()
            log.close()


if __name__ == '__main__':
    unittest.main()
