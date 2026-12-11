#!/usr/bin/env python3
"""Exercise real QA lifecycle commands without using group1-3 or group9."""

import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from qa_env import ROOT, ENDS, ports_for, probe, read_pid, running
from run_test_gate import run_browser


def config(group, script):
    cli = [sys.executable, str(ROOT / 'tools/qa_env.py')]
    return {
        'qa_group': group,
        'timeout': 45,
        'setup_command': cli + ['reset', str(group)],
        'teardown_command': cli + ['stop', str(group)],
        'scripts': [{'id': 'fixture', 'command': [sys.executable, '-c', script]}],
    }


def main():
    groups = (91, 92)
    if (any(running(read_pid(g, end)) for g in groups for end in ENDS)
            or any(probe(port) != 'URLError' for g in groups for port in ports_for(g).values())):
        raise SystemExit('rehearsal slots are not idle')
    with tempfile.TemporaryDirectory(prefix='qa-slot-test-') as directory:
        work = Path(directory)
        ready, release = work / 'ready', work / 'release'
        for name in ('owner', 'other', 'retry'):
            (work / name).mkdir()
        owner = subprocess.Popen([sys.executable, __file__, 'owner', directory],
                                 stdout=subprocess.PIPE, text=True)
        try:
            deadline = time.monotonic() + 20
            while not ready.exists():
                if owner.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError('fixture gate did not reach browser phase')
                time.sleep(.05)
            blocked = run_browser(config(91, 'raise SystemExit(99)'), work)
            reset = subprocess.run(config(91, '')['setup_command'], capture_output=True, text=True, timeout=10)
            other = run_browser(config(92, 'pass'), work / 'other')
            alive = all(probe(port) == 200 for port in ports_for(91).values())
        finally:
            release.touch()
            output, _ = owner.communicate(timeout=60)
        failed = json.loads(output)
        retry = run_browser(config(91, 'pass'), work / 'retry')
        checks = {
            'second_gate_does_not_run_setup_or_teardown': bool(blocked.get('error')) and blocked['setup'] is None and blocked['teardown'] is None,
            'manual_reset_rejected': reset.returncode != 0 and 'is busy' in reset.stderr,
            'different_slot_runs_in_parallel': other['passed'] and alive,
            'failed_gate_tears_down': not failed['passed'] and failed['teardown']['returncode'] == 0,
            'same_slot_available_after_failure': retry['passed'],
            'both_slots_stopped': all(probe(port) == 'URLError' for g in groups for port in ports_for(g).values()),
        }
        print(json.dumps({'passed': all(checks.values()), 'groups': groups, 'checks': checks}, indent=2))
        return 0 if all(checks.values()) else 1


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == 'owner':
        work = Path(sys.argv[2])
        fixture = (
            'import pathlib,time,sys\n'
            f'pathlib.Path({str(work / "ready")!r}).touch()\n'
            f'while not pathlib.Path({str(work / "release")!r}).exists(): time.sleep(.05)\n'
            'sys.exit(7)\n'
        )
        print(json.dumps(run_browser(config(91, fixture), work / 'owner')))
    else:
        raise SystemExit(main())
