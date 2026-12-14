#!/usr/bin/env python3
"""RIZ-1313: full-database backup/restore comparison in a temporary database.

Takes a consistent pg_dump snapshot of the source database, restores it into a
temporary database on the same cluster, compares every public table by row count
and content hash, then drops the temporary database. The source database is only
read. No credentials, account names or amounts are printed.
"""
import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

# Written continuously by the Go draw backfill scheduler; compare row count only.
VOLATILE_TABLES = {'draw_backfill_tasks'}


def psql(db, statement, tuples=True):
    cmd = ['sudo', '-n', '-u', 'postgres', 'psql', '-X', '-q', '-v', 'ON_ERROR_STOP=1', '-d', db]
    if tuples:
        cmd += ['-t', '-A', '-F', '\t']
    cmd += ['-c', statement]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120, cwd='/tmp')
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout).strip()[-500:])
    return proc.stdout.strip()


def table_names(db):
    raw = psql(db, "SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename")
    return [line for line in raw.splitlines() if line]


def fingerprints(db, tables):
    parts = []
    for table in tables:
        ident = '"' + table.replace('"', '""') + '"'
        parts.append(
            "SELECT '%s' || chr(9) || count(*) || chr(9) || COALESCE(md5(string_agg(x::text, chr(10) ORDER BY x::text)), '') FROM %s x"
            % (table, ident))
    raw = psql(db, ' UNION ALL '.join(parts))
    out = {}
    for line in raw.splitlines():
        name, count, digest = (line.split('\t') + ['', ''])[:3]
        out[name] = {'rows': int(count), 'md5': digest}
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', default='daxin')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if re.fullmatch(r'[A-Za-z0-9_]+', args.db) is None:
        parser.error('invalid database name')
    args.out.parent.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime('%Y%m%d%H%M%S')
    temp_db = 'daxin_restore_' + stamp
    existing = psql('postgres', "SELECT 1 FROM pg_database WHERE datname='%s'" % temp_db)
    if existing:
        parser.error('temporary database already exists')
    dump = Path('/tmp') / ('daxin-restore-%s.dump' % stamp)
    try:
        subprocess.run(['sudo', '-n', '-u', 'postgres', 'pg_dump', '-d', args.db, '-Fc', '-f', str(dump)],
                       check=True, capture_output=True, text=True, timeout=300, cwd='/tmp')
        subprocess.run(['sudo', '-n', '-u', 'postgres', 'createdb', temp_db],
                       check=True, capture_output=True, text=True, timeout=60, cwd='/tmp')
        subprocess.run(['sudo', '-n', '-u', 'postgres', 'pg_restore', '--single-transaction',
                        '--exit-on-error', '-d', temp_db, str(dump)],
                       check=True, capture_output=True, text=True, timeout=600, cwd='/tmp')
        source_tables = table_names(args.db)
        restored_tables = table_names(temp_db)
        source = fingerprints(args.db, source_tables)
        restored = fingerprints(temp_db, restored_tables)
        mismatches = []
        volatile_changes = []
        for table in sorted(set(source) | set(restored)):
            if source.get(table) == restored.get(table):
                continue
            if table in VOLATILE_TABLES and source.get(table, {}).get('rows') == restored.get(table, {}).get('rows'):
                volatile_changes.append({'table': table, 'source': source.get(table), 'restored': restored.get(table)})
            else:
                mismatches.append({'table': table, 'source': source.get(table), 'restored': restored.get(table)})
        report = {
            'ticket': 'RIZ-1313', 'passed': not mismatches and source_tables == restored_tables,
            'source_db': args.db, 'temporary_db': temp_db,
            'table_count': len(source_tables), 'mismatch_count': len(mismatches),
            'mismatches': mismatches[:20], 'volatile_tables': sorted(VOLATILE_TABLES),
            'volatile_content_changes': volatile_changes[:10],
            'scope': 'consistent pg_dump snapshot restored to a temporary database on the same cluster; source read-only',
        }
    except subprocess.CalledProcessError as exc:
        report = {'ticket': 'RIZ-1313', 'passed': False, 'source_db': args.db,
                  'temporary_db': temp_db, 'error': (exc.stderr or str(exc))[-500:]}
    finally:
        subprocess.run(['sudo', '-n', '-u', 'postgres', 'dropdb', '--if-exists', temp_db],
                       capture_output=True, text=True, timeout=60, cwd='/tmp')
        try:
            dump.unlink()
        except OSError:
            pass
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    args.out.write_text(rendered + '\n', encoding='utf-8')
    print(rendered)
    return 0 if report.get('passed') else 1


if __name__ == '__main__':
    sys.exit(main())
