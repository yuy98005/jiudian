import json,os,subprocess,sys,unittest
from pathlib import Path
ROOT=Path('/opt/workspaces/other-project')
class AgentFunctionMatrixTest(unittest.TestCase):
 def test_matrix_covers_shell_nine_games_and_write_endpoints(self):
  subprocess.run([sys.executable,'tools/build_agent_function_matrix.py'],cwd=ROOT,check=True,stdout=subprocess.PIPE)
  x=json.loads((ROOT/'docs/daxin-map/agent-function-matrix.json').read_text())
  s=x['summary']; self.assertEqual(s['page_rows'],343); self.assertEqual(s['shell_pages'],60); self.assertEqual(s['game_pages'],283)
  self.assertEqual(set(s['by_game']),{'2001','2002','2003','2102','2103','2202','2203','2300','2301'})
  self.assertEqual(s['write_endpoints'],72); self.assertEqual(s['write_local_verified'],19); self.assertEqual(s['write_real_and_local_verified'],12); self.assertEqual(s['write_permission_boundary'],16); self.assertEqual(s['write_unverified'],25)
  ids=[r['id'] for r in x['pages']]; self.assertEqual(len(ids),len(set(ids)))
  for r in x['pages']:
   if r['scope']=='game': self.assertIn(r['game_type'],[1,2,3,4])
  notice=next(r for r in x['pages'] if r['id']=='agent-shell-notice.notice')
  self.assertEqual(notice['browser_state'],'passed')
  self.assertEqual(notice['write_verification'],'local_write_flow_verified')
  self.assertEqual(notice['visual'],'page_shot')
  # 公告管理已有本地闭环/视觉证据，但真实站只有权限拒绝；closed 不能掩盖 schema 缺口。
  self.assertEqual(notice['schema_class'],'real_business_error_only')
  self.assertEqual(notice['primary'],'schema_no_real_success')
  self.assertIn('schema_no_real_success',notice['flags'])
if __name__=='__main__': unittest.main()
