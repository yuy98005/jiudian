#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""汇总逐游戏 page-runtime-audit-game*.json 的分类和硬失败。"""
import json
import collections
from pathlib import Path

ROOT = Path('/opt/workspaces/other-project')
OUT = ROOT / 'docs/daxin-map'

def load_rows():
    for fp in sorted(OUT.glob('page-runtime-audit-game*.json')):
        gid = fp.stem.replace('page-runtime-audit-game', '')
        try:
            data = json.loads(fp.read_text(encoding='utf-8'))
        except Exception:
            continue
        for end, rows in data.items():
            for row in rows:
                yield gid, end, row

def main():
    summary = {}
    failures = []
    for gid, end, row in load_rows():
        bucket = summary.setdefault(gid, {}).setdefault(end, collections.Counter())
        cls = row.get('classification') or 'unknown'
        bucket[cls] += 1
        hard = cls == 'failed'
        if hard:
            failures.append({
                'game_id': gid, 'end': end, 'key': row.get('key'),
                'classification': cls,
                'template_error': row.get('template_error'),
                'pageerrors': row.get('pageerrors'),
                'console_errors': row.get('console_errors'),
                'bad': row.get('bad'),
                'text': (row.get('text') or '')[:160],
            })
    printable = {
        gid: {end: dict(counter) for end, counter in ends.items()}
        for gid, ends in sorted(summary.items())
    }
    context_bare_errors = []
    for gid, end, row in load_rows():
        if row.get('classification') == 'context_required' and row.get('bare_open_hard_error'):
            context_bare_errors.append({'game_id': gid, 'end': end, 'key': row.get('key')})
    result = {'summary': printable, 'hard_failures': failures, 'context_bare_errors': context_bare_errors}
    out = OUT / 'page-runtime-audit-summary.json'
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
