#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""代理端公告写操作闭环：新增、详情、修改、删除及会员端联动。"""
import copy
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'shared'))

import daxin_test_isolation  # noqa: F401
import sim  # noqa: E402


class AgentNoticeWriteFlowTest(unittest.TestCase):
    def setUp(self):
        with open(sim.STATE_FILE, 'rb') as f:
            self._state_bytes = f.read()
        st = sim._state()
        st.pop('agent_notices', None)
        st['agent_notice_write_enabled'] = True  # 单测显式模拟授权上下文；默认 persona 仍是未授权
        sim._save_json(sim.STATE_FILE, st)

    def tearDown(self):
        tmp = sim.STATE_FILE + '.restoretmp'
        with open(tmp, 'wb') as f:
            f.write(self._state_bytes)
        os.replace(tmp, sim.STATE_FILE)

    def payload(self, **kw):
        row = {
            'NoticeContent': 'HTTP回归公告',
            'ShowOrder': '2',
            'IsUsed': 'true',
            'IsOperatorEnabled': 'true',
            'IsLv1Enabled': 'true',
            'IsMemberEnabled': 'true',
        }
        row.update(kw)
        return {'data': [json.dumps(row, ensure_ascii=False)]}


    def test_notice_write_defaults_to_permission_denied_without_mutation(self):
        st = sim._state()
        st['agent_notice_write_enabled'] = False
        sim._save_json(sim.STATE_FILE, st)
        before = copy.deepcopy(sim._agent_notice_rows())
        denied = {'Status': 2, 'Data': '对不起，您没有操作权限。'}
        self.assertEqual(sim.api_agent_notice_list({}), denied)
        self.assertEqual(sim.api_agent_notice_data({'noticeid': ['546']}), denied)
        self.assertEqual(sim.api_agent_notice_save(self.payload(), create=True), {'Status': 2, 'Data': '未授权的操作'})
        self.assertEqual(sim.api_agent_notice_delete({'noticeid': ['546']}), {'Status': 2, 'Data': '未授权的操作'})
        self.assertEqual(sim._agent_notice_rows(), before)

    def test_notice_create_detail_update_delete_and_member_visibility(self):
        before = sim.api_agent_notice_list({})['Data']['RecordCount']
        bad = sim.api_agent_notice_save({'data': [json.dumps({'NoticeContent': ''})]}, create=True)
        self.assertEqual(bad, {'Status': 2, 'Data': '请输入公告内容'})
        self.assertEqual(sim.api_agent_notice_list({})['Data']['RecordCount'], before)

        created = sim.api_agent_notice_save(self.payload(), create=True)
        self.assertEqual(created, {'Status': 1, 'Data': '保存成功'})
        lst = sim.api_agent_notice_list({})['Data']
        self.assertEqual(lst['RecordCount'], before + 1)
        row = next(x for x in lst['Details'] if x['NoticeContent'] == 'HTTP回归公告')
        self.assertTrue(row['IsUsed'])
        self.assertTrue(row['IsMemberEnabled'])
        self.assertTrue(row['IsLv1Enabled'])
        self.assertEqual(row['ShowOrder'], 2)

        detail = sim.api_agent_notice_data({'noticeid': [str(row['NoticeId'])]})
        self.assertEqual(detail['Status'], 1)
        self.assertEqual(detail['Data']['NoticeId'], row['NoticeId'])

        latest = sim.api_latest_notices({'DataLimit': ['10']})['Data']['Details']
        self.assertIn('HTTP回归公告', [x['NoticeContent'] for x in latest])
        # 一级代理与会员受众都能看到；未勾管理端时管理端看不到。
        agent_latest = sim.api_latest_notices({'DataLimit': ['10']}, 'agent')['Data']['Details']
        self.assertIn('HTTP回归公告', [x['NoticeContent'] for x in agent_latest])
        admin_latest = sim.api_latest_notices({'DataLimit': ['10']}, 'admin')['Data']['Details']
        self.assertIn('HTTP回归公告', [x['NoticeContent'] for x in admin_latest])
        # GetUpdateData 首次只建立基线；带旧 BeginTime 才返回增量公告。
        self.assertEqual(sim.api_notice_update({}, 'member')['Data']['Details'], [])
        inc = sim.api_notice_update({'BeginTime': ['2000-01-01 00:00:00']}, 'member')['Data']['Details']
        self.assertIn('HTTP回归公告', [x['NoticeContent'] for x in inc])
        # ShowOrder=2 高于基线 0，管理列表与会员最新公告均应排最前（本地结构推断固定）。
        self.assertEqual(sim.api_agent_notice_list({})['Data']['Details'][0]['NoticeId'], row['NoticeId'])
        self.assertEqual(sim.api_latest_notices({'DataLimit': ['10']})['Data']['Details'][0]['NoticeContent'], 'HTTP回归公告')

        created_time = row['CreatedTime']
        upd = sim.api_agent_notice_save(self.payload(NoticeId=row['NoticeId'], NoticeContent='HTTP回归公告-已改', IsMemberEnabled='', IsLv1Enabled='', IsOperatorEnabled=''), create=False)
        self.assertEqual(upd, {'Status': 1, 'Data': '保存成功'})
        detail2 = sim.api_agent_notice_data({'NoticeId': [str(row['NoticeId'])]})['Data']
        self.assertEqual(detail2['NoticeContent'], 'HTTP回归公告-已改')
        self.assertEqual(detail2['CreatedTime'], created_time)
        self.assertFalse(detail2['IsMemberEnabled'])

        latest2 = sim.api_latest_notices({'DataLimit': ['10']})['Data']['Details']
        self.assertNotIn('HTTP回归公告-已改', [x['NoticeContent'] for x in latest2])
        agent_latest2 = sim.api_latest_notices({'DataLimit': ['10']}, 'agent')['Data']['Details']
        self.assertNotIn('HTTP回归公告-已改', [x['NoticeContent'] for x in agent_latest2])
        admin_latest2 = sim.api_latest_notices({'DataLimit': ['10']}, 'admin')['Data']['Details']
        self.assertNotIn('HTTP回归公告-已改', [x['NoticeContent'] for x in admin_latest2])
        inc2 = sim.api_notice_update({'BeginTime': ['2000-01-01 00:00:00']}, 'member')['Data']['Details']
        self.assertNotIn('HTTP回归公告-已改', [x['NoticeContent'] for x in inc2])

        deleted = sim.api_agent_notice_delete({'noticeid': [str(row['NoticeId'])]})
        self.assertEqual(deleted, {'Status': 1, 'Data': '删除成功'})
        self.assertEqual(sim.api_agent_notice_list({})['Data']['RecordCount'], before)
        missing = sim.api_agent_notice_data({'noticeid': [str(row['NoticeId'])]})
        self.assertEqual(missing, {'Status': 2, 'Data': '公告不存在'})

    def test_notice_invalid_write_operations_do_not_mutate(self):
        before = copy.deepcopy(sim._agent_notice_rows())
        self.assertEqual(sim.api_agent_notice_save({'data': ['{bad']}, create=True), {'Status': 2, 'Data': '参数错误'})
        self.assertEqual(sim.api_agent_notice_save(self.payload(NoticeId=123), create=True), {'Status': 2, 'Data': '参数错误'})
        self.assertEqual(sim.api_agent_notice_save(self.payload(NoticeId=999999), create=False), {'Status': 2, 'Data': '公告不存在'})
        self.assertEqual(sim.api_agent_notice_delete({'noticeid': ['999999']}), {'Status': 2, 'Data': '公告不存在'})
        self.assertEqual(sim.api_agent_notice_delete({}), {'Status': 2, 'Data': '参数错误'})
        self.assertEqual(sim._agent_notice_rows(), before)


if __name__ == '__main__':
    unittest.main(verbosity=2)
