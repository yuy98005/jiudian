#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""会员方式投五类方案写操作闭环回归。"""
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'shared'))

import daxin_test_isolation  # noqa: F401
import sim  # noqa: E402


def body(payload):
    return {'data': [json.dumps(payload, ensure_ascii=False)]}


def valid_payload(kind):
    base = {
        'SettingName': '回归%s' % kind,
        'MoneyMode': '0',
        'MoneyReturnMode': '1',
        'MoneyBetList': '1,2',
        'MaxWinMoney': '0',
        'MaxLoseMoney': '0',
    }
    if kind == 'position':
        base['Details'] = [{'Position': '1', 'BetOption': ['11', '13']}]
    elif kind == 'double':
        base['Details'] = [{'Position': '1', 'BetOption': ['11'], 'IsPositiveBet': '1'}]
    elif kind == 'dragon':
        base.update({'IsBetSame': '1', 'MinLength': '2', 'LengthType': '1', 'DoubleType': ['11', '13']})
    elif kind == 'draw':
        base.update({'Position': '1', 'DrawResult': '11', 'BetOption': ['11', '12']})
    elif kind == 'track':
        base.update({'CarNo': '1', 'BetOption': ['1', '2']})
    return base


class WaybetWriteFlowTest(unittest.TestCase):
    def setUp(self):
        self._state_bytes = open(sim.STATE_FILE, 'rb').read()
        st = sim._state()
        st['waybet'] = {}
        sim._save_json(sim.STATE_FILE, st)

    def tearDown(self):
        tmp = sim.STATE_FILE + '.restoretmp'
        with open(tmp, 'wb') as f:
            f.write(self._state_bytes)
        os.replace(tmp, sim.STATE_FILE)

    def create(self, kind, gid):
        r = sim.handle('/WayBet/Create%s/' % kind.title(), {}, body(valid_payload(kind)), game_id=gid)
        self.assertEqual(r, {'Status': 1, 'Data': None})
        rows = sim.handle('/WayBet/List/', {}, {}, game_id=gid)['Data']['Settings']
        self.assertEqual(len(rows), 1)
        return rows[0]

    def test_five_waybet_kinds_create_detail_update_switch_delete(self):
        kind_map = {
            'position': 'Position', 'double': 'Double', 'dragon': 'Dragon',
            'draw': 'Draw', 'track': 'Track',
        }
        for kind, suffix in kind_map.items():
            with self.subTest(kind=kind):
                sim._state()['waybet'] = {}
                st = sim._state(); st['waybet'] = {}; sim._save_json(sim.STATE_FILE, st)
                row = self.create(kind, 2001)
                expected_names = {'position': '指定位置', 'double': '跟上期两面', 'dragon': '长龙投注', 'draw': '开某投某', 'track': '追号'}
                self.assertEqual(row['WayBetName'], expected_names[kind])
                self.assertEqual(row['GameId'], 0)  # 真实游戏内 List 行 GameId=0
                self.assertIsNone(row['GameName'])
                self.assertEqual(row['BetMoney'], '1')

                detail = sim.handle('/WayBet/Detail/', {'Id': [str(row['SettingId'])]}, {}, game_id=2001)
                self.assertEqual(detail['Status'], 1)
                self.assertGreaterEqual(len(detail['Data']), 1)

                edit = sim.handle('/WayBet/Get%sDetail/' % suffix, {'Id': [str(row['SettingId'])]}, {}, game_id=2001)
                self.assertEqual(edit['Status'], 1)
                self.assertEqual(edit['Data']['SettingId'], row['SettingId'])

                sw = sim.handle('/WayBet/SuspendOrRun/', {}, {
                    'Status': ['1'], 'SettingIds': [json.dumps([row['SettingId']])]
                }, game_id=2001)
                self.assertEqual(sw['Status'], 1)
                enabled = sim.handle('/WayBet/List/', {}, {}, game_id=2001)['Data']['Settings'][0]
                self.assertIs(enabled['IsEnabled'], True)  # 真实 List 输出 JSON boolean

                upd = valid_payload(kind)
                upd['SettingId'] = row['SettingId']
                upd['SettingName'] = '回归%s-已改' % kind
                r = sim.handle('/WayBet/Update%s/' % suffix, {}, body(upd), game_id=2001)
                self.assertEqual(r['Status'], 1)
                changed = sim.handle('/WayBet/List/', {}, {}, game_id=2001)['Data']['Settings'][0]
                self.assertEqual(changed['SettingName'], '回归%s-已改' % kind)
                self.assertIs(changed['IsEnabled'], True)  # 更新不偷改运行状态；真实输出 boolean

                dele = sim.handle('/WayBet/Delete/', {}, {'SettingIds': [json.dumps([row['SettingId']])]}, game_id=2001)
                self.assertEqual(dele['Status'], 1)
                self.assertEqual(sim.handle('/WayBet/List/', {}, {}, game_id=2001)['Data']['Settings'], [])

    def test_create_validation_rejects_missing_money_and_rules_without_mutation(self):
        for kind in ('position', 'double', 'dragon', 'draw', 'track'):
            with self.subTest(kind=kind):
                bad = valid_payload(kind)
                bad['MoneyBetList'] = ''
                r = sim.handle('/WayBet/Create%s/' % kind.title(), {}, body(bad), game_id=2001)
                self.assertEqual(r['Status'], 2)
                self.assertEqual(r['Data'], '投注金额参数错误')
                self.assertEqual(sim.handle('/WayBet/List/', {}, {}, game_id=2001)['Data']['Settings'], [])

    def test_doubling_money_list_must_strictly_increase(self):
        bad = valid_payload('position')
        bad['MoneyMode'] = '2'
        bad['MoneyBetList'] = '10,10,20'
        r = sim.handle('/WayBet/CreatePosition/', {}, body(bad), game_id=2001)
        self.assertEqual(r, {'Status': 2, 'Data': '翻倍金额必须递增且金额不能重复!!'})
        bad['MoneyBetList'] = '10,20,20'
        r = sim.handle('/WayBet/CreatePosition/', {}, body(bad), game_id=2001)
        self.assertEqual(r['Status'], 2)
        self.assertEqual(sim.handle('/WayBet/List/', {}, {}, game_id=2001)['Data']['Settings'], [])

    def test_double_create_skips_empty_betoption_rows(self):
        def eleven_rows(first_bet, include_positive):
            details = []
            for pos in range(1, 12):
                row = {'Position': str(pos), 'BetOption': []}
                if pos == 1:
                    row['BetOption'] = list(first_bet)
                    if include_positive:
                        row['IsPositiveBet'] = 'true'
                details.append(row)
            payload = valid_payload('double')
            payload['MoneyBetList'] = '2'
            payload['Details'] = details
            return payload

        def settings():
            return sim.handle('/WayBet/List/', {}, {}, game_id=2001)['Data']['Settings']

        empty = eleven_rows([], False)
        r = sim.handle('/WayBet/CreateDouble/', {}, body(empty), game_id=2001)
        self.assertEqual(r, {'Status': 2, 'Data': '最少须选取一项玩法'})
        self.assertEqual(settings(), [])

        missing_side = eleven_rows(['1'], False)
        r = sim.handle('/WayBet/CreateDouble/', {}, body(missing_side), game_id=2001)
        self.assertEqual(r, {'Status': 2, 'Data': '请选择正/反跟'})
        self.assertEqual(settings(), [])

        ok = eleven_rows(['1'], True)
        r = sim.handle('/WayBet/CreateDouble/', {}, body(ok), game_id=2001)
        self.assertEqual(r, {'Status': 1, 'Data': None})
        rows = settings()
        self.assertEqual(len(rows), 1)
        edit = sim.handle('/WayBet/GetDoubleDetail/', {'Id': [str(rows[0]['SettingId'])]}, {}, game_id=2001)
        self.assertEqual(edit['Status'], 1)
        self.assertEqual(len(edit['Data']['Details']), 1)
        self.assertEqual(edit['Data']['Details'][0], {
            'Position': '1', 'BetOption': ['1'], 'IsPositiveBet': 'true',
        })

    def test_type_specific_required_rule_errors(self):
        cases = {
            'position': ('Details', [], '请选择玩法!'),
            'double': ('Details', [], '最少须选取一项玩法'),
            'dragon': ('DoubleType', [], '未选择任何两面类型!'),
            'draw': ('Position', '', '未添加任何规则!'),
            'track': ('CarNo', '', '未添加任何规则!'),
        }
        for kind, (key, value, message) in cases.items():
            with self.subTest(kind=kind):
                bad = valid_payload(kind)
                bad[key] = value
                r = sim.handle('/WayBet/Create%s/' % kind.title(), {}, body(bad), game_id=2001)
                self.assertEqual(r['Status'], 2)
                self.assertEqual(r['Data'], message)

    def test_position_waybet_write_flow_all_nine_games(self):
        for gid in sim.GAME_CONFIGS:
            with self.subTest(game_id=gid):
                st = sim._state(); st['waybet'] = {}; sim._save_json(sim.STATE_FILE, st)
                row = self.create('position', gid)
                self.assertEqual(row['GameId'], 0)  # 真实游戏内 List 行 GameId=0/GameName=null
                self.assertIsNone(row['GameName'])
                sw = sim.handle('/WayBet/SuspendOrRun/', {}, {
                    'Status': ['1'], 'SettingIds': [json.dumps([row['SettingId']])]
                }, game_id=gid)
                self.assertEqual(sw['Status'], 1)
                dele = sim.handle('/WayBet/Delete/', {}, {'SettingIds': [json.dumps([row['SettingId']])]}, game_id=gid)
                self.assertEqual(dele['Status'], 1)
                self.assertEqual(sim.handle('/WayBet/List/', {}, {}, game_id=gid)['Data']['Settings'], [])

    def test_game_isolation_for_list_and_all_list(self):
        row1 = self.create('position', 2001)
        row2 = self.create('position', 2300)
        list2001 = sim.handle('/WayBet/List/', {}, {}, game_id=2001)['Data']['Settings']
        list2300 = sim.handle('/WayBet/List/', {}, {}, game_id=2300)['Data']['Settings']
        self.assertEqual([x['SettingId'] for x in list2001], [row1['SettingId']])
        self.assertEqual([x['SettingId'] for x in list2300], [row2['SettingId']])
        all_rows = sim.handle('/WayBet/AllList/', {}, {}, game_id=2001)['Data']['Settings']
        self.assertEqual({x['GameId'] for x in all_rows}, {2001, 2300})

    def test_invalid_delete_switch_and_detail_are_business_errors(self):
        row = self.create('position', 2001)
        for endpoint, payload in (
            ('/WayBet/Delete/', {'SettingIds': ['[]']}),
            ('/WayBet/SuspendOrRun/', {'Status': ['1'], 'SettingIds': ['[]']}),
            ('/WayBet/SuspendOrRun/', {'Status': ['9'], 'SettingIds': [json.dumps([row['SettingId']])]}),
        ):
            r = sim.handle(endpoint, {}, payload, game_id=2001)
            self.assertEqual(r['Status'], 2, endpoint)
            self.assertEqual(r['Data'], '参数错误')
        missing = sim.handle('/WayBet/Delete/', {}, {'SettingIds': ['[999999]']}, game_id=2001)
        self.assertEqual(missing, {'Status': 2, 'Data': '方案不存在'})
        detail = sim.handle('/WayBet/Detail/', {'Id': ['999999']}, {}, game_id=2001)
        self.assertEqual(detail, {'Status': 2, 'Data': '方案不存在'})
        edit = sim.handle('/WayBet/GetPositionDetail/', {'Id': ['999999']}, {}, game_id=2001)
        self.assertEqual(edit, {'Status': 2, 'Data': '方案不存在'})


if __name__ == '__main__':
    unittest.main(verbosity=2)
