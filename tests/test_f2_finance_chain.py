#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""F2：下注金额→退水/占成快照→派彩→余额→profit_report 层级分配端到端对账。"""
import json, os, sys, time, unittest
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0,os.path.join(ROOT,'shared'))
import daxin_test_isolation  # noqa: F401
import sim

class F2FinanceChainTest(unittest.TestCase):
    def setUp(self):
        self.files={}
        for fp in (sim.STATE_FILE,sim.BETS_FILE):
            with open(fp,'rb') as fh: self.files[fp]=fh.read()
        self.orig_period=sim.period_info
        self.orig_biz=sim.is_business_open
        sim.is_business_open = lambda ts=None: True
        self.period='20200101001'
        info=dict(sim.period_info())
        info.update({'period_no':self.period,'prev_no':'20200101000','is_closed':False,'close_cd':100,'draw_cd':130})
        sim.period_info=lambda ts=None,game_id=None:dict(info)
        nums=sim.draw_numbers(self.period,2001)
        lose_num=(nums[0] % 10)+1
        self.bet_no=201100+lose_num
        data=sim.api_bet_data({}, {}, 2001)['Data']
        self.odds_row=next(r for r in data['OddsDatas'] if int(r['BetNo'])==self.bet_no and not int(r.get('IsPaused') or 0))
        self.mt=int(self.odds_row.get('MarketTypeId') or 0)
        def water(rate):
            return {'LimitWaterSetting':[{'MarketTypeId':self.mt,'WaterSetting':[{'HandicapId':'1','MarketTypeId':str(self.mt),'WaterRate':str(rate)}]}]}
        now='2026-12-09 01:00:00'
        self.accounts=[
          {'MemberId':4327465,'ParentId':0,'ParentLevel':1,'MoneyType':1,'Account':'zzk688','CustomAccount':'zzkk688888','Nickname':'一级','MemberLevel':2,'Amount':0,'Balance':0,'TotalHoldRate':90,'LimitWaterSettings':{'2001':water(1.5)},'HoldSetting':[],'CreatedTime':now,'UpdatedTime':now},
          {'MemberId':5001003,'ParentId':4327465,'ParentLevel':2,'MoneyType':1,'Account':'f2agent3','CustomAccount':'f2agent3c','Nickname':'二级','MemberLevel':3,'Amount':0,'Balance':0,'TotalHoldRate':30,'LimitWaterSettings':{'2001':water(1.2)},'HoldSetting':[],'CreatedTime':now,'UpdatedTime':now},
          {'MemberId':5001004,'ParentId':5001003,'ParentLevel':3,'MoneyType':1,'Account':'f2agent4','CustomAccount':'f2agent4c','Nickname':'三级','MemberLevel':4,'Amount':0,'Balance':0,'TotalHoldRate':10,'LimitWaterSettings':{'2001':water(1.0)},'HoldSetting':[],'CreatedTime':now,'UpdatedTime':now},
          {'MemberId':5001011,'ParentId':5001004,'ParentLevel':4,'MoneyType':1,'Account':'f2member','CustomAccount':'f2memberc','Nickname':'会员','MemberLevel':11,'Amount':1000,'Balance':1000.0,'TotalHoldRate':0,'LimitWaterSettings':{'2001':water(0.5)},'HoldSetting':[],'CreatedTime':now,'UpdatedTime':now},
        ]
        state={'open':True,'paused':False,'balance':1000.0,'credit':1000.0,'adjust':{},'member_login_account':'f2member','agent_accounts':self.accounts,
               'finance':{},'member_settings':{'actual_hold_rate':{},'odds_gap':{},'hold_money_discount':{}}}
        sim._save_json(sim.STATE_FILE,state); sim._save_json(sim.BETS_FILE,[])

    def tearDown(self):
        sim.period_info=self.orig_period
        sim.is_business_open=self.orig_biz
        for fp,data in self.files.items():
            tmp=fp+'.restoretmp'
            with open(tmp,'wb') as fh: fh.write(data)
            os.replace(tmp,fp)

    def place_and_settle(self):
        body={'betParams':[json.dumps({'BetItems':[{'BetNo':self.bet_no,'Odds':self.odds_row['Odds'],'BetMoney':20}], 'PeriodNo':self.period},ensure_ascii=False)]}
        r=sim.api_do_bet(body,game_id=2001)
        self.assertEqual(r['Status'],1,r)
        bet=sim._bets()[0]
        sim.settle_due_bets(time.time())
        return bet['BetId']

    def q(self,**extra):
        today=time.strftime('%Y-%m-%d')
        q={'startDate':today,'endDate':today,'gameIds':'2001','settleStatus':'1'}
        q.update(extra); return q

    def test_bet_snapshot_settlement_wallet_and_hierarchy_reports(self):
        member=sim._agent_account_find(5001011)
        before=float(member['Balance'])
        bid=self.place_and_settle()
        bet=next(x for x in sim._bets() if int(x['BetId'])==bid)
        self.assertEqual(bet['Account'],'f2member')
        self.assertEqual(bet['Lv2Id'],4327465); self.assertEqual(bet['Lv3Id'],5001003); self.assertEqual(bet['Lv4Id'],5001004)
        self.assertEqual(bet['Lv2HoldRate'],90); self.assertEqual(bet['Lv3HoldRate'],30); self.assertEqual(bet['Lv4HoldRate'],10)
        self.assertEqual(bet['Lv2WaterRate'],1.5); self.assertEqual(bet['Lv3WaterRate'],1.2); self.assertEqual(bet['Lv4WaterRate'],1.0)
        self.assertEqual(bet['MemberReturnWaterRate'],0.5)
        money=20.0; odds=float(self.odds_row['Odds'])
        self.assertEqual(bet['ResultStatus'],'输')
        self.assertEqual(bet['MemberProfitMoney'],-20.0)
        self.assertEqual(bet['MemberWaterMoney'],0.1)
        self.assertEqual(bet['MemberNetProfitMoney'],-19.9)
        # 下注扣 20，结算无派彩但退水 0.10 入账；重复结算不重复入账。
        self.assertEqual(sim._agent_account_find(5001011)['Balance'],round(before-money+0.1,2))
        sim.settle_due_bets(time.time())
        self.assertEqual(sim._agent_account_find(5001011)['Balance'],round(before-money+0.1,2))

        top=sim.api_profit_report_summary(self.q())['Data']
        row=next(x for x in top['DataList'] if x.get('ChildId')==5001003)
        self.assertEqual(row['ChildType'],1)
        self.assertEqual(row['BetMoney'],20.0); self.assertEqual(row['MemberProfitMoney'],-20.0)
        self.assertEqual(row['ChildHoldMoney'],6.0); self.assertEqual(row['ChildProfitMoney'],6.0)
        self.assertEqual(row['SelfHoldMoney'],12.0); self.assertEqual(row['SelfHoldProfitMoney'],12.0)
        self.assertEqual(row['SelfPayProfitMoney'],2.0); self.assertEqual(row['LowerPayProfitMoney'],14.0)
        self.assertEqual(row['ParentDiffWaterMoney'],0.06)

        mid3=sim.api_profit_report_summary(self.q(parentid='5001003'))['Data']
        row3=next(x for x in mid3['DataList'] if x.get('ChildId')==5001004)
        self.assertEqual(row3['ChildHoldMoney'],2.0); self.assertEqual(row3['ChildProfitMoney'],2.0)
        self.assertEqual(row3['SelfHoldMoney'],4.0); self.assertEqual(row3['SelfHoldProfitMoney'],4.0)
        self.assertEqual(row3['SelfPayProfitMoney'],14.0); self.assertEqual(row3['LowerPayProfitMoney'],18.0)
        self.assertEqual(row3['ParentDiffWaterMoney'],0.04)

        mid4=sim.api_profit_report_summary(self.q(parentid='5001004'))['Data']
        row4=next(x for x in mid4['DataList'] if x.get('ChildId')==5001011)
        self.assertEqual(row4['ChildType'],6)
        self.assertEqual(row4['ChildHoldMoney'],0.0); self.assertEqual(row4['SelfHoldMoney'],2.0)
        self.assertEqual(row4['SelfHoldProfitMoney'],2.0); self.assertEqual(row4['SelfPayProfitMoney'],18.0)
        self.assertEqual(row4['ParentDiffWaterMoney'],0.1)

        ms=sim.api_profit_member_summary(self.q(parentid='5001011'))['Data']
        self.assertEqual(ms['DataList'][0]['BetMoney'],20.0)
        self.assertEqual(ms['DataList'][0]['MemberProfitMoney'],-20.0)
        detail=sim.api_profit_bet_detail(self.q(parentid='5001011'))['Data']
        self.assertEqual(detail['RecordCount'],1)
        dr=detail['DataList'][0]
        self.assertEqual(dr['MemberWaterRate'],0.5)
        self.assertEqual(len(dr['Parents']),10)
        self.assertEqual(dr['Parents'][7]['Id'],5001004); self.assertEqual(dr['Parents'][7]['HoldRate'],10)
        self.assertEqual(dr['Parents'][8]['Id'],5001003); self.assertEqual(dr['Parents'][8]['HoldRate'],30)
        self.assertEqual(dr['Parents'][9]['Id'],4327465); self.assertEqual(dr['Parents'][9]['HoldRate'],90)

        larger=sim.api_profit_ledger_summary(self.q(reportType='2',ledgerlargerid='1'))['Data']
        lr=next(x for x in larger['DataList'] if x.get('ParentAccount')=='f2agent3c')
        self.assertEqual(lr['ChildHoldMoneyTurnOver'],6.0)
        self.assertEqual(lr['ParentHoldMoney'],12.0)
        self.assertEqual(lr['ParentDiffWaterMoney'],0.06)
        contribution=sim.api_profit_contribution(self.q(reportType='7'))['Data']
        cr=next(x for x in contribution['DataList'] if x.get('ChildId')==5001003)
        self.assertEqual(cr['ContributionProfitMoney'],12.0)

if __name__=='__main__': unittest.main(verbosity=2)
