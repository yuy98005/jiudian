import sys, os, time, unittest, json
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import daxin_test_isolation  # noqa: F401 必须先于 sim
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'shared'))
import sim


def _status(gid):
    r = sim.handle('/App/GetStatus', {}, {}, game_id=gid, end='agent')
    return (r.get('Data') or {}).get('IsGameFastClosed')


class FastClosePerGameLoopTest(unittest.TestCase):
    """按游戏停押闭环：FastClose/FastOpen 无参数（真实 JS 契约），游戏上下文按
    referer 推断；状态必须按游戏隔离并在 GetStatus/投注钱路同时生效。"""

    def tearDown(self):
        sim.handle('/Period/FastOpen', {}, {}, game_id=2001, end='agent')
        sim.handle('/Period/FastOpen', {}, {}, game_id=2300, end='agent')

    def test_fastclose_skips_go_sync_when_state_isolated(self):
        with mock.patch.object(sim, 'STATE_ISOLATED', True), \
                mock.patch.object(sim, '_go_admin_token', return_value='unit-admin-token'), \
                mock.patch('urllib.request.urlopen') as urlopen:
            sim.handle('/Period/FastClose', {}, {}, game_id=2001, end='agent')
        urlopen.assert_not_called()

    def test_fastclose_sync_writes_control_when_shared_state(self):
        class FakeResponse:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        with mock.patch.dict(os.environ, {'DAXIN_STATE_ISOLATED': '0', 'DAXIN_GO_CONTROL_SYNC': '1'}), \
                mock.patch.object(sim, 'STATE_ISOLATED', False), \
                mock.patch.object(sim, '_go_admin_token', return_value='unit-admin-token'), \
                mock.patch('urllib.request.urlopen', return_value=FakeResponse()) as urlopen:
            sim.handle('/Period/FastClose', {}, {}, game_id=2001, end='agent')
        self.assertEqual(urlopen.call_count, 1)
        req = urlopen.call_args[0][0]
        self.assertEqual(req.full_url, 'http://127.0.0.1:19000/api/draw/control/close')
        self.assertEqual(req.get_header('X-admin-token'), 'unit-admin-token')
        payload = json.loads(req.data.decode('utf-8'))
        self.assertEqual(payload['gameId'], 2001)
        self.assertEqual(payload['actor'], 'agent-sim')

    def test_close_only_affects_target_game(self):
        sim.handle('/Period/FastClose', {}, {}, game_id=2001, end='agent')
        self.assertTrue(_status(2001), 'FastClose 后 GetStatus(2001) 应报停押')
        self.assertFalse(_status(2300), 'GetStatus(2300) 不应受 2001 停押影响')

    def test_reopen_restores(self):
        sim.handle('/Period/FastClose', {}, {}, game_id=2001, end='agent')
        sim.handle('/Period/FastOpen', {}, {}, game_id=2001, end='agent')
        self.assertFalse(_status(2001), 'FastOpen 后 GetStatus(2001) 应恢复')

    @mock.patch.object(sim, 'is_business_open', return_value=True)
    def test_money_path_blocked_per_game(self, _business_open):
        sim.handle('/Period/FastClose', {}, {}, game_id=2001, end='agent')
        st = sim._state()
        self.assertTrue(sim._game_fast_closed(st, 2001), '钱路判定层：2001 应停押')
        self.assertFalse(sim._game_fast_closed(st, 2300), '钱路判定层：2300 正常')
        # place_bet 级别：用合法 betno + 开盘窗口 ts 注入，确保拒绝只可能来自停押
        # 2001 与 2300 OpenPhase 不同（相位差 60 秒），必须找两者同时开盘的窗口，
        # 否则会把“2300 恰逢封盘”误判成跨游戏停押串状态。
        open_ts = None
        now = time.time()
        for delta in range(0, 1800, 10):
            t = now + delta
            i1 = sim.period_info(t, game_id=2001)
            i3 = sim.period_info(t, game_id=2300)
            if (not i1.get('is_closed') and int(i1.get('close_cd') or 0) > 30
                    and not i3.get('is_closed') and int(i3.get('close_cd') or 0) > 30):
                open_ts = t
                break
        if open_ts is None:
            self.skipTest('找不到两游戏同时开盘窗口')
        item = [{'BetNo': 200201, 'BetNoFullName': '冠亚 大', 'Odds': 2.1982, 'BetMoney': 1}]
        r_closed = sim.place_bet(item, account='huiyuan1111', game_id=2001, ts=open_ts)
        self.assertEqual(r_closed.get('Status'), 2, '停押游戏投注必须拒绝')
        self.assertIn('封盘', str(r_closed.get('Data')))
        # 2300 同时可注（跨游戏隔离的钱路证据）
        item3 = [{'BetNo': 1300201, 'BetNoFullName': '大', 'Odds': 1.9829, 'BetMoney': 1}]
        r_other = sim.place_bet(item3, account='huiyuan1111', game_id=2300, ts=open_ts)
        self.assertNotEqual(r_other.get('Status'), 2, '2300 不应受 2001 停押影响')
        sim.handle('/Period/FastOpen', {}, {}, game_id=2001, end='agent')
        r_open = sim.place_bet(item, account='huiyuan1111', game_id=2001, ts=open_ts)
        items = (r_open.get('Data') or {}).get('BetItems') or []
        self.assertEqual(r_open.get('Status'), 1, '恢复开盘后投注应受理')
        self.assertEqual(items[0].get('Status') if items else 0, 1, '恢复开盘后注项应成功')


if __name__ == '__main__':
    unittest.main()
