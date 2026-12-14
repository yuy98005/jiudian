#!/usr/bin/env python3
"""RIZ-1313 startup configuration rejection matrix in an isolated namespace."""
import argparse
import hashlib
import io
import json
import os
import socket
import subprocess
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GO = '/usr/local/go/bin/go'
CASES = (
    ('missing_db', 'DAXIN_DATABASE_URL', None, 'DAXIN_DATABASE_URL or DAXIN_DB_PASSWORD missing'),
    ('missing_jwt', 'DAXIN_JWT_SECRET', None, 'DAXIN_JWT_SECRET missing'),
    ('missing_admin', 'DAXIN_ADMIN_TOKEN', None, 'DAXIN_ADMIN_TOKEN missing'),
    ('missing_bridge', 'DAXIN_SESSION_BRIDGE_SECRET', None, 'DAXIN_SESSION_BRIDGE_SECRET missing'),
    ('missing_bridge_state', 'DAXIN_BRIDGE_STATE_FILE', None, 'DAXIN_BRIDGE_STATE_FILE missing'),
    ('short_admin', 'DAXIN_ADMIN_TOKEN', 'short', 'DAXIN_ADMIN_TOKEN too short'),
    ('default_jwt', 'DAXIN_JWT_SECRET', 'dev-secret-change-in-prod', 'DAXIN_JWT_SECRET uses development default'),
    ('empty_password_enabled', 'DAXIN_AUTH_ALLOW_EMPTY_PASSWORD', 'true',
     'DAXIN_AUTH_ALLOW_EMPTY_PASSWORD must be explicitly false in prod'),
    ('empty_password_unspecified', 'DAXIN_AUTH_ALLOW_EMPTY_PASSWORD', None,
     'DAXIN_AUTH_ALLOW_EMPTY_PASSWORD must be explicitly false in prod'),
    ('draw_auto', 'DAXIN_DRAW_SOURCE', 'auto', 'DAXIN_DRAW_SOURCE must be official in prod'),
    ('draw_local', 'DAXIN_DRAW_SOURCE', 'local', 'DAXIN_DRAW_SOURCE must be official in prod'),
    ('draw_typo', 'DAXIN_DRAW_SOURCE', 'offical', 'DAXIN_DRAW_SOURCE invalid'),
    ('env_typo', 'DAXIN_ENV', 'production', 'DAXIN_ENV invalid'),
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('revision')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if {name for _, name in socket.if_nameindex()} != {'lo'}:
        parser.error('requires a private loopback-only network namespace')
    revision = subprocess.check_output(
        ['git', 'rev-parse', '--verify', '--end-of-options', args.revision + '^{commit}'],
        cwd=ROOT, text=True).strip()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    archive = subprocess.check_output(['git', 'archive', revision, 'daxin-server'], cwd=ROOT)
    with tempfile.TemporaryDirectory(prefix='qa-release-rejections-') as directory:
        work = Path(directory)
        with tarfile.open(fileobj=io.BytesIO(archive)) as snapshot:
            snapshot.extractall(work, filter='data')
        binary = work / 'daxin-srv'
        build_env = {
            'PATH': '/usr/local/go/bin:/usr/bin:/bin', 'HOME': str(Path.home()),
            'GOENV': 'off', 'GOTOOLCHAIN': 'local', 'GOPROXY': 'off', 'GOSUMDB': 'off',
        }
        subprocess.run([GO, 'build', '-o', str(binary), './cmd/server'],
                       cwd=work / 'daxin-server', env=build_env, check=True, timeout=120,
                       stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        state = work / 'state.json'
        state.write_text('{"member_sessions":{}}', encoding='utf-8')
        baseline = {
            'DAXIN_ENV': 'prod',
            'DAXIN_DATABASE_URL': 'host=%s user=synthetic dbname=synthetic sslmode=disable connect_timeout=1' % work,
            'DAXIN_REDIS_ADDR': '127.0.0.1:1',
            'DAXIN_DRAW_OFFICIAL_BASE_URL': 'http://127.0.0.1:1',
            'DAXIN_AUTH_ALLOW_EMPTY_PASSWORD': 'false',
            'DAXIN_DRAW_SOURCE': 'official',
            'DAXIN_BRIDGE_STATE_FILE': str(state),
        }
        baseline.update({key: os.urandom(32).hex() for key in
                         ('DAXIN_JWT_SECRET', 'DAXIN_ADMIN_TOKEN', 'DAXIN_SESSION_BRIDGE_SECRET')})
        rows = {}
        for name, key, value, reason in (*CASES, ('valid_config_control', None, None, 'store init failed:')):
            env = baseline.copy()
            if key is not None:
                if value is None:
                    env.pop(key)
                else:
                    env[key] = value
            proc = subprocess.run([str(binary)], env=env, cwd=work, capture_output=True,
                                  text=True, timeout=5)
            stderr = proc.stderr or ''
            passed = (
                proc.returncode != 0 and reason in stderr
                and (('config validation failed:' in stderr) == (key is not None))
                and (key is None or 'store init failed:' not in stderr)
            )
            rows[name] = {'passed': passed, 'expected_reason': reason, 'exit_code': proc.returncode,
                          'config_rejection': 'config validation failed:' in stderr}
        summary = {
            'ticket': 'RIZ-1313', 'revision': revision,
            'binary_sha256': hashlib.sha256(binary.read_bytes()).hexdigest(),
            'scope': 'startup configuration only; private build, no service dependencies, no shared database',
            'passed': all(row['passed'] for row in rows.values()), 'cases': rows,
        }
        (out / 'result.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n')
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0 if summary['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
