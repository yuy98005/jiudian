import copy
import json
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'shared'))
import daxin_test_isolation  # noqa: F401
import sim


ROOT = Path(__file__).resolve().parents[1]


class OperatorEndCatalogTest(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory(prefix='operator-end-')
        self.addCleanup(self.tmp.cleanup)
        state = Path(self.tmp.name) / 'state.json'
        state.write_text('{}')
        self.state_patch = patch.object(sim, 'STATE_FILE', str(state))
        self.state_patch.start()
        self.addCleanup(self.state_patch.stop)

    def read(self, server_end, endpoint='GetOperatorList', **query):
        return sim.handle('/Operator/' + endpoint, query, {}, end=server_end)['Data']

    def fixture(self, end, endpoint):
        directory = 'daxin-frontend' if end == 'admin' else 'daxin-agent'
        return json.loads((ROOT / directory / 'mock/data/Operator' /
                           (endpoint + '.json')).read_text())['Data']

    def test_default_catalogs_match_each_end_without_injection(self):
        for end, count, level in (('admin', 26, 1), ('agent', 1, 2)):
            data = self.read(end, pagesize=['100'])
            expected = self.fixture(end, 'GetOperatorList')
            self.assertEqual(data['MemberLevel'], level)
            self.assertEqual(data['RecordCount'], count)
            self.assertEqual([r['MemberId'] for r in data['Data']],
                             [r['MemberId'] for r in expected['Data']])
            self.assertTrue(all('GroupId' not in r for r in data['Data']))
            groups = self.read(end, 'GetOperatorGroupList')
            self.assertEqual(groups['Data'], self.fixture(end, 'GetOperatorGroupList')['Data'])

    def test_query_cannot_select_other_end(self):
        data = self.read('agent', end=['admin'], _operator_end=['admin'],
                         company=['1'], pagesize=['100'])
        self.assertEqual(data['RecordCount'], 1)
        self.assertEqual(data['MemberLevel'], 2)
        self.assertEqual(data['Data'][0]['MemberId'], 4327790)

    def test_company_detail_has_exactly_one_matching_group(self):
        rows = self.read('admin', pagesize=['100'])['Data']
        for row in rows:
            detail = self.read('admin', 'GetOperatorData', MemberId=[str(row['MemberId'])])
            checked = [g for g in detail['Groups'] if g['IsChecked']]
            self.assertEqual(len(checked), 1)
            self.assertEqual(checked[0]['GroupName'], row['GroupName'])

    def test_cross_end_detail_and_group_lookup_are_rejected(self):
        company_mid = self.fixture('admin', 'GetOperatorList')['Data'][0]['MemberId']
        for end, endpoint, query in (
                ('agent', 'GetOperatorData', {'MemberId': [str(company_mid)]}),
                ('admin', 'GetOperatorData', {'MemberId': ['4327790']}),
                ('agent', 'GetOperatorGroupData', {'GroupId': ['51204']}),
                ('admin', 'GetOperatorGroupData', {'GroupId': ['68665']})):
            result = sim.handle('/Operator/' + endpoint, query, {}, end=end)
            self.assertEqual(result['Status'], 2)

    def test_company_seed_preserves_agent_edits_and_company_edits_survive_reads(self):
        sim._operator_rows()
        rows = sim._operator_rows()
        rows[0]['OperatorName'] = 'synthetic-agent-edit'
        rows.append(dict(rows[0], MemberId=9101498, Account='synthetic-suboperator'))
        sim._operator_save_rows(rows)
        before = copy.deepcopy(sim._state())
        self.read('admin')
        self.assertEqual(sim._state()['operators'], before['operators'])
        self.assertEqual(sim._state()['operator_groups'], before['operator_groups'])
        mid = self.fixture('admin', 'GetOperatorList')['Data'][0]['MemberId']
        result = sim.handle('/Operator/UpdateOperator',
                            {}, {'Data': json.dumps({'MemberId': mid, 'FirstName': 'Synthetic',
                                                     'LastName': 'Company'})}, end='admin')
        self.assertEqual(result['Status'], 1)
        self.assertEqual(self.read('admin')['Data'][0]['OperatorName'], 'Synthetic Company')
        self.assertEqual(self.read('agent')['RecordCount'], 2)
        self.assertEqual(sim._state()['operators'], before['operators'])

    def test_company_group_update_does_not_touch_same_named_agent_group(self):
        self.read('agent')
        before = copy.deepcopy(sim._state()['operator_groups'])
        self.read('admin')
        result = sim.handle('/Operator/UpdateOperatorGroup', {},
                            {'Data': json.dumps({'GroupId': 51204, 'GroupName': 'Synthetic',
                                                 'PrivilegeId': []})}, end='admin')
        self.assertEqual(result['Status'], 1)
        self.assertEqual(sim._state()['operator_groups'], before)
        self.assertEqual(self.read('admin')['Data'][0]['GroupName'], 'Synthetic')
        self.assertEqual(self.read('agent')['Data'][0]['GroupName'], '1')

    def test_filters_and_pagination_operate_only_on_company_catalog(self):
        all_rows = self.read('admin', pagesize=['100'])['Data']
        page = self.read('admin', pagesize=['5'], pageindex=['2'])
        self.assertEqual(page['Data'], all_rows[5:10])
        self.assertEqual(page['RecordCount'], 26)
        self.assertEqual(page['PageCount'], 6)
        for status, disabled in (('1', False), ('2', True)):
            data = self.read('admin', pagesize=['100'], status=[status])
            self.assertEqual(data['Data'], [r for r in all_rows if bool(r['IsDisabled']) == disabled])
        match = self.read('admin', keyword=[all_rows[0]['Account']], pagesize=['100'])
        self.assertIn(all_rows[0], match['Data'])
        self.assertEqual(self.read('agent', keyword=[all_rows[0]['Account']])['RecordCount'], 0)

    def test_company_group_keyword_filters_before_pagination(self):
        names = (['kwgrp-1-%02d' % i for i in range(35)]
                 + ['kwgrp-a-%s%s' % (chr(97 + i // 26), chr(97 + i % 26)) for i in range(35)])
        st = sim._state()
        st['company_operator_groups'] = [
            {'GroupId': 800000 + i, 'GroupName': name, 'UpdatedTime': '2026-12-20 00:00:00',
             'PrivilegeId': []}
            for i, name in enumerate(names)]
        sim._save_json(sim.STATE_FILE, st)

        def page(**query):
            return sim.handle('/Operator/GetOperatorGroupList', query, {}, end='admin')['Data']

        first = page(keyword=['1'], pageindex=['1'], pagesize=['30'])
        self.assertEqual((first['RecordCount'], first['PageCount'], first['PageIndex'],
                          len(first['Data'])), (35, 2, 1, 30))
        self.assertEqual([r['GroupName'] for r in first['Data']], names[:30])
        second = page(keyword=['1'], pageindex=['2'], pagesize=['30'])
        self.assertEqual((second['RecordCount'], second['PageIndex'], len(second['Data'])),
                         (35, 2, 5))
        self.assertTrue(all('1' in r['GroupName'] for r in first['Data'] + second['Data']))
        upper = page(keyword=['KWGRP-1'], pagesize=['100'])
        self.assertEqual(upper['RecordCount'], 35)
        miss = page(keyword=['no-such-group'], pagesize=['30'])
        self.assertEqual((miss['RecordCount'], miss['PageCount'], miss['Data']), (0, 1, []))
        cleared = page(keyword=[''], pageindex=['3'], pagesize=['30'])
        self.assertEqual((cleared['RecordCount'], len(cleared['Data'])), (70, 10))
        # 代理端同函数同口径：过滤作用于各自的组目录。
        agent = sim.handle('/Operator/GetOperatorGroupList', {'keyword': ['no-such-group']},
                           {}, end='agent')['Data']
        self.assertEqual(agent['RecordCount'], 0)

    def test_request_scope_is_reset_after_exception_and_parallel_reads(self):
        self.read('admin')
        self.read('agent')
        with patch.object(sim, 'api_operator_list', side_effect=ValueError('synthetic')):
            with self.assertRaises(ValueError):
                self.read('admin')
        self.assertEqual(len(sim._operator_rows()), 1)
        barrier = Barrier(2)
        original = sim.api_operator_list

        def synchronized(query):
            barrier.wait(timeout=5)
            return original(query)

        with patch.object(sim, 'api_operator_list', side_effect=synchronized):
            with ThreadPoolExecutor(max_workers=2) as pool:
                admin = pool.submit(self.read, 'admin')
                agent = pool.submit(self.read, 'agent')
                self.assertEqual(admin.result()['MemberLevel'], 1)
                self.assertEqual(agent.result()['MemberLevel'], 2)
        self.assertEqual(len(sim._operator_rows()), 1)


if __name__ == '__main__':
    unittest.main()
