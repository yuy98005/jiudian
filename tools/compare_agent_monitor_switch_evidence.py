#!/usr/bin/env python3
"""Compare default monitor row counts in saved real and local evidence."""
import argparse
import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
REAL = ROOT / 'capture-evidence/agent-monitor9-visual-20261210'
ASSETS = ROOT / 'daxin-agent/webroot/game-assets'
STATIC_2301 = ROOT / 'capture-evidence/agent-2301-static-public-b3'
MONITOR_FILES = ('betdetail.html', 'betlist.html', 'company-sell.html',
                 'guide-monitor.html', 'monitor.html', 'sell.html', 'tiaopei.html')


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def compare_static_2301():
    index = (STATIC_2301 / 'index.jsonl').read_text().splitlines()
    sources = {}
    for line in index:
        row = json.loads(line)
        path = urlsplit(row['url']).path
        prefix = '/Htmls/Monitor/'
        marker = path.find(prefix)
        if marker >= 0 and row['status'] == 200:
            sources[path[marker + len(prefix):]] = row['sha256']
    compared = []
    for name in MONITOR_FILES:
        digest = sources.get(name)
        local = ASSETS / 'type4/Htmls/Monitor' / name
        local_digest = sha256(local)
        state = 'missing_capture'
        if digest:
            source = STATIC_2301 / 'bodies' / digest
            if sha256(source) != digest:
                state = 'invalid_capture'
            elif local_digest == digest:
                state = 'byte_match'
            elif source.read_bytes().startswith(b'\xef\xbb\xbf') and local_digest == (
                    hashlib.sha256(source.read_bytes()[3:]).hexdigest()):
                state = 'match_without_utf8_bom'
            else:
                state = 'mismatch'
        compared.append({'file': name, 'comparison': state, 'capture_sha256': digest,
                         'local_sha256': local_digest})
    return compared


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('local', type=Path, help='result.json from the local switch matrix')
    parser.add_argument('--static-2301', action='store_true',
                        help='also compare saved public 2301 templates byte-for-byte')
    args = parser.parse_args()
    local = json.loads(args.local.read_text())
    real = json.loads((REAL / 'result.json').read_text())
    captured = {step['name'][5:]: step['detail']['rows'] for step in real['steps']
                if step['name'].startswith('shot_') and step['passed']}
    games = []
    for game in local['meta']['games']:
        gid = game['id']
        counts = sorted({leg['state']['row_count'] for leg in local['legs']
                         if leg['target'] == gid and leg['passed']})
        real_count = captured.get(gid)
        games.append({
            'game': gid,
            'captured_rows': real_count,
            'local_rows': counts,
            'comparison': 'no_real_capture' if real_count is None else
                          'match' if counts == [real_count] else 'mismatch',
            'captured_dom_sha256': sha256(REAL / f'agent-{gid}-monitor.html'),
            'local_template_sha256': sha256(ASSETS / f"type{game['type']}/Htmls/Monitor/monitor.html"),
        })
    result = {'scope': 'default monitor row counts; rendered DOM and source template hashes are fingerprints, not equality checks',
              'local_matrix_passed': local['passed'], 'games': games}
    static = compare_static_2301() if args.static_2301 else []
    if args.static_2301:
        result['static_2301'] = static
    print(json.dumps(result, indent=2))
    return int(not local['passed'] or any(game['comparison'] == 'mismatch' for game in games)
               or any(row['comparison'] not in ('byte_match', 'match_without_utf8_bom') for row in static))


if __name__ == '__main__':
    raise SystemExit(main())
