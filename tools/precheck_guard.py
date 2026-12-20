"""Offline Linux precheck. Run with /usr/bin/python3 -IB from the trusted checkout."""
import argparse
import hashlib
import json
import os
import pwd
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile

MAIN = Path('/opt/workspaces/other-project')
ROLES = ('admin', 'agent', 'member')
CAPTURES = [f'daxin-{r}/capture' for r in ROLES]
H5 = 'capture-evidence/member-h5-deep'
PATH = '/usr/local/go/bin:/usr/bin:/bin:/usr/sbin:/sbin'
HERE = Path(__file__).resolve()
REPO = HERE.parent.parent
WORK = Path('/work')


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def identity(path):
    s = path.stat()
    return [s.st_dev, s.st_ino]


def namespaces():
    return {n: os.readlink('/proc/self/ns/' + n) for n in ('mnt', 'net', 'pid', 'ipc', 'user')}


def mounts():
    for row in Path('/proc/self/mountinfo').read_text().splitlines():
        fields = row.split()
        name = re.sub(r'\\([0-7]{3})', lambda m: chr(int(m[1], 8)), fields[4])
        yield Path(name), fields[5].split(','), row.split(' - ')[1].split()[0]


def require_guard(*lanes):
    """Also called by standalone writable runner entry points."""
    require(REPO == WORK or HERE == Path('/guard.py'), 'use tools/precheck_guard.py')
    expected = json.loads(Path('/guard-plan.json').read_text())
    if lanes:
        command = expected['command']
        require(command[:3] == ['python3', '-IB', '/driver/lane.py'] and command[3] in lanes,
                'wrong precheck lane')
    ns = namespaces()
    require(all(ns[n] != expected['host'][n] for n in ns), 'inherited namespace')
    status = Path('/proc/self/status').read_text()
    for key, value in [('CapBnd', 0), ('CapEff', 0), ('NoNewPrivs', 1)]:
        require(int(re.search(rf'^{key}:\s+(\w+)', status, re.M)[1], 16) == value, key)
    interfaces = [s.split(':')[0].strip() for s in Path('/proc/net/dev').read_text().splitlines()[2:]]
    require(interfaces == ['lo'], 'unexpected network')
    seen = {}
    for path, options, fs in mounts():
        require(path not in seen, f'stacked mount {path}')
        seen[path] = options[0]
        if 'ro' in options:
            continue
        tmp = path in map(Path, ['/tmp', '/opt/ops', '/dev']) and fs == 'tmpfs'
        device = path.parent == Path('/dev') and fs in ('devpts', 'devtmpfs')
        require(tmp or device or path == WORK, f'unexpected writable mount {path}')
    for name, inode in expected['bindings'].items():
        path = Path(name)
        mode = 'rw' if path == WORK else 'ro'
        require(seen.get(path) == mode and identity(path) == inode, f'wrong binding {name}')
    for name in ['/', '/usr', '/proc']:
        require(seen.get(Path(name)) == 'ro', name)
    require(not MAIN.exists() and not (WORK / '.git').exists(), 'host or Git visible')
    return dict(namespaces=ns, interfaces=interfaces, mounts={str(k): v for k, v in seen.items()})


def supervise(command):
    before = require_guard()
    print('guard-before', json.dumps(before), flush=True)
    Path('/tmp/home').mkdir()
    Path('/tmp/home/.cache').mkdir()
    Path('/tmp/home/.cache/ms-playwright').symlink_to('/browsers')
    Path('/tmp/home/go/pkg').mkdir(parents=True)
    Path('/tmp/home/go/pkg/mod').symlink_to('/gomod')
    Path('/work/.precheck-logs').mkdir()
    Path('/opt/ops/tmp').mkdir()
    Path('/opt/ops/devin-dispatcher').mkdir(mode=0o700)
    try:
        subprocess.run(command, check=True)
    finally:
        after = require_guard()
        print('guard-after', json.dumps(after), flush=True)
        require(before == after, 'namespace drift')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def dump(path, obj):
    path.write_text(json.dumps(obj, sort_keys=True, indent=2) + '\n')


def snapshot(paths):
    rows = {}
    for root in paths:
        require(root.resolve(strict=True) == root, f'redirected {root}')
        for path in [root, *sorted(root.rglob('*'))]:
            s = path.lstat()
            if stat.S_ISDIR(s.st_mode):
                continue
            require(stat.S_ISREG(s.st_mode), f'non-regular {path}')
            with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NOATIME), 'rb') as f:
                rows[str(path)] = [s.st_size, s.st_mtime_ns, digest(f.read()),
                                   s.st_dev, s.st_ino, s.st_ctime_ns]
    return rows


def check_inputs(rows):
    prior = MAIN / 'capture-evidence/local-verification/coordinator/RIZ-1505/build-input-provenance'
    for role, name in zip(ROLES, CAPTURES):
        root = MAIN / name
        expected = {r['path_sha256']: [r['size'], r['mtime_ns'], r['sha256']]
                    for r in json.loads((prior / (role + '.json')).read_bytes())}
        actual = {digest(str(Path(k).relative_to(root)).encode()): v[:3]
                  for k, v in rows.items() if Path(k).is_relative_to(root)}
        require(actual == expected, f'unapproved capture {role}')


def git(*args):
    return subprocess.check_output(['git', '--no-replace-objects', *args], cwd=REPO)


def export(work, commit, tree):
    """Materialize only regular blobs. No checkout filters, tar links or caller paths."""
    require(all(re.fullmatch('[a-f0-9]{40}', s) for s in [commit, tree]), 'full IDs required')
    require(git('cat-file', '-t', commit).strip() == b'commit' and
            git('rev-parse', commit + '^{tree}').decode().strip() == tree, 'tree mismatch')
    entries = git('ls-tree', '-rz', tree).split(b'\0')[:-1]
    with subprocess.Popen(['git', '--no-replace-objects', 'cat-file', '--batch'], cwd=REPO,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        try:
            for entry in entries:
                meta, name = entry.decode().split('\t', 1)
                mode, kind, oid = meta.split()
                path = work / name
                require(kind == 'blob' and mode in ('100644', '100755') and
                        path.is_relative_to(work) and not {'.git', '..'}.intersection(path.parts),
                        f'unsafe entry {name}')
                proc.stdin.write((oid + '\n').encode())
                proc.stdin.flush()
                obj, typ, size = proc.stdout.readline().decode().split()
                data = proc.stdout.read(int(size))
                require(obj == oid and typ == kind and len(data) == int(size) and
                        proc.stdout.read(1) == b'\n', name)
                require(hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest() == oid,
                        f'blob mismatch {name}')
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open('xb') as f:
                    f.write(data)
                path.chmod(int(mode, 8) & 0o777)
        finally:
            proc.stdin.close()
        require(proc.wait() == 0, 'git export failed')


def check_private(work):
    for p in work.rglob('*'):
        s = p.lstat()
        require(stat.S_ISDIR(s.st_mode) or (stat.S_ISREG(s.st_mode) and s.st_nlink == 1),
                f'link or special output {p}')


def launch(run, work, inputs, command):
    # Only the caller's uid is mapped. PostgreSQL sees a non-root user without
    # granting SETUID/CHOWN or exposing the host database account.
    user = pwd.getpwnam('postgres')
    args = ['/usr/bin/bwrap', '--unshare-all', '--unshare-user', '--new-session',
            '--uid', str(user.pw_uid), '--gid', str(user.pw_gid),
            '--die-with-parent', '--cap-drop', 'ALL', '--clearenv',
            '--ro-bind', '/usr', '/usr', '--proc', '/proc', '--remount-ro', '/proc',
            '--dev', '/dev', '--tmpfs', '/tmp', '--tmpfs', '/opt/ops',
            '--ro-bind', HERE, '/guard.py', '--ro-bind', run / 'plan.json', '/guard-plan.json']
    args.extend(['--symlink', '/usr/share/zoneinfo/Asia/Shanghai', '/etc/localtime'])
    for name in ['bin', 'sbin', 'lib', 'lib64']:
        args.extend(['--symlink', 'usr/' + name, '/' + name])
    for name in ['passwd', 'group', 'hosts', 'nsswitch.conf', 'fonts']:
        args.extend(['--ro-bind', '/etc/' + name, '/etc/' + name])
    env = dict(PATH=PATH, LANG='C.UTF-8', HOME='/tmp/home', TMPDIR='/tmp', TZ='Asia/Shanghai',
               PLAYWRIGHT_BROWSERS_PATH='/browsers',
               PYTHONDONTWRITEBYTECODE='1', DAXIN_SIM_EPHEMERAL_FIXTURE='1',
               GOPROXY='off', GOTOOLCHAIN='local', GOMODCACHE='/gomod', GOMAXPROCS='2',
               DAXIN_GO_CONFIG_SYNC='0',
               DAXIN_GO_READ_SOURCE='0', DAXIN_GO_CONTROL_SYNC='0', DAXIN_GO_ODDS_SYNC='0')
    for key, val in env.items():
        args.extend(['--setenv', key, val])
    bindings = {str(WORK): identity(work)}
    args.extend(['--bind', work, WORK])
    for dst, src in inputs.items():
        args.extend(['--ro-bind', src, dst])
        bindings[str(dst)] = identity(src)
    dump(run / 'plan.json', dict(host=namespaces(), bindings=bindings, command=command))
    args.extend(['--remount-ro', '/', '--chdir', WORK, '--',
                 '/usr/bin/python3', '-IB', '/guard.py', *command])
    with (run / 'run.log').open('xb') as log:
        subprocess.run(args, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, check=True)
    lines = (run / 'run.log').read_bytes().splitlines()
    require(lines and lines[0].startswith(b'guard-before ') and lines[-1].startswith(b'guard-after '),
            'missing guard readback')


def lane_inputs(run, inputs, protected, a):
    trial, base, candidate, tree = a.args
    require(all(re.fullmatch('[a-f0-9]{40}', oid) for oid in a.args), 'invalid lane IDs')
    require(a.commit == (base if a.lane == 'basequote' else trial), 'wrong export')
    if a.lane in ('quote', 'basequote'):
        fixture = MAIN / 'capture-evidence/local-verification/coordinator/RIZ-1502/member-44fd2259/browser.jsonl'
        require(digest(fixture.read_bytes()) ==
                'b9c47afc0f41c3fd7795396099ef68123d84f51786bef31d1c4fdf0383502641',
                'quote fixture drift')
        inputs[Path('/member/browser.jsonl')] = fixture
        protected.append(fixture)
        return
    # Only the three commits and their trees. No refs, config, alternates or
    # writable Git metadata are shared with the host.
    require(git('show', '-s', '--format=%P %T', candidate).decode().split() ==
            [base, tree] and tree == a.tree, 'wrong Git input')
    ids = list(dict.fromkeys([base, candidate, trial]))
    objects = git('rev-list', '--objects', '--no-object-names', *(oid + '^{tree}' for oid in ids))
    pack = run / 'input.pack'
    with pack.open('xb') as out:
        subprocess.run(['git', '--no-replace-objects', 'pack-objects', '--threads=1', '--stdout'],
                       cwd=REPO, input=('\n'.join(ids) + '\n').encode() + objects, stdout=out, check=True)
    inputs[Path('/input.pack')] = pack
    inputs[Path('/trusted/verify_owner_integration.py')] = HERE.with_name('verify_owner_integration.py')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('commit')
    parser.add_argument('tree')
    extra = ('official', 'go', 'basequote', 'quote')
    parser.add_argument('lane', choices=['build', 'rebuild', 'idempotent', 'full', 'h5', 'test', 'probe', *extra])
    parser.add_argument('args', nargs=argparse.REMAINDER)
    a = parser.parse_args()
    os.umask(0o077)
    os.environ.clear()
    os.environ.update(PATH=PATH, LANG='C.UTF-8', GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL='/dev/null')
    sys.path.insert(0, str(HERE.parent))
    from precheck_resources import verify_export, ENDS

    tmp = Path('/tmp')
    require(tmp.resolve(strict=True) == tmp, 'redirected temporary root')
    for path, _, fs in mounts():
        if path == tmp:
            require(fs == 'tmpfs', 'unexpected temporary mount')
    run = Path(tempfile.mkdtemp(prefix='dx-precheck-', dir=tmp))
    print(run, flush=True)
    dump(run / 'request.json', dict(commit=a.commit, tree=a.tree, lane=a.lane,
                                    checkout=str(REPO), guard=digest(HERE.read_bytes())))
    work = run / 'src'
    work.mkdir()
    export(work, a.commit, a.tree)
    receipt = verify_export(work, a.commit, a.tree, repo=REPO)
    dump(run / 'resources.json', receipt)
    inputs = {WORK / 'capture-evidence': work / 'capture-evidence',
              Path('/trusted/precheck_steps.py'): HERE.with_name('precheck_steps.py')}
    if a.lane in ('build', 'full', 'test', *extra):
        inputs[Path('/gomod')] = Path('/root/go/pkg/mod')
        inputs[Path('/browsers')] = Path('/root/.cache/ms-playwright')
        inputs[Path('/driver')] = HERE.parent / 'precheck'
    protected = [MAIN / end / 'webroot' for end in ENDS]
    protected += [MAIN / p for p in ['shared/state.json', 'shared/bets.json',
                                     '.git/index', '.git/HEAD', '.git/config']]
    common = Path(git('rev-parse', '--path-format=absolute', '--git-common-dir').decode().strip())
    git_dir = Path(git('rev-parse', '--absolute-git-dir').decode().strip())
    protected.extend([common / 'HEAD', common / 'config', git_dir / 'HEAD', git_dir / 'index'])
    protected = list(dict.fromkeys(protected))
    if a.lane in extra:
        lane_inputs(run, inputs, protected, a)
    if a.lane == 'probe':
        fake = run / 'fake'
        fake.mkdir()
        for name in ['output', 'state', 'git', 'capture']:
            (fake / name).write_text('original\n')
        inputs[Path('/fake')] = fake
        protected.append(fake)
    else:
        for name in ([H5] if a.lane == 'h5' else CAPTURES):
            (work / name).mkdir(parents=True, exist_ok=True)
            inputs[WORK / name] = MAIN / name
            protected.append(MAIN / name)
    for path, _, _ in mounts():
        require(not any(path.is_relative_to(p) for p in [run, *protected]), f'nested mount {path}')
    check_private(work)
    before = snapshot(protected)
    dump(run / 'before.json', before)
    if a.lane not in ('probe', 'h5'):
        check_inputs(before)
    if a.lane == 'test':
        require(a.args, 'supply test command')
        command = a.args
    elif a.lane == 'full':
        command = ['env', 'PYTHONPATH=/driver/observer', 'python3', 'tools/run_full_regression.py', *a.args]
    elif a.lane in extra:
        command = ['python3', '-IB', '/driver/lane.py', a.lane, *a.args]
    else:
        require(not a.args, 'unexpected arguments')
        command = ['python3', '-IB', '/trusted/precheck_steps.py', a.lane]
    try:
        launch(run, work, inputs, command)
    finally:
        after = snapshot(protected)
        dump(run / 'after.json', after)
        require(before == after, 'protected path drift')
        check_private(work)
        require(verify_export(work, a.commit, a.tree, repo=REPO) == receipt, 'resource drift')
    dump(run / 'passed.json', dict(commit=a.commit, tree=a.tree, lane=a.lane))


if __name__ == '__main__':
    if HERE == Path('/guard.py'):
        supervise(sys.argv[1:])
    else:
        main()
