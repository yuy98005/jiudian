#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""RIZ-1491 公告分级可见：按 9 级 + 会员逐级勾选、显示次序、有效与读取口径。"""
import copy
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'shared'))

import daxin_test_isolation  # noqa: F401
import sim  # noqa: E402


def _notice(nid, order=0, used=True, operator=False, lv=(), member=False, created=None):
    row = {
        'NoticeId': nid,
        'CreatedTime': created or ('2026-01-%02d 12:00:00' % (nid % 28 + 1)),
        'NoticeContent': 'RIZ-1491 synthetic notice %d' % nid,
        'IsUsed': used,
        'ShowOrder': order,
        'IsOperatorEnabled': operator,
        'IsMemberEnabled': member,
    }
    for i in range(1, 10):
        row['IsLv%dEnabled' % i] = i in lv
    return row


NOTICES = [
    _notice(10, operator=True, lv=(1,)),
    _notice(11, lv=(2,)),
    _notice(12, lv=(9,)),
    _notice(13, member=True),
    _notice(14, used=False, lv=(1,), member=True),
    _notice(9, order=5, operator=True, lv=(1,)),
]


class NoticeVisibilityTest(unittest.TestCase):
    def setUp(self):
        st = sim._state()
        st['agent_notices'] = copy.deepcopy(NOTICES)
        st['agent_notice_write_enabled'] = False
        sim._save_json(sim.STATE_FILE, st)

    def c(self, nid):
        return 'RIZ-1491 synthetic notice %d' % nid

    def contents(self, details):
        return [row['NoticeContent'] for row in details]

    def latest(self, audience, level=None, limit=10):
        query = {'DataLimit': [str(limit)]}
        return self.contents(sim.api_latest_notices(query, audience, level)['Data']['Details'])

    def test_each_agent_level_sees_only_its_own_checkbox(self):
        self.assertEqual(self.latest('agent', 2), [self.c(9), self.c(10)])
        self.assertEqual(self.latest('agent', 3), [self.c(11)])
        self.assertEqual(self.latest('agent', 4), [])
        self.assertEqual(self.latest('agent', 9), [])
        self.assertEqual(self.latest('agent', 10), [self.c(12)])
        # 缺省层级沿用本地一级代理 persona，保持既有行为。
        self.assertEqual(self.latest('agent'), [self.c(9), self.c(10)])
        self.assertEqual(self.latest('agent', None), [self.c(9), self.c(10)])

    def test_member_and_company_use_their_own_columns(self):
        self.assertEqual(self.latest('member'), [self.c(13)])
        self.assertEqual(self.latest('h5'), [self.c(13)])
        self.assertEqual(self.latest('admin'), [self.c(9), self.c(10)])
        self.assertEqual(self.latest('company'), [self.c(9), self.c(10)])

    def test_show_order_then_notice_id_and_disabled_hidden(self):
        # ShowOrder=5 的 9 号排最前，其余同次序按编号倒序。
        self.assertEqual(self.latest('agent', 2), [self.c(9), self.c(10)])
        self.assertNotIn(self.c(14), self.latest('agent', 2))
        self.assertNotIn(self.c(14), self.latest('member'))
        self.assertEqual(self.latest('member', limit=1), [self.c(13)])

    def test_update_data_respects_level_filter(self):
        begin = {'BeginTime': ['2000-01-01 00:00:00']}
        lv1 = sim.api_notice_update(begin, 'agent', 2)['Data']['Details']
        lv2 = sim.api_notice_update(begin, 'agent', 3)['Data']['Details']
        member = sim.api_notice_update(begin, 'member', 11)['Data']['Details']
        self.assertEqual(self.contents(lv1), [self.c(9), self.c(10)])
        self.assertEqual(self.contents(lv2), [self.c(11)])
        self.assertEqual(self.contents(member), [self.c(13)])
        self.assertEqual(sim.api_notice_update({}, 'agent', 2)['Data']['Details'], [])

    def test_handle_route_reads_session_account_level(self):
        st = sim._state()
        accounts = list(st.get('agent_accounts') or [])
        accounts.extend([
            {'MemberId': 9001491, 'ParentId': 4327465, 'ParentLevel': 2, 'MemberLevel': 2,
             'Account': 'riz1491lv1', 'CustomAccount': 'riz1491lv1', 'IsDisabled': False, 'IsLocked': False},
            {'MemberId': 9001492, 'ParentId': 4327465, 'ParentLevel': 2, 'MemberLevel': 3,
             'Account': 'riz1491lv2', 'CustomAccount': 'riz1491lv2', 'IsDisabled': False, 'IsLocked': False},
        ])
        st['agent_accounts'] = accounts
        sim._save_json(sim.STATE_FILE, st)

        def via_handle(mid=None):
            query = {'DataLimit': ['10']}
            if mid:
                query['_local_memberid'] = [str(mid)]
            return self.contents(sim.handle('/Notice/GetLatestNotices', query, {}, end='agent')['Data']['Details'])

        self.assertEqual(via_handle(9001491), [self.c(9), self.c(10)])
        self.assertEqual(via_handle(9001492), [self.c(11)])
        # 无会话时保持一级代理默认口径。
        self.assertEqual(via_handle(), [self.c(9), self.c(10)])

    def test_admin_notice_page_size_preserves_order_across_pages(self):
        full = sim.handle('/Notice/GetNoticeList', {}, {}, end='admin')['Data']
        self.assertEqual(full['PageSize'], 30)
        rows = []
        pages = (len(NOTICES) + 1) // 2
        for index in range(1, pages + 1):
            query = {'pageindex': [str(index)], 'pagesize': ['2']}
            page = sim.handle('/Notice/GetNoticeList', query, {}, end='admin')['Data']
            self.assertEqual((page['PageSize'], page['PageCount']), (2, pages))
            self.assertEqual(page['RecordCount'], len(NOTICES))
            self.assertLessEqual(len(page['Details']), 2)
            rows.extend(page['Details'])
        self.assertEqual(rows, full['Details'])

    def test_shared_notice_fixture_separates_audience_reads_and_management_pages(self):
        all_levels = tuple(range(1, 10))
        state = sim._state()
        state['agent_notices'] = [
            _notice(101, order=9, operator=True, lv=(1,)),
            _notice(102, order=3, lv=(2,)),
            _notice(103, order=3, lv=(7,), member=True),
            _notice(104, order=3, lv=(1, 2, 5)),
            _notice(105, order=3, operator=True, lv=(3,)),
            _notice(106, order=3, operator=True, lv=all_levels, member=True),
            _notice(107, order=3, lv=(1, 8, 9)),
            _notice(108, order=3, operator=True, lv=(4,), member=True),
            _notice(109, order=3, lv=(2, 6, 9)),
            _notice(110, order=9, used=False, operator=True, lv=all_levels, member=True),
            _notice(111, order=3),
        ]
        state['agent_accounts'] = [
            {'MemberId': 9100000 + level, 'ParentId': 0, 'MemberLevel': level + 1}
            for level in all_levels
        ]
        sim._save_json(sim.STATE_FILE, state)

        expected_by_level = {
            1: [101, 107, 106, 104],
            2: [109, 106, 104, 102],
            3: [106, 105],
            4: [108, 106],
            5: [106, 104],
            6: [109, 106],
            7: [106, 103],
            8: [107, 106],
            9: [109, 107, 106],
        }
        audiences = [('agent', level, ids) for level, ids in expected_by_level.items()]
        audiences.extend([
            ('admin', None, [101, 108, 106, 105]),
            ('member', None, [108, 106, 103]),
            ('h5', None, [108, 106, 103]),
        ])
        for end, level, ids in audiences:
            with self.subTest(end=end, level=level):
                session = {'_local_memberid': [str(9100000 + level)]} if level else {}
                expected = [self.c(notice_id) for notice_id in ids]
                for limit in (2, 20):
                    query = dict(session, DataLimit=[str(limit)])
                    latest = sim.handle('/Notice/GetLatestNotices', query, {}, end=end)
                    self.assertEqual(latest['Status'], 1)
                    self.assertEqual(self.contents(latest['Data']['Details']), expected[:limit])

                query = dict(session, BeginTime=['2025-12-31 23:59:59'])
                update = sim.handle('/Notice/GetUpdateData', query, {}, end=end)
                self.assertEqual(update['Status'], 1)
                self.assertEqual(update['Data']['RecordCount'], len(expected))
                self.assertEqual(self.contents(update['Data']['Details']), expected)

        # The management route pages through the full list, including disabled rows.
        pages = ([110, 101, 111, 109], [108, 107, 106, 105], [104, 103, 102])
        for index, ids in enumerate(pages, 1):
            with self.subTest(page=index):
                query = {'PageIndex': [str(index)], 'PageSize': ['4']}
                response = sim.handle('/Notice/GetNoticeList', query, {}, end='admin')
                self.assertEqual(response['Status'], 1)
                page = response['Data']
                self.assertEqual((page['PageIndex'], page['PageSize']), (index, 4))
                self.assertEqual((page['RecordCount'], page['PageCount']), (11, 3))
                self.assertEqual([row['NoticeId'] for row in page['Details']], ids)

    def test_admin_end_manages_notices_agent_end_stays_gated(self):
        denied = {'Status': 2, 'Data': '对不起，您没有操作权限。'}
        self.assertEqual(sim.handle('/Notice/GetNoticeList', {}, {}, end='agent'), denied)
        admin_list = sim.handle('/Notice/GetNoticeList', {}, {}, end='admin')
        self.assertEqual(admin_list['Status'], 1)
        self.assertEqual(admin_list['Data']['RecordCount'], len(NOTICES))

        payload = {'data': [json.dumps({
            'NoticeId': 11, 'NoticeContent': 'RIZ-1491 synthetic notice 11 已改',
            'ShowOrder': '7', 'IsUsed': 'true', 'IsOperatorEnabled': '',
            'IsLv1Enabled': '', 'IsLv2Enabled': 'true', 'IsMemberEnabled': '',
        }, ensure_ascii=False)]}
        self.assertEqual(sim.api_agent_notice_save(payload, create=False, end='agent'),
                         {'Status': 2, 'Data': '未授权的操作'})
        self.assertEqual(sim.handle('/Notice/UpdateNoticeData', {}, payload, end='admin'),
                         {'Status': 1, 'Data': '保存成功'})
        saved = next(x for x in sim._agent_notice_rows() if int(x['NoticeId']) == 11)
        self.assertTrue(saved['IsLv2Enabled'])
        self.assertFalse(saved['IsLv1Enabled'])
        self.assertFalse(saved['IsMemberEnabled'])
        self.assertEqual(saved['ShowOrder'], 7)
        self.assertEqual(self.latest('agent', 2), [self.c(9), self.c(10)])
        self.assertEqual(self.latest('agent', 3), ['RIZ-1491 synthetic notice 11 已改'])
        # 保存后会员与一级代理都读不到，只对二级代理可见。
        self.assertEqual(self.latest('member'), [self.c(13)])


if __name__ == '__main__':
    unittest.main(verbosity=2)
