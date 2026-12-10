#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""代理端 oddslog 调赔记录：空态 schema、动态期号/玩法、UpdateOdds 写入与回读。"""
import json
import os
import sys
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'shared'))

import daxin_test_isolation  # noqa: F401
import sim  # noqa: E402


class AgentOddslogWriteFlowTest(unittest.TestCase):
    def setUp(self):
        with open(sim.STATE_FILE, 'rb') as f:
            self._state_backup = f.read()
        st = sim._state()
        st['adjust'] = {}
        st['odds_adjust_logs'] = []
        sim._save_json(sim.STATE_FILE, st)

    def tearDown(self):
        tmp = sim.STATE_FILE + '.restoretmp'
        with open(tmp, 'wb') as f:
            f.write(self._state_backup)
        os.replace(tmp, sim.STATE_FILE)

    def test_reference_empty_schema_and_dynamic_filters(self):
        settings = sim.handle('/SystemLog/GetSystemSettingTypes', {}, {}, game_id=2001)
        self.assertEqual(settings, {'Status': 1, 'Data': {'List': []}})

        playtypes = sim.handle('/SystemLog/GetPlayTypes', {}, {}, game_id=2001)['Data']['List']
        self.assertEqual(len(playtypes), 38)
        self.assertEqual(playtypes[0], {'PlayTypeId': 2001, 'PlayTypeName': '冠亚和'})
        self.assertEqual(playtypes[-1], {'PlayTypeId': 2103, 'PlayTypeName': '第十名单双'})

        type3 = sim.handle('/SystemLog/GetPlayTypes', {}, {}, game_id=2202)['Data']['List']
        self.assertEqual(len(type3), 70)
        self.assertEqual(type3[0], {'PlayTypeId': 4002, 'PlayTypeName': '总数大小'})

        today = time.strftime('%Y-%m-%d')
        periods = sim.handle('/SystemLog/GetDataPeriods/', {'Date': [today]}, {}, game_id=2001)['Data']['Periods']
        current = int(sim.period_info(game_id=2001)['period_no'])
        self.assertEqual(periods[0], current)
        self.assertEqual(periods, sorted(periods, reverse=True))

        # 真实证据显示营业主时段当天列表尾部为 181（09:00 后第一期）；
        # 跨午夜凌晨期号已从 1 重排，不能再要求 endswith('181')。
        orig_period_info = sim.period_info
        try:
            fake = dict(sim.period_info(game_id=2001))
            fake['index'] = 4
            fake['period_no'] = int(time.strftime('%Y%m%d')) * 1000 + 4
            sim.period_info = lambda ts=None, game_id=None: fake
            early = sim.handle('/SystemLog/GetDataPeriods/', {'Date': [today]}, {}, game_id=2001)['Data']['Periods']
            self.assertEqual(early, [fake['period_no'] - x for x in range(4)])
        finally:
            sim.period_info = orig_period_info

        empty = sim.handle('/systemLog/GetSubCompanyAdjustOddsData', {
            'Date': [today], 'Period': ['0'], 'MarketType': ['0'], 'pagesize': [''],
        }, {}, game_id=2001)
        self.assertEqual(empty, {
            'Status': 1,
            'Data': {'Details': [], 'PageIndex': 1, 'PageSize': 30, 'RecordCount': 0, 'PageCount': 1},
        })

    def test_update_odds_writes_game_scoped_log_and_reads_back(self):
        before_rows = {int(r['BetNo']): r for r in sim.api_monitor_init({}, 2001)['Data']['MainData']['OddsData']}
        before = float(before_rows[201201]['Odds'])
        period = str(sim.period_info(game_id=2001)['period_no'])
        body = {
            'oddsDelta': ['0.005'],
            'betNos': [json.dumps(['201201'])],
            'subCompanyId': ['0'],
            'periodNo': [period],
        }
        updated = sim.handle('/Monitor/UpdateOdds', {}, body, game_id=2001)
        self.assertEqual(updated, {'Status': 1, 'Data': '调赔成功'})

        after_rows = {int(r['BetNo']): r for r in sim.api_monitor_init({}, 2001)['Data']['MainData']['OddsData']}
        self.assertAlmostEqual(float(after_rows[201201]['Odds']), round(before + 0.005, 4), places=4)

        today = time.strftime('%Y-%m-%d')
        got = sim.handle('/systemLog/GetSubCompanyAdjustOddsData', {
            'Date': [today], 'Period': [period], 'MarketType': ['2012'], 'pagesize': [''],
        }, {}, game_id=2001)
        self.assertEqual(got['Status'], 1)
        self.assertEqual(got['Data']['RecordCount'], 1)
        self.assertEqual(got['Data']['PageCount'], 1)
        row = got['Data']['Details'][0]
        for key in (
            'CreatedTimeString', 'PeriodNo', 'HandicapBelong', 'OperatorAccount',
            'BetNoName', 'HandicapName', 'BeforeValue', 'AfterValue', 'ChangeValue',
        ):
            self.assertIn(key, row)
        self.assertEqual(row['PeriodNo'], int(period))
        self.assertEqual(row['OperatorAccount'], 'zzkk688888')
        self.assertEqual(row['HandicapBelong'], '公司后台')
        self.assertEqual(row['BetNoName'], '冠军 大')
        self.assertEqual(row['HandicapName'], 'A')
        self.assertAlmostEqual(row['BeforeValue'], round(before, 4), places=4)
        self.assertAlmostEqual(row['AfterValue'], round(before + 0.005, 4), places=4)
        self.assertAlmostEqual(row['ChangeValue'], 0.005, places=4)

        wrong_market = sim.handle('/systemLog/GetSubCompanyAdjustOddsData', {
            'Date': [today], 'Period': [period], 'MarketType': ['2002'],
        }, {}, game_id=2001)
        self.assertEqual(wrong_market['Data']['RecordCount'], 0)
        other_game = sim.handle('/systemLog/GetSubCompanyAdjustOddsData', {
            'Date': [today], 'Period': ['0'], 'MarketType': ['0'],
        }, {}, game_id=2300)
        self.assertEqual(other_game['Data']['RecordCount'], 0)

    def test_update_odds_write_through_go_override(self):
        before_rows = {int(r['BetNo']): r for r in sim.api_monitor_init({}, 2001)['Data']['MainData']['OddsData']}
        before = float(before_rows[201201]['Odds'])
        period = str(sim.period_info(game_id=2001)['period_no'])
        body = {
            'oddsDelta': ['0.005'],
            'betNos': [json.dumps(['201201'])],
            'subCompanyId': ['0'],
            'periodNo': [period],
        }
        requests = []

        class FakeResponse:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        def fake_urlopen(req, timeout=0):
            requests.append(req)
            return FakeResponse()

        with mock.patch.dict(os.environ, {'DAXIN_STATE_ISOLATED': '0', 'DAXIN_GO_ODDS_SYNC': '1'}), \
                mock.patch.object(sim, 'STATE_ISOLATED', False), \
                mock.patch.object(sim, '_go_admin_token', return_value='unit-admin-token'), \
                mock.patch('urllib.request.urlopen', side_effect=fake_urlopen):
            updated = sim.handle('/Monitor/UpdateOdds', {}, body, game_id=2001)

        self.assertEqual(updated, {'Status': 1, 'Data': '调赔成功'})
        self.assertEqual(len(requests), 1)
        req = requests[0]
        self.assertEqual(req.full_url, 'http://127.0.0.1:19000/api/admin/odds')
        self.assertEqual(req.get_method(), 'POST')
        self.assertEqual(req.get_header('X-admin-token'), 'unit-admin-token')
        payload = json.loads(req.data.decode('utf-8'))
        self.assertEqual(payload['actor'], 'agent-sim')
        self.assertEqual(len(payload['items']), 1)
        item = payload['items'][0]
        self.assertEqual(item['gameId'], 2001)
        self.assertEqual(item['betNo'], 201201)
        self.assertAlmostEqual(float(item['odds']), round(before + 0.005, 4), places=4)
        self.assertEqual(item['isPaused'], 0)

    def test_update_odds_skips_go_sync_when_state_isolated(self):
        period = str(sim.period_info(game_id=2001)['period_no'])
        body = {
            'oddsDelta': ['0.005'],
            'betNos': [json.dumps(['201201'])],
            'subCompanyId': ['0'],
            'periodNo': [period],
        }
        with mock.patch.object(sim, 'STATE_ISOLATED', True), \
                mock.patch.object(sim, '_go_admin_token', return_value='unit-admin-token'), \
                mock.patch('urllib.request.urlopen') as urlopen:
            updated = sim.handle('/Monitor/UpdateOdds', {}, body, game_id=2001)
        self.assertEqual(updated, {'Status': 1, 'Data': '调赔成功'})
        urlopen.assert_not_called()

    def test_update_odds_rejects_frontend_contract_errors(self):
        missing = sim.handle('/Monitor/UpdateOdds', {}, {'oddsDelta': ['0.005'], 'betNos': ['[]']}, game_id=2001)
        self.assertEqual(missing['Status'], 2)
        unknown = sim.handle('/Monitor/UpdateOdds', {}, {
            'oddsDelta': ['0.005'], 'betNos': [json.dumps(['999999'])],
        }, game_id=2001)
        self.assertEqual(unknown['Status'], 2)
        self.assertEqual(sim._state().get('odds_adjust_logs'), [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
