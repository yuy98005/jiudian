import tempfile
import os,subprocess,sys,time,unittest,urllib.request
from pathlib import Path
import daxin_test_isolation  # noqa: F401
import session_cookie_helper
ROOT=Path(__file__).resolve().parents[1]
CASES=[('daxin-member',daxin_test_isolation.free_port()),('daxin-agent',daxin_test_isolation.free_port()),('daxin-frontend',daxin_test_isolation.free_port())]
GAMES=[2001,2102,2202,2300]
class RulesThreeEndsTest(unittest.TestCase):
 def test_rule_routes_use_game_context(self):
  cookies = {'daxin-member': session_cookie_helper.session_cookie('member'),
             'daxin-agent': session_cookie_helper.session_cookie('agent'), 'daxin-frontend': ''}
  logs = tempfile.TemporaryDirectory(prefix='three-end-rules-')
  self.addCleanup(logs.cleanup)
  for folder,port in CASES:
   log = open(Path(logs.name) / (folder + '.log'), 'wb')
   self.addCleanup(log.close)
   proc=subprocess.Popen([sys.executable,'server.py'],cwd=str(ROOT/folder),env=dict(os.environ,PORT=str(port)),stdout=log,stderr=subprocess.STDOUT)
   try:
    base='http://127.0.0.1:%d'%port
    for _ in range(35):
     try: urllib.request.urlopen(base+'/App/Index',timeout=.25).read(1); break
     except Exception: time.sleep(.1)
    routes=['/App/GetRules','/App/Rule'] if folder=='daxin-member' else ['/App/Rule']
    for gid in GAMES:
     for route in routes:
      req=urllib.request.Request(base+route,headers={'Referer':base+'/g/App/Index?GameId=%d'%gid,'Cookie':cookies[folder]})
      data=urllib.request.urlopen(req,timeout=3).read()
      local=(ROOT/folder/('webroot/_pages/rules/game%d.html'%gid)).read_bytes()
      self.assertEqual(data,local,(folder,route,gid))
      self.assertNotIn('演示用 mock',data.decode('utf-8','ignore'))
   finally:
    proc.terminate(); proc.wait(timeout=5); log.close()
if __name__=='__main__': unittest.main()
