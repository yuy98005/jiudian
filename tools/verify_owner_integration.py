"""Test explicitly selected local commits without touching the main index or refs."""
import hashlib
import json
import os
import re
import socket
import subprocess
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RUNNER = 'tools/run_loopback.py'


def same_runner(root, fixture, revision):
    def entry(commit):
        return subprocess.check_output(['git', 'ls-tree', commit, '--', RUNNER],
                                       cwd=root, text=True, timeout=5).split()
    qa, incoming = entry(fixture), entry(revision)
    return (len(qa) == 4 and qa[:2] == ['100755', 'blob']
            and incoming == ['100644', *qa[1:]])


def queue(root, state, fixture, candidates):
    """Reconstruct the serial queue from verified receipts and immutable attempt keys."""
    status = {}
    if not candidates:
        return status, None
    head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root, text=True, timeout=5).strip()
    if not re.fullmatch('[a-f0-9]{40}', fixture):
        raise ValueError('invalid QA revision')
    revisions = list(dict.fromkeys((head, fixture)))
    pending = None
    for candidate in candidates:
        revision = candidate['revision']
        issue = candidate['issue']
        if revision in revisions:
            status[issue] = dict(candidate, state='已有基线，无新增提交')
            continue
        if pending:
            status[issue] = dict(candidate, state='等待前一候选')
            continue
        inputs = [*revisions, revision]
        key = hashlib.sha256(json.dumps([inputs, candidate], sort_keys=True).encode()).hexdigest()
        path = state / 'integration' / (key + '.json')
        report = json.loads(path.read_bytes()) if path.exists() else None
        if (report and report.get('inputs') == inputs and report.get('phase') == 'conflict'
                and report.get('conflicts') == [RUNNER] and same_runner(root, fixture, revision)):
            # Preserve the old failure and allow exactly one corrected attempt.
            path = path.with_name(key + '-runner-mode.json')
            report = json.loads(path.read_bytes()) if path.exists() else None
        if report is None:
            pending = (path, candidate, inputs)
            status[issue] = dict(candidate, state='待隔离集成')
            continue
        if report['inputs'] != inputs:
            raise ValueError('integration manifest mismatch')
        if report.get('passed') is True and report['phase'] == 'complete':
            revisions.append(revision)
            label = '集成回归通过，待合并'
        else:
            label = {'conflict': '合并冲突，退回负责人', 'running': '集成中断，待核对',
                     'go': 'Go 回归失败，退回负责人', 'report': '报表回归失败，退回负责人'
                     }.get(report['phase'], '集成环境异常，待核对')
        status[issue] = dict(candidate, state=label, evidence=path.name, conflicts=report.get('conflicts', []))
    return status, pending


def save(path, report):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write((json.dumps(report, indent=2) + '\n').encode())
    os.replace(tmp.name, path)


def resolve_runner_mode(command, fixture):
    # Resolve only add/add with identical blobs and the QA executable bit.
    stages = command('git', 'ls-files', '-u', '-z').split('\0')
    trusted = command('git', 'ls-tree', fixture, '--', RUNNER).split()
    if len(trusted) != 4 or trusted[:2] != ['100755', 'blob']:
        return False
    blob = trusted[2]
    if stages != [f'100755 {blob} 2\t{RUNNER}', f'100644 {blob} 3\t{RUNNER}', '']:
        return False
    command('git', 'restore', '--source=HEAD', '--staged', '--worktree', '--', RUNNER)
    command('git', 'commit', '--no-edit', '--quiet')
    return True


def run(revisions, root=ROOT, manifest=None):
    from precheck_guard import require_guard
    require_guard()
    if {name for _, name in socket.if_nameindex()} != {'lo'}:
        raise SystemExit('run in an isolated loopback-only namespace')
    if not all(re.fullmatch('[0-9a-f]{40}', revision) for revision in revisions):
        raise SystemExit('supply reviewed full commit IDs')
    env = {key: os.environ[key] for key in ('PATH', 'HOME', 'GOMODCACHE', 'GOMAXPROCS',
                                           'TZ', 'PLAYWRIGHT_BROWSERS_PATH')}
    env.update(GOPROXY='off', GOSUMDB='off', GOTOOLCHAIN='local', GIT_CONFIG_NOSYSTEM='1',
               GIT_CONFIG_GLOBAL=os.devnull, GIT_AUTHOR_NAME='Local QA', GIT_COMMITTER_NAME='Local QA',
               GIT_AUTHOR_EMAIL='qa@example.invalid', GIT_COMMITTER_EMAIL='qa@example.invalid')
    out = root / 'capture-evidence/local-verification/integration'
    out.mkdir(exist_ok=True, parents=True)
    evidence = Path(tempfile.mkdtemp(dir=out, prefix='candidate-'))
    report = dict(inputs=revisions, passed=False, evidence=str(evidence.relative_to(root)))
    print(evidence, flush=True)
    with tempfile.TemporaryDirectory(prefix='dx-integrate-', dir='/tmp') as tmp:
        work = Path(tmp)
        def command(*args, timeout=120):
            return subprocess.check_output(args, cwd=work, env=env, text=True, timeout=timeout)
        try:
            report['phase'] = 'merge'
            command('git', 'clone', '--shared', '--no-checkout', '--quiet', str(root), '.')
            command('git', 'checkout', '--quiet', '--detach', revisions[0])
            for revision in revisions[1:]:
                try:
                    command('git', 'merge', '--no-edit', '--no-ff', revision)
                except subprocess.CalledProcessError:
                    paths = command('git', 'diff', '--name-only', '--diff-filter=U').splitlines()
                    if paths == [RUNNER] and resolve_runner_mode(command, revisions[1]):
                        report.setdefault('runner_mode_resolutions', []).append(revision)
                        continue
                    if paths:
                        report.update(phase='conflict', conflicts=paths[:20])
                    raise
            report['tree'] = command('git', 'rev-parse', 'HEAD^{tree}').strip()
            logs = Path('/work/.precheck-logs')
            (logs / 'official.commit').write_text(command('git', 'cat-file', 'commit', 'HEAD'))
            command('git', 'diff', '--check', revisions[0], 'HEAD', '--', '.', ':(exclude)capture-evidence/')
            report['phase'] = 'go'
            try:
                output = command('bash', 'tools/verify_draw_recovery_1312.sh', 'isolated-go-tests', 'HEAD', timeout=300)
            except subprocess.CalledProcessError as error:
                report['failed_tests'] = [r['Test'] for r in
                    (json.loads(line) for line in error.output.splitlines() if line.startswith('{'))
                    if r.get('Action') == 'fail' and r.get('Test')][:20]
                raise
            results = [json.loads(line) for line in output.splitlines() if line.startswith('{')]
            passed = [r for r in results if r.get('Action') == 'pass' and r.get('Test')]
            report['go_passed'] = len(passed)
            if not passed or any(r.get('Action') == 'fail' for r in results):
                raise RuntimeError('missing or failing Go regression')
            if (work / 'daxin-server/internal/bet/official_draw_backlog_integration_test.go').exists():
                if not any(r['Test'] == 'TestOfficialDrawDrillColdBacklog' for r in passed):
                    raise RuntimeError('cold backlog skipped')
            report['phase'] = 'report'
            result_path = command('python3', 'tools/verify_agent_report_go_empty_return_1336.py').splitlines()[-1]
            result_file = (work / result_path).resolve(strict=True)
            if not result_file.is_relative_to(work):
                raise RuntimeError('report outside integration clone')
            result = json.loads(result_file.read_bytes())
            save(logs / 'browser.json', result)
            if result['passed'] is not True or result['blocked_write_requests'] or not result['report_http']:
                raise RuntimeError('report regression failed')
            report.update(report_requests=len(result['report_http']), phase='complete', passed=True)
        finally:
            save(evidence / 'result.json', report)
            if manifest:
                save(manifest, report)
    print(report)


if __name__ == '__main__':
    import sys
    sys.path.insert(0, str(ROOT / 'tools'))
    from precheck_dispatch import main
    main()
