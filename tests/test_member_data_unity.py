import sys, os, time, unittest, json
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import daxin_test_isolation  # noqa: F401
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'shared'))
import sim


class MemberDataUnityTest(unittest.TestCase):
    """会员数据层统一性：同一笔注单在下注状况/账户信息/存储层一致可见，
    且 schema 与真实证据逐 key 对齐（real-member-dobet-2001-20261209）。"""

    def setUp(self):
        st = sim._state()
        st['member_login_account'] = 'huiyuan111'
        sim._save_json(sim.STATE_FILE, st)
        # 动态选择开盘窗口的时间点注入，消除封盘窗口导致的测试不确定性
        now = time.time()
        open_ts = None
        for delta in range(0, 900, 10):
            info = sim.period_info(now + delta, game_id=2001)
            if not info.get('is_closed') and int(info.get('close_cd') or 0) > 60:
                open_ts = now + delta
                break
        if open_ts is None:
            self.skipTest('找不到开盘窗口')
        with mock.patch.object(sim, 'is_business_open', return_value=True):
            rb = sim.place_bet([{'BetNo': 200201, 'BetNoFullName': '冠亚 大', 'Odds': 2.1982, 'BetMoney': 2}],
                               account='huiyuan111', game_id=2001, ts=open_ts)
        items = (rb.get('Data') or {}).get('BetItems') or []
        if not items or items[0].get('Status') != 1:
            self.skipTest('下注未成功：%s' % (items[0].get('FailReason') if items else rb.get('Data')))
        self.bet_id = items[0].get('BetId')

    def test_bet_visible_in_details(self):
        rows = (sim.api_bet_details({}).get('Data') or {}).get('BetDetails') or []
        hit = [x for x in rows if str(x.get('BetId')) == str(self.bet_id)]
        self.assertEqual(len(hit), 1, '下注状况必须可见新注单')

    def test_details_row_schema_real_aligned(self):
        rows = (sim.api_bet_details({}).get('Data') or {}).get('BetDetails') or []
        hit = [x for x in rows if str(x.get('BetId')) == str(self.bet_id)]
        if not hit:
            self.fail('注单不可见')
        real_keys = {'BetId', 'BetMoney', 'BetNo', 'BetNoFullName', 'BetNoName', 'BetStatus', 'BetTime',
                     'CanCancel', 'EventId', 'EventName', 'FailReason', 'GameId', 'GameName', 'HandicapName',
                     'IsCancel', 'IsPrint', 'IsSerial', 'MarketTypeName', 'MemberProfitMoney',
                     'MemberResultMoneyPossible', 'MemberReturnWaterRate', 'Odds', 'OddsExtend', 'OddsStatus',
                     'OddsStr', 'PackageCount', 'PeriodNo', 'PrintTime', 'SerialNo'}
        missing = real_keys - set(hit[0].keys())
        self.assertFalse(missing, '行级 keys 缺失: %s' % sorted(missing))

    def test_details_top_schema_real_aligned(self):
        d = sim.api_bet_details({}).get('Data') or {}
        real_top = {'BetDetails', 'IsEnablePackage', 'PageCount', 'PageIndex', 'PageSize', 'RecordCount',
                    'TotalBetMoney', 'TotalMemberResultMoneyPossible', 'TotalProfitMoney', 'WaterMode'}
        self.assertEqual(set(d.keys()), real_top, '顶层 keys 不一致: 缺%s 多%s' % (
            sorted(real_top - set(d.keys())), sorted(set(d.keys()) - real_top)))

    def test_member_info_reflects_bet(self):
        d = (sim.handle('/Member/MemberInfo', {}, {}, game_id=2001, end='member') or {}).get('Data') or {}
        self.assertGreaterEqual(len(d.get('BetData') or []), 1)
        self.assertGreater(float(d.get('BetMoney') or 0), 0, '未结注单金额应统计进 BetMoney')

    def test_bet_persisted_with_canonical_identity(self):
        bets = sim._bets()
        hit = [b for b in bets if str(b.get('BetId')) == str(self.bet_id)]
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0].get('Account'), sim._current_member_account(),
                         '注单账号身份必须与登录规范化身份一致（防自定义/原始账号分裂）')


class MemberSessionContextTest(unittest.TestCase):
    """显式会话会员上下文：浏览器注入的 _local_memberid 必须覆盖 legacy 全局登录键。"""

    def setUp(self):
        self._files = {}
        for fp in (sim.STATE_FILE, sim.BETS_FILE):
            with open(fp, 'rb') as f:
                self._files[fp] = f.read()
        st = sim._state()
        st['member_login_account'] = 'huiyuan111'
        sim._save_json(sim.STATE_FILE, st)

    def tearDown(self):
        for fp, data in self._files.items():
            tmp = fp + '.restoretmp'
            with open(tmp, 'wb') as f:
                f.write(data)
            os.replace(tmp, fp)

    def add_member(self, account='ctxmember03', balance=4321.0, amount=5321.0, mid=4930303):
        row = {
            'MemberId': mid, 'ParentId': 4327465, 'ParentLevel': 2, 'MoneyType': 1,
            'Account': account, 'CustomAccount': account + 'c', 'Nickname': 'CTX会员',
            'MemberLevel': 11, 'Amount': amount, 'Balance': balance, 'TotalHoldRate': 0,
            'IsDisabled': False, 'IsPaused': False, 'IsLocked': False, 'IsOnline': False,
            'IsBindingIp': False, 'IsBindingOtp': False, 'IsSafeCode': False,
            'IsCanDelete': True, 'IsCanSaveDraw': False, 'ReturnWaterDone': True,
            'CreatedTime': '2026-12-11 00:00:00', 'UpdatedTime': '2026-12-11 00:00:00',
        }
        rows = [x for x in sim._agent_account_rows() if int(x.get('MemberId') or 0) != mid]
        rows.append(row)
        sim._agent_account_save(rows)
        return row

    def open_bet_row(self):
        now = time.time()
        for delta in range(0, 900, 10):
            ts = now + delta
            info = sim.period_info(ts, game_id=2001)
            if not info.get('is_closed') and int(info.get('close_cd') or 0) > 60:
                data = sim.api_bet_data({'_sim_ts': [str(int(ts))]}, {}, 2001)['Data']
                row = next((r for r in data['OddsDatas'] if not int(r.get('IsPaused') or 0)), None)
                if row:
                    return ts, data, row
        self.skipTest('找不到开盘窗口')

    def test_session_member_info_and_personal_info_use_cookie_identity(self):
        row = self.add_member()
        q = {'_local_memberid': [str(row['MemberId'])]}
        mi = (sim.handle('/Member/MemberInfo', q, {}, game_id=2001, end='member') or {}).get('Data') or {}
        self.assertEqual(float(mi.get('Credit') or 0), 5321.0)
        self.assertEqual(float(mi.get('Balance') or 0), 4321.0)
        pi = (sim.handle('/App/GetPersonalInfo', q, {}, game_id=2001, end='member') or {}).get('Data') or {}
        self.assertEqual(pi.get('Account'), 'ctxmember03')
        self.assertEqual(float(pi.get('Credit') or 0), 5321.0)
        self.assertEqual(float(pi.get('Balance') or 0), 4321.0)

    def test_session_dobet_and_bet_details_use_cookie_identity(self):
        row = self.add_member()
        other = self.add_member(account='ctxmember04', balance=2000.0, amount=2000.0, mid=4930304)
        ts, data, odds_row = self.open_bet_row()
        q = {'_local_memberid': [str(row['MemberId'])]}
        payload = json.dumps({
            'BetItems': [{'BetNo': odds_row['BetNo'], 'Odds': odds_row['Odds'], 'BetMoney': 7}],
            'PeriodNo': data['PeriodNo'],
        }, ensure_ascii=False)
        body = {'betParams': [payload], '_sim_ts': str(int(ts))}
        with mock.patch.object(sim, 'is_business_open', return_value=True):
            result = sim.handle('/Bet/DoBet', q, body, '', game_id=2001, end='member')
        self.assertEqual(result.get('Status'), 1, result)
        bet = sim._bets()[0]
        self.assertEqual(bet.get('Account'), 'ctxmember03')
        self.assertEqual(int(bet.get('MemberId') or 0), row['MemberId'])
        self.assertEqual(float(sim._agent_account_find(row['MemberId'])['Balance']), 4314.0)

        details = (sim.handle('/App/GetBetDetails', q, {}, game_id=2001, end='member') or {}).get('Data') or {}
        self.assertEqual(details.get('RecordCount'), 1)
        self.assertEqual(details['BetDetails'][0]['BetId'], bet['BetId'])
        other_q = {'_local_memberid': [str(other['MemberId'])]}
        other_details = (sim.handle('/App/GetBetDetails', other_q, {}, game_id=2001, end='member') or {}).get('Data') or {}
        self.assertEqual(other_details.get('RecordCount'), 0)

    def test_history_summary_period_and_detail_are_scoped_to_session_member(self):
        row = self.add_member()
        today = time.strftime('%Y-%m-%d')
        base = {
            'GameId': 2001, 'GameName': '英国赛车', 'EventName': '英国赛车', 'PeriodNo': '20261211001',
            'HandicapName': '20261211001期', 'BetNo': 200201, 'BetNoFullName': '冠亚 大', 'BetNoName': '冠亚 大',
            'Odds': 2.0, 'BetTime': today + ' 10:00:00', 'BetStatus': 1, 'IsCancel': False,
            'FailReason': '', 'ChildItem': [], 'ResultMoney': 0, 'SettleStatus': 1,
            'ResultStatus': '输', 'MemberProfitMoney': -3.0, 'MemberWaterMoney': 0.0,
        }
        mine = dict(base, BetId=991001, Account='ctxmember03', MemberId=row['MemberId'], BetMoney=3.0)
        other = dict(base, BetId=991002, Account='huiyuan111', MemberId=4327489, BetMoney=10.0)
        sim._save_json(sim.BETS_FILE, [mine, other])
        q = {'_local_memberid': [str(row['MemberId'])]}

        history = sim.api_history(dict(q, gameid=['2001']))['Data']['BetHistory']
        today_row = next(r for r in history if r.get('Date') == today)
        self.assertEqual(today_row['BetCount'], 1)
        self.assertEqual(today_row['BetMoney'], 3.0)

        summary = sim.api_bet_date_summary(dict(q, date=[today], gameid=['2001']))['Data']['Data']
        settled = next(r for r in summary if r['SettleStatus'] == 1)
        self.assertEqual(settled['BetCount'], 1)
        self.assertEqual(settled['BetMoney'], 3.0)

        period = sim.api_bet_period_summary(dict(q, date=[today], gameid=['2001'], SettleStatus=['1']))['Data']
        self.assertEqual(period['RecordCount'], 1)
        self.assertEqual(period['Data'][0]['BetMoney'], 3.0)

        detail = sim.api_bet_date_detail(dict(q, date=[today], gameid=['2001'], SettleStatus=['1']))['Data']
        self.assertEqual(detail['RecordCount'], 1)
        self.assertEqual(detail['DataList'][0]['BetId'], 991001)


if __name__ == '__main__':
    unittest.main()
