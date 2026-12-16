"""Private member sim fixture for the RIZ-1295 WebKit matrix."""

from contextlib import contextmanager
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import urlsplit

from cryptography.hazmat.primitives import serialization

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import sim_ephemeral_fixture  # noqa: E402

ACCOUNT = 'riz1295fixture'
SECRET_ASSET = '/Areas/H5/Scripts/Secret/Secret.js'
EXPECTED_NOTICES = [
    {'time': f'2026-01-0{i} 12:00:00', 'content': f'RIZ-1295 synthetic notice {i}'}
    for i in (3, 2, 1)
]


def fixture_state():
    return {
        'open': True, 'paused': False, 'balance': 100, 'credit': 100,
        'agent_accounts': [{
            'MemberId': 991295, 'MemberLevel': 11, 'Account': ACCOUNT, 'CustomAccount': ACCOUNT,
            'IsCustomAccount': True, 'Balance': 100, 'Amount': 100, 'ReturnWaterDone': True,
            'OtpDone': True, 'CustomDone': True, 'AgreementDone': False,
        }],
        'agent_notices': [
            {'NoticeId': 3 - index, 'IsUsed': True, 'IsMemberEnabled': True,
             'CreatedTime': row['time'], 'NoticeContent': row['content']}
            for index, row in enumerate(EXPECTED_NOTICES)
        ],
    }


def load_member_handler(root, temp):
    server = root / 'daxin-member/server.py'
    source = server.read_text(encoding='utf-8')
    # Adapt the legacy server in memory before execution; never import its main-checkout paths.
    paths = (
        ("'/opt/workspaces/other-project/shared'", repr(str(root / 'shared'))),
        ("'/opt/ops/tmp/mock-404.log'", repr(str(temp / 'mock-404.log'))),
    )
    if source.count('/opt/') != len(paths):
        raise RuntimeError('Unexpected absolute path in member sim')
    for old, new in paths:
        if source.count(old) != 1:
            raise RuntimeError('Member sim path changed; review the isolation adapter')
        source = source.replace(old, new)
    module = {'__file__': str(server), '__name__': 'riz1295_private_member'}
    exec(compile(source, str(server), 'exec'), module)
    sim = module['sim']
    if (sim is None or Path(sim.__file__).resolve() != root / 'shared/sim.py'
            or not sim.STATE_ISOLATED or Path(sim.STATE_FILE) != temp / 'state.json'
            or Path(sim.BETS_FILE) != temp / 'bets.json'):
        raise RuntimeError('Member sim did not load from the isolated worktree')
    module['entry_security']._SESSION_SECRET_FILE = str(temp / 'session-secret')
    sim._GO_CONTROL_CACHE['checked'] = True

    private, _public, modulus = sim_ephemeral_fixture.generate_keypair(temp)
    sim._RSA_PRIV = serialization.load_pem_private_key(private.read_bytes(), password=None)
    js = (root / 'daxin-member/webroot' / SECRET_ASSET.lstrip('/')).read_text(encoding='utf-8')
    js, matches = re.subn(r'const pk = "[0-9a-fA-F]+";',
                          f'const pk = "{modulus}";', js)
    if matches != 1:
        raise RuntimeError('Expected one browser fixture RSA modulus')
    www_key = temp / 'Secret.js'
    www_key.write_text(js, encoding='utf-8')

    class FixtureHandler(module['Handler']):
        def translate_path(self, path):
            if urlsplit(path).path == SECRET_ASSET:
                return str(www_key)
            return super().translate_path(path)

    return FixtureHandler


@contextmanager
def member_sim(root):
    # Each matrix case already runs in a separate subprocess.
    if any(name in sys.modules for name in ('sim', 'sim_isolation', 'entry_security')):
        raise RuntimeError('Start the fixture in a fresh case process')
    with TemporaryDirectory(prefix='riz1295-member-') as directory:
        temp = Path(directory)
        state, bets = temp / 'state.json', temp / 'bets.json'
        state.write_text(json.dumps(fixture_state()), encoding='utf-8')
        bets.write_text('[]', encoding='utf-8')
        os.environ.update(DAXIN_STATE_FILE=str(state), DAXIN_BETS_FILE=str(bets),
                          DAXIN_STATE_ISOLATION_DIR=str(temp))
        with ThreadingHTTPServer(('127.0.0.1', 0), load_member_handler(root, temp)) as server:
            worker = Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                yield f'http://127.0.0.1:{server.server_port}'
            finally:
                server.shutdown()
                worker.join()
