#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""C2 代理 report 明细/退水/退水明细动态链 regression。"""
import json, os, shutil, sys, tempfile, unittest
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0,os.path.join(ROOT,'shared'))
import daxin_test_isolation  # noqa: F401
import sim, reporting

class AgentReportC2Test(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.mkdtemp(prefix='report-c2-',dir='/opt/ops/tmp')
        self.old_state=sim.STATE_FILE; self.old_bets=sim.BETS_FILE
        sim.STATE_FILE=os.path.join(self.tmp,'state.json'); sim.BETS_FILE=os.path.join(self.tmp,'bets.json')
        sim._save_json(sim.STATE_FILE,{'open':True,'paused':False,'balance':1000,'credit':1000,'adjust':{},'finance':{'report_share_rate':0.5},'member_settings':{'actual_hold_rate':{},'odds_gap':{},'hold_money_discount':{str(reporting.VIRTUAL_MEMBER_ID):{'2001':[{'MarketTypeId':2034,'DiscountRate':95}]}}}})
        rows=[{'BetId':910001,'GameId':2001,'GameName':'英国赛车','PeriodNo':'20261208001','BetNo':203401,'BetNoFullName':'第三名 龙','BetNoName':'第三名 龙','Odds':2.0,'BetMoney':100.0,'TotalBetMoney':100.0,'BetTime':'2026-12-08 10:00:00','BetStatus':1,'IsCancel':False,'SettleStatus':1,'ResultStatus':'赢','MemberProfitMoney':100.0,'ResultMoney':200.0,'Account':'huiyuan111','MemberReturnWaterRate':0.865,'HandicapId':1}]
        sim._save_json(sim.BETS_FILE,rows)
    def tearDown(self):
        sim.STATE_FILE=self.old_state; sim.BETS_FILE=self.old_bets
        shutil.rmtree(self.tmp,ignore_errors=True)
    def q(self):
        return {'start':['2026-12-08'],'end':['2026-12-08'],'gameIds':['2001'],'settleStatus':['1']}
    def test_detail_water_math_and_template_contract(self):
        d=reporting.detail(self.q())['Data']
        self.assertEqual(d['RecordCount'],1)
        self.assertIn('GameList',d); self.assertIn('CurrentGameId',d); self.assertIn('PathInfo',d)
        row=d['DataList'][0]
        self.assertEqual(row['BetMoney'],100.0)
        self.assertAlmostEqual(row['ReturnWaterRate'],0.865)
        self.assertAlmostEqual(row['MemberWaterRate'],0.00865)
        self.assertEqual(row['MemberResultMoney'],100.0)
        self.assertEqual(row['MemberWaterMoney'],0.865)
        self.assertEqual(row['MemberProfitMoney'],100.865)
        self.assertEqual(row['YourResultResultMoney'],-50.0)
        self.assertEqual(row['YourResultWaterMoney'],0.4325)
        self.assertTrue(row['Parents'])
        for key in ('BetNoName','HandicapId','ResultStatus','SettleStatus','IsCancel'):
            self.assertIn(key,row)
        tail=d['DataList'][-1]
        self.assertIn('HandicapId',tail)
        self.assertEqual(tail['MemberWaterMoney'],0.865)
    def test_discount_detail_math(self):
        d=reporting.detail(self.q(),discount=True)['Data']
        row=d['DataList'][0]
        self.assertEqual(row['MemberDiscountRate'],95)
        self.assertEqual(row['MemberDiscountMoney'],95.0)
        self.assertEqual(row['YourDiscountMoney'],47.5)
        self.assertEqual(row['EarnHoldMoney'],47.5)
        tail=d['DataList'][-1]
        self.assertEqual(tail['MemberDiscountMoney'],95.0)
        self.assertEqual(tail['YourDiscountMoney'],47.5)
    def test_summary_member_summary_and_totals(self):
        s=reporting.summary(self.q())['Data']
        self.assertEqual(s['RecordCount'],1)
        row=s['DataList'][0]
        self.assertEqual(row['ChildType'],6)
        self.assertEqual(row['BetMoney'],100.0)
        self.assertEqual(row['MemberWaterMoney'],0.865)
        self.assertEqual(row['MemberProfitMoney'],100.865)
        self.assertEqual(len(s['DataList']),3)
        ms=reporting.member_summary(self.q())['Data']
        self.assertEqual(ms['DataList'][0]['ReportDay'],'2026-12-8')
        self.assertEqual(ms['DataList'][0]['MemberWaterMoney'],0.865)
        ds=reporting.summary(self.q(),discount=True)['Data']
        self.assertEqual(ds['DataList'][0]['MemberDiscountMoney'],95.0)
        self.assertEqual(ds['DataList'][0]['CompanyDiscountRateTurnOver'],50.0)
    def test_drilldown_stays_in_viewers_branch(self):
        membership = sim._agent_account_rows()
        membership.append({'MemberId': 6000001, 'ParentId': 4329962,
                           'Account': 'reportqa', 'MemberLevel': 11})
        sim._agent_account_save(membership)
        first_bet = sim._bets()[0]
        second_bet = dict(first_bet, BetId=910002, Account='reportqa', MemberId=6000001)
        sim._save_json(sim.BETS_FILE, [first_bet, second_bet])
        query = dict(self.q(), _local_memberid=['4329962'])
        for report in (reporting.member_summary, reporting.detail):
            self.assertEqual(report(dict(query, parentid=['4327489']))['Status'], 0)
        detail = reporting.detail(dict(query, parentid=['6000001']))['Data']
        self.assertEqual(detail['RecordCount'], 1)
        self.assertEqual(detail['Details'][0]['BetId'], 910002)
        self.assertEqual([node['NodeId'] for node in detail['PathInfo']['NodeList']], [4329962, 6000001])

    def test_detail_game_tab_narrows_selected_games(self):
        first = sim._bets()[0]
        sim._save_json(sim.BETS_FILE, [first,
                                      dict(first, BetId=910002, GameId=2300, BetMoney=25, TotalBetMoney=25),
                                      dict(first, BetId=910003, GameId=2102)])
        query = dict(self.q(), gameIds=['2001,2300'], pagesize=['1'])
        for game, bet_ids, count, total in ((2300, [910002], 1, 25), (0, [910002], 2, 125),
                                             (2102, [], 0, None)):
            with self.subTest(game=game):
                data = reporting.detail(dict(query, gameId=[str(game)]))['Data']
                rows = data['Details']
                self.assertEqual([row['BetId'] for row in rows if row['BetId']], bet_ids)
                self.assertEqual((data['RecordCount'], data['PageCount'], data['CurrentGameId']),
                                 (count, count, game))
                self.assertEqual([tab['GameId'] for tab in data['GameList']], [0, 2001, 2300])
                if total is not None:
                    self.assertEqual(rows[-1]['BetMoney'], total)

    def test_sim_handle_routes_and_empty_real_schema_shape(self):
        p=sim.handle('/Report/GetReportBetDetail',self.q(),{},game_id=2001)
        self.assertEqual(p['Status'],1)
        p=sim.handle('/Report/GetReportDiscountBetDetail',self.q(),{},game_id=2001)
        self.assertEqual(p['Status'],1)
        fp=os.path.join(ROOT,'capture-evidence/agent-report-c2-20261209/maps/report-response-summary.json')
        with open(fp,encoding='utf-8') as fh:
            ev=json.load(fh)
        self.assertEqual(ev['endpoint_counts'].get('/Report/GetReportSummary'),2)
        real=ev['endpoints']['/Report/GetReportSummary'][0]['body_json']['Data']
        for key in ('PathInfo','DataList','ParentLevel','ChildLevel','PageIndex','PageCount','PageSize','RecordCount','ViewDetail','IsAllowOverOdds','IsOddsDiff','LevelPath'):
            self.assertIn(key,real)
        ld=ev['endpoints']['/Report/GetReportLimitDays'][0]['body_json']['Data']
        self.assertFalse(ld['IsTradingBackendCompany'])
        self.assertFalse(ld['IsAllowHoldMoneyDiscountReport'])

if __name__=='__main__':
    unittest.main()
