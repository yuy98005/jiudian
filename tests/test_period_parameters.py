#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""A4 回归：9 游戏期号格式、周期、相位、封盘窗口与跨午夜滚动。"""
import os, sys, time, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'shared'))
import daxin_test_isolation  # noqa: F401
import sim


def ts(s):
    return time.mktime(time.strptime(s, '%Y-%m-%d %H:%M:%S'))


class PeriodParametersTest(unittest.TestCase):
    REAL_CONFIGS = {
        2001: (180, 70, 27, 3, 480, 380),
        2002: (75, -15, 16, 4, 1152, 912),
        2003: (300, 190, 75, 3, 288, 229),
        2102: (180, 10, 27, 3, 480, 380),
        2103: (75, -45, 16, 4, 1152, 912),
        2202: (180, 10, 35, 3, 480, 380),
        2203: (75, -45, 22, 4, 1152, 912),
        2300: (180, 10, 35, 3, 480, 380),
        2301: (75, -45, 22, 4, 1152, 912),
    }

    REAL_SAMPLES = {
        2001: ('2026-12-08 23:21:22', '20261208467', False),
        2002: ('2026-12-08 23:21:44', '202612081122', False),
        2003: ('2026-12-08 23:21:56', '20261208280', True),
        2102: ('2026-12-08 23:22:08', '20261208468', False),
        2103: ('2026-12-08 23:22:21', '202612081123', False),
        2202: ('2026-12-08 23:22:34', '20261208468', False),
        2203: ('2026-12-08 23:22:47', '202612081123', True),
        2300: ('2026-12-08 23:23:00', '20261208468', False),
        2301: ('2026-12-08 23:23:13', '202612081124', False),
    }

    MIDNIGHT_TRANSITIONS = {
        2001: ('20261207480', '20261208001'),
        2002: ('202612071152', '202612080001'),
        2003: ('20261207288', '20261208001'),
        2102: ('20261207480', '20261208001'),
        2103: ('202612071152', '202612080001'),
        2202: ('20261207480', '20261208001'),
        2203: ('202612071152', '202612080001'),
        2300: ('20261207480', '20261208001'),
        2301: ('202612071152', '202612080001'),
    }

    def test_game_configs_match_real_matrix(self):
        for gid, row in self.REAL_CONFIGS.items():
            cfg = sim.game_config(gid)
            self.assertEqual((cfg['PeriodSeconds'], cfg['OpenPhase'], cfg['CloseBeforeDraw'], cfg['PeriodDigits'], cfg['PeriodsPerDay'], cfg['BusinessDayPeriods']), row, gid)

    def test_real_capture_current_period_and_close_state(self):
        for gid, (when, period_no, closed) in self.REAL_SAMPLES.items():
            info = sim.period_info(ts(when), gid)
            self.assertEqual(info['period_no'], period_no, gid)
            self.assertEqual(info['is_closed'], closed, gid)

    def test_close_window_and_draw_rollover_across_midnight(self):
        for gid, (old_no, new_no) in self.MIDNIGHT_TRANSITIONS.items():
            cfg = sim.game_config(gid)
            draw_ts = sim.period_no_to_ts(old_no, gid)
            close_ts = draw_ts - cfg['CloseBeforeDraw']

            before_close = sim.period_info(close_ts - 1, gid)
            self.assertEqual(before_close['period_no'], old_no, gid)
            self.assertFalse(before_close['is_closed'], gid)
            self.assertEqual(before_close['close_cd'], 1, gid)

            at_close = sim.period_info(close_ts, gid)
            self.assertEqual(at_close['period_no'], old_no, gid)
            self.assertTrue(at_close['is_closed'], gid)
            self.assertEqual(at_close['close_cd'], 0, gid)
            self.assertEqual(at_close['draw_cd'], cfg['CloseBeforeDraw'], gid)

            before_draw = sim.period_info(draw_ts - 1, gid)
            self.assertEqual(before_draw['period_no'], old_no, gid)
            self.assertTrue(before_draw['is_closed'], gid)
            self.assertEqual(before_draw['draw_cd'], 1, gid)

            at_draw = sim.period_info(draw_ts, gid)
            self.assertEqual(at_draw['period_no'], new_no, gid)
            self.assertEqual(at_draw['index'], 1, gid)
            self.assertFalse(at_draw['is_closed'], gid)
            self.assertEqual(at_draw['prev_no'], old_no, gid)

    def test_period_no_to_ts_inverse_for_transition_periods(self):
        for gid, (old_no, new_no) in self.MIDNIGHT_TRANSITIONS.items():
            for pno in (old_no, new_no):
                draw_ts = sim.period_no_to_ts(pno, gid)
                just_before = sim.period_info(draw_ts - 1, gid)
                self.assertEqual(just_before['period_no'], pno, (gid, pno))

    def test_recent_draw_period_widths(self):
        self.assertEqual(len(str(sim.recent_draws(1, 2001)[0]['PeriodNo'])), 11)
        self.assertEqual(len(str(sim.recent_draws(1, 2002)[0]['PeriodNo'])), 12)
        self.assertEqual(len(str(sim.recent_draws(1, 2103)[0]['PeriodNo'])), 12)
        self.assertEqual(len(str(sim.recent_draws(1, 2301)[0]['PeriodNo'])), 12)


if __name__ == '__main__':
    unittest.main(verbosity=2)
