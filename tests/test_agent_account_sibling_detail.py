"""Read-only account list and detail regression for synthetic sibling agents."""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch


class AgentAccountSiblingDetailTest(unittest.TestCase):
    def test_signed_in_siblings_read_only_their_own_branch(self):
        shared = Path(__file__).resolve().parents[1] / 'shared'
        with patch.object(sys, 'path', [str(shared), *sys.path]):
            import sim

        rows = [
            dict(MemberId=201, MemberLevel=2, ParentId=0, ParentLevel=1,
                 Account='synthetic-parent', Amount=900, Balance=800),
            dict(MemberId=301, MemberLevel=3, ParentId=201, ParentLevel=2,
                 Account='synthetic-left', Amount=300, Balance=225),
            dict(MemberId=302, MemberLevel=3, ParentId=201, ParentLevel=2,
                 Account='synthetic-right', Amount=250, Balance=175),
            dict(MemberId=401, MemberLevel=4, ParentId=301, ParentLevel=3,
                 Account='synthetic-left-child', Amount=50, Balance=45),
            dict(MemberId=402, MemberLevel=4, ParentId=302, ParentLevel=3,
                 Account='synthetic-right-child', Amount=70, Balance=55),
        ]

        def read(path, viewer, **params):
            query = {'_local_memberid': [str(viewer)]}
            query.update({key: [str(value)] for key, value in params.items()})
            return sim.handle(path, query, {}, game_id=2001, end='agent')

        list_path = '/Member/GetMemberList'
        detail_path = '/Member/GetMemberSetting'
        with (
            patch.object(sim, '_agent_account_rows', return_value=rows),
            patch.object(sim, '_save_json', side_effect=AssertionError('read attempted a write')),
            patch.dict(sim.os.environ, {'DAXIN_GO_LEDGER_BASE': ''}),
        ):
            parent_list = read(list_path, 201)
            self.assertEqual(parent_list['Status'], 1)
            self.assertEqual(parent_list['Data']['SearchModel']['MemberLevel'], 3)
            self.assertCountEqual(
                [(row['MemberId'], row['ParentId']) for row in parent_list['Data']['MemberList']],
                [(301, 201), (302, 201)],
            )

            for viewer, sibling, child in [(rows[1], rows[2], rows[3]), (rows[2], rows[1], rows[4])]:
                viewer_id, sibling_id, child_id = (row['MemberId'] for row in (viewer, sibling, child))
                with self.subTest(viewer=viewer_id, sibling=sibling_id):
                    branch = read(list_path, viewer_id)
                    self.assertEqual(branch['Status'], 1)
                    self.assertEqual(branch['Data']['SearchModel']['MemberLevel'], 4)
                    self.assertEqual(
                        [(row['MemberId'], row['ParentId'], row['ParentLevel'])
                         for row in branch['Data']['MemberList']],
                        [(child_id, viewer_id, 3)],
                    )

                    for actor, target, parent in [(201, viewer, rows[0]), (viewer_id, child, viewer)]:
                        detail = read(detail_path, actor, memberid=target['MemberId'])
                        self.assertEqual(detail['Status'], 1, detail)
                        self.assertEqual(detail['Data']['Account'], target['Account'])
                        group = detail['Data']['BalanceGroupSetting'][0]
                        self.assertEqual(
                            (group['Amount'], group['Balance'], group['ParentAmount'], group['ParentBalance']),
                            (target['Amount'], target['Balance'], parent['Amount'], parent['Balance']),
                        )

                    self.assertEqual(
                        read(detail_path, viewer_id, memberid=sibling_id),
                        {'Status': 2, 'Data': '账户不在当前分支'},
                    )


if __name__ == '__main__':
    unittest.main()
