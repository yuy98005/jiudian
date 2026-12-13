#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""F1：一单到底全链数值对账。

注入可控开奖号码，覆盖：下注扣款 → 会员注单 → 代理即时注单 → 到期开奖结算 →
派彩+退水入账 → 会员余额 → profit_report/明细/账目逐层对平。
"""
import json
import os
import sys
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'shared'))
import daxin_test_isolation  # noqa: F401
import sim


def money(x):
    return round(float(x), 4)


class F1EndToEndReconciliationTest(unittest.TestCase):
    def setUp(self):
        self.files = {}
        for fp in (sim.STATE_FILE, sim.BETS_FILE):
            with open(fp, 'rb') as fh:
                self.files[fp] = fh.read()
        self.orig_period = sim.period_info
        self.orig_business_open = sim.is_business_open
        # 使用下一真实期，避免第二笔下注前的赔率轮询把第一笔按历史期自动结算。
        current = sim.period_info()
        info = dict(sim.period_info(current['draw_ts'], 2001))
        self.period = info['period_no']
        self.draw_ts = info['draw_ts']
        self.fake_info = info
        sim.period_info = lambda ts=None, game_id=None: dict(self.fake_info)
        sim.is_business_open = lambda ts=None: True

        # 可控开奖：冠军 1，因此 冠军小(201202) 赢、冠军大(201201) 输。
        self.nums = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
        data = sim.api_bet_data({}, {}, 2001)['Data']
        self.rows = {int(r['BetNo']): r for r in data['OddsDatas'] if int(r['BetNo']) in (201201, 201202)}
        self.assertEqual(sorted(self.rows), [201201, 201202])
        self.mt = int(self.rows[201201]['MarketTypeId'])

        def water(rate):
            return {'LimitWaterSetting': [{'MarketTypeId': self.mt, 'WaterSetting': [{'HandicapId': '1', 'MarketTypeId': str(self.mt), 'WaterRate': str(rate)}]}]}
        now = '2026-12-09 01:00:00'
        accounts = [
          {'MemberId': 4327465, 'ParentId': 0, 'ParentLevel': 1, 'MoneyType': 1, 'Account': 'zzk688', 'CustomAccount': 'zzkk688888', 'Nickname': '一级', 'MemberLevel': 2, 'Amount': 0, 'Balance': 0, 'TotalHoldRate': 90, 'LimitWaterSettings': {'2001': water(1.5)}, 'HoldSetting': [], 'CreatedTime': now, 'UpdatedTime': now},
          {'MemberId': 5001003, 'ParentId': 4327465, 'ParentLevel': 2, 'MoneyType': 1, 'Account': 'f1agent3', 'CustomAccount': 'f1agent3c', 'Nickname': '二级', 'MemberLevel': 3, 'Amount': 0, 'Balance': 0, 'TotalHoldRate': 30, 'LimitWaterSettings': {'2001': water(1.2)}, 'HoldSetting': [], 'CreatedTime': now, 'UpdatedTime': now},
          {'MemberId': 5001004, 'ParentId': 5001003, 'ParentLevel': 3, 'MoneyType': 1, 'Account': 'f1agent4', 'CustomAccount': 'f1agent4c', 'Nickname': '三级', 'MemberLevel': 4, 'Amount': 0, 'Balance': 0, 'TotalHoldRate': 10, 'LimitWaterSettings': {'2001': water(1.0)}, 'HoldSetting': [], 'CreatedTime': now, 'UpdatedTime': now},
          {'MemberId': 5001011, 'ParentId': 5001004, 'ParentLevel': 4, 'MoneyType': 1, 'Account': 'f1member', 'CustomAccount': 'f1memberc', 'Nickname': '会员', 'MemberLevel': 11, 'Amount': 1000, 'Balance': 1000.0, 'TotalHoldRate': 0, 'LimitWaterSettings': {'2001': water(0.5)}, 'HoldSetting': [], 'CreatedTime': now, 'UpdatedTime': now},
        ]
        state = {
            'open': True, 'paused': False, 'balance': 1000.0, 'credit': 1000.0, 'adjust': {},
            'member_login_account': 'f1member', 'agent_accounts': accounts,
            'finance': {}, 'member_settings': {'actual_hold_rate': {}, 'odds_gap': {}, 'hold_money_discount': {}},
            'draw_overrides': {'2001:%s' % self.period: self.nums},
        }
        sim._save_json(sim.STATE_FILE, state)
        sim._save_json(sim.BETS_FILE, [])

    def tearDown(self):
        sim.period_info = self.orig_period
        sim.is_business_open = self.orig_business_open
        for fp, data in self.files.items():
            tmp = fp + '.restoretmp'
            with open(tmp, 'wb') as fh:
                fh.write(data)
            os.replace(tmp, fp)

    def q(self, **extra):
        today = time.strftime('%Y-%m-%d')
        q = {'startDate': today, 'endDate': today, 'gameIds': '2001', 'settleStatus': '1'}
        q.update(extra)
        return q

    def place(self, bet_no, amount):
        row = self.rows[bet_no]
        body = {'betParams': [json.dumps({'BetItems': [{'BetNo': bet_no, 'Odds': row['Odds'], 'BetMoney': amount}], 'PeriodNo': self.period}, ensure_ascii=False)]}
        r = sim.api_do_bet(body, game_id=2001)
        self.assertEqual(r['Status'], 1, r)
        self.assertEqual(r['Data']['BetItems'][0]['Status'], 1)
        return sim._bets()[0]

    def test_full_chain_numbers_reconcile(self):
        member = sim._agent_account_find(5001011)
        before_balance = float(member['Balance'])
        win_amount = 20.0
        lose_amount = 10.0
        odds = float(self.rows[201202]['Odds'])
        self.assertEqual(float(self.rows[201201]['Odds']), odds)

        win_bet = self.place(201202, win_amount)
        lose_bet = self.place(201201, lose_amount)
        total_bet = win_amount + lose_amount
        self.assertEqual(sim._agent_account_find(5001011)['Balance'], round(before_balance - total_bet, 2))

        # 开奖前：会员未结明细与代理 monitor 即时注单均可见，且状态仍是未结算。
        info = sim.api_member_info(2001)['Data']
        self.assertEqual(info['BetMoney'], total_bet)
        details = sim.api_bet_details({'gameid': ['2001']})['Data']
        self.assertEqual(details['RecordCount'], 2)
        self.assertEqual(sorted(x['BetId'] for x in details['BetDetails']), sorted([win_bet['BetId'], lose_bet['BetId']]))
        for bet in (win_bet, lose_bet):
            mon = sim.api_monitor_bet_list({'betNo': [str(bet['BetNo'])], 'pageSize': ['20']}, 2001)['Data']
            self.assertEqual(mon['RecordCount'], 1)
            row = mon['BetList'][0]
            self.assertEqual(row['BetId'], bet['BetId'])
            self.assertEqual(row['MemberAccount'], 'f1member')
            self.assertEqual(row['Lv2Account'], 'zzkk688888')
            self.assertEqual(row['Lv3Account'], 'f1agent3c')
            self.assertEqual(row['Lv4Account'], 'f1agent4c')
            self.assertEqual(row['BetStatus'], '未结算')

        # 可控开奖确认：冠军 1 → 小赢大输。
        self.assertEqual(sim.draw_numbers(self.period, 2001), self.nums)
        self.assertEqual(sim.betno_result(201202, self.nums), 'win')
        self.assertEqual(sim.betno_result(201201, self.nums), 'lose')
        sim.settle_due_bets(self.draw_ts)

        bets = {int(x['BetNo']): x for x in sim._bets()}
        win_row = bets[201202]; lose_row = bets[201201]
        win_profit = round(win_amount * (odds - 1), 6)
        win_payout = round(win_amount * odds, 6)
        lose_profit = -lose_amount
        member_profit = round(win_profit + lose_profit, 6)
        water_win = round(win_amount * 0.005, 6)
        water_lose = round(lose_amount * 0.005, 6)
        total_water = round(water_win + water_lose, 6)
        self.assertEqual(win_row['ResultStatus'], '赢')
        self.assertEqual(win_row['MemberProfitMoney'], win_profit)
        self.assertEqual(win_row['ResultMoney'], win_payout)
        self.assertEqual(win_row['MemberWaterMoney'], water_win)
        self.assertEqual(win_row['MemberNetProfitMoney'], round(win_profit + water_win, 6))
        self.assertEqual(lose_row['ResultStatus'], '输')
        self.assertEqual(lose_row['MemberProfitMoney'], lose_profit)
        self.assertEqual(lose_row['ResultMoney'], 0.0)
        self.assertEqual(lose_row['MemberWaterMoney'], water_lose)

        # 余额：下注扣 30；赢单含本金派彩 + 两单退水入账；重复幂等。
        expected_balance = round(before_balance - total_bet + win_payout + total_water, 6)
        self.assertEqual(sim._agent_account_find(5001011)['Balance'], expected_balance)
        sim.settle_due_bets(self.draw_ts + 1)
        self.assertEqual(sim._agent_account_find(5001011)['Balance'], expected_balance)

        gross = round(-member_profit, 2)  # 代理侧毛输赢：会员赢为正时上级为负。
        def money2(v):
            from decimal import Decimal, ROUND_HALF_UP
            return float(Decimal(str(round(float(v), 8))).quantize(Decimal('0.000001'), rounding=ROUND_HALF_UP))
        def part(rate):
            return money2(gross * rate)
        def hold(rate):
            return money2(total_bet * rate)

        top = sim.api_profit_report_summary(self.q())['Data']
        row = next(x for x in top['DataList'] if x.get('ChildId') == 5001003)
        self.assertEqual(row['BetCount'], 2)
        self.assertEqual(row['BetMoney'], total_bet)
        self.assertEqual(row['MemberProfitMoney'], member_profit)
        self.assertEqual(row['MemberResultMoney'], win_payout)
        self.assertEqual(row['MemberWaterMoney'], total_water)
        self.assertEqual(row['ChildHoldMoney'], hold(0.30))
        self.assertAlmostEqual(row['ChildProfitMoney'], part(0.30), places=2)
        self.assertEqual(row['SelfHoldMoney'], hold(0.90 - 0.30))
        self.assertAlmostEqual(row['SelfHoldProfitMoney'], part(0.90 - 0.30), places=2)
        self.assertAlmostEqual(row['SelfPayProfitMoney'], part(1 - 0.90), places=2)
        self.assertAlmostEqual(row['LowerPayProfitMoney'], part(1 - 0.30), places=2)
        self.assertEqual(row['ParentDiffWaterMoney'], round(total_bet * (0.015 - 0.012), 2))

        mid3 = sim.api_profit_report_summary(self.q(parentid='5001003'))['Data']
        row3 = next(x for x in mid3['DataList'] if x.get('ChildId') == 5001004)
        self.assertEqual(row3['ChildHoldMoney'], hold(0.10))
        self.assertAlmostEqual(row3['ChildProfitMoney'], part(0.10), places=2)
        self.assertEqual(row3['SelfHoldMoney'], hold(0.30 - 0.10))
        self.assertAlmostEqual(row3['SelfHoldProfitMoney'], part(0.30 - 0.10), places=2)
        self.assertAlmostEqual(row3['SelfPayProfitMoney'], part(1 - 0.30), places=2)
        self.assertAlmostEqual(row3['LowerPayProfitMoney'], part(1 - 0.10), places=2)
        self.assertEqual(row3['ParentDiffWaterMoney'], round(total_bet * (0.012 - 0.010), 2))

        mid4 = sim.api_profit_report_summary(self.q(parentid='5001004'))['Data']
        row4 = next(x for x in mid4['DataList'] if x.get('ChildId') == 5001011)
        self.assertEqual(row4['ChildType'], 6)
        self.assertEqual(row4['ChildHoldMoney'], 0.0)
        self.assertEqual(row4['SelfHoldMoney'], hold(0.10))
        self.assertAlmostEqual(row4['SelfHoldProfitMoney'], part(0.10), places=2)
        self.assertAlmostEqual(row4['SelfPayProfitMoney'], part(1 - 0.10), places=2)
        self.assertAlmostEqual(row4['LowerPayProfitMoney'], part(1.0), places=2)
        self.assertEqual(row4['ParentDiffWaterMoney'], round(total_bet * (0.010 - 0.005), 2))

        # 报表与底层注单逐笔对平：明细总额=两笔底层注单，汇总=明细合计。
        detail = sim.api_profit_bet_detail(self.q(parentid='5001011'))['Data']
        self.assertEqual(detail['RecordCount'], 2)
        detail_rows = detail['DataList'][:2]
        self.assertEqual(sorted(x['BetId'] for x in detail_rows), sorted([win_bet['BetId'], lose_bet['BetId']]))
        self.assertEqual(round(sum(float(x['BetMoney']) for x in detail_rows), 2), total_bet)
        self.assertEqual(round(sum(float(x['MemberProfitMoney']) for x in detail_rows), 6), member_profit)
        total_row = detail['DataList'][-1]
        self.assertEqual(total_row['BetMoney'], total_bet)
        self.assertEqual(total_row['MemberProfitMoney'], member_profit)

        member_summary = sim.api_profit_member_summary(self.q(parentid='5001011'))['Data']
        ms = member_summary['DataList'][0]
        self.assertEqual(ms['BetCount'], 2)
        self.assertEqual(ms['BetMoney'], total_bet)
        self.assertEqual(ms['MemberProfitMoney'], member_profit)

        ledger = sim.api_profit_ledger_summary(self.q(reportType='1'))['Data']
        lr = next(x for x in ledger['DataList'] if x.get('BetMoney') == total_bet)
        self.assertEqual(lr['MemberProfitMoney'], member_profit)
        self.assertAlmostEqual(lr['SelfHoldProfitMoney'], part(0.90 - 0.30), places=2)


if __name__ == '__main__':
    unittest.main(verbosity=2)
