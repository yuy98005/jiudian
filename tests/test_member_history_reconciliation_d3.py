#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""D3：会员 2001 账户历史/日期/期号/明细与注单对账。"""
import datetime
import hashlib
import json
import os
import subprocess
import sys
import time
import unittest
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'shared'))

import daxin_test_isolation  # noqa: F401
import sim  # noqa: E402

UPSTREAM_404_SHA256 = '80336972220ab12c30531bf3c2141dd7f03c4a39d3a342136cd735a6a0e19da1'


def money(rows, key):
    return round(sum(float(r.get(key) or 0) for r in rows), 6)


def profit(rows):
    return round(sum(float(r.get('MemberNetProfitMoney') or 0) for r in rows if int(r.get('SettleStatus') or 0) == 1), 6)


class MemberHistoryReconciliationD3Test(daxin_test_isolation.IsolatedSimTestCase):
    def setUp(self):
        with open(sim.STATE_FILE, 'rb') as f:
            self._state_bytes = f.read()
        with open(sim.BETS_FILE, 'rb') as f:
            self._bets_bytes = f.read()
        lt = time.localtime()
        today = datetime.date(lt.tm_year, lt.tm_mon, lt.tm_mday)
        self.monday = today - datetime.timedelta(days=today.weekday())
        self.date1 = self.monday.isoformat()
        self.date2 = (self.monday + datetime.timedelta(days=1)).isoformat()
        p1 = self.date1.replace('-', '') + '001'
        p2 = self.date1.replace('-', '') + '002'
        p3 = self.date1.replace('-', '') + '003'
        p4 = self.date2.replace('-', '') + '001'

        def row(bet_id, game_id, period, dt, bet_money, odds, settle, result_money, profit_money, water, account='huiyuan111'):
            return {
                'BetId': bet_id, 'GameId': game_id, 'GameName': sim.game_config(game_id)['GameName'],
                'EventName': sim.game_config(game_id)['GameName'], 'Account': account,
                'PeriodNo': period, 'HandicapName': 'A盘', 'HandicapId': 1,
                'BetNo': 200201, 'BetNoFullName': '冠亚和 大', 'BetNoName': '冠亚和 大',
                'Odds': odds, 'BetMoney': bet_money, 'BetTime': dt + ' 10:00:00',
                'BetStatus': 1, 'IsCancel': False, 'FailReason': '', 'ChildItem': [],
                'SettleStatus': settle, 'ResultStatus': '赢' if result_money else ('-' if settle == 0 else '输'),
                'ResultMoney': result_money, 'MemberProfitMoney': profit_money,
                'MemberReturnWaterRate': 0.865, 'MemberWaterMoney': water,
                'MemberNetProfitMoney': round(profit_money + water, 6),
                'TotalBetMoney': bet_money,
            }

        self.fixture_rows = [
            row(910101, 2001, p1, self.date1, 10.0, 2.5, 1, 25.0, 15.0, 0.09),
            row(910102, 2001, p1, self.date1, 4.0, 2.0, 1, 0.0, -4.0, 0.03),
            row(910103, 2001, p2, self.date1, 6.0, 1.5, 1, 9.0, 3.0, 0.05),
            row(910104, 2002, self.date1.replace('-', '') + '009', self.date1, 100.0, 2.0, 1, 200.0, 100.0, 0.80),
            row(910105, 2001, p3, self.date1, 7.0, 2.0, 2, 7.0, 0.0, 0.0),
            row(910106, 2001, p4, self.date2, 8.0, 2.0, 1, 0.0, -8.0, 0.07),
            row(910107, 2001, p1, self.date1, 999.0, 2.0, 1, 0.0, -999.0, 9.99, account='othermember'),
        ]
        self.fixture_rows[4]['IsCancel'] = True
        self.fixture_rows[4]['ResultStatus'] = '注销'
        sim._save_json(sim.BETS_FILE, self.fixture_rows)

    def tearDown(self):
        for fp, data in ((sim.STATE_FILE, self._state_bytes), (sim.BETS_FILE, self._bets_bytes)):
            tmp = fp + '.restoretmp'
            with open(tmp, 'wb') as f:
                f.write(data)
            os.replace(tmp, fp)

    def rows(self, game_id=None, date=None, settle=None, period=None, account='huiyuan111'):
        rows = [r for r in self.fixture_rows if r.get('Account') == account]
        if game_id is not None:
            rows = [r for r in rows if int(r['GameId']) == int(game_id)]
        if date:
            rows = [r for r in rows if str(r.get('BetTime', ''))[:10] == date]
        if settle is not None:
            rows = [r for r in rows if int(r.get('SettleStatus') or 0) == int(settle)]
        if period:
            rows = [r for r in rows if str(r.get('PeriodNo')) == str(period)]
        return rows

    def assert_group_matches_rows(self, group, rows):
        self.assertEqual(group['BetCount'], len(rows))
        self.assertEqual(group['BetMoney'], money(rows, 'BetMoney'))
        self.assertEqual(group.get('ResultMoney', 0), profit(rows) - money(rows, 'MemberWaterMoney'))
        self.assertEqual(group['WaterMoney'], money(rows, 'MemberWaterMoney'))
        self.assertEqual(group['ProfitMoney'], profit(rows))

    def test_history_home_filters_game_and_reconciles_water_profit(self):
        obj = sim.api_history({'gameid': ['2001']})
        self.assertEqual(obj['Status'], 1)
        hist = obj['Data']['BetHistory']
        by_date = {r['Date']: r for r in hist if r.get('Date')}
        for date in (self.date1, self.date2):
            expected = self.rows(game_id=2001, date=date)
            actual = by_date[date]
            self.assertEqual(actual['BetCount'], len(expected))
            self.assertEqual(actual['BetMoney'], money(expected, 'BetMoney'))
            self.assertEqual(actual['WaterMoney'], money(expected, 'MemberWaterMoney'))
            self.assertEqual(actual['ProfitMoney'], profit(expected))

        current_week_total = next(r for r in hist if r.get('WeekDayName') == '本周')
        expected_week = self.rows(game_id=2001)
        self.assertEqual(current_week_total['BetCount'], len(expected_week))
        self.assertEqual(current_week_total['BetMoney'], money(expected_week, 'BetMoney'))
        self.assertEqual(current_week_total['WaterMoney'], money(expected_week, 'MemberWaterMoney'))
        self.assertEqual(current_week_total['ProfitMoney'], profit(expected_week))

        all_games = sim.api_history({'gameid': ['0']})['Data']['BetHistory']
        all_week = next(r for r in all_games if r.get('WeekDayName') == '本周')
        expected_all = self.rows()
        self.assertEqual(all_week['BetCount'], len(expected_all))
        self.assertEqual(all_week['BetMoney'], money(expected_all, 'BetMoney'))
        self.assertNotEqual(all_week['BetMoney'], current_week_total['BetMoney'])

    def test_date_summary_grouping_exact_and_game_zero_means_all(self):
        obj = sim.api_bet_date_summary({'date': [self.date1], 'gameid': ['2001']})
        self.assertEqual(obj['Status'], 1)
        groups = {(r['SettleStatus'], r['GameId']): r for r in obj['Data']['Data']}
        self.assertEqual(set(groups), {(1, 2001), (2, 2001)})
        self.assert_group_matches_rows(groups[(1, 2001)], self.rows(2001, self.date1, 1))
        self.assert_group_matches_rows(groups[(2, 2001)], self.rows(2001, self.date1, 2))

        all_obj = sim.api_bet_date_summary({'date': [self.date1], 'gameid': ['0']})
        all_groups = {(r['SettleStatus'], r['GameId']): r for r in all_obj['Data']['Data']}
        self.assertIn((1, 2002), all_groups)
        self.assert_group_matches_rows(all_groups[(1, 2002)], self.rows(2002, self.date1, 1))

    def test_period_summary_and_detail_reconcile_to_bets(self):
        period = sim.api_bet_period_summary({'date': [self.date1], 'gameid': ['2001'], 'SettleStatus': ['1']})
        self.assertEqual(period['Status'], 1)
        pdata = period['Data']
        rows2001 = self.rows(2001, self.date1, 1)
        self.assertEqual(pdata['RecordCount'], 2)
        self.assertEqual(pdata['TotalBetMoney'], money(rows2001, 'BetMoney'))
        self.assertEqual(pdata['TotalMemberProfitMoney'], profit(rows2001))
        by_period = {r['PeriodNo']: r for r in pdata['Data']}
        for pno in ('%s001' % self.date1.replace('-', ''), '%s002' % self.date1.replace('-', '')):
            expected = self.rows(2001, self.date1, 1, pno)
            self.assertEqual(by_period[pno]['BetCount'], len(expected))
            self.assertEqual(by_period[pno]['BetMoney'], money(expected, 'BetMoney'))
            self.assertEqual(by_period[pno]['ProfitMoney'], profit(expected))

        detail = sim.api_bet_date_detail({
            'date': [self.date1], 'gameid': ['2001'], 'SettleStatus': ['1'],
            'period': ['%s001' % self.date1.replace('-', '')], 'pageindex': ['1'], 'pagesize': ['30'],
        })
        self.assertEqual(detail['Status'], 1)
        ddata = detail['Data']
        expected = self.rows(2001, self.date1, 1, '%s001' % self.date1.replace('-', ''))
        self.assertEqual(ddata['RecordCount'], len(expected))
        self.assertEqual(len(ddata['DataList']), len(expected) + 2)
        self.assertEqual([r['BetId'] for r in ddata['DataList'][:2]], [910101, 910102])
        self.assertEqual(ddata['DataList'][0]['MemberWaterRate'], 0.00865)
        subtotal, total = ddata['DataList'][-2], ddata['DataList'][-1]
        for aggregate in (subtotal, total):
            self.assertEqual(aggregate['BetMoney'], money(expected, 'BetMoney'))
            self.assertEqual(aggregate['MemberProfitMoney'], profit(expected))

        win = sim.api_bet_date_detail({'date': [self.date1], 'gameid': ['2001'], 'SettleStatus': ['1'], 'WinLoseStatus': ['1']})
        self.assertEqual([r['BetId'] for r in win['Data']['DataList'][:-2]], [910101, 910103])
        lose = sim.api_bet_date_detail({'date': [self.date1], 'gameid': ['2001'], 'SettleStatus': ['1'], 'WinLoseStatus': ['-1']})
        self.assertEqual([r['BetId'] for r in lose['Data']['DataList'][:-2]], [910102])

    def test_history_outputs_preserve_four_decimal_net_profit_precision(self):
        period = self.date1.replace('-', '') + '282'
        row = {
            'BetId': 910201, 'GameId': 2001, 'GameName': '英国赛车', 'EventName': '英国赛车',
            'Account': 'huiyuan111', 'PeriodNo': period, 'HandicapName': 'A盘', 'HandicapId': 1,
            'BetNo': 201206, 'BetNoFullName': '冠军 06', 'BetNoName': '冠军 06', 'Odds': 1.9827,
            'BetMoney': 2.0, 'BetTime': self.date1 + ' 10:00:00', 'BetStatus': 1,
            'IsCancel': False, 'FailReason': '', 'ChildItem': [], 'SettleStatus': 1,
            'ResultStatus': '赢', 'ResultMoney': 3.9654, 'MemberProfitMoney': 1.9654,
            'MemberReturnWaterRate': 0.865, 'MemberWaterMoney': 0.0173,
            'MemberNetProfitMoney': 1.9827, 'TotalBetMoney': 2.0,
        }
        sim._save_json(sim.BETS_FILE, [row])
        detail = sim.api_bet_date_detail({'date': [self.date1], 'gameid': ['2001'], 'SettleStatus': ['1']})['Data']
        self.assertEqual(detail['DataList'][0]['MemberProfitMoney'], 1.9827)
        self.assertEqual(detail['DataList'][0]['MemberResultMoney'], 1.9654)
        self.assertEqual(detail['DataList'][0]['MemberWaterMoney'], 0.0173)
        self.assertEqual(detail['DataList'][-1]['MemberProfitMoney'], 1.9827)
        self.assertEqual(detail['DataList'][-1]['MemberResultMoney'], 1.9654)
        self.assertEqual(detail['DataList'][-1]['MemberWaterMoney'], 0.0173)
        date_group = sim.api_bet_date_summary({'date': [self.date1], 'gameid': ['2001']})['Data']['Data'][0]
        self.assertEqual(date_group['ResultMoney'], 1.9654)
        self.assertEqual(date_group['WaterMoney'], 0.0173)
        self.assertEqual(date_group['ProfitMoney'], 1.9827)
        period_group = sim.api_bet_period_summary({'date': [self.date1], 'gameid': ['2001'], 'SettleStatus': ['1']})['Data']
        self.assertEqual(period_group['Data'][0]['ProfitMoney'], 1.9827)
        self.assertEqual(period_group['TotalMemberProfitMoney'], 1.9827)
        history_row = next(r for r in sim.api_history({'gameid': ['2001']})['Data']['BetHistory'] if r.get('Date') == self.date1)
        self.assertEqual(history_row['ProfitMoney'], 1.9827)

    def test_betprint_is_exact_upstream_404(self):
        port = daxin_test_isolation.free_port()
        log = open('/opt/ops/tmp/test-member-history-d3-server.log', 'wb')
        env = dict(os.environ, PORT=str(port))
        proc = subprocess.Popen([sys.executable, 'server.py'], cwd=os.path.join(ROOT, 'daxin-member'), env=env, stdout=log, stderr=subprocess.STDOUT)
        try:
            base = 'http://127.0.0.1:%d' % port
            for _ in range(40):
                try:
                    urllib.request.urlopen(base + '/App/Index', timeout=0.3).read(1)
                    break
                except Exception:
                    time.sleep(0.1)
            else:
                self.fail('member test server did not start')
            try:
                urllib.request.urlopen(base + '/g/Htmls/Bet/betprint.html', timeout=2)
                self.fail('betprint unexpectedly returned 200')
            except urllib.error.HTTPError as e:
                self.assertEqual(e.code, 404)
                body = e.read()
            self.assertEqual(len(body), 934)
            self.assertEqual(hashlib.sha256(body).hexdigest(), UPSTREAM_404_SHA256)
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill(); proc.wait()
            log.close()


if __name__ == '__main__':
    unittest.main(verbosity=2)
