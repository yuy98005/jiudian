#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""会员 PC 游戏 iframe 资源必须是真实 PC 网络字节；H5 资源不得串入 PC。

背景：E5 H5 视觉工作曾把 /Areas/H5 default.css（4246/2340/2562B）写进 PC game-assets，
并给 PC 游戏页注入 vant.min.css，导致时时彩/快乐彩/快三 PC 投注页样式全失。
"""
import glob,hashlib,os,unittest
ROOT=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'daxin-member', 'webroot')
REAL={1:'46d157edbe98',2:'60cde0a38a49',3:'8266753d0046',4:'a9f82112cf26'}
class MemberPcGameAssetsRealTest(unittest.TestCase):
    def test_pc_default_css_matches_real_network_bytes(self):
        for t,h in REAL.items():
            d=open('%s/game-assets/type%d/Styles/default.css'%(ROOT,t),'rb').read()
            self.assertEqual(hashlib.sha256(d).hexdigest()[:12],h,'type%d'%t)
    def test_pc_game_pages_do_not_load_h5_vant(self):
        for f in ['%s/_pages/game_index.html'%ROOT]+glob.glob('%s/_pages/games/game*_index.html'%ROOT):
            self.assertNotIn('vant.min.css',open(f,encoding='utf-8').read(),f)
if __name__=='__main__': unittest.main()
