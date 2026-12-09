import copy, json, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'shared'))
import daxin_test_isolation  # noqa: F401
import sim

class AgentOperatorGroupAndGameSortTest(unittest.TestCase):
    def setUp(self):
        self.state0 = copy.deepcopy(sim._state())

    def tearDown(self):
        sim._save_json(sim.STATE_FILE, self.state0)

    def payload(self, **kw):
        d={'GroupName':'测试组','Remark':'备注','PrivilegeId':[44,45]}
        d.update(kw)
        return {'Data': json.dumps(d,ensure_ascii=False)}

    def test_operator_group_crud_and_invalid_inputs(self):
        before=len(sim._operator_group_rows())
        bad=sim.api_operator_group_save({'Data':'{'},True)
        self.assertEqual(bad['Status'],2)
        empty=sim.api_operator_group_save(self.payload(GroupName=''),True)
        self.assertEqual(empty['Status'],2)
        badpriv=sim.api_operator_group_save(self.payload(PrivilegeId=[999999]),True)
        self.assertEqual(badpriv,{'Status':2,'Data':'权限参数错误'})
        ok=sim.api_operator_group_save(self.payload(),True)
        self.assertEqual(ok,{'Status':1,'Data':'保存成功'})
        rows=sim._operator_group_rows(); row=rows[-1]
        self.assertEqual(len(rows),before+1)
        gid=row['GroupId']
        detail=sim.api_operator_group_data({'GroupId':str(gid)})['Data']
        self.assertEqual(detail['GroupName'],'测试组')
        upd=sim.api_operator_group_save(self.payload(GroupId=gid,GroupName='测试组改',PrivilegeId=[51]),False)
        self.assertEqual(upd['Status'],1)
        detail=sim.api_operator_group_data({'GroupId':str(gid)})['Data']
        self.assertEqual(detail['GroupName'],'测试组改')
        priv=sim.api_operator_privilege_list({'groupid':str(gid)})['Data']['Privileges']
        self.assertEqual([x['PrivilegeId'] for x in priv if x['IsChecked']],[51])
        missing=sim.api_operator_group_save(self.payload(GroupId=99999999),False)
        self.assertEqual(missing['Status'],2)
        dele=sim.api_operator_group_delete({'GroupId':str(gid)})
        self.assertEqual(dele,{'Status':1,'Data':'删除成功'})
        self.assertEqual(len(sim._operator_group_rows()),before)
        self.assertEqual(sim.api_operator_group_delete({'GroupId':str(gid)})['Status'],2)

    def test_game_sort_set_reset_and_invalid(self):
        valid={'GameSort':json.dumps([{'GameId':2002,'Sort':1,'IsDisplay':True},{'GameId':2001,'Sort':2,'IsDisplay':True}])}
        ok=sim.api_set_member_game_sort(valid)
        self.assertEqual(ok,{'Status':1,'Data':'保存成功'})
        self.assertEqual(sim._state()['member_game_sort'][0]['GameId'],2002)
        self.assertEqual(sim.api_set_member_game_sort({'GameSort':'[]'})['Status'],2)
        badgame={'GameSort':json.dumps([{'GameId':9999,'Sort':1,'IsDisplay':True}])}
        self.assertEqual(sim.api_set_member_game_sort(badgame)['Status'],2)
        nodisplay={'GameSort':json.dumps([{'GameId':2001,'Sort':1,'IsDisplay':False}])}
        self.assertEqual(sim.api_set_member_game_sort(nodisplay)['Status'],2)
        self.assertEqual(sim.api_unset_member_game_sort(),{'Status':1,'Data':'重置成功'})
        self.assertNotIn('member_game_sort',sim._state())

if __name__=='__main__': unittest.main()
