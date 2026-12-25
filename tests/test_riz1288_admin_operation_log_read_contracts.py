#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""管理端操盘记录读接口：空分页契约，以及一级代理筛选。

公司赔率变化沿用已通过的静态空页。其余五类没有已取证日志，必须返回
Details/RecordCount/PageIndex，不能回通用成功包，也不能合成行。
一级代理赔率变化保留游戏、日期、期号、玩法和分页，并按 SubCompanyId 排除其他代理。
"""
import json
import os
import sys
import time
import unittest
from threading import Thread
from urllib.parse import urlencode
from urllib.request import ProxyHandler, build_opener

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tests'))
import daxin_test_isolation  # noqa: E402,F401
import sim  # noqa: E402
sys.path.insert(0, os.path.join(ROOT, 'daxin-frontend'))
import server  # noqa: E402


DAY = '2026-12-08'
PERIOD = 20261208255
MARKET = 2001
EMPTY_ENDPOINTS = (
    'GetPauseChangeData',
    'GetAccountLog',
    'GetOpenChangeData',
    'GetResultChangeData',
    'GetSystemSettingData',
)


def _fixture_rows():
    rows = [dict(Id=1, SubCompanyId=970001, GameId=2001, MarketTypeId=MARKET,
                 PeriodNo=PERIOD, CreatedTimeString=DAY + ' 12:00:01')]
    rows.extend(dict(rows[0], Id=i, **overrides) for i, overrides in [
        (2, {'SubCompanyId': 970002}),
        (3, {}),
        (4, {'GameId': 2002}),
        (5, {'MarketTypeId': 2002}),
        (6, {'PeriodNo': PERIOD - 1}),
        (7, {'CreatedTimeString': '2026-12-09 12:00:01'}),
    ])
    return rows


class AdminOperationLogReadContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if server.sim is not sim:
            raise AssertionError('admin server imported a different sim module')
        cls.client = build_opener(ProxyHandler({}))

        class ProbeHandler(server.Handler):
            send_error = server.SimpleHTTPRequestHandler.send_error

        cls.http = server.ThreadingHTTPServer(('127.0.0.1', 0), ProbeHandler)
        cls.thread = Thread(target=cls.http.serve_forever)
        cls.thread.start()
        cls.base = 'http://127.0.0.1:%d' % cls.http.server_port

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.thread.join()
        cls.http.server_close()

    def setUp(self):
        with open(sim.STATE_FILE, 'rb') as handle:
            self._state_backup = handle.read()
        with open(sim.BETS_FILE, 'rb') as handle:
            self._bets_backup = handle.read()
        state = {
            'credit_reset_day': time.strftime('%Y%m%d'),
            'odds_adjust_logs': _fixture_rows(),
        }
        sim._save_json(sim.STATE_FILE, state)
        sim._save_json(sim.BETS_FILE, [])
        with open(sim.STATE_FILE, 'rb') as handle:
            self._state_before = handle.read()
        with open(sim.BETS_FILE, 'rb') as handle:
            self._bets_before = handle.read()

    def tearDown(self):
        sim._save_json(sim.STATE_FILE, json.loads(self._state_backup.decode('utf-8')))
        with open(sim.BETS_FILE, 'wb') as handle:
            handle.write(self._bets_backup)

    def get(self, endpoint, **query):
        path = '/g/SystemLog/' + endpoint
        with self.client.open(self.base + path + '?' + urlencode(query), timeout=5) as reply:
            payload = json.load(reply)
            self.assertEqual(reply.status, 200)
        return payload

    def assert_reads_do_not_write(self):
        with open(sim.STATE_FILE, 'rb') as handle:
            self.assertEqual(handle.read(), self._state_before)
        with open(sim.BETS_FILE, 'rb') as handle:
            self.assertEqual(handle.read(), self._bets_before)

    def assert_empty_page(self, payload, page_size=30, page_index=1):
        self.assertEqual(payload.get('Status'), 1)
        self.assertNotEqual(payload, server.GENERIC_OK)
        data = payload.get('Data')
        self.assertIsInstance(data, dict)
        self.assertEqual(data.get('Details'), [])
        self.assertEqual(data.get('RecordCount'), 0)
        self.assertEqual(data.get('PageIndex'), page_index)
        self.assertEqual(data.get('PageSize'), page_size)
        self.assertEqual(data.get('PageCount'), 1)
        self.assertEqual(sorted(data), ['Details', 'PageCount', 'PageIndex', 'PageSize', 'RecordCount'])

    def test_company_odds_stays_static_empty_page(self):
        with open(os.path.join(server.MOCK, 'data/SystemLog/GetOddsChangeData.json'), encoding='utf-8') as handle:
            static = json.load(handle)
        payload = self.get('GetOddsChangeData', Date=DAY, GameId=2001)
        self.assertEqual(payload, static)
        self.assertEqual(payload['Data']['RecordCount'], 0)
        self.assertIn('PageIndex', payload['Data'])
        self.assertEqual(sim.handle('/SystemLog/GetOddsChangeData', {'Date': [DAY]}, {}, game_id=2001, end='admin'), None)
        self.assert_reads_do_not_write()

    def test_admin_operation_logs_return_empty_pages_not_generic_ok(self):
        cases = [
            ('GetPauseChangeData', dict(Date=DAY, GameId=2001), 30, 1),
            ('GetPauseChangeData/', dict(Date=DAY, GameId=2001), 30, 1),
            ('GetAccountLog', dict(Date=DAY, pageindex=1, pagesize=10), 10, 1),
            ('GetAccountLog', dict(Date='2026-12-09', pageindex=2, pagesize=10), 10, 1),
            ('GetOpenChangeData', dict(Date=DAY, GameId=2001), 30, 1),
            ('GetResultChangeData', dict(Date=DAY, GameId=2001), 30, 1),
            ('GetSystemSettingData', dict(Date=DAY, SystemSettingTypeId=6), 30, 1),
            ('GetSystemSettingData', dict(Date=DAY, SystemSettingTypeId=11), 30, 1),
        ]
        for endpoint, query, page_size, page_index in cases:
            with self.subTest(endpoint=endpoint, query=query):
                payload = self.get(endpoint, **query)
                self.assert_empty_page(payload, page_size=page_size, page_index=page_index)
                direct = sim.handle('/SystemLog/' + endpoint, {key: [str(value)] for key, value in query.items()},
                                    {}, game_id=2001, end='admin')
                self.assertEqual(direct, payload)
        self.assert_reads_do_not_write()

    def _odds(self, **overrides):
        query = dict(GameId=2001, Date=DAY, Period=PERIOD, MarketType=MARKET, pageindex=1, pagesize=30)
        query.update(overrides)
        payload = self.get('GetSubCompanyAdjustOddsData', **query)
        self.assertNotEqual(payload, server.GENERIC_OK)
        data = payload['Data']
        self.assertIn('Details', data)
        self.assertIn('RecordCount', data)
        self.assertIn('PageIndex', data)
        return data

    def test_subcompany_filter_excludes_other_agents_and_keeps_existing_filters(self):
        unfiltered = self._odds()
        ids = [row.get('Id') for row in unfiltered['Details']]
        agents = [row.get('SubCompanyId') for row in unfiltered['Details']]
        self.assertEqual(unfiltered['RecordCount'], 3)
        self.assertEqual(ids, [3, 2, 1])
        self.assertEqual(agents, [970001, 970002, 970001])

        blank = self._odds(SubCompanyId='')
        self.assertEqual([row.get('Id') for row in blank['Details']], [3, 2, 1])

        for agent, expected_ids in ((970001, [3, 1]), (970002, [2])):
            body = self._odds(SubCompanyId=agent)
            got = [row.get('SubCompanyId') for row in body['Details']]
            self.assertEqual([row.get('Id') for row in body['Details']], expected_ids)
            self.assertEqual(got, [agent] * len(expected_ids))
            self.assertEqual(body['RecordCount'], len(expected_ids))

        self.assertEqual([row.get('Id') for row in self._odds(GameId=2002)['Details']], [4])
        self.assertEqual([row.get('Id') for row in self._odds(MarketType=2002)['Details']], [5])
        self.assertEqual([row.get('Id') for row in self._odds(Period=PERIOD - 1)['Details']], [6])
        self.assertEqual([row.get('Id') for row in self._odds(Date='2026-12-09')['Details']], [7])
        page = self._odds(pageindex=2, pagesize=2)
        self.assertEqual(page['PageIndex'], 2)
        self.assertEqual(page['RecordCount'], 3)
        self.assertEqual([row.get('Id') for row in page['Details']], [1])
        self.assert_reads_do_not_write()

    def test_subcompany_period_and_date_filter_before_pagination(self):
        cases = (
            (970001, PERIOD, DAY, 1, 2, [3]),
            (970001, PERIOD, DAY, 2, 2, [1]),
            (970001, PERIOD - 1, DAY, 1, 1, [6]),
            (970001, PERIOD, '2026-12-09', 1, 1, [7]),
            (970002, PERIOD - 1, DAY, 1, 0, []),
            (970002, PERIOD, '2026-12-09', 1, 0, []),
        )
        for agent, period, date, page, total, ids in cases:
            with self.subTest(agent=agent, period=period, date=date, page=page):
                data = self._odds(SubCompanyId=agent, Period=period, Date=date,
                                  pageindex=page, pagesize=1)
                self.assertEqual(data['RecordCount'], total)
                self.assertEqual(data['PageIndex'], page)
                self.assertEqual([row['Id'] for row in data['Details']], ids)
        self.assert_reads_do_not_write()


if __name__ == '__main__':
    unittest.main(verbosity=2)
