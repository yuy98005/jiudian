#!/usr/bin/env python3
"""Verify the local RIZ-1332 handoff without opening raw captures."""

import argparse
import hashlib
import json
import re
from pathlib import Path


def read_file(root, name):
    path = root / name
    if path.is_symlink() or not path.is_file():
        raise ValueError('missing or invalid archive file: ' + name)
    return path.read_bytes()


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--manifest-sha256', required=True, help='expected digest from the Linear handoff')
    args = parser.parse_args()
    try:
        raw = read_file(args.archive, 'manifest.json')
        if sha256(raw) != args.manifest_sha256:
            raise ValueError('manifest.json checksum mismatch')
        manifest = json.loads(raw)
        if (manifest['ticket'] != 'RIZ-1332'
                or not re.fullmatch(r'[0-9a-f]{40}', manifest['source_revision'])
                or manifest['rerun'] != 'python3 tools/verify_qa_slot_lock.py'
                or set(manifest['files']) != {'result.json'}):
            raise ValueError('unexpected manifest metadata or file list')
        result = read_file(args.archive, 'result.json')
        if sha256(result) != manifest['files']['result.json']:
            raise ValueError('result.json checksum mismatch')
        if sorted(p.name for p in args.archive.iterdir()) != ['manifest.json', 'result.json']:
            raise ValueError('unexpected archive files')
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, 'QA evidence verification failed: %s\n' % exc)
    print('OK: manifest.json and result.json; source revision %s' % manifest['source_revision'])
    print('Rerun: ' + manifest['rerun'])
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
