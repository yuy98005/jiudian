import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import daxin_test_isolation  # noqa: F401
import sim


class BranchReconciliationTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        files = patch.multiple(sim, STATE_FILE=str(Path(tmp.name) / 'state.json'),
                               BETS_FILE=str(Path(tmp.name) / 'bets.json'))
        files.start()
        self.addCleanup(files.stop)
        accounts = [
            (20, 0, 2, 0), (30, 20, 3, 701.25), (31, 20, 3, 0), (40, 30, 4, 99.75),
            (41, 31, 4, 0), (51, 30, 11, 11.25), (52, 40, 11, 23.5),
            (4327489, 31, 11, 77),
        ]
        levels = {mid: level for mid, _, level, _ in accounts}
        sim._save_json(sim.STATE_FILE, {'agent_accounts': [
            dict(MemberId=mid, ParentId=parent, ParentLevel=levels.get(parent, 1),
                 MemberLevel=level, Account=f'user{mid}', Balance=balance)
            for mid, parent, level, balance in accounts]})
        sim._save_json(sim.BETS_FILE, [
            dict(BetId=i, MemberId=mid, Account=f'user{mid}', BetTime=f'2026-12-{day:02} 10:00:00',
                 GameId=2001, BetNo=201101, BetMoney=amount, Odds=2, SettleStatus=1)
            for i, mid, day, amount in [(1, 51, 8, 10), (2, 51, 8, 20), (3, 51, 9, 40),
                                        (4, 52, 8, 30), (5, 4327489, 8, 100)]])

    def read(self, path, viewer=20, **params):
        query = {k: [str(v)] for k, v in params.items()}
        if viewer:
            query['_local_memberid'] = [str(viewer)]
        response = sim.handle(path, query, {}, game_id=2001, end='agent' if viewer else 'admin')
        self.assertEqual(response['Status'], 1)
        return response['Data']

    def test_tree_counts_match_list_before_pagination(self):
        data = self.read('/Member/GetMemberList', parentid=30, MemberLevel=11, pagesize=1)
        self.assertEqual(data['SearchModel']['RecordCount'], 2)
        self.assertEqual(data['SearchModel']['ParentId'], 30)
        self.assertEqual(data['BalanceGroupSummary'][0]['TotalBalance'], 34.75)
        self.assertEqual(data['MemberList'][0]['BalanceGroupInfo'][0]['Balance'], 11.25)
        self.assertEqual(self.read('/Member/GetMemberList', 30, MemberLevel=11,
                                   account='user4327489')['MemberList'], [])
        counts = self.read('/Member/GetLowerMemberCount', 30)['MemberCountList']
        self.assertEqual({x['Level']: x['MemberCount'] for x in counts if x['MemberCount']}, {4: 1, 11: 2})
        parents = self.read('/Member/GetLowerMember', 30, MemberLevel=4)
        self.assertEqual([x['MemberId'] for x in parents['MemberList']], [40])

    def test_company_and_branch_links(self):
        company = self.read('/Member/GetMemberList', None)
        self.assertEqual([r['MemberId'] for r in company['MemberList']], [20])
        root = self.read('/Member/GetMemberList')
        links = {r['MemberId']: {p['MemberLevel']: p['Count'] for p in r['ProxyArray']}
                 for r in root['MemberList']}
        self.assertEqual((links[30][11], links[31][11]), (2, 1))
        members = self.read('/Member/GetMemberList', 30, MemberLevel=11)['MemberList']
        self.assertEqual([r['MemberId'] for r in members], [51, 52])
        self.assertEqual([p['Account'] for p in members[1]['ProxyArray'] if p['MemberId']],
                         ['user30', 'user40'])

    def test_member_form_and_list_use_same_immediate_parent(self):
        page = self.read('/Member/GetMemberList', 30, MemberLevel=11, pageSize=1, pageIndex=2)
        row = page['MemberList'][0]
        self.assertEqual(row['MemberId'], 52)
        setting = self.read('/Member/GetMemberSetting', 30, memberid=52)['BalanceGroupSetting'][0]
        self.assertEqual(setting['Balance'], row['BalanceGroupInfo'][0]['Balance'])
        self.assertEqual(setting['ParentBalance'], 99.75)
        for parent, expected in [(0, 701.25), (40, 99.75)]:
            form = self.read('/Member/GetMemberSetting', 30, parent_id=parent)
            self.assertEqual(form['BalanceGroupSetting'][0]['ParentBalance'], expected)

    def test_original_and_custom_names_do_not_double_count_one_member(self):
        rows = sim._agent_account_rows()
        next(row for row in rows if row['MemberId'] == 51)['CustomAccount'] = 'alias51'
        sim._agent_account_save(rows)
        bets = sim._bets()
        bets[0].pop('MemberId')
        bets[0]['Account'] = 'alias51'
        bets[1]['Account'] = 'alias51'
        sim._save_json(sim.BETS_FILE, bets)
        query = dict(start='2026-12-08', end='2026-12-09', parentid=30, childtype=2)
        data = self.read('/Report/GetReportSummary', **query)
        row = next(r for r in data['DataList'] if r.get('ChildId') == 51)
        self.assertEqual((row['ChildAccount'], row['MemberCount'], row['BetMoney']), ('user51', 1, 70))
        self.assertEqual(sim._bets(), bets)

    def test_equal_branch_totals_preserve_members_and_counts(self):
        query = dict(start='2026-12-08', end='2026-12-09', gameIds=2001)
        for prefix in ('/Report/GetReport', '/Report/GetReportDiscount'):
            with self.subTest(prefix=prefix):
                summary = self.read(prefix + 'Summary', **query)
                self.assertEqual([(r['ChildId'], r['MemberCount'], r['BetCount'], r['BetMoney'])
                                  for r in summary['DataList'][:-2]], [(30, 2, 4, 100), (31, 1, 1, 100)])
                line = self.read(prefix + 'Summary', parentid=30, childtype=1, **query)
                members = self.read(prefix + 'Summary', parentid=30, childtype=2, **query)
                self.assertEqual(line['DataList'][0]['BetMoney'], members['DataList'][-1]['BetMoney'])
                self.assertEqual({r['ChildId'] for r in members['DataList'][:-2]}, {51, 52})
                self.assertEqual(members['DataList'][-1]['BetCount'], 4)
                for page, mid, count, amount in [(1, 51, 3, 70), (2, 52, 1, 30)]:
                    result = self.read(prefix + 'Summary', parentid=30, childtype=2, childlevel=11,
                                       pageindex=page, pagesize=1, **query)
                    member, subtotal, total = result['DataList']
                    self.assertEqual((member['ChildId'], member['ChildType']), (mid, 6))
                    self.assertEqual((subtotal['BetCount'], subtotal['BetMoney']), (count, amount))
                    self.assertEqual((total['BetCount'], total['BetMoney']), (4, 100))
                detail = self.read(prefix + 'BetDetail', parentid=52, **query)
                self.assertEqual([n['NodeId'] for n in detail['PathInfo']['NodeList']], [20, 30, 40, 52])
                self.assertEqual([r['BetId'] for r in detail['Details'][:-2]], [4])

    def test_same_day_periods_group_by_date_and_period_filter(self):
        bets = sim._bets()
        for bet, period in ((bets[0], 202612080685), (bets[1], 202612080686)):
            bet['PeriodNo'] = period
        sim._save_json(sim.BETS_FILE, bets)
        query = dict(parentid=51, start='2026-12-08', end='2026-12-08', gameIds=2001)
        daily = self.read('/Report/GetReportMemberSummary', **query)
        self.assertEqual(daily['RecordCount'], 1)
        row = daily['DataList'][0]
        self.assertEqual((row['ReportDay'], row['PeriodNo'], row['BetCount'], row['BetMoney']),
                         ('2026-12-8', 202612080685, 2, 30))
        roundtrip = self.read('/Report/GetReportMemberSummary', parentid=51, start=row['ReportDay'],
                              end=row['ReportDay'], gameIds=2001)
        self.assertEqual(roundtrip['RecordCount'], 1)
        filtered = self.read('/Report/GetReportMemberSummary', periodNo=202612080686, **query)
        self.assertEqual((filtered['RecordCount'], filtered['DataList'][0]['BetCount'],
                          filtered['DataList'][0]['BetMoney'], filtered['DataList'][0]['PeriodNo']),
                         (1, 1, 20, 202612080686))
        detail = self.read('/Report/GetReportBetDetail', childtype=5, **query)
        self.assertEqual([r['BetId'] for r in detail['Details'][:-2]], [2, 1])
        one = self.read('/Report/GetReportBetDetail', childtype=5, periodNo=202612080685, **query)
        self.assertEqual([r['BetId'] for r in one['Details'][:-2]], [1])
        root = self.read('/Report/GetReportSummary', start=query['start'], end=query['end'],
                         gameIds=2001, periodNo=202612080685)
        branch = next(r for r in root['DataList'] if r.get('ChildId') == 30)
        self.assertEqual((branch['BetCount'], branch['BetMoney']), (1, 10))

    def test_day_count_and_page_subtotals(self):
        query = dict(parentid=51, start='2026-12-08', end='2026-12-09', gameIds=2001, pagesize=1)
        daily = self.read('/Report/GetReportMemberSummary', **query)
        self.assertEqual((daily['RecordCount'], daily['PageCount']), (2, 2))
        self.assertEqual([r['BetMoney'] for r in daily['DataList']], [40, 40, 70])
        detail = self.read('/Report/GetReportBetDetail', pageindex=2, **query)
        self.assertEqual([r['BetMoney'] for r in detail['Details']], [20, 20, 70])
        self.assertEqual(self.read('/Report/GetReportBetDetail', pageindex=4, **query)['Details'], [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
