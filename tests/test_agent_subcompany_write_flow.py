import copy,json,os,sys,unittest
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..','shared'))
import daxin_test_isolation  # noqa: F401
import sim
class AgentSubCompanyWriteFlowTest(unittest.TestCase):
 def setUp(self): self.state0=copy.deepcopy(sim._state())
 def tearDown(self): sim._save_json(sim.STATE_FILE,self.state0)
 def test_release_requires_all_rows_for_same_subcompany_then_create_update(self):
  _,rows,cands=sim._subcompany_store(); before=len(rows); self.assertGreaterEqual(before,2); self.assertEqual(cands,[])
  sid=rows[0]['SubCompanyId']; account=rows[0]['Account']
  same=[x for x in rows if x['SubCompanyId']==sid]
  self.assertGreater(len(same),1)  # 真实静态证据：同一 SubCompanyId 可有多行
  payload={'SubCompanyId':sid,'SystemName':'系统A','SafeCode':'abc123','SafeCodeType':'3'}
  self.assertEqual(sim.api_subcompany_create({'Data':json.dumps(payload)})['Data'],'该一级代理不可设置')
  # 删第一行时不释放，因为同 sid 仍有其他设置行
  first=same[0]
  self.assertEqual(sim.api_subcompany_delete({'id':str(first['Id'])}),{'Status':1,'Data':'删除成功'})
  self.assertEqual(sim._subcompany_store()[2],[])
  # 删除同 sid 剩余全部行后才进入未设置候选池
  for row in list(sim._subcompany_store()[1]):
   if row['SubCompanyId']==sid:
    self.assertEqual(sim.api_subcompany_delete({'id':str(row['Id'])}),{'Status':1,'Data':'删除成功'})
  cands=sim._subcompany_store()[2]
  self.assertEqual(len(cands),1); self.assertEqual(cands[0]['SubCompanyId'],sid)
  # 重新新增；同 sid 多行是合法真实结构，不能再按 sid 唯一拦截
  self.assertEqual(sim.api_subcompany_create({'Data':json.dumps(payload)}),{'Status':1,'Data':'添加成功'})
  rows=sim._subcompany_store()[1]; row=rows[-1]
  self.assertEqual(row['SubCompanyId'],sid); self.assertEqual(row['Account'],cands[0]['Account'])  # 同 sid 多账号真实语义未取证，候选账号按本地结构推断
  self.assertEqual(sim._subcompany_store()[2],[])
  # 修改成功与失败不变
  upd={'Id':row['Id'],'SubCompanyId':sid,'SystemName':'系统B','SafeCode':'a1b2c3','SafeCodeType':'3'}
  self.assertEqual(sim.api_subcompany_update({'data':json.dumps(upd)}),{'Status':1,'Data':'保存成功'})
  self.assertEqual(sim._subcompany_store()[1][-1]['SystemName'],'系统B')
  before_row=copy.deepcopy(sim._subcompany_store()[1][-1])
  bad={'Id':row['Id'],'SubCompanyId':sid,'SystemName':'系统C','SafeCode':'bad!','SafeCodeType':'3'}
  self.assertEqual(sim.api_subcompany_update({'data':json.dumps(bad)})['Status'],2)
  self.assertEqual(sim._subcompany_store()[1][-1],before_row)
  self.assertEqual(sim.api_subcompany_update({'data':json.dumps({'Id':999999,'SubCompanyId':sid,'SystemName':'x','SafeCode':'abc123','SafeCodeType':'3'})})['Status'],2)
  self.assertEqual(sim.api_subcompany_delete({'id':str(row['Id'])}),{'Status':1,'Data':'删除成功'})
  self.assertEqual(sim.api_subcompany_delete({'id':str(row['Id'])})['Status'],2)
if __name__=='__main__': unittest.main()
