"""Verify a clean export before running any isolated consumer.

From the Git repository:
python3 tools/precheck_resources.py COMMIT TREE /path/to/export && ...
The export may have no .git. Only Git objects are used as the authority.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

from sim_ephemeral_fixture import FIXTURE_DEPENDENCIES, SIM_RESOURCES, verify_resources

ENDS = ('daxin-agent', 'daxin-frontend', 'daxin-member')
GAMES = (2001, 2002, 2003, 2102, 2103, 2202, 2203, 2300, 2301)
SIM_PATHS = (*FIXTURE_DEPENDENCIES, *SIM_RESOURCES,
             'shared/state.seed.json', 'shared/bets.seed.json',
             *(f'shared/game-blueprints/game{gid}_GetBetData.json' for gid in GAMES),
             *(f'{end}/webroot/_pages/rules/game{gid}.html' for end in ENDS for gid in GAMES))
REFERENCES = ('capture-evidence/agent-report-c2-20261209/maps/report-response-summary.json',
              'tests/references', 'tools/fixture-sha256.json')


def verify_export(root, commit, tree, repo=None):
    def git(*args):
        return subprocess.check_output(['git', '--no-replace-objects', *args], cwd=repo)

    if not all(re.fullmatch('[0-9a-f]{40}', oid) for oid in (commit, tree)):
        raise ValueError('expected full commit and tree IDs')
    if git('cat-file', '-t', commit).strip() != b'commit' or (
            git('rev-parse', commit + '^{tree}').decode().strip() != tree):
        raise ValueError(f'frozen commit {commit} does not match tree {tree}')
    root = Path(root).resolve(strict=True)
    paths = SIM_PATHS + REFERENCES
    entries = git('ls-tree', '-rz', tree, '--', *paths)
    blobs = {}
    for entry in entries.split(b'\0')[:-1]:
        meta, name = entry.decode().split('\t', 1)
        mode, kind, oid = meta.split()
        path = root / name
        source = f'{commit}/{tree}:{name} blob {oid}'
        if mode not in ('100644', '100755') or kind != 'blob':
            raise ValueError(f'not a regular Git file: {source}')
        if path.resolve() != path or not path.is_file():
            raise ValueError(f'missing or redirected resource: {source}')
        data = path.read_bytes()
        actual = hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()
        if actual != oid:
            raise ValueError(f'resource differs from {source}, found {actual}')
        blobs[name] = oid
    for name in paths:
        if name not in blobs and not any(key.startswith(name + '/') for key in blobs):
            raise ValueError(f'missing frozen resource: {commit}/{tree}:{name}')
    for folder in (*FIXTURE_DEPENDENCIES, 'tests/references'):
        for path in (root / folder).rglob('*'):
            if path.is_symlink() or (not path.is_dir() and path.relative_to(root).as_posix() not in blobs):
                raise ValueError(f'untracked resource in export of {tree}: {path}')
    verify_resources(root)
    return dict(commit=commit, tree=tree, blobs=blobs)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('commit')
    parser.add_argument('tree')
    parser.add_argument('root', type=Path)
    args = parser.parse_args()
    print(json.dumps(verify_export(args.root, args.commit, args.tree), indent=2))
