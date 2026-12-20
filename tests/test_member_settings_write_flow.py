#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""会员个人设置类写操作闭环：快选、绑定 IP。"""
import copy
import json
import os
import sys
import unittest
from unittest.mock import patch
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

    def test_k3_personal_limits_use_current_plate_catalog_without_settings(self):
        catalog = json.loads((Path(ROOT) / 'docs/data/game-catalog.json').read_text())
        groups = catalog['families']['k3']['setting_groups']
        self.assertEqual(len(groups), 28)
        for hid, plate in [(1, 'A'), (3, 'C')]:
            row = {'HandicapId': hid, 'ParentHandicapIds': [1, 3]}
            with self.subTest(plate=plate), patch.object(sim, '_member_context', return_value={'row': row}):
                data = sim.api_personal_info(2300)['Data']
                self.assertEqual(data['HandicapIds'], [hid])
                rows = data['LimitWaters']
                self.assertEqual(len(rows), len(groups))
                self.assertEqual([r['MarketTypeName'] for r in rows[:14]], [f'{n}点' for n in range(4, 18)])
                for item, group in zip(rows, groups):
                    self.assertEqual((item['MarketTypeId'], item['MarketTypeName'], item['MarketTypeSubName']),
                                     (group['id'], group['name'], ''))
                    self.assertEqual((item['OneBetMin'], item['OneBetMax'], item['OneItemMax']),
                                     (group['one_bet_min'], group['one_bet_max'], group['one_item_max']))
                    self.assertEqual(item['WaterSettingList'], [dict(
                        HandicapId=hid, MarketTypeId=group['id'], MarketTypeName=plate,
                        ReturnWaterRate=group['handicaps'][plate]['full_water'], ReturnWaterRateLimit=0)])

    def test_k3_personal_limits_keep_configured_rows_and_current_water(self):
        setting = dict(MarketTypeId=13101, OneBetMin=7, OneBetMax=111, OneItemMax=333,
                       WaterSetting=[dict(HandicapId=1, WaterRate=.25), dict(HandicapId=3, WaterRate=1.75)])
        for hid, rate in [(1, .25), (3, 1.75)]:
            row = dict(HandicapId=hid, ParentHandicapIds=[1, 3],
                       LimitWaterSettings={'2300': {'LimitWaterSetting': [setting]}})
            with self.subTest(hid=hid), patch.object(sim, '_member_context', return_value={'row': row}):
                item, = sim.api_personal_info(2300)['Data']['LimitWaters']
                self.assertEqual((item['MarketTypeId'], item['OneBetMin'], item['OneBetMax'],
                                  item['OneItemMax']), (13101, 7, 111, 333))
                cell, = item['WaterSettingList']
                self.assertEqual((cell['HandicapId'], cell['ReturnWaterRate']), (hid, rate))

    def test_explicit_point_labels_only_for_2300(self):
        ids = [*range(13101, 13115), 13115, 13130, 99999, 13001]
        settings = [dict(MarketTypeId=i, OneBetMin=7, OneBetMax=i, OneItemMax=i + 30000,
                         WaterSetting=[dict(HandicapId=1, WaterRate=.25), dict(HandicapId=3, WaterRate=1.75)])
                    for i in ids]
        for gid in (2300, 2301):
            row = dict(HandicapId=3, ParentHandicapIds=[1, 3],
                       LimitWaterSettings={str(gid): {'LimitWaterSetting': settings}})
            with self.subTest(gid=gid), patch.object(sim, '_member_context', return_value={'row': row}):
                rows = sim.api_personal_info(gid)['Data']['LimitWaters']
                self.assertEqual([r['MarketTypeId'] for r in rows], ids)
                points = [f'{n}点' for n in range(4, 18)] if gid == 2300 else list(map(str, ids[:14]))
                self.assertEqual([r['MarketTypeName'] for r in rows], points + ['13115', '13130', '99999', '点数'])
                for r, mid in zip(rows, ids):
                    self.assertEqual((r['OneBetMin'], r['OneBetMax'], r['OneItemMax']), (7, mid, mid + 30000))
                    self.assertEqual(r['WaterSettingList'], [dict(
                        HandicapId=3, MarketTypeId=mid, MarketTypeName='C',
                        ReturnWaterRate=1.75, ReturnWaterRateLimit=0)])

    def test_quickselect_save_is_game_isolated_and_reflected_in_personal_info(self):
        r = sim.api_update_member_quickselect({'QuickSelectIds': ['1,3']}, 2001)
        self.assertEqual(r, {'Status': 1, 'Data': '保存成功'})
        r = sim.api_update_member_quickselect({'QuickSelectIds': ['1']}, 2102)
        self.assertEqual(r['Status'], 1)
        st = sim._state()
        key = sim._member_setting_key(sim._member_context(None))
        self.assertEqual(st['quickselect_enabled'][key]['2001'], ['1', '3'])
        self.assertEqual(st['quickselect_enabled'][key]['2102'], ['1'])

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
        before = copy.deepcopy(sim._state().get('quickselect_enabled') or {})
        for gid, value in ((2001, '999999'), (2102, '23021'), (2300, '1'), (2001, 'abc')):
            r = sim.api_update_member_quickselect({'QuickSelectIds': [value]}, gid)
            self.assertEqual(r, {'Status': 2, 'Data': '参数错误'}, (gid, value))
        self.assertEqual((sim._state().get('quickselect_enabled') or {}), before)

    def _explicit_member_query(self, member_id=None):
        if member_id is None:
            ctx = sim._member_context(None)
            member_id = ctx.get('member_id')
        self.assertTrue(member_id)
        return {'_local_memberid': [str(member_id)]}

    def _board_quickselect_ids(self, query, end='member'):
        payload = sim.handle('/Bet/GetBetData', query, {}, game_id=2001, end=end)
        return [row['QuickSelectId'] for row in payload['Data']['QuickSelects']]

    def test_quickselect_settings_only_id_saves_without_changing_bet_catalog(self):
        query = self._explicit_member_query()

        def bet_ids():
            return self._board_quickselect_ids(query)

        before = bet_ids()
        self.assertEqual(len(before), 16)
        self.assertNotIn(75, before)
        result = sim.api_update_member_quickselect({'QuickSelectIds': '1,75'}, 2001, query)
        self.assertEqual(result['Status'], 1)
        catalog = sim.api_personal_info(2001, query)['Data']['MemberQuickSelectList']
        self.assertEqual(len(catalog), 88)
        self.assertEqual({row['QuickSelectId'] for row in catalog if row['IsSelected']}, {1, 75})
        # 目录外项目仍不进入盘面；盘面只保留已保存且属于原盘面目录的项。
        self.assertEqual(bet_ids(), [1])
        self.assertNotIn(75, bet_ids())

        st = sim._state()
        st['credit_reset_day'] = '2000-01-01'
        sim._save_json(sim.STATE_FILE, st)
        state = Path(sim.STATE_FILE)
        snapshot = state.read_bytes()
        for gid, ids in ((2001, '75,2147483647'), (2102, '75')):
            self.assertEqual(sim.api_update_member_quickselect({'QuickSelectIds': ids}, gid, query)['Status'], 2)
            self.assertEqual(state.read_bytes(), snapshot)

    def test_board_quickselects_follow_saved_selection_and_keep_empty_default(self):
        query = self._explicit_member_query()

        def bet_ids():
            return [str(x) for x in self._board_quickselect_ids(query)]

        original = [str(x) for x in list(range(1, 15)) + [23021, 23022]]
        self.assertEqual(bet_ids(), original)
        changed = [item for item in original if item != '1']
        self.assertEqual(sim.api_update_member_quickselect(
            {'QuickSelectIds': ','.join(changed)}, 2001, query)['Status'], 1)
        self.assertEqual(bet_ids(), changed)
        self.assertNotIn('1', bet_ids())
        self.assertEqual(sim.api_update_member_quickselect(
            {'QuickSelectIds': ','.join(original)}, 2001, query)['Status'], 1)
        self.assertEqual(bet_ids(), original)
        self.assertEqual(sim.api_update_member_quickselect(
            {'QuickSelectIds': ''}, 2001, query)['Status'], 1)
        info = sim.api_personal_info(2001, query)['Data']['MemberQuickSelectList']
        self.assertFalse(any(row.get('IsSelected') for row in info))
        self.assertEqual(bet_ids(), original)

    def test_admin_and_agent_bet_data_keep_blueprint_when_member_saved_quickselect(self):
        query = self._explicit_member_query()
        original = [str(x) for x in list(range(1, 15)) + [23021, 23022]]
        changed = [item for item in original if item != '1']
        self.assertEqual(sim.api_update_member_quickselect(
            {'QuickSelectIds': ','.join(changed)}, 2001, query)['Status'], 1)
        self.assertEqual([str(x) for x in self._board_quickselect_ids(query)], changed)

        admin_ids = [str(x) for x in self._board_quickselect_ids({}, end='admin')]
        self.assertEqual(admin_ids, original)
        admin_with_member_ids = [str(x) for x in self._board_quickselect_ids(query, end='admin')]
        self.assertEqual(admin_with_member_ids, original)

        agent_row = next(
            row for row in (sim._state().get('agent_accounts') or [])
            if int(row.get('MemberLevel') or 0) != 11)
        agent_query = {'_local_memberid': [str(agent_row['MemberId'])]}
        agent_ids = [str(x) for x in self._board_quickselect_ids(agent_query, end='agent')]
        self.assertEqual(agent_ids, original)
        agent_with_member_ids = [str(x) for x in self._board_quickselect_ids(query, end='agent')]
        self.assertEqual(agent_with_member_ids, original)

        # 无显式会员身份时不回落默认会员的已保存勾选。
        self.assertEqual([str(x) for x in self._board_quickselect_ids({})], original)

    def test_quickselect_uses_game_specific_settings_override(self):
        st = sim._state()
        st['personal_info_quickselect_list'] = {'2102': [{'QuickSelectId': 991, 'Name': 'QA option'}]}
        sim._save_json(sim.STATE_FILE, st)
        self.assertEqual(sim.api_update_member_quickselect({'QuickSelectIds': '991'}, 2102)['Status'], 1)
        self.assertEqual(sim.api_update_member_quickselect({'QuickSelectIds': '1'}, 2102)['Status'], 2)
        self.assertEqual(sim.api_personal_info(2102)['Data']['MemberQuickSelectList'],
                         [{'QuickSelectId': 991, 'Name': 'QA option', 'IsSelected': True}])

    def test_quickselect_selection_is_isolated_per_member(self):
        st = sim._state()
        accounts = st.setdefault('agent_accounts', [])
        for mid, account in ((940001, 'qa_quick_a'), (940002, 'qa_quick_b')):
            accounts.append({'MemberId': mid, 'MemberLevel': 11, 'Account': account,
                             'CustomAccount': account, 'ParentId': 900000})
        st['personal_info_quickselect_list'] = {'2001': [
            {'QuickSelectId': 98701, 'Name': 'QA choice A'},
            {'QuickSelectId': 98702, 'Name': 'QA choice B'}]}
        sim._save_json(sim.STATE_FILE, st)

        def selected(mid):
            info = sim.api_personal_info(2001, {'_local_memberid': str(mid)})['Data']
            return {int(x['QuickSelectId']) for x in info['MemberQuickSelectList'] if x['IsSelected']}

        self.assertEqual(sim.api_update_member_quickselect(
            {'QuickSelectIds': '98701'}, 2001, {'_local_memberid': '940001'})['Status'], 1)
        self.assertEqual(selected(940001), {98701})
        self.assertEqual(selected(940002), set())
        self.assertEqual(sim.api_update_member_quickselect(
            {'QuickSelectIds': '98702'}, 2001, {'_local_memberid': '940002'})['Status'], 1)
        self.assertEqual(selected(940001), {98701})
        self.assertEqual(selected(940002), {98702})

    def test_personal_info_limit_waters_read_back_account_config(self):
        st = sim._state()
        st.setdefault('agent_accounts', []).extend([
            {'MemberId': 914980, 'MemberLevel': 2, 'Account': 'qa_profile_parent'},
            {'MemberId': 914981, 'MemberLevel': 11, 'ParentId': 914980, 'Account': 'qa_profile_a',
             'CustomAccount': 'qa_profile_a', 'MoneyType': 1},
            {'MemberId': 914982, 'MemberLevel': 11, 'ParentId': 914980, 'Account': 'qa_profile_b',
             'CustomAccount': 'qa_profile_b', 'MoneyType': 1},
        ])
        sim._save_json(sim.STATE_FILE, st)
        settings = [{'MarketTypeId': 21002, 'OneBetMin': 7, 'OneBetMax': 123, 'OneItemMax': 234,
                     'WaterSetting': [{'HandicapId': i, 'WaterRate': rate}
                                      for i, rate in enumerate((0.5, 1.25, 1.5), 1)]}]
        payload = {'MemberId': 914981, 'GameId': 2001, 'LimitWaterSetting': settings,
                   'EarnWaterHandicap': [{'HandicapIds': [3], 'ParentHandicapIds': [1, 2, 3]}]}
        query = {'_local_memberid': 914980, 'GameId': 2001, 'MemberId': 914981}
        self.assertEqual(sim.api_agent_update_member_limit_water({'Data': json.dumps(payload)}, query)['Status'], 1)

        info = sim.api_personal_info(2001, {'_local_memberid': '914981'})['Data']
        row = next(x for x in info['LimitWaters'] if int(x['MarketTypeId']) == 21002)
        self.assertEqual([row['OneBetMin'], row['OneBetMax'], row['OneItemMax']], [7, 123, 234])
        self.assertEqual([(w['HandicapId'], w['ReturnWaterRate']) for w in row['WaterSettingList']],
                         [(3, 1.5)])
        self.assertEqual(info['HandicapIds'], [3])
        self.assertEqual(info['HandicapNames'], 'C')

        other = sim.api_personal_info(2001, {'_local_memberid': '914982'})['Data']
        untouched = next(x for x in other['LimitWaters'] if int(x['MarketTypeId']) == 21002)
        self.assertEqual([untouched['OneBetMin'], untouched['OneBetMax'], untouched['OneItemMax']],
                         [2, 100000, 1000000])
        self.assertEqual(other['HandicapIds'], [1])

    def test_personal_info_other_game_lists_only_account_markets(self):
        st = sim._state()
        st.setdefault('agent_accounts', []).extend([
            {'MemberId': 914990, 'MemberLevel': 2, 'Account': 'qa_other_parent'},
            {'MemberId': 914991, 'MemberLevel': 11, 'ParentId': 914990, 'Account': 'qa_other_a',
             'CustomAccount': 'qa_other_a', 'MoneyType': 1},
        ])
        sim._save_json(sim.STATE_FILE, st)
        payload = {'MemberId': 914991, 'GameId': 2102, 'EarnWaterHandicap': [{'HandicapIds': [1]}], 'LimitWaterSetting': [{
            'MarketTypeId': 1101, 'OneBetMin': 5, 'OneBetMax': 55, 'OneItemMax': 555,
            'WaterSetting': [{'HandicapId': 1, 'WaterRate': 0.7}]}]}
        query = {'_local_memberid': 914990, 'GameId': 2102, 'MemberId': 914991}
        self.assertEqual(sim.api_agent_update_member_limit_water({'Data': json.dumps(payload)}, query)['Status'], 1)

        info = sim.api_personal_info(2102, {'_local_memberid': '914991'})['Data']
        self.assertEqual([int(x['MarketTypeId']) for x in info['LimitWaters']], [1101])
        self.assertEqual([info['LimitWaters'][0][k] for k in ('OneBetMin', 'OneBetMax', 'OneItemMax')],
                         [5, 55, 555])

    def test_personal_info_handicap_water_columns_follow_handicap_id(self):
        st = sim._state()
        st.setdefault('agent_accounts', []).extend([
            {'MemberId': 914995, 'MemberLevel': 2, 'Account': 'qa_order_parent'},
            {'MemberId': 914996, 'MemberLevel': 11, 'ParentId': 914995, 'Account': 'qa_order_a',
             'CustomAccount': 'qa_order_a', 'MoneyType': 1},
        ])
        sim._save_json(sim.STATE_FILE, st)
        # 代理端接受完整三盘但保存顺序为 C/A/B；会员只显示 C 格
        settings = [{'MarketTypeId': 21002, 'OneBetMin': 7, 'OneBetMax': 123, 'OneItemMax': 234,
                     'WaterSetting': [{'HandicapId': 3, 'WaterRate': 1.75},
                                      {'HandicapId': 1, 'WaterRate': 0.55},
                                      {'HandicapId': 2, 'WaterRate': 1.15}]}]
        payload = {'MemberId': 914996, 'GameId': 2001, 'LimitWaterSetting': settings,
                   'EarnWaterHandicap': [{'HandicapIds': [3], 'ParentHandicapIds': [1, 2, 3]}]}
        query = {'_local_memberid': 914995, 'GameId': 2001, 'MemberId': 914996}
        self.assertEqual(sim.api_agent_update_member_limit_water({'Data': json.dumps(payload)}, query)['Status'], 1)

        info = sim.api_personal_info(2001, {'_local_memberid': '914996'})['Data']
        self.assertEqual(info['HandicapIds'], [3])
        self.assertEqual(info['HandicapNames'], 'C')
        row = next(x for x in info['LimitWaters'] if int(x['MarketTypeId']) == 21002)
        self.assertEqual([(w['HandicapId'], w['ReturnWaterRate']) for w in row['WaterSettingList']],
                         [(3, 1.75)])

    def test_personal_info_other_game_row_has_display_play_name(self):
        st = sim._state()
        st.setdefault('agent_accounts', []).extend([
            {'MemberId': 914997, 'MemberLevel': 2, 'Account': 'qa_name_parent'},
            {'MemberId': 914998, 'MemberLevel': 11, 'ParentId': 914997, 'Account': 'qa_name_a',
             'CustomAccount': 'qa_name_a', 'MoneyType': 1},
        ])
        sim._save_json(sim.STATE_FILE, st)
        payload = {'MemberId': 914998, 'GameId': 2102, 'EarnWaterHandicap': [{'HandicapIds': [1]}], 'LimitWaterSetting': [{
            'MarketTypeId': 1002, 'OneBetMin': 19, 'OneBetMax': 579, 'OneItemMax': 689,
            'WaterSetting': [{'HandicapId': 1, 'WaterRate': 0.65}]}]}
        query = {'_local_memberid': 914997, 'GameId': 2102, 'MemberId': 914998}
        self.assertEqual(sim.api_agent_update_member_limit_water({'Data': json.dumps(payload)}, query)['Status'], 1)

        info = sim.api_personal_info(2102, {'_local_memberid': '914998'})['Data']
        row = info['LimitWaters'][0]
        self.assertEqual(int(row['MarketTypeId']), 1002)
        # type2 模板只在 MarketTypeSubName 为空串时渲染玩法名称单元格
        self.assertEqual(row['MarketTypeSubName'], '')
        self.assertEqual(row['MarketTypeName'], '总和大小')
        self.assertEqual([(w['HandicapId'], w['ReturnWaterRate']) for w in row['WaterSettingList']],
                         [(1, 0.65)])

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
