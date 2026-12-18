#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""代理账户生命周期：开户、退水初始化、重置/设置自定义账号。"""
import copy,json,os,sys,unittest
import secrets
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..','shared'))
import daxin_test_isolation  # noqa: F401
import sim
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding


def enc(text):
    key=serialization.load_pem_private_key(open(os.path.join(sim.BASE,'local_rsa_private.pem'),'rb').read(),password=None).public_key()
    return key.encrypt(text.encode(),padding.PKCS1v15()).hex().upper()


def data_payload(obj):
    return {'Data': json.dumps(obj, ensure_ascii=False)}


class AgentAccountLifecycleTest(unittest.TestCase):
    def setUp(self):
        self.state0=copy.deepcopy(sim._state())
        # 安全码两段式用例使用本地公开演示码 safe123；tearDown 恢复运行前状态。
        row=sim._agent_account_find(4327465)
        row['IsSafeCode']=True
        row.pop('SafeCodeHash',None)
        row['SafeCodeSkipped']=False
        sim._agent_account_replace(row)
        sim.api_agent_member_status_write({'MemberId':['4329962']},'IsLocked',False)
        # 共享 state 可能被并行验证器/中断测试污染；本文件的 ut720000*/ucust* 账号
        # 均为临时夹具，setUp 先清理，tearDown 再恢复进入测试前的完整状态。
        rows=sim._agent_account_rows()
        rows=[x for x in rows if not str(x.get('Account') or '').startswith('ut720000') and not str(x.get('CustomAccount') or '').startswith('ucust')]
        sim._agent_account_save(rows)

    def tearDown(self):
        sim._save_json(sim.STATE_FILE,self.state0)

    def create_account(self, account='ut72000001'):
        payload={
            'Info': enc(account+',pw123456'), 'ParentId':'0', 'MemberLevel':'3',
            'Nickname':'单元测试', 'AccountMemo':'', 'MoneyType':'1',
            'BalanceGroupSetting':[{'BalanceGroup':'1','TotalHoldRate':'0','ParentHoldRateQuick':'0','Amount':'0'}],
            'CompetitionSetting':[], 'IsParentHoldSell':True, 'IsMultipleBet':True,
            'HoldSetting':[{'GameId':gid,'HoldRate':'0'} for gid in sim.GAME_CONFIGS],
        }
        r=sim.api_agent_create_member(data_payload(payload))
        self.assertEqual(r['Status'],1,r)
        return int(r['Data'])

    def test_member_list_and_setting_seed_schema(self):
        r=sim.handle('/Member/GetMemberList',{'memberlevel':['3']},{},game_id=2001)
        self.assertEqual(r['Status'],1)
        data=r['Data']
        self.assertIn('SearchModel',data); self.assertIn('MemberList',data); self.assertIn('BalanceGroupSummary',data)
        row=next(x for x in data['MemberList'] if x['Account']=='dx78132730')
        for key in ('ProxyArray','BalanceGroupInfo','IsCustomAccount','IsBindingOtp','CreatedTime'):
            self.assertIn(key,row)
        detail=sim.handle('/Member/GetMemberSetting',{'memberid':[str(row['MemberId'])]},{},game_id=2001)
        self.assertEqual(detail['Status'],1)
        self.assertEqual(detail['Data']['Account'],'dx78132730')

    def test_member_list_defaults_to_the_signed_in_agents_next_level(self):
        root_query = {'_local_memberid': ['4327465']}
        child_query = {'_local_memberid': ['4329962']}
        root_data = sim.api_agent_account_list(root_query)['Data']
        child_data = sim.api_agent_account_list(child_query)['Data']
        self.assertEqual(root_data['SearchModel']['MemberLevel'], 3)
        self.assertEqual(child_data['SearchModel']['MemberLevel'], 4)
        self.assertNotIn('dx78132730', [row['Account'] for row in child_data['MemberList']])
        members = sim.api_agent_account_list(dict(child_query, MemberLevel=['11']))['Data']
        self.assertEqual(members['SearchModel']['MemberLevel'], 11)

    def test_default_parent_matches_signed_in_agent_after_save(self):
        query = {'_local_memberid': ['4329962']}
        parent = sim._agent_account_find(4329962)
        code = secrets.token_hex(4)
        parent.update(IsSafeCode=True, SafeCodeHash=sim._hash_local_password(code))
        sim._agent_account_replace(parent)
        form = sim.api_agent_member_setting(query)['Data']['BalanceGroupSetting'][0]
        self.assertEqual(form['ParentBalance'], parent.get('Balance') or 0)
        payload = {'Info': enc('ut72000030,' + secrets.token_hex(6)), 'ParentId': '0', 'MemberLevel': '11'}
        body = data_payload(payload)
        body['InfoS'] = [enc(code)]
        result = sim.handle('/Member/CreateMember', query, body, end='agent')
        self.assertEqual(result['Status'], 1)
        data = sim.api_agent_account_list(dict(query, MemberLevel=['11'], account=['ut72000030']))['Data']
        self.assertEqual(data['SearchModel']['RecordCount'], 1)
        row = data['MemberList'][0]
        self.assertEqual((row['MemberId'], row['ParentId'], row['ParentLevel']),
                         (int(result['Data']), 4329962, 3))

    def test_create_member_initializes_lifecycle_flags_and_rejects_duplicates(self):
        before=len(sim._agent_account_rows())
        mid=self.create_account()
        rows=sim._agent_account_rows(); self.assertEqual(len(rows),before+1)
        row=sim._agent_account_find(mid)
        self.assertFalse(row['ReturnWaterDone']); self.assertFalse(row['OtpDone']); self.assertFalse(row['CustomDone'])
        self.assertNotIn('pw123456',json.dumps(row,ensure_ascii=False))
        dup_payload={'Data': json.dumps({'Info': enc('ut72000001,pw123456'),'MemberLevel':'3','Nickname':'dup'},ensure_ascii=False)}
        dup=sim.api_agent_create_member(dup_payload)
        self.assertEqual(dup,{'Status':2,'Data':'账号已存在'})

    def test_returnwater_requires_water_setting_and_marks_initialized(self):
        mid=self.create_account('ut72000002')
        bad={'MemberId':str(mid),'GameId':'2001','LimitWaterSetting':[{'MarketTypeId':21001,'OneBetMin':'2'}]}
        r=sim.api_agent_update_member_limit_water(data_payload(bad))
        self.assertEqual(r,{'Status':2,'Data':'参数错误(UMLW16)'})
        self.assertFalse(sim._agent_account_find(mid)['ReturnWaterDone'])
        good={'MemberId':str(mid),'GameId':'2001','LimitWaterSetting':[
            {'MarketTypeId':21001,'OneBetMin':'2','OneBetMax':'50000','OneItemMax':'300000',
             'WaterSetting':[{'HandicapId':'1','MarketTypeId':'21001','WaterRate':'0.865'}]}
        ],'EarnWaterHandicap':[{'BalanceGroup':1,'CompetitionId':'','ParentEarnWater':'0','HandicapIds':['1']}], 'SyncLimitWaterGameIds':[], 'CompetitionId':None, 'IsDefaultSource':False}
        r=sim.api_agent_update_member_limit_water(data_payload(good))
        self.assertEqual(r,{'Status':1,'Data':None})
        row=sim._agent_account_find(mid); self.assertTrue(row['ReturnWaterDone'])
        qr=sim.handle('/Member/GetMemberQuickLimitWater',{'memberid':[str(mid)],'gameid':['2001']},{},game_id=2001)
        self.assertEqual(qr['Status'],1); self.assertEqual(qr['Data']['MemberId'],mid); self.assertEqual(qr['Data']['GameId'],2001)

    def test_update_setting_password_uncustom_and_set_custom(self):
        mid=self.create_account('ut72000003')
        upd={'MemberId':str(mid),'Info':enc(str(mid)+',newpw123'),'MemberLevel':'3','Nickname':'改名','BalanceGroupSetting':[{'Amount':'0'}]}
        self.assertEqual(sim.api_agent_update_member_setting(data_payload(upd)),{'Status':1,'Data':None})
        row=sim._agent_account_find(mid); self.assertEqual(row['Nickname'],'改名')
        # 设置自定义账号：顺序为 custom,newpwd,oldpwd。
        ok=sim.api_agent_set_custom_account({'Info':enc('ucust123,newerpw,newpw123')})
        self.assertEqual(ok,{'Status':1,'Data':None})
        row=sim._agent_account_find(mid); self.assertEqual(row['CustomAccount'],'ucust123'); self.assertTrue(row['IsCustomAccount'])
        # 重置后清空，并允许再次设置。
        self.assertEqual(sim.api_agent_uncustom_account({},{'memberId':[str(mid)]}),{'Status':1,'Data':None})
        row=sim._agent_account_find(mid); self.assertFalse(row['IsCustomAccount']); self.assertFalse(row['CustomDone'])
        ok=sim.api_agent_set_custom_account({'Info':enc('ucust456,finalpw,newerpw')})
        self.assertEqual(ok['Status'],1,ok)
        self.assertEqual(sim._agent_account_find(mid)['CustomAccount'],'ucust456')


    def finish_returnwater(self, mid):
        payload={'MemberId':str(mid),'GameId':'2001','LimitWaterSetting':[
            {'MarketTypeId':21001,'OneBetMin':'2','OneBetMax':'50000','OneItemMax':'300000',
             'WaterSetting':[{'HandicapId':str(h),'MarketTypeId':'21001','WaterRate':'0.865'} for h in range(1,10)]}
        ],'EarnWaterHandicap':[{'BalanceGroup':1,'CompetitionId':'','ParentEarnWater':'0','HandicapIds':['1']}], 'SyncLimitWaterGameIds':[], 'CompetitionId':None, 'IsDefaultSource':False}
        r=sim.api_agent_update_member_limit_water(data_payload(payload))
        self.assertEqual(r,{'Status':1,'Data':None})

    def test_login_initialization_state_machine_and_password_semantics(self):
        mid=self.create_account('ut72000006')
        # 退水未完成：真实错误文案，不发会话。
        r=sim.api_agent_do_login({}, {'Info':enc('ut72000006,pw123456')})
        self.assertEqual(r,{'Status':2,'Data':'您的初始设置未完成，请联系上级'})
        self.finish_returnwater(mid)
        # 退水完成后可登录，但先跳 OTP。
        r=sim.api_agent_do_login({}, {'Info':enc('ut72000006,pw123456')})
        self.assertEqual(r['Status'],1); self.assertEqual(r['_local_memberid'],mid)
        self.assertEqual(sim.agent_initial_redirect(mid),'/Member/BindOtp')
        q={'_local_memberid':[str(mid)]}
        self.assertEqual(sim.api_agent_skip_otp({}, q),{'Status':1,'Data':None})
        self.assertEqual(sim.agent_initial_redirect(mid),'/Member/ChangeCustomAccount')
        # 设置自定义账号后，新密码立即生效；旧密码不能再登录。
        self.assertEqual(sim.api_agent_set_custom_account({'Info':enc('ucust999,newerpw,pw123456')}, q),{'Status':1,'Data':None})
        self.assertIsNone(sim.agent_initial_redirect(mid))
        old=sim.api_agent_do_login({}, {'Info':enc('ut72000006,pw123456')})
        self.assertEqual(old,{'Status':2,'Data':'您输入的用户名或密码不正确，请检查'})
        new=sim.api_agent_do_login({}, {'Info':enc('ucust999,newerpw')})
        self.assertEqual(new['Status'],1); self.assertEqual(new['_local_memberid'],mid)

    def test_lock_unlock_member_status_and_list_filter(self):
        mid=self.create_account('ut72000007')
        body={'MemberId':[str(mid)],'GameId':['2001'],'InfoS':[enc('safe123')]}
        r=sim.handle('/Member/LockMember',{},body,game_id=2001)
        self.assertEqual(r,{'Status':1,'Data':None})
        row=sim._agent_account_find(mid); self.assertTrue(row['IsLocked'])
        enabled=sim.handle('/Member/GetMemberList',{'memberlevel':['3'],'status':['1']},{},game_id=2001)
        self.assertNotIn(mid,[x['MemberId'] for x in enabled['Data']['MemberList']])
        locked=sim.handle('/Member/GetMemberList',{'memberlevel':['3'],'status':['4']},{},game_id=2001)
        hit=next(x for x in locked['Data']['MemberList'] if x['MemberId']==mid)
        self.assertTrue(hit['IsLocked'])
        r=sim.handle('/Member/ResumeLockedMember',{},body,game_id=2001,end='agent')
        self.assertEqual(r,{'Status':1,'Data':None})
        row=sim._agent_account_find(mid); self.assertFalse(row['IsLocked'])
        enabled=sim.handle('/Member/GetMemberList',{'memberlevel':['3'],'status':['1']},{},game_id=2001)
        self.assertIn(mid,[x['MemberId'] for x in enabled['Data']['MemberList']])
        missing=sim.handle('/Member/LockMember',{},{'MemberId':['49999999'],'GameId':['2001'],'InfoS':[enc('safe123')]},game_id=2001)
        self.assertEqual(missing,{'Status':2,'Data':'账号不存在'})

    def test_pause_resume_and_disable_enable_status_writes(self):
        mid=self.create_account('ut72000008')
        body={'MemberId':[str(mid)],'GameId':['2001'],'InfoS':[enc('safe123')]}
        for ep,field,value in [
            ('/Member/PauseMember','IsPaused',True),('/Member/ResumePausedMember','IsPaused',False),
            ('/Member/DisableMember','IsDisabled',True),('/Member/ResumeDisabledMember','IsDisabled',False),
        ]:
            r=sim.handle(ep,{},body,game_id=2001,end='agent')
            self.assertEqual(r,{'Status':1,'Data':None},ep)
            self.assertEqual(bool(sim._agent_account_find(mid)[field]),value,ep)
        # 停押/停用分别进入对应筛选；全部状态仍可见。
        sim.handle('/Member/PauseMember',{},body,game_id=2001,end='agent')
        paused=sim.handle('/Member/GetMemberList',{'memberlevel':['3'],'status':['2']},{},game_id=2001)
        self.assertIn(mid,[x['MemberId'] for x in paused['Data']['MemberList']])
        sim.handle('/Member/ResumePausedMember',{},body,game_id=2001,end='agent')
        sim.handle('/Member/DisableMember',{},body,game_id=2001,end='agent')
        disabled=sim.handle('/Member/GetMemberList',{'memberlevel':['3'],'status':['3']},{},game_id=2001)
        self.assertIn(mid,[x['MemberId'] for x in disabled['Data']['MemberList']])
        allrows=sim.handle('/Member/GetMemberList',{'memberlevel':['3'],'status':['0']},{},game_id=2001)
        self.assertIn(mid,[x['MemberId'] for x in allrows['Data']['MemberList']])
        sim.handle('/Member/ResumeDisabledMember',{},body,game_id=2001,end='agent')

    def test_router_exposes_lifecycle_endpoints(self):
        mid=self.create_account('ut72000004')
        # F7：CreateMember 属安全码两段式端点，代理端必须 end='agent' 且带正确 InfoS。
        body=data_payload({'Info':enc('ut72000005,pw123456'),'MemberLevel':'3','Nickname':'x'})
        body['InfoS']=[enc('safe123')]
        r=sim.handle('/Member/CreateMember',{},body,game_id=2001,end='agent')
        self.assertEqual(r['Status'],1)
        r=sim.handle('/Member/SkipOtp',{}, {}, game_id=2001)
        self.assertEqual(r,{'Status':1,'Data':None})

    def test_member_list_and_level_tree_are_dynamic(self):
        # 真实站证据：账户列表初始加载是不带参数的裸调，返回当前代理动态下级，
        # 不得回退静态 zzk 演示数据；层级树计数必须与动态账户体系一致。
        mid=self.create_account('ut72000006')
        bare=sim.handle('/Member/GetMemberList',{},{},game_id=2001)
        self.assertIsNotNone(bare,'裸调不得回退静态演示证据')
        accounts=[x['Account'] for x in bare['Data']['MemberList']]
        self.assertIn('ut72000006',accounts)
        self.assertFalse(any(str(a).startswith('zzk') for a in accounts),'不得混入 zzk 演示账号')
        cnt=sim.handle('/Member/GetLowerMemberCount',{},{},game_id=2001)
        lv3=next(x for x in cnt['Data']['MemberCountList'] if x['Level']==3)
        real=sum(1 for x in sim._agent_account_rows() if int(x.get('MemberLevel') or 0)==3)
        self.assertEqual(lv3['MemberCount'],real)
        self.assertNotEqual(lv3['MemberCount'],249,'不得是静态演示计数')


    def test_create_and_returnwater_router_enforce_safe_code_two_phase(self):
        payload={'Info':enc('ut72000020,pw123456'),'ParentId':'4327465','MemberLevel':'11','Nickname':'安全码测试','MoneyType':'1',
                 'BalanceGroupSetting':[{'BalanceGroup':'1','ParentHoldRateQuick':'0','ProfitLimitRate':'0','Amount':'0','IsNextDayAmountEnabled':False,'NextDayAmount':'0'}],
                 'CompetitionSetting':[],'GameSetting':[],'IsMultipleBet':True,
                 'HoldSetting':[{'GameId':gid,'HoldRate':'0'} for gid in sim.GAME_CONFIGS]}
        body=data_payload(payload)
        missing=sim.handle('/Member/CreateMember',{},body,game_id=2001,end='agent')
        self.assertEqual(missing,{'Status':7,'Data':''})
        self.assertIsNone(sim._agent_account_by_login('ut72000020'))
        body['InfoS']=[enc('safe123')]
        created=sim.handle('/Member/CreateMember',{},body,game_id=2001,end='agent')
        self.assertEqual(created['Status'],1,created)
        mid=int(created['Data'])
        rw={'MemberId':str(mid),'GameId':'2001','LimitWaterSetting':[{'MarketTypeId':21001,'OneBetMin':'2','OneBetMax':'50000','OneItemMax':'300000','WaterSetting':[{'HandicapId':'1','MarketTypeId':'21001','WaterRate':'0.865'}]}], 'EarnWaterHandicap':[{'HandicapIds':[1]}], 'SyncLimitWaterGameIds':[]}
        rwbody=data_payload(rw)
        query={'_local_memberid':['4327465']}
        missing=sim.handle('/Member/UpdateMemberLimitWater',query,rwbody,game_id=2001,end='agent')
        self.assertEqual(missing,{'Status':7,'Data':''})
        self.assertFalse(sim._agent_account_find(mid)['ReturnWaterDone'])
        rwbody['InfoS']=[enc('safe123')]
        done=sim.handle('/Member/UpdateMemberLimitWater',query,rwbody,game_id=2001,end='agent')
        self.assertEqual(done,{'Status':1,'Data':None})
        self.assertTrue(sim._agent_account_find(mid)['ReturnWaterDone'])
        # 该账号未登录/未下注，按真实前置语义仍可删除；同时避免污染后续“首个待初始化账号”用例。
        deleted=sim.handle('/Member/DeleteMember',{},{'memberId':[str(mid)],'GameId':['2001'],'InfoS':[enc('safe123')]},game_id=2001,end='agent')
        self.assertEqual(deleted,{'Status':1,'Data':None})

    def test_add_member_setting_uses_dynamic_parent_available_balance(self):
        parent=sim._agent_account_find(4327465)
        parent['Amount']=1000; parent['Balance']=777; sim._agent_account_replace(parent)
        r=sim.handle('/Member/GetMemberSetting',{'memberid':['0'],'MemberLevel':['11'],'type':['add']},{},game_id=2001,end='agent')
        self.assertEqual(r['Status'],1)
        bg=r['Data']['BalanceGroupSetting'][0]
        self.assertEqual(bg['Amount'],0)
        self.assertEqual(bg['Balance'],777)
        self.assertEqual(bg['ParentAmount'],1000)
        self.assertEqual(bg['ParentBalance'],777)


if __name__=='__main__':
    unittest.main(verbosity=2)
