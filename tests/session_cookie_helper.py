# -*- coding: utf-8 -*-
"""测试用签名会话 cookie。会员端用 huiyuan1111，代理端用 zzkk688888。"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'shared'))
import entry_security, sim


def session_cookie(end):
    acct = 'huiyuan1111' if end == 'member' else 'zzkk688888'
    row = sim._agent_account_by_login(acct)
    sid = sim.session_create(row['MemberId'])
    return 'daxin_agent_memberid=' + str(entry_security.issue_member_session(row['MemberId'], sid))
