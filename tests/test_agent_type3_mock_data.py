#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""代理 2202/type3 控盘模块 mock 数据必须来自真实证据。"""
import json
import os
import subprocess
import time
import unittest
import urllib.request
from pathlib import Path

import daxin_test_isolation  # noqa: F401
import session_cookie_helper
SESSION = session_cookie_helper.session_cookie('agent')
ROOT = Path('/opt/workspaces/other-project')
PORT = daxin_test_isolation.free_port()

CASES = {
    '/SettingSubCompanyOddsReduce/GetSubCompanySettingOddsReduce': 'SettingSubCompanyOddsReduce/GetSubCompanySettingOddsReduce.json',
    '/SettingSell/GetSettingSellData': 'SettingSell/GetSettingSellData.json',

    '/Stat/SellDetailInitial': 'Stat/SellDetailInitial.json',
    '/SettingOddsReduce/GetSettingOddsReduce': 'SettingOddsReduce/GetSettingOddsReduce.json',
    '/SettingOddsReduce/GetSettingOddsAutoReduce': 'SettingOddsReduce/GetSettingOddsAutoReduce.json',
    '/SettingExtra/GetExtraSetting': 'SettingExtra/GetExtraSetting.json',
    '/SettingOddsWater/GetSettingOdds': 'SettingOddsWater/GetSettingOdds.json',
    '/SettingBetLimit/GetSetting': 'SettingBetLimit/GetSetting.json',
    '/Monitor/GetQuickOdds': 'Monitor/GetQuickOdds.json',
    '/SettingBasic/GetBasicSetting': 'SettingBasic/GetBasicSetting.json',
}


def normalized_stat_snapshot(payload):
    """去掉 Stat/GetBetData 中必然随时间/注单变化的字段，只比对静态 schema 与权限配置。"""
    import copy
    obj = copy.deepcopy(payload)
    data = obj.get('Data')
    if not isinstance(data, dict):
        return obj
    cp = data.get('CurrentPeriod')
    if isinstance(cp, dict):
        for key in ('PeriodNo', 'PeriodStatus', 'IsOpened', 'IsClosed', 'IsDrawed', 'IsSettled', 'DrawNumber', 'CloseCountDown', 'DrawCountDown'):
            if key in cp:
                cp[key] = None
    for key in ('CurrentPeriodNo', 'LastDrawNumbers', 'LastDrawPeriodNo', 'DoubleDragon', 'RecentDrawResult', 'RecentDrawResultData', 'Datas', 'SumMoney', 'TodayProfit'):
        if key in data:
            data[key] = None
    return obj


class AgentType3MockDataTest(unittest.TestCase):
    def test_type3_api_matches_evidence_semantically(self):
        log = open('/opt/ops/tmp/test-agent-type3-mock.log', 'wb')
        proc = subprocess.Popen(['python3', 'server.py'], cwd=str(ROOT / 'daxin-agent'), env=dict(os.environ, PORT=str(PORT)), stdout=log, stderr=subprocess.STDOUT)
        try:
            base = 'http://127.0.0.1:%d' % PORT
            for _ in range(40):
                try:
                    urllib.request.urlopen(base + '/App/Index', timeout=0.3).read(1)
                    break
                except Exception:
                    time.sleep(0.1)
            else:
                self.fail('server did not start')
            for path, rel in CASES.items():
                req = urllib.request.Request(base + path, headers={'Cookie': SESSION + '; daxin_game_id=2202'})
                got = json.loads(urllib.request.urlopen(req, timeout=2).read().decode('utf-8'))
                expected = json.loads((ROOT / 'daxin-agent/mock/data/type3' / rel).read_text(encoding='utf-8'))
                if path == '/Stat/GetBetData':
                    self.assertEqual(normalized_stat_snapshot(got), normalized_stat_snapshot(expected), path)
                else:
                    self.assertEqual(got, expected, path)

            req = urllib.request.Request(base + '/Stat/GetBetData', headers={'Cookie': SESSION + '; daxin_game_id=2202'})
            got = json.loads(urllib.request.urlopen(req, timeout=2).read().decode('utf-8'))
            expected = json.loads((ROOT / 'daxin-agent/mock/data/type3/Stat/GetBetData.json').read_text(encoding='utf-8'))
            self.assertEqual(got['Status'], expected['Status'])
            self.assertEqual(set(got['Data']), set(expected['Data']))
            stable_keys = (
                'Datas', 'HandicapIds', 'IsAllowSell', 'IsOpenSellCompanyFunction', 'IsReadOnly',
                'Level', 'ProxyList', 'RecentDrawResult', 'SellCompanyNames', 'SumMoney', 'TodayProfit',
            )
            for key in stable_keys:
                self.assertEqual(got['Data'][key], expected['Data'][key], key)
            self.assertIn(got['Data']['CurrentPeriod']['PeriodStatus'], (1, 2))
            self.assertEqual(len(got['Data']['LastDrawNumbers']), 8)
            self.assertEqual(len(got['Data']['DoubleDragon']), len(expected['Data']['DoubleDragon']))
            # type1 不吃 type3 覆盖，仍走通用/type1 数据。
            req = urllib.request.Request(base + '/SettingOddsReduce/GetSettingOddsReduce', headers={'Cookie': SESSION + '; daxin_game_id=2001'})
            got = json.loads(urllib.request.urlopen(req, timeout=2).read().decode('utf-8'))
            type3 = json.loads((ROOT / 'daxin-agent/mock/data/type3/SettingOddsReduce/GetSettingOddsReduce.json').read_text(encoding='utf-8'))
            self.assertNotEqual(got, type3)

            # 快速调赔在真实证据中是权限错误，且 type3 文案与其他类型不同。
            expectations = {
                '2001': '未授权的操作',
                '2202': '当前用户不能查看快速调赔',
                '2300': '未授权的操作',
            }
            for gid, msg in expectations.items():
                req = urllib.request.Request(base + '/Monitor/GetQuickOdds', headers={'Cookie': SESSION + '; daxin_game_id=' + gid})
                got = json.loads(urllib.request.urlopen(req, timeout=2).read().decode('utf-8'))
                self.assertEqual(got['Status'], 2)
                self.assertEqual(got['Data'], msg)

            # 基本设置在真实证据中全游戏均为参数错误(1)，不能伪造成功表单。
            for gid in ('2001', '2202', '2300'):
                req = urllib.request.Request(base + '/SettingBasic/GetBasicSetting', headers={'Cookie': SESSION + '; daxin_game_id=' + gid})
                got = json.loads(urllib.request.urlopen(req, timeout=2).read().decode('utf-8'))
                self.assertEqual(got['Status'], 2)
                self.assertEqual(got['Data'], '参数错误(1)')
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill(); proc.wait()
            log.close()


if __name__ == '__main__':
    unittest.main()
