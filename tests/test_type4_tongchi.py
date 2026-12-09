import sys, os, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'shared'))
import sim

class Type4TongchiTest(unittest.TestCase):
    """快三豹子通吃：真实证据（2300 GetDrawResults 多行一致）——
    三同号行 SumValue=0、大小/单双显示"通吃"；结算上大小单双注全输。"""

    def test_triple_display_fields(self):
        f = sim._type_draw_fields([5, 5, 5], 4)
        self.assertEqual(f['SumValue'], 0)
        self.assertEqual(f['BigSmall'], '通吃')
        self.assertEqual(f['SingleDouble'], '通吃')

    def test_normal_display_fields(self):
        f = sim._type_draw_fields([1, 4, 5], 4)  # 10点
        self.assertEqual(f['SumValue'], 10)
        self.assertEqual(f['BigSmall'], '小')
        self.assertEqual(f['SingleDouble'], '双')

    def test_triple_settlement_bigsmall_loses(self):
        # 豹子 5-5-5 = 15点本应"大"，但通吃规则下买大买小都输
        self.assertEqual(sim._betno_result_typed(1300201, [5, 5, 5], 2300), 'lose')  # 大
        self.assertEqual(sim._betno_result_typed(1300202, [5, 5, 5], 2300), 'lose')  # 小
        self.assertEqual(sim._betno_result_typed(1300301, [5, 5, 5], 2300), 'lose')  # 单
        self.assertEqual(sim._betno_result_typed(1300302, [5, 5, 5], 2300), 'lose')  # 双

    def test_normal_settlement_unaffected(self):
        # 4-4-5 = 13点 非豹子：大赢小输、单赢双输
        self.assertEqual(sim._betno_result_typed(1300201, [4, 4, 5], 2300), 'win')
        self.assertEqual(sim._betno_result_typed(1300202, [4, 4, 5], 2300), 'lose')
        self.assertEqual(sim._betno_result_typed(1300301, [4, 4, 5], 2300), 'win')
        self.assertEqual(sim._betno_result_typed(1300302, [4, 4, 5], 2300), 'lose')
        # 1-4-5 = 10点：小赢、双赢
        self.assertEqual(sim._betno_result_typed(1300202, [1, 4, 5], 2300), 'win')
        self.assertEqual(sim._betno_result_typed(1300302, [1, 4, 5], 2300), 'win')

if __name__ == '__main__':
    unittest.main()
