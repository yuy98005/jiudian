import os
import unittest
import json
import urllib.request
from unittest import mock
import test_dobet_write_flow as flow
from test_dobet_write_flow import sim


@unittest.skipUnless(os.getenv('RIZ1578_MIXED') == '1', 'run via TestMemberPlateMixed')
class Mixed(unittest.TestCase):
    setUp = flow.DoBetWriteFlowTest.setUp
    tearDown = flow.DoBetWriteFlowTest.tearDown

    def save(self, hid):
        payload = {'MemberId': 915621, 'GameId': 2002,
                   'EarnWaterHandicap': [{'BalanceGroup': 1, 'HandicapIds': [hid]}],
                   'LimitWaterSetting': [{'MarketTypeId': 21002, 'OneBetMin': 2,
                                          'OneBetMax': 100, 'OneItemMax': 500,
                                          'WaterSetting': [{'HandicapId': hid, 'WaterRate': {1: .865, 3: 3.333}[hid]}]}]}
        payload['LimitWaterSetting'][0]['WaterSetting'].append({'HandicapId': 4, 'WaterRate': .777})
        return sim.handle('/Member/UpdateMemberLimitWater', {'_local_memberid': ['915620']},
                          {'Data': json.dumps(payload)}, end='agent')

    def go(self, path, data=None, status=1):
        req = urllib.request.Request(os.environ['DAXIN_GO_BASE_URL'] + path,
                                     json.dumps(data).encode() if data else None,
                                     headers={'Cookie': 'daxin_go_session=' + self.cookie, 'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=5) as response:
            result = json.load(response)
        self.assertEqual(result['Status'], status, result)
        return result['Data']

    def check(self, query, hid):
        for gid, bet_no in [(2001, 201201), (2002, 201201), (2103, 100201), (2202, 400201), (2300, 1300104)]:
            page = sim.api_agent_member_quick_limit_water({'MemberId': 915621, 'GameId': gid})['Data']
            self.assertEqual(page['EarnWaterHandicap'][0]['HandicapIds'], [hid])
            info = sim.api_personal_info(gid, query)['Data']
            self.assertEqual(info['HandicapIds'], [hid])
            for row in info['LimitWaters']:
                self.assertEqual([w['HandicapId'] for w in row['WaterSettingList']], [hid])
            if gid == 2002:
                self.assertEqual(info['LimitWaters'][0]['WaterSettingList'][0]['ReturnWaterRate'],
                                 {1: .865, 3: 3.333}[hid])
            data = sim.api_bet_data(dict(query, HandicapId=['2']), {}, gid)['Data']
            self.assertEqual(data['HandicapIds'], [hid])
            shown = next(r['Odds'] for r in data['OddsDatas'] if int(r['BetNo']) == bet_no)
            quote = self.go('/api/bet/quote?game_id=%d&bet_no=%d&handicap_id=2' % (gid, bet_no))
            self.assertEqual(quote['HandicapId'], hid)
            print(gid, bet_no, hid, shown, quote['Odds'])
            self.assertEqual(float(shown), float(quote['Odds']))
            for extra in ({}, {'HandicapId': 2}):
                out = self.go('/Bet/DoBet', {'GameId': gid, 'PeriodNo': quote['PeriodNo'], **extra,
                                            'BetItems': [{'BetNo': bet_no, 'Odds': shown, 'BetMoney': 2, **extra}]})
                self.assertEqual(out['HandicapId'], hid)
                self.assertEqual(out['BetItems'][0]['Status'], 1, out)

    def test_save(self):
        query, _ = flow.DoBetWriteFlowTest.install_handicap_member(self, own=[1], parent=range(1, 10), water=[1])
        parent = sim._agent_account_find(915620)
        parent.update(MemberLevel=2, SafeCodeSkipped=True, IsSafeCode=False, SafeCodeHash='')
        sim._agent_account_replace(parent)
        self.cookie = sim.entry_security.issue_bridge_session(
            915621, sim.session_create(915621, 'member'), 'member', 'qa_handicap_915621')
        result = self.save(3)
        print('partial', result)
        self.assertEqual(result['Status'], 2)
        row = sim._agent_account_find(915621)
        cells = row['LimitWaterSettings']['2002']['LimitWaterSetting'][0]['WaterSetting']
        self.assertIn('缺盘口 2', result['Data'])
        self.assertEqual([w['HandicapId'] for w in cells], [1])
        cells.extend({'HandicapId': h, 'WaterRate': 0.1} for h in range(2, 10))
        sim._agent_account_replace(row)
        self.check(query, 1)
        post = sim._go_config_post_json
        writes = []

        def lost(path, body):
            result = post(path, body)
            if not body['plate']['confirm']:
                writes.append(body)
                if len(writes) == 1:
                    self.assertTrue(result[0], result)
                    return False, {}, 'lost reply'
            return result

        with mock.patch.object(sim, '_go_config_post_json', lost):
            self.assertEqual(self.save(3), {'Status': 1, 'Data': None})
        self.assertEqual(len(writes), 2)
        self.assertEqual(writes[0], writes[1])
        self.check(query, 3)
        row = sim._agent_account_find(915621)
        cells = row['LimitWaterSettings']['2002']['LimitWaterSetting'][0]['WaterSetting']
        self.assertEqual([c['WaterRate'] for c in cells], [.865, .1, 3.333, 0, .1, .1, .1, .1, .1])
        original = sim._save_json

        def disk_full(path, state):
            if any(r.get('PlateVersion') == 2 for r in state.get('agent_accounts', [])):
                raise OSError('disk full')
            original(path, state)

        with mock.patch.object(sim, '_save_json', disk_full):
            failed = self.save(1)
            self.assertIn('落盘失败', failed['Data'])
        self.assertEqual(sim._agent_account_find(915621)['HandicapId'], 3)
        self.assertFalse(post('/api/manage/member/limit-water', writes[0])[0])
        message = self.go('/Bet/DoBet', {'GameId': 2002, 'PeriodNo': '20260105001',
                                         'BetItems': [{'BetNo': 201201, 'Odds': 1.9827, 'BetMoney': 2}]}, status=2)
        self.assertIn('盘口同步中', message)

        def lose_confirm(path, body):
            result = post(path, body)
            if body['plate']['confirm']:
                return False, {}, 'lost confirmation'
            return result

        with mock.patch.object(sim, '_go_config_post_json', lose_confirm):
            self.assertIn('待确认', self.save(1)['Data'])
        before = sim._state()['member_manage_logs']
        self.assertEqual(self.save(1), {'Status': 1, 'Data': None})
        self.assertEqual(before, sim._state()['member_manage_logs'])
        self.check(query, 1)
        self.assertEqual(sim._agent_account_find(915621)['PlateVersion'], 2)


class Legacy(unittest.TestCase):
    def test_missing_pointer_reconciliation(self):
        import migrate_sim_to_go
        row = {'MemberId': 123, 'Account': 'legacy', 'MemberLevel': 11,
               'LimitWaterSettings': {'2002': {'EarnWaterHandicap': [
                   {'HandicapIds': [5, 3], 'ParentHandicapIds': [5, 3]}]}}}
        self.assertEqual(sim._member_plate(row)[0], 3)
        self.assertIn('handicap_id=1,', migrate_sim_to_go.update_set_clause(row))
        print('missing pointer [5,3]: sim=3, migration=1, reconciliation required')


if __name__ == '__main__':
    unittest.main()
