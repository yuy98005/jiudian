"""Trusted host dispatcher for verify_owner_integration.py. No shell fallback."""
import argparse
from collections import Counter
from contextlib import ExitStack
from datetime import datetime
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from precheck_guard import MAIN, REPO, digest, dump, git, require

LANES = ('official', 'go', 'full', 'build', 'rebuild', 'basequote', 'quote')
LOCKS = (Path('/tmp/dx-owner-integration.lock'), MAIN / '.git/integration-work.lock')
TOOLS = REPO / 'tools'


def pins():
    """Trust the selected driver checkout, never the incoming product tree."""
    names = ['tools/' + name for name in ('precheck', 'precheck_guard.py',
             'precheck_dispatch.py', 'precheck_resources.py', 'precheck_steps.py',
             'verify_owner_integration.py', 'run_test_gate.py', 'test_gate_manifest.json',
             'sim_ephemeral_fixture.py')]
    head = git('rev-parse', 'HEAD').decode().strip()
    files = {}
    for record in git('ls-tree', '-rz', head, '--', *names).split(b'\0')[:-1]:
        meta, name = record.decode().split('\t', 1)
        path = REPO / name
        require(meta.split()[0] in ('100644', '100755') and path.resolve(strict=True) == path,
                f'untrusted driver path {name}')
        data = path.read_bytes()
        require(data == git('cat-file', 'blob', meta.split()[2]), f'dirty driver {name}')
        files[name] = digest(data)
    for path in (TOOLS / 'precheck').rglob('*'):
        require(not path.is_symlink() and (path.is_dir() or str(path.relative_to(REPO)) in files),
                f'untracked driver {path}')
    return dict(head=head, files=files)


def read(path):
    return json.loads(path.read_bytes())


def mark(directory, *fields):
    with (directory / 'stages').open('a') as log:
        print(datetime.now().astimezone().isoformat(), *fields, file=log)


def check_full(src, commit):
    logs = src / '.precheck-logs'
    result, = (logs / 'full-regression').glob('regression-*.json')
    data = read(result)
    files = sorted(Path(p).name for p in git('ls-tree', '-r', '--name-only', commit, '--', 'tests')
                   .decode().splitlines() if re.fullmatch(r'tests/test_[^/]+\.py', p))
    rows = data['results']
    required = read(TOOLS / 'test_gate_manifest.json')['lanes']['sim']['required_python_tests']
    require(all(item['file'] in files for item in required), 'missing required sim tests')
    require(files and sorted(r['test'] for r in rows) == files and
            data['total'] == data['passed'] == len(files) and not data['keep_env'] and
            all(r['passed'] and not r['timed_out'] and r['returncode'] == 0 for r in rows),
            'incomplete full regression')
    events = [line.split('\t') for line in (logs / 'cases.tsv').read_text().splitlines()]

    def counts(action):
        return Counter((f, t) for _, f, a, t in events if a == action)

    require(counts('start') == counts('exit') == Counter((f, '-') for f in files) and
            counts('startTest') == counts('stopTest') and counts('startTest') and
            not any(counts(a) for a in ('addError', 'addFailure', 'addUnexpectedSuccess')),
            'case ledger mismatch')
    return dict(files=len(files), events=dict(Counter(row[2] for row in events)),
                skips=list(counts('addSkip')), seconds=data['duration_seconds'])


def cohort(logs, name):
    events = [s.split('\t') for s in (logs / name).read_text().splitlines()]
    methods = {}
    for stem in ('agent_capture_harness_safety', 'capture_risk_detection',
                 'real_visual_pair_capture', 'visual_diff_toolchain'):
        rows = [(action, test) for _, file, action, test in events if file == f'test_{stem}.py']
        names = [test for action, test in rows if action == 'startTest']
        expected = [(action, test) for test in names for action in ('startTest', 'addSuccess', 'stopTest')]
        require(names and len(set(names)) == len(names) and
                rows == [('start', '-'), *expected, ('exit', '-')], stem)
        methods[stem] = names
    require(len(methods['agent_capture_harness_safety']) == 23, 'missing safety tests')
    children = [json.loads(line) for line in (logs / 'children.jsonl').read_text().splitlines()]
    require(Counter((c['timeout'], c['rc']) for c in children) == {(240, 0): 4, (120, 2): 1},
            'safety subprocess failure')
    for child in children:
        require(re.fullmatch(r'(full|special)-child-\d+', child['label']), 'invalid child label')
        err = (logs / (child['label'] + '.stderr')).read_text()
        require('loopback-only' in err if child['rc'] else not err, 'unexpected child stderr')
    return methods


def reconcile(directory, lane, src, commit):
    logs = src / '.precheck-logs'
    if lane == 'go':
        events = read(logs / 'go-events.json')
        passed = {(row['Package'], row.get('Test')) for row in events if row['Action'] == 'pass'}
        required = read(TOOLS / 'test_gate_manifest.json')['lanes']['go']['required_go_tests']
        require(all((row['package'], row['test']) in passed for row in required),
                'missing required Go tests')
    if lane == 'full':
        dump(directory / 'execution.json', check_full(src, commit))
        dump(directory / 'full-methods.json', cohort(logs, 'cases.tsv'))
    if lane == 'build':
        dump(directory / 'build-methods.json', cohort(logs, 'special.tsv'))
    pairs = {'official': ('official.json', 'go_passed'), 'go': ('go.json', 'go_passed'),
             'basequote': ('quote.json', None), 'quote': ('quote.json', None)}
    if lane in pairs:
        file, field = pairs[lane]
        result = read(logs / file)
        dump(directory / (lane + '.json'), result[field] if field else result)
    for left, right in [('official', 'go'), ('basequote', 'quote'), ('full-methods', 'build-methods')]:
        x, y = [directory / (key + '.json') for key in (left, right)]
        if x.exists() and y.exists():
            require(read(x) == read(y), f'{left} and {right} disagree')


def port(directory):
    state = subprocess.check_output(['ss', '-Hltnp', 'sport = :18084'], text=True)
    require(state.count('\n') == 1 and 'pid=2054652,' in state, 'shared member changed')
    with (directory / 'shared-port.log').open('a') as log:
        log.write(state)


def remote(base):
    head = git('ls-remote', '--exit-code', 'origin', 'refs/heads/integration-work')
    require(head.split() == [base.encode(), b'refs/heads/integration-work'], 'remote drift')


def execute(directory, lane, chain):
    trial, base, candidate, tree = chain
    commit = base if lane == 'basequote' else trial
    if lane == 'basequote':
        tree = git('rev-parse', base + '^{tree}').decode().strip()
    command = [commit, tree]
    if lane in ('official', 'go', 'quote', 'basequote'):
        command += [lane, *chain]
    elif lane == 'reject-legacy':
        command += ['test', 'python3', '-IB', '/driver/reject_legacy.py']
    elif lane == 'build-idempotent':
        command += ['idempotent']
    else:
        command += [lane]
    mark(directory, 'begin', lane)
    rc = 1
    try:
        with (directory / (lane + '.log')).open('x') as log:
            proc = subprocess.run(['/usr/bin/python3', '-IB', TOOLS / 'precheck_guard.py', *command],
                                  cwd=REPO, env={'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8'},
                                  stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
        path = (directory / (lane + '.log')).read_text().splitlines()[0]
        require(re.fullmatch('/tmp/dx-precheck-[a-z0-9_]+', path), 'invalid run directory')
        run = Path(path)
        require(proc.returncode == 0 and read(run / 'passed.json') ==
                dict(commit=commit, tree=tree, lane=command[2]), f'{lane} failed in {run}')
        reconcile(directory, lane, run / 'src', commit)
        dump(directory / (lane + '.receipt.json'),
             {name: digest((run / name).read_bytes()) for name in
              ['request.json', 'resources.json', 'plan.json', 'before.json', 'after.json', 'run.log', 'passed.json']})
        rc = 0
    finally:
        (directory / (lane + '.driver.exit')).write_text(str(rc) + '\n')
        mark(directory, 'end', lane, rc)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['formal', 'rehearse'])
    parser.add_argument('trial')
    parser.add_argument('base')
    parser.add_argument('candidate')
    parser.add_argument('tree')
    parser.add_argument('patch_sha256')
    parser.add_argument('lanes', nargs='*')
    a = parser.parse_args()
    for key in list(os.environ):
        if key.startswith('GIT_'):
            del os.environ[key]
    os.environ.update(PATH='/usr/bin:/bin:/usr/sbin:/sbin', GIT_OPTIONAL_LOCKS='0')
    formal = a.mode == 'formal'
    require(not formal or not a.lanes, 'formal precheck requires all seven lanes')
    lanes = a.lanes or LANES
    require(len(set(lanes)) == len(lanes) and set(lanes) <= set(LANES + ('build-idempotent', 'reject-legacy')),
            'unknown or duplicate lane')
    chain = [a.trial, a.base, a.candidate, a.tree]
    require(all(re.fullmatch('[0-9a-f]{40}', x) for x in chain), 'full IDs required')
    trusted = pins()
    os.umask(0o077)
    directory = Path(tempfile.mkdtemp(dir='/tmp', prefix='dx-seven-'))
    print(directory, flush=True)
    (directory / 'chain').write_text(' '.join(chain) + '\n')
    dump(directory / 'driver.json', trusted)
    report = dict(mode=a.mode, chain=chain, patch=a.patch_sha256, lanes=lanes,
                  completed=[], formal_complete=False)
    dump(directory / 'ledger.json', report)
    with ExitStack() as stack:
        try:
            if formal:
                mark(directory, 'wait')
                for name in LOCKS:
                    fd = os.open(name, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600)
                    stack.callback(os.close, fd)
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    mark(directory, 'locked', name)
                remote(a.base)
            require(git('show', '-s', '--format=%P %T', a.candidate).decode().split() ==
                    [a.base, a.tree], 'candidate chain mismatch')
            if formal or a.trial != a.candidate:
                require(git('show', '-s', '--format=%P %T', a.trial).decode().split() ==
                        [a.base, a.candidate, a.tree], 'trial chain mismatch')
            patch = git('diff', '--binary', '--full-index', a.base, a.candidate)
            require(digest(patch) == a.patch_sha256, 'net patch mismatch')
            (directory / 'net.patch').write_bytes(patch)
            for lane in lanes:
                port(directory)
                require(pins() == trusted, 'driver changed')
                try:
                    execute(directory, lane, chain)
                finally:
                    port(directory)
                    require(pins() == trusted, 'driver changed during execution')
                report['completed'].append(lane)
                dump(directory / 'ledger.json', report)
            if formal:
                remote(a.base)
                report['formal_complete'] = True
        finally:
            mark(directory, 'releasing' if formal else 'offline-end')
            dump(directory / 'ledger.json', report)
