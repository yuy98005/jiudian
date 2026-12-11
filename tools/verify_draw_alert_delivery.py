#!/usr/bin/env python3
"""Replay scheduler events into a local, in-memory QA alert inbox."""

import argparse
import hashlib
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
EVENT_ID = re.compile(r'[a-f0-9]{64}:[0-9]+')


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
                if not 0 < size <= 256:
                    raise ValueError
                identity, body = self.rfile.read(size).decode().split('\n', 1)
                if not EVENT_ID.fullmatch(identity):
                    raise ValueError
                event, game, period = EVENT.fullmatch(body).groups()
            except (ValueError, AttributeError):
                self.send_error(400)
                return
            key = (int(game), period)
            with closing(sqlite3.connect(database)) as db, db:
                inserted = db.execute('INSERT OR IGNORE INTO processed VALUES (?, ?)', (identity, body)).rowcount
                if not inserted:
                    stored, = db.execute('SELECT body FROM processed WHERE id = ?', (identity,)).fetchone()
                    if stored != body:
                        self.send_error(409)
                        return
                    changed = 0
                elif event == 'draw_missing':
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
    snapshot = ''.join(lines)
    digest = hashlib.sha256(snapshot.encode()).hexdigest()
    events = [(f'{digest}:{index}', match.group()) for index, line in enumerate(snapshot.splitlines())
              if (match := EVENT.search(line))]
    if len(events) != 2 or not events[0][1].startswith('draw_missing ') or not events[1][1].startswith('draw_recovered '):
        raise ValueError('expected one missing event followed by one recovery in fixture log')
    missing, recovered = events
    _, game, period = EVENT.fullmatch(missing[1]).groups()
    other = f'game_id=2102 period_no={period}'
    synthetic = hashlib.sha256(b'Draw alert QA synthetic events v1').hexdigest()
    other_missing = (synthetic + ':0', 'draw_missing ' + other)
    other_expired = (synthetic + ':1', 'draw_retry_expired ' + other)
    new_pair = [(synthetic + ':2', missing[1]), (synthetic + ':3', recovered[1])]

    def post(port, bodies, expected=204):
        for identity, body in bodies:
            with closing(http.client.HTTPConnection('127.0.0.1', port, timeout=5)) as conn:
                conn.request('POST', '/events', body=identity + '\n' + body)
                response = conn.getresponse()
                if response.status != expected:
                    raise RuntimeError('QA receiver returned HTTP %d' % response.status)
                response.read()

    with tempfile.TemporaryDirectory(prefix='qa-draw-alert-') as directory:
        database = Path(directory) / 'inbox.sqlite'
        with closing(sqlite3.connect(database)) as db, db:
            db.executescript('CREATE TABLE active (game INT, period TEXT, PRIMARY KEY (game, period));'
                             'CREATE TABLE inbox (game INT, period TEXT, state TEXT);'
                             'CREATE TABLE processed (id TEXT PRIMARY KEY, body TEXT NOT NULL);')
        query = 'SELECT game, period, state FROM inbox ORDER BY rowid'
        with qa_receiver(database) as port:
            post(port, [missing, missing, other_missing])
        with qa_receiver(database) as port:
            post(port, [missing, other_expired, recovered, recovered])
        with closing(sqlite3.connect(database)) as db:
            before = db.execute(query).fetchall()
        with qa_receiver(database) as port:
            post(port, events)
            post(port, [(missing[0], recovered[1])], expected=409)
            with closing(sqlite3.connect(database)) as db:
                after = db.execute(query).fetchall()
            post(port, new_pair)
        with closing(sqlite3.connect(database)) as db:
            inbox = db.execute(query).fetchall()
            active = db.execute('SELECT game, period FROM active ORDER BY game, period').fetchall()
    checks = {
        'http_delivered_open_and_recovery_once': before == [
            (int(game), period, 'opened'), (2102, period, 'opened'), (int(game), period, 'resolved'),
        ],
        'closed_pair_replay_does_not_notify_after_restart': after == before,
        'new_event_ids_for_same_period_are_not_suppressed': inbox == before + [
            (int(game), period, 'opened'), (int(game), period, 'resolved'),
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
