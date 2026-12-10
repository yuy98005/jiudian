import sys, os, unittest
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

    def test_close_only_affects_target_game(self):
        sim.handle('/Period/FastClose', {}, {}, game_id=2001, end='agent')
        self.assertTrue(_status(2001), 'FastClose 后 GetStatus(2001) 应报停押')
        self.assertFalse(_status(2300), 'GetStatus(2300) 不应受 2001 停押影响')

    def test_reopen_restores(self):
        sim.handle('/Period/FastClose', {}, {}, game_id=2001, end='agent')
        sim.handle('/Period/FastOpen', {}, {}, game_id=2001, end='agent')
        self.assertFalse(_status(2001), 'FastOpen 后 GetStatus(2001) 应恢复')

    def test_money_path_blocked_per_game(self):
        sim.handle('/Period/FastClose', {}, {}, game_id=2001, end='agent')
        st = sim._state()
        self.assertTrue(sim._game_fast_closed(st, 2001), '钱路判定层：2001 应停押')
        self.assertFalse(sim._game_fast_closed(st, 2300), '钱路判定层：2300 正常')
        # place_bet 级别：2001 投注被拒、2300 不因 2001 停押被拒
        item = [{'BetNo': 200101, 'BetNoFullName': '冠军 大', 'Odds': 1.98, 'Money': 1}]
        r_closed = sim.place_bet(item, account='huiyuan1111', game_id=2001)
        self.assertEqual(r_closed.get('Status'), 2, '停押游戏投注必须拒绝')
        self.assertIn('封盘', str(r_closed.get('Data')))
        sim.handle('/Period/FastOpen', {}, {}, game_id=2001, end='agent')
        r_open = sim.place_bet(item, account='huiyuan1111', game_id=2001)
        self.assertNotEqual(r_open.get('Status'), 2, '恢复开盘后投注不再因封盘被拒')


if __name__ == '__main__':
    unittest.main()
