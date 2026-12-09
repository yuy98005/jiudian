#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os,sys,unittest
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..','shared'))
import daxin_test_isolation  # noqa: F401
import sim,entry_security

class SpeedTokenLoginGuardTest(unittest.TestCase):
 def test_unissued_or_forged_speed_token_is_rejected_before_login(self):
  r=sim.api_agent_do_login({'Token':['FORGED']},{'Info':'bad'})
  self.assertEqual(r,{'Status':2,'Data':'登录凭证已失效，请重新进入'})
 def test_issued_speed_token_is_accepted_and_not_single_use(self):
  token=entry_security.issue_speed_token()
  # Info 故意无效：能进入“加密参数错误”说明 token 已通过；不是伪造登录成功。
  r=sim.api_agent_do_login({'Token':[token]},{'Info':'bad'})
  self.assertEqual(r,{'Status':2,'Data':'加密参数错误'})
  r2=sim.api_agent_do_login({'Token':[token]},{'Info':'bad'})
  self.assertEqual(r2,{'Status':2,'Data':'加密参数错误'},'同一测速页多线路/密码重试不应把 token 误消费')
 def test_empty_token_keeps_direct_login_behavior(self):
  r=sim.api_agent_do_login({},{'Info':'bad'})
  self.assertEqual(r,{'Status':2,'Data':'加密参数错误'})
if __name__=='__main__':unittest.main()
