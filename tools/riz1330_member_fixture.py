"""Private member sim for the RIZ-1330 WebKit probes."""

from collections import Counter
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import socket
import sys
from tempfile import TemporaryDirectory
from threading import Lock, Thread
import time

MEMBER_ID = 991330


def require_isolation(parser):
    if ({name for _, name in socket.if_nameindex()} != {'lo'}
            or os.readlink('/proc/self/ns/net') == os.readlink('/proc/1/ns/net')):
        parser.error('Run in a private loopback-only network namespace')
    overrides = ('DAXIN_MEMBER_LOCAL', 'DAXIN_STATE_FILE', 'DAXIN_BETS_FILE',
                 'DAXIN_STATE_ISOLATION_DIR', 'DAXIN_USE_SHARED_STATE',
                 'DAXIN_SESSION_BRIDGE_SECRET', 'DAXIN_ADMIN_TOKEN')
    if any(os.environ.get(key) for key in overrides):
        parser.error('Run without endpoint, state or credential overrides')


def load_member_server(root, temp):
    server = root / 'daxin-member/server.py'
    source = server.read_text(encoding='utf-8')
    paths = (
        ("'/opt/ops/tmp/mock-404.log'", repr(str(temp / 'mock-404.log'))),
    )
    # Replace legacy paths before execution and never run the server's __main__ scheduler.
    if source.count('/opt/') != len(paths) or any(source.count(old) != 1 for old, _ in paths):
        raise RuntimeError('Member sim paths changed; review the isolation adapter')
    for old, new in paths:
        source = source.replace(old, new)
    module = {'__file__': str(server), '__name__': 'riz1330_private_member'}
    exec(compile(source, str(server), 'exec'), module)
    return module


@contextmanager
def member_sim(root, open_times=None, state_path=None, dobet_bridge=None):
    if any(name in sys.modules for name in ('sim', 'sim_isolation', 'entry_security')):
        raise RuntimeError('Start the fixture in a fresh probe process')
    os.environ['TZ'] = 'Asia/Shanghai'
    time.tzset()
    clocks = {gid: time.mktime(time.strptime(text, '%Y-%m-%d %H:%M:%S'))
              for gid, text in (open_times or {}).items()}
    with TemporaryDirectory(prefix='riz1330-member-') as directory:
        temp = Path(directory)
        state_path = Path(state_path) if state_path else temp / 'state.json'
        bets_path = temp / 'bets.json'
        state = {
            'open': True, 'paused': False, 'balance': 100, 'credit': 100, 'agent_notices': [],
            'agent_accounts': [{
                'MemberId': MEMBER_ID, 'MemberLevel': 11, 'Account': 'riz1330fixture',
                'CustomAccount': 'riz1330fixture', 'IsCustomAccount': True, 'Balance': 100,
                'Amount': 100, 'ReturnWaterDone': True, 'OtpDone': True,
                'CustomDone': True, 'AgreementDone': True,
            }],
        }
        if clocks:
            state.update(time_freeze_by_game=clocks, time_freeze_ts=clocks[2001])
        state_path.write_text(json.dumps(state), encoding='utf-8')
        empty_bets = b'[]\n'
        bets_path.write_bytes(empty_bets)
        os.environ.update(DAXIN_STATE_FILE=str(state_path), DAXIN_BETS_FILE=str(bets_path),
                          DAXIN_STATE_ISOLATION_DIR=str(temp))
        module = load_member_server(root, temp)
        sim = module['sim']
        security = module['entry_security']
        if (sim is None or Path(sim.__file__).resolve() != root / 'shared/sim.py'
                or not sim.STATE_ISOLATED or Path(sim.STATE_FILE) != state_path
                or Path(sim.BETS_FILE) != bets_path):
            raise RuntimeError('Member sim did not load from the isolated worktree')
        security._SESSION_SECRET_FILE = str(temp / 'session-secret')
        sim._GO_CONTROL_CACHE['checked'] = True
        for gid, ts in clocks.items():
            if not sim.is_business_open(ts) or sim.period_info(ts, game_id=gid)['is_closed']:
                raise RuntimeError(f'Fixture clock is not open for game {gid}')
        cookie = security.issue_member_session(MEMBER_ID, sim.session_create(MEMBER_ID, 'member'))
        odds_clocks = Counter()
        denied = []
        lock = Lock()
        audit = {}

        class FixtureHandler(module['Handler']):
            def do_POST(self):
                raw = self.path.split('?', 1)[0]
                while raw.startswith('/(S('):
                    raw = raw[raw.find(')/') + 1:]
                if dobet_bridge and raw.rstrip('/').lower().endswith('/bet/dobet'):
                    self.route('POST')
                    return
                denied.append('POST')
                self.send_error(405)

            def mock_api(self, path, query, body):
                endpoint = path.rstrip('/').lower()
                if endpoint.endswith('/bet/dobet'):
                    if dobet_bridge:
                        dobet_bridge(self, path, query, body)
                        return
                    denied.append('DoBet')
                    self.send_error(405)
                    return
                if clocks and endpoint.endswith('/bet/getbetdata'):
                    gid = self.request_game_id(query)
                    if gid not in clocks:
                        denied.append('unmapped_clock')
                        self.send_error(400)
                        return
                    # Pass the same per-game clock to period and business-hours checks.
                    query = dict(query, _sim_ts=[str(clocks[gid])])
                    with lock:
                        odds_clocks[str(gid)] += 1
                return super().mock_api(path, query, body)

        with ThreadingHTTPServer(('127.0.0.1', 0), FixtureHandler) as server:
            worker = Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                yield f'http://127.0.0.1:{server.server_port}', cookie, audit
            finally:
                server.shutdown()
                worker.join()
        audit.update(timezone='Asia/Shanghai', clocked_odds_requests=dict(sorted(odds_clocks.items())),
                     server_denials=denied, fixture_bets_unchanged=bets_path.read_bytes() == empty_bets)
