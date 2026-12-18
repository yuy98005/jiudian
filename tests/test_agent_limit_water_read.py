"""代理与会员的退水表单读侧合同。"""
import copy
from pathlib import Path
import unittest
from unittest.mock import patch

import daxin_test_isolation  # noqa: F401
import sim


def settings(**fields):
    item = dict(MarketTypeId='21001', **fields)
    return {'2001': {'LimitWaterSetting': [item]}}


class LimitWaterReadTest(unittest.TestCase):
    def test_shared_limit_template_only_changes_normal_amounts(self):
        root = Path(__file__).resolve().parents[1]
        agent = root / 'daxin-agent/webroot'
        paths = [agent / 'g']
        paths.extend(agent / f'game-assets/type{i}' for i in range(1, 5))
        for path in paths:
            with self.subTest(path=path):
                source = (path / 'Htmls/Account/account_returnwater.html').read_bytes()
                view = sim.render_limit_water_view(source).decode()
                for field, count in (('OneBetMax', 2), ('OneItemMax', 1)):
                    flag = 'setting.Parent' + field + 'Unlimited'
                    attr = ' max="{{setting.Parent' + field + '}}"'
                    guarded = '{{if !' + flag + '}}' + attr + '{{/if}}'
                    self.assertEqual(view.count(guarded), count)
                    label = '{{if ' + flag + '}}<small>上级不限</small>{{/if}}'
                    self.assertEqual(view.count(label), 1)
                    view = view.replace(guarded, attr).replace(label, '')
                self.assertEqual(view.split(), source.decode().split())

    def setUp(self):
        self.parent = dict(MemberId=30, MemberLevel=3, ParentId=20, LimitWaterSettings=settings(
            OneBetMin='5', OneBetMax='32000', OneItemMax='160000',
            WaterSetting=[dict(HandicapId='1', WaterRate='0.812')]))
        self.child = dict(MemberId=40, MemberLevel=4, ParentId=30)
        self.rows = {30: self.parent, 40: self.child}
        lookup = patch.object(sim, '_agent_account_find', side_effect=lambda mid: self.rows.get(int(mid)))
        lookup.start()
        self.addCleanup(lookup.stop)

    def read(self, mid=40, gid=2001):
        query = {'MemberId': mid, 'GameId': gid}
        before = copy.deepcopy(self.rows)
        data = sim.handle('/Member/GetMemberQuickLimitWater', query, {}, end='agent')['Data']
        other = sim.handle('/Member/GetLimitWaterSetting', query, {}, end='agent')['Data']
        self.assertEqual(self.rows, before)
        self.assertEqual(data['LimitWaterSetting'], other['LimitWaterSetting'])
        for key in ('BalanceGroup', 'WaterStep', 'IsCanNotModifyWater', 'GameType'):
            self.assertEqual(data[key], other[key])
        return data['LimitWaterSetting']

    def test_sparse_agent_keeps_template_and_other_plates(self):
        template = sim._agent_returnwater_template()['LimitWaterSetting']
        rows = self.read(30)
        self.assertEqual(rows[1:], template[1:])
        first = rows[0]
        self.assertTrue(first.keys() >= template[0].keys())
        cells = first['WaterSettingList']
        self.assertEqual(cells[1:], template[0]['WaterSettingList'][1:])
        self.assertEqual(cells[0], dict(template[0]['WaterSettingList'][0], ReturnWaterRate='0.812'))
        self.assertEqual(first['OneBetMax'], '32000')

    def test_direct_parent_defaults_and_caps(self):
        for level in (4, 11):
            self.child['MemberLevel'] = level
            item = self.read()[0]
            for key, value in [('OneBetMin', '5'), ('OneBetMax', '32000'), ('OneItemMax', '160000')]:
                self.assertEqual((item[key], item['Parent'+key]), (value, value))
            water = item['WaterSettingList'][0]
            self.assertEqual((water['ReturnWaterRate'], water['ReturnWaterRateLimit']), ('0.812', '0.812'))

    def test_saved_values_including_zero_and_legacy_cells_survive(self):
        self.child['LimitWaterSettings'] = settings(
            OneBetMin='6', OneBetMax='33000', OneItemMax=0,
            WaterSettingList=[dict(HandicapId=2, ReturnWaterRate='1.235', Extra=7)],
            WaterSetting=[dict(HandicapId=1, WaterRate=0)])
        for level in (4, 11):
            self.child['MemberLevel'] = level
            item = self.read()[0]
            self.assertEqual((item['OneBetMax'], item['ParentOneBetMax']), ('33000', '32000'))
            self.assertEqual((item['OneBetMin'], item['OneItemMax']), ('6', 0))
            a, b = item['WaterSettingList'][:2]
            self.assertEqual((a['ReturnWaterRate'], a['ReturnWaterRateLimit']), (0, '0.812'))
            self.assertEqual((b['ReturnWaterRate'], b['Extra']), ('1.235', 7))

    def test_caps_never_cross_game_group_or_generation(self):
        self.assertEqual(self.read(gid=2002)[0]['ParentOneBetMax'], 50000)
        self.parent['LimitWaterSettings']['2001']['EarnWaterHandicap'] = [{'BalanceGroup': 2}]
        self.assertEqual(self.read()[0]['ParentOneBetMax'], 50000)
        self.rows[20] = dict(MemberId=20, LimitWaterSettings=settings(OneBetMax=90))
        self.parent.pop('LimitWaterSettings')
        self.assertEqual(self.read()[0]['ParentOneBetMax'], 50000)

    def test_only_agent_dispatch_uses_controlled_view(self):
        self.parent['LimitWaterSettings'] = settings(OneBetMax=0, OneItemMax='0')
        query = dict(MemberId=40, GameId=2001, end='agent', agent_view=True)
        for name, direct in [('GetMemberQuickLimitWater', sim.api_agent_member_quick_limit_water),
                             ('GetLimitWaterSetting', sim.api_agent_limit_water_setting)]:
            path = '/Member/' + name
            legacy = direct(query)
            self.assertEqual(legacy, sim.handle(path, query, {}))
            self.assertEqual(legacy, sim.handle(path, query, {}, end='admin'))
            item = legacy['Data']['LimitWaterSetting'][0]
            self.assertEqual(item['ParentOneBetMax'], 50000)
            self.assertNotIn('ParentOneBetMaxUnlimited', item)
            if name == 'GetLimitWaterSetting':
                self.assertFalse({'BalanceGroup', 'WaterStep', 'IsCanNotModifyWater', 'GameType'} & legacy['Data'].keys())

    def test_zero_caps_keep_child_values_and_template_defaults(self):
        self.parent['LimitWaterSettings'] = settings(OneBetMax=0, OneItemMax='0.00')
        template = sim._agent_returnwater_template()['LimitWaterSetting'][0]
        for level in (4, 11):
            self.child['MemberLevel'] = level
            for values in ({}, {'OneBetMax': '50', 'OneItemMax': 100}):
                self.child['LimitWaterSettings'] = settings(**values)
                item = self.read()[0]
                for field in ('OneBetMax', 'OneItemMax'):
                    self.assertEqual(item[field], values.get(field, template[field]))
                    self.assertEqual(item['Parent'+field], 0)
                    self.assertIs(item['Parent'+field+'Unlimited'], True)

    def test_missing_and_invalid_caps_are_not_unlimited(self):
        self.child['LimitWaterSettings'] = settings(ParentOneBetMaxUnlimited=True, ParentOneItemMaxUnlimited=True)
        for invalid in (None, '', False, 'bad', -1):
            self.parent['LimitWaterSettings'] = settings(OneBetMax=invalid, OneItemMax=150)
            item = self.read()[0]
            self.assertEqual((item['ParentOneBetMax'], item['ParentOneItemMax']), (50000, 150))
            self.assertNotIn('ParentOneBetMaxUnlimited', item)
            self.assertNotIn('ParentOneItemMaxUnlimited', item)

    def test_zero_rate_is_a_real_parent_cap(self):
        self.parent['LimitWaterSettings'] = settings(OneBetMax='0',
            WaterSettingList=[dict(HandicapId=1, ReturnWaterRate=0)])
        item = self.read()[0]
        self.assertEqual(item['ParentOneBetMax'], 0)
        self.assertTrue(item['ParentOneBetMaxUnlimited'])
        self.assertEqual(item['WaterSettingList'][0]['ReturnWaterRateLimit'], 0)


if __name__ == '__main__':
    unittest.main()
