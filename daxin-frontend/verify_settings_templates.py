#!/usr/bin/env python3
"""Compare the six RIZ-1286 settings templates with the archived admin pages."""
import argparse
import hashlib
import json
from pathlib import Path


FRONTEND = Path(__file__).resolve().parent
ARCHIVE = FRONTEND.parent / 'daxin-admin/capture/grab3/templatesgame/Htmls/Setting'
LOCAL = FRONTEND / 'webroot/g/Htmls/Setting'
TEMPLATES = ('basic', 'odds', 'oddsreduce', 'oddsdrop', 'betlimit', 'other')
BOM = b'\xef\xbb\xbf'


def compare(name):
    filename = name + '.html'
    paths = (ARCHIVE / filename, LOCAL / filename)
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
    parser.add_argument('--output', type=Path, help='Write JSON evidence to this file')
    args = parser.parse_args()
    rows = [compare(name) for name in TEMPLATES]
    passed = all(row['result'] in ('identical', 'bom_only') for row in rows)
    report = json.dumps({'scope': 'RIZ-1286 archived template parity', 'passed': passed,
                         'templates': rows}, indent=2)
    if args.output:
        with args.output.open('x', encoding='utf-8') as output:
            output.write(report + '\n')
    else:
        print(report)
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(main())
