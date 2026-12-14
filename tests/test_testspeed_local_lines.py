import hashlib,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
REAL='aa36eafda7d872199e27284783ad18a2408ba12adb4cbcfdeeae827a05bf197f'
class TestSpeedScriptAlignmentTest(unittest.TestCase):
 def test_member_agent_show_capture_line_domains(self):
  for folder in ['daxin-member','daxin-agent']:
   t=(ROOT/folder/'webroot/_pages/testspeed.html').read_text(encoding='utf-8')
   assert 'f2.hy9635599andapple.com' in t
   assert 'b2.zjs7769535andapple.com' in t
   assert 'location.host' not in t
 def test_speed_script_is_exact_real_capture_not_local_rewrite(self):
  for folder in ['daxin-agent','daxin-frontend']:
   p=ROOT/folder/'webroot/e/Scripts/TestSpeedAI.js'
   data=p.read_bytes()
   assert hashlib.sha256(data).hexdigest()==REAL, folder
   text=data.decode('utf-8')
   assert 'var local_item =' not in text
   assert 'local_item + "/NetTest2/Test"' not in text
   assert '"/NetTest2/Test"' in text
  # 会员端明确关闭外部参考站点测速，只保留真实测速主体；差异必须是可解释的本地化配置。
  member=(ROOT/'daxin-member/webroot/e/Scripts/TestSpeedAI.js').read_text(encoding='utf-8')
  assert 'this.refer = [];' in member
  assert 'this.storage.length - this.refer.length' in member
  assert 'var local_item =' not in member
  assert '"/NetTest2/Test"' in member
if __name__=='__main__':unittest.main()
