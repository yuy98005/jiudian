#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""F7：代理端写操作安全码两段式统一复现。

契约依据（前端审计，非真实站逐端点写证据）：
- shell/game 端 G.post 全局处理 Status=8 → SetUserSafePassword 弹窗（需 fn 回调）；
- Status=7 由各写操作调用点 success 分支自行处理 → usesafepassword 弹窗重试；
- 44 个写端点的前端调用点带 InfoS/Infos + fn + Status==7 处理，属 gated；
- FollowBet/绑定IP/改密/自定义账号/Monitor/Period/Stat 等端点前端无此处理，不加守卫。
"""
import copy, json, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'shared'))
import daxin_test_isolation  # noqa: F401
import sim
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding


def enc(text):
    with open(os.path.join(sim.BASE, 'local_rsa_private.pem'), 'rb') as f:
        key = serialization.load_pem_private_key(f.read(), password=None).public_key()
    return key.encrypt(text.encode('utf-8'), padding.PKCS1v15()).hex().upper()


MAIN = 4327465


def seed_main_safe(set_hash=True):
    row = sim._agent_account_find(MAIN)
    row['IsSafeCode'] = True
    row['SafeCodeSkipped'] = False
    if set_hash:
        row['SafeCodeHash'] = sim._hash_local_password('safe123')
    else:
        row.pop('SafeCodeHash', None)
    sim._agent_account_replace(row)
    return row


class AgentSafeCodeF7Test(unittest.TestCase):
    def setUp(self):
        self.state0 = copy.deepcopy(sim._state())
        seed_main_safe(set_hash=True)

    def tearDown(self):
        sim._save_json(sim.STATE_FILE, self.state0)

    def test_auto_reduce_save_validates_then_persists_after_safe_code(self):
        path = '/SettingSubCompanyOddsReduce/UpdateSubCompanySettingOddsReduce'
        query = {'_local_memberid': [str(MAIN)]}
        before = sim.api_subcompany_odds_reduce(query, 2001)['Data']
        payload = dict(before, SyncGameIds=['2002'], IsEnabled='1')
        payload['Main'][0]['OddsReduce'] = '0.035'

        def save(data, code=None):
            body = {'Data': [json.dumps(data)]}
            if code is not None:
                body['InfoS'] = [enc(code)]
            return sim.handle(path, query, body, game_id=2001, end='agent')['Status']

        self.assertEqual(save(payload), 7)
        self.assertEqual(save(payload, 'wrong'), 2)
        self.assertEqual(save(dict(payload, SyncGameIds=['2202']), 'safe123'), 2)
        self.assertEqual(sim.api_subcompany_odds_reduce(query, 2001)['Data']['Main'][0]['OddsReduce'], 0.03)
        self.assertEqual(save(payload, 'safe123'), 1)
        for gid in (2001, 2002):
            data = sim.api_subcompany_odds_reduce(query, gid)['Data']
            self.assertEqual(data['IsEnabled'], 1)
            self.assertEqual(data['Main'][0]['OddsReduce'], 0.035)
        self.assertEqual(sim.api_subcompany_odds_reduce(query, 2003)['Data']['Main'][0]['OddsReduce'], 0.03)

    # ---------- 守卫函数本身的统一语义 ----------
    def test_guard_covers_every_gated_endpoint_uniformly(self):
        self.assertEqual(len(sim.AGENT_SAFE_GATED_ENDPOINTS), 45)
        for ep in sorted(sim.AGENT_SAFE_GATED_ENDPOINTS):
            bare = sim.agent_safe_guard_for_path(ep, 'agent', {}, {})
            self.assertEqual(bare, {'Status': 7, 'Data': ''}, ep)
            wrong = sim.agent_safe_guard_for_path(ep, 'agent', {}, {'InfoS': [enc('bad-code')]})
            self.assertEqual(wrong, {'Status': 2, 'Data': '安全设置密码错误'}, ep)
            ok = sim.agent_safe_guard_for_path(ep, 'agent', {}, {'InfoS': [enc('safe123')]})
            self.assertIsNone(ok, ep)
            # 操作员端点使用的 Infos 大小写变体同样生效
            ok2 = sim.agent_safe_guard_for_path(ep, 'agent', {}, {'Infos': [enc('safe123')]})
            self.assertIsNone(ok2, ep + ' Infos-variant')
            # 尾部斜杠不影响命中
            bare2 = sim.agent_safe_guard_for_path(ep + '/', 'agent', {}, {})
            self.assertEqual(bare2, {'Status': 7, 'Data': ''}, ep + '/')

    def test_guard_not_applied_to_contract_ungated_endpoints(self):
        ungated = [
            '/Member/ChangePassword', '/Member/SetCustomAccount', '/Member/SetSafeCode',
            '/Member/SkipSafeCode', '/Member/AddMemberBindingIps', '/Member/DeleteMemberBindingIp',
            '/Member/BindGaOtpCode', '/Member/SkipOtp', '/Member/Logout',
            '/FollowBet/AddFollowBetSetting', '/FollowBet/UpdateFollowBetSetting',
            '/FollowBet/DeleteFollowBetSetting', '/FollowBet/ChangeStatus',
            '/Games/SetMemberGameSort', '/Games/UnMemberGameSort',
            '/Monitor/UpdateOdds', '/Monitor/UpdateMultiOdds', '/Monitor/UpdateQuickOdds',
            '/Monitor/UpdateStatus', '/Monitor/UpdateOddsForMultiSubCompany',
            '/Period/FastOpen', '/Period/FastClose',
            '/SettingSell/UpdateOneSettingSell', '/SettingExtra/SetSafePassword',
            '/Stat/CancelCompanyOuterBet', '/Stat/ReSetOutgoingData', '/Stat/UpdateCompanyOuterBet',
        ]
        for ep in ungated:
            self.assertIsNone(sim.agent_safe_guard_for_path(ep, 'agent', {}, {}), ep)

    def test_guard_only_applies_to_agent_end(self):
        # 共享路径在会员端不得触发代理安全码状态机（会员端无此前端契约证据）。
        self.assertIsNone(sim.agent_safe_guard_for_path('/Member/LockMember', 'member', {}, {}))
        self.assertIsNone(sim.agent_safe_guard_for_path('/Member/CreateMember', 'frontend', {}, {}))

    # ---------- 调度层端到端：代表性端点家族 ----------
    def test_dispatch_member_status_write_two_stage(self):
        body = {'MemberId': ['4329962'], 'GameId': ['2001']}
        r = sim.handle('/Member/LockMember', {}, dict(body), game_id=2001, end='agent')
        self.assertEqual(r, {'Status': 7, 'Data': ''})
        self.assertFalse(sim._agent_account_find(4329962)['IsLocked'])
        r = sim.handle('/Member/LockMember', {}, dict(body, InfoS=[enc('wrong')]), game_id=2001, end='agent')
        self.assertEqual(r, {'Status': 2, 'Data': '安全设置密码错误'})
        self.assertFalse(sim._agent_account_find(4329962)['IsLocked'])
        r = sim.handle('/Member/LockMember', {}, dict(body, InfoS=[enc('safe123')]), game_id=2001, end='agent')
        self.assertEqual(r, {'Status': 1, 'Data': None})
        self.assertTrue(sim._agent_account_find(4329962)['IsLocked'])

    def test_dispatch_member_setting_write_requires_safe_code(self):
        # UpdateMemberSetting 真实证据即 Status 7→1；本地调度层必须一致复现。
        body = {'Data': [json.dumps({'MemberId': 4329962, 'Nickname': 'f7改', 'AccountMemo': ''}, ensure_ascii=False)]}
        query = {'_local_memberid': [str(MAIN)]}
        r = sim.handle('/Member/UpdateMemberSetting', query, dict(body), game_id=2001, end='agent')
        self.assertEqual(r, {'Status': 7, 'Data': ''})
        self.assertNotEqual(sim._agent_account_find(4329962).get('Nickname'), 'f7改')
        r = sim.handle('/Member/UpdateMemberSetting', query, dict(body, InfoS=[enc('safe123')]), game_id=2001, end='agent')
        self.assertEqual(r['Status'], 1, r)

    def test_dispatch_notice_and_subcompany_families(self):
        # Notice：主号无 NotifyUpdate 权限时，守卫(7)必须先于权限拒绝(2 未授权)出现。
        notice = {'data': [json.dumps({'NoticeContent': 'x', 'CompanyIds': '1'})]}
        r = sim.handle('/Notice/CreateNoticeData', {}, dict(notice), game_id=2001, end='agent')
        self.assertEqual(r, {'Status': 7, 'Data': ''})
        sub = {'SystemName': ['f7子分公司'], 'SafeCode': ['1234'], 'SafeCodeType': ['1']}
        r = sim.handle('/SubCompany/CreateSubCompany', {}, dict(sub), game_id=2001, end='agent')
        self.assertEqual(r, {'Status': 7, 'Data': ''})

    def test_dispatch_setting_static_endpoint_guarded_before_fallback(self):
        # 无动态业务实现的设置端点：守卫失败时返回 7/8/2，绝不漏到静态假成功。
        r = sim.handle('/SettingBasic/UpdateBasicSetting', {}, {'Data': ['{}']}, game_id=2001, end='agent')
        self.assertEqual(r, {'Status': 7, 'Data': ''})
        r = sim.handle('/SettingOddsWater/UpdateSettingOdds', {}, {'Data': ['{}']}, game_id=2001, end='agent')
        self.assertEqual(r, {'Status': 7, 'Data': ''})
        # 正确安全码后放行进入分发（无动态实现则回退 None，由 server 落静态 mock）。
        r = sim.handle('/SettingBasic/UpdateBasicSetting', {}, {'Data': ['{}'], 'InfoS': [enc('safe123')]}, game_id=2001, end='agent')
        self.assertNotEqual((r or {}).get('Status'), 7)
        self.assertNotEqual((r or {}).get('Status'), 8)

    def test_dispatch_operator_write_two_stage(self):
        rows = sim._operator_rows()
        mid = str(rows[-1]['MemberId'])
        body = {'memberid': [mid]}
        r = sim.handle('/Operator/DisableOperator', {}, dict(body), game_id=2001, end='agent')
        self.assertEqual(r, {'Status': 7, 'Data': ''})
        # 前端 operator.list.js 使用 Infos 键名
        r = sim.handle('/Operator/DisableOperator', {}, dict(body, Infos=[enc('safe123')]), game_id=2001, end='agent')
        self.assertEqual((r or {}).get('Status') in (1, 2), True)  # 通过守卫后进入业务（存在与否由业务决定）
        self.assertNotEqual((r or {}).get('Data'), '安全设置密码错误')

    # ---------- 状态机：未设置→8、跳过→放行、设置后→7 ----------
    def test_state_machine_eight_skip_seven_flow(self):
        row = seed_main_safe(set_hash=False)
        row['IsSafeCode'] = False
        row['SafeCodeSkipped'] = False
        sim._agent_account_replace(row)
        body = {'MemberId': ['4329962'], 'GameId': ['2001']}
        r = sim.handle('/Member/LockMember', {}, dict(body), game_id=2001, end='agent')
        self.assertEqual(r, {'Status': 8, 'Data': ''})
        # 略过后所有 gated 端点放行
        sim.handle('/Member/SkipSafeCode', {}, {}, end='agent')
        r = sim.handle('/Member/LockMember', {}, dict(body), game_id=2001, end='agent')
        self.assertEqual(r, {'Status': 1, 'Data': None})
        r = sim.handle('/Notice/CreateNoticeData', {}, {'data': ['{}']}, game_id=2001, end='agent')
        self.assertNotEqual((r or {}).get('Status'), 8)
        # 恢复未跳过并设置安全码后回到 7
        row = sim._agent_account_find(MAIN)
        row['SafeCodeSkipped'] = False
        row['IsSafeCode'] = False
        row.pop('SafeCodeHash', None)
        sim._agent_account_replace(row)
        sim.handle('/Member/SetSafeCode', {}, {'InfoS': [enc('newsafe1')]}, end='agent')
        sim.handle('/Member/ResumeLockedMember', {}, {'MemberId': ['4329962'], 'GameId': ['2001'], 'InfoS': [enc('newsafe1')]}, game_id=2001, end='agent')
        r = sim.handle('/Member/LockMember', {}, dict(body), game_id=2001, end='agent')
        self.assertEqual(r, {'Status': 7, 'Data': ''})

    def test_skip_does_not_bypass_after_code_set(self):
        # 已设置安全码的账号不存在"略过"语义：即使状态被异常置为 skipped 也仍要安全码。
        row = seed_main_safe(set_hash=True)
        row['SafeCodeSkipped'] = True
        sim._agent_account_replace(row)
        r = sim.handle('/Member/LockMember', {}, {'MemberId': ['4329962'], 'GameId': ['2001']}, game_id=2001, end='agent')
        self.assertEqual(r, {'Status': 7, 'Data': ''})

    # ---------- 非 gated 端点回归保护 ----------
    def test_ungated_writes_pass_without_infos(self):
        r = sim.handle('/FollowBet/ChangeStatus', {}, {'FollowBetSettingId': ['1'], 'Status': ['1']}, game_id=2001, end='agent')
        self.assertNotEqual((r or {}).get('Status'), 7)
        self.assertNotEqual((r or {}).get('Status'), 8)
        r = sim.handle('/Member/ChangePassword', {}, {'Info': [enc('pw123456,pw654321')]}, end='agent')
        self.assertEqual(r, {'Status': 1, 'Data': None})


if __name__ == '__main__':
    unittest.main()
