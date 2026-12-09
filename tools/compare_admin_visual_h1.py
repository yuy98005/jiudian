#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""H1：配对真实/本地管理端 shell 路由截图并生成遮罩后区域化 diff。"""
import argparse, json, sys
from pathlib import Path
sys.path.insert(0, '/opt/workspaces/other-project/tools')
import visual_diff as vd

ROOT = Path('/opt/workspaces/other-project')
THRESHOLD = 0.02


def load_rows(fp):
    try:
        return json.load(open(fp, encoding='utf-8')).get('rows') or []
    except Exception:
        return []


def fmt_pct(x):
    return '%.2f%%' % (100 * float(x or 0))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--real', default=str(ROOT / 'capture-evidence/admin-visual-real-h1-20261209'))
    ap.add_argument('--local', default=str(ROOT / 'capture-evidence/local-visual/admin-h1'))
    ap.add_argument('--out', default=str(ROOT / 'capture-evidence/local-visual/admin-h1-diff'))
    ap.add_argument('--json-out', default=str(ROOT / 'docs/daxin-map/admin-h1-visual-diff.json'))
    ap.add_argument('--md-out', default=str(ROOT / 'docs/daxin-map/admin-h1-visual-diff.md'))
    args = ap.parse_args()
    real_dir = Path(args.real); local_dir = Path(args.local)
    out = Path(args.out); diff_dir = out / 'diffs'
    diff_dir.mkdir(parents=True, exist_ok=True)
    real_rows = load_rows(real_dir / 'result.json')
    local_rows = load_rows(local_dir / 'result.json')
    real_map = {x['key']: x for x in real_rows if x.get('shot')}
    local_map = {x['key']: x for x in local_rows if x.get('shot')}
    keys = [k for k, _, _ in __import__('h1_admin_visual_lib').BATCH1_ROUTES]
    keys = sorted(set(keys) | set(real_map) | set(local_map))
    pairs = []
    for key in keys:
        rr = real_map.get(key); lr = local_map.get(key)
        base = {'key': key, 'real_capture_passed': (rr or {}).get('passed'), 'local_capture_passed': (lr or {}).get('passed'),
                'real_text_len': (rr or {}).get('text_len'), 'local_text_len': (lr or {}).get('text_len')}
        if not rr:
            base.update({'status': 'missing_real', 'conclusion': '缺真实截图', 'notes': ['真实 capture 未产出该路由截图']})
            pairs.append(base); continue
        if not lr:
            base.update({'status': 'missing_local', 'conclusion': '缺本地截图', 'notes': ['本地 capture 未产出该路由截图']})
            pairs.append(base); continue
        real_rel = str((real_dir / rr['shot']).relative_to(ROOT)) if not rr['shot'].startswith('capture') else rr['shot']
        local_rel = str((local_dir / lr['shot']).relative_to(ROOT))
        # real shots 存于 real_dir/shots/；统一换算为 ROOT 相对路径
        real_rel = str((real_dir / rr['shot']).relative_to(ROOT))
        r = vd.compare_images(ROOT, real_rel, local_rel, diff_dir, 'admin-h1-' + key, THRESHOLD, masks=None)
        r.update(base)
        r['diff_image'] = r.get('diff_image')
        pairs.append(r)
    summary = {
        'real_shots': len(real_map), 'local_shots': len(local_map),
        'pair_candidates': len(keys),
        'compared': sum(1 for x in pairs if x.get('status') in ('similar', 'visual_difference')),
        'similar': sum(1 for x in pairs if x.get('status') == 'similar'),
        'visual_difference': sum(1 for x in pairs if x.get('status') == 'visual_difference'),
        'missing_real': sum(1 for x in pairs if x.get('status') == 'missing_real'),
        'missing_local': sum(1 for x in pairs if x.get('status') == 'missing_local'),
        'unable_compare': sum(1 for x in pairs if x.get('status') == 'unable_compare'),
    }
    data = {'generated_by': 'tools/compare_admin_visual_h1.py', 'real_dir': str(real_dir.relative_to(ROOT)),
            'local_dir': str(local_dir.relative_to(ROOT)), 'mask_config': None, 'pairs': pairs, 'summary': summary}
    Path(args.json_out).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    lines = ['# 管理端 H1 批次 1 视觉配对（只读普通业务模块）', '',
             '- 真实证据：`%s`' % data['real_dir'], '- 本地证据：`%s`' % data['local_dir'],
             '- viewport：1500x950；viewport 截图非 full_page。', '',
             '## 汇总', '',
             '- 真实 %d 张，本地 %d 张；配对 %d；高度相似 %d；视觉差异 %d；缺真实 %d；缺本地 %d；无法比较 %d。' % (
                 summary['real_shots'], summary['local_shots'], summary['compared'], summary['similar'],
                 summary['visual_difference'], summary['missing_real'], summary['missing_local'], summary['unable_compare']), '',
             '| 路由 | 状态 | 全局diff | 真实文本量 | 本地文本量 |',
             '|---|---|---|---|---|']
    for row in pairs:
        met = row.get('metrics') or {}
        lines.append('| %s | %s | %s | %s | %s |' % (row['key'], row.get('conclusion'), fmt_pct(met.get('diff_pixel_ratio')),
                                                   row.get('real_text_len'), row.get('local_text_len')))
    Path(args.md_out).write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == '__main__':
    main()
