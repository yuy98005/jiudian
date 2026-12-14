#!/usr/bin/env python3
"""Read-only go/no-go check before a real release switch.

Verifies the running release, services, probes, migration, backup, rollback
pointers, ledger timer, ledger invariants, release routes and recent logs.
It never changes nginx, services, the database or the release symlink.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RELEASE = Path('/opt/ops/daxin-release')
BIN = Path('/opt/ops/bin/daxin-srv')
BACKUPS = Path('/opt/ops/backups')


def run(cmd, timeout=30):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd='/tmp')


def http(url, host=None, timeout=5):
    headers = {'Host': host} if host else {}
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout) as r:
            return r.status, r.read(400).decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        return e.code, ''
    except Exception:
        return 0, ''


def psql(statement):
    proc = run(['sudo', '-n', '-u', 'postgres', 'psql', '-XAtq', '-v', 'ON_ERROR_STOP=1', '-d', 'daxin', '-c', statement])
    return proc.stdout.strip() if proc.returncode == 0 else ''


def json_tool(path, *args):
    proc = run(['python3', str(path), *args], timeout=120)
    try:
        return proc.returncode, json.loads(proc.stdout)
    except Exception:
        return proc.returncode, {'raw': (proc.stdout or proc.stderr)[-500:]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    checks = {}

    current = RELEASE / 'current'
    short = current.resolve().name if current.exists() else ''
    checks['release_current'] = {
        'passed': bool(re.fullmatch(r'[0-9a-f]{7,40}', short)) and (RELEASE / short).is_dir(),
        'value': short,
    }
    version = run(['/usr/local/go/bin/go', 'version', '-m', str(BIN)])
    vcs = re.search(r'vcs.revision=([0-9a-f]{40})', version.stdout)
    modified = 'vcs.modified=false' in version.stdout
    checks['binary_version'] = {
        'passed': bool(vcs) and modified and bool(short) and vcs.group(1).startswith(short),
        'revision': vcs.group(1) if vcs else '',
        'modified': not modified,
    }
    services = ('daxin-go', 'daxin-sim@admin', 'daxin-sim@agent', 'daxin-sim@member')
    states = {s: run(['systemctl', 'is-active', s]).stdout.strip() for s in services}
    checks['services'] = {'passed': all(v == 'active' for v in states.values()), 'states': states}
    health = http('http://127.0.0.1:19000/healthz')
    ready = http('http://127.0.0.1:19000/readyz')
    checks['probes'] = {
        'passed': health[0] == 200 and ready[0] == 200 and '"postgres":true' in ready[1] and '"redis":true' in ready[1],
        'health': health[0], 'ready': ready[0],
    }
    sims = {str(p): http('http://127.0.0.1:%d/' % p)[0] for p in (18082, 18083, 18084)}
    checks['sim_entrypoints'] = {'passed': all(v == 200 for v in sims.values()), 'http': sims}
    migration = psql("SELECT (SELECT max(version) FROM schema_migrations) || '|' || COALESCE(to_regclass('public.bet_receipts')::text,'') || '|' || COALESCE((SELECT tableowner FROM pg_tables WHERE tablename='bet_receipts'),'');")
    checks['migration'] = {
        'passed': migration.startswith('0017_bet_receipts.sql|bet_receipts|daxin'), 'value': migration,
    }
    policy = psql("""
        SELECT
          (SELECT count(*) FROM read_source_policies p
           WHERE p.enabled AND p.source='go' AND p.effective_from<=now()
             AND (p.effective_to IS NULL OR p.effective_to>now())
             AND NOT EXISTS (SELECT 1 FROM read_source_scopes s
                             WHERE s.policy_id=p.id AND s.scope_type IN ('account','game')))
          || '|' ||
          (SELECT count(*) FROM read_source_policies p
           WHERE p.enabled AND p.source='go' AND p.effective_from<=now()
             AND (p.effective_to IS NULL OR p.effective_to>now())
             AND EXISTS (SELECT 1 FROM read_source_scopes s
                         WHERE s.policy_id=p.id AND s.scope_type IN ('account','game')));
    """)
    all_scope, scoped = (policy.split('|') + ['0', '0'])[:2]
    checks['read_source_policy'] = {
        'passed': int(all_scope or 0) >= 1 and int(scoped or 0) == 0,
        'all_scope_policies': int(all_scope or 0), 'scoped_policies': int(scoped or 0),
    }
    backup = sorted(BACKUPS.glob('daxin-pre*.dump'), key=lambda p: p.stat().st_mtime, reverse=True)
    checks['backup'] = {
        'passed': bool(backup) and backup[0].stat().st_size > 0,
        'file': str(backup[0]) if backup else '', 'bytes': backup[0].stat().st_size if backup else 0,
    }
    previous = RELEASE / ('current.pre-' + short) if short else None
    old_binary = sorted(Path('/opt/ops/bin').glob('daxin-srv.bak-*pre%s*' % short)) if short else []
    checks['rollback_pointers'] = {
        'passed': bool(previous and previous.exists() and old_binary),
        'previous_current': str(previous) if previous else '',
        'previous_binary': str(old_binary[-1]) if old_binary else '',
    }
    timer_active = run(['systemctl', 'is-active', 'daxin-ledger-check.timer']).stdout.strip()
    timer_result = run(['systemctl', 'show', '-p', 'Result', '-p', 'ExecMainStatus', 'daxin-ledger-check.service']).stdout
    checks['ledger_timer'] = {
        'passed': timer_active == 'active' and 'Result=success' in timer_result and 'ExecMainStatus=0' in timer_result,
        'active': timer_active, 'result': timer_result.strip().replace('\n', ' '),
    }
    checker = json_tool(Path('/opt/ops/daxin-control/check_ledger_invariants.py'), '--db', 'daxin')
    checks['ledger_invariants'] = {'passed': checker[0] == 0 and checker[1].get('passed') is True,
                                   'violations': {k: v['violations'] for k, v in (checker[1].get('checks') or {}).items()}}
    routes = json_tool(ROOT / 'tools/verify_release_routes.py')
    checks['release_routes'] = {'passed': routes[0] == 0 and routes[1].get('passed') is True,
                                'checks': len(routes[1].get('checks') or [])}
    submit_key = http('http://127.0.0.1:18084/Scripts/submit-key.js', host='member.hq888888.cc')
    checks['submit_key_asset'] = {'passed': submit_key[0] == 200, 'http': submit_key[0]}
    log_hits = {}
    for unit in ('daxin-go', 'daxin-sim@admin', 'daxin-sim@agent', 'daxin-sim@member'):
        log = run(['journalctl', '-u', unit, '--since', '-10 min', '--no-pager'])
        log_hits[unit] = len(re.findall(r'panic|FATAL|Traceback', log.stdout, re.I))
    checks['recent_logs'] = {'passed': all(v == 0 for v in log_hits.values()), 'hits': log_hits}

    report = {'ticket': 'RIZ-1313', 'go': all(c['passed'] for c in checks.values()), 'checks': checks,
              'scope': 'read-only pre-switch readiness; no nginx, service, database or release changes'}
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(rendered + '\n', encoding='utf-8')
    print(rendered)
    return 0 if report['go'] else 1


if __name__ == '__main__':
    sys.exit(main())
