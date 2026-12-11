#!/usr/bin/env python3
# 全量证据索引：扫所有 capture-evidence/*/index.jsonl，按 URL 提取接口端点 → 证据位置映射
# 产出 docs/daxin-map/api-evidence-index.json + api-evidence-index.md，不写原站 URL/查询串/会话
import json, re
from pathlib import Path
from urllib.parse import urlparse
from collections import defaultdict, Counter

ROOT = Path(__file__).resolve().parents[1]
contract = json.load(open(ROOT / 'docs/daxin-map/api-contract.json', encoding='utf-8'))
api_doc = json.load(open(ROOT / 'docs/data/api-endpoints.json', encoding='utf-8'))
contract_eps = set(e['endpoint'] for e in contract['endpoints'])
contract_meta = {e['endpoint']: e for e in contract['endpoints']}
api_eps = set(e['endpoint'] for e in api_doc['endpoints'])
api_meta = {e['endpoint']: e for e in api_doc['endpoints']}
endpoint_by_lower = {ep.lower(): ep for ep in sorted(contract_eps | api_eps)}
controllers = sorted({ep.split('/')[1] for ep in contract_eps | api_eps if len(ep.split('/')) > 2})
controller_canon = {c.lower(): c for c in controllers}
controller_canon.setdefault('h5', 'H5')


def strip_cookieless(path):
    while True:
        new = re.sub(r'^/\(S\([^)]+\)\)', '', path, flags=re.I)
        if new == path:
            return path or '/'
        path = new or '/'


def endpoint_from_url(url):
    path = re.sub(r'^/+', '/', urlparse(url).path)
    path = strip_cookieless(path)
    parts = [p for p in path.split('/') if p]
    if len(parts) < 2:
        return None
    controller = controller_canon.get(parts[0].lower())
    if not controller:
        return None
    action = parts[1]
    if not action or '.' in action:
        return None
    if controller == 'H5' and len(parts) >= 3:
        candidate = '/H5/' + parts[1] + '/' + parts[2]
    else:
        candidate = '/' + controller + '/' + action
    return endpoint_by_lower.get(candidate.lower(), candidate)


def ts_value(row):
    try:
        return float(row.get('ts') or 0)
    except Exception:
        return 0.0


def is_body_200(row):
    return row.get('sample_kind') == 'response' and str(row.get('status')) == '200' and bool(row.get('body_file'))


def local_body_file(evidence_dir, value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_./-]+', value):
        return ''
    path = Path(value)
    if path.is_absolute() or '..' in path.parts:
        return ''
    try:
        target = (evidence_dir / path).resolve()
        if target.is_relative_to(evidence_dir.resolve()) and target.is_file():
            return path.as_posix()
    except (OSError, RuntimeError):
        pass
    return ''


def sample_rank(row):
    if is_body_200(row) and row.get('method') != '?':
        return 0
    if is_body_200(row):
        return 1
    if row.get('sample_kind') == 'response' and row.get('body_file'):
        return 2
    if row.get('sample_kind') == 'write_tap':
        return 3
    return 4


def unique_dirs(samples, limit=2):
    out = []
    for sample in samples:
        edir = sample.get('evidence_dir')
        if edir and edir not in out:
            out.append(edir)
        if len(out) >= limit:
            break
    return ', '.join(out)


rows_by_ep = defaultdict(list)
response_rows = 0
write_tap_rows = 0
matched_resp = 0
matched_write_taps = 0
index_files = 0
invalid_body_refs = 0
for jl in sorted(ROOT.glob('capture-evidence/*/index.jsonl')):
    index_files += 1
    edir = jl.parent.name
    for line in jl.read_text(encoding='utf-8', errors='ignore').splitlines():
        try:
            d = json.loads(line)
        except Exception:
            continue
        kind = d.get('kind')
        if kind not in ('response', 'write_tap'):
            continue
        ep = endpoint_from_url(d.get('url', ''))
        if kind == 'response':
            response_rows += 1
        else:
            write_tap_rows += 1
        if not ep:
            continue
        if kind == 'response':
            matched_resp += 1
            body_file = local_body_file(jl.parent, d.get('body_file'))
            if d.get('body_file') and not body_file:
                invalid_body_refs += 1
            row = {
                'sample_kind': 'response',
                'evidence_dir': edir,
                'method': d.get('method') or '?',
                'status': d.get('status', '?'),
                'ts': d.get('ts', ''),
                'body_file': body_file,
                'content_type': d.get('content_type', ''),
                'resource_type': d.get('resource_type', ''),
                'phase': d.get('phase', ''),
            }
        else:
            matched_write_taps += 1
            row = {
                'sample_kind': 'write_tap',
                'evidence_dir': edir,
                'method': d.get('method') or '?',
                'status': d.get('status', '?'),
                'ts': d.get('ts', ''),
                'post_bytes': d.get('post_bytes', ''),
                'response_bytes': d.get('response_bytes', ''),
            }
        rows_by_ep[ep].append(row)

idx = {}
for ep, rows in sorted(rows_by_ep.items()):
    methods = sorted({str(r['method']) for r in rows})
    statuses = sorted({str(r['status']) for r in rows})
    content_types = Counter(r.get('content_type') or '?' for r in rows if r.get('sample_kind') == 'response')
    evidence_dirs = sorted({r['evidence_dir'] for r in rows})
    ordered = sorted(rows, key=lambda r: (sample_rank(r), -ts_value(r)))
    seen = set()
    samples = []
    for r in ordered:
        key = (r['sample_kind'], r['evidence_dir'], str(r['method']), str(r['status']), r.get('body_file', ''))
        if key in seen:
            continue
        seen.add(key)
        sample = {}
        for key in ('sample_kind', 'evidence_dir', 'method', 'status', 'ts', 'body_file', 'content_type', 'resource_type', 'phase', 'post_bytes', 'response_bytes'):
            if r.get(key) not in (None, ''):
                sample[key] = r[key]
        samples.append(sample)
        if len(samples) >= 8:
            break
    response_count = sum(1 for r in rows if r.get('sample_kind') == 'response')
    write_tap_count = sum(1 for r in rows if r.get('sample_kind') == 'write_tap')
    body_200_count = sum(1 for r in rows if is_body_200(r))
    idx[ep] = {
        'count': len(rows),
        'response_count': response_count,
        'write_tap_count': write_tap_count,
        'body_200_count': body_200_count,
        'has_body_200_candidate': body_200_count > 0,
        'methods': methods,
        'statuses': statuses,
        'content_types': [x for x, _ in content_types.most_common(4)],
        'in_contract': ep in contract_eps,
        'in_api_list': ep in api_eps,
        'declared_ends': sorted((contract_meta.get(ep) or api_meta.get(ep) or {}).get('ends') or []),
        'evidence_dir_count': len(evidence_dirs),
        'evidence_dirs': evidence_dirs,
        'samples': samples,
    }

have = set(idx)
api_have = api_eps & have
contract_have = contract_eps & have
api_candidates = {ep for ep in api_have if idx[ep]['has_body_200_candidate']}
contract_candidates = {ep for ep in contract_have if idx[ep]['has_body_200_candidate']}
unknown = sorted(have - api_eps)
scope_groups = defaultdict(set)
for ep, meta in api_meta.items():
    scope_groups[tuple(sorted((contract_meta.get(ep) or meta).get('ends') or []))].add(ep)
declared_scope_inventory = [
    {
        'declared_ends': list(ends),
        'listed_paths': len(paths),
        'paths_with_any_observation': len(paths & api_have),
        'paths_with_body_200_candidate': len(paths & api_candidates),
        'paths_with_no_observation': len(paths - api_have),
    }
    for ends, paths in sorted(scope_groups.items())
]
res = {
    'total_endpoints': len(idx),
    'total_responses': matched_resp,
    'total_write_taps': matched_write_taps,
    'total_response_rows_scanned': response_rows,
    'total_write_tap_rows_scanned': write_tap_rows,
    'index_files': index_files,
    'invalid_body_refs': invalid_body_refs,
    'api_list_total': len(api_eps),
    'api_list_with_evidence': len(api_have),
    'api_list_with_body_200_candidate': len(api_candidates),
    'contract_total': len(contract_eps),
    'contract_with_evidence': len(contract_have),
    'contract_with_body_200_candidate': len(contract_candidates),
    'declared_scope_inventory': declared_scope_inventory,
    'endpoints': idx,
}
(ROOT / 'docs/daxin-map/api-evidence-index.json').write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding='utf-8')

prefixes = sorted({ep.split('/')[1] for ep in api_eps if len(ep.split('/')) > 2} | {'H5'})
prefix_rows = []
for pref in prefixes:
    listed = sorted(ep for ep in api_eps if ep.startswith('/' + pref + '/'))
    listed_have = [ep for ep in listed if ep in have]
    listed_candidates = [ep for ep in listed if ep in api_candidates]
    writes = [ep for ep in listed if api_meta.get(ep, {}).get('write')]
    writes_candidates = [ep for ep in writes if ep in api_candidates]
    observed = sorted(ep for ep in have if ep.startswith('/' + pref + '/'))
    hits = sum(idx[ep]['count'] for ep in observed)
    extra = [ep for ep in observed if ep not in api_eps]
    prefix_rows.append((pref, len(listed), len(listed_have), len(listed_candidates), len(writes_candidates), len(writes), hits, len(extra)))

md = [
    '# 接口证据索引（自动生成）', '',
    '> 生成：`tools/build_api_evidence_index.py`；输入是本地受控目录 `capture-evidence/*/index.jsonl`。',
    '> 本文件不写原站 URL、查询串、cookieless session 或凭据；`body_file` 只是本地证据文件相对路径。用法则：`capture-evidence/<evidence_dir>/<body_file>`。',
    '> `200正文` 仅表示 HTTP 200 且正文引用指向本目录内实际存在的文件，是后续审查的候选；未验证业务成功、脱敏或可重放。`write_tap` 只证明写请求发生过。', '',
    '## 总览', '',
    f'- 扫描 `index.jsonl`：{index_files} 个；响应行：{response_rows}；写操作观测行：{write_tap_rows}。',
    f'- 识别为接口/页面端点：响应 {matched_resp}，写操作观测 {matched_write_taps}。',
    f'- 接口总表 {len(api_eps)} 个：有任何证据 {len(api_have)} 个；有 200 正文候选 {len(api_candidates)} 个；完全无证据 {len(api_eps - api_have)} 个。',
    f'- 契约底账 {len(contract_eps)} 个：有任何证据 {len(contract_have)} 个；有 200 正文候选 {len(contract_candidates)} 个；完全无证据 {len(contract_eps - contract_have)} 个。',
    f'- 缺失或越界的正文引用：{invalid_body_refs} 条（仅保留响应观测，不输出正文路径）。',
    f'- 证据中出现但接口总表未收：{len(unknown)} 个（可能是契约缺口、大小写变体或外壳路由，不代表可写成功契约）。', '',
    '## 按清单声明的适用端盘点', '',
    '每条路径只计入一个声明组合。观测和候选按路径汇总，不能归给组合里的任一端；共用路径仍需按端、角色和状态补证。未声明不表示不适用。', '',
    '| 声明适用端 | 路径 | 有观测 | 有 200 正文候选 | 无观测 |',
    '|---|---:|---:|---:|---:|',
    *[
        f"| {', '.join(row['declared_ends']) or '未声明'} | {row['listed_paths']} | "
        f"{row['paths_with_any_observation']} | {row['paths_with_body_200_candidate']} | "
        f"{row['paths_with_no_observation']} |"
        for row in declared_scope_inventory
    ], '',
    '## 控制器前缀覆盖', '',
    '| 前缀 | 总表接口 | 任何证据 | 200正文 | 写接口200正文/写总数 | 命中观测 | 总表外观察 |',
    '|---|---:|---:|---:|---:|---:|---:|',
]
for row in prefix_rows:
    md.append('| `{}` | {} | {} | {} | {}/{} | {} | {} |'.format(*row))
md += ['', '## 总表接口明细', '',
       '| 接口 | 端 | 写 | 命中 | 200正文 | 方法 | 状态 | 证据目录数 | 样本目录（最多2个） |',
       '|---|---|---|---:|---:|---|---|---:|---|']
for ep in sorted(api_eps):
    meta = api_meta.get(ep, {})
    hit = idx.get(ep)
    if hit:
        md.append('| `{}` | {} | {} | {} | {} | {} | {} | {} | {} |'.format(
            ep, '/'.join(meta.get('ends', [])), '✎' if meta.get('write') else '', hit['count'], hit['body_200_count'],
            ','.join(hit['methods']), ','.join(hit['statuses']), hit['evidence_dir_count'], unique_dirs(hit['samples'])))
    else:
        md.append('| `{}` | {} | {} | 0 | 0 |  |  | 0 |  |'.format(
            ep, '/'.join(meta.get('ends', [])), '✎' if meta.get('write') else ''))
missing_writes = sorted(ep for ep in api_eps if api_meta.get(ep, {}).get('write') and ep not in have)
weak_writes = sorted(ep for ep in api_eps if api_meta.get(ep, {}).get('write') and ep in have and not idx[ep]['has_body_200_candidate'])
md += ['', '## 写操作缺口', '', '### 完全无证据', '']
if missing_writes:
    for ep in missing_writes:
        md.append(f'- `{ep}`')
else:
    md.append('- 无')
md += ['', '### 有观测但缺 200 正文（不能直接重放）', '']
if weak_writes:
    for ep in weak_writes:
        hit = idx[ep]
        md.append(f'- `{ep}`：命中 {hit["count"]}，write_tap {hit["write_tap_count"]}，状态 {",".join(hit["statuses"])}')
else:
    md.append('- 无')
md += ['', '## 总表外观察到的端点', '']
if unknown:
    md += ['| 观察端点 | 命中 | 200正文 | 方法 | 状态 | 样本目录（最多2个） |', '|---|---:|---:|---|---|---|']
    for ep in unknown:
        hit = idx[ep]
        md.append('| `{}` | {} | {} | {} | {} | {} |'.format(ep, hit['count'], hit['body_200_count'], ','.join(hit['methods']), ','.join(hit['statuses']), unique_dirs(hit['samples'])))
else:
    md.append('- 无')
md.append('')
(ROOT / 'docs/daxin-map/api-evidence-index.md').write_text('\n'.join(md), encoding='utf-8')

print(json.dumps({
    'endpoints_with_evidence': len(idx),
    'matched_responses': matched_resp,
    'matched_write_taps': matched_write_taps,
    'response_rows_scanned': response_rows,
    'write_tap_rows_scanned': write_tap_rows,
    'api_list_with_evidence': len(api_have),
    'api_list_with_body_200_candidate': len(api_candidates),
    'api_list_missing': len(api_eps - api_have),
    'contract_with_evidence': len(contract_have),
    'contract_with_body_200_candidate': len(contract_candidates),
    'contract_missing': len(contract_eps - contract_have),
    'observed_not_in_api_list': len(unknown),
    'invalid_body_refs': invalid_body_refs,
}, ensure_ascii=False))
print(f'契约 {len(contract_eps)} 端点中：有证据', len(contract_have), '| 有 200 正文候选', len(contract_candidates), '| 无证据', len(contract_eps - contract_have))
print(f'接口总表 {len(api_eps)} 端点中：有证据', len(api_have), '| 有 200 正文候选', len(api_candidates), '| 无证据', len(api_eps - api_have))
print('证据中有但总表未收的端点:', len(unknown))
for x in unknown[:10]:
    print('  +', x)
