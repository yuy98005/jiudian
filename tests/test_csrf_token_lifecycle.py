#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os,sys,time,unittest
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..','shared'))
import entry_security

class CsrfTokenLifecycleTest(unittest.TestCase):
 def test_form_token_requires_pair_cookie(self):
  t=entry_security.issue_csrf()
  c=entry_security.csrf_cookie(t)
  self.assertTrue(entry_security.validate_csrf(t,cookie=c,require_cookie=True))
  self.assertFalse(entry_security.validate_csrf(t,cookie='wrong',require_cookie=True))
  self.assertFalse(entry_security.validate_csrf(t,cookie='',require_cookie=True))
 def test_token_expires(self):
  now=time.time(); t=entry_security.issue_csrf(now=now); c=entry_security.csrf_cookie(t)
  self.assertTrue(entry_security.validate_csrf(t,now=now+1,cookie=c,require_cookie=True))
  self.assertFalse(entry_security.validate_csrf(t,now=now+entry_security.TTL_SECONDS+1,cookie=c,require_cookie=True))
 def test_multiple_tokens_can_share_stable_client_cookie(self):
  cookie='client-cookie-x'; a=entry_security.issue_csrf(cookie=cookie); b=entry_security.issue_csrf(cookie=cookie)
  self.assertNotEqual(a,b)
  self.assertTrue(entry_security.validate_csrf(a,cookie=cookie,require_cookie=True))
  self.assertTrue(entry_security.validate_csrf(b,cookie=cookie,require_cookie=True))
if __name__=='__main__':unittest.main()
