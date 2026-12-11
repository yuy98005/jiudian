#!/usr/bin/env python3
"""Compare default monitor row counts in saved real and local evidence."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REAL = ROOT / 'capture-evidence/agent-monitor9-visual-20261210'
ASSETS = ROOT / 'daxin-agent/webroot/game-assets'


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('local', type=Path, help='result.json from the local switch matrix')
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
    print(json.dumps({'scope': 'default monitor row counts; rendered DOM and source template hashes are fingerprints, not equality checks',
                      'local_matrix_passed': local['passed'], 'games': games}, indent=2))
    return int(not local['passed'] or any(game['comparison'] == 'mismatch' for game in games))


if __name__ == '__main__':
    raise SystemExit(main())
