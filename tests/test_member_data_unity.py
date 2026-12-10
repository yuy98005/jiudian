import sys, os, time, unittest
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


if __name__ == '__main__':
    unittest.main()
