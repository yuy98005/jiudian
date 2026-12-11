#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""D8：会员 PC result/info/rule 九游戏逐游戏分发。"""
import hashlib,os,sys,time,unittest
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0,os.path.join(ROOT,'shared'))
import daxin_test_isolation  # noqa: F401
import sim  # noqa: E402
GAMES=[2001,2002,2003,2102,2103,2202,2203,2300,2301]
class MemberCommonModulesD8Test(daxin_test_isolation.IsolatedSimTestCase):
    def test_draw_results_nine_games_match_shared_draw_engine(self):
        today=time.strftime('%Y-%m-%d')
        for gid in GAMES:
            with self.subTest(game=gid):
                obj=sim.api_draw_results({'Date':[today]},gid)
                self.assertEqual(obj['Status'],1)
                rows=obj['Data']['Details']
                if not rows:
                    # 凌晨未到营业日首期（RESULT_OPENING_INDEX）时当日结果本就为空，改验前一营业日。
                    yday=time.strftime('%Y-%m-%d',time.localtime(time.time()-86400))
                    obj=sim.api_draw_results({'Date':[yday]},gid); rows=obj['Data']['Details']
                self.assertGreater(len(rows),0)
                row=rows[0]; draw=sim.draw_info(str(row['PeriodNo']),gid); nums=draw['numbers']
                cfg=sim.game_config(gid); gt=int(cfg['GameType'])
                self.assertEqual([row['Ball%d'%i] for i in range(1,len(nums)+1)],nums)
                expected_sum=sum(nums) if gt!=1 else nums[0]+nums[1]
                if gt==4 and len(nums)>=3 and nums[0]==nums[1]==nums[2]:
                    expected_sum=0
                self.assertEqual(row['SumValue'],expected_sum)
                if gt==1:
                    self.assertIn('Code1DragonTiger',row); self.assertEqual(len(nums),10)
                elif gt==2:
                    for k in ('DragonTiger','FrontThree','MiddleThree','BackThree','SeBo','SiJi','WuXing'): self.assertIn(k,row)
                    self.assertEqual(len(nums),5)
                elif gt==3:
                    for k in ('TailBigSmall','Code1DragonTiger'): self.assertIn(k,row)
                    self.assertEqual(len(nums),8)
                else:
                    self.assertEqual(len(nums),3); self.assertIn('BigSmall',row)
    def test_personal_info_nine_games_type_and_security_projection(self):
        st=sim._state(); st['binding_ips']=['1.1.1.1']; sim._save_json(sim.STATE_FILE,st)
        try:
            for gid in GAMES:
                with self.subTest(game=gid):
                    data=sim.api_personal_info(gid)['Data']
                    self.assertEqual(int(data['GameType']),int(sim.game_config(gid)['GameType']))
                    self.assertEqual(data['BindIp'],['1.1.1.1'])
                    self.assertIn('Balance',data); self.assertIn('MemberQuickSelectList',data)
        finally:
            st=sim._state(); st['binding_ips']=[]; sim._save_json(sim.STATE_FILE,st)
    def test_rule_files_nine_games_distinct(self):
        hashes=[]
        for gid in GAMES:
            fp=os.path.join(ROOT,'daxin-member','webroot','_pages','rules','game%d.html'%gid)
            with open(fp,'rb') as f: data=f.read()
            self.assertGreater(len(data),1000)
            hashes.append(hashlib.sha256(data).hexdigest())
        self.assertEqual(len(set(hashes)),9)
if __name__=='__main__': unittest.main(verbosity=2)
