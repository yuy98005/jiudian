# -*- coding: utf-8 -*-
"""hq 泛解析开发入口：9 个数字游戏子域 H5 初始化矩阵。

验证本机 nginx → member sim 时，每个数字子域的 ENABLE_GAMES[0]
必须是该 Host 对应游戏，避免 2103/2202 等子域错误初始化成 2001。
"""
import json
import re
import subprocess
import unittest
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "shared"))
import entry_security, sim

GAMES = [2001, 2002, 2003, 2102, 2103, 2202, 2203, 2300, 2301]


def fetch_index(game_id):
    cmd = [
        'curl', '-sS', '--max-time', '8',
        '-H', 'Host: %d.hq888888.cc' % game_id,
        '-H', 'Cookie: daxin_agent_memberid=' + entry_security.issue_member_session(4327489, sim.session_create(4327489)),
        '-A', 'Mozilla/5.0',
        'http://127.0.0.1/H5/App/Index',
    ]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return proc.stdout.decode('utf-8', 'ignore')


class TestHqH5SubdomainMatrix(unittest.TestCase):
    def test_each_numeric_subdomain_prioritizes_own_game(self):
        first = fetch_index(2103)
        if 'Global.ENABLE_GAMES' not in first:
            raise unittest.SkipTest('本机 nginx/member 仿真未运行或会员测试 cookie 无效')
        for game_id in GAMES:
            html = fetch_index(game_id)
            match = re.search(r'Global\.ENABLE_GAMES\s*=\s*(\[.*?\]);', html, re.S)
            self.assertIsNotNone(match, 'game %d 缺少 ENABLE_GAMES' % game_id)
            games = json.loads(match.group(1))
            self.assertEqual(len(games), 9, 'game %d 游戏数不完整' % game_id)
            self.assertEqual(games[0].get('GameId'), game_id,
                             'game %d 首游戏错误: %r' % (game_id, games[0]))


if __name__ == '__main__':
    unittest.main()
