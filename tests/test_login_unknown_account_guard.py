#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os,sys,unittest
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..','shared'))
import daxin_test_isolation  # noqa: F401
import sim
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding

def enc(text):
 key=serialization.load_pem_private_key(open(os.path.join(sim.BASE,'local_rsa_private.pem'),'rb').read(),password=None).public_key()
 return key.encrypt(text.encode(),padding.PKCS1v15()).hex().upper()

class LoginUnknownAccountGuardTest(unittest.TestCase):
 def test_unknown_account_never_falls_back_to_demo_main_account(self):
  r=sim.api_agent_do_login({},{'Info':enc('no_such_account_zz,x')})
  self.assertEqual(r,{'Status':2,'Data':'您输入的用户名或密码不正确，请检查'})
  self.assertNotIn('_local_memberid',r)
 def test_seed_account_wrong_password_rejected(self):
  r=sim.api_agent_do_login({},{'Info':enc('zzk688,wrongpw')})
  self.assertEqual(r['Status'],2); self.assertNotIn('_local_memberid',r)
 def test_seed_account_explicit_demo_password_x_accepted(self):
  r=sim.api_agent_do_login({},{'Info':enc('zzk688,x')})
  self.assertEqual(r.get('Status'),1,r)
  self.assertIn('_local_memberid',r)
if __name__=='__main__':unittest.main()
