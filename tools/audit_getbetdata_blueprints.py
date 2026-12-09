#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""9 游戏会员端 GetBetData 蓝图完整性审计/修复。

输入真实站只读证据（EvidenceStore index.jsonl + bodies），输出：
- comparison.json：逐游戏/逐玩法行数、marketType、BetNo 缺口
- comparison.md：人工对照表
- 可选 --write-blueprints：把真实逐玩法赔率行固化进 shared/game-blueprints/game*_GetBetData.json

该工具不连接真实站；真实补证由 capture_member_getbetdata_views.py 单独低频执行。
"""
import argparse
import copy
import json
import re
import sys
import time
import urllib.parse
from collections import defaultdict
from pathlib import Path

ROOT = Path('/opt/workspaces/other-project')
GAMES = [2001, 2002, 2003, 2102, 2103, 2202, 2203, 2300, 2301]
GAME_NAMES = {
    2001: '英国赛车', 2002: '英国极速赛车', 2003: '英国飞艇',
    2102: '英国时时彩', 2103: '英国极速时时彩',
    2202: '英国快乐彩', 2203: '英国极速快乐彩',
    2300: '英国快三', 2301: '英国极速快三',
}
BUSINESS_ODDS_ERROR = '获取号码赔率错误'
DEFAULT_EVIDENCE = [
    ROOT / 'capture-evidence' / 'member-pc',
    ROOT / 'capture-evidence' / 'member-getbetdata-2301-20261208',
    ROOT / 'capture-evidence' / 'member-getbetdata-2301-yuxx-20261208',
]


def read_json(fp, default=None):
    try:
        return json.loads(Path(fp).read_text(encoding='utf-8-sig'))
    except Exception:
        return default


def write_json(fp, obj):
    fp = Path(fp)
    fp.parent.mkdir(parents=True, exist_ok=True)
    fp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def game_id_from_url(url):
    host = urllib.parse.urlsplit(url).hostname or ''
    m = re.match(r'(\d{4})f\d+\.', host)
    return int(m.group(1)) if m else None


def parse_mtids(raw):
    try:
        return [int(x) for x in json.loads(raw or '[]')]
    except Exception:
        return []


def parse_evidence_dirs(paths):
    """返回 gid -> link -> best evidence。"""
    candidates = defaultdict(lambda: defaultdict(list))
    order = 0
    for base in paths:
        base = Path(base)
        idx = base / 'index.jsonl'
        if not idx.exists():
            continue
        for line in idx.read_text(encoding='utf-8').splitlines():
            try:
                rec = json.loads(line)
            except Exception:
                continue
            if rec.get('kind') != 'response' or '/Bet/GetBetData' not in rec.get('url', ''):
                continue
            if rec.get('status') != 200 or not rec.get('sha256'):
                continue
            gid = game_id_from_url(rec.get('url', ''))
            if gid not in GAMES:
                continue
            u = urllib.parse.urlsplit(rec['url'])
            qs = urllib.parse.parse_qs(u.query)
            link = (qs.get('Link') or qs.get('link') or ['?'])[0]
            mtids = parse_mtids((qs.get('MarketTypeIds') or [''])[0])
            body_fp = base / rec.get('body_file', '')
            body = None
            try:
                body = json.loads(body_fp.read_bytes().decode('utf-8-sig'))
            except Exception:
                pass
            data = body.get('Data') if isinstance(body, dict) else None
            rows = data.get('OddsDatas') if isinstance(data, dict) else None
            if isinstance(rows, list):
                kind = 'rows'
                err = None
            elif data == BUSINESS_ODDS_ERROR:
                kind = 'business_error'
                rows = []
                err = data
            else:
                kind = 'invalid'
                rows = []
                err = data if isinstance(data, str) else 'unparseable'
            order += 1
            candidates[gid][link].append({
                'kind': kind, 'rows': rows, 'error': err, 'market_type_ids': mtids,
                'sha256': rec.get('sha256'), 'bytes': rec.get('bytes'),
                'body_file': rec.get('body_file'), 'source_dir': str(base),
                'source_index': order, 'status': rec.get('status'), 'url': rec.get('url'),
            })

    best = defaultdict(dict)
    for gid, by_link in candidates.items():
        for link, items in by_link.items():
            def score(x):
                kind_score = 2 if x['kind'] == 'rows' else (1 if x['kind'] == 'business_error' else 0)
                return (kind_score, len(x['rows']), x.get('bytes') or 0, x['source_index'])
            best[gid][link] = max(items, key=score)
    return best


def canonical_views(gid, evidence_paths, observed_links):
    """从真实 gmap 读下注视图顺序/参数；缺 gmap 时退化为已观察 link。"""
    found = {}
    # 后传入的证据目录优先级更高，所以反序覆盖。
    for base in reversed([Path(x) for x in evidence_paths]):
        for rel in ('maps/getbetdata-game%d-gmap.json' % gid, 'maps/pc-game%d-gmap.json' % gid):
            gm = read_json(base / rel, None)
            if not isinstance(gm, dict):
                continue
            for key, val in gm.items():
                if isinstance(val, dict) and val.get('json') == '/Bet/GetBetData':
                    found[key] = val
    out = []
    for key, val in found.items():
        param = val.get('param') if isinstance(val.get('param'), dict) else {}
        out.append({
            'link': key,
            'market_type_ids': parse_mtids(param.get('MarketTypeIds', '')),
            'html': val.get('html'),
        })
    for link in sorted(observed_links):
        if link not in {x['link'] for x in out}:
            out.append({'link': link, 'market_type_ids': [], 'html': None})
    return out


def load_local_blueprint(gid):
    fp = ROOT / 'shared' / 'game-blueprints' / ('game%d_GetBetData.json' % gid)
    return fp, read_json(fp, {})


def blueprint_view(bp, link):
    views = bp.get('BlueprintViews') if isinstance(bp, dict) else None
    if isinstance(views, dict) and isinstance(views.get(link), dict):
        return views[link]
    return None


def filter_rows(rows, mtids):
    if not mtids:
        return list(rows or [])
    wanted = {int(x) for x in mtids}
    return [r for r in (rows or []) if int(r.get('MarketTypeId', 0) or 0) in wanted]


def local_file_rows(bp, link, mtids):
    view = blueprint_view(bp, link)
    if view and isinstance(view.get('OddsDatas'), list):
        return list(view['OddsDatas']), 'view'
    rows = ((bp.get('Data') or {}).get('OddsDatas') or []) if isinstance(bp.get('Data'), dict) else []
    return filter_rows(rows, mtids), 'default-filter'


def union_rows_by_view(views):
    merged = {}
    order = []
    for link, view in views.items():
        if not isinstance(view, dict) or not isinstance(view.get('OddsDatas'), list):
            continue
        for row in view['OddsDatas']:
            try:
                bn = int(row.get('BetNo'))
            except Exception:
                continue
            if bn not in merged:
                order.append(bn)
            merged[bn] = row
    return [merged[x] for x in order]


def row_mkt_rows(rows):
    return sorted({int(r.get('MarketTypeId', 0) or 0) for r in rows})


def row_betnos(rows):
    return sorted({int(r.get('BetNo', 0) or 0) for r in rows})


def short_list(vals, limit=14):
    vals = list(vals)
    if len(vals) <= limit:
        return ','.join(str(x) for x in vals) or '-'
    return ','.join(str(x) for x in vals[:limit]) + '…+%d' % (len(vals) - limit)


def compare_model(evidence_paths):
    real = parse_evidence_dirs(evidence_paths)
    sys.path.insert(0, str(ROOT / 'shared'))
    import sim  # noqa

    model = {
        'generated_at': time.strftime('%Y-%m-%d %H:%M:%S'),
        'evidence_dirs': [str(x) for x in evidence_paths if Path(x).exists()],
        'games': {},
    }
    for gid in GAMES:
        views = canonical_views(gid, evidence_paths, set(real.get(gid, {})))
        bp_fp, bp = load_local_blueprint(gid)
        game = {
            'name': GAME_NAMES[gid], 'blueprint_file': str(bp_fp), 'views': {},
            'real_union_rows': 0, 'file_union_rows': 0,
            'real_union_market_types': [], 'file_union_market_types': [],
            'missing_union_betnos': [], 'missing_union_market_types': [],
            'business_error_views': [], 'invalid_evidence_views': [], 'missing_evidence_views': [],
        }
        real_union = {}
        real_order = []
        for cv in views:
            link = cv['link']
            ev = real.get(gid, {}).get(link)
            mtids = cv['market_type_ids'] or (ev or {}).get('market_type_ids') or []
            real_rows = list((ev or {}).get('rows') or [])
            real_kind = (ev or {}).get('kind') or 'missing'
            for row in real_rows:
                try:
                    bn = int(row.get('BetNo'))
                except Exception:
                    continue
                if bn not in real_union:
                    real_order.append(bn)
                real_union[bn] = row

            file_rows, file_source = local_file_rows(bp, link, mtids)
            file_view = blueprint_view(bp, link)
            file_is_error = isinstance(file_view, dict) and int(file_view.get('Status', 1) or 1) != 1
            query = {
                'Link': [link],
                'MarketTypeIds': [json.dumps([str(x) for x in mtids], separators=(',', ':'))],
            }
            try:
                robj = sim.api_bet_data(query, {}, gid)
            except Exception as e:
                robj = {'Status': 99, 'Data': 'audit exception: ' + repr(e)}
            rdata = robj.get('Data') if isinstance(robj, dict) else None
            runtime_rows = rdata.get('OddsDatas') if isinstance(rdata, dict) else []
            runtime_error = rdata if not isinstance(rdata, dict) else None

            real_betnos = set(row_betnos(real_rows))
            file_betnos = set(row_betnos(file_rows))
            runtime_betnos = set(row_betnos(runtime_rows or []))
            real_mts = set(row_mkt_rows(real_rows))
            file_mts = set(row_mkt_rows(file_rows))
            runtime_mts = set(row_mkt_rows(runtime_rows or []))
            file_odds_diff = 0
            runtime_odds_diff = 0
            file_key_diff = 0
            real_by_no = {int(r.get('BetNo', 0) or 0): r for r in real_rows}
            for rows, which in ((file_rows, 'file'), (runtime_rows or [], 'runtime')):
                diff = 0
                for r in rows:
                    try:
                        bn = int(r.get('BetNo'))
                    except Exception:
                        continue
                    if bn in real_by_no and r.get('Odds') != real_by_no[bn].get('Odds'):
                        diff += 1
                if which == 'file':
                    file_odds_diff = diff
                else:
                    runtime_odds_diff = diff
            for r in real_rows:
                try:
                    bn = int(r.get('BetNo'))
                except Exception:
                    continue
                fr = next((x for x in file_rows if int(x.get('BetNo', 0) or 0) == bn), None)
                if fr is not None and set(fr.keys()) != set(r.keys()):
                    file_key_diff += 1

            item = {
                'market_type_ids': mtids,
                'real': {
                    'kind': real_kind, 'rows': len(real_rows), 'market_types': sorted(real_mts),
                    'betnos': sorted(real_betnos), 'error': (ev or {}).get('error'),
                    'sha256': (ev or {}).get('sha256'), 'source_dir': (ev or {}).get('source_dir'),
                },
                'file': {
                    'rows': len(file_rows), 'market_types': sorted(file_mts), 'betnos': sorted(file_betnos),
                    'source': file_source, 'is_error_view': file_is_error,
                    'missing_betnos': sorted(real_betnos - file_betnos),
                    'extra_betnos': sorted(file_betnos - real_betnos),
                    'missing_market_types': sorted(real_mts - file_mts),
                    'odds_value_diff_count_intersection_info': file_odds_diff,
                    'row_key_shape_diff_count': file_key_diff,
                },
                'runtime': {
                    'rows': len(runtime_rows or []), 'market_types': sorted(runtime_mts),
                    'missing_betnos': sorted(real_betnos - runtime_betnos),
                    'extra_betnos': sorted(runtime_betnos - real_betnos),
                    'missing_market_types': sorted(real_mts - runtime_mts),
                    'error': runtime_error, 'status': robj.get('Status') if isinstance(robj, dict) else None,
                    'odds_value_diff_count_intersection_info': runtime_odds_diff,
                },
            }
            if real_kind == 'business_error':
                item['file']['error_matches'] = file_is_error
                item['runtime']['error_matches'] = (runtime_error == BUSINESS_ODDS_ERROR)
                game['business_error_views'].append(link)
            elif real_kind == 'invalid':
                game['invalid_evidence_views'].append(link)
            elif real_kind == 'missing':
                game['missing_evidence_views'].append(link)
            game['views'][link] = item

        file_views = bp.get('BlueprintViews') if isinstance(bp.get('BlueprintViews'), dict) else None
        if file_views:
            file_union_rows = union_rows_by_view(file_views)
        else:
            file_union_rows = ((bp.get('Data') or {}).get('OddsDatas') or []) if isinstance(bp.get('Data'), dict) else []
        real_union_rows = [real_union[x] for x in real_order]
        real_b = set(row_betnos(real_union_rows))
        file_b = set(row_betnos(file_union_rows))
        real_m = set(row_mkt_rows(real_union_rows))
        file_m = set(row_mkt_rows(file_union_rows))
        game['real_union_rows'] = len(real_b)
        game['file_union_rows'] = len(file_b)
        game['real_union_market_types'] = sorted(real_m)
        game['file_union_market_types'] = sorted(file_m)
        game['missing_union_betnos'] = sorted(real_b - file_b)
        game['missing_union_market_types'] = sorted(real_m - file_m)
        game['extra_union_betnos'] = sorted(file_b - real_b)
        game['extra_union_market_types'] = sorted(file_m - real_m)
        model['games'][str(gid)] = game
    return model


def render_markdown(model):
    lines = []
    lines.append('# 9 游戏 GetBetData 蓝图完整性审计')
    lines.append('')
    lines.append('- 生成时间：%s' % model['generated_at'])
    lines.append('- 证据目录：%s' % '；'.join(model['evidence_dirs']))
    lines.append('- 口径：真实行=真实站 `/Bet/GetBetData` 逐玩法只读响应；本地文件行=`game*_GetBetData.json` 同视图行；运行时行=`sim.api_bet_data` 同参数输出。赔率值差异只作快照时间信息，不作为结构缺口；结构缺口按 BetNo/MarketType/字段键判断。')
    lines.append('')
    lines.append('## 9 游戏汇总对照')
    lines.append('')
    lines.append('| 游戏 | 名称 | 真实联合行 | 本地联合行 | 缺行 | 真实 MT | 本地 MT | 缺 MT | 结论 |')
    lines.append('|---:|---|---:|---:|---:|---:|---:|---:|---|')
    for gid in GAMES:
        g = model['games'][str(gid)]
        missing_rows = len(g['missing_union_betnos'])
        missing_mts = len(g['missing_union_market_types'])
        if g['missing_evidence_views'] or g['invalid_evidence_views']:
            verdict = '证据缺口'
        elif missing_rows or missing_mts:
            verdict = '本地缺口'
        else:
            verdict = '结构闭合'
        lines.append('| %d | %s | %d | %d | %d | %d | %d | %s | %s |' % (
            gid, g['name'], g['real_union_rows'], g['file_union_rows'], missing_rows,
            len(g['real_union_market_types']), len(g['file_union_market_types']),
            short_list(g['missing_union_market_types']), verdict))
    lines.append('')
    lines.append('## 逐玩法视图对照')
    lines.append('')
    lines.append('| 游戏 | 视图 | 真实行/MT | 本地文件行/MT | 运行时行/MT | 文件缺行 | 运行缺行 | 缺 MT | 备注 |')
    lines.append('|---:|---|---:|---:|---:|---:|---:|---|---|')
    for gid in GAMES:
        g = model['games'][str(gid)]
        for link, v in g['views'].items():
            real = v['real']; filex = v['file']; rt = v['runtime']
            note = ''
            if real['kind'] == 'business_error':
                note = '真实业务错误：%s；运行%s' % (real['error'], '一致' if rt.get('error_matches') else '不一致')
                rr = 'err'
                fr = 'err' if filex.get('is_error_view') else '0'
                tr = 'err' if rt.get('error_matches') else '0'
                lines.append('| %d | %s | %s | %s | %s | 0 | 0 | - | %s |' % (gid, link, rr, fr, tr, note))
                continue
            if real['kind'] in ('missing', 'invalid'):
                note = '真实证据%s' % ('缺失' if real['kind'] == 'missing' else '无效：%s' % real.get('error'))
            miss_mts = filex['missing_market_types']
            lines.append('| %d | %s | %d/%d | %d/%d | %d/%d | %d | %d | %s | %s |' % (
                gid, link, real['rows'], len(real['market_types']), filex['rows'], len(filex['market_types']),
                rt['rows'], len(rt['market_types']), len(filex['missing_betnos']), len(rt['missing_betnos']),
                short_list(miss_mts), note or '-'))
    lines.append('')
    lines.append('## 证据异常/缺口')
    lines.append('')
    any_gap = False
    for gid in GAMES:
        g = model['games'][str(gid)]
        parts = []
        if g['missing_evidence_views']:
            parts.append('缺真实证据：' + ','.join(g['missing_evidence_views']))
        if g['invalid_evidence_views']:
            parts.append('无效证据：' + ','.join(g['invalid_evidence_views']))
        if parts:
            any_gap = True
            lines.append('- %d %s：%s' % (gid, g['name'], '；'.join(parts)))
    if not any_gap:
        lines.append('- 无。')
    lines.append('')
    lines.append('详细 BetNo 级缺口见同目录 `comparison.json`。')
    lines.append('')
    return '\n'.join(lines)


def source_ref(ev):
    if not ev:
        return None
    try:
        rel = str(Path(ev['source_dir']).relative_to(ROOT))
    except Exception:
        rel = ev.get('source_dir')
    return {'dir': rel, 'sha256': ev.get('sha256'), 'bytes': ev.get('bytes')}


def repair_blueprints(model, evidence_paths, allow_derived=True):
    """把真实逐视图行合并为游戏级联合赔率目录。

    采用 A1 已落地的口径：`Data.OddsDatas` 保存按 BetNo 数值排序的完整联合行；
    重复 BetNo 只有在 marketType/odds/字段键零冲突时才合并。已经有完整联合行且
    无结构缺口的文件不改，避免把完整游戏仅因快照赔率不同而产生噪音 diff。
    """
    real = parse_evidence_dirs(evidence_paths)
    changed = []
    skipped = []
    for gid in GAMES:
        bp_fp, bp = load_local_blueprint(gid)
        viewspec = canonical_views(gid, evidence_paths, set(real.get(gid, {})))
        merged = {}
        conflicts = []
        direct_views = {}
        error_views = {}
        evidence_holes = []
        for cv in viewspec:
            link = cv['link']
            ev = real.get(gid, {}).get(link)
            if ev and ev['kind'] == 'rows':
                direct_views[link] = len(ev['rows'])
                for row in ev['rows']:
                    try:
                        bn = int(row.get('BetNo'))
                    except Exception:
                        continue
                    sig = (int(row.get('MarketTypeId', 0) or 0), row.get('Odds'), tuple(sorted(row.keys())))
                    if bn in merged and merged[bn][0] != sig:
                        conflicts.append({'BetNo': bn, 'link': link})
                    elif bn not in merged:
                        merged[bn] = (sig, copy.deepcopy(row))
            elif ev and ev['kind'] == 'business_error':
                error_views[link] = ev['error']
            else:
                evidence_holes.append(link)
        if conflicts:
            skipped.append({'game': gid, 'reason': 'cross-view row conflict', 'conflicts': conflicts[:20]})
            continue
        if not merged:
            skipped.append({'game': gid, 'reason': 'no valid real rows'})
            continue
        union_rows = [merged[bn][1] for bn in sorted(merged)]
        cur_rows = ((bp.get('Data') or {}).get('OddsDatas') or []) if isinstance(bp.get('Data'), dict) else []
        cur_betnos = sorted({int(r.get('BetNo', 0) or 0) for r in cur_rows})
        new_betnos = sorted({int(r.get('BetNo', 0) or 0) for r in union_rows})
        cur_mts = sorted({int(r.get('MarketTypeId', 0) or 0) for r in cur_rows})
        new_mts = sorted({int(r.get('MarketTypeId', 0) or 0) for r in union_rows})
        if cur_betnos == new_betnos and cur_mts == new_mts and len(cur_rows) == len(union_rows):
            skipped.append({'game': gid, 'reason': 'already structurally complete', 'rows': len(cur_rows), 'direct_views': direct_views, 'business_error_views': error_views, 'evidence_holes': evidence_holes})
            continue
        if not isinstance(bp.get('Data'), dict):
            skipped.append({'game': gid, 'reason': 'blueprint Data missing'})
            continue
        bp['Data']['OddsDatas'] = union_rows
        write_json(bp_fp, bp)
        changed.append({
            'game': gid, 'file': str(bp_fp), 'rows_before': len(cur_rows), 'rows_after': len(union_rows),
            'market_types_after': len(new_mts), 'direct_views': direct_views,
            'business_error_views': error_views, 'evidence_holes': evidence_holes,
        })
    return {'changed': changed, 'skipped': skipped}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--evidence', action='append', help='真实证据目录，可重复；默认使用 member-pc + 2301 补证')
    ap.add_argument('--out', default=str(ROOT / 'capture-evidence' / 'member-getbetdata-blueprint-audit-20261208'))
    ap.add_argument('--write-blueprints', action='store_true')
    args = ap.parse_args()
    evidence = [Path(x) for x in (args.evidence or DEFAULT_EVIDENCE)]
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    model = compare_model(evidence)
    write_json(out / 'comparison.json', model)
    (out / 'comparison.md').write_text(render_markdown(model), encoding='utf-8')
    result = {'out': str(out), 'write_blueprints': bool(args.write_blueprints)}
    if args.write_blueprints:
        result['repair'] = repair_blueprints(model, evidence)
    write_json(out / 'run-result.json', result)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
