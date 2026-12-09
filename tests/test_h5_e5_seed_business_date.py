#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E5 增强回归：业务日归集、仿真时钟冻结、真实种子转换。"""
import json,sys,unittest,tempfile,os
from pathlib import Path
ROOT=Path('/opt/workspaces/other-project')
sys.path.insert(0,str(ROOT/'shared')); sys.path.insert(0,str(ROOT/'tools'))
import sim
import seed_h5_visual_from_real as seedreal

class SeedBusinessDateTest(unittest.TestCase):
 def test_bet_date_business_boundary(self):
  # 真实证据：12-09 03:25 注单真实站归入 12-08；04:00 后归当日。
  self.assertEqual(sim._bet_date({'BetTime':'2026-12-09 03:25:59'}),'2026-12-08')
  self.assertEqual(sim._bet_date({'BetTime':'2026-12-09 03:59:59'}),'2026-12-08')
  self.assertEqual(sim._bet_date({'BetTime':'2026-12-09 04:00:00'}),'2026-12-09')
  self.assertEqual(sim._bet_date({'BetTime':'2026-12-09 10:00:00'}),'2026-12-09')
  self.assertEqual(sim._bet_date({'BetTime':'2026-12-09 23:59:59'}),'2026-12-09')
  self.assertEqual(sim._bet_date({'BetTime':''}),'')
 def test_transform_bet_rows_drops_aggregate(self):
  obj={'Data':{'DataList':[
   {'BetId':3277703,'GameId':2001,'GameName':'英国赛车','MemberId':4327489,'SerialNo':13255955964327489,
    'PeriodNo':'20261209069','BetNo':200201,'BetNoName':'冠亚和 大','Odds':2.1982,'BetMoney':2,
    'BetTime':'2026-12-09 03:25:59','SettleStatus':1,'ResultStatus':'赢','MemberProfitMoney':2.4137,
    'MemberResultMoney':2.3964,'MemberWaterMoney':0.0173,'IsCancel':0},
   {'BetId':0,'BetMoney':4,'GameId':0}]}}
  rows=seedreal.transform_bet_rows(obj)
  self.assertEqual(len(rows),1)
  self.assertEqual(rows[0]['BetId'],3277703)
  self.assertEqual(rows[0]['Account'],'huiyuan111')
  self.assertEqual(rows[0]['ResultStatus'],'赢')
 def test_draw_overrides_transform(self):
  obj={'Data':{'Details':[{'PeriodNo':20261209252,'Ball1':6,'Ball2':3,'Ball3':4,'Ball4':7,'Ball5':8,'Ball6':10,'Ball7':2,'Ball8':9,'Ball9':1,'Ball10':5}]}}
  ov=seedreal.draw_overrides_from_results(obj,2001)
  self.assertEqual(ov,{'2001:20261209252':[6,3,4,7,8,10,2,9,1,5]})
 def test_sim_now_freeze(self):
  # 未注入时返回真实时间；注入机制由 state 键控制（隔离环境不写共享 state，仅做存在性冒烟）。
  now=sim._sim_now()
  self.assertGreater(now,1700000000)

 def test_personal_info_injection_keys(self):
  # sim 支持 state 注入 per-game 快选列表与投注限制（真实 GetPersonalInfo 按游戏类型不同）。
  src=(ROOT/'shared/sim.py').read_text(encoding='utf-8')
  self.assertIn('personal_info_quickselect_list',src)
  self.assertIn('personal_info_limit_waters',src)
  seed_src=(ROOT/'tools/seed_h5_visual_from_real.py').read_text(encoding='utf-8')
  self.assertIn('personal_info_limit_waters',seed_src)
  self.assertIn('time_freeze_by_game',seed_src)

 def test_route_freeze_and_dragon_injection(self):
  src=(ROOT/'shared/sim.py').read_text(encoding='utf-8')
  # 路由级冻结：result 路由用独立冻结时刻
  self.assertIn('time_freeze_by_game_route',src)
  self.assertIn("_sim_now(gid, 'result')",src)
  # 长龙注入必须在蓝图分支也生效（H5 长龙页直接读 GetBetData.DoubleDragons）
  self.assertIn('dragon_overrides',src)
  self.assertIn('inj_dd',src)
  seed_src=(ROOT/'tools/seed_h5_visual_from_real.py').read_text(encoding='utf-8')
  self.assertIn('time_freeze_by_game_route',seed_src)
  self.assertIn('dragon_overrides',seed_src)
  self.assertIn("route in ('result', 'wildcard-bet')",seed_src)
  # 封盘判定：同属一期的过期响应可信；跨期需 ±8s 内；EnabledStatus/IsPaused 也参与判定
  self.assertIn('same_period',seed_src)
  self.assertIn('EnabledStatus',seed_src)
  self.assertIn('abs(nearest[0] - shot) <= 8.0',seed_src)
  self.assertIn('return shot + max(2.0, remain + 2.0)',seed_src)
  self.assertIn('_freeze_for',seed_src)
  self.assertIn("'%s:wildcard' % gid",seed_src)
  self.assertIn('val = ts - 6.0',seed_src)
  self.assertIn('_period_at',seed_src)
  # wildcard 冻结钩子接入采集器
  cap=(ROOT/'tools/capture_local_h5_visual_e5.py').read_text(encoding='utf-8')
  self.assertIn('before_wildcard=hook',cap)
if __name__=='__main__':unittest.main()
