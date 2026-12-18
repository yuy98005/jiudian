#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""C6 代理端审计日志：系统/会员登录/会员管理/管理员登录的写入与回读。"""
import copy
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
    key = serialization.load_pem_private_key(
        open(os.path.join(sim.BASE, 'local_rsa_private.pem'), 'rb').read(),
        password=None).public_key()
    return key.encrypt(text.encode('utf-8'), padding.PKCS1v15()).hex().upper()


def data_payload(obj):
    return {'Data': json.dumps(obj, ensure_ascii=False)}


class AgentC6AuditLogsTest(unittest.TestCase):
    def setUp(self):
        with open(sim.STATE_FILE, 'rb') as f:
            self._state_bytes = f.read()
        self.created_accounts = {}
        st = sim._state()
        for key in ('member_manage_logs', 'member_login_logs', 'operator_login_logs', 'system_notice_logs'):
            st.pop(key, None)
        st.pop('agent_system_notice_log_view_enabled', None)
        sim._save_json(sim.STATE_FILE, st)

    def tearDown(self):
        tmp = sim.STATE_FILE + '.restoretmp'
        with open(tmp, 'wb') as f:
            f.write(self._state_bytes)
        os.replace(tmp, sim.STATE_FILE)

    def create_member(self, account='c6u72000001', level='3', query=None):
        if any(str(x.get('Account') or '') == account or str(x.get('CustomAccount') or '') == account for x in sim._agent_account_rows()):
            account = (account[:6] + str(int(time.time() * 1000))[-6:])[:12]
        payload = {
            'Info': enc(account + ',pw123456'), 'ParentId': '0', 'MemberLevel': level,
            'Nickname': 'C6测试', 'AccountMemo': '', 'MoneyType': '1',
            'BalanceGroupSetting': [{'BalanceGroup': '1', 'TotalHoldRate': '0', 'ParentHoldRateQuick': '0', 'Amount': '88'}],
            'CompetitionSetting': [], 'IsParentHoldSell': True, 'IsMultipleBet': True,
            'HoldSetting': [{'GameId': gid, 'HoldRate': '0'} for gid in sim.GAME_CONFIGS],
        }
        r = sim.api_agent_create_member(data_payload(payload), query)
        self.assertEqual(r['Status'], 1, r)
        mid = int(r['Data'])
        self.created_accounts[mid] = account
        return mid

    def finish_returnwater(self, mid, query=None):
        payload = {'MemberId': str(mid), 'GameId': '2001', 'LimitWaterSetting': [
            {'MarketTypeId': 21001, 'OneBetMin': '2', 'OneBetMax': '50000', 'OneItemMax': '300000',
             'WaterSetting': [{'HandicapId': str(h), 'MarketTypeId': '21001', 'WaterRate': '0.865'} for h in range(1, 10)]}
        ], 'EarnWaterHandicap': [{'BalanceGroup': 1, 'CompetitionId': '', 'ParentEarnWater': '0', 'HandicapIds': ['1']}],
           'SyncLimitWaterGameIds': [], 'CompetitionId': None, 'IsDefaultSource': False}
        self.assertEqual(sim.api_agent_update_member_limit_water(data_payload(payload), query), {'Status': 1, 'Data': None})

    def test_parent_and_child_manage_actors_and_status_subjects(self):
        root = sim._agent_account_find(4327465)
        parent = self.create_member('c6parent', query={'_local_memberid': [str(root['MemberId'])]})
        logs = sim._state()['member_manage_logs']
        self.assertEqual({(r['OperatorAccount'], r['OperatorLevel']) for r in logs},
                         {(root['Account'], 2)})
        query = {'_local_memberid': [str(parent)]}
        for level, subject in [('4', '代理'), ('11', '会员')]:
            mid = self.create_member('c6child' + level, level, query)
            self.finish_returnwater(mid, query)
            body = {'MemberId': [str(mid)], 'GameId': ['2001']}
            actions = [('IsDisabled', '停用' + subject, '启用' + subject),
                       ('IsPaused', '停押' + subject, '恢复停押'),
                       ('IsLocked', '锁定' + subject, '解除锁定')]
            for field, enable, resume in actions:
                for value, expected in [(True, enable), (False, resume)]:
                    result = sim.api_agent_member_status_write(body, field, value, query)
                    self.assertEqual(result['Status'], 1)
                    self.assertEqual(sim._state()['member_manage_logs'][0]['Description'], expected)
            logs = [r for r in sim._state()['member_manage_logs'] if r['MemberId'] == mid]
            self.assertEqual(len(logs), 1 + len(sim.GAME_CONFIGS) + 2 + 6)
            self.assertEqual(logs[-1]['Description'], '新增' + subject)
            self.assertEqual({(r['OperatorAccount'], r['OperatorLevel']) for r in logs},
                             {(self.created_accounts[parent], 3)})

    def test_missing_actor_does_not_default_to_first_agent(self):
        mid = self.create_member()
        self.assertEqual(sim._agent_manage_actor({}), ('', -1))
        for row in sim._state()['member_manage_logs']:
            self.assertEqual((row['MemberId'], row['OperatorAccount'], row['OperatorLevel']),
                             (mid, '', -1))

    def test_empty_log_endpoints_have_frontend_pagination_schema(self):
        denied = sim.handle('/SystemLog/GetNoticeLogs', {}, {}, game_id=2001)
        self.assertEqual(denied, {'Status': 2, 'Data': '对不起，您没有操作权限。'})
        for path, key in [('/Member/GetLoginLog', 'Data'), ('/Member/GetManageLog', 'Details'), ('/Operator/GetLoginLog', 'Data')]:
            r = sim.handle(path, {}, {}, game_id=2001)
            self.assertIsNotNone(r, path)
            self.assertEqual(r['Status'], 1)
            data = r['Data']
            self.assertEqual(data[key], [])
            for field in ('PageIndex', 'PageSize', 'RecordCount', 'PageCount'):
                self.assertIn(field, data)
            self.assertEqual(data['RecordCount'], 0)

    def test_notice_create_update_delete_write_system_logs(self):
        self.assertEqual(sim.handle('/SystemLog/GetNoticeLogs', {}, {}, game_id=2001),
                         {'Status': 2, 'Data': '对不起，您没有操作权限。'})
        st = sim._state()
        st['agent_notice_write_enabled'] = True
        st['agent_system_notice_log_view_enabled'] = True
        sim._save_json(sim.STATE_FILE, st)

        def payload(**kw):
            row = {'NoticeContent': 'C6公告', 'ShowOrder': '2', 'IsUsed': 'true',
                   'IsOperatorEnabled': 'true', 'IsMemberEnabled': 'true'}
            row.update(kw)
            return {'data': [json.dumps(row, ensure_ascii=False)]}

        self.assertEqual(sim.api_agent_notice_save(payload(), create=True), {'Status': 1, 'Data': '保存成功'})
        row = sim.api_agent_notice_list({})['Data']['Details'][0]
        self.assertEqual(sim.api_agent_notice_save(payload(NoticeId=row['NoticeId'], NoticeContent='C6公告改'), create=False),
                         {'Status': 1, 'Data': '保存成功'})
        self.assertEqual(sim.api_agent_notice_delete({'noticeid': [str(row['NoticeId'])]}),
                         {'Status': 1, 'Data': '删除成功'})

        data = sim.handle('/SystemLog/GetNoticeLogs', {}, {}, game_id=2001)['Data']
        self.assertEqual(data['RecordCount'], 3)
        ops = [x['Operation'] for x in data['Details']]
        self.assertEqual(ops, [u'删除公告', u'修改公告', u'新增公告'])
        create_row = data['Details'][-1]
        self.assertEqual(create_row['UpdateItem'], u'公告内容')
        self.assertEqual(create_row['BeforeValue'], '')
        self.assertEqual(create_row['AfterValue'], 'C6公告')
        self.assertNotIn('pw123456', json.dumps(data, ensure_ascii=False))

    def test_member_account_operations_write_manage_log_and_filter_readback(self):
        mid = self.create_member()
        self.finish_returnwater(mid)
        upd = {'MemberId': str(mid), 'Info': enc(str(mid) + ',newpw123'), 'MemberLevel': '3',
               'Nickname': 'C6改名', 'BalanceGroupSetting': [{'Amount': '188'}]}
        self.assertEqual(sim.api_agent_update_member_setting(data_payload(upd)), {'Status': 1, 'Data': None})
        self.assertEqual(sim.api_agent_member_status_write({'MemberId': [str(mid)], 'GameId': ['2001']}, 'IsLocked', True),
                         {'Status': 1, 'Data': None})
        self.assertEqual(sim.api_agent_member_status_write({'MemberId': [str(mid)], 'GameId': ['2001']}, 'IsLocked', False),
                         {'Status': 1, 'Data': None})

        data = sim.handle('/Member/GetManageLog', {'memberid': [str(mid)], 'gameid': ['2001']}, {}, game_id=2001)['Data']
        self.assertGreaterEqual(data['RecordCount'], 5)
        descriptions = [x['Description'] for x in data['Details']]
        for expected in (u'新增代理', u'修改投注限制 - [英国赛车] 冠亚,3～10单码', u'修改密码', u'修改会员额度', u'锁定代理', u'解除锁定'):
            self.assertIn(expected, descriptions)
        public_keys = {'Description', 'BeforeDescription', 'AfterDescription', 'OperatorAccount',
                       'OperatorLevel', 'CreatedIp', 'CreatedTime'}
        for row in data['Details']:
            self.assertEqual(set(row.keys()), public_keys)
            self.assertEqual(row['CreatedIp'], '')
        limit_rows = [x for x in data['Details'] if x['Description'] == u'修改投注限制 - [英国赛车] 冠亚,3～10单码']
        self.assertEqual(limit_rows[0]['BeforeDescription'], '')
        self.assertEqual(limit_rows[0]['AfterDescription'], u'单注下限[2]\r\n单注上限[50000]\r\n单项上限[300000]\r\n')
        water_rows = [x for x in data['Details'] if x['Description'] == u'修改退水设定 - [英国赛车] A盘']
        self.assertEqual(water_rows[0]['BeforeDescription'], '')
        self.assertEqual(water_rows[0]['AfterDescription'], u'冠亚,3～10单码[0.865%]\r\n')
        create_rows = [x for x in data['Details'] if x['Description'] == u'新增代理']
        self.assertEqual(create_rows[0]['BeforeDescription'], '--')
        self.assertEqual(create_rows[0]['AfterDescription'], u'新建(名称:C6测试)')
        hold_rows = [x for x in data['Details'] if x['Description'] == u'修改占成设定 - [英国赛车] 占成比例']
        self.assertEqual(hold_rows[0]['BeforeDescription'], '')
        self.assertEqual(hold_rows[0]['AfterDescription'], '0%')
        nickname_rows = [x for x in data['Details'] if x['Description'] == u'修改会员设置 - 名称变更(来自上级)']
        self.assertEqual(nickname_rows[0]['BeforeDescription'], 'C6测试')
        self.assertEqual(nickname_rows[0]['AfterDescription'], 'C6改名')
        amount_rows = [x for x in data['Details'] if x['Description'] == u'修改会员额度']
        self.assertEqual(amount_rows[0]['BeforeDescription'], u'额度 88')
        self.assertEqual(amount_rows[0]['AfterDescription'], u'额度 188')
        missing = sim.handle('/Member/GetManageLog', {'memberid': ['49999999']}, {}, game_id=2001)['Data']
        self.assertEqual(missing['RecordCount'], 0)
        self.assertNotIn('newpw123', json.dumps(sim._state().get('member_manage_logs'), ensure_ascii=False))


    def test_custom_account_and_skip_otp_use_self_operator_real_wording(self):
        mid = self.create_member('c6m11', level='11')
        self.finish_returnwater(mid)
        q = {'_local_memberid': [str(mid)]}
        self.assertEqual(sim.api_agent_skip_otp({}, q), {'Status': 1, 'Data': None})
        custom = ('c6c' + str(int(time.time() * 1000))[-8:])[:12]
        ok = sim.api_agent_set_custom_account({'Info': enc(custom + ',newerpw,pw123456')}, q)
        self.assertEqual(ok, {'Status': 1, 'Data': None})
        data = sim.api_member_manage_log({'memberid': [str(mid)]})['Data']
        rows = data['Details']
        otp = next(x for x in rows if x['Description'] == u'变更安全登入绑定状态')
        self.assertEqual(otp['BeforeDescription'], u'待綁定')
        self.assertEqual(otp['AfterDescription'], u'未綁定')
        self.assertEqual(otp['OperatorAccount'], self.created_accounts[mid])
        self.assertEqual(otp['OperatorLevel'], 11)
        custom_row = next(x for x in rows if x['Description'] == u'设置自定义账号')
        self.assertEqual(custom_row['BeforeDescription'], '--')
        self.assertEqual(custom_row['AfterDescription'], '--')
        self.assertEqual(custom_row['OperatorAccount'], self.created_accounts[mid])
        self.assertEqual(custom_row['OperatorLevel'], 11)
        self.assertNotIn(custom, json.dumps(data, ensure_ascii=False))

    def test_member_settings_writes_are_manage_logged(self):
        mid = self.create_member('c6u72000002')
        rows = [{'BalanceGroup': 1, 'CompetitionId': 0, 'ActualHoldRate': 12}]
        self.assertEqual(sim.api_member_update_actual_hold_rate(data_payload({'MemberId': mid, 'ActualHoldRateSetting': rows})),
                         {'Status': 1, 'Data': '保存成功'})
        disc = [{'MarketTypeId': 2001, 'DiscountRate': 5}]
        self.assertEqual(sim.api_member_update_hold_money_discount(data_payload({'MemberId': mid, 'GameId': 2001, 'Data': disc})),
                         {'Status': 1, 'Data': '保存成功'})
        gap = [{'MarketTypeId': 2087, 'Gap1': -0.1, 'Gap2': -0.2}]
        self.assertEqual(sim.api_member_update_odds_gap_setting(data_payload({'MemberId': mid, 'GameId': 3101, 'OddsGapSetting': gap})),
                         {'Status': 1, 'Data': '保存成功'})
        data = sim.api_member_manage_log({'memberid': [str(mid)]})['Data']
        descriptions = [x['Description'] for x in data['Details']]
        for expected in (u'修改实际占成', u'修改货量折扣', u'修改赔率差分设置'):
            self.assertIn(expected, descriptions)

    def test_member_login_logout_roundtrip_and_failed_login_not_logged(self):
        mid = self.create_member('c6u72000003')
        self.finish_returnwater(mid)
        bad = sim.api_agent_do_login({'_client_ip': ['10.0.0.8']}, {'Info': enc(self.created_accounts[mid] + ',wrongpw')})
        self.assertEqual(bad['Status'], 2)
        self.assertEqual(sim.api_member_login_log({'memberid': [str(mid)]})['Data']['RecordCount'], 0)
        ok = sim.api_agent_do_login({'_client_ip': ['10.0.0.8']}, {'Info': enc(self.created_accounts[mid] + ',pw123456')})
        self.assertEqual(ok['Status'], 1)
        data = sim.handle('/Member/GetLoginLog', {'memberid': [str(mid)]}, {}, game_id=2001)['Data']
        self.assertEqual(data['RecordCount'], 1)
        row = data['Data'][0]
        self.assertEqual(row['ClientIp'], '')
        self.assertEqual(row['LogoutTime'], '')
        self.assertEqual(sim.api_agent_logout({'_local_memberid': [str(mid)]}), {'Status': 1, 'Data': ''})
        row = sim.api_member_login_log({'memberid': [str(mid)]})['Data']['Data'][0]
        self.assertTrue(row['LogoutTime'])
        self.assertEqual(row['LogoutReason'], u'手动退出')

    def test_operator_login_log_roundtrip(self):
        group_id = str(sim._operator_group_rows()[0]['GroupId'])
        payload = {'GroupId': [group_id], 'GameId': ['2001'], 'FirstName': 'C6', 'LastName': '管理员',
                   'Telephone': '', 'Remark': '', 'HideDigits': '0', 'Info': enc('c6op%20a,pwd123')}
        self.assertEqual(sim.api_operator_create({'Data': json.dumps(payload, ensure_ascii=False)}),
                         {'Status': 1, 'Data': '保存成功'})
        row = sim._operator_rows()[-1]
        mid = int(row['MemberId'])
        bad = sim.api_agent_do_login({'_client_ip': ['10.0.0.9']}, {'Info': enc('c6op%20a,badpw')})
        self.assertEqual(bad['Status'], 2)
        ok = sim.api_agent_do_login({'_client_ip': ['10.0.0.9']}, {'Info': enc('c6op%20a,pwd123')})
        self.assertEqual(ok['Status'], 1)
        self.assertEqual(ok['_local_memberid'], mid)
        data = sim.handle('/Operator/GetLoginLog', {'memberid': [str(mid)]}, {}, game_id=2001)['Data']
        self.assertEqual(data['RecordCount'], 1)
        self.assertEqual(data['Data'][0]['ClientIp'], '10.0.0.9')
        sim.api_agent_logout({'_local_memberid': [str(mid)]})
        row = sim.api_operator_login_log({'memberid': [str(mid)]})['Data']['Data'][0]
        self.assertEqual(row['LogoutReason'], u'手动退出')


if __name__ == '__main__':
    unittest.main(verbosity=2)
