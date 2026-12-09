import re,unittest
from pathlib import Path
ROOT=Path('/opt/workspaces/other-project')
class TestSpeedLocalLinesTest(unittest.TestCase):
 def test_member_agent_show_real_lines(self):
  for folder in ['daxin-member','daxin-agent']:
   t=(ROOT/folder/'webroot/_pages/testspeed.html').read_text(encoding='utf-8')
   self.assertIn('f2.hy9635599andapple.com',t)
   self.assertIn('b2.zjs7769535andapple.com',t)
   body=re.search(r'var urls = \{(.*?)\n\};',t,re.S).group(1)
   self.assertNotIn('location.host',body)
 def test_js_displays_real_but_routes_local(self):
  for folder in ['daxin-member','daxin-agent','daxin-frontend']:
   t=(ROOT/folder/'webroot/e/Scripts/TestSpeedAI.js').read_text(encoding='utf-8-sig')
   self.assertIn('var local_item =',t)
   self.assertIn('local_item + "/NetTest2/Test"',t)
   self.assertIn("local_item + (_this.is_mobile",t)
   self.assertIn("replace(\"{{url}}\", _this.protocol + '//' + item)",t)
if __name__=='__main__':unittest.main()
