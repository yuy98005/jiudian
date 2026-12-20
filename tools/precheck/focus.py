import sys
sys.path.insert(0, "/")
import guard
guard.require_guard()
import os,sys,shutil,tempfile,unittest
from pathlib import Path
src=Path.cwd()
with tempfile.TemporaryDirectory(dir='/dev/shm') as tmp:
 root=Path(tmp)
 for name in ('tests','shared'):
  shutil.copytree(src/name,root/name,ignore=shutil.ignore_patterns('__pycache__','local_session_secret','*.pem','state.json','bets.json'))
 for name in ('docs','daxin-agent','daxin-frontend','daxin-member'):
  (root/name).symlink_to(src/name)
 os.environ.update(DAXIN_STATE_FILE=tmp+'/state.json',DAXIN_BETS_FILE=tmp+'/bets.json',DAXIN_STATE_ISOLATED='1',DAXIN_GO_CONTROL_SYNC='0',DAXIN_GO_ODDS_SYNC='0')
 (root/'state.json').write_text('{}')
 (root/'bets.json').write_text('[]')
 sys.path[:0]=[str(root/n) for n in ('tests','tools','shared')]
 sys.path.insert(0,str(src/'tools'))
 import sim_ephemeral_fixture as fx
 fx.ISOLATED_ROOT=root
 suite=unittest.defaultTestLoader.loadTestsFromNames(sys.argv[1:])
 result=unittest.TextTestRunner(verbosity=2).run(suite)
 sys.exit(not result.wasSuccessful())
