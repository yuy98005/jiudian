#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""F4 账号状态语义：停用/锁定/停押对登录、下注与下级传播。"""
import copy,json,os,sys,time,unittest
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..','shared'))
import daxin_test_isolation  # noqa: F401
import sim
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding


def enc(text):
    key=serialization.load_pem_private_key(open(os.path.join(sim.BASE,'local_rsa_private.pem'),'rb').read(),password=None).public_key()
    return key.encrypt(text.encode(),padding.PKCS1v15()).hex().upper()


def data_payload(obj):
    return {'Data': json.dumps(obj,ensure_ascii=False)}


class F4AccountStatusEffectsTest(unittest.TestCase):
    def setUp(self):
        self.state0=copy.deepcopy(sim._state())
        rows=sim._agent_account_rows()
        rows=[x for x in rows if not str(x.get('Account') or '').startswith('f4t')]
        sim._agent_account_save(rows)

    def tearDown(self):
        sim._save_json(sim.STATE_FILE,self.state0)

    def create_account(self,account,level='11',parent_id='4327465',parent_level='2',amount='0'):
        payload={
            'Info':enc(account+',pw123456'),'ParentId':parent_id,'MemberLevel':level,
            'Nickname':'F4状态测试','AccountMemo':'','MoneyType':'1',
            'BalanceGroupSetting':[{'BalanceGroup':'1','ParentHoldRateQuick':'0','ProfitLimitRate':'0','Amount':amount,'IsNextDayAmountEnabled':False,'NextDayAmount':'0'}],
            'CompetitionSetting':[],'GameSetting':[],'IsMultipleBet':True,
            'HoldSetting':[{'GameId':gid,'HoldRate':'0'} for gid in sim.GAME_CONFIGS],
        }
        r=sim.api_agent_create_member(data_payload(payload))
        self.assertEqual(r['Status'],1,r)
        return int(r['Data'])

    def finish_returnwater(self,mid):
        payload={'MemberId':str(mid),'GameId':'2001','LimitWaterSetting':[
            {'MarketTypeId':21001,'OneBetMin':'2','OneBetMax':'50000','OneItemMax':'300000',
             'WaterSetting':[{'HandicapId':'1','MarketTypeId':'21001','WaterRate':'0.865'}]}
        ],'EarnWaterHandicap':[{'HandicapIds':[1]}],'SyncLimitWaterGameIds':[]}
        r=sim.api_agent_update_member_limit_water(data_payload(payload))
        self.assertEqual(r['Status'],1,r)

    def new_member(self,account='f4tmember01',parent_id='4327465',balance=100):
        mid=self.create_account(account,'11',parent_id,'3' if str(parent_id)!='4327465' else '2',str(balance))
        self.finish_returnwater(mid)
        row=sim._agent_account_find(mid)
        row['Balance']=balance; row['Amount']=balance
        sim._agent_account_replace(row)
        return mid

    def login(self,account,pwd='pw123456'):
        return sim.api_agent_do_login({}, {'Info':enc(account+','+pwd)})

    def dobet(self,account):
        st=sim._state();st['member_login_account']=account;sim._save_json(sim.STATE_FILE,st)
        # 固定营业中段仿真时刻，避免真实系统时间刚好跨封盘时把停押断言污染成封盘断言。
        sim_ts=time.mktime(time.strptime('2026-12-08 12:00:00','%Y-%m-%d %H:%M:%S'))
        period=str(sim.period_info(sim_ts,game_id=2001)['period_no'])
        bp=json.dumps({'BetItems':[{'BetNo':'200201','Odds':'2.1982','BetMoney':2}],'PeriodNo':period},separators=(',',':'))
        return sim.api_do_bet({'betParams':bp,'_sim_ts':str(int(sim_ts))},'',2001)

    def test_disable_lock_pause_login_semantics_are_exact(self):
        mid=self.new_member('f4tmember01')
        body={'MemberId':[str(mid)],'GameId':['2001']}
        sim.api_agent_member_status_write(body,'IsDisabled',True)
        self.assertEqual(self.login('f4tmember01'),{'Status':2,'Data':'您的账号已经被禁用'})
        sim.api_agent_member_status_write(body,'IsDisabled',False)
        self.assertEqual(self.login('f4tmember01')['Status'],1)
        sim.api_agent_member_status_write(body,'IsLocked',True)
        self.assertEqual(self.login('f4tmember01'),{'Status':2,'Data':'您的账号已经被锁定'})
        sim.api_agent_member_status_write(body,'IsLocked',False)
        sim.api_agent_member_status_write(body,'IsPaused',True)
        self.assertEqual(self.login('f4tmember01')['Status'],1,'停押不得阻断登录')

    def test_pause_blocks_dobet_and_sets_read_models_without_touching_rows(self):
        mid=self.new_member('f4tmember02',balance=100)
        self.assertEqual(self.login('f4tmember02')['Status'],1)
        before=len(sim._bets())
        body={'MemberId':[str(mid)],'GameId':['2001']}
        sim.api_agent_member_status_write(body,'IsPaused',True)
        r=self.dobet('f4tmember02')
        self.assertEqual(r,{'Status':2,'Data':'用户当前账号已被停押'})
        self.assertEqual(len(sim._bets()),before,'停押失败不得写注单')
        row=sim._agent_account_find(mid);self.assertEqual(float(row['Balance']),100.0,'停押失败不得扣款')
        mi=sim.api_member_info(2001)
        self.assertEqual(mi['Data']['IsPaused'],1)
        sim_ts=time.mktime(time.strptime('2026-12-08 12:00:00','%Y-%m-%d %H:%M:%S'))
        bd=sim.api_bet_data({'MarketTypeIds':['["2002"]'],'Link':['liangm'],'_sim_ts':[str(int(sim_ts))]},{},2001)
        self.assertEqual(bd['Data']['IsPaused'],1)
        item=next(x for x in bd['Data']['OddsDatas'] if int(x['BetNo'])==200201)
        self.assertEqual(item['IsPaused'],0,'账号停押只置顶层 IsPaused，不伪装成单玩法停押')

    def test_parent_status_propagates_to_child_login_and_betting(self):
        parent=self.create_account('f4tparent01','3','4327465','2','0')
        self.finish_returnwater(parent)
        child=self.new_member('f4tchild01',str(parent),balance=100)
        pbody={'MemberId':[str(parent)],'GameId':['2001']}
        sim.api_agent_member_status_write(pbody,'IsPaused',True)
        self.assertEqual(self.login('f4tchild01')['Status'],1,'上级停押不得阻断下级登录')
        self.assertEqual(self.dobet('f4tchild01'),{'Status':2,'Data':'用户当前账号已被停押'})
        sim.api_agent_member_status_write(pbody,'IsPaused',False)
        sim.api_agent_member_status_write(pbody,'IsDisabled',True)
        self.assertEqual(self.login('f4tchild01'),{'Status':2,'Data':'您的账号已经被禁用'})
        sim.api_agent_member_status_write(pbody,'IsDisabled',False)
        sim.api_agent_member_status_write(pbody,'IsLocked',True)
        self.assertEqual(self.login('f4tchild01')['Status'],1,'上级锁定不传播给下级新登录')
        sim.api_agent_member_status_write(pbody,'IsLocked',False)
        cbody={'MemberId':[str(child)],'GameId':['2001']}
        sim.api_agent_member_status_write(cbody,'IsLocked',True)
        self.assertEqual(self.login('f4tchild01'),{'Status':2,'Data':'您的账号已经被锁定'})

    def test_h5_login_uses_same_exact_status_messages(self):
        mid=self.new_member('f4tmember03')
        body={'MemberId':[str(mid)],'GameId':['2001']}
        sim.api_agent_member_status_write(body,'IsDisabled',True)
        r=sim.api_h5_do_login({}, {'Info':enc('f4tmember03,pw123456')})
        self.assertEqual(r,{'Status':2,'Data':'您的账号已经被禁用'})
        sim.api_agent_member_status_write(body,'IsDisabled',False)
        sim.api_agent_member_status_write(body,'IsLocked',True)
        r=sim.api_h5_do_login({}, {'Info':enc('f4tmember03,pw123456')})
        self.assertEqual(r,{'Status':2,'Data':'您的账号已经被锁定'})


if __name__=='__main__':
    unittest.main(verbosity=2)
