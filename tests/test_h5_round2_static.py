#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E2/E3/E4 静态回归：验证器隔离、移动尺寸、玩法数量契约。"""
import re, unittest
from pathlib import Path
ROOT=Path('/opt/workspaces/other-project')
class H5Round2StaticTest(unittest.TestCase):
 def test_verifiers_use_isolation_and_mobile_viewport(self):
  for rel in ('tools/verify_h5_e2e4.py','tools/verify_h5_dobet_e3.py'):
   s=(ROOT/rel).read_text(encoding='utf-8')
   self.assertIn('local_sim_harness',s,rel); self.assertIn("'width':390",s.replace(' ',''),rel)
   self.assertNotIn('18082',s); self.assertNotIn('18083',s); self.assertNotIn('18084',s)
 def test_playtype_count_contracts(self):
  expected={2001:5,2102:7,2202:11,2300:2}
  for gid,count in expected.items():
   s=(ROOT/('daxin-member/webroot/_pages/h5/game%d.html'%gid)).read_text(encoding='utf-8')
   m=re.search(r'game_dropdown\s*=\s*\{\s*list:\s*\[(.*?)\]\s*\}',s,re.S)
   self.assertIsNotNone(m,gid)
   self.assertEqual(len(re.findall(r'\{\s*text\s*:',m.group(1))),count,gid)
 def test_h5_dobet_model_header_and_payload_reverse_facts(self):
  s=(ROOT/'tools/verify_h5_dobet_e3.py').read_text(encoding='utf-8')
  self.assertIn("header=='1'",s); self.assertIn('BetItems',s); self.assertIn('PeriodNo',s)
if __name__=='__main__':unittest.main()
