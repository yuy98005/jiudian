#!/usr/bin/env python3
"""Replay scheduler events into a local, in-memory QA alert inbox."""

import argparse
import json
import re
from pathlib import Path

EVENT = re.compile(
    r'\b(draw_missing|draw_recovered|draw_retry_expired) game_id=([0-9]{4}) '
    r'period_no=([0-9]{11,12})(?=\s|$)'
)


def replay(lines):
    active = set()
    inbox = []
    for line in lines:
        match = EVENT.search(line)
        if not match:
            continue
        event, game, period = match.groups()
        key = int(game), period
        if event == 'draw_missing' and key not in active:
            active.add(key)
            state = 'opened'
        elif event == 'draw_recovered' and key in active:
            active.remove(key)
            state = 'resolved'
        else:
            # Expiry stops scheduler retrying; it is not a recovery.
            continue
        inbox.append({'game_id': key[0], 'period_no': period, 'state': state})
    return inbox, [{'game_id': game, 'period_no': period} for game, period in sorted(active)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('scheduler_log', type=Path)
    args = parser.parse_args()
    with args.scheduler_log.open() as log:
        inbox, active = replay(log)
    expected = {'game_id': 2001, 'period_no': '20261209001'}
    passed = not active and inbox == [dict(expected, state=s) for s in ('opened', 'resolved')]
    print(json.dumps({'passed': passed, 'sink': 'local QA inbox', 'received': inbox,
                      'unresolved': active}, indent=2))
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(main())
