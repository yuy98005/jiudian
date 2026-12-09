import copy,json,os,sys,unittest
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..','shared'))
import daxin_test_isolation  # noqa: F401
import sim
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding

def enc(text):
 key=serialization.load_pem_private_key(open(sim.os.path.join(sim.BASE,'local_rsa_private.pem'),'rb').read(),password=None).public_key()
 return key.encrypt(text.encode(),padding.PKCS1v15()).hex().upper()
def payload(**kw):
 d={'GroupId':[str(sim._operator_group_rows()[0]['GroupId'])],'GameId':['2001'],'FirstName':'测','LastName':'试','Telephone':'','Remark':'','HideDigits':'0'}
 d.update(kw); return {'Data':json.dumps(d,ensure_ascii=False)}
class AgentOperatorWriteFlowTest(unittest.TestCase):
 def setUp(self): self.state0=copy.deepcopy(sim._state())
 def tearDown(self): sim._save_json(sim.STATE_FILE,self.state0)
 def test_create_update_password_flow_and_failures(self):
  before=len(sim._operator_rows())
  bad=sim.api_operator_create(payload())
  self.assertEqual(bad,{'Status':2,'Data':'加密参数错误'})
  info=enc('optunit%20a,pwd123')
  ok=sim.api_operator_create(payload(Info=info))
  self.assertEqual(ok,{'Status':1,'Data':'保存成功'})
  rows=sim._operator_rows(); self.assertEqual(len(rows),before+1)
  row=rows[-1]; self.assertEqual(row['Account'],'optunit a'); self.assertNotIn('Info',row); self.assertNotIn('LoginPwd',row)
  dup=sim.api_operator_create(payload(Info=enc('optunit%20a,other')))
  self.assertEqual(dup,{'Status':2,'Data':'账号已存在'})
  mid=row['MemberId']
  detail=sim.api_operator_data({'MemberId':str(mid)})['Data']
  self.assertEqual(detail['Account'],'optunit a')
  upd={'Data':json.dumps({'MemberId':mid,'GroupId':[str(row['GroupId'])],'GameId':['2001','2002'],'FirstName':'改','LastName':'名','Telephone':'123','Remark':'r','HideDigits':'1'},ensure_ascii=False)}
  self.assertEqual(sim.api_operator_update(upd),{'Status':1,'Data':'保存成功'})
  row=sim._operator_rows()[-1]
  self.assertEqual(row['OperatorName'],'改 名'); self.assertEqual(row['GameIds'],[2001,2002])
  self.assertEqual(sim.api_operator_update({'Data':json.dumps({'MemberId':999999,'GroupId':['1'],'GameId':['2001']})})['Status'],2)
  self.assertEqual(sim.api_operator_update_password({'Data':json.dumps({'Info':enc(str(mid)+',newpass')})}),{'Status':1,'Data':'保存成功'})
  self.assertEqual(sim.api_operator_update_password({'Data':json.dumps({'Info':enc('999999,newpass')})})['Status'],2)
  self.assertEqual(sim.api_operator_update_password({'Data':json.dumps({'Info':'bad'})})['Status'],2)
 def test_group_game_required(self):
  x=payload(Info=enc('a,b')); d=json.loads(x['Data']); d['GroupId']=[]; x['Data']=json.dumps(d)
  self.assertEqual(sim.api_operator_create(x)['Data'],'未选择任何管理员组')
  x=payload(Info=enc('a,b')); d=json.loads(x['Data']); d['GameId']=['9999']; x['Data']=json.dumps(d)
  self.assertEqual(sim.api_operator_create(x)['Data'],'未选择任何游戏')
if __name__=='__main__': unittest.main()
