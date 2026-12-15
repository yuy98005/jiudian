#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""monitor 即时注单联动单元测试：会员注单应汇总到管理/代理 monitor 数据结构。"""
import json
import os
import shutil
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'shared'))

import daxin_test_isolation  # noqa: F401
import sim  # noqa: E402


class MonitorLinkageTest(unittest.TestCase):
    def setUp(self):
        self._files = {}
        for fp in (sim.STATE_FILE, sim.BETS_FILE):
            with open(fp, 'rb') as f:
                self._files[fp] = f.read()
        self._orig_period_info = sim.period_info
        self._orig_biz = sim.is_business_open
        sim.is_business_open = lambda ts=None: True
        real_info = sim.period_info()
        self.fake_info = dict(real_info)
        self.fake_info.update({
            'is_closed': False,
            'close_cd': 100,
            'draw_cd': 127,
        })
        sim.period_info = lambda ts=None, game_id=None: self.fake_info
        sim._save_json(sim.STATE_FILE, {
            'open': True, 'paused': False, 'balance': 100000.0,
            'credit': 100000.0, 'adjust': {},
        })
        sim._save_json(sim.BETS_FILE, [])

    def tearDown(self):
        sim.period_info = self._orig_period_info
        sim.is_business_open = self._orig_biz
        for fp, data in self._files.items():
            tmp = fp + '.restoretmp'
            with open(tmp, 'wb') as f:
                f.write(data)
            os.replace(tmp, fp)

    def test_monitor_viewer_level_survives_refresh_and_detail(self):
        state = sim.state_snapshot()
        state['agent_accounts'] = [
            {'MemberId': 42, 'MemberLevel': 2},
            {'MemberId': 43, 'ParentId': 42, 'MemberLevel': 3},
        ]
        sim._save_json(sim.STATE_FILE, state)
        sim._save_json(sim.BETS_FILE, [{
            'GameId': 2001, 'PeriodNo': self.fake_info['period_no'],
            'BetId': 101, 'BetNo': 200103, 'BetMoney': 9,
        }])
        for end, mid, level in [('admin', 43, 1), ('agent', 42, 2), ('agent', 43, 3)]:
            with self.subTest(end=end, mid=mid):
                query = {'_local_memberid': [str(mid)], 'handicapId': ['1']}

                def read(action, **params):
                    result = sim.handle('/g/Monitor/' + action, {**query, **params}, {},
                                        game_id=2001, end=end)
                    self.assertEqual(result['Status'], 1)
                    return result['Data']

                initial = read('GetPageInit')
                refresh = read('GetPageRefresh')
                self.assertEqual(initial['Level'], level)
                self.assertEqual(refresh['Level'], 0)
                self.assertEqual(initial['MainData']['SumMoney'], refresh['MainData']['SumMoney'])
                for bet_no, count in [('200103', 1), ('200104', 0)]:
                    detail = read('GetBetList', betNo=[bet_no])
                    self.assertEqual(detail['CurrentMemberLevel'], level)
                    self.assertEqual(detail['RecordCount'], count)

    def test_monitor_scope_filters_member_rows_by_agent_branch(self):
        state = sim.state_snapshot()
        state['agent_accounts'] = [
            {'MemberId': 42, 'MemberLevel': 2},
            {'MemberId': 43, 'ParentId': 42, 'MemberLevel': 3},
            {'MemberId': 44, 'ParentId': 43, 'MemberLevel': 11},
            {'MemberId': 45, 'ParentId': 42, 'MemberLevel': 3},
            {'MemberId': 46, 'ParentId': 45, 'MemberLevel': 11},
        ]
        sim._save_json(sim.STATE_FILE, state)
        sim._save_json(sim.BETS_FILE, [
            {'GameId': 2001, 'PeriodNo': self.fake_info['period_no'],
             'BetId': 101, 'BetNo': 200103, 'BetMoney': 9, 'MemberId': 44},
            {'GameId': 2001, 'PeriodNo': self.fake_info['period_no'],
             'BetId': 102, 'BetNo': 200103, 'BetMoney': 4, 'MemberId': 46},
        ])

        def total_for(mid, admin=False):
            query = {'_local_memberid': [str(mid)]} if mid else {}
            result = sim.api_monitor_init(query, 2001, is_admin=admin)
            self.assertEqual(result['Status'], 1)
            rows = {int(r['BetNo']): r for r in result['Data']['MainData']['OddsData']}
            return rows[200103]['TotalMoney']

        self.assertEqual(total_for(43), 9)
        self.assertEqual(total_for(45), 4)
        self.assertEqual(total_for(42), 13)
        self.assertEqual(total_for(None, admin=True), 13)

        detail_a = sim.api_monitor_bet_list({'_local_memberid': ['43'], 'betNo': ['200103']}, 2001)
        detail_b = sim.api_monitor_bet_list({'_local_memberid': ['45'], 'betNo': ['200103']}, 2001)
        self.assertEqual(detail_a['Data']['RecordCount'], 1)
        self.assertEqual(detail_a['Data']['BetList'][0]['BetId'], 101)
        self.assertEqual(detail_b['Data']['RecordCount'], 1)
        self.assertEqual(detail_b['Data']['BetList'][0]['BetId'], 102)

    def test_current_period_bets_drive_monitor_rows_and_totals(self):
        visible_rows = sim.api_bet_data({}, {}, 2001)['Data']['OddsDatas']
        odds_by_betno = {int(r['BetNo']): float(r['Odds']) for r in visible_rows}
        result = sim.place_bet([
            {'BetNo': 201201, 'BetNoFullName': '冠军 大', 'Odds': odds_by_betno[201201], 'BetMoney': 100},
            {'BetNo': 201202, 'BetNoFullName': '冠军 小', 'Odds': odds_by_betno[201202], 'BetMoney': 25},
            {'BetNo': 200103, 'BetNoFullName': '冠亚和 3', 'Odds': odds_by_betno[200103], 'BetMoney': 10},
        ])
        self.assertEqual(result['Status'], 1)

        # 非当前期/已撤单数据不得进入 monitor 汇总。
        bets = sim._bets()
        bets.extend([
            {'PeriodNo': self.fake_info['prev_no'], 'BetNo': 201201, 'BetMoney': 999, 'IsCancel': False},
            {'PeriodNo': self.fake_info['period_no'], 'BetNo': 201201, 'BetMoney': 999, 'IsCancel': True},
        ])
        sim._save_json(sim.BETS_FILE, bets)

        payload = sim.api_monitor_init({})
        self.assertEqual(payload['Status'], 1)
        main = payload['Data']['MainData']
        rows = {int(r['BetNo']): r for r in main['OddsData']}

        self.assertEqual(rows[201201]['TotalMoney'], 100)
        self.assertEqual(rows[201202]['TotalMoney'], 25)
        group_total = 125.0
        self.assertAlmostEqual(rows[201201]['HoldMoney'], round(group_total - 100 * rows[201201]['Odds'], 2), places=2)
        self.assertAlmostEqual(rows[201202]['HoldMoney'], round(group_total - 25 * rows[201202]['Odds'], 2), places=2)
        self.assertEqual(rows[200103]['TotalMoney'], 10)

        # 顶部四分类：冠亚和只计 2001-2003；两面盘和 1-5 都包含冠军两面。
        self.assertEqual(main['SumMoney'][0], 10)
        self.assertEqual(main['SumMoney'][1], 125)
        self.assertEqual(main['SumMoney'][2], 125)
        self.assertEqual(main['SumMoney'][3], 0)

        stat = {int(r['MarketTypeId']): r['SumMoney'] for r in main['TotalStatData']}
        self.assertEqual(stat[201], 125)
        self.assertEqual(stat[2001], 10)
        self.assertEqual(stat[2002], 0)

    def test_monitor_detail_matches_current_rows_before_paging(self):
        current = dict(GameId=2001, PeriodNo=self.fake_info['period_no'], BetNo=200103)
        sim._save_json(sim.BETS_FILE, [
            dict(current, BetId=1, BetMoney=90, IsCancel=True),
            dict(current, BetId=2, BetMoney=13),
            dict(current, BetId=3, BetMoney=30, GameId=2002),
            dict(current, BetId=4, BetMoney=40, PeriodNo=self.fake_info['prev_no']),
            dict(current, BetId=5, BetMoney=0),
            dict(current, BetId=6, BetMoney=37),
        ])
        main = sim.api_monitor_init({}, 2001)['Data']['MainData']
        total = next(row['TotalMoney'] for row in main['OddsData'] if row['BetNo'] == 200103)
        self.assertEqual(total, 50)
        for page, expected_id in [(1, 2), (2, 6)]:
            query = {'betNo': ['200103'], 'action': ['monitor.detail'],
                     'pageSize': ['1'], 'pageIndex': [str(page)]}
            detail = sim.api_monitor_bet_list(query, 2001)['Data']
            self.assertEqual(detail['TotalBetMoney'], total)
            self.assertEqual((detail['RecordCount'], detail['PageCount']), (2, 2))
            self.assertEqual([row['BetId'] for row in detail['BetList']], [expected_id])

    def test_cancelled_and_previous_period_bets_are_excluded(self):
        sim._save_json(sim.BETS_FILE, [
            {'PeriodNo': self.fake_info['period_no'], 'BetNo': 201201, 'BetMoney': 100, 'IsCancel': True},
            {'PeriodNo': self.fake_info['prev_no'], 'BetNo': 201201, 'BetMoney': 100, 'IsCancel': False},
        ])
        main = sim.api_monitor_init({})['Data']['MainData']
        row = next(r for r in main['OddsData'] if int(r['BetNo']) == 201201)
        self.assertEqual(row['TotalMoney'], 0)
        self.assertEqual(row['HoldMoney'], 0)
        self.assertEqual(main['SumMoney'], [0, 0, 0, 0])

    def test_agent_2001_monitor_prices_selected_handicap_without_changing_totals(self):
        sim._save_json(sim.BETS_FILE, [
            {'PeriodNo': self.fake_info['period_no'], 'BetNo': 200103, 'BetMoney': 100},
        ])

        def main(path, handicap, end='agent', gid=2001):
            query = {'MarketTypeIds': '[2001]'}
            if handicap is not None:
                query['handicapId'] = [handicap]
            return sim.handle('/Monitor/' + path, query, {}, game_id=gid, end=end)['Data']['MainData']

        def prices(payload):
            by_bet = {row['BetNo']: row['Odds'] for row in payload['OddsData']}
            return [by_bet[n] for n in range(200103, 200109)]

        baseline = main('GetPageInit', None)
        self.assertEqual(prices(baseline), [42.113, 42.113, 21.976, 21.976, 13.99, 13.99])
        self.assertEqual(main('GetPageRefresh', '1'), baseline)
        for handicap, expected in (
            ('2', [41.15, 41.15, 21.494, 21.494, 13.669, 13.669]),
            ('3', [40.763, 40.763, 21.301, 21.301, 13.54, 13.54]),
            ('9', [40.709, 40.709, 21.274, 21.274, 13.522, 13.522]),
        ):
            for path in ('GetPageInit', 'GetPageRefresh'):
                with self.subTest(handicap=handicap, path=path):
                    selected = main(path, handicap)
                    self.assertEqual(prices(selected), expected)
                    for current, original in zip(selected['OddsData'], baseline['OddsData']):
                        current['Odds'] = original['Odds']
                    self.assertEqual(selected, baseline)
        for invalid in ('0', '10', 'bad'):
            self.assertEqual(main('GetPageRefresh', invalid), baseline)
        self.assertEqual(main('GetPageRefresh', '2', end='admin'), main('GetPageRefresh', None, end='admin'))
        self.assertEqual(main('GetPageRefresh', '2', gid=2002), main('GetPageRefresh', None, gid=2002))
        self.assertEqual(main('GetPageRefresh', '1'), baseline)

        sim._save_json(sim.STATE_FILE, {'adjust': {'2001:200103': 40}})
        self.assertEqual(prices(main('GetPageRefresh', '2'))[:2], [40, 41.15])

    @patch.object(sim, '_go_market_status_sync')
    def test_market_pause_round_trip_isolated_by_game(self, sync):
        def write(ids, pause):
            return sim.handle('/Monitor/UpdateStatus', {}, {
                'marketTypeIds': [json.dumps(ids)], 'isPaused': [pause],
            }, game_id=2001, end='agent')

        def flags(game, path):
            rows = sim.handle(path, {}, {}, game_id=game, end='agent')['Data']['MainData']['OddsData']
            return {row['BetNo']: row['IsPaused'] for row in rows}

        self.assertEqual((write([2001, 99999], '1') or {}).get('Status'), 2)
        self.assertFalse(flags(2001, '/Monitor/GetPageInit')[200103])
        self.assertEqual(write(['2001'], '1')['Status'], 1)
        self.assertTrue(flags(2001, '/Monitor/GetPageInit')[200103])
        self.assertTrue(flags(2001, '/Monitor/GetPageRefresh')[200103])
        self.assertFalse(flags(2001, '/Monitor/GetPageInit')[201201])
        self.assertFalse(flags(2002, '/Monitor/GetPageInit')[200103])
        row = next(r for r in sim.api_bet_data({}, {}, 2001)['Data']['OddsDatas'] if r['BetNo'] == 200103)
        self.assertEqual(row['IsPaused'], 1)
        sim.place_bet([{'BetNo': 200103, 'Odds': row['Odds'], 'BetMoney': 10}])
        self.assertEqual(sim._bets(), [])
        self.assertEqual(write([2001], '0')['Status'], 1)
        self.assertFalse(flags(2001, '/Monitor/GetPageInit')[200103])
        sync.assert_not_called()

    def test_shared_market_pause_requires_go_confirmation(self):
        body = {'marketTypeIds': ['[2001]'], 'isPaused': ['1']}
        with patch.object(sim, 'STATE_ISOLATED', False), \
                patch.object(sim, '_go_market_status_sync', return_value=False) as sync, \
                patch.dict(os.environ, {'DAXIN_STATE_ISOLATED': '0', 'DAXIN_ISOLATE_STATE': '0',
                                        'DAXIN_GO_CONTROL_SYNC': '1', 'DAXIN_GO_MARKET_CONTROL_SYNC': '0',
                                        'DAXIN_GO_MARKET_CONTROL_AGENT_IDS': '42,43'}):
            self.assertEqual(sim.api_update_market_status(body, 2001)['Status'], 2)
            sync.assert_not_called()
            os.environ['DAXIN_GO_MARKET_CONTROL_SYNC'] = '1'
            self.assertEqual(sim.api_update_market_status(body, 2001)['Status'], 2)
            with patch.object(sim, 'session_account_row', side_effect=lambda mid, *args, **kwargs: (
                    {'MemberLevel': 3} if mid == '43' else session.return_value
            )) as session:
                def update(mid):
                    return sim.api_update_market_status(body, 2001, {'_local_memberid': [mid]})['Status']

                self.assertEqual(update('44'), 2)  # Not explicitly authorized.
                self.assertEqual(update('43'), 2)  # Allowlist cannot grant a lower level global control.
                session.return_value = None
                self.assertEqual(update('42'), 2)
                sync.assert_not_called()
                session.return_value = {'MemberLevel': 2}
                with patch.dict(os.environ, {'DAXIN_GO_CONTROL_SYNC': '0'}):
                    self.assertEqual(update('42'), 2)
                    self.assertNotIn('2001', sim._paused_markets(sim._state(), 2001))
                    sync.assert_not_called()
                self.assertEqual(update('42'), 2)
                self.assertNotIn('2001', sim._paused_markets(sim._state(), 2001))
                sync.return_value = True
                self.assertEqual(update('42'), 1)
                self.assertIn('2001', sim._paused_markets(sim._state(), 2001))
                sync.assert_called_with(2001, [2001], True)

    def test_cross_day_rejections_do_not_reset_credit_or_seed_accounts(self):
        body = {'marketTypeIds': ['[2001]'], 'isPaused': ['1']}
        path = Path(sim.STATE_FILE)
        with patch.object(sim, '_isolated_state', return_value=False), \
                patch.object(sim, '_go_market_status_sync', return_value=False) as sync, \
                patch.dict(os.environ, {'DAXIN_GO_MARKET_CONTROL_SYNC': '1',
                                        'DAXIN_GO_MARKET_CONTROL_AGENT_IDS': '42'}):
            for control, disabled in (('0', False), ('1', True), ('1', False)):
                with self.subTest(control=control, disabled=disabled), \
                        patch.dict(os.environ, {'DAXIN_GO_CONTROL_SYNC': control}):
                    sim._save_json(sim.STATE_FILE, {
                        'credit_reset_day': '20000101',
                        'agent_accounts': [
                            {'MemberId': 41, 'MemberLevel': 1, 'IsDisabled': disabled},
                            {'MemberId': 42, 'ParentId': 41, 'MemberLevel': 2,
                             'MoneyType': 1, 'Credit': 50, 'Balance': 25},
                        ],
                    })
                    before = path.read_bytes()
                    sync.reset_mock()
                    response = sim.api_update_market_status(body, 2001, {'_local_memberid': ['42']})
                    self.assertEqual(response['Status'], 2)
                    self.assertEqual(sync.call_count, int(control == '1' and not disabled))
                    self.assertEqual(path.read_bytes(), before)
                    self.assertEqual(sim._state()['agent_accounts'][1]['Balance'], 50)


class MonitorBetListSchemaTest(unittest.TestCase):
    def test_getbetlist_static_mock_matches_betdetail_template_contract(self):
        fp = os.path.join(ROOT, 'daxin-agent/mock/data/Monitor/GetBetList.json')
        with open(fp, encoding='utf-8') as f:
            payload = json.load(f)
        self.assertEqual(payload['Status'], 1)
        data = payload['Data']
        # 真实站目前只有裸调“参数错误bl1”证据；正确上下文成功结构按真实模板契约推断。
        for key in ('BetList', 'Condition', 'CurrentMemberLevel', 'TotalBetMoney', 'TotalHoldMoney'):
            self.assertIn(key, data)
        for key in ('RecordCount', 'PageCount', 'PageIndex', 'PageSize'):
            self.assertIn(key, data['Condition'])
        self.assertGreaterEqual(len(data['BetList']), 1)
        row = data['BetList'][0]
        for key in (
            'BetId', 'HandicapName', 'BetNoFullName', 'BetTime', 'MemberAccount',
            'BetMoney', 'Odds', 'ReturnWaterRate', 'HoldMoney', 'SellStatus', 'BetStatus',
        ):
            self.assertIn(key, row)
        self.assertAlmostEqual(data['TotalBetMoney'], sum(float(r.get('BetMoney') or 0) for r in data['BetList']))
        self.assertAlmostEqual(data['TotalHoldMoney'], sum(float(r.get('HoldMoney') or 0) for r in data['BetList']))

    def test_getbetlist_requires_context_and_is_game_isolated(self):
        old = {}
        for fp in (sim.STATE_FILE, sim.BETS_FILE):
            with open(fp, 'rb') as f:
                old[fp] = f.read()
        try:
            cur_period = str(sim.period_info(game_id=2300)['period_no'])
            sim._save_json(sim.BETS_FILE, [
                {'BetId': 1, 'GameId': 2300, 'GameName': '英国快三', 'HandicapName': 'P1',
                 'BetNo': 1300104, 'PeriodNo': cur_period,
                 'BetNoFullName': '1301 66', 'BetTime': '2026-12-08 01:00:00', 'Account': 'm1',
                 'BetMoney': 55, 'Odds': 153.3, 'ResultStatus': '输'},
                {'BetId': 2, 'GameId': 2001, 'GameName': '英国赛车', 'HandicapName': 'P2',
                 'BetNo': 201201, 'PeriodNo': cur_period,
                 'BetNoFullName': '冠军 大', 'BetTime': '2026-12-08 01:01:00', 'Account': 'm2',
                 'BetMoney': 10, 'Odds': 1.98, 'ResultStatus': '赢'},
                # 同游戏但不同投注项：betNo 过滤必须把它排除。
                {'BetId': 3, 'GameId': 2300, 'GameName': '英国快三', 'HandicapName': 'P1',
                 'BetNo': 1300105, 'PeriodNo': cur_period,
                 'BetNoFullName': '1301 其他', 'BetTime': '2026-12-08 01:02:00', 'Account': 'm1',
                 'BetMoney': 33, 'Odds': 2.0, 'ResultStatus': '未结算'},
                # 同投注项但非当前期：即时注单详情只看当前期。
                {'BetId': 4, 'GameId': 2300, 'GameName': '英国快三', 'HandicapName': 'P0',
                 'BetNo': 1300104, 'PeriodNo': '19990101001',
                 'BetNoFullName': '1301 66', 'BetTime': '2026-12-07 01:00:00', 'Account': 'm1',
                 'BetMoney': 77, 'Odds': 153.3, 'ResultStatus': '输'},
            ])
            bare = sim.api_monitor_bet_list({}, 2300)
            self.assertEqual(bare, {'Status': 2, 'Data': '参数错误bl1'})
            got = sim.api_monitor_bet_list({'betNo': ['1300104'], 'pageSize': ['20']}, 2300)
            self.assertEqual(got['Status'], 1)
            self.assertEqual(got['Data']['RecordCount'], 1)
            self.assertEqual(got['Data']['BetList'][0]['BetId'], 1)
            self.assertEqual(got['Data']['GameList'][0]['GameId'], 2300)
            empty = sim.api_monitor_bet_list({'betNo': ['1300104']}, 2301)
            self.assertEqual(empty['Status'], 1)
            self.assertEqual(empty['Data']['BetList'], [])
            self.assertEqual(empty['Data']['Condition']['RecordCount'], 0)
        finally:
            for fp, data in old.items():
                with open(fp, 'wb') as f:
                    f.write(data)

    def test_getrealbetlist_dynamic_schema_follows_game_context(self):
        payload = sim.api_monitor_real_bet_list({
            'GameIds': ['2300'], 'IsRefresh': ['1'], 'SubCompanyId': ['0'],
            'pageindex': ['1'], 'pagesize': [''], 'betMoney': [''], 'Account': [''],
        }, 2300)
        self.assertEqual(payload['Status'], 1)
        data = payload['Data']
        self.assertEqual(data['CurrentGameId'], 2300)
        checked = [x['GameId'] for x in data['GameList'] if x['IsChecked']]
        self.assertEqual(checked, [2300])
        cond = data['Condition']
        self.assertEqual(cond['GameIds'], [2300])
        self.assertEqual(cond['SubCompanyId'], 0)
        self.assertEqual(cond['IsRefresh'], 1)
        self.assertEqual(cond['PageIndex'], 1)
        self.assertEqual(cond['PageSize'], 30)
        self.assertIn('RecordCount', cond)
        self.assertIn('PageCount', cond)
        self.assertEqual(data['BetList'], [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
