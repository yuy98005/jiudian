#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""A2：type3 快乐彩 Monitor/GetPageInit 首标签、玩法分组与 SumMoney 顺序回归。"""
import json
import os
import re
import sys
import unittest
from pathlib import Path

from capture_reference import evidence_path, reference_path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'shared'))
import daxin_test_isolation  # noqa: F401
import sim  # noqa: E402

GAMES = (2202, 2203)
TAB_ORDER = ['zhengm', 'liangm', 'first', 'second', 'third', 'fourth', 'fifth', 'sixth', 'seventh', 'eighth', 'other']
TAB_NAMES = ['正码', '两面盘', '第一球', '第二球', '第三球', '第四球', '第五球', '第六球', '第七球', '第八球', '其他']
# 与真实代理端 type3 app.js 的 G.marketTypeId 一致；数组顺序只用于请求构造，断言按集合/响应顺序。
TAB_MTS = {
    'zhengm': [4201, 4002, 4003, 4006],
    'liangm': [4012, 4013, 4016, 4017, 4032, 4033, 4036, 4037, 4052, 4053, 4056, 4057,
               4072, 4073, 4076, 4077, 4022, 4023, 4026, 4027, 4042, 4043, 4046, 4047,
               4062, 4063, 4066, 4067, 4082, 4083, 4086, 4087, 4002, 4003, 4006, 4014, 4024, 4034, 4044],
    'first': [4011, 4012, 4013, 4016, 4017, 4018, 4019, 4014],
    'second': [4021, 4022, 4023, 4026, 4027, 4028, 4029, 4024],
    'third': [4031, 4032, 4033, 4036, 4037, 4038, 4039, 4034],
    'fourth': [4041, 4042, 4043, 4046, 4047, 4048, 4049, 4044],
    'fifth': [4051, 4052, 4053, 4056, 4057, 4058, 4059],
    'sixth': [4061, 4062, 4063, 4066, 4067, 4068, 4069],
    'seventh': [4071, 4072, 4073, 4076, 4077, 4078, 4079],
    'eighth': [4081, 4082, 4083, 4086, 4087, 4088, 4089],
    'other': [4310, 4330, 4350, 4360, 4320, 4340],
}
EXPECTED_ROWS = {'zhengm': 26, 'liangm': 78, 'first': 37, 'second': 37, 'third': 37, 'fourth': 37,
                 'fifth': 35, 'sixth': 35, 'seventh': 35, 'eighth': 35, 'other': 6}
EXPECTED_STAT = [
    (401, '第一球'), (402, '第二球'), (403, '第三球'), (404, '第四球'),
    (405, '第五球'), (406, '第六球'), (407, '第七球'), (408, '第八球'),
    (4002, '总数大小'), (4003, '总数单双'), (4006, '总数尾大小'), (4201, '正码'),
    (4310, '任选二'), (4320, '任选二连组'), (4330, '任选三'), (4340, '选三前组'),
    (4350, '任选四'), (4360, '任选五'),
]
EVIDENCE_DIR = evidence_path('type3-getpageinit-a2', 'responses')


def slim(rows):
    return [(int(r['MarketTypeId']), int(r['BetNo']), float(r['Odds'])) for r in rows]


def evidence_rows(gid, link):
    payload = json.loads((EVIDENCE_DIR / ('game%s_%s_GetPageInit.real.json' % (gid, link))).read_text(encoding='utf-8'))
    return payload['Data']['MainData']['OddsData']


def monitor_payload(gid, link=None, mts=None):
    query = {}
    if mts is not None:
        query['MarketTypeIds'] = [json.dumps([str(x) for x in mts])]
    if link:
        query['Link'] = [link]
    return sim.api_monitor_init(query, gid)


class Type3MonitorPageInitTest(unittest.TestCase):
    def setUp(self):
        self._files = {}
        for fp in (sim.STATE_FILE, sim.BETS_FILE):
            with open(fp, 'rb') as f:
                self._files[fp] = f.read()
        self._orig_period_info = sim.period_info
        self.fake_info = {}
        for gid in GAMES:
            info = dict(sim.period_info(game_id=gid))
            info.update({'is_closed': False, 'close_cd': 100, 'draw_cd': 127})
            self.fake_info[gid] = info
        sim.period_info = lambda ts=None, game_id=None: self.fake_info.get(int(game_id or 2001), self.fake_info[2202])
        sim._save_json(sim.STATE_FILE, {'open': True, 'paused': False, 'balance': 100000.0, 'credit': 100000.0, 'adjust': {}})
        sim._save_json(sim.BETS_FILE, [])

    def tearDown(self):
        sim.period_info = self._orig_period_info
        for fp, data in self._files.items():
            tmp = fp + '.restoretmp'
            with open(tmp, 'wb') as f:
                f.write(data)
            os.replace(tmp, fp)

    def test_frontend_tab_order_matches_summoney_order(self):
        """真实 type3 app.js：G.dict.monitor 的 0..10 必须等于本地 SumMoney 下标顺序。"""
        app = (ROOT / 'daxin-agent/webroot/game-assets/type3/Scripts/app.js').read_text(encoding='utf-8')
        pos = app.find('monitor:{0:{name:"正码"')
        self.assertGreaterEqual(pos, 0)
        fragment = app[pos:pos + 1200]
        pairs = re.findall(r'(\d+):\{name:"([^"]+)",link:"[^"]+",module:"([^"]+)"\}', fragment)
        self.assertEqual([x[2] for x in sorted(pairs, key=lambda x: int(x[0]))], TAB_ORDER)
        self.assertEqual([x[1] for x in sorted(pairs, key=lambda x: int(x[0]))], TAB_NAMES)
        self.assertEqual(sim._TYPE3_TAB_ORDER, TAB_ORDER)

    def test_zhengm_first_tab_matches_real_evidence_and_is_default(self):
        for gid in GAMES:
            expected = slim(evidence_rows(gid, 'zhengm'))
            bp = sim.game_blueprint(gid, 'GetPageInit')
            self.assertIsNotNone(bp, gid)
            bp_rows = (((bp.get('Data') or {}).get('MainData') or {}).get('OddsData') or [])
            self.assertEqual(slim(bp_rows), expected, (gid, 'GetPageInit blueprint'))
            explicit = slim(monitor_payload(gid, 'zhengm', TAB_MTS['zhengm'])['Data']['MainData']['OddsData'])
            self.assertEqual(explicit, expected, (gid, 'explicit zhengm'))
            self.assertEqual(len(explicit), 26, gid)
            # 默认/裸 GetPageInit 在本地按首标签语义处理：不得把 320 行全量盘口当初始视图返回。
            default = slim(monitor_payload(gid)['Data']['MainData']['OddsData'])
            self.assertEqual(default, expected, (gid, 'default first tab'))

    def test_all_tab_group_counts_and_row_order_match_2202_real_evidence(self):
        for link in TAB_ORDER:
            expected = slim(evidence_rows(2202, link))
            self.assertEqual(len(expected), EXPECTED_ROWS[link], link)
            for gid in GAMES:
                rows = monitor_payload(gid, link, TAB_MTS[link])['Data']['MainData']['OddsData']
                self.assertEqual(slim(rows), expected, (gid, link))
                self.assertEqual({int(r['MarketTypeId']) for r in rows}, set(TAB_MTS[link]), (gid, link))

    def test_totalstat_order_names_and_summoney_group_order(self):
        period = str(self.fake_info[2202]['period_no'])
        # 覆盖会重叠的分组：4002 同时属于正码和两面盘；4012 同时属于两面盘和第一球。
        seeds = [
            (910101, 420101, 11.0), (910102, 400201, 5.0), (910103, 401101, 100.0),
            (910104, 401201, 7.0), (910105, 402101, 50.0), (910106, 431000, 3.0),
        ]
        bets = []
        for bet_id, bet_no, money in seeds:
            bets.append({'BetId': bet_id, 'GameId': 2202, 'PeriodNo': period, 'BetNo': bet_no,
                         'BetMoney': money, 'Odds': 2.0, 'IsCancel': False})
        sim._save_json(sim.BETS_FILE, bets)

        main = monitor_payload(2202, 'zhengm', TAB_MTS['zhengm'])['Data']['MainData']
        self.assertEqual([(int(r['MarketTypeId']), r['MarketTypeName']) for r in main['TotalStatData']], EXPECTED_STAT)
        # SumMoney 下标顺序：正码/两面盘/第一球/第二球/第三球/第四球/第五球/第六球/第七球/第八球/其他。
        self.assertEqual(main['SumMoney'], [16.0, 12.0, 107.0, 50.0, 0, 0, 0, 0, 0, 0, 3.0])
        stat = {int(r['MarketTypeId']): r['SumMoney'] for r in main['TotalStatData']}
        self.assertEqual(stat[401], 107.0)
        self.assertEqual(stat[402], 50.0)
        self.assertEqual(stat[4002], 5.0)
        self.assertEqual(stat[4201], 11.0)
        self.assertEqual(stat[4310], 3.0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
