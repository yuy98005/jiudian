#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""会员个人设置类写操作闭环：快选、绑定 IP。"""
import os
import sys
import unittest
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'shared'))

import daxin_test_isolation  # noqa: F401
import sim  # noqa: E402


class MemberSettingsWriteFlowTest(unittest.TestCase):
    def setUp(self):
        self._state_bytes = Path(sim.STATE_FILE).read_bytes()
        st = sim._state()
        st['quickselect_enabled'] = {}
        st['binding_ips'] = []
        sim._save_json(sim.STATE_FILE, st)

    def tearDown(self):
        tmp = sim.STATE_FILE + '.restoretmp'
        with open(tmp, 'wb') as f:
            f.write(self._state_bytes)
        os.replace(tmp, sim.STATE_FILE)

    def test_quickselect_save_is_game_isolated_and_reflected_in_personal_info(self):
        r = sim.api_update_member_quickselect({'QuickSelectIds': ['1,3']}, 2001)
        self.assertEqual(r, {'Status': 1, 'Data': '保存成功'})
        r = sim.api_update_member_quickselect({'QuickSelectIds': ['1']}, 2102)
        self.assertEqual(r['Status'], 1)
        st = sim._state()
        self.assertEqual(st['quickselect_enabled']['2001'], ['1', '3'])
        self.assertEqual(st['quickselect_enabled']['2102'], ['1'])

        info = sim.api_personal_info(2001)['Data']
        by_id = {int(x['QuickSelectId']): x for x in info['MemberQuickSelectList'] if int(x.get('QuickSelectId') or 0) in (1, 3)}
        self.assertTrue(by_id[1]['IsSelected'])
        self.assertTrue(by_id[3]['IsSelected'])

        clear = sim.api_update_member_quickselect({'QuickSelectIds': ['']}, 2001)
        self.assertEqual(clear['Status'], 1)  # 清空是合法写操作
        info = sim.api_personal_info(2001)['Data']
        by_id = {int(x['QuickSelectId']): x for x in info['MemberQuickSelectList'] if int(x.get('QuickSelectId') or 0) in (1, 3)}
        self.assertFalse(by_id[1]['IsSelected'])
        self.assertFalse(by_id[3]['IsSelected'])

    def test_quickselect_invalid_ids_are_rejected_without_mutation(self):
        before = dict((sim._state().get('quickselect_enabled') or {}))
        for gid, value in ((2001, '999999'), (2102, '23021'), (2300, '1'), (2001, 'abc')):
            r = sim.api_update_member_quickselect({'QuickSelectIds': [value]}, gid)
            self.assertEqual(r, {'Status': 2, 'Data': '参数错误'}, (gid, value))
        self.assertEqual((sim._state().get('quickselect_enabled') or {}), before)

    def test_quickselect_settings_only_id_saves_without_changing_bet_catalog(self):
        def bet_ids():
            return [row['QuickSelectId'] for row in sim.api_bet_data({}, {}, 2001)['Data']['QuickSelects']]

        before = bet_ids()
        self.assertEqual(len(before), 16)
        self.assertNotIn(75, before)
        result = sim.api_update_member_quickselect({'QuickSelectIds': '1,75'}, 2001)
        self.assertEqual(result['Status'], 1)
        catalog = sim.api_personal_info(2001)['Data']['MemberQuickSelectList']
        self.assertEqual(len(catalog), 88)
        self.assertEqual({row['QuickSelectId'] for row in catalog if row['IsSelected']}, {1, 75})
        self.assertEqual(bet_ids(), before)

        st = sim._state()
        st['credit_reset_day'] = '2000-01-01'
        sim._save_json(sim.STATE_FILE, st)
        state = Path(sim.STATE_FILE)
        snapshot = state.read_bytes()
        for gid, ids in ((2001, '75,2147483647'), (2102, '75')):
            self.assertEqual(sim.api_update_member_quickselect({'QuickSelectIds': ids}, gid)['Status'], 2)
            self.assertEqual(state.read_bytes(), snapshot)

    def test_quickselect_uses_game_specific_settings_override(self):
        st = sim._state()
        st['personal_info_quickselect_list'] = {'2102': [{'QuickSelectId': 991, 'Name': 'QA option'}]}
        sim._save_json(sim.STATE_FILE, st)
        self.assertEqual(sim.api_update_member_quickselect({'QuickSelectIds': '991'}, 2102)['Status'], 1)
        self.assertEqual(sim.api_update_member_quickselect({'QuickSelectIds': '1'}, 2102)['Status'], 2)
        self.assertEqual(sim.api_personal_info(2102)['Data']['MemberQuickSelectList'],
                         [{'QuickSelectId': 991, 'Name': 'QA option', 'IsSelected': True}])

    def test_binding_ip_add_delete_and_failure_cases(self):
        r = sim.api_add_member_binding_ips({'BindingIps': ['1.1.1.1,2.2.2.2']})
        self.assertEqual(r, {'Status': 1, 'Data': '保存成功'})
        self.assertEqual(sim._state()['binding_ips'], ['1.1.1.1', '2.2.2.2'])
        self.assertEqual(sim.api_member_binding_ip()['Data']['BindIp'], ['1.1.1.1', '2.2.2.2'])

        bad = sim.api_add_member_binding_ips({'BindingIps': ['not-an-ip']})
        self.assertEqual(bad, {'Status': 2, 'Data': 'IP格式错误'})
        self.assertEqual(sim._state()['binding_ips'], ['1.1.1.1', '2.2.2.2'])

        too_many = sim.api_add_member_binding_ips({'BindingIps': ['3.3.3.3,4.4.4.4']})
        self.assertEqual(too_many, {'Status': 2, 'Data': '最多只能绑定3个IP'})
        self.assertEqual(sim._state()['binding_ips'], ['1.1.1.1', '2.2.2.2'])

        missing = sim.api_delete_member_binding_ip({'BindingIp': ['9.9.9.9']})
        self.assertEqual(missing, {'Status': 2, 'Data': '绑定IP不存在'})
        deleted = sim.api_delete_member_binding_ip({'BindingIp': ['1.1.1.1']})
        self.assertEqual(deleted, {'Status': 1, 'Data': '保存成功'})
        self.assertEqual(sim._state()['binding_ips'], ['2.2.2.2'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
