#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os,sys,time,unittest
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..','shared'))
import entry_security

class MemberSessionCookieSecurityTest(unittest.TestCase):
 def test_signed_cookie_roundtrip(self):
  c=entry_security.issue_member_session(4327489)
  self.assertEqual(entry_security.validate_member_session(c),4327489)
 def test_plain_member_id_cookie_is_rejected(self):
  self.assertEqual(entry_security.validate_member_session('4327489'),0)
 def test_forged_signature_and_expired_cookie_rejected(self):
  c=entry_security.issue_member_session(4327489)
  # 翻转末位（末位可能本就是 '0'，固定替换会偶发无效篡改）
  flipped=('1' if c[-1]=='0' else '0')
  self.assertEqual(entry_security.validate_member_session(c[:-1]+flipped),0)
  now=time.time(); old=entry_security.issue_member_session(4327489,now=now-13*3600)
  self.assertEqual(entry_security.validate_member_session(old,now=now),0)
if __name__=='__main__':unittest.main()
