#!/usr/bin/env python3
"""Inventory quick-open/close DOM controls without opening captured sessions."""
import argparse
import hashlib
import json
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CAPTURES = ROOT / 'capture-evidence'
CONTROL_IDS = {'quickopen', 'quickclose'}


class IdCollector(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()

    def handle_starttag(self, tag, attrs):
        self.ids.update(value for key, value in attrs if key == 'id' and value)


def inspect(path):
    raw = path.read_bytes()
    parser = IdCollector()
    parser.feed(raw.decode('utf-8-sig', errors='replace'))
    return {'path': str(path.relative_to(ROOT)), 'sha256': hashlib.sha256(raw).hexdigest(),
            'status_frame': {'period_status', 'member-online-count'} <= parser.ids,
            'controls': sorted(CONTROL_IDS & parser.ids)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('u05_result', type=Path, help='existing local U05 browser result.json')
    args = parser.parse_args()
    samples = [inspect(path) for folder in sorted(CAPTURES.iterdir())
               if folder.name.startswith(('agent-', 'real-agent'))
               for path in sorted(folder.glob('pages/*ifr_period_status.html'))]
    status_frames = [sample for sample in samples if sample['status_frame']]
    browser = json.loads(args.u05_result.read_text())['period_status']
    result = {
        'scope': 'Saved rendered status frames versus local U05; absence is not an authorization rule.',
        'agent_template': inspect(ROOT / 'daxin-agent/webroot/_pages/game_status.html'),
        'status_frames': len(status_frames),
        'status_frames_with_controls': sum(bool(sample['controls']) for sample in status_frames),
        'unclassified_frames': len(samples) - len(status_frames),
        'local_browser': {key: browser[key] for key in ('mode', 'has_controls')},
        'samples': samples,
    }
    print(json.dumps(result, indent=2))
    return 0 if status_frames else 1


if __name__ == '__main__':
    raise SystemExit(main())
