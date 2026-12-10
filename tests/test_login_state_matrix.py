import sys, os, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import daxin_test_isolation  # noqa: F401
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'shared'))
import sim
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding


def enc(text):
    key = serialization.load_pem_private_key(
        open(os.path.join(sim.BASE, 'local_rsa_private.pem'), 'rb').read(), password=None).public_key()
    return key.encrypt(text.encode(), padding.PKCS1v15()).hex().upper()


PWD_ERR = '您输入的用户名或密码不正确，请检查'


def pc(account, pwd):
    return sim.api_agent_do_login({}, {'Info': enc('%s,%s' % (account, pwd))})


def h5(account, pwd):
    return sim.api_h5_do_login({}, {'Info': enc('%s,%s' % (account, pwd))})


class LoginStateMatrixTest(unittest.TestCase):
    """登录状态矩阵：PC(代理+会员共用 /Member/DoLogin) × H5，错误文案逐字对齐真实证据。"""

    def setUp(self):
        # 复原 huiyuan111 状态，避免用例间污染
        row = sim._agent_account_find(4327489)
        row['IsDisabled'] = False
        row['IsLocked'] = False
        sim._agent_account_replace(row)

    def test_wrong_password_both_ends(self):
        for fn in (pc, h5):
            r = fn('zzkk688888' if fn is pc else 'huiyuan1111', 'wrongpass')
            self.assertEqual(r, {'Status': 2, 'Data': PWD_ERR}, fn.__name__)
            self.assertNotIn('_local_memberid', r)

    def test_unknown_account_same_text_anti_enumeration(self):
        for fn in (pc, h5):
            r = fn('no_such_account_zz', 'x')
            self.assertEqual(r['Data'], PWD_ERR, fn.__name__)

    def test_disabled_account_real_text(self):
        row = sim._agent_account_find(4327489)
        row['IsDisabled'] = True
        sim._agent_account_replace(row)
        for fn in (pc, h5):
            r = fn('huiyuan1111', 'x')
            self.assertEqual(r['Data'], '您的账号已经被禁用', fn.__name__)  # 真实证据逐字

    def test_locked_account_real_text(self):
        row = sim._agent_account_find(4327489)
        row['IsLocked'] = True
        sim._agent_account_replace(row)
        for fn in (pc, h5):
            r = fn('huiyuan1111', 'x')
            self.assertEqual(r['Data'], '您的账号已经被锁定', fn.__name__)  # 真实证据逐字

    def test_bad_encryption(self):
        for fn in (pc, h5):
            r = fn.__name__ and sim.api_agent_do_login({}, {'Info': 'not-valid-hex'}) if fn is pc else sim.api_h5_do_login({}, {'Info': 'not-valid-hex'})
            self.assertEqual(r, {'Status': 2, 'Data': '加密参数错误'}, fn.__name__)

    def test_water_incomplete_blocked(self):
        # 拦截语义：MemberLevel>=3（下线代理/会员）退水未完成时拒绝登录；
        # level-2 主代理豁免（树顶的退水由公司侧完成，不是本校验对象）。
        # ut72000007(lv3, waterdone=False)有 hash 无法演示登录，改用 lv11 会员构造。
        row = sim._agent_account_find(4327489)
        row['ReturnWaterDone'] = False
        sim._agent_account_replace(row)
        try:
            for fn in (pc, h5):
                r = fn('huiyuan1111', 'x')
                self.assertEqual(r['Data'], '您的初始设置未完成，请联系上级', fn.__name__)
        finally:
            row['ReturnWaterDone'] = True
            sim._agent_account_replace(row)
        # level-2 主代理不受此校验（登录成功）
        row2 = sim._agent_account_find(4327465)
        row2['ReturnWaterDone'] = False
        sim._agent_account_replace(row2)
        try:
            r = pc('zzk688', 'x')
            self.assertEqual(r.get('Status'), 1, 'level-2 主代理应豁免退水校验')
        finally:
            row2['ReturnWaterDone'] = True
            sim._agent_account_replace(row2)

    def test_valid_demo_login_success(self):
        r = pc('zzk688', 'x')
        self.assertEqual(r.get('Status'), 1)
        self.assertIn('_local_memberid', r)
        r2 = h5('huiyuan111', 'x')
        self.assertEqual(r2.get('Status'), 1)

    def test_h5_rejects_agent_account(self):
        # H5 只接受 level 11 会员；代理账号登 H5 按密码错误处理（不泄露账号类型）
        r = h5('zzk688', 'x')
        self.assertEqual(r['Data'], PWD_ERR)

    def test_speed_token_invalid_rejected(self):
        r = sim.api_agent_do_login({'Token': ['INVALIDTOKEN']}, {'Info': enc('zzk688,x'), 'Token': 'INVALIDTOKEN'})
        self.assertEqual(r['Data'], '登录凭证已失效，请重新进入')


if __name__ == '__main__':
    unittest.main()
