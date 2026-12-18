"""Check the dedicated dev report allowlist and its URI rewrite."""
import re
import unittest
from pathlib import Path


class DevAgentReportRoutes(unittest.TestCase):
    def test_report_routes(self):
        snippet = Path(__file__).resolve().parents[1] / 'deploy/dev/agent-report-nginx.inc'
        config = snippet.read_text(encoding='utf-8')
        location = re.search(r'location ~ "([^"]+)"', config).group(1)
        rewrite = re.search(r'rewrite "([^"]+)" \$1 break;', config).group(1)
        self.assertIn('proxy_pass http://daxin_dev_go;', config)
        for prefix in ('', '/(S(fx))'):
            for suffix in ('', '/'):
                for action in ('GetReportSummary', 'GetLedgerSummary',
                               'GetReportMemberSummary', 'GetReportBetDetail'):
                    target = '/Report/' + action
                    uri = prefix + target + suffix
                    with self.subTest(uri=uri):
                        self.assertRegex(uri, location)
                        self.assertEqual(re.sub(rewrite, r'\1', uri), target)
                for path in ('/ProfitReport/GetLedgerSummary', '/Monitor/GetBetList',
                             '/Report/Index', '/FollowBet/GetFollowBetList'):
                    self.assertNotRegex(prefix + path + suffix, location)


if __name__ == "__main__":
    unittest.main()
