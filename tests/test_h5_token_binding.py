#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""H5 Global.TOKEN 会话绑定：随机、跨会话更换、登出失效。"""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'shared'))
import daxin_test_isolation  # noqa: F401
import sim


class H5TokenBindingTest(unittest.TestCase):
    def test_token_random_per_session(self):
        row = sim._agent_account_by_login('huiyuan1111')
        mid = row['MemberId']
        sid1 = sim.session_create(mid)
        t1 = sim.h5_session_token(mid)
        self.assertEqual(len(t1), 224)
        self.assertTrue(all(c in '0123456789ABCDEF' for c in t1), '应为大写 hex')
        sim.session_revoke(sid1)
        sid2 = sim.session_create(mid)
        t2 = sim.h5_session_token(mid)
        self.assertNotEqual(t1, t2, '跨会话 token 必须随机更换')

    def test_no_session_fallback_is_deterministic_shape(self):
        row = sim._agent_account_by_login('huiyuan1111')
        mid = row['MemberId']
        sid = sim.session_create(mid)
        sim.session_revoke(sid)
        t = sim.h5_session_token(mid)
        self.assertEqual(len(t), 224)
        # 无会话回退值不含真实随机性，仅为登录前形状
        self.assertEqual(t, sim.h5_session_token(mid))

    def test_token_dies_with_session(self):
        row = sim._agent_account_by_login('huiyuan1111')
        mid = row['MemberId']
        sid = sim.session_create(mid)
        t1 = sim.h5_session_token(mid)
        sim.session_revoke(sid)
        t2 = sim.h5_session_token(mid)
        self.assertNotEqual(t1, t2, '会话撤销后不得再返回该会话 token')


if __name__ == '__main__':
    unittest.main()
