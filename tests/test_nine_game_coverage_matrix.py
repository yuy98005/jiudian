import json,subprocess,sys,unittest
from pathlib import Path
ROOT=Path('/opt/workspaces/other-project')
class NineGameCoverageMatrixTest(unittest.TestCase):
 def test_matrix_covers_nine_games_and_counts_betno_backlog(self):
  subprocess.run([sys.executable,'tools/build_nine_game_coverage_matrix.py'],cwd=ROOT,check=True,stdout=subprocess.PIPE)
  x=json.loads((ROOT/'docs/daxin-map/nine-game-coverage-matrix.json').read_text())
  self.assertEqual([r['game_id'] for r in x['games']],[2001,2002,2003,2102,2103,2202,2203,2300,2301])
  self.assertEqual(x['totals']['games'],9)
  self.assertEqual(x['totals']['odds_rows'],1441)
  self.assertEqual(x['totals']['backend_standard_supported'],1441)
  self.assertEqual(x['totals']['backend_pending_or_rejected'],0)
  for row in x['games']:
   self.assertTrue(row['official_draw_verified'])
   self.assertTrue(row['nginx_game_domain_configured'])
   self.assertTrue(row['h5_subdomain_init_verified'])
   self.assertGreater(row['member_pc_mapped_items'],0)
   self.assertGreater(row['member_h5_mapped_items'],0)
  # 明确记录：目前只有2103做过 nginx 表单桥接实测，其他8个不能冒充已验收。
  self.assertEqual([r['game_id'] for r in x['games'] if r['nginx_browser_verified']],[2103])
if __name__=='__main__': unittest.main()
