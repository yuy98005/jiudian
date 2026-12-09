#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把代理端 setting.* 真实响应证据安装进 daxin-agent/mock/data。

默认只回写 Status=1 且 Data 为非空 dict/list 的成功 schema；
业务错误只在显式 --write-errors 时回写。登录失效/锁定噪音永不回写。
"""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path('/opt/workspaces/other-project')
MOCK = ROOT / 'daxin-agent/mock/data'
ENDPOINTS = {
    'setting.basic': '/SettingBasic/GetBasicSetting',
    'setting.betlimit': '/SettingBetLimit/GetSetting',
    'setting.odds': '/SettingOddsWater/GetSettingOdds',
    'setting.oddsdrop': '/SettingOddsReduce/GetSettingOddsAutoReduce',
    'setting.oddsreduce': '/SettingOddsReduce/GetSettingOddsReduce',
    'setting.oddsreduce2': '/SettingSubCompanyOddsReduce/GetSubCompanySettingOddsReduce',
    'setting.other': '/SettingExtra/GetExtraSetting',
    'setting.sell': '/SettingSell/GetSettingSellData',
}
RANK = {'success_schema': 0, 'business_error': 1, 'auth_noise': 2, 'json_other': 3, 'nonjson': 4, 'unreadable': 5}


def norm_path(url):
    path = urlsplit(url).path
    return re.sub(r'^/\(S\([^)]*\)\)', '', path)


def classify(body):
    try:
        payload = json.loads(body.decode('utf-8-sig', errors='replace'))
    except Exception:
        return {'classification': 'nonjson'}
    st = payload.get('Status') if isinstance(payload, dict) else None
    data = payload.get('Data') if isinstance(payload, dict) else None
    if st == 1 and isinstance(data, (dict, list)) and len(data) > 0:
        cls = 'success_schema'
    elif st == 1:
        cls = 'success_empty'
    elif st == 2:
        cls = 'business_error'
    elif st == 3:
        cls = 'auth_noise'
    else:
        cls = 'json_other'
    return {
        'classification': cls,
        'json_status': st,
        'message': data if isinstance(data, str) else '',
        'data_keys': sorted(data.keys()) if isinstance(data, dict) else [],
        'data_len': len(data) if isinstance(data, (dict, list)) else 0,
    }


def scan_dirs(dirs):
    rows = {}
    ep_to_module = {v: k for k, v in ENDPOINTS.items()}
    for capture_dir in dirs:
        cdir = Path(capture_dir)
        idx = cdir / 'index.jsonl'
        if not idx.exists():
            continue
        for line_no, line in enumerate(idx.read_text(encoding='utf-8', errors='ignore').splitlines(), 1):
            try:
                rec = json.loads(line)
            except Exception:
                continue
            if rec.get('kind') != 'response':
                continue
            url = rec.get('url') or ''
            path = norm_path(url)
            if path not in ep_to_module:
                continue
            host = urlsplit(url).netloc
            m = re.match(r'(\d+)b\d+\.', host)
            if not m:
                continue
            gid = int(m.group(1))
            sha = rec.get('sha256') or ''
            body_path = cdir / 'bodies' / sha if sha else None
            if body_path and body_path.exists():
                body = body_path.read_bytes()
                detail = classify(body)
            else:
                body = None
                detail = {'classification': 'unreadable'}
            row = {
                'module': ep_to_module[path],
                'endpoint': path,
                'game_id': gid,
                'capture_dir': str(cdir),
                'capture_name': cdir.name,
                'line': line_no,
                'url': url,
                'http_status': rec.get('status'),
                'sha256': sha,
                'body_bytes': len(body) if body is not None else rec.get('bytes'),
                'ts': rec.get('ts') or 0,
                **detail,
            }
            key = (path, gid)
            old = rows.get(key)
            rank = RANK.get(row['classification'], 9)
            old_rank = RANK.get(old['classification'], 9) if old else 99
            # 成功优先；同类取时间靠后的可读证据。不可读只在无其他证据时保留。
            if old is None or rank < old_rank or (rank == old_rank and float(row['ts'] or 0) >= float(old.get('ts') or 0)):
                rows[key] = row
    return rows


def install(rows, write_errors=False, dry_run=False):
    written = []
    skipped = []
    for (endpoint, gid), row in sorted(rows.items()):
        cls = row['classification']
        if cls != 'success_schema' and not (write_errors and cls == 'business_error'):
            skipped.append({'endpoint': endpoint, 'game_id': gid, 'classification': cls, 'message': row.get('message') or ''})
            continue
        sha = row.get('sha256') or ''
        src = Path(row['capture_dir']) / 'bodies' / sha
        if not src.exists():
            skipped.append({'endpoint': endpoint, 'game_id': gid, 'classification': cls, 'reason': 'body_missing'})
            continue
        rel = endpoint.strip('/') + '.json'
        dst = MOCK / ('game%d' % gid) / rel
        action = 'write'
        if dst.exists() and dst.read_bytes() == src.read_bytes():
            action = 'unchanged'
        elif not dry_run:
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(src.read_bytes())
        written.append({'endpoint': endpoint, 'game_id': gid, 'classification': cls, 'source': str(src), 'target': str(dst), 'action': action, 'sha256': hashlib.sha256(src.read_bytes()).hexdigest()})
    return written, skipped


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('dirs', nargs='+', help='capture-evidence 目录')
    ap.add_argument('--write-errors', action='store_true', help='同时回写真实 Status=2 业务错误')
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--summary-out', help='安装摘要 JSON 输出路径')
    args = ap.parse_args()
    rows = scan_dirs([Path(x) for x in args.dirs])
    written, skipped = install(rows, write_errors=args.write_errors, dry_run=args.dry_run)
    out = {
        'row_count': len(rows),
        'written': written,
        'skipped': skipped,
        'rows': sorted(rows.values(), key=lambda r: (r['endpoint'], r['game_id'])),
    }
    text = json.dumps(out, ensure_ascii=False, indent=2) + '\n'
    if args.summary_out:
        fp = Path(args.summary_out)
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_text(text, encoding='utf-8')
    print(json.dumps({'rows': len(rows), 'written': len(written), 'skipped': len(skipped), 'dry_run': args.dry_run}, ensure_ascii=False))


if __name__ == '__main__':
    main()
