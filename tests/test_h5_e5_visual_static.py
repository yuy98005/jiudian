#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E5 H5 视觉配对工具链静态回归。"""
import json,sys,unittest
from pathlib import Path
ROOT=Path('/opt/workspaces/other-project')
sys.path.insert(0,str(ROOT/'tools'))
import h5_e5_visual_lib as nav

class H5E5VisualStaticTest(unittest.TestCase):
 def test_route_coverage_counts_match_e2_contract(self):
  for gid in (2001,2002,2003,2102,2103,2202,2203):
   main=[x for x in nav.MENU]
   self.assertEqual(len(main)+4,14,gid)  # 10主路由+waybetmodel+WeekStatDate/Detail+wildcard
  for gid in (2300,2301):
   main=[x for x in nav.MENU if x[0] not in ('quickselect','doubledragons')]
   self.assertEqual(len(main)+4,12,gid)  # 快三无快选/两面长龙
 def test_capture_scripts_are_viewport_pair_and_not_fullpage(self):
  for rel in ('tools/capture_local_h5_visual_e5.py','tools/capture_real_h5_visual_e5.py'):
   s=(ROOT/rel).read_text(encoding='utf-8')
   self.assertIn('430',s,rel); self.assertIn('900',s,rel)
  lib=(ROOT/'tools/h5_e5_visual_lib.py').read_text(encoding='utf-8')
  self.assertIn('full_page=False',lib)
 def test_compare_uses_g4_masks_and_regional_diff(self):
  s=(ROOT/'tools/compare_h5_visual_e5.py').read_text(encoding='utf-8')
  self.assertIn('masks_for_target',s); self.assertIn('compare_images',s); self.assertIn('regional_diff',s)
  cfg=json.loads((ROOT/'tools/visual_masks_h5_e5.json').read_text(encoding='utf-8'))
  self.assertIn('h5-e5-bet',cfg); self.assertTrue(cfg['h5-e5-bet'])
  for rows in cfg.values():
   for r in rows:
    for k in ('x','y','w','h'): self.assertIn(k,r)
 def test_real_capture_has_logout_and_no_secret_material(self):
  s=(ROOT/'tools/capture_real_h5_visual_e5.py').read_text(encoding='utf-8')
  self.assertIn('rec.logout',s); self.assertIn('login_state',s)
  self.assertNotIn('DAXIN_MEMBER_PASSWORD',s)
  self.assertNotIn('DAXIN_ENTRY_CODE',s)
if __name__=='__main__':unittest.main()
