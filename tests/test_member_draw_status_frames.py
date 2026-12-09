import os,subprocess,sys,time,unittest,urllib.request,re
from pathlib import Path
import daxin_test_isolation  # noqa: F401
import session_cookie_helper
SESSION=session_cookie_helper.session_cookie('member')
ROOT=Path('/opt/workspaces/other-project'); WEB=ROOT/'daxin-member/webroot'
GAMES=[2001,2002,2003,2102,2103,2202,2203,2300,2301]
PORT=daxin_test_isolation.free_port()
class MemberDrawStatusFramesTest(unittest.TestCase):
 def test_nine_status_frames_have_real_type_templates(self):
  for gid in GAMES:
   fp=WEB/('_pages/status/game%d.html'%gid); self.assertTrue(fp.exists(),str(fp))
   t=fp.read_text(encoding='utf-8')
   self.assertIn('GameId: %d'%gid,t); self.assertIn('id="tpl_list"',t)
   typ=1 if gid in (2001,2002,2003) else 2 if gid in (2102,2103) else 3 if gid in (2202,2203) else 4
   cls={1:'ball-pk10',2:'ball-ssc',3:'ball-klsf',4:'ball-k3'}[typ]
   self.assertIn(cls,t)
   self.assertNotIn('epqv3mn43',t); self.assertIn('/g/Scripts/app.js',t)
  t2=(WEB/'_pages/status/game2102.html').read_text(encoding='utf-8')
  self.assertIn('{{"前"+Data.FrontThree[0]}}',t2)
  t3=(WEB/'_pages/status/game2202.html').read_text(encoding='utf-8')
  self.assertIn('TailBigSmall.substr(-2)',t3)
 def test_server_dispatches_status_frame_by_game(self):
  log=open('/opt/ops/tmp/test-member-status-server.log','wb')
  proc=subprocess.Popen([sys.executable,'server.py'],cwd=str(ROOT/'daxin-member'),env=dict(os.environ,PORT=str(PORT)),stdout=log,stderr=subprocess.STDOUT)
  try:
   base='http://127.0.0.1:%d'%PORT
   for _ in range(40):
    try: urllib.request.urlopen(base+'/App/Index',timeout=.3).read(1); break
    except Exception: time.sleep(.1)
   for gid in GAMES:
    req=urllib.request.Request(base+'/App/GetLatestDrawResult',headers={'Referer':base+'/g/App/Index?GameId=%d'%gid,'Cookie':SESSION})
    data=urllib.request.urlopen(req,timeout=3).read().decode()
    self.assertIn('GameId: %d'%gid,data)
    self.assertEqual(data,(WEB/('_pages/status/game%d.html'%gid)).read_text(encoding='utf-8'))
  finally:
   proc.terminate(); proc.wait(timeout=5); log.close()
if __name__=='__main__': unittest.main()
