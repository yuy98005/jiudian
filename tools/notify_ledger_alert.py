#!/usr/bin/env python3
"""Record a ledger-check failure locally and optionally POST it to a webhook.

Local delivery is always attempted: one JSON line per alert under
/opt/ops/daxin-control/alerts/ledger-check.jsonl. If DAXIN_ALERT_WEBHOOK is
set (for example in /opt/ops/secrets/daxin-alert.env), the same JSON is POSTed.
No credentials or account data are included.
"""
import argparse
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ALERT_DIR = Path('/opt/ops/daxin-control/alerts')
ALERT_LOG = ALERT_DIR / 'ledger-check.jsonl'


def unit_name(value):
    return value if '.' in value else value + '.service'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--unit', default='daxin-ledger-check.service')
    parser.add_argument('--message', default='ledger check failed')
    parser.add_argument('--test', action='store_true', help='write a synthetic test alert')
    args = parser.parse_args()
    unit = unit_name(args.unit)
    show = subprocess.run(['systemctl', 'show', '-p', 'Result', '-p', 'ExecMainStatus',
                           '-p', 'ActiveState', unit], capture_output=True, text=True, timeout=15)
    journal = subprocess.run(['journalctl', '-u', unit, '-n', '40', '--no-pager'],
                             capture_output=True, text=True, timeout=15)
    payload = {
        'time': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
        'unit': unit,
        'message': args.message,
        'result': 'test' if args.test else 'failed',
        'systemctl': show.stdout.strip().replace('\n', ' '),
        'journal_tail': (journal.stdout or '')[-4000:],
    }
    ALERT_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(ALERT_DIR, 0o700)
    with ALERT_LOG.open('a', encoding='utf-8') as fh:
        fh.write(json.dumps(payload, ensure_ascii=False) + '\n')
    os.chmod(ALERT_LOG, 0o600)
    webhook = os.environ.get('DAXIN_ALERT_WEBHOOK', '').strip()
    if webhook:
        req = urllib.request.Request(webhook, data=json.dumps(payload).encode(),
                                     headers={'Content-Type': 'application/json'}, method='POST')
        try:
            with urllib.request.urlopen(req, timeout=8) as response:
                payload['webhook_http'] = response.status
        except Exception as exc:
            payload['webhook_error'] = type(exc).__name__
            with ALERT_LOG.open('a', encoding='utf-8') as fh:
                fh.write(json.dumps(payload, ensure_ascii=False) + '\n')
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
