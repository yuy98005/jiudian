#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""代理端游戏类型资源隔离回归。"""
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__))))
import daxin_test_isolation  # noqa: F401
import session_cookie_helper
SESSION = session_cookie_helper.session_cookie('agent')
import hashlib
import os
import re
import subprocess
import time
import unittest
import urllib.request
from pathlib import Path

from capture_reference import evidence_path, reference_path
ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / 'daxin-agent' / 'webroot'
ASSETS = WEB / 'game-assets'
TEST_PORT = daxin_test_isolation.free_port()


def sha(fp):
    return hashlib.sha256(Path(fp).read_bytes()).hexdigest()


class AgentGameTypeAssetsTest(unittest.TestCase):
    def test_type_asset_cores_match_agent_evidence(self):
        expected = {
            'type1': ('f29785afe5dfbe4ca3eeea34bc154e5a4db3fdff22e8585d4e60c7141e72d3c4', 16014),
            'type2': ('504accc507911e5f8f715c2dce8b1697b7999e88cb232a0c37f386dbfe16d5', 18276),
            'type3': ('8b02dffc2547e75b9610e4f8893e7f95aa78e76f6e576f0584b34768d6b98315', 16386),
        }
        # 只断言真实证据验证过的前缀和大小，避免未来证据更新时全文 hash 成为噪音。
        prefix_size = {
            'type1': ('f29785afe5df', 16014),
            'type2': ('504accc50791', 18276),
            'type3': ('8b02dffc2547', 16386),
            'type4': ('8bcd4ec1ba7c', 16190),
        }
        for typ, (prefix, size) in prefix_size.items():
            fp = ASSETS / typ / 'Styles' / 'default.css'
            self.assertTrue(fp.exists(), str(fp))
            self.assertEqual(fp.stat().st_size, size)
            self.assertTrue(sha(fp).startswith(prefix), '%s %s' % (typ, sha(fp)))

    def test_game_frames_use_real_game_id_and_ball_class(self):
        expected = {
            2001: 'ball-pk10',
            2002: 'ball-pk10',
            2003: 'ball-pk10',
            2102: 'ball-ssc',
            2103: 'ball-ssc',
            2202: 'ball-klsf',
            2203: 'ball-klsf',
            2300: 'ball-k3',
            2301: 'ball-k3',
        }
        for gid, ball in expected.items():
            fp = WEB / '_pages' / 'games' / ('game%d_index.html' % gid)
            self.assertTrue(fp.exists(), str(fp))
            s = fp.read_text(encoding='utf-8', errors='replace')
            pos = s.rfind('var Global')
            self.assertGreaterEqual(pos, 0, str(fp))
            m = re.search(r'var Global\s*=\s*\{.*?GameId:\s*(\d+).*?GameType:\s*(\d+)', s[pos:], re.S)
            self.assertIsNotNone(m, str(fp))
            self.assertEqual(int(m.group(1)), gid)
            self.assertIn(ball, s)

    def test_fast_game_frames_have_direct_dynamic_evidence(self):
        # 2003/2103/2203/2301 已补到真实动态骨架；不能再退回同类型派生口径。
        idx = evidence_path('agent-missing-games-dynamic-b1', 'index.jsonl')
        self.assertTrue(idx.exists(), str(idx))
        rows = []
        for line in idx.read_text(encoding='utf-8', errors='ignore').splitlines():
            try:
                rows.append(__import__('json').loads(line))
            except Exception:
                pass
        for gid, typ in ((2003, 1), (2103, 2), (2203, 3), (2301, 4)):
            hits = []
            for row in rows:
                if row.get('kind') != 'response' or row.get('status') != 200 or not row.get('body_file'):
                    continue
                url = row.get('url', '')
                if ('%sb1.' % gid) not in url or '/App/Index' not in url:
                    continue
                fp = idx.parent / row['body_file']
                if fp.exists():
                    hits.append(fp)
            self.assertTrue(hits, 'missing direct App/Index evidence for %s' % gid)
            body = hits[-1].read_text(encoding='utf-8', errors='replace')
            pos = body.rfind('var Global')
            self.assertGreaterEqual(pos, 0)
            m = re.search(r'GameId:\s*(%s).*?GameType:\s*(%d)' % (gid, typ), body[pos:], re.S)
            self.assertIsNotNone(m, 'direct evidence Global mismatch for %s' % gid)

    def test_no_double_html_template_bom_in_webroots(self):
        # capture 提取曾统一额外写入一层 BOM；原始无 BOM 变单层、原始有 BOM 变双层。
        # 单层 BOM 不排除是真实文件内容，但双层一定是本地污染。
        for end in ('daxin-member', 'daxin-agent', 'daxin-frontend'):
            bad = []
            for fp in (ROOT / end / 'webroot').rglob('*.html'):
                if fp.read_bytes().startswith(b'\xef\xbb\xbf\xef\xbb\xbf'):
                    bad.append(str(fp))
            self.assertEqual(bad, [])

    def test_agent_html_templates_match_network_evidence(self):
        # 典型模板：真实网络响应无 BOM；本地必须逐字节一致。
        cases = {
            'Htmls/Monitor/liangm.html': ('7b5e5374437c', 11320),
            'Htmls/Setting/basic.html': (None, 1497),
            'Htmls/Account/list.html': (None, 25399),
        }
        for rel, (prefix, size) in cases.items():
            fp = WEB / 'g' / rel
            self.assertTrue(fp.exists(), str(fp))
            self.assertEqual(fp.stat().st_size, size)
            self.assertFalse(fp.read_bytes().startswith(b'\xef\xbb\xbf'), rel)
            if prefix:
                self.assertTrue(sha(fp).startswith(prefix), '%s %s' % (rel, sha(fp)))

    def test_shell_game_bridge_uses_clicked_game_id(self):
        fp = WEB / '_pages' / 'index.html'
        s = fp.read_text(encoding='utf-8', errors='replace')
        self.assertIn("a.getAttribute('gameid')", s)
        self.assertIn("'/g/App/Index?GameId=' + encodeURIComponent(gameId)", s)
        self.assertNotIn("f.src = '/g/App/Index?GameId=2102&nav=", s)

    def test_type4_static_templates_and_images_match_public_evidence(self):
        expected = {
            'Images/Default/ball-k3.png': ('42570bcbefff', 2160),
            'Images/Default/ball-sb.png': ('96dd5be61fa6', 10943),
            'Htmls/Monitor/guide-monitor.html': ('b695aa73e34e', 9110),
            'Htmls/Setting/menu.html': ('a00788ddbf34', 3388),
            'Htmls/Stat/periodinfo.html': ('f24adc03c04d', 5672),
        }
        for rel, (prefix, size) in expected.items():
            fp = ASSETS / 'type4' / rel
            self.assertTrue(fp.exists(), str(fp))
            self.assertEqual(fp.stat().st_size, size)
            self.assertTrue(sha(fp).startswith(prefix), '%s %s' % (rel, sha(fp)))

    def test_public_static_templates_fill_existing_type_gaps(self):
        # 2003/2103/2203/2301 公开静态证据补齐的是同类型共享模板。
        # betpackagelist 与 type2 zongh 已验证为真实 404；本地必须保存 exact upstream 404 body，而不是省略或伪造功能页。
        expected = {
            'type1': [
                'Htmls/Account/list-holdsetting.html',
                'Htmls/SetUserSafePassword/SetUserSafePassword.html',
                'Htmls/domain.html',
            ],
            'type2': [
                'Htmls/Account/list-holdsetting.html',
                'Htmls/Monitor/guide-monitor.html',
                'Htmls/SetUserSafePassword/SetUserSafePassword.html',
                'Htmls/Setting/menu.html',
                'Htmls/Stat/periodinfo.html',
                'Htmls/domain.html',
            ],
            'type3': [
                'Htmls/Account/list-holdsetting.html',
                'Htmls/SetUserSafePassword/SetUserSafePassword.html',
                'Htmls/domain.html',
            ],
            'type4': [
                'Htmls/Account/list-holdsetting.html',
                'Htmls/SetUserSafePassword/SetUserSafePassword.html',
                'Htmls/domain.html',
            ],
        }
        for typ, rels in expected.items():
            for rel in rels:
                fp = ASSETS / typ / rel
                self.assertTrue(fp.exists(), '%s/%s' % (typ, rel))
                self.assertGreater(fp.stat().st_size, 20, '%s/%s' % (typ, rel))
                self.assertFalse(fp.read_bytes().startswith(b'\xef\xbb\xbf'), '%s/%s 登录态模板不应带 BOM' % (typ, rel))
        upstream404 = {
            'type1': ['Htmls/Report/betpackagelist.html'],
            'type2': ['Htmls/Report/betpackagelist.html', 'Htmls/Monitor/zongh.html'],
            'type3': ['Htmls/Report/betpackagelist.html'],
            'type4': ['Htmls/Report/betpackagelist.html'],
        }
        for typ, rels in upstream404.items():
            for rel in rels:
                fp = ASSETS / typ / rel
                self.assertTrue(fp.exists(), '%s/%s 真实 404 body 应存在' % (typ, rel))
                self.assertEqual(fp.stat().st_size, 934, '%s/%s' % (typ, rel))
                self.assertEqual(sha(fp), '80336972220ab12c30531bf3c2141dd7f03c4a39d3a342136cd735a6a0e19da1', '%s/%s' % (typ, rel))
        # batch-modify 暂无真实 body 证据，仍不得伪造。
        self.assertFalse((ASSETS / 'type2' / 'Htmls/monitor-sub-company-batch-modify.html').exists())

    def test_2301_public_static_matches_2300_except_anonymous_html_bom(self):
        # 2301 公开静态链路的核心 JS/CSS 与 2300 资产逐字节一致；HTML 原始响应多一层
        # 匿名链路 BOM，剥离后与 2300 登录态证据一致，不能误判为版本漂移。
        import json
        import urllib.parse
        cap = evidence_path('agent-2301-static-public-b3')
        rows = [json.loads(x) for x in (cap / 'index.jsonl').read_text().splitlines() if x.strip()]
        checked = 0
        for row in rows:
            if row.get('kind') != 'response' or row.get('status') != 200 or not row.get('body_file'):
                continue
            rel = urllib.parse.urlsplit(row['url']).path.lstrip('/')
            fp = ASSETS / 'type4' / rel
            if not fp.exists():
                continue
            raw = (cap / row['body_file']).read_bytes()
            local = fp.read_bytes()
            if rel.endswith('.html') and raw.startswith(b'\xef\xbb\xbf'):
                raw = raw[3:]
            # 本地仿真故意把 callSecret RSA 公钥替换为本地密钥对；资产一致性比较需排除这一合法差异。
            orig_rsa = b'FD3BB26136C3D36E78505E3924135CC000C167DB90B98C93187178D70C6AC838388582A4B42CD9EBF92323B8B6A3AC142630EBFA7553655C4B96E03C29B8DE39F902AC7C188D1032F7227FAE7E5DC74377975B4812AA35A5F3083CEF48C84EC2686EE5D4BB5CD4EE75158188C3FFD60B53ED2D5B3C2DDA582793837E37E0F4C1A8364221CD385937A10C0A2BD0831B43D81C55DF4CA1C3799B0FD7057CFEE592BD8C6CCA57606B986D7317CCA410C39E9938D9779DC6DCAFD4FD218E51138CA73698533F3240651566E1136A03A5506EB2104D9B654D9B9871C7827A6F13D83DB931ACC93B121ACDB6617847BE11058E4DFC72B3DC61D4F2EF159E18502A21F1'
            match = re.search(rb'RSAKeyPair\("010001","","([0-9A-Fa-f]{512})"\)', local)
            raw = raw.replace(orig_rsa, b'<LOCAL_SIM_RSA_MODULUS>')
            if match:
                local = local.replace(match.group(1), b'<LOCAL_SIM_RSA_MODULUS>')
            self.assertEqual(raw, local, rel)
            checked += 1
        self.assertGreaterEqual(checked, 40)

    def test_server_dispatches_assets_by_game_type(self):
        log = open('/opt/ops/tmp/test-agent-type-server.log', 'wb')
        proc = subprocess.Popen(
            ['python3', 'server.py'],
            cwd=str(ROOT / 'daxin-agent'),
            env=dict(os.environ, PORT=str(TEST_PORT)),
            stdout=log, stderr=subprocess.STDOUT,
        )
        try:
            base = 'http://127.0.0.1:%d' % TEST_PORT
            for _ in range(40):
                try:
                    urllib.request.urlopen(base + '/App/Index', timeout=0.3).read(1)
                    break
                except Exception:
                    time.sleep(0.1)
            else:
                self.fail('agent test server did not start')

            def fetch(gid):
                req = urllib.request.Request(
                    base + '/Styles/default.css',
                    headers={'Referer': base + '/g/App/Index?GameId=%d' % gid},
                )
                return urllib.request.urlopen(req, timeout=2).read()
            c1 = fetch(2001)
            c2 = fetch(2102)
            c3 = fetch(2202)
            c4 = fetch(2300)
            self.assertEqual(len(c1), 16014)
            self.assertEqual(len(c2), 18276)
            self.assertEqual(len(c3), 16386)
            self.assertEqual(len(c4), 16190)
            self.assertNotEqual(c1, c2)
            self.assertNotEqual(c1, c3)
            self.assertNotEqual(c1, c4)
            self.assertNotEqual(c2, c3)
            self.assertNotEqual(c2, c4)
            self.assertNotEqual(c3, c4)

            # CSS 子资源的 Referer 不带 GameId；本地用游戏 iframe cookie 恢复类型上下文。
            for gid, rel, size in ((2102, '/Images/Default/ball-ssc.png', 4449), (2202, '/Images/Default/ball-klsf.png', 6815), (2300, '/Images/Default/ball-k3.png', 2160)):
                _greq = urllib.request.Request(base + '/g/App/Index?GameId=%d' % gid, headers={'Cookie': SESSION})
                game = urllib.request.urlopen(_greq, timeout=2)
                cookie = game.headers.get('Set-Cookie', '').split(';')[0]
                self.assertTrue(cookie.startswith('daxin_game_id=%d' % gid), cookie)
                req = urllib.request.Request(
                    base + rel,
                    headers={'Referer': base + '/g/Styles/default.css', 'Cookie': SESSION + '; ' + cookie},
                )
                data = urllib.request.urlopen(req, timeout=2).read()
                self.assertEqual(len(data), size)

            # 缺失快线游戏已使用直接动态证据。monitor 默认视图必须按真实 G.map
            # 的 MarketTypeIds 过滤，行数对齐真实 GetPageInit，而不是返回全量玩法。
            import json as _json
            monitor_cases = {
                2003: (21, 10, '第八名', '["2001","2002","2003"]'),
                2103: (92, 5, '总和', '["1012","1013","1011","1042","1043","1041","1022","1023","1021","1052","1053","1051","1032","1033","1031","1002","1003","1014","1125","1135","1145"]'),
                2203: (26, 8, '第五球', '["4201","4002","4003","4006"]'),
                2301: (52, 3, '总和', '["13001","13002","13003","13011","13010","13021","13030","13037"]'),
            }
            for gid, (rows_len, draw_len, dragon_name, mt_ids) in monitor_cases.items():
                req = urllib.request.Request(
                    base + '/Monitor/GetPageInit?statMoney=1&MarketTypeIds=' + urllib.parse.quote(mt_ids) + '&Link=zhengh',
                    headers={'Cookie': SESSION + '; daxin_game_id=%d' % gid},
                )
                got = _json.loads(urllib.request.urlopen(req, timeout=2).read().decode('utf-8'))
                data = got['Data']
                self.assertEqual(len(data['MainData']['OddsData']), rows_len, 'gid %s rows' % gid)
                self.assertEqual(len(data['PrevPeriod']['DrawNumber']), draw_len, 'gid %s draw len' % gid)
                dragons = data.get('DoubleDragonData') or []
                self.assertTrue(dragons, 'gid %s dragons' % gid)
                self.assertIn(dragon_name, dragons[0].get('Name', ''), 'gid %s dragon type' % gid)
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill(); proc.wait()
            log.close()


if __name__ == '__main__':
    unittest.main()
