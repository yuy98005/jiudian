#!/usr/bin/env python3
"""代理报表日界与下钻筛选的纯离线合成用例。"""
import importlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs


ROOT = Path(__file__).resolve().parents[1]
VIEWER = 930010
MEMBER = 930011
SIBLING = 930012
EARLIER, DAY, LATER = '2026-12-08', '2026-12-09', '2026-12-10'
PERIOD = '20261209001'


def bet(bet_id, day, period, *, game=2001, settle=1, member=MEMBER):
    return {'BetId': bet_id, 'MemberId': member, 'Account': f'da2-{member}',
            'GameId': game, 'PeriodNo': period, 'BetTime': f'{day} 10:00:00',
            'BetNo': 203401, 'BetMoney': 100, 'TotalBetMoney': 100, 'Odds': 2,
            'SettleStatus': settle, 'IsCancel': settle == 2, 'MemberProfitMoney': 100,
            'ResultMoney': 200, 'ResultStatus': '赢'}


class AgentReportQueryDA2(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory(prefix='report-da2-')
        cls.addClassCleanup(temporary.cleanup)
        fixture = Path(temporary.name)
        state_file = fixture / 'state.json'
        bets_file = fixture / 'bets.json'
        # Precreate both files before sim import so it never copies the repository seeds.
        state_file.write_text(json.dumps({'open': True, 'adjust': {}}), encoding='utf-8')
        bets_file.write_text(json.dumps([
            bet(930001, EARLIER, '20261208001'),
            bet(930002, DAY, PERIOD),
            bet(930003, LATER, '20261210001'),
            bet(930004, DAY, '20261209002'),
            bet(930005, DAY, PERIOD, game=2300),
            bet(930006, DAY, PERIOD, settle=2),
            bet(930007, DAY, PERIOD, member=SIBLING),
        ]), encoding='utf-8')
        # Import by normal module names in a fresh standalone process with explicit private paths.
        if 'sim' in sys.modules:
            raise RuntimeError('Run this regression in a fresh Python process.')
        sys.path.insert(0, str(ROOT / 'shared'))
        cls.addClassCleanup(sys.path.remove, str(ROOT / 'shared'))
        with patch.dict(os.environ, {'DAXIN_STATE_FILE': str(state_file),
                                     'DAXIN_BETS_FILE': str(bets_file),
                                     'DAXIN_ISOLATE_STATE': '1'}):
            cls.sim = importlib.import_module('sim')
        cls.addClassCleanup(sys.modules.pop, 'sim', None)
        cls.addClassCleanup(sys.modules.pop, 'reporting', None)
        if not cls.sim.STATE_ISOLATED or (cls.sim.STATE_FILE, cls.sim.BETS_FILE) != (str(state_file), str(bets_file)):
            raise RuntimeError('Report fixture did not use both private files.')
        accounts = patch.object(cls.sim, '_agent_account_rows', return_value=[
            {'MemberId': VIEWER, 'ParentId': 0, 'MemberLevel': 2, 'Account': f'da2-{VIEWER}'},
            {'MemberId': MEMBER, 'ParentId': VIEWER, 'MemberLevel': 11, 'Account': f'da2-{MEMBER}'},
            {'MemberId': SIBLING, 'ParentId': VIEWER, 'MemberLevel': 11, 'Account': f'da2-{SIBLING}'},
        ])
        accounts.start()
        cls.addClassCleanup(accounts.stop)

    def call_report(self, path, filters):
        query = {key: [str(value)] for key, value in filters.items()}
        query['_local_memberid'] = [str(VIEWER)]
        response = self.sim.handle(path, query, None, end='agent')
        self.assertEqual(response['Status'], 1, response)
        return response['Data']

    def detail_ids(self, filters):
        data = self.call_report('/Report/GetReportBetDetail', filters)
        ids = sorted(row['BetId'] for row in data['DataList'] if row['BetId'])
        self.assertEqual(data['RecordCount'], len(ids))
        return ids

    def page(self, requests):
        run = subprocess.run(['node', str(ROOT / 'tests' / 'agent_report_da2_driver.cjs')],
                             input=json.dumps(requests), text=True, capture_output=True, timeout=10)
        self.assertEqual(run.returncode, 0, run.stderr)
        return json.loads(run.stdout)

    def test_each_missing_date_is_restored_from_the_other_before_query(self):
        cases = ({'startDate': '2026-12-9'}, {'endDate': '2026-12-9'},
                 {'start': DAY}, {'end': DAY})
        fixed = {'parentid': MEMBER, 'gameIds': '2001', 'settleStatus': 1}
        dates = self.page([{'parent': value} for value in cases])
        for original, restored in zip(cases, dates):
            with self.subTest(original=original):
                supplied = next(iter(original.values()))
                self.assertEqual(restored, {'startDate': supplied, 'endDate': supplied})
                ids = self.detail_ids({**fixed, **restored})
                print(f'page input={original} restored={restored} bet_ids={ids}', flush=True)
                self.assertEqual(ids, [930002, 930004])

    def test_each_missing_preferred_date_uses_its_legacy_field(self):
        fixed = {'parentid': MEMBER, 'gameIds': '2001', 'settleStatus': 1}
        cases = (({'startDate': '2026-12-9', 'end': LATER}, [930002, 930003, 930004]),
                 ({'start': EARLIER, 'endDate': '2026-12-9'}, [930001, 930002, 930004]))
        for dates, expected in cases:
            with self.subTest(dates=dates):
                ids = self.detail_ids({**fixed, **dates})
                print(f'mixed dates={dates} bet_ids={ids}', flush=True)
                self.assertEqual(ids, expected)

    def test_member_drilldown_carries_parent_filters(self):
        parent = {'start': EARLIER, 'end': LATER, 'gameIds': '2001', 'periodNo': PERIOD,
                  'settleStatus': '1', 'reportType': '0', 'pageindex': '3', 'pagesize': '20'}
        link = {'parentid': MEMBER, 'childtype': 6}
        (route,) = self.page([{'parent': parent, 'child': link}])
        name, _, raw_query = route.partition('?')
        self.assertEqual(name, '#!report.member_summary')
        query = {key: value[0] for key, value in parse_qs(raw_query, strict_parsing=True).items()}
        self.assertEqual(query, {**parent, 'parentid': str(MEMBER), 'childtype': '6', 'pageindex': '1'})
        daily = self.call_report('/Report/GetReportMemberSummary', query)
        ids = self.detail_ids(query)
        print(f'parent route={route} member_days={daily["RecordCount"]} bet_ids={ids}', flush=True)
        self.assertEqual(daily['RecordCount'], 1)
        self.assertEqual(daily['DataList'][0]['ReportDay'], '2026-12-9')
        self.assertEqual(daily['DataList'][0]['BetCount'], 1)
        self.assertEqual(ids, [930002])
        for key, replacement, expected in (
            ('gameIds', '2001,2300', [930002, 930005]),
            ('periodNo', '0', [930001, 930002, 930003, 930004]),
            ('settleStatus', '2', [930006]),
            ('parentid', str(VIEWER), [930002, 930007]),
        ):
            with self.subTest(key=key):
                self.assertEqual(self.detail_ids({**query, key: replacement}), expected)


if __name__ == '__main__':
    unittest.main()
