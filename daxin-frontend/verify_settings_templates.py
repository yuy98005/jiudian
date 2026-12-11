#!/usr/bin/env python3
"""Compare admin frontend templates with the archived admin pages."""
import argparse
import hashlib
import json
from pathlib import Path


FRONTEND = Path(__file__).resolve().parent
ARCHIVE = FRONTEND.parent / 'daxin-admin/capture/grab3'
WEBROOT = FRONTEND / 'webroot'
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
BOM = b'\xef\xbb\xbf'


def compare(filename, archive, local_root):
    paths = (archive / filename, local_root / filename)
    if not all(path.is_file() for path in paths):
        return {'template': filename, 'result': 'missing', 'archive_exists': paths[0].is_file(),
                'local_exists': paths[1].is_file()}
    archived, local = (path.read_bytes() for path in paths)
    if archived == local:
        result = 'identical'
    elif archived.removeprefix(BOM) == local.removeprefix(BOM):
        result = 'bom_only'
    else:
        result = 'different'
    return {'template': filename, 'result': result,
            'archive_sha256': hashlib.sha256(archived).hexdigest(),
            'local_sha256': hashlib.sha256(local).hexdigest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--suite', choices=SUITES, default='settings')
    parser.add_argument('--output', type=Path, help='Write JSON evidence to this file')
    args = parser.parse_args()
    issue, archive, local, templates = SUITES[args.suite]
    rows = [compare(name, ARCHIVE / archive, WEBROOT / local) for name in templates]
    passed = all(row['result'] in ('identical', 'bom_only') for row in rows)
    report = json.dumps({'scope': f'{issue} archived template parity', 'passed': passed,
                         'templates': rows}, indent=2)
    if args.output:
        with args.output.open('x', encoding='utf-8') as output:
            output.write(report + '\n')
    else:
        print(report)
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(main())
