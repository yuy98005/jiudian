#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""F5/F6 信用/现金资金模型与存取款、剩余额度回收权限边界。"""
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

class F5F6MoneyTypeSaveDrawTest(unittest.TestCase):
    def setUp(self):
        self.state0=copy.deepcopy(sim._state())
        rows=sim._agent_account_rows()
        rows=[x for x in rows if not str(x.get('Account') or '').startswith(('f56x','f56p','f56c')) and int(x.get('MemberId') or 0) not in (49996000,)]
        sim._agent_account_save(rows)
        zzk=sim._agent_account_find(4327465);zzk['Balance']=1000;zzk['Amount']=1000;sim._agent_account_replace(zzk)

    def tearDown(self):
        sim._save_json(sim.STATE_FILE,self.state0)

    def create(self,account,level,parent,moneytype,amount):
        payload={'Info':enc(account+',pw123456'),'ParentId':str(parent),'MemberLevel':str(level),'MoneyType':str(moneytype),
                 'Nickname':'F56测试','BalanceGroupSetting':[{'BalanceGroup':'1','Amount':str(amount)}],'HoldSetting':[],'IsMultipleBet':True}
        r=sim.api_agent_create_member(dp(payload));self.assertEqual(r['Status'],1,r)
        return int(r['Data'])

    def test_credit_edit_amount_extends_remaining_credit_but_cash_edit_does_not(self):
        credit=self.create('f56c001',11,4327465,1,100)
        row=sim._agent_account_find(credit);row['Balance']=40;sim._agent_account_replace(row)  # 已用 60
        upd={'MemberId':str(credit),'Nickname':'x','BalanceGroupSetting':[{'Amount':'150'}]}
        self.assertEqual(sim.api_agent_update_member_setting(dp(upd)),{'Status':1,'Data':None})
        row=sim._agent_account_find(credit)
        self.assertEqual(row['Amount'],150);self.assertEqual(float(row['Balance']),90.0,'信用模式按额度 delta 顺延剩余额度')
        cash=self.create('f56c002',11,4327465,2,100)
        row=sim._agent_account_find(cash);row['Balance']=40;sim._agent_account_replace(row)
        upd={'MemberId':str(cash),'Nickname':'x','BalanceGroupSetting':[{'Amount':'150'}]}
        self.assertEqual(sim.api_agent_update_member_setting(dp(upd)),{'Status':1,'Data':None})
        row=sim._agent_account_find(cash)
        self.assertEqual(row['Amount'],150);self.assertEqual(float(row['Balance']),40.0,'现金模式不能用编辑额度直接改钱包')

    def make_cash_chain(self):
        parent=self.create('f56p001',3,4327465,2,500)
        child=self.create('f56c003',11,parent,2,0)
        return parent,child

    def test_cash_savedraw_direct_parent_transfer_schema_and_log(self):
        parent,child=self.make_cash_chain()
        q={'memberid':[str(child)],'_local_memberid':[str(parent)]}
        g=sim.api_agent_get_save_draw(q)
        self.assertEqual(g['Status'],1)
        self.assertIn('SaveToken',g['Data'])
        bal=g['Data']['BalanceList'][0]
        self.assertEqual((bal['ParentBalance'],bal['Balance']),(500,0))
        body=dp({'MemberId':str(child),'SaveToken':g['Data']['SaveToken'],'SaveDrawType':'1','AmountList':[{'Amount':'200','BalanceGroup':1}]})
        self.assertEqual(sim.api_agent_do_save_draw(q,body),{'Status':1,'Data':None})
        self.assertEqual(float(sim._agent_account_find(parent)['Balance']),300.0)
        self.assertEqual(float(sim._agent_account_find(child)['Balance']),200.0)
        # 取款方向反向转移，并生成模板所需日志字段。
        g=sim.api_agent_get_save_draw(q)
        body=dp({'MemberId':str(child),'SaveToken':g['Data']['SaveToken'],'SaveDrawType':'2','AmountList':[{'Amount':'50','BalanceGroup':1}]})
        self.assertEqual(sim.api_agent_do_save_draw(q,body),{'Status':1,'Data':None})
        self.assertEqual(float(sim._agent_account_find(parent)['Balance']),350.0)
        self.assertEqual(float(sim._agent_account_find(child)['Balance']),150.0)
        log=sim.api_agent_savedraw_log({'Data':['{}']})['Data']
        self.assertEqual(log['RecordCount'],2)
        self.assertEqual(log['SaveTotalMoney'],200);self.assertEqual(log['GetTotalMoney'],50)
        self.assertIn('OperatorAccount',log['ListData'][0]);self.assertIn('AfterBalance',log['ListData'][0])

    def test_savedraw_permission_boundaries_and_credit_exact_error(self):
        parent,child=self.make_cash_chain()
        credit_error=sim.api_agent_get_save_draw({'memberid':['4327489'],'_local_memberid':['4327465']})
        self.assertEqual(credit_error,{'Status':2,'Data':'参数错误(GSD2)'})
        # zzk 不是 child 的直属上级；默认不可跨层级。
        q={'memberid':[str(child)],'_local_memberid':['4327465']}
        self.assertEqual(sim.api_agent_get_save_draw(q),{'Status':2,'Data':'参数错误(GSD2)'})
        row=sim._agent_account_find(child);row['IsOverLevelSaveDraw']=True;sim._agent_account_replace(row)
        g=sim.api_agent_get_save_draw(q)
        self.assertEqual(g['Status'],1,'IsOverLevelSaveDraw=true 才允许跨层级现金存取')
        self.assertEqual(g['Data']['ParentAccount'],sim._agent_account_find(4327465).get('CustomAccount') or sim._agent_account_find(4327465).get('Account'))

    def test_recycle_balance_requires_level0_and_recycles_credit_remainder(self):
        child=self.create('f56c004',11,4327465,1,100)
        row=sim._agent_account_find(child);row['Balance']=40;sim._agent_account_replace(row)
        body=dp({'MemberId':str(child),'BalanceGroup':1})
        denied=sim.api_agent_recycle_balance({'_local_memberid':['4327465']},body)
        self.assertEqual(denied,{'Status':2,'Data':'参数错误(RB3)'})
        company=dict(sim._agent_account_find(4327465));company.update({'MemberId':49996000,'MemberLevel':0,'Account':'f56xcompany','CustomAccount':'f56xcompany'})
        rows=sim._agent_account_rows();rows.append(company);sim._agent_account_save(rows)
        before_parent=float(sim._agent_account_find(4327465)['Balance'])
        ok=sim.api_agent_recycle_balance({'_local_memberid':['49996000']},body)
        self.assertEqual(ok,{'Status':1,'Data':None})
        row=sim._agent_account_find(child)
        self.assertEqual(float(row['Balance']),0.0);self.assertEqual(float(row['Amount']),60.0)
        self.assertEqual(float(sim._agent_account_find(4327465)['Balance']),before_parent+40.0)

if __name__=='__main__':
    unittest.main(verbosity=2)
