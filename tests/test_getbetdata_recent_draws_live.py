#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GetBetData 蓝图分支的 RecentDraws/MoreRecentDraws 必须随实时期号滚动，不能停在取证日快照。"""
import os,sys,unittest
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..','shared'))
import daxin_test_isolation  # noqa: F401
import sim

class GetBetDataRecentDrawsLiveTest(unittest.TestCase):
    def test_recent_draws_follow_live_period_and_keep_blueprint_schema(self):
        for gid in (2001,2002,2003,2102,2103,2202,2203,2300,2301):
            d=sim.handle('/Bet/GetBetData',{'MarketTypeIds':['']},{},'',game_id=gid,end='member')['Data']
            bp=sim.game_blueprint(gid,'GetBetData')['Data']
            for key in ('RecentDraws','MoreRecentDraws'):
                rows=d.get(key) or []
                if not bp.get(key): continue
                self.assertEqual(len(rows),len(bp[key]),(gid,key))
                self.assertEqual(list(rows[0].keys()),list(bp[key][0].keys()),(gid,key))
                self.assertEqual(rows[0]['PeriodNo'],d['PrevPeriodNo'],(gid,key))
                nums=[rows[0]['Ball%d'%(i+1)] for i in range(len(d['PrevDrawNumbers']))]
                self.assertEqual(nums,list(d['PrevDrawNumbers']),(gid,key))
                pnos=[r['PeriodNo'] for r in rows]
                self.assertEqual(pnos,sorted(pnos,reverse=True),(gid,key))
if __name__=='__main__': unittest.main()
