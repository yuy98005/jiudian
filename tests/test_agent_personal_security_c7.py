#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""C7：代理个人资讯、修改密码、安全码设置/校验、安全设置页业务闭环。"""
import copy
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'shared'))
import daxin_test_isolation  # noqa: F401
import sim  # noqa: E402
from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import padding  # noqa: E402


def enc(text):
    key = serialization.load_pem_private_key(open(os.path.join(sim.BASE, 'local_rsa_private.pem'), 'rb').read(), password=None).public_key()
    return key.encrypt(text.encode(), padding.PKCS1v15()).hex().upper()


def post_value(name, value):
    return {name: [value]}


class AgentPersonalIdentityTest(unittest.TestCase):
    def test_info_uses_session_identity_not_pending_account(self):
        accounts = [
            dict(MemberId=101, MemberLevel=2, Account='main', CustomAccount='alias'),
            dict(MemberId=102, MemberLevel=3, Account='pending', CustomDone=False),
            dict(MemberId=103, MemberLevel=11, Account='member'),
        ]
        operators = [
            dict(MemberId=104, Account='operator', OperatorName='desk'),
            dict(MemberId=105, Account='locked', IsLocked=True),
        ]
        with patch.object(sim, '_agent_account_rows', return_value=accounts), \
                patch.object(sim, '_operator_rows', return_value=operators):
            for mid, expected in [(101, 'alias'), (104, 'operator'), (103, None),
                                  (105, None), (999, None), (None, None)]:
                for suffix in ('', '/'):
                    with self.subTest(mid=mid, suffix=suffix):
                        query = {'_local_memberid': [str(mid)]} if mid else {}
                        result = sim.handle('/Member/GetPersonalSettingInfo' + suffix,
                                            query, {}, game_id=2001, end='agent')
                        if expected:
                            self.assertEqual(result['Status'], 1)
                            self.assertEqual(result['Data']['Account'], expected)
                        else:
                            self.assertEqual(result['Status'], 2)
                            self.assertNotIsInstance(result['Data'], dict)


class AgentPersonalSecurityC7Test(unittest.TestCase):
    def setUp(self):
        self.state0 = copy.deepcopy(sim._state())
        # 用例以本地演示主号的公开初始口令/安全码为起点；tearDown 恢复运行前状态。
        row = sim._agent_account_find(4327465)
        row.pop('PasswordHash', None)
        row['IsSafeCode'] = True
        row.pop('SafeCodeHash', None)
        row['SafeCodeSkipped'] = False
        sim._agent_account_replace(row)
        sim.api_agent_member_status_write({'MemberId': ['4329962']}, 'IsLocked', False)

    def tearDown(self):
        sim._save_json(sim.STATE_FILE, self.state0)

    def main_row(self):
        return sim._agent_account_find(4327465)

    def clear_main_safe_code(self):
        row = self.main_row()
        row.pop('SafeCodeHash', None)
        row['IsSafeCode'] = False
        row['SafeCodeSkipped'] = False
        sim._agent_account_replace(row)

    def test_personal_setting_info_real_schema_by_game_type(self):
        expectations = {
            2001: ('Member/GetPersonalSettingInfo.json', 1, 12),
            2102: ('type2/Member/GetPersonalSettingInfo.json', 2, 9),
            2202: ('type3/Member/GetPersonalSettingInfo.json', 3, 19),
            2300: ('type4/Member/GetPersonalSettingInfo.json', 4, 28),
        }
        for gid, (rel, game_type, min_rows) in expectations.items():
            fp = ROOT / 'daxin-agent/mock/data' / rel
            self.assertTrue(fp.exists(), rel)
            obj = json.loads(fp.read_text(encoding='utf-8'))
            data = obj.get('Data') or {}
            self.assertEqual(obj.get('Status'), 1, rel)
            self.assertEqual(data.get('Account'), 'zzkk68888', rel)
            self.assertEqual(data.get('MemberLevel'), 2, rel)
            self.assertEqual(data.get('GameType'), game_type, rel)
            self.assertEqual(data.get('HandicapNames'), 'A,B,C,D,E,F,G,H,I', rel)
            self.assertGreaterEqual(len(data.get('LimitWaters') or []), min_rows, rel)
            first = data['LimitWaters'][0]
            self.assertIn('OneBetMin', first)
            self.assertIn('OneBetMax', first)
            self.assertIn('OneItemMax', first)
            self.assertEqual(len(first.get('WaterSettingList') or []), 9, rel)

    def test_change_password_validates_old_and_rotates_hash(self):
        bad = sim.handle('/Member/ChangePassword', {}, post_value('Info', enc('wrong-old,newpw456')), end='agent')
        self.assertEqual(bad, {'Status': 2, 'Data': '旧密码错误'})
        ok = sim.handle('/Member/ChangePassword', {}, post_value('Info', enc('pw123456,newpw456')), end='agent')
        self.assertEqual(ok, {'Status': 1, 'Data': None})
        row = self.main_row()
        self.assertEqual(row.get('PasswordHash'), sim._hash_local_password('newpw456'))
        self.assertNotIn('newpw456', json.dumps(row, ensure_ascii=False))
        old = sim.handle('/Member/ChangePassword', {}, post_value('Info', enc('pw123456,otherpw')), end='agent')
        self.assertEqual(old['Status'], 2)
        new = sim.handle('/Member/ChangePassword', {}, post_value('Info', enc('newpw456,otherpw')), end='agent')
        self.assertEqual(new, {'Status': 1, 'Data': None})

    def test_safe_code_nonce_set_validate_wrong_and_skip_flow(self):
        nonce_mock = json.loads((ROOT / 'daxin-agent/mock/data/Member/GetSafeCodeNonce.json').read_text(encoding='utf-8'))
        self.assertEqual(nonce_mock, {'Status': 1, 'Data': ''})
        self.assertEqual(sim.handle('/Member/GetSafeCodeNonce', {}, {}, end='agent'), {'Status': 1, 'Data': ''})
        body = {'MemberId': ['4329962'], 'GameId': ['2001']}

        # 主号默认已设置本地演示安全码：裸写第一段必须是真实已证的 Status=7/Data 空串。
        first = sim.handle('/Member/LockMember', {}, dict(body), end='agent')
        self.assertEqual(first, {'Status': 7, 'Data': ''})
        wrong = sim.handle('/Member/LockMember', {}, dict(body, InfoS=[enc('bad-safe')]), end='agent')
        self.assertEqual(wrong, {'Status': 2, 'Data': '安全设置密码错误'})
        self.assertFalse(sim._agent_account_find(4329962)['IsLocked'])
        good = sim.handle('/Member/LockMember', {}, dict(body, InfoS=[enc('safe123')]), end='agent')
        self.assertEqual(good, {'Status': 1, 'Data': None})
        self.assertTrue(sim._agent_account_find(4329962)['IsLocked'])
        sim.api_agent_member_status_write({'MemberId': ['4329962']}, 'IsLocked', False)

        # 清掉安全码后，裸写进入 Status=8；SetSafeCode 成功后又回到 7→1。
        self.clear_main_safe_code()
        need_set = sim.handle('/Member/LockMember', {}, dict(body), end='agent')
        self.assertEqual(need_set, {'Status': 8, 'Data': ''})
        bad_set = sim.handle('/Member/SetSafeCode', {}, {'InfoS': ['bad-hex']}, end='agent')
        self.assertEqual(bad_set, {'Status': 2, 'Data': '加密参数错误'})
        set_ok = sim.handle('/Member/SetSafeCode', {}, {'InfoS': [enc('c7safe456')]}, end='agent')
        self.assertEqual(set_ok, {'Status': 1, 'Data': None})
        row = self.main_row()
        self.assertTrue(row['IsSafeCode'])
        self.assertEqual(row.get('SafeCodeHash'), sim._hash_local_password('c7safe456'))
        self.assertNotIn('c7safe456', json.dumps(row, ensure_ascii=False))
        second = sim.handle('/Member/LockMember', {}, dict(body), end='agent')
        self.assertEqual(second, {'Status': 7, 'Data': ''})
        retry = sim.handle('/Member/LockMember', {}, dict(body, InfoS=[enc('c7safe456')]), end='agent')
        self.assertEqual(retry, {'Status': 1, 'Data': None})
        sim.api_agent_member_status_write({'MemberId': ['4329962']}, 'IsLocked', False)

        # 未设置时选择“略过”：服务端记录跳过，后续写操作不再弹安全码。
        self.clear_main_safe_code()
        self.assertEqual(sim.handle('/Member/SkipSafeCode', {}, {}, end='agent'), {'Status': 1, 'Data': None})
        skipped = sim.handle('/Member/LockMember', {}, dict(body), end='agent')
        self.assertEqual(skipped, {'Status': 1, 'Data': None})
        sim.api_agent_member_status_write({'MemberId': ['4329962']}, 'IsLocked', False)

    def test_reset_safe_code_requires_current_user_safe_code_and_clears_target(self):
        target = sim._agent_account_find(4329962)
        target['IsSafeCode'] = True
        target['SafeCodeHash'] = sim._hash_local_password('target-safe')
        sim._agent_account_replace(target)
        body = {'memberId': ['4329962']}
        first = sim.handle('/Member/ResetSafeCode/', {}, dict(body), end='agent')
        self.assertEqual(first, {'Status': 7, 'Data': ''})
        self.assertTrue(sim._agent_account_find(4329962)['IsSafeCode'])
        wrong = sim.handle('/Member/ResetSafeCode/', {}, dict(body, InfoS=[enc('bad-safe')]), end='agent')
        self.assertEqual(wrong, {'Status': 2, 'Data': '安全设置密码错误'})
        self.assertTrue(sim._agent_account_find(4329962)['IsSafeCode'])
        ok = sim.handle('/Member/ResetSafeCode/', {}, dict(body, InfoS=[enc('safe123')]), end='agent')
        self.assertEqual(ok, {'Status': 1, 'Data': None})
        target = sim._agent_account_find(4329962)
        self.assertFalse(target['IsSafeCode'])
        self.assertNotIn('SafeCodeHash', target)

    def test_safe_payload_supports_frontend_nonce_concatenation_inference(self):
        # 真实 GetSafeCodeNonce 证据为空串；非空 nonce 的 ",N:" 拼接只来自前端代码契约。
        self.assertEqual(sim._decrypt_safe_code_value(enc('safe%20abc,N:nonce-1')), 'safe abc')
        self.assertEqual(sim._decrypt_safe_code_value(enc('safeabc')), 'safeabc')

    def test_security_info_and_binding_ip_agent_http_semantics(self):
        sec = sim.handle('/Member/GetMemberSecurityInfo', {}, {}, end='agent')
        self.assertEqual(sec, {'Status': 1, 'Data': {'IsBindingOtp': False}})
        sim._save_json(sim.STATE_FILE, dict(sim._state(), binding_ips=[]))
        add = sim.handle('/Member/AddMemberBindingIps', {}, {'BindingIps': ['1.1.1.1,2.2.2.2']}, end='agent')
        self.assertEqual(add, {'Status': 1, 'Data': '保存成功'})
        got = sim.handle('/Member/GetMemberBindingIp', {}, {}, end='agent')
        self.assertEqual(got['Data']['BindIp'], ['1.1.1.1', '2.2.2.2'])
        bad = sim.handle('/Member/AddMemberBindingIps', {}, {'BindingIps': ['not-an-ip']}, end='agent')
        self.assertEqual(bad, {'Status': 2, 'Data': 'IP格式错误'})
        delete = sim.handle('/Member/DeleteMemberBindingIp', {}, {'BindingIp': ['1.1.1.1']}, end='agent')
        self.assertEqual(delete, {'Status': 1, 'Data': '保存成功'})
        got = sim.handle('/Member/GetMemberBindingIp', {}, {}, end='agent')
        self.assertEqual(got['Data']['BindIp'], ['2.2.2.2'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
