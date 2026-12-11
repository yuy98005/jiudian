#!/usr/bin/env python3
"""Replay sim period boundaries with synthetic state, without HTTP or Go."""

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from qa_slot_lock import SlotBusy, slot_lease

TOOLS = Path(__file__).resolve().parent
SLOT = 93


def replay(samples, state):
    sys.path.insert(0, str(TOOLS.parent / 'shared'))
    import sim

    if not sim.STATE_ISOLATED or Path(sim.STATE_FILE) != state:
        raise RuntimeError('fixed-clock replay requires private state')
    rows = []
    for game in samples['games']:
        for window, fixed_time in zip(samples['windows'], game['times'], strict=True):
            fixed = datetime.fromisoformat(samples['date'] + 'T' + fixed_time)
            fixed = fixed.replace(tzinfo=ZoneInfo(samples['timezone']))
            state.write_text(json.dumps({'time_freeze_by_game': {str(game['id']): fixed.timestamp()}}))
            info = sim.period_info(game_id=game['id'])
            expected_period = game['next_period'] if window == 'next' else game['period']
            expected_closed = window == 'closed'
            close_cd_ok = (info['close_cd'] > 1 if window in ('open', 'next')
                           else info['close_cd'] == (1 if window == 'preclose' else 0))
            passed = (info['period_no'] == expected_period and info['is_closed'] == expected_closed
                      and close_cd_ok and (window != 'next' or info['prev_no'] == game['period']))
            rows.append({'game_id': game['id'], 'window': window, 'fixed_time': fixed.isoformat(),
                         'expected_period': expected_period, 'expected_closed': expected_closed,
                         'period': info['period_no'], 'closed': info['is_closed'],
                         'close_cd': info['close_cd'], 'passed': passed})
    return rows


def run_worker(path):
    with tempfile.TemporaryDirectory(prefix='qa-fixed-clock-') as directory:
        state, bets = (Path(directory) / name for name in ('state.json', 'bets.json'))
        state.write_text('{}')
        bets.write_text('[]')
        env = dict(os.environ, DAXIN_STATE_FILE=str(state), DAXIN_BETS_FILE=str(bets),
                   DAXIN_STATE_ISOLATION_DIR=directory, DAXIN_ISOLATE_STATE='1')
        output = subprocess.check_output([sys.executable, __file__, '--sample', str(path),
                                          '--worker-dir', directory], env=env, text=True, timeout=30)
        return json.loads(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sample', type=Path, default=TOOLS / 'qa_fixed_clock_samples.json')
    parser.add_argument('--worker-dir', type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker_dir:
        samples = json.loads(args.sample.read_text())
        os.environ['TZ'] = samples['timezone']
        time.tzset()
        print(json.dumps(replay(samples, args.worker_dir / 'state.json')))
        return 0
    try:
        with slot_lease(SLOT):
            first = run_worker(args.sample)
            second = run_worker(args.sample)
    except SlotBusy as exc:
        parser.exit(1, str(exc) + '\n')
    passed = len(first) == 20 and first == second and all(row['passed'] for row in first)
    print(json.dumps({'passed': passed, 'slot': SLOT, 'identical_runs': first == second,
                      'windows': first}, indent=2))
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(main())
