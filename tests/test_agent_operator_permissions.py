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


def payload(**kw):
    d = {'GroupId': [str(sim._operator_group_rows()[0]['GroupId'])], 'GameId': ['2001'],
         'FirstName': '权', 'LastName': '限', 'Telephone': '', 'Remark': '', 'HideDigits': '0'}
    d.update(kw)
    return {'Data': json.dumps(d, ensure_ascii=False)}


class AgentOperatorPermissionsTest(unittest.TestCase):
    def setUp(self):
        self.state0 = copy.deepcopy(sim._state())

    def tearDown(self):
        sim._save_json(sim.STATE_FILE, self.state0)

    def set_privileges(self, **kw):
        st = sim._state()
        cur = dict(sim._OPERATOR_DEFAULT_PRIVILEGES)
        cur.update(kw)
        st['operator_current_privileges'] = cur
        sim._save_json(sim.STATE_FILE, st)

    def denied(self, res):
        self.assertEqual(res, {'Status': 2, 'Data': '未授权的操作'})

    def test_real_schema_and_privilege_catalog(self):
        groups = sim.api_operator_group_list({})['Data']
        self.assertEqual(groups['RecordCount'], 1)
        self.assertEqual(groups['Data'][0], {'GroupId': 68665, 'GroupName': '1', 'UpdatedTime': '2026-12-07 04:29:09'})

        detail = sim.api_operator_group_data({'groupid': '68665'})
        self.assertEqual(detail['Status'], 1)
        self.assertEqual(sorted(detail['Data'].keys()), ['GroupId', 'GroupName', 'Remark'])

        priv = sim.api_operator_privilege_list({'groupid': '68665'})['Data']['Privileges']
        self.assertEqual([x['PrivilegeId'] for x in priv], [44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 60, 54, 55, 56])
        self.assertTrue(all(x['IsChecked'] for x in priv))
        self.assertEqual(priv[7]['Name'], '管理员')
        self.assertEqual(priv[8]['Name'], '管理员组')
        unchecked = sim.api_operator_privilege_list({})['Data']['Privileges']
        self.assertTrue(all(not x['IsChecked'] for x in unchecked))

        ops = sim.api_operator_list({})['Data']
        self.assertEqual(ops['MemberLevel'], 2)
        self.assertEqual(ops['IsCanUpdateViewCompany'], False)
        row = ops['Data'][0]
        self.assertEqual(row['MemberId'], 4327790)
        self.assertEqual(row['Account'], 'zzkk68888')
        self.assertEqual(row['GroupName'], '1')
        self.assertIn('HideDigits', row)
        self.assertNotIn('GroupId', row)
        self.assertNotIn('GameIds', row)
        self.assertNotIn('PasswordSet', row)

        od = sim.api_operator_data({'memberid': '4327790'})['Data']
        self.assertEqual(od['Account'], 'zzkk68888')
        self.assertEqual(od['Groups'], [{'GroupId': 68665, 'GroupName': '1', 'IsChecked': True}])
        self.assertIsNone(od['Games'])

        log = sim.api_operator_login_log({'memberid': '4327790'})
        self.assertEqual(log['Status'], 1)
        for key in ('Data', 'PageIndex', 'PageSize', 'RecordCount', 'PageCount'):
            self.assertIn(key, log['Data'])
        if log['Data']['Data']:
            self.assertEqual(sorted(log['Data']['Data'][0].keys()), ['ClientIp', 'LoginTime', 'LogoutReason', 'LogoutTime'])

    def test_operator_crud_actions_and_group_mapping(self):
        group_body = {'Data': json.dumps({'GroupName': '权限测试组', 'Remark': '', 'PrivilegeId': [44, 51]}, ensure_ascii=False)}
        self.assertEqual(sim.api_operator_group_save(group_body, True), {'Status': 1, 'Data': '保存成功'})
        gid = sim._operator_group_rows()[-1]['GroupId']
        checked = sim.api_operator_privilege_list({'groupid': str(gid)})['Data']['Privileges']
        self.assertEqual([x['PrivilegeId'] for x in checked if x['IsChecked']], [44, 51])

        before = len(sim._operator_rows())
        res = sim.api_operator_create(payload(GroupId=[str(gid)], Info=enc('permop01,pwd123')))
        self.assertEqual(res, {'Status': 1, 'Data': '保存成功'})
        self.assertEqual(len(sim._operator_rows()), before + 1)
        row = sim._operator_rows()[-1]
        mid = row['MemberId']
        self.assertEqual(row['GroupId'], gid)
        self.assertNotIn('LoginPwd', row)
        self.assertNotIn('Info', row)

        # 真实“修改管理员信息”表单只提交基础资料；不得要求同时提交组/游戏。
        info = {'Data': json.dumps({'MemberId': mid, 'FirstName': '新', 'LastName': '名', 'Telephone': '123', 'Remark': 'r'}, ensure_ascii=False)}
        self.assertEqual(sim.api_operator_update(info), {'Status': 1, 'Data': '保存成功'})
        row = sim._operator_rows()[-1]
        self.assertEqual(row['OperatorName'], '新 名')
        self.assertEqual(row['GroupId'], gid)
        self.assertEqual(row['GameIds'], [2001])

        # 管理员组映射是独立接口；坏组不得产生半截写入。
        bad_map = {'Data': json.dumps({'MemberId': mid, 'GroupId': ['999999'], 'GameId': ['2001']})}
        self.assertEqual(sim.api_operator_update_group_mapping(bad_map)['Status'], 2)
        self.assertEqual(sim._operator_rows()[-1]['GroupId'], gid)
        map_body = {'Data': json.dumps({'MemberId': mid, 'GroupId': [str(gid)], 'GameId': ['2001', '2002']}, ensure_ascii=False)}
        self.assertEqual(sim.api_operator_update_group_mapping(map_body), {'Status': 1, 'Data': '保存成功'})
        row = sim._operator_rows()[-1]
        self.assertEqual(row['GameIds'], [2001, 2002])

        pwd = {'Data': json.dumps({'Info': enc(str(mid) + ',newpass')})}
        self.assertEqual(sim.api_operator_update_password(pwd), {'Status': 1, 'Data': '保存成功'})

        self.assertEqual(sim.api_operator_status_write({'memberid': str(mid)}, 'IsDisabled', True), {'Status': 1, 'Data': '保存成功'})
        self.assertTrue(sim._operator_rows()[-1]['IsDisabled'])
        # 前端真实 radio 契约：status 0=全部、1=启用、2=停用。
        self.assertIn(mid, [int(x['MemberId']) for x in sim.api_operator_list({'status': '0'})['Data']['Data']])
        self.assertNotIn(mid, [int(x['MemberId']) for x in sim.api_operator_list({'status': '1'})['Data']['Data']])
        self.assertIn(mid, [int(x['MemberId']) for x in sim.api_operator_list({'status': '2'})['Data']['Data']])
        self.assertEqual(sim.api_operator_status_write({'memberid': str(mid)}, 'IsDisabled', False), {'Status': 1, 'Data': '保存成功'})
        rows = sim._operator_rows(); rows[-1]['IsLocked'] = True
        st = sim._state(); st['operators'] = rows; sim._save_json(sim.STATE_FILE, st)
        self.assertEqual(sim.api_operator_status_write({'memberid': str(mid)}, 'IsLocked', False), {'Status': 1, 'Data': '保存成功'})
        self.assertFalse(sim._operator_rows()[-1]['IsLocked'])
        rows = sim._operator_rows(); rows[-1]['IsBindingIp'] = True; rows[-1]['IsBindingOtp'] = True
        st = sim._state(); st['operators'] = rows; sim._save_json(sim.STATE_FILE, st)
        self.assertEqual(sim.api_operator_reset_binding({'memberid': str(mid)}, 'IsBindingIp'), {'Status': 1, 'Data': '重置成功'})
        self.assertEqual(sim.api_operator_reset_binding({'memberid': str(mid)}, 'IsBindingOtp'), {'Status': 1, 'Data': '重置成功'})
        row = sim._operator_rows()[-1]
        self.assertFalse(row['IsBindingIp']); self.assertFalse(row['IsBindingOtp'])

        # 正在使用的真实组不可删除；主操作员 IsCanDelete=false 不可删除；新建操作员可删除。
        self.assertEqual(sim.api_operator_group_delete({'GroupId': '68665'})['Status'], 2)
        # F7：DeleteMember 属安全码两段式端点；正确 InfoS 后才进入业务校验/执行。
        safe = {'InfoS': [enc('safe123')]}
        self.assertEqual(sim.handle('/Member/DeleteMember/', {}, dict({'memberid': ['4327790']}, **safe), game_id=2001, end='agent')['Status'], 2)
        self.assertEqual(sim.handle('/Member/DeleteMember/', {}, dict({'memberid': [str(mid)]}, **safe), game_id=2001, end='agent'), {'Status': 1, 'Data': '删除成功'})
        self.assertEqual(len(sim._operator_rows()), before)

    def test_operator_login_uses_assigned_group_privileges(self):
        group_body = {'Data': json.dumps({'GroupName': '仅管理员组', 'PrivilegeId': [51]}, ensure_ascii=False)}
        self.assertEqual(sim.api_operator_group_save(group_body, True)['Status'], 1)
        gid = sim._operator_group_rows()[-1]['GroupId']
        res = sim.api_operator_create(payload(GroupId=[str(gid)], Info=enc('subop01,pwd123')))
        self.assertEqual(res, {'Status': 1, 'Data': '保存成功'})
        row = sim._operator_rows()[-1]
        mid = int(row['MemberId'])
        self.assertNotIn('pwd123', json.dumps(row, ensure_ascii=False))
        self.assertIn('PasswordHash', row)

        login = sim.api_agent_do_login({}, {'Info': enc('subop01,pwd123')})
        self.assertEqual(login['Status'], 1)
        self.assertEqual(int(login['_local_memberid']), mid)
        badlogin = sim.api_agent_do_login({}, {'Info': enc('subop01,wrong')})
        self.assertEqual(badlogin['Status'], 2)
        session = {'_local_memberid': [str(mid)]}
        self.assertEqual(sim.api_operator_list(session)['Status'], 1)
        self.denied(sim.api_operator_group_list(session))
        relogin = sim.api_agent_do_login({}, {'Info': enc('subop01,pwd123')})
        self.assertEqual(relogin['Status'], 1)
        log = sim.api_operator_login_log(dict(session, memberid=[str(mid)]))
        self.assertEqual(log['Status'], 1)
        self.assertGreaterEqual(log['Data']['RecordCount'], 2)
        self.assertEqual(sorted(log['Data']['Data'][0].keys()), ['ClientIp', 'LoginTime', 'LogoutReason', 'LogoutTime'])
        log_rows = log['Data']['Data']
        self.assertEqual(log_rows[1]['LogoutReason'], '重复登录')
        self.assertEqual(log_rows[1]['LogoutTime'], log_rows[0]['LoginTime'])
        sim.api_agent_logout({'_local_memberid': [str(mid)]})
        log_rows = sim.api_operator_login_log(dict(session, memberid=[str(mid)]))['Data']['Data']
        self.assertEqual(log_rows[0]['LogoutReason'], '手动退出')
        priv = sim.operator_privileges_for_member(mid)
        self.assertTrue(priv['OperatorView'])
        self.assertTrue(priv['OperatorUpdate'])
        self.assertFalse(priv['OperatorGroupView'])
        self.assertFalse(priv['AccountView'])

        # 权限不是登录时快照：管理员组实时去掉 51 后，同一会话立即不能再看管理员模块。
        upd = {'Data': json.dumps({'GroupId': gid, 'GroupName': '仅管理员组', 'PrivilegeId': [44]}, ensure_ascii=False)}
        self.assertEqual(sim.api_operator_group_save(upd, False), {'Status': 1, 'Data': '保存成功'})
        self.denied(sim.api_operator_list(session))
        self.assertFalse(sim.operator_privileges_for_member(mid)['OperatorView'])
        self.assertTrue(sim.operator_privileges_for_member(mid)['AccountView'])

        rows = sim._operator_rows(); rows[-1]['IsDisabled'] = True
        st = sim._state(); st['operators'] = rows; sim._save_json(sim.STATE_FILE, st)
        disabled_login = sim.api_agent_do_login({}, {'Info': enc('subop01,pwd123')})
        self.assertEqual(disabled_login['Status'], 2)

    def test_suboperator_cannot_escalate_or_manage_wider_scope(self):
        def make_group(name, ids):
            body = {'Data': json.dumps({'GroupName': name, 'PrivilegeId': ids}, ensure_ascii=False)}
            self.assertEqual(sim.api_operator_group_save(body, True), {'Status': 1, 'Data': '保存成功'})
            return int(sim._operator_group_rows()[-1]['GroupId'])

        def make_operator(account, gid, games=('2001',)):
            body = payload(GroupId=[str(gid)], GameId=list(games), Info=enc(account + ',pwd123'))
            self.assertEqual(sim.api_operator_create(body), {'Status': 1, 'Data': '保存成功'})
            return int(sim._operator_rows()[-1]['MemberId'])

        low_gid = make_group('仅操作员管理组', [51])
        high_gid = make_group('操作员加组管理组', [51, 52])
        groupmgr_gid = make_group('仅组管理组', [52])
        actor_op = make_operator('scopeop01', low_gid)
        actor_group = make_operator('scopegm01', groupmgr_gid)
        target_low = make_operator('scopetgt01', low_gid)
        target_high = make_operator('scopetgt02', high_gid)

        op_session = {'_local_memberid': [str(actor_op)]}
        group_session = {'_local_memberid': [str(actor_group)]}

        # 只有 Operator 权限的子管理员：不能把目标改到包含 52 的更高权限组，也不能创建高权限操作员。
        high_map = {'Data': json.dumps({'MemberId': target_low, 'GroupId': [str(high_gid)], 'GameId': ['2001']})}
        self.denied(sim.api_operator_update_group_mapping(high_map, op_session))
        self.assertEqual(int(sim._operator_rows()[-1]['MemberId']), target_high)  # 确认前面的种子顺序未变
        row = next(x for x in sim._operator_rows() if int(x.get('MemberId')) == target_low)
        self.assertEqual(int(row['GroupId']), low_gid)
        low_map = {'Data': json.dumps({'MemberId': target_low, 'GroupId': [str(low_gid)], 'GameId': ['2001']})}
        self.assertEqual(sim.api_operator_update_group_mapping(low_map, op_session), {'Status': 1, 'Data': '保存成功'})
        create_high = payload(GroupId=[str(high_gid)], Info=enc('scopebad01,pwd123'))
        self.denied(sim.api_operator_create(create_high, op_session))

        # 不能对权限范围超出自身的目标做资料、密码、状态、绑定或删除写操作。
        self.denied(sim.api_operator_update({'Data': json.dumps({'MemberId': target_high, 'FirstName': 'x'})}, op_session))
        self.denied(sim.api_operator_update_password({'Data': json.dumps({'Info': enc(str(target_high) + ',newpass')})}, op_session))
        self.denied(sim.api_operator_status_write({'memberid': str(target_high)}, 'IsDisabled', True, op_session))
        self.denied(sim.api_operator_reset_binding({'memberid': str(target_high)}, 'IsBindingIp', op_session))
        self.denied(sim.api_operator_delete_member({'memberid': str(target_high)}, op_session))

        # 游戏分配同样不能超出 actor 自己的游戏范围（actor 创建时只有 2001）。
        game_map = {'Data': json.dumps({'MemberId': target_low, 'GroupId': [str(low_gid)], 'GameId': ['2001', '2002']})}
        self.denied(sim.api_operator_update_group_mapping(game_map, op_session))

        # 只有 OperatorGroup 权限的子管理员：可管理自己不超集的组，不能新建/编辑/删除更高权限组。
        too_wide = {'Data': json.dumps({'GroupName': '越权超集组', 'PrivilegeId': [51, 52]}, ensure_ascii=False)}
        self.denied(sim.api_operator_group_save(too_wide, True, query=group_session))
        narrow = {'Data': json.dumps({'GroupName': '同级组管理组', 'PrivilegeId': [52]}, ensure_ascii=False)}
        self.assertEqual(sim.api_operator_group_save(narrow, True, query=group_session), {'Status': 1, 'Data': '保存成功'})
        narrow_gid = int(sim._operator_group_rows()[-1]['GroupId'])
        narrow_update = {'Data': json.dumps({'GroupId': narrow_gid, 'GroupName': '同级组管理组改', 'PrivilegeId': [52]}, ensure_ascii=False)}
        self.assertEqual(sim.api_operator_group_save(narrow_update, False, query=group_session), {'Status': 1, 'Data': '保存成功'})
        high_update = {'Data': json.dumps({'GroupId': high_gid, 'GroupName': '试图降权', 'PrivilegeId': [52]}, ensure_ascii=False)}
        self.denied(sim.api_operator_group_save(high_update, False, query=group_session))
        self.denied(sim.api_operator_group_delete({'GroupId': str(high_gid)}, group_session))

    def test_operator_view_update_log_permissions_are_separate(self):
        before = len(sim._operator_rows())
        self.set_privileges(OperatorUpdate=False)
        self.denied(sim.api_operator_create(payload(Info=enc('denied01,pwd123'))))
        self.assertEqual(len(sim._operator_rows()), before)
        self.denied(sim.api_operator_update({'Data': json.dumps({'MemberId': 4327790, 'FirstName': 'x'})}))
        self.denied(sim.api_operator_update_group_mapping({'Data': json.dumps({'MemberId': 4327790, 'GroupId': ['68665']})}))
        self.denied(sim.api_operator_update_password({'Data': json.dumps({'Info': enc('4327790,newpass')})}))
        self.denied(sim.api_operator_status_write({'memberid': '4327790'}, 'IsDisabled', True))
        self.denied(sim.api_operator_delete_member({'memberid': '4327790'}))
        self.assertEqual(sim.api_operator_list({})['Status'], 1)

        self.set_privileges(OperatorView=False)
        self.denied(sim.api_operator_list({}))
        self.denied(sim.api_operator_data({'memberid': '4327790'}))
        # view 与 update 是不同权限键；不能因无查看权限反推写权限，也不能因查看权限放行写权限。
        self.assertEqual(sim.api_operator_create(payload(Info=enc('viewoff01,pwd123')))['Status'], 1)

        self.set_privileges(OperatorLog=False)
        self.denied(sim.api_operator_login_log({'memberid': '4327790'}))
        self.assertEqual(sim.api_operator_list({})['Status'], 1)

    def test_operator_group_view_update_permissions_are_separate(self):
        before = len(sim._operator_group_rows())
        body = {'Data': json.dumps({'GroupName': '越权组', 'PrivilegeId': [44]}, ensure_ascii=False)}
        self.set_privileges(OperatorGroupUpdate=False)
        self.denied(sim.api_operator_group_save(body, True))
        self.assertEqual(len(sim._operator_group_rows()), before)
        self.denied(sim.api_operator_group_delete({'GroupId': '68665'}))
        self.assertEqual(sim.api_operator_group_list({})['Status'], 1)
        self.assertEqual(sim.api_operator_privilege_list({'groupid': '68665'})['Status'], 1)

        self.set_privileges(OperatorGroupView=False)
        self.denied(sim.api_operator_group_list({}))
        self.denied(sim.api_operator_group_data({'groupid': '68665'}))
        self.denied(sim.api_operator_privilege_list({'groupid': '68665'}))
        self.assertEqual(sim.api_operator_group_save(body, True), {'Status': 1, 'Data': '保存成功'})


if __name__ == '__main__':
    unittest.main()
