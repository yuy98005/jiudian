#!/usr/bin/env python3
"""RIZ-1327: inventory existing management odds-log evidence without network access."""
import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / 'capture-evidence'
ENDPOINTS = {'getoddschangedata', 'getsubcompanyadjustoddsdata'}
LOCAL_BASELINE = 'local-verification/riz-1327-odds-game-isolation-20261211T173916Z/result.json'
AGENT_SUMMARY = 'agent-oddslog-readonly-20261208/maps/oddslog-readonly-summary.json'


def endpoint(path):
    return urlsplit(path).path.rstrip('/').rsplit('/', 1)[-1].lower()


def details(body):
    if not body.lstrip().startswith(b'{'):
        return None
    try:
        payload = json.loads(body)
    except (ValueError, UnicodeError):
        return None
    data = payload.get('Data')
    return len(data['Details']) if isinstance(data, dict) and isinstance(data.get('Details'), list) else None


def audit_root(root):
    entries = 0
    indexed = defaultdict(set)
    target_requests = []
    for index in sorted(root.rglob('index.jsonl')):
        for line in index.read_text(encoding='utf-8').splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            entries += 1
            name = endpoint(row.get('url') or row.get('path') or '')
            body_file = row.get('body_file')
            if body_file:
                indexed[index.parent / body_file].add(name)
            if name in ENDPOINTS:
                target_requests.append({'endpoint': name, 'http_status': row.get('status'),
                                        'method': row.get('method'), 'body_indexed': bool(body_file)})
    mentions = []
    detail_bodies = []
    files = [path for path in sorted(root.rglob('*')) if path.is_file() and not path.is_symlink()]
    for path in files:
        body = path.read_bytes()
        lower = body.lower()
        relative = str(path.relative_to(root))
        matches = sorted(name for name in ENDPOINTS if name.encode('ascii') in lower)
        if matches:
            mentions.append({'file': relative, 'endpoints': matches, 'sha256': hashlib.sha256(body).hexdigest(),
                             'indexed_as': sorted(indexed.get(path, ()))})
        row_count = details(body)
        if row_count is not None:
            detail_bodies.append({'file': relative, 'rows': row_count,
                                  'indexed_as': sorted(indexed.get(path, ()))})
    return {'root': root.name, 'files': len(files), 'index_entries': entries,
            'target_requests': target_requests, 'mentions': mentions, 'detail_bodies': detail_bodies}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path, help='New JSON evidence file')
    args = parser.parse_args()
    roots = [audit_root(root) for root in sorted(ARCHIVE.glob('admin-*')) if root.is_dir()]
    assert roots
    baseline = json.loads((ARCHIVE / LOCAL_BASELINE).read_text(encoding='utf-8'))
    assert baseline['passed']
    agent = json.loads((ARCHIVE / AGENT_SUMMARY).read_text(encoding='utf-8'))
    result = {
        'scope': 'existing top-level capture-evidence/admin-* roots; no external access',
        'management_archives': roots,
        'indexed_nonempty_odds_log_bodies': sum(
            body['rows'] > 0 and bool(ENDPOINTS.intersection(body['indexed_as']))
            for root in roots for body in root['detail_bodies']),
        'excluded_agent_summary': {'path': AGENT_SUMMARY, 'reason': 'different frontend and role',
                                   'response_count': len(agent['systemlog_responses'])},
        'isolated_baseline': {'path': LOCAL_BASELINE, 'rows_by_game': {
            str(game['game']): game['distinct_rows_checked'] for game in baseline['games']}},
    }
    with args.out.open('x', encoding='utf-8') as output:
        output.write(json.dumps(result, indent=2, ensure_ascii=False) + '\n')
    print(f"{len(roots)} archive roots checked; "
          f"{result['indexed_nonempty_odds_log_bodies']} indexed nonempty odds-log bodies; {args.out}")


if __name__ == '__main__':
    main()
