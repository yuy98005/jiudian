#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""会员 PC/H5 下注写操作契约回归。"""
import io
import json
import os
import sys
import unittest
from unittest import mock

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

    def payload(self, game_id, bet_items, period_no=None, handicap_id=None):
        data = sim.api_bet_data({}, {}, game_id)['Data']
        payload = {
            'BetItems': bet_items,
            'PeriodNo': period_no if period_no is not None else data['PeriodNo'],
        }
        if handicap_id is not None:
            payload['HandicapId'] = handicap_id
        return {'betParams': [json.dumps(payload, ensure_ascii=False)]}

    def install_handicap_member(self, member_id=915621, own=(1, 2), parent=(1, 2),
                                water=(1, 2), include_earn=True):
        st = sim._state()
        account = 'qa_handicap_%d' % member_id
        settings = {
            'LimitWaterSetting': [{
                'MarketTypeId': 21002, 'OneBetMin': 2, 'OneBetMax': 100000, 'OneItemMax': 1000000,
                'WaterSetting': [
                    {'HandicapId': hid, 'MarketTypeId': 21002,
                     'WaterRate': 0.865 if hid == 1 else 3.005}
                    for hid in water
                ],
            }],
        }
        if include_earn:
            settings['EarnWaterHandicap'] = [{
                'BalanceGroup': 1, 'HandicapIds': list(own), 'ParentHandicapIds': list(parent),
            }]
        st.setdefault('agent_accounts', []).extend([
            {'MemberId': member_id - 1, 'MemberLevel': 3, 'Account': account + '_parent'},
            {'MemberId': member_id, 'MemberLevel': 11, 'ParentId': member_id - 1,
             'Account': account, 'CustomAccount': account, 'MoneyType': 1,
             'Balance': 1000, 'Amount': 1000, 'LimitWaterSettings': {'2002': settings}},
        ])
        sim._save_json(sim.STATE_FILE, st)
        return {'_local_memberid': [str(member_id)]}, account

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

    def test_personal_info_shows_one_legacy_handicap(self):
        query, _account = self.install_handicap_member()
        info = sim.api_personal_info(2002, query)['Data']
        self.assertEqual(info['HandicapIds'], [1])
        self.assertEqual(info['HandicapNames'], 'A')
        water_row = next(row for row in info['LimitWaters'] if int(row['MarketTypeId']) == 21002)
        self.assertEqual([(w['HandicapId'], w['ReturnWaterRate']) for w in water_row['WaterSettingList']],
                         [(1, 0.865)])

    def test_member_rejects_missing_multiple_or_invalid_plates(self):
        self.install_handicap_member()
        before = sim._agent_account_find(915621)
        for ids in ([], [1, 2], [1, 1], [0], [10], [3], [True], '1'):
            with self.subTest(ids=ids):
                payload = dict(before['LimitWaterSettings']['2002'], MemberId=915621,
                               GameId=2002, EarnWaterHandicap=[{'HandicapIds': ids}])
                result = sim.api_agent_update_member_limit_water({'Data': json.dumps(payload)})
                self.assertEqual(result['Status'], 2)
                self.assertEqual(sim._agent_account_find(915621), before)

    def test_agent_choices_remain_multiple_and_member_defaults_to_a(self):
        query, _ = self.install_handicap_member(include_earn=False)
        self.assertEqual(sim.api_personal_info(2001, query)['Data']['HandicapIds'], [1])
        for mid, expected in ((915620, list(range(1, 10))), (915621, [1])):
            page = sim.api_agent_member_quick_limit_water({'MemberId': mid})['Data']
            self.assertEqual(page['EarnWaterHandicap'][0]['HandicapIds'], expected)
        payload = {'MemberId': 915620, 'GameId': 2002,
                   'EarnWaterHandicap': [{'HandicapIds': [1, 2]}],
                   'LimitWaterSetting': [{'MarketTypeId': 21002, 'WaterSetting': [
                       {'HandicapId': 1, 'WaterRate': 0.5}, {'HandicapId': 2, 'WaterRate': 1.5}]}]}
        self.assertEqual(sim.api_agent_update_member_limit_water({'Data': json.dumps(payload)})['Status'], 1)
        saved = sim._agent_account_find(915620)['LimitWaterSettings']['2002']
        self.assertEqual(saved['EarnWaterHandicap'][0]['HandicapIds'], [1, 2])

    def test_agent_plate_round_trip(self):
        pool = list(range(1, 10))
        query, _ = self.install_handicap_member(own=[1], parent=pool, water=pool)
        agent = {'MemberId': ['915621'], 'GameId': ['2002']}
        base = {}

        def check(hid, rate, odds):
            for gid in (2001, 2002, 2103, 2202, 2300):
                page = sim.api_agent_member_quick_limit_water(dict(agent, GameId=[str(gid)]))['Data']
                earn = page['EarnWaterHandicap'][0]
                self.assertEqual(earn['HandicapIds'], [hid])
                self.assertEqual(earn['ParentHandicapIds'], pool)
                self.assertFalse(earn['IsMemberMultiHandicap'])
                if gid == 2002:
                    cells = page['LimitWaterSetting'][0]['WaterSettingList']
                    self.assertEqual([w['HandicapId'] for w in cells], pool)
                    self.assertEqual(cells[hid - 1]['ReturnWaterRate'], rate)
                info = sim.api_personal_info(gid, query)['Data']
                self.assertEqual((info['HandicapIds'], info['HandicapNames']), ([hid], chr(64+hid)))
                for row in info['LimitWaters']:
                    self.assertEqual([w['HandicapId'] for w in row['WaterSettingList']], [hid])
                data = sim.api_bet_data(dict(query, HandicapId=['2']), {}, gid)['Data']
                self.assertEqual(data['HandicapIds'], [hid])
                groups, mapping = sim._handicap_catalog(gid)
                sample = next(r for r in data['OddsDatas'] if int(r['BetNo']) in mapping)
                group = groups[mapping[int(sample['BetNo'])]]
                if gid not in base:
                    base[gid] = float(sample['Odds'])
                gap = group['handicaps'][chr(64 + hid)]['gap']
                self.assertEqual(float(sample['Odds']), round(base[gid] + gap, 4))
            info = sim.api_personal_info(2002, query)['Data']
            self.assertEqual(info['LimitWaters'][0]['WaterSettingList'][0]['ReturnWaterRate'], rate)
            data = sim.api_bet_data(query, {}, 2002)['Data']
            self.assertEqual(next(r['Odds'] for r in data['OddsDatas'] if int(r['BetNo']) == 201201), odds)

        def save(hid, cells):
            payload = {'MemberId': 915621, 'GameId': 2002,
                       'EarnWaterHandicap': [{'BalanceGroup': 1, 'HandicapIds': [str(hid)]}],
                       'LimitWaterSetting': [{'MarketTypeId': 21002, 'WaterSetting': cells}]}
            result = sim.api_agent_update_member_limit_water({'Data': json.dumps(payload)})
            self.assertEqual(result['Status'], 1, result)

        check(1, 0.865, 1.9827)
        save(3, [{'HandicapId': 3, 'WaterRate': 3.333}])
        check(3, 3.333, 1.9227)
        member = sim._agent_account_find(915621)
        self.assertEqual(member['HandicapId'], 3)
        # 另一游戏未单设退水时，新注取 C 满水，不取 A 的格子。
        snapshot = sim._bet_finance_snapshot(member, 2001, 2012, 3, 21002)
        self.assertEqual(snapshot['MemberReturnWaterRate'], 3.865)
        placed = sim.api_do_bet(self.payload(2002, [{
            'BetNo': 201201, 'Odds': 1.9227, 'BetMoney': 2, 'HandicapId': 2,
        }], handicap_id=2), game_id=2002, query=query)
        self.assertEqual(placed['Data']['BetItems'][0]['Status'], 1, placed)
        stored = sim._bets()[0]
        self.assertEqual((stored['HandicapId'], stored['Odds'], stored['MemberReturnWaterRate']),
                         (3, 1.9227, 3.333))
        save(1, [{'HandicapId': h, 'WaterRate': 0.865} for h in pool])
        self.assertEqual(sim._bets()[0], stored)
        check(1, 0.865, 1.9827)
        after = sim._bets()[0]
        for key in ('HandicapId', 'Odds', 'MemberReturnWaterRate'):
            self.assertEqual(after[key], stored[key])
        saved = sim._agent_account_find(915621)['LimitWaterSettings']['2002']
        cells = saved['LimitWaterSetting'][0]['WaterSetting']
        self.assertEqual({w['HandicapId']: w['WaterRate'] for w in cells},
                         {h: {1: 0.865, 3: 3.333}.get(h, 3.005) for h in pool})

    def test_requested_handicap_keeps_current_plate_snapshot(self):
        """会员传另一个盘号时，展示和成交仍是当前盘：授权集合的第一个。"""
        query, account = self.install_handicap_member()
        self.assertNotIn('member_handicap_selected', sim._state())

        def quote(handicap_id=None):
            q = dict(query)
            if handicap_id is not None:
                q['HandicapId'] = [str(handicap_id)]
            result = sim.api_bet_data(q, {}, 2002)
            self.assertEqual(result['Status'], 1, result)
            data = result['Data']
            row = next(row for row in data['OddsDatas'] if int(row['BetNo']) == 201201)
            return data, row

        current, current_row = quote()
        requested, requested_row = quote(2)
        self.assertEqual((current['HandicapId'], current_row['Odds']), (1, 1.9827))
        self.assertEqual((requested['HandicapId'], requested_row['Odds']), (1, 1.9827))
        self.assertEqual(requested['HandicapIds'], [1])
        self.assertEqual(requested['HandicapNames'], 'A')
        self.assertNotIn('member_handicap_selected', sim._state())
        again, again_row = quote()
        self.assertEqual((again['HandicapId'], again_row['Odds']), (1, 1.9827))

        junk = sim.api_bet_data(dict(query, HandicapId=['abc']), {}, 2002)
        self.assertEqual(junk['Status'], 1, junk)
        self.assertEqual(junk['Data']['HandicapId'], 1)

        result = sim.api_do_bet(self.payload(2002, [{
            'BetNo': 201201, 'Odds': 1.9827, 'BetMoney': 2, 'HandicapId': 2,
        }], handicap_id=2), game_id=2002, query=query)
        self.assertEqual(result['Status'], 1, result)
        self.assertEqual(result['Data']['HandicapId'], 1)
        item = result['Data']['BetItems'][0]
        self.assertEqual(item['Status'], 1, item)
        self.assertEqual(item['Odds'], 1.9827)
        stored = sim._bets()[0]
        self.assertEqual(stored['Account'], account)
        self.assertEqual(stored['HandicapId'], 1)
        self.assertEqual(stored['Odds'], 1.9827)
        self.assertEqual(stored['MemberReturnWaterRate'], 0.865)
        self.assertNotIn('member_handicap_selected', sim._state())
        detail_query = dict(query, pageindex=['1'], pagesize=['10'], gameid=['2002'], fail=['0'])
        with mock.patch.object(sim, 'settle_due_bets', lambda ts=None: None):
            detail = sim.api_bet_details(detail_query)['Data']['BetDetails'][0]
        self.assertEqual(detail['BetId'], stored['BetId'])
        self.assertEqual(detail['HandicapName'], 'A盘')
        self.assertEqual(detail['Odds'], 1.9827)

    def test_agent_assigned_b_ignores_requested_c(self):
        """旧档上级已单选 B，会员请求 C 不改变当前盘。"""
        query, account = self.install_handicap_member(
            915651, own=(2,), parent=(2, 3), water=(2, 3))
        result = sim.api_bet_data(dict(query, handicapId=['3']), {}, 2002)
        self.assertEqual(result['Status'], 1, result)
        data = result['Data']
        row = next(row for row in data['OddsDatas'] if int(row['BetNo']) == 201201)
        self.assertEqual(data['HandicapId'], 2)
        self.assertEqual(data['HandicapIds'], [2])
        self.assertEqual(data['HandicapNames'], 'B')
        self.assertEqual(row['Odds'], 1.9399)
        placed = sim.api_do_bet(self.payload(2002, [{
            'BetNo': 201201, 'Odds': 1.9399, 'BetMoney': 2, 'HandicapId': 3,
        }], handicap_id=3), game_id=2002, query=query)
        self.assertEqual(placed['Status'], 1, placed)
        self.assertEqual(placed['Data']['HandicapId'], 2)
        item = placed['Data']['BetItems'][0]
        self.assertEqual(item['Status'], 1, item)
        self.assertEqual(item['Odds'], 1.9399)
        stored = sim._bets()[0]
        self.assertEqual(stored['Account'], account)
        self.assertEqual(stored['HandicapId'], 2)
        self.assertEqual(stored['Odds'], 1.9399)
        self.assertEqual(stored['MemberReturnWaterRate'], 3.005)
        self.assertNotIn('member_handicap_selected', sim._state())

    def test_water_rows_do_not_grant_b_without_matching_earn_and_parent(self):
        cases = (
            (915621, (1,), (1, 2), True),
            (915631, (1, 2), (1,), True),
            (915641, (1, 2), (1, 2), False),
        )
        for member_id, own, parent, include_earn in cases:
            with self.subTest(member_id=member_id):
                query, _account = self.install_handicap_member(
                    member_id, own=own, parent=parent, include_earn=include_earn)
                info = sim.api_personal_info(2002, query)['Data']
                self.assertEqual(info['HandicapIds'], [1])
                quoted = sim.api_bet_data(dict(query, HandicapId=['2']), {}, 2002)
                self.assertEqual(quoted['Status'], 1, quoted)
                self.assertEqual(quoted['Data']['HandicapId'], 1)
                row = next(row for row in quoted['Data']['OddsDatas'] if int(row['BetNo']) == 201201)
                self.assertEqual(row['Odds'], 1.9827)
                before_balance = sim._member_account_row('qa_handicap_%d' % member_id)['Balance']
                before_count = len(sim._bets())
                result = sim.api_do_bet(self.payload(2002, [{
                    'BetNo': 201201, 'Odds': 1.9827, 'BetMoney': 2, 'HandicapId': 2,
                }], handicap_id=2), game_id=2002, query=query)
                self.assertEqual(result['Status'], 1, result)
                item = result['Data']['BetItems'][0]
                self.assertEqual(item['Status'], 1, item)
                self.assertEqual(item['Odds'], 1.9827)
                stored = sim._bets()[0]
                self.assertEqual(len(sim._bets()), before_count + 1)
                self.assertEqual(stored['HandicapId'], 1)
                self.assertEqual(stored['Odds'], 1.9827)
                self.assertEqual(stored['MemberReturnWaterRate'], 0.865)
                self.assertEqual(
                    sim._member_account_row('qa_handicap_%d' % member_id)['Balance'],
                    round(before_balance - 2, 2))
                self.assertNotIn('member_handicap_selected', sim._state())

    def test_go_overlay_does_not_paint_anonymous_plate_onto_current_plate(self):
        """Go 没有会员上下文时按盘 1 报价。当前盘是 2 时不能把这组赔率套上来。"""
        query, _account = self.install_handicap_member(
            member_id=915661, own=(2,), parent=(3, 2), water=(3, 2))
        seen = []

        def offline(url, timeout=2):
            seen.append(url if isinstance(url, str) else getattr(url, 'full_url', str(url)))
            text = url if isinstance(url, str) else ''
            if '/api/bet/quotes' in text:
                body = {
                    'Status': 1,
                    'Data': {
                        'HandicapId': 1,
                        'PeriodNo': 20260105001,
                        'Rows': [{'BetNo': 201201, 'Odds': 1.9827, 'IsPaused': 0}],
                    },
                }
            else:
                body = {'Status': 0}
            return io.BytesIO(json.dumps(body).encode())

        sim._GO_QUOTE_CACHE.clear()
        with mock.patch.dict(os.environ, {
            'DAXIN_GO_QUOTE_BASE': 'http://offline.invalid',
            'DAXIN_GO_QUOTE_STRICT': '1',
        }), mock.patch('urllib.request.urlopen', offline):
            data = sim.api_bet_data(query, {}, 2002)['Data']
        self.assertTrue(any(
            item == 'http://offline.invalid/api/bet/quotes?game_id=2002&handicap_id=2'
            for item in seen), seen)
        row = next(item for item in data['OddsDatas'] if int(item['BetNo']) == 201201)
        self.assertEqual((data['HandicapId'], data['HandicapIds'], data['HandicapNames'], row['Odds']),
                         (2, [2], 'B', 1.9399))
        self.assertFalse(any(
            sim._quote_response_handicap(value[1]) == 1
            for value in sim._GO_QUOTE_CACHE.values()
        ))
        seen.clear()
        with mock.patch.dict(os.environ, {
            'DAXIN_GO_QUOTE_BASE': 'http://offline.invalid',
            'DAXIN_GO_QUOTE_STRICT': '1',
        }), mock.patch('urllib.request.urlopen', offline):
            again = sim.api_bet_data(query, {}, 2002)['Data']
        self.assertEqual(sum('/api/bet/quotes' in item for item in seen), 1, seen)
        again_row = next(item for item in again['OddsDatas'] if int(item['BetNo']) == 201201)
        self.assertEqual(again_row['Odds'], 1.9399)

        def matching(url, timeout=2):
            text = url if isinstance(url, str) else ''
            if '/api/bet/quotes' in text:
                body = {
                    'Status': 1,
                    'Data': {
                        'HandicapId': 2,
                        'Rows': [{'BetNo': 201201, 'Odds': 1.5, 'IsPaused': 0}],
                    },
                }
            else:
                body = {'Status': 0}
            return io.BytesIO(json.dumps(body).encode())

        sim._GO_QUOTE_CACHE.clear()
        with mock.patch.dict(os.environ, {
            'DAXIN_GO_QUOTE_BASE': 'http://offline.invalid',
            'DAXIN_GO_QUOTE_STRICT': '1',
        }), mock.patch('urllib.request.urlopen', matching):
            matched = sim.api_bet_data(query, {}, 2002)['Data']
        matched_row = next(item for item in matched['OddsDatas'] if int(item['BetNo']) == 201201)
        self.assertEqual((matched['HandicapId'], matched_row['Odds']), (2, 1.5))


if __name__ == '__main__':
    unittest.main(verbosity=2)
