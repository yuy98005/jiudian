#!/usr/bin/env python3
"""RIZ-1286: compare the archived, built, and group1-served personal templates."""
import argparse
import hashlib
import http.client
import json
from pathlib import Path
import subprocess

from qa_slot_lock import slot_lease

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = Path('daxin-admin/capture/grab3')
SHELL_MIRROR = Path('daxin-static/site/assets/c2.gs2566762andapple.com')
WEBROOT = Path('daxin-frontend/webroot')
TEMPLATES = {
    '/Htmls/password.html': ARCHIVE / 'templatesshell/Htmls/password.html',
    '/g/Htmls/SecurityInfo/securityinfo.html': ARCHIVE / 'templatesgame/Htmls/SecurityInfo/securityinfo.html',
    '/Htmls/BindOTP/bindOTP.html': SHELL_MIRROR / 'Htmls/BindOTP/bindOTP.html',
    '/Htmls/SetUserSafePassword/SetUserSafePassword.html': SHELL_MIRROR / 'Htmls/SetUserSafePassword/SetUserSafePassword.html',
}
BOM = b'\xef\xbb\xbf'


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def check(route, archived_path):
    built_path = WEBROOT / route.lstrip('/')
    archived, built = (ROOT / archived_path).read_bytes(), (ROOT / built_path).read_bytes()
    relation = ('identical' if archived == built else 'bom_only'
                if archived.removeprefix(BOM) == built.removeprefix(BOM) else 'different')
    row = {'route': route, 'archive': str(archived_path), 'local_file': str(built_path),
           'archive_sha256': sha256(archived), 'local_sha256': sha256(built), 'archive_vs_local': relation}
    # Direct loopback connection: no proxy, redirects, session, or API requests.
    conn = http.client.HTTPConnection('127.0.0.1', 18182, timeout=5)
    try:
        conn.request('GET', route)
        with conn.getresponse() as response:
            body = response.read()
            mime = response.getheader('Content-Type', '').split(';', 1)[0].strip().lower()
            row.update(http=response.status, mime=mime, response_sha256=sha256(body),
                       response_matches_local=body == built)
    except (OSError, http.client.HTTPException) as exc:
        row['error'] = type(exc).__name__
    finally:
        conn.close()
    row['passed'] = (relation != 'different' and row.get('http') == 200 and row.get('mime') == 'text/html'
                     and row.get('response_matches_local') is True)
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, help='New JSON evidence file')
    args = parser.parse_args()
    with slot_lease(1):
        rows = [check(route, archive) for route, archive in TEMPLATES.items()]
    passed = all(row['passed'] for row in rows)
    report = {'source': 'group1-local-sim', 'origin': 'http://127.0.0.1:18182',
              'checkout': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
              'scope': 'static GET only; no login or interaction', 'templates': rows, 'passed': passed}
    with args.output.open('x', encoding='utf-8') as handle:
        json.dump(report, handle, indent=2)
        handle.write('\n')
    print(f"{sum(row['passed'] for row in rows)}/{len(rows)} passed: {args.output}")
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(main())
