#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""C8：Level11 直属会员开户、初始化、按层级下注与上级可见。"""
import copy,json,os,sys,unittest
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..','shared'))
import daxin_test_isolation  # noqa: F401
import sim
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding

def enc(text):
    key=serialization.load_pem_private_key(open(os.path.join(sim.BASE,'local_rsa_private.pem'),'rb').read(),password=None).public_key()
    return key.encrypt(text.encode(),padding.PKCS1v15()).hex().upper()

def dp(obj): return {'Data':json.dumps(obj,ensure_ascii=False)}

class Member11ChainTest(unittest.TestCase):
    def setUp(self):
        self.files={}
        for fp in (sim.STATE_FILE,sim.BETS_FILE):
            self.files[fp]=open(fp,'rb').read()
        self.orig_period=sim.period_info
        self.orig_biz=sim.is_business_open
        sim.is_business_open = lambda ts=None: True
        info=dict(sim.period_info()); info.update({'is_closed':False,'close_cd':100,'draw_cd':130})
        self.fake_info=info; sim.period_info=lambda ts=None,game_id=None:self.fake_info
        sim._save_json(sim.STATE_FILE,{'open':True,'paused':False,'balance':1000.0,'credit':1000.0,'adjust':{}})
        sim._save_json(sim.BETS_FILE,[])

    def tearDown(self):
        sim.period_info=self.orig_period
        sim.is_business_open=self.orig_biz
        for fp,data in self.files.items():
            tmp=fp+'.restoretmp'
            open(tmp,'wb').write(data); os.replace(tmp,fp)

    def create_member11(self):
        payload={'Info':enc('dm72000001,pw123456'),'ParentId':'4327465','MemberLevel':'11','Nickname':'C8单元测试','MoneyType':'1',
                 'BalanceGroupSetting':[{'BalanceGroup':'1','ParentHoldRateQuick':'0','ProfitLimitRate':'0','Amount':'100','IsNextDayAmountEnabled':False,'NextDayAmount':'0'}],
                 'CompetitionSetting':[],'GameSetting':[{'GameId':2001,'WaterMode':'1'}],'IsMultipleBet':True,
                 'HoldSetting':[{'GameId':gid,'HoldRate':'0'} for gid in sim.GAME_CONFIGS]}
        r=sim.api_agent_create_member(dp(payload)); self.assertEqual(r['Status'],1,r)
        return int(r['Data'])

    def finish_init(self,mid):
        rw={'MemberId':str(mid),'GameId':'2001','LimitWaterSetting':[{'MarketTypeId':21001,'OneBetMin':'2','OneBetMax':'50000','OneItemMax':'300000','WaterSetting':[{'HandicapId':'1','MarketTypeId':'21001','WaterRate':'0.865'}]}], 'EarnWaterHandicap':[{'HandicapIds':[1]}], 'SyncLimitWaterGameIds':[]}
        self.assertEqual(sim.api_agent_update_member_limit_water(dp(rw)),{'Status':1,'Data':None})
        self.assertEqual(sim.api_agent_skip_otp(),{'Status':1,'Data':None})
        r=sim.api_agent_set_custom_account({'Info':enc('dmz7200001,newpw123,pw123456')})
        self.assertEqual(r,{'Status':1,'Data':None})

    def visible_row(self):
        data=sim.api_bet_data({}, {}, 2001)['Data']
        row=next(r for r in data['OddsDatas'] if not int(r.get('IsPaused') or 0))
        return data,row

    def test_create_direct_member11_parent_semantics_and_parent_selector(self):
        mid=self.create_member11(); row=sim._agent_account_find(mid)
        self.assertEqual(row['MemberLevel'],11); self.assertEqual(row['ParentId'],4327465); self.assertEqual(row['ParentLevel'],2)
        lst=sim.handle('/Member/GetMemberList',{'memberlevel':['11'],'status':['0']},{},game_id=2001,end='agent')
        item=next(x for x in lst['Data']['MemberList'] if x['MemberId']==mid)
        self.assertEqual(item['ParentLevel'],2)
        lv11=next(x for x in item['ProxyArray'] if x['MemberLevel']==11)
        self.assertEqual(lv11['MemberId'],0); self.assertIsNone(lv11['Account'])
        lower=sim.handle('/Member/GetLowerMember',{'MemberLevel':['2'],'create_level':['11']},{},game_id=2001,end='agent')
        self.assertIn(4327465,[x['MemberId'] for x in lower['Data']['MemberList']])

    def test_custom_login_bet_hierarchy_balance_and_agent_monitor_visibility(self):
        mid=self.create_member11(); self.finish_init(mid)
        login=sim.api_agent_do_login({},{'Info':enc('dmz7200001,newpw123')})
        self.assertEqual(login['Status'],1,login); self.assertEqual(int(login['_local_memberid']),mid)
        data,row=self.visible_row(); before=sim._agent_account_find(mid)['Balance']
        body={'betParams':[json.dumps({'BetItems':[{'BetNo':row['BetNo'],'Odds':row['Odds'],'BetMoney':10}], 'PeriodNo':data['PeriodNo']},ensure_ascii=False)]}
        r=sim.api_do_bet(body,game_id=2001)
        self.assertEqual(r['Status'],1,r); self.assertEqual(r['Data']['BetItems'][0]['Status'],1)
        bet=sim._bets()[0]
        self.assertEqual(bet['Account'],'dm72000001')
        self.assertEqual(bet['MemberId'],mid)
        self.assertEqual(bet['Lv2Account'],'zzkk688888')
        self.assertEqual(sim._agent_account_find(mid)['Balance'],round(before-10,2))
        info=sim.api_member_info(2001)['Data']
        self.assertEqual(info['BetMoney'],10)
        details=sim.api_bet_details({'gameid':['2001']})['Data']
        self.assertEqual(details['RecordCount'],1); self.assertEqual(details['BetDetails'][0]['BetId'],bet['BetId'])
        mon=sim.api_monitor_bet_list({'betNo':[str(row['BetNo'])],'pageSize':['20']},2001)['Data']
        self.assertEqual(mon['RecordCount'],1)
        self.assertEqual(mon['BetList'][0]['MemberAccount'],'dm72000001')
        self.assertEqual(mon['BetList'][0]['Lv2Account'],'zzkk688888')

    def test_delete_member_reversible_only_before_bet(self):
        mid=self.create_member11()
        r=sim.handle('/Member/DeleteMember',{},{'memberId':[str(mid)],'GameId':['2001'],'InfoS':[enc('safe123')]},game_id=2001,end='agent')
        self.assertEqual(r,{'Status':1,'Data':None})
        self.assertIsNone(sim._agent_account_find(mid))

if __name__=='__main__': unittest.main(verbosity=2)
