#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""代理端跟投写操作闭环：新增/详情/修改/启停/日志/删除。"""
import copy
import json
import os
import sys
import time
import unittest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'shared'))

import daxin_test_isolation  # noqa: F401
import sim  # noqa: E402


def enc(text):
    key = serialization.load_pem_private_key(open(os.path.join(sim.BASE, 'local_rsa_private.pem'), 'rb').read(), password=None).public_key()
    return key.encrypt(text.encode('utf-8'), padding.PKCS1v15()).hex().upper()

TARGET_MEMBER_ID = 4327489


class AgentFollowBetWriteFlowTest(unittest.TestCase):
    def setUp(self):
        self._files = {}
        for fp in (sim.STATE_FILE, sim.BETS_FILE):
            with open(fp, 'rb') as f:
                self._files[fp] = f.read()
        self._orig_period_info = sim.period_info
        self._orig_business_open = sim.is_business_open
        sim.is_business_open = lambda ts=None: True
        st = {'open': True, 'paused': False, 'balance': 1000.0, 'credit': 1000.0, 'adjust': {}}
        sim._save_json(sim.STATE_FILE, st)
        sim._save_json(sim.BETS_FILE, [])

    def tearDown(self):
        sim.period_info = self._orig_period_info
        sim.is_business_open = self._orig_business_open
        for fp, data in self._files.items():
            tmp = fp + '.restoretmp'
            with open(tmp, 'wb') as f:
                f.write(data)
            os.replace(tmp, fp)

    def payload(self, **kw):
        row = {
            'FollowBetSettingId': 0,
            'FollowBetName': '回归跟投组',
            'FollowBetTargetIds': [TARGET_MEMBER_ID],
            'FollowBetRate': 20,
            'GameIds': [2001, 2300],
            'FollowBetOrientation': 1,
            'FollowBetMembers': [
                {'SystemName': '', 'DispatchRate': 60, 'Info': enc('copyone001,pw123456,safe001')},
                {'SystemName': '', 'DispatchRate': 40, 'Info': enc('copytwo002,pw123456,safe002')},
            ],
        }
        row.update(kw)
        return {'Data': [json.dumps(row, ensure_ascii=False)]}

    def create(self):
        r = sim.api_followbet_save(self.payload(), create=True)
        self.assertEqual(r, {'Status': 1, 'Data': ''})
        rows = sim.api_followbet_list()['Data']['Details']
        self.assertEqual(len(rows), 1)
        return rows[0]

    def test_create_detail_update_status_log_delete_flow(self):
        row = self.create()
        fid = row['FollowBetSettingId']
        self.assertEqual(row['FollowBetName'], '回归跟投组')
        self.assertEqual(row['FollowBetStatus'], 0)
        self.assertIn('TargetCredit', row)
        self.assertIn('MemberBalance', row)
        self.assertNotIn('FollowBetMembers', row)  # 列表不暴露投注会员密文信息

        detail = sim.api_followbet_detail({'followBetSettingId': [str(fid)]})
        self.assertEqual(detail['Status'], 1)
        self.assertEqual(detail['Data']['FollowBetSettingId'], fid)
        self.assertEqual(detail['Data']['GameIds'], [2001, 2300])
        self.assertEqual(len(detail['Data']['FollowBetMembers']), 2)
        self.assertIn(TARGET_MEMBER_ID, [x['MemberId'] for x in detail['Data']['Targets']])

        st = sim.api_followbet_change_status({'followBetSettingId': [str(fid)], 'followBetStatus': ['1']})
        self.assertEqual(st, {'Status': 1, 'Data': '操作成功'})
        self.assertEqual(sim.api_followbet_list()['Data']['Details'][0]['FollowBetStatus'], 1)

        upd = sim.api_followbet_save(self.payload(FollowBetSettingId=fid, FollowBetName='回归跟投组-改', FollowBetRate=30), create=False)
        self.assertEqual(upd, {'Status': 1, 'Data': ''})
        detail2 = sim.api_followbet_detail({'FollowBetSettingId': [str(fid)]})['Data']
        self.assertEqual(detail2['FollowBetName'], '回归跟投组-改')
        self.assertEqual(detail2['FollowBetRate'], 30)
        self.assertEqual(detail2['FollowBetStatus'], 1)  # 修改配置不改变启停状态

        log = sim.api_followbet_log({'FollowBetSettingId': [str(fid)]})['Data']
        self.assertGreaterEqual(log['RecordCount'], 3)
        self.assertEqual(log['DataList'][0]['FollowBetSettingId'], fid)
        self.assertEqual(log['FollowBetSettingId'], fid)

        dele = sim.api_followbet_delete({'followBetSettingId': [str(fid)]})
        self.assertEqual(dele, {'Status': 1, 'Data': '操作成功'})
        self.assertEqual(sim.api_followbet_list()['Data']['Details'], [])
        self.assertEqual(sim.api_followbet_detail({'followBetSettingId': [str(fid)]}), {'Status': 2, 'Data': '跟投设置不存在'})

    def test_log_filter_reads_camel_case_setting_id_from_list_link(self):
        first = sim.api_followbet_save(self.payload(FollowBetName='甲组'), create=True)
        second = sim.api_followbet_save(self.payload(FollowBetName='乙组'), create=True)
        self.assertEqual(first, {'Status': 1, 'Data': ''})
        self.assertEqual(second, {'Status': 1, 'Data': ''})
        rows = sim.api_followbet_list()['Data']['Details']
        by_name = {row['FollowBetName']: row['FollowBetSettingId'] for row in rows}
        camel = sim.api_followbet_log({'followBetSettingId': [str(by_name['甲组'])]})['Data']
        self.assertEqual(camel['FollowBetSettingId'], by_name['甲组'])
        self.assertTrue(camel['DataList'])
        self.assertTrue(all(int(item['FollowBetSettingId']) == by_name['甲组'] for item in camel['DataList']))
        self.assertFalse(any(int(item['FollowBetSettingId']) == by_name['乙组'] for item in camel['DataList']))

    def test_invalid_payloads_are_business_errors_without_mutation(self):
        before = copy.deepcopy(sim._followbet_rows())
        cases = [
            ({}, '参数错误'),
            ({'Data': ['{bad']}, '参数错误'),
            (self.payload(FollowBetName=''), '请输入组名'),
            (self.payload(FollowBetTargetIds=[]), '请选择帐号'),
            (self.payload(FollowBetTargetIds=[999999]), '跟投帐号不存在'),
            (self.payload(GameIds=[]), '请选择游戏'),
            (self.payload(GameIds=[999999]), '请选择游戏'),
            (self.payload(FollowBetRate=0), '必须输入跟投比例'),
            (self.payload(FollowBetMembers=[]), '请添加投注会员'),
            (self.payload(FollowBetMembers=[{'DispatchRate': 100, 'Info': ''}]), '投注会员 1 密码不得为空'),
            (self.payload(FollowBetMembers=[{'DispatchRate': 99, 'Info': enc('copybad001,pw123456,safe001')}]), '投注会员分配比例总和不等于100'),
        ]
        for body, msg in cases:
            with self.subTest(msg=msg):
                self.assertEqual(sim.api_followbet_save(body, create=True), {'Status': 2, 'Data': msg})
        self.assertEqual(sim.api_followbet_save(self.payload(FollowBetSettingId=99), create=False), {'Status': 2, 'Data': '跟投设置不存在'})
        self.assertEqual(sim.api_followbet_delete({'followBetSettingId': ['99']}), {'Status': 2, 'Data': '跟投设置不存在'})
        self.assertEqual(sim.api_followbet_change_status({'followBetSettingId': ['99'], 'followBetStatus': ['1']}), {'Status': 2, 'Data': '跟投设置不存在'})
        self.assertEqual(sim._followbet_rows(), before)

    def test_blank_detail_for_add_context_is_structural_and_valid(self):
        detail = sim.api_followbet_detail({'followBetSettingId': ['0']})
        self.assertEqual(detail['Status'], 1)
        self.assertEqual(detail['Data']['FollowBetSettingId'], 0)
        self.assertIsNone(detail['Data']['GameIds'])
        self.assertEqual(detail['Data']['FollowBetRate'], 0)
        self.assertIsNone(detail['Data']['FollowBetMembers'])
        self.assertIn('huiyuan111', [x['Account'] for x in detail['Data']['Targets']])
        self.assertTrue(detail['Data']['Targets'])

    def enable_open_period(self):
        info = dict(self._orig_period_info())
        info.update({'is_closed': False, 'close_cd': 100, 'draw_cd': 130})
        sim.period_info = lambda ts=None, game_id=None: info

    def test_enabled_followbet_generates_proportional_linked_bets(self):
        self.enable_open_period()
        row = self.create()
        fid = row['FollowBetSettingId']
        self.assertEqual(sim.api_followbet_change_status({'followBetSettingId': [str(fid)], 'followBetStatus': ['1']}), {'Status': 1, 'Data': '操作成功'})
        odds = {int(x['BetNo']): float(x['Odds']) for x in sim.api_bet_data({}, {}, 2001)['Data']['OddsDatas']}
        result = sim.place_bet([{'BetNo': 201201, 'BetNoFullName': '冠军 大', 'Odds': odds[201201], 'BetMoney': 100}], account='huiyuan111', game_id=2001)
        self.assertEqual(result['Status'], 1)
        bets = sim._bets()
        self.assertEqual(len(bets), 3)
        source = next(x for x in bets if not x.get('IsFollowBet'))
        copies = [x for x in bets if x.get('IsFollowBet')]
        self.assertEqual(len(copies), 2)
        by_account = {x['Account']: x for x in copies}
        self.assertEqual(by_account['copyone001']['BetMoney'], 12)
        self.assertEqual(by_account['copytwo002']['BetMoney'], 8)
        for copy_bet in copies:
            self.assertEqual(copy_bet['SourceBetId'], source['BetId'])
            self.assertEqual(copy_bet['FollowBetSettingId'], fid)
            self.assertEqual(copy_bet['BetNo'], 201201)
        st = sim._state()
        self.assertEqual(st['balance'], 900.0)
        ledgers = st['agent_followbet_member_accounts']
        self.assertEqual(ledgers['copyone001']['Balance'], 99988.0)
        self.assertEqual(ledgers['copytwo002']['Balance'], 99992.0)
        list_row = sim.api_followbet_list()['Data']['Details'][0]
        self.assertEqual(list_row['MemberBalance'], 199980.0)
        self.assertEqual(list_row['MemberCredit'], 200000.0)

    def test_reverse_orientation_only_mirrors_two_way_bets_and_inactive_or_wrong_game_skip(self):
        self.enable_open_period()
        # create() 不接受覆盖；直接走 save，避免干扰原 CRUD 用例语义。
        payload = self.payload(FollowBetOrientation=2, FollowBetMembers=[{'SystemName': '', 'DispatchRate': 100, 'Info': enc('copyrev001,pw123456,safe001')}])
        r = sim.api_followbet_save(payload, create=True)
        self.assertEqual(r, {'Status': 1, 'Data': ''})
        fid = sim.api_followbet_list()['Data']['Details'][0]['FollowBetSettingId']
        odds = {int(x['BetNo']): float(x['Odds']) for x in sim.api_bet_data({}, {}, 2001)['Data']['OddsDatas']}
        # 未启用不跟。
        sim.place_bet([{'BetNo': 201201, 'Odds': odds[201201], 'BetMoney': 10}], account='huiyuan111', game_id=2001)
        self.assertEqual(len(sim._bets()), 1)
        self.assertEqual(sim.api_followbet_change_status({'followBetSettingId': [str(fid)], 'followBetStatus': ['1']}), {'Status': 1, 'Data': '操作成功'})
        # 两面大 -> 小。
        sim.place_bet([{'BetNo': 201201, 'BetNoFullName': '冠军 大', 'Odds': odds[201201], 'BetMoney': 100}], account='huiyuan111', game_id=2001)
        copies = [x for x in sim._bets() if x.get('IsFollowBet')]
        self.assertEqual(len(copies), 1)
        self.assertEqual(copies[0]['BetNo'], 201202)
        self.assertEqual(copies[0]['BetMoney'], 20)
        # 指定号码不是两面，反跟跳过。
        before = len(sim._bets())
        sim.place_bet([{'BetNo': 201101, 'Odds': odds[201101], 'BetMoney': 100}], account='huiyuan111', game_id=2001)
        self.assertEqual(len(sim._bets()), before + 1)
        self.assertEqual(len([x for x in sim._bets() if x.get('IsFollowBet')]), 1)

    def test_split_bet_within_100_generates_multiple_copies(self):
        """拆单（真实 UI 明示）：copy 单注超会员单注限红时按限红拆多笔，<=100 笔正常生成。"""
        self.enable_open_period()
        payload = self.payload(FollowBetRate=100, FollowBetMembers=[{'SystemName': '', 'DispatchRate': 100, 'Info': enc('splitbot01,pw123456,safe001')}])
        self.assertEqual(sim.api_followbet_save(payload, create=True), {'Status': 1, 'Data': ''})
        fid = sim.api_followbet_list()['Data']['Details'][0]['FollowBetSettingId']
        sim.api_followbet_change_status({'followBetSettingId': [str(fid)], 'followBetStatus': ['1']})
        # 该 copy 会员单注限红 2 元（测试覆盖，推断默认 50000）。
        st = sim._state()
        st['agent_followbet_member_accounts']['splitbot01']['OneBetMax'] = 2.0
        sim._save_json(sim.STATE_FILE, st)
        odds = {int(x['BetNo']): float(x['Odds']) for x in sim.api_bet_data({}, {}, 2001)['Data']['OddsDatas']}
        # source 20 -> copy 20(100% x 100%) -> 拆 10 笔 x 2 元。
        result = sim.place_bet([{'BetNo': 201201, 'BetNoFullName': '冠军 大', 'Odds': odds[201201], 'BetMoney': 20}], account='huiyuan111', game_id=2001)
        self.assertEqual(result['Status'], 1)
        copies = [x for x in sim._bets() if x.get('IsFollowBet') and x.get('Account') == 'splitbot01']
        self.assertEqual(len(copies), 10)
        for c in copies:
            self.assertEqual(c['BetMoney'], 2.0)
            self.assertEqual(c['FollowBetSplitCount'], 10)
        self.assertEqual(round(sum(c['BetMoney'] for c in copies), 2), 20.0)
        src = next(x for x in sim._bets() if not x.get('IsFollowBet'))
        self.assertTrue(all(c['SourceBetId'] == src['BetId'] for c in copies))
        # 余额按总额一次性扣 20。
        self.assertEqual(sim._state()['agent_followbet_member_accounts']['splitbot01']['Balance'], 99980.0)
        self.assertFalse(sim._state()['agent_followbet_member_accounts']['splitbot01']['FollowBetDisabled'])

    def test_split_over_100_disables_member_and_stops_following(self):
        """拆单 >100 笔（真实 UI 明示）：系统判断异常，停止该投注会员跟投功能，后续注单不再跟。"""
        self.enable_open_period()
        payload = self.payload(FollowBetRate=100, FollowBetMembers=[{'SystemName': '', 'DispatchRate': 100, 'Info': enc('splitbot02,pw123456,safe001')}])
        self.assertEqual(sim.api_followbet_save(payload, create=True), {'Status': 1, 'Data': ''})
        fid = sim.api_followbet_list()['Data']['Details'][0]['FollowBetSettingId']
        sim.api_followbet_change_status({'followBetSettingId': [str(fid)], 'followBetStatus': ['1']})
        st = sim._state()
        st['agent_followbet_member_accounts']['splitbot02']['OneBetMax'] = 2.0
        sim._save_json(sim.STATE_FILE, st)
        odds = {int(x['BetNo']): float(x['Odds']) for x in sim.api_bet_data({}, {}, 2001)['Data']['OddsDatas']}
        # source 500 -> copy 500 -> 拆 250 笔 > 100 -> 停止该会员，不生成 copy。
        result = sim.place_bet([{'BetNo': 201201, 'BetNoFullName': '冠军 大', 'Odds': odds[201201], 'BetMoney': 500}], account='huiyuan111', game_id=2001)
        self.assertEqual(result['Status'], 1)
        copies = [x for x in sim._bets() if x.get('IsFollowBet')]
        self.assertEqual(copies, [])
        acc = sim._state()['agent_followbet_member_accounts']['splitbot02']
        self.assertTrue(acc['FollowBetDisabled'])
        self.assertEqual(acc['Balance'], 100000.0)  # 未扣款
        logs = sim._state().get('agent_followbet_logs') or []
        hit = [x for x in logs if '超过100笔' in str(x.get('Description') or '')]
        self.assertTrue(hit, logs[:2])
        # 后续注单（即使小额不超限）也不再跟，因为该会员跟投已被停止。
        before = len(sim._bets())
        sim.place_bet([{'BetNo': 201201, 'BetNoFullName': '冠军 大', 'Odds': odds[201201], 'BetMoney': 10}], account='huiyuan111', game_id=2001)
        new_copies = [x for x in sim._bets()[:len(sim._bets()) - before + 1] if x.get('IsFollowBet')]
        all_copies = [x for x in sim._bets() if x.get('IsFollowBet')]
        self.assertEqual(all_copies, [])

    def test_credential_errors_disable_followbet_for_one_day(self):
        """密码错误 10 次禁用一天、隔日自动解除（真实 UI 明示文案）。"""
        # 登记凭证，wrongpw 不匹配触发验证失败。
        st = sim._state()
        st['followbet_member_credentials'] = {'copyauth01': 'rightpw123'}
        sim._save_json(sim.STATE_FILE, st)
        bad = self.payload(FollowBetMembers=[{'SystemName': '', 'DispatchRate': 100, 'Info': enc('copyauth01,wrongpw,safe001')}])
        for i in range(1, 11):
            r = sim.api_followbet_save(bad, create=True)
            self.assertEqual(r, {'Status': 2, 'Data': '投注会员 1 帐号密码验证失败'}, (i, r))
            rec = sim._state()['agent_followbet_auth']
            self.assertEqual(rec['failures'], i)
        self.assertEqual(sim._state()['agent_followbet_auth']['disabled_date'], time.strftime('%Y-%m-%d'))
        # 禁用期间即使密码正确也拒绝新增/修改。
        good = self.payload(FollowBetMembers=[{'SystemName': '', 'DispatchRate': 100, 'Info': enc('copyauth01,rightpw123,safe001')}])
        r = sim.api_followbet_save(good, create=True)
        self.assertEqual(r, {'Status': 2, 'Data': '跟投功能已禁用，隔日自动解除'})
        # 隔日自动解除：把禁用日期改为昨天后保存成功。
        st = sim._state()
        st['agent_followbet_auth']['disabled_date'] = '2000-01-01'
        sim._save_json(sim.STATE_FILE, st)
        r = sim.api_followbet_save(good, create=True)
        self.assertEqual(r, {'Status': 1, 'Data': ''})
        # 成功后计数已清零。
        self.assertEqual(sim._state()['agent_followbet_auth']['failures'], 0)

    def test_level3_agent_target_listens_to_downline_members(self):
        """层级 target（推断）：target 为 level3 代理时监听其下级会员注单；非下级不触发。"""
        self.enable_open_period()
        rows = sim._agent_account_rows()
        lv3 = next(x for x in rows if int(x.get('MemberLevel') or 0) == 3 and int(x.get('MemberId') or 0) == 4329962)
        child = {
            'MemberId': 4331001, 'ParentId': 4329962, 'ParentLevel': 3, 'MoneyType': 1,
            'Account': 'lv3member01', 'CustomAccount': '', 'IsCustomAccount': False,
            'Nickname': '三级下线', 'AccountMemo': '', 'MemberLevel': 11,
            'Amount': 100000, 'Balance': 100000, 'TotalHoldRate': 0,
            'IsDisabled': False, 'IsPaused': False, 'IsLocked': False, 'IsOnline': False,
            'IsBindingIp': False, 'IsBindingOtp': False, 'IsSafeCode': False,
            'IsCanDelete': True, 'IsCanSaveDraw': False,
            'ReturnWaterDone': True, 'OtpDone': True, 'CustomDone': True,
            'CreatedTime': '2026-12-09 01:00:00', 'UpdatedTime': '2026-12-09 01:00:00',
        }
        rows.append(child)
        sim._agent_account_save(rows)
        # target = level3 代理 4329962。
        payload = self.payload(FollowBetTargetIds=[4329962], FollowBetMembers=[{'SystemName': '', 'DispatchRate': 100, 'Info': enc('lv3bot01,pw123456,safe001')}])
        self.assertEqual(sim.api_followbet_save(payload, create=True), {'Status': 1, 'Data': ''})
        fid = sim.api_followbet_list()['Data']['Details'][0]['FollowBetSettingId']
        sim.api_followbet_change_status({'followBetSettingId': [str(fid)], 'followBetStatus': ['1']})
        odds = {int(x['BetNo']): float(x['Odds']) for x in sim.api_bet_data({}, {}, 2001)['Data']['OddsDatas']}
        # level3 下级会员注单触发跟投。
        sim.place_bet([{'BetNo': 201201, 'BetNoFullName': '冠军 大', 'Odds': odds[201201], 'BetMoney': 100}], account='lv3member01', game_id=2001)
        copies = [x for x in sim._bets() if x.get('IsFollowBet')]
        self.assertEqual(len(copies), 1)
        self.assertEqual(copies[0]['FollowBetSourceAccount'], 'lv3member01')
        # huiyuan111 是 level2 直属，不是该 level3 下级，不触发。
        sim.place_bet([{'BetNo': 201201, 'BetNoFullName': '冠军 大', 'Odds': odds[201201], 'BetMoney': 100}], account='huiyuan111', game_id=2001)
        copies = [x for x in sim._bets() if x.get('IsFollowBet')]
        self.assertEqual(len(copies), 1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
