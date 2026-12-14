#!/usr/bin/env python3
"""Read-only money invariants for the Go PostgreSQL ledger.

Use after deploys, rollbacks and migrations, or on a timer as an alert source.
Prints counts and at most five internal IDs per check; never prints names or amounts.
Exit 0 when every invariant holds, 1 on any violation, 2 when the database is unreadable.
"""
import argparse
import json
import subprocess
import sys

SHARE_CUTOVER = "'2026-12-10 22:15:36+08'::timestamptz"
INFORMATIONAL = {'legacy_bet_without_shares'}

CHECKS = {
    # The last ledger row must explain the current wallet.
    'wallet_matches_last_ledger_row': """
        SELECT a.member_id FROM accounts a
        JOIN LATERAL (SELECT balance_after FROM balance_logs l
                      WHERE l.member_id = a.member_id ORDER BY l.id DESC LIMIT 1) last ON true
        WHERE last.balance_after <> a.balance""",
    # Each Go-placed bet debits exactly once; migrated bets carry no debit by design.
    'bet_has_exactly_one_debit': """
        SELECT b.id FROM bets b
        LEFT JOIN balance_logs l ON l.change_type = 'bet' AND l.ref_id = b.id::text
        WHERE COALESCE(b.finance_snapshot->>'source', '') <> 'migration'
        GROUP BY b.id HAVING count(l.id) <> 1""",
    'debit_amount_matches_bet': """
        SELECT b.id FROM bets b
        JOIN balance_logs l ON l.change_type = 'bet' AND l.ref_id = b.id::text
        WHERE l.amount <> -b.total_money""",
    'payout_or_water_logged_at_most_once': """
        SELECT ref_id FROM balance_logs
        WHERE change_type IN ('payout', 'water')
        GROUP BY ref_id, change_type HAVING count(*) > 1""",
    'unsettled_bet_has_payout': """
        SELECT b.id FROM bets b
        JOIN balance_logs l ON l.change_type IN ('payout', 'water') AND l.ref_id = b.id::text
        WHERE b.settle_status = 0""",
    'bet_shares_sum_to_100': """
        SELECT b.id FROM bets b
        LEFT JOIN bet_shares s ON s.bet_id = b.id
        WHERE b.created_at >= %s
        GROUP BY b.id HAVING COALESCE(sum(s.hold_rate), 0) <> 100""" % SHARE_CUTOVER,
    'legacy_bet_partial_shares': """
        SELECT b.id FROM bets b
        JOIN bet_shares s ON s.bet_id = b.id
        WHERE b.created_at < %s
        GROUP BY b.id HAVING sum(s.hold_rate) <> 100""" % SHARE_CUTOVER,
    # Immutable pre-snapshot history: reported as backlog, not a recurring failure.
    'legacy_bet_without_shares': """
        SELECT b.id FROM bets b
        WHERE b.created_at < %s
          AND NOT EXISTS (SELECT 1 FROM bet_shares s WHERE s.bet_id = b.id)""" % SHARE_CUTOVER,
    'settled_bet_has_share_results': """
        SELECT b.id FROM bets b
        WHERE b.settle_status = 1 AND
              (SELECT count(*) FROM bet_shares s WHERE s.bet_id = b.id) <>
              (SELECT count(*) FROM bet_share_results r WHERE r.bet_id = b.id)""",
    # A receipt is claimed and resolved in the same transaction as the debit.
    'receipt_has_outcome': """
        SELECT member_id FROM bet_receipts WHERE outcome IS NULL""",
}


def build_script():
    parts = ['BEGIN READ ONLY;']
    for name, sql in CHECKS.items():
        parts.append(
            "SELECT '%s' || chr(9) || count(*) || chr(9) || COALESCE("
            "(SELECT string_agg(x::text, ',') FROM (SELECT * FROM (%s) q LIMIT 5) s(x)), '') FROM (%s) q;"
            % (name, sql, sql))
    parts.append('ROLLBACK;')
    return '\n'.join(parts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', default='daxin')
    parser.add_argument('--host', help='PostgreSQL socket directory (default: system socket)')
    parser.add_argument('--port', default='5432')
    parser.add_argument('--psql-as', default='postgres', help='OS user for psql (peer auth)')
    parser.add_argument('--out', help='also write the JSON report here')
    args = parser.parse_args()
    cmd = ['sudo', '-n', '-u', args.psql_as, 'psql', '-X', '-q', '-t', '-A', '-v', 'ON_ERROR_STOP=1',
           '-d', args.db, '-p', args.port]
    if args.host:
        cmd += ['-h', args.host]
    proc = subprocess.run(cmd, input=build_script(), capture_output=True, text=True, timeout=120, cwd='/tmp')
    if proc.returncode != 0:
        print(json.dumps({'passed': False, 'error': 'database unreadable',
                          'detail': (proc.stderr or '').strip()[-300:]}, ensure_ascii=False))
        return 2
    checks = {}
    for line in proc.stdout.splitlines():
        if '\t' not in line:
            continue
        name, count, sample = (line.split('\t') + [''])[:3]
        checks[name] = {'violations': int(count), 'sample_ids': [x for x in sample.split(',') if x]}
    missing = sorted(set(CHECKS) - set(checks))
    fatal = {name: row for name, row in checks.items() if name not in INFORMATIONAL}
    report = {'passed': not missing and all(c['violations'] == 0 for c in fatal.values()),
              'db': args.db, 'checks': checks,
              'informational': sorted(INFORMATIONAL & set(checks)), 'missing_checks': missing}
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    print(rendered)
    if args.out:
        with open(args.out, 'w', encoding='utf-8') as fh:
            fh.write(rendered + '\n')
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
