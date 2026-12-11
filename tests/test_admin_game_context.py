import json
import os
from pathlib import Path
import subprocess
import sys
import time
import unittest
from urllib.error import URLError
from urllib.request import Request, urlopen

from daxin_test_isolation import free_port


class AdminGameContextTest(unittest.TestCase):
    def test_monitor_uses_game_from_iframe_unless_explicit(self):
        root = Path(__file__).resolve().parents[1]
        port = free_port()
        base = f'http://127.0.0.1:{port}'
        server = subprocess.Popen(
            [sys.executable, str(root / 'daxin-frontend/server.py')],
            env=dict(os.environ, PORT=str(port)),
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        try:
            for _ in range(50):
                try:
                    with urlopen(base + '/', timeout=0.5):
                        break
                except URLError:
                    time.sleep(0.1)
            else:
                self.fail('isolated admin server did not start')

            cases = (
                ('/g/Monitor/GetPageInit', base + '/g/App/Index?GameId=2202', 11),
                ('/Monitor/GetPageRefresh', base + '/g/App/Index?GameId=2202', 11),
                ('/g/Monitor/GetPageInit?GameId=2001', base + '/g/App/Index?GameId=2202', 4),
                ('/Monitor/GetPageInit', '', 4),
            )
            for path, referer, expected_tabs in cases:
                with self.subTest(path=path, referer=referer):
                    req = Request(base + path, headers={'Referer': referer} if referer else {})
                    with urlopen(req, timeout=3) as response:
                        main = json.load(response)['Data']['MainData']
                    self.assertTrue(main['OddsData'])
                    self.assertEqual(len(main['SumMoney']), expected_tabs)
        finally:
            server.terminate()
            server.wait(timeout=5)


if __name__ == '__main__':
    unittest.main()
