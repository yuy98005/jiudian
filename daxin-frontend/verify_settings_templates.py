#!/usr/bin/env python3
"""Compare admin frontend templates and assets with the archived admin pages."""
import argparse
import hashlib
import http.client
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from qa_slot_lock import slot_lease


FRONTEND = Path(__file__).resolve().parent
ARCHIVE = FRONTEND.parent / 'daxin-admin/capture/grab3'
WEBROOT = FRONTEND / 'webroot'
MIRROR_GAME = FRONTEND.parent / 'daxin-static/site/assets/2001c2.gs2566762andapple.com'
MIRROR_SHELL = MIRROR_GAME.with_name('c2.gs2566762andapple.com')
SUITES = {
    'settings': ('RIZ-1286', 'templatesgame/Htmls', 'g/Htmls', (
        'Setting/basic.html', 'Setting/odds.html', 'Setting/oddsreduce.html',
        'Setting/oddsdrop.html', 'Setting/betlimit.html', 'Setting/other.html',
    )),
    'operations': ('RIZ-1287', 'templatesshell/Htmls', 'Htmls', (
        'SubCompany/list.html', 'Notice/list.html', 'Operator/list.html',
        'Operator/loginlog.html', 'OperatorGroup/list.html', 'SystemLog/notice.html',
        'SystemLog/memberlogin.html', 'SystemLog/membermanage.html', 'followbet/list.html',
    )),
    'game-operations': ('RIZ-1288', 'templatesgame/Htmls', 'g/Htmls', (
        'Stat/stat.html', 'Stat/detail.html', 'DrawResult/result.html',
        'OddsLog/oddslog.html',
    )),
}
DRAW_ASSETS = (
    'Scripts/App/Libs/require.css.js',
    'Scripts/App/Plugins/Calendar/jquery.calendar.css',
    'Scripts/App/Plugins/Calendar/jquery.calendar.js',
    'Images/Default/ball-pk10.png',
)
PERSONAL_TEMPLATES = (
    (ARCHIVE, 'templatesshell', '', 'Htmls/password.html'),
    (ARCHIVE, 'templatesgame', 'g', 'Htmls/SecurityInfo/securityinfo.html'),
    (MIRROR_SHELL, '', '', 'Htmls/BindOTP/bindOTP.html'),
    (MIRROR_SHELL, '', '', 'Htmls/SetUserSafePassword/SetUserSafePassword.html'),
)
BOM = b'\xef\xbb\xbf'


def compare(filename, archive, local_root, *, kind='template'):
    paths = (archive / filename, local_root / filename)
    if not all(path.is_file() for path in paths):
        return {kind: filename, 'result': 'missing', 'archive_exists': paths[0].is_file(),
                'local_exists': paths[1].is_file()}
    archived, local = (path.read_bytes() for path in paths)
    if archived == local:
        result = 'identical'
    elif kind == 'template' and archived.removeprefix(BOM) == local.removeprefix(BOM):
        result = 'bom_only'
    else:
        result = 'different'
    return {kind: filename, 'result': result,
            'archive_sha256': hashlib.sha256(archived).hexdigest(),
            'local_sha256': hashlib.sha256(local).hexdigest()}


def check_operations_delivery(rows):
    with slot_lease(1):
        for row in rows:
            route = f"/Htmls/{row['template']}"
            delivery = row['delivery'] = {'route': route, 'passed': False}
            # Direct loopback connection; never follows redirects or sends credentials.
            conn = http.client.HTTPConnection('127.0.0.1', 18182, timeout=5)
            try:
                conn.request('GET', route)
                with conn.getresponse() as response:
                    mime = response.getheader('Content-Type', '').split(';', 1)[0].strip().lower()
                    digest = hashlib.sha256(response.read()).hexdigest()
                    matches = digest == row.get('local_sha256')
                    delivery.update(status=response.status, mime=mime, response_sha256=digest,
                                    matches_local=matches,
                                    passed=response.status == 200 and mime == 'text/html' and matches)
            except (OSError, http.client.HTTPException) as exc:
                delivery['error'] = type(exc).__name__
            finally:
                conn.close()
    return all(row['delivery']['passed'] for row in rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--suite', choices=(*SUITES, 'personal', 'draw-assets'), default='settings')
    parser.add_argument('--group1-delivery', action='store_true',
                        help='Also compare the nine operations templates with static GET responses from group1')
    parser.add_argument('--output', type=Path, help='Write JSON evidence to this file')
    args = parser.parse_args()
    if args.group1_delivery and args.suite != 'operations':
        parser.error('--group1-delivery requires --suite operations')
    if args.suite == 'draw-assets':
        rows = [compare(name, MIRROR_GAME, WEBROOT / 'g', kind='asset') for name in DRAW_ASSETS]
        passed = all(row['result'] == 'identical' for row in rows)
        result = {'scope': 'RIZ-1307 archived draw asset parity', 'passed': passed, 'assets': rows}
    elif args.suite == 'personal':
        rows = []
        for archive, captured_dir, local_dir, name in PERSONAL_TEMPLATES:
            row = compare(name, archive / captured_dir, WEBROOT / local_dir)
            row['archive_path'] = str((archive / captured_dir / name).relative_to(FRONTEND.parent))
            row['local_path'] = str((Path(local_dir) / name))
            rows.append(row)
        passed = all(row['result'] in ('identical', 'bom_only') for row in rows)
        result = {'scope': 'RIZ-1286 archived personal and security template parity',
                  'passed': passed, 'templates': rows}
    else:
        issue, archive, local, templates = SUITES[args.suite]
        rows = [compare(name, ARCHIVE / archive, WEBROOT / local) for name in templates]
        passed = all(row['result'] in ('identical', 'bom_only') for row in rows)
        result = {'scope': f'{issue} archived template parity', 'passed': passed, 'templates': rows}
    if args.group1_delivery:
        delivery_passed = check_operations_delivery(rows)
        result.update(scope='RIZ-1287 archived template parity and static group1 delivery',
                      delivery_origin='http://127.0.0.1:18182',
                      passed=passed and delivery_passed)
    report = json.dumps(result, indent=2)
    if args.output:
        with args.output.open('x', encoding='utf-8') as output:
            output.write(report + '\n')
    else:
        print(report)
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
