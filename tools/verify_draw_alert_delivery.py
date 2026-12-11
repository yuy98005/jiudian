#!/usr/bin/env python3
"""Replay scheduler events into a local, in-memory QA alert inbox."""

import argparse
import http.client
import json
import re
import sqlite3
import tempfile
import threading
from contextlib import closing, contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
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


@contextmanager
def qa_receiver(database):
    class Receiver(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_POST(self):
            if self.path != '/events':
                self.send_error(404)
                return
            try:
                size = int(self.headers.get('Content-Length', '0'))
                if not 0 < size <= 128:
                    raise ValueError
                event, game, period = EVENT.fullmatch(self.rfile.read(size).decode()).groups()
            except (ValueError, AttributeError):
                self.send_error(400)
                return
            key = (int(game), period)
            with closing(sqlite3.connect(database)) as db, db:
                if event == 'draw_missing':
                    changed = db.execute('INSERT OR IGNORE INTO active VALUES (?, ?)', key).rowcount
                    state = 'opened'
                elif event == 'draw_recovered':
                    changed = db.execute('DELETE FROM active WHERE game = ? AND period = ?', key).rowcount
                    state = 'resolved'
                else:
                    changed = 0
                if changed:
                    db.execute('INSERT INTO inbox VALUES (?, ?, ?)', (*key, state))
            self.send_response(204)
            self.end_headers()

    with HTTPServer(('127.0.0.1', 0), Receiver) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join()


def http_rehearsal(lines):
    events = [match.group() for line in lines if (match := EVENT.search(line))]
    if len(events) != 2 or not events[0].startswith('draw_missing ') or not events[1].startswith('draw_recovered '):
        raise ValueError('expected one missing event followed by one recovery in fixture log')
    missing, recovered = events
    _, game, period = EVENT.fullmatch(missing).groups()
    other = f'game_id=2102 period_no={period}'

    def post(port, bodies):
        for body in bodies:
            with closing(http.client.HTTPConnection('127.0.0.1', port, timeout=5)) as conn:
                conn.request('POST', '/events', body=body)
                response = conn.getresponse()
                if response.status != 204:
                    raise RuntimeError('QA receiver returned HTTP %d' % response.status)
                response.read()

    with tempfile.TemporaryDirectory(prefix='qa-draw-alert-') as directory:
        database = Path(directory) / 'inbox.sqlite'
        with closing(sqlite3.connect(database)) as db, db:
            db.executescript('CREATE TABLE active (game INT, period TEXT, PRIMARY KEY (game, period));'
                             'CREATE TABLE inbox (game INT, period TEXT, state TEXT);')
        with qa_receiver(database) as port:
            post(port, [missing, missing, 'draw_missing ' + other])
        with qa_receiver(database) as port:
            post(port, [missing, 'draw_retry_expired ' + other, recovered, recovered])
        with closing(sqlite3.connect(database)) as db:
            inbox = db.execute('SELECT game, period, state FROM inbox ORDER BY rowid').fetchall()
            active = db.execute('SELECT game, period FROM active ORDER BY game, period').fetchall()
    checks = {
        'http_delivered_open_and_recovery_once': inbox == [
            (int(game), period, 'opened'), (2102, period, 'opened'), (int(game), period, 'resolved'),
        ],
        'other_game_stays_open_after_expiry': active == [(2102, period)],
    }
    return {'passed': all(checks.values()), 'sink': 'loopback HTTP and temporary SQLite',
            'receiver_restarted': True, 'checks': checks, 'received': inbox, 'unresolved': active}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('scheduler_log', type=Path)
    parser.add_argument('--http', action='store_true', help='exercise HTTP delivery and receiver restart locally')
    args = parser.parse_args()
    with args.scheduler_log.open() as log:
        if args.http:
            report = http_rehearsal(log)
            print(json.dumps(report, indent=2))
            return 0 if report['passed'] else 1
        inbox, active = replay(log)
    expected = {'game_id': 2001, 'period_no': '20261209001'}
    passed = not active and inbox == [dict(expected, state=s) for s in ('opened', 'resolved')]
    print(json.dumps({'passed': passed, 'sink': 'local QA inbox', 'received': inbox,
                      'unresolved': active}, indent=2))
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(main())
