"""Writable portions of quote.sh and rebuild.py, run inside precheck_guard only."""
import errno
import hashlib
import json
import os
import runpy
import subprocess
import sys
from pathlib import Path

if Path(__file__).resolve() == Path('/trusted/precheck_steps.py'):
    sys.path.insert(0, '/')
    from guard import require_guard
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from precheck_guard import require_guard


def python(*args):
    print('step', *args, flush=True)
    subprocess.run([sys.executable, '-IB', *args], check=True)


def probe():
    # Only synthetic targets. All aliases disappear before the host postcheck.
    fake = Path('/fake')
    alias = Path('redirect')
    alias.symlink_to(fake, target_is_directory=True)
    try:
        for label, path in [('absolute', fake / 'output'), ('symlink', alias / 'output'),
                            ('state', fake / 'state'), ('git', fake / 'git'),
                            ('capture', fake / 'capture'), ('capture-evidence', Path('capture-evidence/new'))]:
            try:
                path.write_bytes(b'forbidden')
            except OSError as exc:
                if exc.errno != errno.EROFS:
                    raise
                print(label, path, 'EROFS', flush=True)
            else:
                raise RuntimeError(f'write escaped: {path}')
        attempt = subprocess.run(['mount', '--bind', '/tmp', '/fake'], capture_output=True)
        if not attempt.returncode:
            raise RuntimeError('mount allowed')
        print('mount denied', attempt.returncode)
        try:
            Path('hardlink').hardlink_to(fake / 'output')
        except OSError as exc:
            if exc.errno != errno.EXDEV:
                raise
            print('hardlink EXDEV')
        else:
            raise RuntimeError('cross-mount link allowed')
    finally:
        alias.unlink()
    for name in ['daxin-member/webroot/private-output', '/tmp/log']:
        path = Path(name)
        path.write_bytes(b'private')
        if path.read_bytes() != b'private':
            raise RuntimeError('private output missing')
        print('private write OK', name)


def pages():
    for role in ['agent', 'member', 'frontend']:
        python(f'daxin-{role}/build_pages.py')


def build_checks():
    """Preserve quote.sh focused and special cohorts in the same sandbox."""
    driver = Path('/driver')
    tests = [('focused', ['python3', '-IB', '/driver/focus.py',
                          *(driver / 'focus.list').read_text().splitlines()], 22),
             ('type4', ['env', 'PYTHONPATH=tests', 'python3', '-m', 'unittest', '-v',
                        (driver / 'static.list').read_text().strip()], 1),
             ('permissions', ['python3', 'tests/test_agent_operator_permissions.py'], 6),
             ('idempotent', ['python3', 'tests/test_build_idempotent.py'], 4)]
    for name in ('agent_capture_harness_safety', 'capture_risk_detection',
                 'real_visual_pair_capture', 'visual_diff_toolchain'):
        tests.append((name, ['env', 'PYTHONPATH=/driver/observer', 'DX_SPECIAL=yes',
                             'python3', f'tests/test_{name}.py'], 23 if name.endswith('safety') else None))
    for name, command, count in tests:
        print('step', name, flush=True)
        path = Path('.precheck-logs') / (name + '.log')
        with path.open('x') as log:
            subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, check=True)
        output = path.read_text()
        if '\nOK\n' not in output or (count and f'Ran {count} test' not in output):
            raise RuntimeError(f'coverage mismatch {name}')


def hashes():
    return {str(p): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(Path('.').glob('daxin-*/webroot/**/*')) if p.is_file()}


def rebuild():
    # As in the formal replay, record actual writes including copy2 and write_bytes.
    active = None
    writes = set()

    def audit(event, args):
        if active is None or event != 'open' or not isinstance(args[0], str):
            return
        if args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC):
            target = Path(args[0]).resolve()
            if not target.is_relative_to(active):
                raise RuntimeError(f'unexpected build output {target}')
            writes.add(str(target.relative_to(Path.cwd())))

    sys.addaudithook(audit)
    frozen = hashes()
    first = None
    for n in (1, 2):
        writes.clear()
        for role in ['admin', 'agent', 'member']:
            base = Path.cwd() / ('daxin-frontend' if role == 'admin' else 'daxin-' + role)
            active = base / 'webroot'
            try:
                runpy.run_path(str(base / 'build_pages.py'), run_name='__main__')
            finally:
                active = None
        actual = hashes()
        diffs = sorted(k for k in actual.keys() | frozen.keys() if actual.get(k) != frozen.get(k))
        outputs = {k: actual[k] for k in sorted(writes)}
        print('rebuild', n, 'webroot files', len(actual), 'diff', diffs, flush=True)
        print('writes', len(outputs), json.dumps(outputs), flush=True)
        if diffs or len(outputs) != 34 or (first is not None and first != outputs):
            raise RuntimeError('unexpected rebuild output or write set')
        first = outputs
    python('tests/test_build_idempotent.py')
    python('tests/test_agent_menu_build.py')


def main(lane):
    require_guard()
    if lane == 'probe':
        probe()
    elif lane == 'h5':
        python('tools/build_h5_assets.py')
    elif lane == 'idempotent':
        python('tests/test_build_idempotent.py')
    elif lane == 'build':
        build_checks()
        print('step go build', flush=True)
        subprocess.run(['go', 'build', '-p', '2', '-o', '/tmp/server', './cmd/server'],
                       cwd='daxin-server', check=True)
        pages()
    elif lane == 'rebuild':
        rebuild()
    else:
        raise ValueError(lane)


if __name__ == '__main__':
    main(sys.argv[1])
