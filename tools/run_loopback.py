#!/usr/bin/env python3
"""Run one local test command in a loopback-only network namespace.

This wrapper exists so unattended isolated QA uses one explicit, reviewable
entrypoint instead of ad hoc shell chains around unshare/ip. It does not use a
shell and does not provide external network access.
"""
import ctypes
import os
import subprocess
import sys


CLONE_NEWNET = 0x40000000


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ('-h', '--help'):
        print('usage: python3 tools/run_loopback.py <command> [args...]', file=sys.stderr)
        return 2
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.unshare(CLONE_NEWNET) != 0:
        errno = ctypes.get_errno()
        raise OSError(errno, os.strerror(errno), 'unshare(CLONE_NEWNET)')
    subprocess.run(['/usr/sbin/ip', 'link', 'set', 'lo', 'up'], check=True)
    os.execvp(sys.argv[1], sys.argv[1:])


if __name__ == '__main__':
    raise SystemExit(main())
