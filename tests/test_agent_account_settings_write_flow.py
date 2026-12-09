import copy,json,os,sys,unittest
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..','shared'))
import daxin_test_isolation  # noqa: F401
import sim
def body(x): return {'Data':json.dumps(x,ensure_ascii=False)}
class AgentAccountSettingsWriteFlowTest(unittest.TestCase):
 def setUp(self): self.state0=copy.deepcopy(sim._state())
 def tearDown(self): sim._save_json(sim.STATE_FILE,self.state0)
 def test_actual_hold_rate_roundtrip_and_validation(self):
  rows=[{'BalanceGroup':1,'CompetitionId':0,'ActualHoldRate':12},{'BalanceGroup':2,'CompetitionId':0,'ActualHoldRate':34}]
  self.assertEqual(sim.api_member_update_actual_hold_rate(body({'MemberId':123,'ActualHoldRateSetting':rows})),{'Status':1,'Data':'保存成功'})
  got=sim.api_member_get_actual_hold_rate({'MemberId':'123'})['Data']['ActualHoldRateSetting']
  self.assertEqual([(x['BalanceGroup'],x['ActualHoldRate']) for x in got],[(1,12),(2,34)])
  before=copy.deepcopy(got)
  bad=[{'BalanceGroup':1,'CompetitionId':0,'ActualHoldRate':101}]
  self.assertEqual(sim.api_member_update_actual_hold_rate(body({'MemberId':123,'ActualHoldRateSetting':bad}))['Status'],2)
  self.assertEqual(sim.api_member_get_actual_hold_rate({'MemberId':'123'})['Data']['ActualHoldRateSetting'],before)
  self.assertEqual(sim.api_member_update_actual_hold_rate(body({'MemberId':0,'ActualHoldRateSetting':rows}))['Status'],2)
 def test_hold_money_discount_roundtrip_and_validation(self):
  rows=[{'MarketTypeId':2001,'DiscountRate':5},{'MarketTypeId':2002,'DiscountRate':0}]
  self.assertEqual(sim.api_member_update_hold_money_discount(body({'MemberId':123,'GameId':2001,'Data':rows})),{'Status':1,'Data':'保存成功'})
  got=sim.api_member_get_hold_money_discount({'MemberId':'123','GameId':'2001'})['Data']['List']
  self.assertEqual({x['MarketTypeId']:x['DiscountRate'] for x in got if x['MarketTypeId'] in (2001,2002)},{2001:5.0,2002:0.0})
  before=copy.deepcopy(got)
  self.assertEqual(sim.api_member_update_hold_money_discount(body({'MemberId':123,'GameId':9999,'Data':rows}))['Status'],2)
  self.assertEqual(sim.api_member_update_hold_money_discount(body({'MemberId':123,'GameId':2001,'Data':[{'MarketTypeId':2001,'DiscountRate':-1}]}))['Status'],2)
  self.assertEqual(sim.api_member_get_hold_money_discount({'MemberId':'123','GameId':'2001'})['Data']['List'],before)
 def test_odds_gap_roundtrip_and_validation(self):
  rows=[{'MarketTypeId':2087,'Gap1':-0.1,'Gap2':-0.2},{'MarketTypeId':2088,'Gap1':0,'Gap2':''}]
  self.assertEqual(sim.api_member_update_odds_gap_setting(body({'MemberId':123,'GameId':3101,'OddsGapSetting':rows})),{'Status':1,'Data':'保存成功'})
  got=sim.api_member_get_odds_gap_setting({'MemberId':'123','GameId':'3101'})['Data']['OddsGapSetting']
  self.assertEqual(got[0]['Gap1'],-0.1); self.assertEqual(got[0]['Gap2'],-0.2); self.assertIsNone(got[1]['Gap2'])
  before=copy.deepcopy(got)
  self.assertEqual(sim.api_member_update_odds_gap_setting(body({'MemberId':123,'GameId':3101,'OddsGapSetting':[{'MarketTypeId':2087,'Gap1':0.1,'Gap2':''}]}))['Status'],2)
  self.assertEqual(sim.api_member_get_odds_gap_setting({'MemberId':'123','GameId':'3101'})['Data']['OddsGapSetting'],before)
  self.assertEqual(sim.api_member_update_odds_gap_setting(body({'MemberId':123,'GameId':0,'OddsGapSetting':rows}))['Status'],2)
if __name__=='__main__': unittest.main()
