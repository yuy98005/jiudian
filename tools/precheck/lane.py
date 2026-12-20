"""Run the official, Go and paired quote payloads inside the verified namespace."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter

sys.path.insert(0, '/')
import guard
from guard import require, dump

LOG = Path('/work/.precheck-logs')


def private_clone(base, revision):
    root = Path('/tmp/source')
    root.mkdir()

    def git(*args, **kw):
        return subprocess.check_output(['git', *args], cwd=root, **kw)

    git('init', '-q')
    with open('/input.pack', 'rb') as stream:
        git('index-pack', '--stdin', stdin=stream)
    (root / '.git/shallow').write_text(base + '\n')
    git('checkout', '--quiet', '--detach', revision)
    require(git('rev-parse', 'HEAD').decode().strip() == revision, 'wrong private HEAD')
    return root


def official(root, base, candidate, tree):
    sys.path.insert(0, '/trusted')
    sys.modules['precheck_guard'] = guard
    import verify_owner_integration
    verify_owner_integration.run([base, candidate], root, LOG / 'official.json')
    report = json.loads((LOG / 'official.json').read_bytes())
    browser = json.loads((LOG / 'browser.json').read_bytes())
    commit = (LOG / 'official.commit').read_bytes()
    revision = subprocess.check_output(['git', 'hash-object', '-t', 'commit', '--stdin'], input=commit)
    require(commit.decode().splitlines()[:3] == ['tree ' + tree, 'parent ' + base, 'parent ' + candidate]
            and revision.decode().strip() == browser['revision'] and report['tree'] == tree
            and all(row['status'] == 200 for row in browser['report_http']), 'official receipt mismatch')


def go(root):
    events = []
    with Path('/tmp/go.events').open('w+') as stream:
        proc = subprocess.run(['bash', 'tools/verify_draw_recovery_1312.sh', 'isolated-go-tests', 'HEAD'],
                              cwd=root, stdout=stream)
        stream.seek(0)
        for line in stream:
            if line.startswith('{'):
                row = json.loads(line)
                if row['Action'] in ('pass', 'skip', 'run', 'fail'):
                    events.append({k: v for k, v in row.items() if k != 'Output'})
    dump(LOG / 'go-events.json', events)
    proc.check_returncode()

    def ids(*actions):
        return Counter((r['Package'], r['Test']) for r in events if 'Test' in r and r['Action'] in actions)

    packages = [r for r in events if 'Test' not in r]
    require(packages and all(r['Action'] == 'pass' for r in packages) and ids('pass') and
            not ids('fail') and ids('run') == ids('pass', 'skip'), 'Go event mismatch')
    dump(LOG / 'go.json', dict(go_passed=sum(ids('pass').values()), skipped=list(ids('skip')),
                               packages=len(packages)))


def quote():
    results = {}
    for test in ('member_quote_failure', 'riz1502_quote_markets', '2202_go_quote_overlay',
                 'read_source_db_mode', 'member_session_cookie_security', 'http', 'control'):
        print('step', test, flush=True)
        if test in ('http', 'control'):
            with tempfile.TemporaryDirectory() as folder:
                shutil.copytree('/work', folder, dirs_exist_ok=True,
                                ignore=shutil.ignore_patterns('capture', '.precheck-logs'))
                proc = subprocess.run(['bash', '/driver/quote/run.sh', test], cwd=folder,
                                      stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        else:
            proc = subprocess.run(['python3', f'tests/test_{test}.py'], text=True,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        out = proc.stdout
        (LOG / (test + '.log')).write_text(out)
        proc.check_returncode()
        if test == 'http':
            rows = re.findall(r'^\S+ (?:2001|2102|2202|2300) [012] .+$', out, re.M)
            require(len(rows) == 24 and all(r.endswith(' 0') for r in rows) and 'failures 0' in out, test)
            results[test] = len(rows)
        elif test == 'control':
            require('game not allowed' in out and 'Error:' not in out, test)
            results[test] = 1
        else:
            require('\nOK\n' in out and 'skipped' not in out, test)
            results[test] = int(re.search(r'Ran (\d+) test', out)[1])
    require(results['member_quote_failure'] == 3 and results['riz1502_quote_markets'] == 1,
            'quote coverage drift')
    dump(LOG / 'quote.json', results)


def main(lane, trial, base, candidate, tree):
    guard.require_guard(lane)
    if lane in ('official', 'go'):
        # Fresh private cache. Keep compilation outside the original 200s test budget.
        subprocess.run(['go', 'build', '-p', '2', './internal/...'], cwd='daxin-server', check=True)
    if lane == 'official':
        official(private_clone(base, candidate), base, candidate, tree)
    elif lane == 'go':
        go(private_clone(base, trial))
    elif lane in ('basequote', 'quote'):
        quote()
    else:
        raise ValueError(lane)
    require(not subprocess.check_output(['ss', '-Hltn']).strip(), 'listener left behind')


if __name__ == '__main__':
    main(*sys.argv[1:])
