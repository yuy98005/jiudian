import tempfile
import hashlib,json,os,subprocess,sys,time,unittest,urllib.request
from pathlib import Path
import daxin_test_isolation  # noqa: F401
import session_cookie_helper
ROOT=Path(__file__).resolve().parents[1]; WEB=ROOT/'daxin-member'/'webroot'
GAMES=[2001,2002,2003,2102,2103,2202,2203,2300,2301]
PORT=daxin_test_isolation.free_port()
class MemberGameRulesTest(unittest.TestCase):
 def test_nine_real_rule_files_installed_and_distinct(self):
  rows=[]
  for gid in GAMES:
   fp=WEB/('_pages/rules/game%d.html'%gid)
   self.assertTrue(fp.exists(),str(fp))
   data=fp.read_bytes(); self.assertGreater(len(data),1000)
   rows.append((gid,len(data),hashlib.sha256(data).hexdigest()))
  self.assertEqual(len({x[2] for x in rows}),9,'9 个游戏规则应互不相同')
 def test_server_dispatches_rules_by_referer_game_id(self):
  session = session_cookie_helper.session_cookie('member')
  logs = tempfile.TemporaryDirectory(prefix='member-rules-')
  self.addCleanup(logs.cleanup)
  log = open(Path(logs.name) / 'server.log', 'wb')
  self.addCleanup(log.close)
  proc=subprocess.Popen([sys.executable,'server.py'],cwd=str(ROOT/'daxin-member'),env=dict(os.environ,PORT=str(PORT)),stdout=log,stderr=subprocess.STDOUT)
  try:
   base='http://127.0.0.1:%d'%PORT
   for _ in range(40):
    try: urllib.request.urlopen(base+'/App/Index',timeout=.3).read(1); break
    except Exception: time.sleep(.1)
   got={}
   for gid in GAMES:
    req=urllib.request.Request(base+'/App/GetRules',headers={'Referer':base+'/g/App/Index?GameId=%d'%gid,'Cookie':session})
    data=urllib.request.urlopen(req,timeout=3).read()
    local=(WEB/('_pages/rules/game%d.html'%gid)).read_bytes()
    self.assertEqual(data,local,'game %s rule mismatch'%gid)
    got[gid]=hashlib.sha256(data).hexdigest()
   self.assertEqual(len(set(got.values())),9)
  finally:
   proc.terminate(); proc.wait(timeout=5); log.close()
if __name__=='__main__': unittest.main()
