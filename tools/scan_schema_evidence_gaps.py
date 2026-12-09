#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""盘点会员/代理 API 的真实成功 schema 证据缺口。

只读取本地 alignment-inventory 与 capture-evidence，不访问真实站，也不探测本地服务。
输出：
- docs/daxin-map/schema-evidence-gaps.json
- docs/daxin-map/schema-evidence-gaps.md
"""
import ast
import json
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = ROOT / 'docs/daxin-map/alignment-inventory.json'
RUNTIME_AUDIT = ROOT / 'tools/verify_game_pages_runtime.py'
OUT_JSON = ROOT / 'docs/daxin-map/schema-evidence-gaps.json'
OUT_MD = ROOT / 'docs/daxin-map/schema-evidence-gaps.md'
PLACEHOLDER_SHA = '80336972220ab12c30531bf3c2141dd7f03c4a39d3a342136cd735a6a0e19da1'

CATEGORY_ORDER = [
    'real_success',
    'real_success_empty_only',
    'real_business_error_only',
    'real_auth_noise_only',
    'real_http404_only',
    'no_real_api_evidence',
    'mixed_evidence',
]
CATEGORY_LABELS = {
    'real_success': '真实成功证据',
    'real_success_empty_only': '仅空成功',
    'real_business_error_only': '仅真实业务错误',
    'real_auth_noise_only': '仅登录失效/锁定噪音',
    'real_http404_only': '仅真实 404/934',
    'no_real_api_evidence': '完全无真实响应体证据',
    'mixed_evidence': '混合/未归类证据',
}
CATEGORY_BASE_RISK = {
    'real_success': 0,
    'real_success_empty_only': 70,
    'real_business_error_only': 100,
    'real_auth_noise_only': 80,
    'real_http404_only': 60,
    'no_real_api_evidence': 90,
    'mixed_evidence': 50,
}
SPECIAL_APIS = {
    'member_quick_limit_water': '/Member/GetMemberQuickLimitWater',
    'monitor_get_bet_list': '/Monitor/GetBetList',
}
AUTH_WORDS = (
    '登录失效', '登入失效', '重新登录', '信息过期',
    '账号已退出', '帐号已退出',
    '账号已经被锁定', '账号已被锁定', '帐号已经被锁定', '帐号已被锁定',
    '账户已经被锁定', '账户已被锁定',
    'IP已锁定', 'IP 锁定', 'ip locked', 'ip is locked',
)
COOKIELESS_RE = re.compile(r'^/\(S\([^)]*\)\)')


def normalize_path(value):
    """去 query、cookieless session 与尾部 slash，用于 API path 精确匹配。"""
    if not value:
        return ''
    text = str(value)
    path = urlsplit(text).path if '://' in text else text.split('?', 1)[0]
    path = COOKIELESS_RE.sub('', path)
    if len(path) > 1:
        path = path.rstrip('/')
    return path


def load_literal_assignments(path, names):
    """不执行 runtime 审计器，只从 AST 读取其中的分类常量。"""
    result = {name: {} for name in names}
    try:
        tree = ast.parse(path.read_text(encoding='utf-8'))
    except Exception:
        return result
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        for target in node.targets:
            if isinstance(target, ast.Name) and target.id in names:
                try:
                    result[target.id] = ast.literal_eval(node.value)
                except Exception:
                    pass
    return result


def host_matches(end, host, game_id):
    """按端别与游戏 ID 归因证据，避免会员 f 系与代理 b 系互相污染。"""
    host = (host or '').lower()
    gid = str(game_id or '')
    if end == 'member':
        if gid:
            return re.match(r'^%sf\d+\.' % re.escape(gid), host) is not None
        return re.match(r'^f\d+\.', host) is not None
    if end == 'agent':
        if gid:
            return re.match(r'^%sb\d+\.' % re.escape(gid), host) is not None
        return re.match(r'^b\d+\.', host) is not None
    return False


def body_refs(capture_dir, record):
    refs = []
    body_file = record.get('body_file')
    if isinstance(body_file, str) and body_file:
        p = Path(body_file)
        refs.append(p if p.is_absolute() else capture_dir / p)
    sha = record.get('sha256')
    if isinstance(sha, str) and sha:
        refs.append(capture_dir / 'bodies' / sha)
    out = []
    seen = set()
    for ref in refs:
        key = str(ref)
        if key not in seen:
            seen.add(key)
            out.append(ref)
    return out


def read_evidence_index():
    """读取全部 capture-evidence index.jsonl；此处只加载元数据，body 按需后读。"""
    by_path = defaultdict(list)
    stats = {
        'dirs': 0,
        'response_records': 0,
        'body_backed_records': 0,
        'parse_error_lines': 0,
    }
    for index_file in sorted((ROOT / 'capture-evidence').glob('*/index.jsonl')):
        capture_dir = index_file.parent
        stats['dirs'] += 1
        try:
            lines = index_file.read_text(encoding='utf-8', errors='ignore').splitlines()
        except OSError:
            continue
        for line_no, line in enumerate(lines, 1):
            try:
                record = json.loads(line)
            except Exception:
                stats['parse_error_lines'] += 1
                continue
            if record.get('kind') != 'response':
                continue
            url = record.get('url') or ''
            parsed = urlsplit(url)
            path = normalize_path(parsed.path)
            if not path:
                continue
            refs = body_refs(capture_dir, record)
            stats['response_records'] += 1
            if refs:
                stats['body_backed_records'] += 1
            by_path[path].append({
                'capture_dir': capture_dir.name,
                'line': line_no,
                'url': url,
                'host': parsed.netloc.lower(),
                'path': path,
                'status': int(record.get('status') or 0),
                'bytes': record.get('bytes'),
                'sha256': record.get('sha256'),
                'content_type': record.get('content_type'),
                'body_error': record.get('body_error'),
                '_body_refs': refs,
            })
    for path in by_path:
        by_path[path].sort(key=lambda x: (x['capture_dir'], x['line'], x['url']))
    stats['unique_paths'] = len(by_path)
    return by_path, stats


def load_body(entry, cache):
    for ref in entry.get('_body_refs') or []:
        key = str(ref)
        if key not in cache:
            try:
                cache[key] = ref.read_bytes() if ref.is_file() else None
            except OSError:
                cache[key] = None
        if cache[key] is not None:
            return cache[key], key
    return None, None


def contains_auth_noise(text):
    value = str(text or '')
    lower = value.lower()
    return any(word in value or word.lower() in lower for word in AUTH_WORDS)


def shape_label(value):
    if isinstance(value, dict):
        keys = sorted(str(k) for k in value.keys())
        suffix = ','.join(keys[:24])
        if len(keys) > 24:
            suffix += ',…+%d' % (len(keys) - 24)
        return 'dict(keys=%d:%s)' % (len(keys), suffix)
    if isinstance(value, list):
        if not value:
            return 'list(empty)'
        first = value[0]
        if isinstance(first, dict):
            keys = sorted(str(k) for k in first.keys())
            suffix = ','.join(keys[:16])
            if len(keys) > 16:
                suffix += ',…+%d' % (len(keys) - 16)
            return 'list(len=%d,item=dict(keys=%d:%s))' % (len(value), len(keys), suffix)
        return 'list(len=%d,item=%s)' % (len(value), type(first).__name__)
    if value is None:
        return 'null'
    return type(value).__name__


def short_message(value, limit=120):
    if not isinstance(value, str):
        return ''
    text = ' '.join(value.split())
    return text[:limit]


def classify_response(meta, body):
    status = int(meta.get('status') or 0)
    byte_len = len(body) if body is not None else meta.get('bytes')
    if status == 404 and (meta.get('sha256') == PLACEHOLDER_SHA or byte_len == 934):
        return {'type': 'http404', 'json_status': None, 'message': '', 'data_shape': ''}
    if body is None or len(body) == 0:
        return {'type': 'unreadable', 'json_status': None, 'message': meta.get('body_error') or '', 'data_shape': ''}

    raw = body.decode('utf-8-sig', errors='replace')
    try:
        payload = json.loads(raw)
    except Exception:
        payload = None

    if isinstance(payload, dict) and 'Status' in payload:
        status_json = payload.get('Status')
        data = payload.get('Data')
        message = short_message(data)
        if status_json == 3 or contains_auth_noise(data) or (status_json in (2, 3) and contains_auth_noise(raw)):
            return {'type': 'auth_noise', 'json_status': status_json, 'message': message, 'data_shape': shape_label(data)}
        if status_json == 1:
            if isinstance(data, (dict, list)) and len(data) > 0:
                return {'type': 'success_schema', 'json_status': status_json, 'message': '', 'data_shape': shape_label(data)}
            if isinstance(data, (dict, list)) or data in (None, ''):
                return {'type': 'success_empty', 'json_status': status_json, 'message': '', 'data_shape': shape_label(data)}
            return {'type': 'success_scalar', 'json_status': status_json, 'message': '', 'data_shape': shape_label(data)}
        if status_json == 2:
            return {'type': 'business_error', 'json_status': status_json, 'message': message, 'data_shape': shape_label(data)}
        return {'type': 'json_status_other', 'json_status': status_json, 'message': message, 'data_shape': shape_label(data)}

    if contains_auth_noise(raw):
        return {'type': 'auth_noise', 'json_status': None, 'message': short_message(raw), 'data_shape': ''}
    if status == 404:
        return {'type': 'http404_other', 'json_status': None, 'message': '', 'data_shape': ''}
    if status >= 400:
        return {'type': 'http_error', 'json_status': None, 'message': '', 'data_shape': ''}
    if status == 200:
        return {'type': 'nonjson_200', 'json_status': None, 'message': '', 'data_shape': ''}
    return {'type': 'other', 'json_status': None, 'message': '', 'data_shape': ''}


def counter_sorted(items):
    return dict(sorted(Counter(items).items()))


def choose_samples(hits, limit=5):
    preferred = ['success_schema', 'success_empty', 'success_scalar', 'business_error', 'auth_noise', 'http404']
    selected = []
    used = set()
    for typ in preferred:
        for hit in hits:
            key = (hit['capture_dir'], hit['line'])
            if hit['evidence_type'] == typ and key not in used:
                selected.append(hit)
                used.add(key)
                break
        if len(selected) >= limit:
            break
    for hit in hits:
        if len(selected) >= limit:
            break
        key = (hit['capture_dir'], hit['line'])
        if key not in used:
            selected.append(hit)
            used.add(key)
    return [{
        'capture_dir': h['capture_dir'],
        'line': h['line'],
        'url': h['url'],
        'status': h['status'],
        'bytes': h.get('bytes'),
        'sha256': h.get('sha256'),
        'evidence_type': h['evidence_type'],
        'json_status': h.get('json_status'),
        'message': h.get('message') or '',
        'data_shape': h.get('data_shape') or '',
    } for h in selected]


def classify_row(type_counts):
    types = set(type_counts)
    if not types:
        return 'no_real_api_evidence'
    if 'success_schema' in types:
        return 'real_success'
    if types == {'success_empty'}:
        return 'real_success_empty_only'
    if types == {'business_error'}:
        return 'real_business_error_only'
    if types == {'auth_noise'}:
        return 'real_auth_noise_only'
    if types == {'http404'}:
        return 'real_http404_only'
    return 'mixed_evidence'


def classification_reason(category, type_counts):
    if category == 'real_success':
        return '存在 Status=1 且 Data 为非空 dict/list 的真实响应'
    if category == 'real_success_empty_only':
        return '只有 Status=1 但 Data 为空数组/空对象/空值'
    if category == 'real_business_error_only':
        return '可读真实响应只有 Status=2 业务错误'
    if category == 'real_auth_noise_only':
        return '可读真实响应只有 Status=3 或登录失效/账号锁定/IP 锁定文本'
    if category == 'real_http404_only':
        return '可读真实响应只有 404/934'
    if category == 'no_real_api_evidence':
        return '没有可读取的真实响应 body'
    return '证据类型混合，需人工复核：' + ','.join(sorted(type_counts))


def risk_score(local_api, category, special=False, runtime_classification=''):
    if category == 'real_success':
        return 0
    state = (local_api or {}).get('state')
    json_status = (local_api or {}).get('json_status')

    # 本工单的核心风险是“本地冒充成功”。真实业务错误/404 与本地错误/404
    # 已经同向时，只能算低优先级证据缺口，不能和伪造成功混为一谈。
    if category == 'real_http404_only' and state == 'http_404':
        score = 5
    elif category == 'real_business_error_only' and state == 'ok' and json_status == 2:
        score = 20
    else:
        score = CATEGORY_BASE_RISK.get(category, 50)
        if state == 'ok':
            if json_status == 1:
                score += 60
            elif json_status == 2:
                score += 10
            else:
                score += 30
    if special:
        score += 5
    if runtime_classification in ('context_required', 'dialog_only'):
        score += 5
    return score


def risk_reasons(local_api, category, special=False, runtime_classification=''):
    reasons = []
    if category != 'real_success':
        reasons.append(CATEGORY_LABELS.get(category, category))
    state = (local_api or {}).get('state')
    json_status = (local_api or {}).get('json_status')
    if state == 'ok':
        reasons.append('本地 HTTP 200')
        if json_status == 1:
            reasons.append('本地 JSON Status=1，可能冒充真实成功')
        elif json_status == 2:
            reasons.append('本地 JSON Status=2')
    else:
        reasons.append('本地接口状态=%s' % state)
    if special:
        reasons.append('工单特别关注接口')
    if runtime_classification == 'context_required':
        reasons.append('上下文路由，裸调错误不能当成功 schema')
    if runtime_classification == 'dialog_only':
        reasons.append('dialog-only 路由，需真实上下文')
    return reasons


def analyze_row(row, evidence_by_path, body_cache, runtime_sets):
    api_path = normalize_path(row.get('api'))
    gid = str(row.get('game_id') or '')
    candidates = evidence_by_path.get(api_path, [])
    matched = [e for e in candidates if host_matches(row.get('end'), e.get('host'), gid)]

    analyzed = []
    for meta in matched:
        body, body_path = load_body(meta, body_cache)
        detail = classify_response(meta, body)
        # 只有非空 body 才参与 schema 分类；重定向/空 body 只保留为噪声元数据。
        participates = body is not None and len(body) > 0
        analyzed.append({
            'capture_dir': meta['capture_dir'],
            'line': meta['line'],
            'url': meta['url'],
            'host': meta['host'],
            'status': meta['status'],
            'bytes': meta.get('bytes'),
            'sha256': meta.get('sha256'),
            'content_type': meta.get('content_type'),
            'body_path': body_path or '',
            'participates': participates,
            'evidence_type': detail['type'] if participates else 'unreadable',
            'json_status': detail.get('json_status'),
            'message': detail.get('message') or '',
            'data_shape': detail.get('data_shape') or '',
        })

    readable = [h for h in analyzed if h['participates']]
    type_counts = counter_sorted(h['evidence_type'] for h in readable)
    category = classify_row(type_counts)
    business_messages = Counter(h['message'] for h in readable if h['evidence_type'] == 'business_error' and h.get('message'))
    auth_messages = Counter(h['message'] for h in readable if h['evidence_type'] == 'auth_noise' and h.get('message'))
    success_shapes = Counter(h['data_shape'] for h in readable if h['evidence_type'] == 'success_schema' and h.get('data_shape'))

    key = row.get('key') or ''
    end = row.get('end') or ''
    runtime_classification = ''
    if key in (runtime_sets.get('CONTEXT_REQUIRED', {}).get(end) or set()):
        runtime_classification = 'context_required'
    elif key in (runtime_sets.get('DIALOG_ONLY', {}).get(end) or set()):
        runtime_classification = 'dialog_only'

    special = api_path in SPECIAL_APIS.values()
    local_api = row.get('local_api') or {}
    score = risk_score(local_api, category, special, runtime_classification)
    reasons = risk_reasons(local_api, category, special, runtime_classification)

    return {
        'id': row.get('id'),
        'end': end,
        'game_id': row.get('game_id'),
        'key': key,
        'label': row.get('label'),
        'category': row.get('category'),
        'template': row.get('template'),
        'api': row.get('api'),
        'api_path': api_path,
        'param': row.get('param'),
        'local_api': local_api,
        'inventory_real_api_hit_count': len(row.get('real_api_evidence') or []),
        'runtime_classification': runtime_classification,
        'special_api': special,
        'schema_evidence_classification': category,
        'schema_evidence_label': CATEGORY_LABELS[category],
        'classification_reason': classification_reason(category, type_counts),
        'local_ok_without_real_success': local_api.get('state') == 'ok' and category != 'real_success',
        'local_success_without_real_success': local_api.get('state') == 'ok' and local_api.get('json_status') == 1 and category != 'real_success',
        'risk_score': score,
        'risk_reasons': reasons,
        'evidence': {
            'hit_count': len(analyzed),
            'readable_body_count': len(readable),
            'type_counts': type_counts,
            'business_error_messages': dict(sorted(business_messages.items())),
            'auth_messages': dict(sorted(auth_messages.items())),
            'success_data_shapes': dict(sorted(success_shapes.items())),
            'samples': choose_samples(analyzed),
        },
        '_matched_keys': sorted(set((h['capture_dir'], h['line']) for h in analyzed)),
    }


def count_dict(counter):
    return {name: int(counter.get(name, 0)) for name in CATEGORY_ORDER}


def compact_row(row):
    return {
        'id': row['id'],
        'end': row['end'],
        'game_id': row.get('game_id'),
        'key': row['key'],
        'label': row.get('label'),
        'api_path': row['api_path'],
        'schema_evidence_classification': row['schema_evidence_classification'],
        'schema_evidence_label': row['schema_evidence_label'],
        'local_state': (row.get('local_api') or {}).get('state'),
        'local_json_status': (row.get('local_api') or {}).get('json_status'),
        'runtime_classification': row.get('runtime_classification') or '',
        'risk_score': row['risk_score'],
        'evidence_hit_count': row['evidence']['hit_count'],
        'evidence_types': sorted((row['evidence'].get('type_counts') or {}).keys()),
        'business_error_messages': row['evidence'].get('business_error_messages') or {},
        'auth_messages': row['evidence'].get('auth_messages') or {},
    }


def build_interface_groups(rows):
    grouped = {}
    for row in rows:
        game_key = row.get('game_id') or 'shell'
        key = (row['end'], game_key, row['api_path'])
        if key not in grouped:
            grouped[key] = {
                'end': row['end'],
                'game_id': row.get('game_id'),
                'api_path': row['api_path'],
                'row_ids': [],
                'route_keys': set(),
                'labels': set(),
                'rows': [],
            }
        g = grouped[key]
        g['row_ids'].append(row['id'])
        g['route_keys'].add(row['key'])
        g['labels'].add(row.get('label') or row['key'])
        g['rows'].append(row)

    out = []
    for (end, game_key, api_path), g in grouped.items():
        rep = max(g['rows'], key=lambda r: (r['risk_score'], r['id']))
        categories = sorted(set(r['schema_evidence_classification'] for r in g['rows']))
        evidence_types = sorted(set(t for r in g['rows'] for t in (r['evidence'].get('type_counts') or {}).keys()))
        reasons = []
        for row in sorted(g['rows'], key=lambda r: (-r['risk_score'], r['id'])):
            for reason in row['risk_reasons']:
                if reason not in reasons:
                    reasons.append(reason)
        out.append({
            'end': end,
            'game_id': None if game_key == 'shell' else game_key,
            'api_path': api_path,
            'row_count': len(g['rows']),
            'row_ids': sorted(g['row_ids']),
            'route_keys': sorted(g['route_keys']),
            'labels': sorted(g['labels']),
            'schema_evidence_classification': rep['schema_evidence_classification'],
            'schema_evidence_label': rep['schema_evidence_label'],
            'all_row_classifications': categories,
            'local_state_counts': dict(sorted(Counter((r.get('local_api') or {}).get('state') for r in g['rows']).items(), key=lambda x: str(x[0]))),
            'local_json_status_counts': dict(sorted(Counter((r.get('local_api') or {}).get('json_status') for r in g['rows']).items(), key=lambda x: str(x[0]))),
            'risk_score': max(r['risk_score'] for r in g['rows']),
            'risk_reasons': reasons,
            'evidence_hit_count': rep['evidence']['hit_count'],
            'evidence_types': evidence_types,
            'business_error_messages': rep['evidence'].get('business_error_messages') or {},
            'auth_messages': rep['evidence'].get('auth_messages') or {},
        })
    out.sort(key=lambda g: (-g['risk_score'], g['end'], str(g.get('game_id') or ''), g['api_path']))
    return out


def nonzero_category_counts(counter):
    return {cat: int(counter.get(cat, 0)) for cat in CATEGORY_ORDER if counter.get(cat, 0)}


def build_top_interface_groups(rows):
    """按“端+API path”跨游戏聚合，避免 Top50 被同一接口的游戏副本挤满。"""
    grouped = {}
    for row in rows:
        key = (row['end'], row['api_path'])
        if key not in grouped:
            grouped[key] = {
                'end': row['end'],
                'api_path': row['api_path'],
                'rows': [],
                'row_ids': [],
                'route_keys': set(),
                'labels': set(),
            }
        g = grouped[key]
        g['rows'].append(row)
        g['row_ids'].append(row['id'])
        g['route_keys'].add(row['key'])
        g['labels'].add(row.get('label') or row['key'])

    out = []
    for (end, api_path), g in grouped.items():
        rows_in_group = g['rows']
        classifications = Counter(r['schema_evidence_classification'] for r in rows_in_group)
        business_messages = Counter()
        auth_messages = Counter()
        for r in rows_in_group:
            business_messages.update(r['evidence'].get('business_error_messages') or {})
            auth_messages.update(r['evidence'].get('auth_messages') or {})
        by_game = defaultdict(list)
        for r in rows_in_group:
            by_game[r.get('game_id') or 'shell'].append(r)
        game_coverage = []
        for game in sorted(by_game, key=lambda x: (x == 'shell', x)):
            game_rows = by_game[game]
            game_counts = Counter(r['schema_evidence_classification'] for r in game_rows)
            game_coverage.append({
                'game_id': game,
                'row_count': len(game_rows),
                'classification_counts': nonzero_category_counts(game_counts),
                'local_ok_without_real_success_count': sum(1 for r in game_rows if r['local_ok_without_real_success']),
                'local_success_without_real_success_count': sum(1 for r in game_rows if r['local_success_without_real_success']),
            })
        reasons = []
        for row in sorted(rows_in_group, key=lambda r: (-r['risk_score'], r['id'])):
            for reason in row['risk_reasons']:
                if reason not in reasons:
                    reasons.append(reason)
        local_ok_gap_count = sum(1 for r in rows_in_group if r['local_ok_without_real_success'])
        local_success_gap_count = sum(1 for r in rows_in_group if r['local_success_without_real_success'])
        out.append({
            'end': end,
            'api_path': api_path,
            'row_count': len(rows_in_group),
            'row_ids': sorted(g['row_ids']),
            'route_keys': sorted(g['route_keys']),
            'labels': sorted(g['labels']),
            'game_count': len(by_game),
            'game_ids': sorted(by_game, key=lambda x: (x == 'shell', x)),
            'game_coverage': game_coverage,
            'classification_counts': nonzero_category_counts(classifications),
            'all_row_classifications': sorted(classifications),
            'has_schema_gap': any(cat != 'real_success' for cat in classifications),
            'local_ok_without_real_success_count': local_ok_gap_count,
            'local_success_without_real_success_count': local_success_gap_count,
            'risk_score': max(r['risk_score'] for r in rows_in_group),
            'risk_reasons': reasons,
            'evidence_types': sorted(set(t for r in rows_in_group for t in (r['evidence'].get('type_counts') or {}).keys())),
            'business_error_messages': dict(sorted(business_messages.items())),
            'auth_messages': dict(sorted(auth_messages.items())),
        })
    out.sort(key=lambda g: (
        -g['risk_score'],
        -g['local_success_without_real_success_count'],
        -g['row_count'],
        g['end'],
        g['api_path'],
    ))
    return out


def md_escape(value):
    text = '' if value is None else str(value)
    return text.replace('|', '\\|').replace('\n', ' ')


def join_limited(items, limit=5):
    vals = [str(x) for x in items]
    if len(vals) <= limit:
        return ', '.join(vals)
    return ', '.join(vals[:limit]) + '，…+%d' % (len(vals) - limit)


def percent(part, total):
    if not total:
        return '0.0%'
    return '%.1f%%' % (100.0 * part / total)


def render_compact_rows_table(rows):
    lines = ['| 行 ID | 路由 | 接口 | 分类 | 本地 state/Status | 证据类型 | 风险 |',
             '|---|---|---|---|---|---|---|']
    for row in rows:
        local = row.get('local_api') or {}
        lines.append('| `%s` | `%s` | `%s` | %s | %s/%s | %s | %s |' % (
            md_escape(row['id']), md_escape(row['key']), md_escape(row['api_path']),
            md_escape(row['schema_evidence_label']), md_escape(local.get('state')), md_escape(local.get('json_status')),
            md_escape(','.join(sorted((row['evidence'].get('type_counts') or {}).keys())) or '-'),
            row['risk_score']))
    return lines


def render_special_api_table(rows):
    lines = ['| 行 ID | 游戏 | 本地 state/Status | 真实分类 | 命中/可读 | 错误/噪音摘要 |',
             '|---|---|---|---|---|---|']
    for row in rows:
        local = row.get('local_api') or {}
        messages = list((row['evidence'].get('business_error_messages') or {}).keys())
        messages += list((row['evidence'].get('auth_messages') or {}).keys())
        lines.append('| `%s` | %s | %s/%s | %s | %d/%d | %s |' % (
            md_escape(row['id']), md_escape(row.get('game_id') or 'shell'),
            md_escape(local.get('state')), md_escape(local.get('json_status')),
            md_escape(row['schema_evidence_label']),
            row['evidence']['hit_count'], row['evidence']['readable_body_count'],
            md_escape(join_limited(messages, 3) or '-')))
    return lines


def render_markdown(report):
    lines = []
    summary = report['summary']
    lines += [
        '# 真实成功 Schema 证据缺口盘点',
        '',
        '> 生成脚本：`tools/scan_schema_evidence_gaps.py`。只读取本地 `alignment-inventory.json` 与 `capture-evidence`，不登录真实站、不访问外网、不探测/重启本地服务。',
        '',
        '## 口径说明',
        '',
        '- API 匹配：去掉 query、ASP.NET cookieless session `/(S(...))` 与尾部 `/` 后按 path 精确匹配。',
        '- 端别归因：会员只接受 `f` 系域名，代理只接受 `b` 系域名；有 `game_id` 的行还要求域名以该游戏 ID 开头，避免跨端/跨游戏污染。`hhg5589.net` 入口域端别 ambiguous，不用于业务 API 归因。',
        '- `real_success` 只承认 `Status=1` 且 `Data` 为非空 dict/list 的响应；标量成功不能证明业务 schema。',
        '- `Status=3`，或响应/Data 含“重新登录、信息过期、账号退出、账号锁定、IP 锁定”等文本，一律归为登录失效/锁定噪音，**不计为真实业务错误**。',
        '- 重定向、无 body、空 body 不作为 schema 证据；404 只有状态/字节数符合 404/934 才进入 `real_http404_only`。',
        '- 风险分是排序启发值，不是通过率：优先突出“本地 HTTP 200/JSON Status=1，但真实端只有错误、噪音、空成功、404 或无证据”的接口；真实业务错误/404 与本地错误/404 已同向时降权。',
        '',
        '## 总数',
        '',
        '| 指标 | 数量 |',
        '|---|---:|',
        '| inventory 页面行总数 | %d |' % summary['inventory_rows_total'],
        '| 有 API、纳入扫描的行 | %d |' % summary['api_rows_total'],
        '| 无 API、未纳入扫描的行 | %d |' % summary['rows_without_api_ignored'],
        '| 唯一接口组（端+游戏+API path） | %d |' % summary['interface_groups_total'],
        '| 跨游戏唯一 API（端+API path） | %d |' % summary['cross_game_api_total'],
        '| capture-evidence 响应记录 | %d |' % summary['evidence']['response_records'],
        '| 覆盖 capture 目录数 | %d |' % summary['evidence']['dirs'],
        '| 行级匹配到的响应记录（可重复） | %d |' % summary['evidence']['matched_hits_total'],
        '| 行级匹配到的唯一响应记录 | %d |' % summary['evidence']['unique_matched_response_records'],
        '| 本地 `local_api.state=ok` 但无真实成功证据的行 | %d |' % summary['local_ok_without_real_success_count'],
        '| 本地 JSON `Status=1` 但无真实成功证据的行 | %d |' % summary['local_success_without_real_success_count'],
        '',
        '## 按分类计数（行级）',
        '',
        '| 分类 | 含义 | 行数 | 占比 |',
        '|---|---|---:|---:|',
    ]
    total = summary['api_rows_total']
    for cat in CATEGORY_ORDER:
        count = summary['classification_counts'].get(cat, 0)
        lines.append('| `%s` | %s | %d | %s |' % (cat, CATEGORY_LABELS[cat], count, percent(count, total)))

    lines += [
        '',
        '## 按会员/代理分组',
        '',
        '| 端 | 行数 | 真实成功 | 仅空成功 | 仅业务错误 | 仅登录/锁定噪音 | 仅404 | 无证据 | 混合 | 本地ok无成功证据 |',
        '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|',
    ]
    for end in ('member', 'agent'):
        counts = summary['classification_counts_by_end'].get(end, {})
        lines.append('| %s | %d | %d | %d | %d | %d | %d | %d | %d | %d |' % (
            end,
            summary['api_rows_by_end'].get(end, 0),
            counts.get('real_success', 0), counts.get('real_success_empty_only', 0),
            counts.get('real_business_error_only', 0), counts.get('real_auth_noise_only', 0),
            counts.get('real_http404_only', 0), counts.get('no_real_api_evidence', 0),
            counts.get('mixed_evidence', 0), summary['local_ok_without_real_success_by_end'].get(end, 0)))

    lines += [
        '',
        '## 按游戏分组',
        '',
        '| 端 | 游戏 | 行数 | 真实成功 | 仅空成功 | 仅业务错误 | 仅登录/锁定噪音 | 仅404 | 无证据 | 混合 |',
        '|---|---|---:|---:|---:|---:|---:|---:|---:|---:|',
    ]
    for item in summary['classification_counts_by_game']:
        counts = item['counts']
        lines.append('| %s | %s | %d | %d | %d | %d | %d | %d | %d | %d |' % (
            item['end'], item['game_id'] or 'shell', item['total'],
            counts.get('real_success', 0), counts.get('real_success_empty_only', 0),
            counts.get('real_business_error_only', 0), counts.get('real_auth_noise_only', 0),
            counts.get('real_http404_only', 0), counts.get('no_real_api_evidence', 0),
            counts.get('mixed_evidence', 0)))

    lines += [
        '',
        '## Top 50 高风险接口',
        '',
        '> 按“端 + API path”跨游戏去重，避免同一接口的 9 个游戏副本挤占榜单；游戏级明细见“按游戏分组”和 JSON `interface_groups`。排序先看单点最高风险，再看本地伪成功行数与覆盖行数。',
        '',
        '| # | 风险 | 端 | API | 路由 | 覆盖 | 真实分类分布 | 本地Status=1缺口 | 证据类型 | 主要原因 |',
        '|---:|---:|---|---|---|---|---|---:|---|---|',
    ]
    short_labels = {
        'real_success': '成功', 'real_success_empty_only': '空成功',
        'real_business_error_only': '业务错误', 'real_auth_noise_only': '登录噪音',
        'real_http404_only': '404', 'no_real_api_evidence': '无证据', 'mixed_evidence': '混合',
    }
    for idx, group in enumerate(report['top50_high_risk_interfaces'], 1):
        games = group['game_ids']
        if games == ['shell']:
            coverage = 'shell'
        elif len(games) == 9:
            coverage = '9游戏'
        else:
            coverage = join_limited(games, 5) + '(%d游戏)' % len(games)
        distribution = ','.join('%s×%d' % (short_labels.get(cat, cat), count) for cat, count in group['classification_counts'].items())
        coverage = '%d行/%s' % (group['row_count'], coverage)
        lines.append('| %d | %d | %s | `%s` | %s | %s | %s | %d | %s | %s |' % (
            idx, group['risk_score'], group['end'], md_escape(group['api_path']),
            md_escape(join_limited(group['route_keys'], 4)), md_escape(coverage), md_escape(distribution),
            group['local_success_without_real_success_count'], md_escape(','.join(group['evidence_types']) or '-'),
            md_escape(join_limited(group['risk_reasons'], 4))))

    special = report['special_lists']
    lines += ['', '## 特别单列：重点接口', '', '### `/Member/GetMemberQuickLimitWater`', '']
    lines += render_special_api_table(report['special_row_objects']['member_quick_limit_water'])
    lines += ['', '### `/Monitor/GetBetList`', '']
    lines += render_special_api_table(report['special_row_objects']['monitor_get_bet_list'])

    lines += [
        '',
        '## 特别单列：context_required / dialog_only 路由',
        '',
        '| 端 | 路由 | 类型 | 行数 | 接口 | 分类计数 | 本地ok无真实成功 |',
        '|---|---|---|---:|---|---|---:|',
    ]
    runtime_rows = report['special_row_objects']['context_required'] + report['special_row_objects']['dialog_only']
    route_groups = defaultdict(list)
    for row in runtime_rows:
        route_groups[(row['end'], row['key'], row['runtime_classification'])].append(row)
    for (end, key, typ) in sorted(route_groups):
        rows = route_groups[(end, key, typ)]
        cats = Counter(r['schema_evidence_classification'] for r in rows)
        cat_text = ','.join('%s:%d' % (c, cats[c]) for c in sorted(cats))
        lines.append('| %s | `%s` | %s | %d | `%s` | %s | %d |' % (
            end, md_escape(key), typ, len(rows), md_escape(rows[0]['api_path']), md_escape(cat_text),
            sum(1 for r in rows if r['local_ok_without_real_success'])))
    lines += [
        '',
        '<details><summary>展开全部 context/dialog 行级明细（%d 行）</summary>' % len(runtime_rows),
        '',
    ]
    lines += render_compact_rows_table(runtime_rows)
    lines += ['', '</details>']

    local_gap_rows = report['special_row_objects']['local_ok_without_real_success']
    lines += [
        '',
        '## 特别单列：本地 `local_api.state=ok` 但无真实成功证据',
        '',
        '共 **%d** 行；其中本地 JSON `Status=1` 的有 **%d** 行。先按端/游戏汇总，完整行级明细在折叠区内。' % (
            len(local_gap_rows), sum(1 for r in local_gap_rows if r['local_success_without_real_success'])),
        '',
        '| 端 | 游戏 | 行数 | 本地Status=1 | 仅业务错误 | 仅登录/锁定噪音 | 仅404 | 无证据 | 混合/其他 |',
        '|---|---|---:|---:|---:|---:|---:|---:|---:|',
    ]
    by_game = defaultdict(list)
    for row in local_gap_rows:
        by_game[(row['end'], row.get('game_id') or 'shell')].append(row)
    for (end, game) in sorted(by_game):
        rows = by_game[(end, game)]
        cats = Counter(r['schema_evidence_classification'] for r in rows)
        other = sum(v for k, v in cats.items() if k in ('real_success_empty_only', 'mixed_evidence'))
        lines.append('| %s | %s | %d | %d | %d | %d | %d | %d | %d |' % (
            end, game, len(rows), sum(1 for r in rows if r['local_success_without_real_success']),
            cats.get('real_business_error_only', 0), cats.get('real_auth_noise_only', 0),
            cats.get('real_http404_only', 0), cats.get('no_real_api_evidence', 0), other))
    lines += [
        '',
        '<details><summary>展开全部本地 ok 但无真实成功证据行（%d 行）</summary>' % len(local_gap_rows),
        '',
    ]
    lines += render_compact_rows_table(local_gap_rows)
    lines += ['', '</details>']

    lines += [
        '',
        '## 结果文件',
        '',
        '- 机器可读明细：`docs/daxin-map/schema-evidence-gaps.json`',
        '- 本报告：`docs/daxin-map/schema-evidence-gaps.md`',
        '',
    ]
    return '\n'.join(lines)


def main():
    started = time.time()
    inventory = json.loads(INVENTORY.read_text(encoding='utf-8'))
    all_inventory_rows = inventory.get('pages') or []
    input_rows = [r for r in all_inventory_rows if r.get('end') in ('member', 'agent') and r.get('api')]
    evidence_by_path, evidence_stats = read_evidence_index()
    runtime_sets = load_literal_assignments(RUNTIME_AUDIT, {'CONTEXT_REQUIRED', 'DIALOG_ONLY'})

    body_cache = {}
    rows = [analyze_row(row, evidence_by_path, body_cache, runtime_sets) for row in input_rows]
    rows.sort(key=lambda r: r['id'] or '')

    unique_matched = set()
    matched_hits_total = 0
    for row in rows:
        matched_hits_total += row['evidence']['hit_count']
        unique_matched.update(row.pop('_matched_keys'))

    classification_counts = Counter(r['schema_evidence_classification'] for r in rows)
    by_end = defaultdict(Counter)
    by_game = defaultdict(Counter)
    rows_by_end = Counter()
    local_gap_by_end = Counter()
    for row in rows:
        end = row['end']
        game = row.get('game_id') or 'shell'
        by_end[end][row['schema_evidence_classification']] += 1
        by_game[(end, game)][row['schema_evidence_classification']] += 1
        rows_by_end[end] += 1
        if row['local_ok_without_real_success']:
            local_gap_by_end[end] += 1

    groups = build_interface_groups(rows)
    cross_game_groups = build_top_interface_groups(rows)
    top50 = [g for g in cross_game_groups if g['has_schema_gap']][:50]

    special_objects = {
        'member_quick_limit_water': [r for r in rows if r['api_path'] == SPECIAL_APIS['member_quick_limit_water']],
        'monitor_get_bet_list': [r for r in rows if r['api_path'] == SPECIAL_APIS['monitor_get_bet_list']],
        'context_required': [r for r in rows if r['runtime_classification'] == 'context_required'],
        'dialog_only': [r for r in rows if r['runtime_classification'] == 'dialog_only'],
        'local_ok_without_real_success': [r for r in rows if r['local_ok_without_real_success']],
    }

    game_counts = []
    for (end, game), counter in sorted(by_game.items(), key=lambda x: (x[0][0], x[0][1] != 'shell', x[0][1])):
        game_counts.append({
            'end': end,
            'game_id': game,
            'total': sum(counter.values()),
            'counts': count_dict(counter),
        })

    report = {
        'generated_by': 'tools/scan_schema_evidence_gaps.py',
        'sources': {
            'inventory': 'docs/daxin-map/alignment-inventory.json',
            'evidence_glob': 'capture-evidence/*/index.jsonl',
            'runtime_classifier': 'tools/verify_game_pages_runtime.py',
        },
        'rules': {
            'path_matching': '去 query、cookieless session、尾部 slash 后精确匹配',
            'host_matching': 'member=f 系域，agent=b 系域；游戏行另要求域名以 game_id 开头',
            'real_success': 'Status=1 且 Data 为非空 dict/list',
            'auth_noise': 'Status=3 或登录失效/账号锁定/IP 锁定文本，不算业务错误',
            'unreadable': '重定向、无 body、空 body 不作为 schema 证据',
        },
        'summary': {
            'inventory_rows_total': len(all_inventory_rows),
            'api_rows_total': len(rows),
            'rows_without_api_ignored': len(all_inventory_rows) - len(rows),
            'interface_groups_total': len(groups),
            'cross_game_api_total': len(cross_game_groups),
            'api_rows_by_end': dict(sorted(rows_by_end.items())),
            'classification_counts': count_dict(classification_counts),
            'classification_counts_by_end': {end: count_dict(by_end[end]) for end in sorted(by_end)},
            'classification_counts_by_game': game_counts,
            'local_ok_without_real_success_count': sum(1 for r in rows if r['local_ok_without_real_success']),
            'local_success_without_real_success_count': sum(1 for r in rows if r['local_success_without_real_success']),
            'local_ok_without_real_success_by_end': dict(sorted(local_gap_by_end.items())),
            'evidence': dict(evidence_stats, **{
                'matched_hits_total': matched_hits_total,
                'unique_matched_response_records': len(unique_matched),
            }),
        },
        'rows': rows,
        'interface_groups': groups,
        'cross_game_interface_groups': cross_game_groups,
        'top50_high_risk_interfaces': top50,
        'special_lists': {name: [compact_row(r) for r in values] for name, values in special_objects.items()},
        'special_row_objects': special_objects,
    }

    # JSON 中保留完整 special_row_objects 会重复膨胀；机器明细已有 rows，特列保留 compact 索引即可。
    json_report = dict(report)
    json_report.pop('special_row_objects', None)
    OUT_JSON.write_text(json.dumps(json_report, ensure_ascii=False, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    OUT_MD.write_text(render_markdown(report), encoding='utf-8')

    elapsed = time.time() - started
    print(json.dumps({
        'json': str(OUT_JSON),
        'md': str(OUT_MD),
        'api_rows': len(rows),
        'classification_counts': count_dict(classification_counts),
        'top50': len(top50),
        'elapsed_seconds': round(elapsed, 3),
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    sys.exit(main())
