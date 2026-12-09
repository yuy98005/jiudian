#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""代理 2300/type4 控盘模块 mock 数据必须来自真实证据。"""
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
PORT2 = daxin_test_isolation.free_port()

# 注意：/Monitor/GetPageInit 当前由共享动态引擎接管，不纳入静态语义比对。
# /Member/GetMemberList 同样由动态账户体系接管：真实站裸调返回的是当前下级动态数据
#（type4 证据快照本身为 0 行，仅是抓取时刻状态而非固定契约），因此不纳入逐字节静态比对，
# 改由 test_agent_account_lifecycle.py 覆盖动态语义。
CASES = {
    '/Member/GetMemberSetting': 'Member/GetMemberSetting.json',
    '/Member/GetMemberQuickLimitWater': 'Member/GetMemberQuickLimitWater.json',
    '/App/GetPackageBets': 'App/GetPackageBets.json',
    '/Member/GetPersonalSettingInfo': 'Member/GetPersonalSettingInfo.json',
    '/Monitor/GetRealBetList': 'Monitor/GetRealBetList.json',
    '/Monitor/GetSellOddsAndWater': 'Monitor/GetSellOddsAndWater.json',
    '/Monitor/GetBetList': 'Monitor/GetBetList.json',
    '/Monitor/GetQuickOdds': 'Monitor/GetQuickOdds.json',
    '/Stat/SellDetailInitial': 'Stat/SellDetailInitial.json',

    '/Member/GetMemberSecurityInfo': 'Member/GetMemberSecurityInfo.json',
    '/SettingBasic/GetBasicSetting': 'SettingBasic/GetBasicSetting.json',
    '/SettingBetLimit/GetSetting': 'SettingBetLimit/GetSetting.json',
    '/SettingOddsWater/GetSettingOdds': 'SettingOddsWater/GetSettingOdds.json',
    '/SettingOddsReduce/GetSettingOddsAutoReduce': 'SettingOddsReduce/GetSettingOddsAutoReduce.json',
    '/SettingOddsReduce/GetSettingOddsReduce': 'SettingOddsReduce/GetSettingOddsReduce.json',
    '/SettingSubCompanyOddsReduce/GetSubCompanySettingOddsReduce': 'SettingSubCompanyOddsReduce/GetSubCompanySettingOddsReduce.json',
    '/SettingExtra/GetExtraSetting': 'SettingExtra/GetExtraSetting.json',
    '/SettingSell/GetSettingSellData': 'SettingSell/GetSettingSellData.json',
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


def normalized_member_setting_snapshot(payload):
    """去掉新增表单中随动态父级账户变化的额度字段，保留真实证据的静态 schema 比对。"""
    import copy
    obj = copy.deepcopy(payload)
    rows = ((obj.get('Data') or {}).get('BalanceGroupSetting') or [])
    if rows:
        for key in ('Amount', 'Balance', 'ParentAmount', 'ParentBalance'):
            if key in rows[0]:
                rows[0][key] = None
    return obj


class AgentType4MockDataTest(unittest.TestCase):
    def test_type4_api_matches_evidence_semantically(self):
        log = open('/opt/ops/tmp/test-agent-type4-mock.log', 'wb')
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
                req = urllib.request.Request(base + path, headers={'Cookie': SESSION + '; daxin_game_id=2300'})
                got = json.loads(urllib.request.urlopen(req, timeout=2).read().decode('utf-8'))
                expected = json.loads((ROOT / 'daxin-agent/mock/data/type4' / rel).read_text(encoding='utf-8'))
                if path == '/Stat/GetBetData':
                    self.assertEqual(normalized_stat_snapshot(got), normalized_stat_snapshot(expected), path)
                elif path == '/Member/GetMemberSetting':
                    self.assertEqual(normalized_member_setting_snapshot(got), normalized_member_setting_snapshot(expected), path)
                else:
                    self.assertEqual(got, expected, path)

            req = urllib.request.Request(base + '/Stat/GetBetData', headers={'Cookie': SESSION + '; daxin_game_id=2300'})
            got = json.loads(urllib.request.urlopen(req, timeout=2).read().decode('utf-8'))
            expected = json.loads((ROOT / 'daxin-agent/mock/data/type4/Stat/GetBetData.json').read_text(encoding='utf-8'))
            self.assertEqual(got['Status'], expected['Status'])
            self.assertEqual(set(got['Data']), set(expected['Data']))
            stable_keys = (
                'Datas', 'HandicapIds', 'IsAllowSell', 'IsOpenSellCompanyFunction', 'IsReadOnly',
                'Level', 'ProxyList', 'SellCompanyNames', 'SumMoney', 'TodayProfit',
            )
            for key in stable_keys:
                self.assertEqual(got['Data'][key], expected['Data'][key], key)
            self.assertIn(got['Data']['CurrentPeriod']['PeriodStatus'], (1, 2))
            self.assertEqual(len(got['Data']['LastDrawNumbers']), 3)
            self.assertEqual(len(got['Data']['RecentDrawResultData']), len(expected['Data']['RecentDrawResultData']))
            # type1 不吃 type4 覆盖。GetMemberSetting 的真实开户默认 schema 语义相同，
            # 不能再用它做隔离探针；改用 type4 有上游错误证据、type1 有成功 schema 的退水接口。
            req = urllib.request.Request(base + '/Member/GetMemberQuickLimitWater', headers={'Cookie': SESSION + '; daxin_game_id=2001'})
            got = json.loads(urllib.request.urlopen(req, timeout=2).read().decode('utf-8'))
            type4 = json.loads((ROOT / 'daxin-agent/mock/data/type4/Member/GetMemberQuickLimitWater.json').read_text(encoding='utf-8'))
            self.assertNotEqual(got, type4)
            self.assertEqual(got['Status'], 1)

            # 真实证据显示该接口在 2001/2102/2202/2300 均为 404/934，
            # 因此 type1 与 type4 都必须一致返回 404，不能让 type1 落通用 200。
            for gid in (2300, 2001):
                req = urllib.request.Request(base + '/SystemLog/GetOddsChangeMarquee?isLatest=0', headers={'Cookie': SESSION + '; daxin_game_id=%s' % gid})
                with self.assertRaises(urllib.error.HTTPError) as cm:
                    urllib.request.urlopen(req, timeout=2)
                self.assertEqual(cm.exception.code, 404)
                self.assertEqual(len(cm.exception.read()), 934)
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill(); proc.wait()
            log.close()

    def test_type4_monitor_dynamic_init_uses_fast3_game_context(self):
        log = open('/opt/ops/tmp/test-agent-type4-monitor.log', 'wb')
        proc = subprocess.Popen(['python3', 'server.py'], cwd=str(ROOT / 'daxin-agent'), env=dict(os.environ, PORT=str(PORT2)), stdout=log, stderr=subprocess.STDOUT)
        try:
            base = 'http://127.0.0.1:%d' % (PORT2)
            for _ in range(40):
                try:
                    urllib.request.urlopen(base + '/App/Index', timeout=0.3).read(1)
                    break
                except Exception:
                    time.sleep(0.1)
            else:
                self.fail('server did not start')
            req = urllib.request.Request(
                base + '/Monitor/GetPageInit?statMoney=1&MarketTypeIds=%5B%2213001%22%2C%2213002%22%2C%2213003%22%2C%2213011%22%2C%2213010%22%2C%2213021%22%2C%2213030%22%2C%2213037%22%5D&Link=zhengh',
                headers={'Cookie': SESSION + '; daxin_game_id=2300'},
            )
            got = json.loads(urllib.request.urlopen(req, timeout=2).read().decode('utf-8'))
            evidence = json.loads((ROOT / 'daxin-agent/mock/data/type4/Monitor/GetPageInit.json').read_text(encoding='utf-8'))
            data = got['Data']
            rows = data['MainData']['OddsData']
            expected_rows = evidence['Data']['MainData']['OddsData']
            self.assertEqual(len(rows), 52)
            self.assertEqual([(r['MarketTypeId'], r['BetNo']) for r in rows], [(r['MarketTypeId'], r['BetNo']) for r in expected_rows])
            self.assertEqual([r['Odds'] for r in rows], [r['Odds'] for r in expected_rows])
            self.assertEqual(len(data['PrevPeriod']['DrawNumber']), 3)
            self.assertEqual(len(data['RecentDrawResultData']), 20)
            self.assertEqual(data['MainData']['SumMoney'], [0])
            self.assertEqual(
                [r['MarketTypeId'] for r in data['MainData']['TotalStatData']],
                [13001, 13002, 13003, 13010, 13011, 13021, 13030, 13037],
            )
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill(); proc.wait()
            log.close()


if __name__ == '__main__':
    unittest.main()
