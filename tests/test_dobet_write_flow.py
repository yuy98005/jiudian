#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""会员 PC/H5 下注写操作契约回归。"""
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'shared'))

import daxin_test_isolation  # noqa: F401
import sim  # noqa: E402


class DoBetWriteFlowTest(unittest.TestCase):
    def setUp(self):
        self._files = {}
        for fp in (sim.STATE_FILE, sim.BETS_FILE):
            with open(fp, 'rb') as f:
                self._files[fp] = f.read()
        self._orig_period_info = sim.period_info
        self._orig_business_open = sim.is_business_open
        sim.is_business_open = lambda ts=None: True
        info = dict(sim.period_info())
        info.update({'is_closed': False, 'close_cd': 100, 'draw_cd': 130})
        self.fake_info = info
        sim.period_info = lambda ts=None, game_id=None: self.fake_info
        sim._save_json(sim.STATE_FILE, {
            'open': True, 'paused': False, 'balance': 1000.0,
            'credit': 1000.0, 'adjust': {},
        })
        sim._save_json(sim.BETS_FILE, [])

    def tearDown(self):
        sim.period_info = self._orig_period_info
        sim.is_business_open = self._orig_business_open
        for fp, data in self._files.items():
            tmp = fp + '.restoretmp'
            with open(tmp, 'wb') as f:
                f.write(data)
            os.replace(tmp, fp)

    def visible_row(self, game_id, index=0):
        data = sim.api_bet_data({}, {}, game_id)['Data']
        rows = [r for r in data['OddsDatas'] if not int(r.get('IsPaused') or 0)]
        return data, rows[index]

    def payload(self, game_id, bet_items, period_no=None):
        data = sim.api_bet_data({}, {}, game_id)['Data']
        return {'betParams': [json.dumps({
            'BetItems': bet_items,
            'PeriodNo': period_no if period_no is not None else data['PeriodNo'],
        }, ensure_ascii=False)]}

    def test_valid_dobet_returns_frontend_item_schema_and_mutates_balance(self):
        data, row = self.visible_row(2001)
        before = sim._state()['balance']
        body = self.payload(2001, [{
            'BetNo': row['BetNo'], 'Odds': row['Odds'], 'BetMoney': 10,
        }])
        result = sim.api_do_bet(body, game_id=2001)
        self.assertEqual(result['Status'], 1)
        out = result['Data']
        self.assertEqual(set(out), {'BetWay','PeriodNo','BetItems','UseLastOdds','HandicapId','ThewaySettingId','ThewayTypeId','ThewayTypePkId','ThewayTypePkIds','PostTicks'})
        self.assertEqual(out['BetWay'], 1)
        self.assertEqual(out['PeriodNo'], data['PeriodNo'])
        self.assertEqual(len(out['BetItems']), 1)
        item = out['BetItems'][0]
        real_keys = {'BetId','SerialNo','BetNo','Odds','BetMoney','BetTime','Status','FailStatus','FailReason','SupposeWinMoney','CompareNumber','ChildItem','ChildItems','RefBetId','TargetBetId','SplitSerialNo','TargetBackendId','TargetCompanyId','FollowBetSettingId','WayBetPkId','WayBetMoney'}
        self.assertEqual(set(item), real_keys)
        self.assertEqual(item['Status'], 1)
        self.assertEqual(item['FailStatus'], 0)
        self.assertEqual(item['FailReason'], '已确定')
        self.assertEqual(item['SupposeWinMoney'], round(10 * (float(row['Odds']) - 1), 4))
        self.assertGreater(item['BetId'], 900000)
        self.assertGreater(item['SerialNo'], 0)
        self.assertEqual(sim._state()['balance'], round(before - 10, 2))
        stored = sim._bets()[0]
        self.assertEqual(stored['BetId'], item['BetId'])
        self.assertEqual(stored['GameId'], 2001)
        self.assertFalse(stored['IsCancel'])

    def test_real_200201_contract_values_are_exact(self):
        data = sim.api_bet_data({}, {}, 2001)['Data']
        row = next(x for x in data['OddsDatas'] if int(x.get('BetNo') or 0) == 200201)
        result = sim.api_do_bet(self.payload(2001, [{
            'BetNo': '200201', 'Odds': '2.1982', 'BetMoney': 2,
        }]), game_id=2001)
        item = result['Data']['BetItems'][0]
        self.assertEqual(item['BetNo'], 200201)
        self.assertIsInstance(item['BetNo'], int)
        self.assertEqual(item['Odds'], 2.1982)
        self.assertEqual(item['BetMoney'], 2)
        self.assertIsInstance(item['BetMoney'], int)
        self.assertEqual(item['SupposeWinMoney'], 2.3964)
        self.assertIsNone(item['CompareNumber'])
        self.assertIsNone(item['ChildItem'])
        self.assertIsNone(item['ChildItems'])
        for key in ('RefBetId','TargetBetId','SplitSerialNo','TargetBackendId','TargetCompanyId','FollowBetSettingId','WayBetPkId','WayBetMoney'):
            self.assertEqual(item[key], 0, key)
        stored = sim._bets()[0]
        self.assertEqual(stored['SerialNo'], item['SerialNo'])
        self.assertEqual(stored['MemberReturnWaterRate'], 0.865)

    def test_all_supported_game_types_return_same_write_contract(self):
        for gid in (2001, 2102, 2202, 2300):
            data, row = self.visible_row(gid)
            result = sim.api_do_bet(self.payload(gid, [{
                'BetNo': row['BetNo'], 'Odds': row['Odds'], 'BetMoney': 2,
            }]), game_id=gid)
            self.assertEqual(result['Status'], 1, gid)
            self.assertEqual(result['Data']['BetItems'][0]['Status'], 1, gid)
            self.assertEqual(result['Data']['PeriodNo'], data['PeriodNo'], gid)
        self.assertEqual(len(sim._bets()), 4)
        self.assertEqual({b['GameId'] for b in sim._bets()}, {2001, 2102, 2202, 2300})

    def test_invalid_or_empty_payload_is_business_error_not_fake_success(self):
        before_balance = sim._state()['balance']
        for body in ({}, {'betParams': ['{bad-json']}, {'betParams': [json.dumps({'BetItems': [], 'PeriodNo': 1})]}):
            result = sim.api_do_bet(body, game_id=2001)
            self.assertEqual(result['Status'], 2)
            self.assertEqual(result['Data'], '投注参数错误')
        self.assertEqual(sim._bets(), [])
        self.assertEqual(sim._state()['balance'], before_balance)

    def test_wrong_period_is_rejected_without_mutation(self):
        data, row = self.visible_row(2001)
        result = sim.api_do_bet(self.payload(2001, [{
            'BetNo': row['BetNo'], 'Odds': row['Odds'], 'BetMoney': 10,
        }], period_no=int(data['PeriodNo']) + 1), game_id=2001)
        self.assertEqual(result['Status'], 2)
        self.assertEqual(result['Data'], '期数参数不正确')
        self.assertEqual(sim._bets(), [])

    def test_stale_odds_returns_item_failure_and_does_not_mutate(self):
        data, row = self.visible_row(2001)
        result = sim.api_do_bet(self.payload(2001, [{
            'BetNo': row['BetNo'], 'Odds': round(float(row['Odds']) + 0.01, 4), 'BetMoney': 10,
        }]), game_id=2001)
        self.assertEqual(result['Status'], 1)
        item = result['Data']['BetItems'][0]
        self.assertEqual(item['Status'], 3)
        self.assertEqual(item['FailReason'], '赔率已变动，请确认后重新投注')
        self.assertEqual(item['Odds'], row['Odds'])
        self.assertEqual(sum(1 for x in result['Data']['BetItems'] if x.get('Status') == 1), 0)
        self.assertEqual(sim._bets(), [])
        self.assertEqual(sim._state()['balance'], 1000.0)

    def test_insufficient_balance_is_item_failure_and_does_not_mutate(self):
        data, row = self.visible_row(2001)
        result = sim.api_do_bet(self.payload(2001, [{
            'BetNo': row['BetNo'], 'Odds': row['Odds'], 'BetMoney': 1001,
        }]), game_id=2001)
        item = result['Data']['BetItems'][0]
        self.assertEqual(item['Status'], 3)
        self.assertEqual(item['FailReason'], '余额不足')
        self.assertEqual(sim._bets(), [])
        self.assertEqual(sim._state()['balance'], 1000.0)

    def test_h5_layout1_obj_wrapper_payload_is_accepted(self):
        """H5 Layout_1 真实浏览器提交项带 Obj 包装；服务端必须按顶层 BetNo/Odds/BetMoney 记账。"""
        data, row = self.visible_row(2001)
        body = self.payload(2001, [{
            'Obj': {
                'MarketTypeId': row.get('MarketTypeId'), 'BetNo': row['BetNo'],
                'Odds': row['Odds'], 'IsPaused': row.get('IsPaused', 0),
            },
            'BetNo': row['BetNo'], 'Odds': row['Odds'], 'BetMoney': 2,
        }])
        result = sim.api_do_bet(body, game_id=2001)
        self.assertEqual(result['Status'], 1)
        item = result['Data']['BetItems'][0]
        self.assertEqual(item['Status'], 1)
        self.assertEqual(item['BetNo'], row['BetNo'])
        self.assertEqual(item['BetMoney'], 2)
        stored = sim._bets()[0]
        self.assertEqual(stored['GameId'], 2001)
        self.assertEqual(stored['BetNo'], row['BetNo'])
        self.assertEqual(stored['BetMoney'], 2)

    def test_child_combinations_count_toward_total_liability(self):
        data, row = self.visible_row(2001)
        result = sim.api_do_bet(self.payload(2001, [{
            'BetNo': row['BetNo'], 'Odds': row['Odds'], 'BetMoney': 10,
            'ChildItem': '1,2,3', 'ChildItems': ['1,2', '1,3', '2,3'],
        }]), game_id=2001)
        item = result['Data']['BetItems'][0]
        self.assertEqual(item['Status'], 1)
        self.assertEqual(item['ChildItems'], ['1,2', '1,3', '2,3'])
        self.assertNotIn('TotalBetMoney', result['Data'])
        self.assertEqual(sim._state()['balance'], 970.0)
        stored = sim._bets()[0]
        self.assertEqual(stored['BetUnitCount'], 3)
        self.assertEqual(stored['TotalBetMoney'], 30)


if __name__ == '__main__':
    unittest.main(verbosity=2)
