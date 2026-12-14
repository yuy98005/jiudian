#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""方式投/跟注 Go 管辖账户闸门（R 清单第 3 项前置拆弹）。

背景：方式投引擎与跟注复制只在 sim 出单，Go 无感知。canary（Go 管辖）账户
一旦启用方案，立即产生三端不一致（Go 钱包不扣、下注状况不可见、报表缺单）。
当前共享环境零活跃方案，先装闸门：read-source 裁决为 go 的账户
- 方式投：启用拒绝、引擎跳过
- 跟注：复制跳过
裁决关闭（DAXIN_GO_READ_SOURCE 未开，返回 None）或 sim 账户行为完全不变。
"""
import json
import os
import sys
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'shared'))

import daxin_test_isolation  # noqa: F401
import sim  # noqa: E402



from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import padding  # noqa: E402


def enc(text):
    with open(os.path.join(sim.BASE, 'local_rsa_private.pem'), 'rb') as fh:
        key = serialization.load_pem_private_key(fh.read(), password=None).public_key()
    return key.encrypt(text.encode('utf-8'), padding.PKCS1v15()).hex().upper()


def body(payload):
    return {'data': [json.dumps(payload, ensure_ascii=False)]}


def position_payload(name='闸门方案'):
    return {
        'SettingName': name, 'MoneyMode': '0', 'MoneyReturnMode': '1',
        'MoneyBetList': '20', 'MaxWinMoney': '0', 'MaxLoseMoney': '0',
        'Details': [{'Position': '1', 'BetOption': ['11', '13']}],
    }


class AutoBetGoGateTest(unittest.TestCase):
    def setUp(self):
        self.files = {}
        for fp in (sim.STATE_FILE, sim.BETS_FILE):
            with open(fp, 'rb') as fh:
                self.files[fp] = fh.read()
        self.orig_period_info = sim.period_info
        self.orig_biz = sim.is_business_open
        self.orig_read_source = sim._go_read_source
        sim.is_business_open = lambda ts=None: True
        self.period = '20200101001'
        info = dict(sim.period_info())
        info.update({'period_no': self.period, 'prev_no': '20200101000', 'is_closed': False, 'close_cd': 100, 'draw_cd': 130})
        sim.period_info = lambda ts=None, game_id=None: dict(info)
        sim._save_json(sim.STATE_FILE, {
            'open': True, 'paused': False, 'balance': 100000.0, 'credit': 100000.0,
            'adjust': {}, 'waybet': {}, 'member_login_account': 'canarymember',
            'agent_accounts': [{
                'MemberId': 4330042, 'Account': 'canarymember', 'Balance': 100000.0,
                'MemberLevel': 11, 'IsPaused': False, 'IsDisabled': False,
            }],
        })
        sim._save_json(sim.BETS_FILE, [])
        # 默认裁决：canarymember 归 go，其他账户归 sim。
        def fake_read_source(account, gid):
            return 'go' if str(account) == 'canarymember' else 'sim'
        self.read_source_mode = fake_read_source
        sim._go_read_source = fake_read_source

    def tearDown(self):
        sim.period_info = self.orig_period_info
        sim.is_business_open = self.orig_biz
        sim._go_read_source = self.orig_read_source
        for fp, data in self.files.items():
            tmp = fp + '.restoretmp'
            with open(tmp, 'wb') as fh:
                fh.write(data)
            os.replace(tmp, fp)

    def _create_scheme(self):
        r = sim.handle('/WayBet/CreatePosition/', {}, body(position_payload()), game_id=2001)
        self.assertEqual(r.get('Status'), 1, r)
        rows = sim._waybet_rows(2001)
        return int(rows[-1].get('SettingId'))

    # ---------- 方式投：启用闸门 ----------

    def test_switch_enable_refused_for_go_member(self):
        sid = self._create_scheme()
        r = sim.handle('/WayBet/SuspendOrRun/', {}, {'SettingIds': [json.dumps([sid])], 'Status': '1'}, game_id=2001)
        self.assertNotEqual(r.get('Status'), 1, 'Go 管辖账户启用方式投必须被拒绝: %s' % r)
        self.assertIn('方式投', str(r.get('Data') or ''))
        rows = sim._waybet_rows(2001)
        self.assertEqual(int(rows[-1].get('IsEnabled') or 0), 0, '拒绝后方案必须保持停用')

    def test_switch_enable_allowed_for_sim_member(self):
        st = sim._state()
        st['member_login_account'] = 'simmember'
        sim._save_json(sim.STATE_FILE, st)
        sid = self._create_scheme()
        r = sim.handle('/WayBet/SuspendOrRun/', {}, {'SettingIds': [json.dumps([sid])], 'Status': '1'}, game_id=2001)
        self.assertEqual(r.get('Status'), 1, 'sim 账户启用不应被闸门拦截: %s' % r)
        rows = sim._waybet_rows(2001)
        self.assertEqual(int(rows[-1].get('IsEnabled') or 0), 1)

    def test_switch_stop_never_blocked(self):
        # 停止操作永远不拦截——Go 管辖账户也必须能停下来。
        sid = self._create_scheme()
        rows = sim._waybet_rows(2001)
        rows[-1]['IsEnabled'] = 1
        sim._waybet_save_rows(2001, rows)
        r = sim.handle('/WayBet/SuspendOrRun/', {}, {'SettingIds': [json.dumps([sid])], 'Status': '0'}, game_id=2001)
        self.assertEqual(r.get('Status'), 1, '停止方案不能被闸门拦截: %s' % r)

    # ---------- 方式投：引擎闸门 ----------

    def test_engine_skips_go_managed_account(self):
        sid = self._create_scheme()
        rows = sim._waybet_rows(2001)
        rows[-1]['IsEnabled'] = 1
        sim._waybet_save_rows(2001, rows)
        result = sim.run_waybet_engine(2001, time.time())
        self.assertEqual(result.get('generated'), 0, 'Go 管辖账户引擎不得出单: %s' % result)
        self.assertEqual(sim._bets(), [], 'Go 管辖账户不得在 sim 产生注单')

    def test_engine_generates_for_sim_account(self):
        st = sim._state()
        st['member_login_account'] = 'simmember'
        sim._save_json(sim.STATE_FILE, st)
        sid = self._create_scheme()
        rows = sim._waybet_rows(2001)
        rows[-1]['IsEnabled'] = 1
        sim._waybet_save_rows(2001, rows)
        result = sim.run_waybet_engine(2001, time.time())
        self.assertGreater(result.get('generated'), 0, 'sim 账户引擎出单不应受影响: %s' % result)
        self.assertTrue(sim._bets(), 'sim 账户注单照常生成')

    def test_gate_inactive_when_read_source_none(self):
        # 裁决功能关闭（返回 None）时闸门不生效——QA 隔离环境保持旧行为。
        sim._go_read_source = lambda account, gid: None
        sid = self._create_scheme()
        rows = sim._waybet_rows(2001)
        rows[-1]['IsEnabled'] = 1
        sim._waybet_save_rows(2001, rows)
        result = sim.run_waybet_engine(2001, time.time())
        self.assertGreater(result.get('generated'), 0, '裁决关闭时引擎行为不变: %s' % result)

    # ---------- 跟注：复制闸门 ----------

    def test_followbet_copy_skips_go_managed_target(self):
        st = sim._state()
        accs = st.get('agent_accounts') or []
        accs.append({
            'MemberId': 4330099, 'Account': 'simfollower', 'Balance': 100000.0,
            'MemberLevel': 11, 'IsPaused': False, 'IsDisabled': False,
        })
        st['agent_followbets'] = [{
            'FollowBetSettingId': 1, 'FollowBetStatus': 1, 'FollowBetTargetIds': [4330042],
            'GameIds': [2001], 'FollowBetRate': 100, 'FollowBetOrientation': 1,
            'FollowBetMembers': [
                {'DispatchRate': 50, 'Info': enc('canarymember,pw123456,safe001')},
                {'DispatchRate': 50, 'Info': enc('simfollower,pw123456,safe001')},
            ],
        }]
        sim._save_json(sim.STATE_FILE, st)
        source = {'Account': 'canarymember', 'BetNo': 200201, 'BetMoney': 10.0, 'GameId': 2001,
                  'BetId': 9001, 'BetUnitCount': 1, 'Odds': 2.0}
        rows, _ = sim.followbet_copies_for_source(source, st, {'200201': {'Odds': 2.0}}, 1)
        targets = sorted(str(r.get('Account') or '') for r in rows)
        self.assertNotIn('canarymember', targets, 'Go 管辖目标不得生成跟注复制单')
        self.assertIn('simfollower', targets, 'sim 目标复制不受影响: %s' % targets)


if __name__ == '__main__':
    unittest.main()
