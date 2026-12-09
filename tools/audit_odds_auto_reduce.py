#!/usr/bin/env python3
"""A5 赔率波动/自动降赔取证审计。

扫描 capture-evidence、已美化前端 JS 与本地 sim 行为，生成可复核的 JSON/Markdown 证据。
"""
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / 'capture-evidence'
OUT_JSON = ROOT / 'docs/daxin-map/a5-odds-auto-reduce-audit.json'
OUT_MD = ROOT / 'docs/daxin-map/a5-odds-auto-reduce-audit.md'

sys.path.insert(0, str(ROOT / 'shared'))
import sim  # noqa: E402

GAME_HOST_RE = re.compile(r'^((?:20|21|22|23)\d{2})[a-z0-9]*\\.', re.I)


def rel(path):
    try:
        return str(Path(path).resolve().relative_to(ROOT))
    except Exception:
        return str(path)


def load_json(path):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8', errors='ignore'))
    except Exception:
        return None


def response_rows(obj):
    data = obj.get('Data') if isinstance(obj, dict) else None
    if not isinstance(data, dict):
        return []
    rows = data.get('OddsDatas')
    if isinstance(rows, list):
        return rows
    main = data.get('MainData')
    if isinstance(main, dict) and isinstance(main.get('OddsData'), list):
        return main['OddsData']
    return []


def game_from_record(url, obj):
    host = urlparse(url).netloc.lower()
    match = GAME_HOST_RE.match(host)
    if match:
        return int(match.group(1))
    for key in ('gameTypeId', 'gameid', 'gameId'):
        try:
            val = obj.get(key)
            if val:
                return int(val)
        except Exception:
            pass
    qs = parse_qs(urlparse(url).query)
    for key in ('gameTypeId', 'gameid', 'gameId'):
        try:
            if qs.get(key):
                return int(qs[key][0])
        except Exception:
            pass
    return None


def scan_capture_odds():
    grouped = defaultdict(lambda: {'count': 0, 'values': set(), 'paths': set(), 'endpoints': set()})
    scanned = {'GetBetData': 0, 'Monitor/GetPageInit': 0}
    for index_path in sorted(EVIDENCE.glob('*/index.jsonl')):
        capture = index_path.parent
        try:
            lines = index_path.read_text(encoding='utf-8', errors='ignore').splitlines()
        except Exception:
            continue
        for line in lines:
            try:
                rec = json.loads(line)
            except Exception:
                continue
            if rec.get('kind') != 'response' or not rec.get('body_file'):
                continue
            url = rec.get('url') or ''
            endpoint = None
            if 'GetBetData' in url:
                endpoint = 'GetBetData'
            elif '/Monitor/GetPageInit' in url:
                endpoint = 'Monitor/GetPageInit'
            if not endpoint:
                continue
            body = capture / rec['body_file']
            obj = load_json(body)
            rows = response_rows(obj or {})
            if not rows:
                continue
            scanned[endpoint] += 1
            gid = game_from_record(url, obj or {})
            for row in rows:
                try:
                    betno = int(row.get('BetNo'))
                    odds = float(row.get('Odds'))
                except Exception:
                    continue
                key = (endpoint, gid, betno)
                item = grouped[key]
                item['count'] += 1
                item['values'].add(odds)
                item['paths'].add(rel(body))
                item['endpoints'].add(url)
    rows_scanned = sum(v['count'] for v in grouped.values())
    groups = []
    changed = []
    for (endpoint, gid, betno), item in sorted(grouped.items(), key=lambda x: (str(x[0][0]), x[0][1] or 0, x[0][2])):
        row = {
            'endpoint': endpoint,
            'game_type_id': gid,
            'betno': betno,
            'observations': item['count'],
            'distinct_odds': sorted(item['values']),
            'sample_body': sorted(item['paths'])[0],
        }
        groups.append(row)
        if len(item['values']) > 1:
            changed.append(row)
    return {
        'response_files': scanned,
        'odds_rows_scanned': rows_scanned,
        'groups': len(groups),
        'groups_with_changed_odds': len(changed),
        'changed_examples': changed[:20],
        'sample_groups': groups[:8],
    }


def scan_subcompany_configs():
    """按 index.jsonl 的 URL 精确抽取三类降赔端点证据，避免凭 JSON 形状误认。"""
    endpoint_kinds = {
        '/SettingSubCompanyOddsReduce/GetSubCompanySettingOddsReduce': 'subcompany',
        '/SettingOddsReduce/GetSettingOddsReduce': 'company_jump',
        '/SettingOddsReduce/GetSettingOddsAutoReduce': 'company_auto_drop',
    }
    endpoint_hits = defaultdict(list)
    seen = set()
    for index_path in sorted(EVIDENCE.glob('*/index.jsonl')):
        capture = index_path.parent
        try:
            lines = index_path.read_text(encoding='utf-8', errors='ignore').splitlines()
        except Exception:
            continue
        for line in lines:
            try:
                rec = json.loads(line)
            except Exception:
                continue
            if rec.get('kind') != 'response' or not rec.get('body_file'):
                continue
            url = rec.get('url') or ''
            kind = None
            for fragment, name in endpoint_kinds.items():
                if fragment in url:
                    kind = name
                    break
            if not kind:
                continue
            body = capture / rec['body_file']
            key = (kind, str(body))
            if key in seen:
                continue
            seen.add(key)
            obj = load_json(body)
            endpoint_hits[kind].append({
                'path': rel(body),
                'url': url,
                'status': (obj or {}).get('Status') if isinstance(obj, dict) else None,
                'data': (obj or {}).get('Data') if isinstance(obj, dict) else None,
                'obj': obj,
            })

    matches = []
    enabled_values = set()
    for hit in endpoint_hits.get('subcompany', []):
        obj = hit['obj']
        data = obj.get('Data') if isinstance(obj, dict) else None
        if not isinstance(data, dict):
            continue
        item = {
            'path': hit['path'],
            'status': obj.get('Status'),
            'is_enabled': data.get('IsEnabled'),
            'main_count': len(data.get('Main') or []),
            'details_count': len(data.get('Details') or []),
            'first_main': (data.get('Main') or [None])[0],
        }
        matches.append(item)
        if data.get('IsEnabled') is not None:
            enabled_values.add(data.get('IsEnabled'))

    endpoints = {}
    for kind, hits in endpoint_hits.items():
        statuses = defaultdict(int)
        success_paths = []
        error_samples = []
        for hit in hits:
            statuses[str(hit.get('status'))] += 1
            if hit.get('status') == 1:
                success_paths.append(hit['path'])
            elif len(error_samples) < 5:
                error_samples.append({'path': hit['path'], 'status': hit.get('status'), 'data': hit.get('data')})
        endpoints[kind] = {
            'response_count': len(hits),
            'status_counts': dict(sorted(statuses.items())),
            'success_paths': success_paths[:10],
            'error_samples': error_samples,
        }
        for hit in hits:
            hit.pop('obj', None)
            hit.pop('data', None)

    return {
        'matches': matches,
        'match_count': len(matches),
        'is_enabled_values': sorted(enabled_values),
        'endpoint_evidence': endpoints,
    }


def static_rule_evidence():
    module = ROOT / 'daxin-static/analysis/module_2001.js'
    result = {'module_path': rel(module), 'business_hours': None, 'validation': [], 'write_endpoints': []}
    if module.exists():
        lines = module.read_text(encoding='utf-8', errors='ignore').splitlines()
        for idx, line in enumerate(lines, 1):
            if '非营业时间(4-8)' in line:
                result['business_hours'] = {'line': idx, 'text': line.strip()}
            if 'IsAllowAutoReduceOdds' in line and ('尚未设置' in line or '也需允许公司调控赔率' in line):
                result['validation'].append({'line': idx, 'text': line.strip()})
            if '/SettingOddsReduce/UpdateSettingOdds' in line:
                result['write_endpoints'].append({'line': idx, 'text': line.strip()})
    app = ROOT / 'daxin-static/analysis/app_2001.js'
    result['frontend_transform'] = []
    if app.exists():
        app_lines = app.read_text(encoding='utf-8', errors='ignore').splitlines()
        for idx, line in enumerate(app_lines, 1):
            if 'oddsreduce: function' in line or 'Details1 = n' in line or 'delete e.Data.Details' in line:
                result['frontend_transform'].append({'line': idx, 'text': line.strip(), 'path': rel(app)})

    rules = {}
    floating = {}
    for path in sorted((ROOT / 'daxin-member/webroot/_pages/rules').glob('game*.html')):
        text = path.read_text(encoding='utf-8', errors='ignore')
        match = re.search(r'营业时间[为：][^<\n]*', text)
        if match:
            rules[path.name] = match.group(0).strip()
        floating_match = re.search(r'所有号码赔率将不时浮动[^<\n]*', text)
        if floating_match:
            floating[path.name] = floating_match.group(0).strip()
    result['member_rule_business_hours'] = rules
    result['member_rule_odds_floating_notice'] = floating
    return result


def local_behavior():
    probe = [(2001, 200103), (2001, 200104), (2001, 200201), (2001, 200301)]
    comparisons = []
    changed = 0
    for gid, betno in probe:
        rows_a = sim.current_odds('20261208001', gid)
        rows_b = sim.current_odds('20261208002', gid)
        map_a = {row.get('BetNo'): row.get('Odds') for row in rows_a}
        map_b = {row.get('BetNo'): row.get('Odds') for row in rows_b}
        a = map_a.get(betno)
        b = map_b.get(betno)
        same = a == b
        changed += 0 if same else 1
        comparisons.append({'game_type_id': gid, 'betno': betno, 'period1': a, 'period2': b, 'stable': same})
    effective_rows = sim.api_bet_data({}, game_id=2001)['Data']['OddsDatas']
    effective = {int(r['BetNo']): r.get('Odds') for r in effective_rows if int(r.get('BetNo') or 0) in [x[1] for x in probe]}
    return {
        'cross_period_probe': comparisons,
        'probe_meaning': 'current_odds/base_odds 兜底路径跨期稳定性；type1 有效会员/代理赔率优先使用真实 GetBetData 蓝图',
        'effective_type1_api_odds': effective,
        'cross_period_changed_count': changed,
        'random_wave_present': changed > 0,
        'manual_adjust_endpoint': '/Monitor/UpdateOdds',
    }


def build_markdown(report):
    c = report['conclusion']
    lines = [
        '# A5 赔率波动 / 自动降赔逻辑审计',
        '',
        '## 结论',
        '',
        '- 真实证据中的同一游戏、同一 BetNo 多次赔率观测：**%d 组发生变化 / %d 组总数**；本地审计据此判定：没有证据支持“期内/跨期种子随机波动”。' % (report['capture_odds']['groups_with_changed_odds'], report['capture_odds']['groups']),
        '- 已抓到的子分公司自动跳水配置全部 `IsEnabled=0`；总公司 `GetSettingOddsReduce/GetSettingOddsAutoReduce` 在本账号证据中均为 `参数错误(2)`，没有成功配置样本。',
        '- `非营业时间(4-8)` 是账号级“允许自动降赔”配置相关约束/提示（服务端是否强制未取证），不是赔率计算输入；会员游戏规则页的游戏营业时间为 `09:00-04:00`，二者不能混用。',
        '- 本地复刻范围：%s' % '；'.join(c['implemented_scope']),
        '- 不实现范围：%s' % '；'.join(c['not_implemented_scope']),
        '',
        '## 本地赔率行为探针（current_odds 兜底路径）',
        '',
    ]
    for row in report['local_behavior']['cross_period_probe']:
        lines.append('- game `%s` BetNo `%s`：期号1 `%s` / 期号2 `%s` / stable=`%s`' % (row['game_type_id'], row['betno'], row['period1'], row['period2'], row['stable']))
    effective = report['local_behavior'].get('effective_type1_api_odds') or {}
    if effective:
        lines.append('- 有效 type1 API 赔率（真实蓝图优先）：%s' % ', '.join('`%s`=%s' % (k, effective[k]) for k in sorted(effective)))
    lines += [
        '',
        '## 真实赔率稳定性扫描',
        '',
        '- 扫描响应文件：GetBetData `%d`，Monitor/GetPageInit `%d`。' % (report['capture_odds']['response_files']['GetBetData'], report['capture_odds']['response_files']['Monitor/GetPageInit']),
        '- 赔率行观测总数：`%d`。' % report['capture_odds']['odds_rows_scanned'],
    ]
    if report['capture_odds']['changed_examples']:
        lines.append('- 变化样例：')
        for row in report['capture_odds']['changed_examples']:
            lines.append('  - `%s` game `%s` BetNo `%s`：%s（%s）' % (row['endpoint'], row['game_type_id'], row['betno'], row['distinct_odds'], row['sample_body']))
    else:
        lines.append('- 未发现同一 endpoint/game/BetNo 的赔率值变化样例。')
    lines += [
        '',
        '## 自动降赔配置证据',
        '',
    ]
    for item in report['subcompany_configs']['matches'][:12]:
        fm = item.get('first_main') or {}
        lines.append('- `%s`：Status `%s`，IsEnabled `%s`，Main `%s` 条，Details `%s` 条；首条 Main `%s`。' % (item['path'], item['status'], item['is_enabled'], item['main_count'], item['details_count'], fm))
    if not report['subcompany_configs']['matches']:
        lines.append('- 未找到子分公司配置 JSON。')
    sr = report['static_rules']
    lines += [
        '',
        '## 前端静态规则证据',
        '',
    ]
    if sr.get('business_hours'):
        lines.append('- `%s:%s`：%s' % (sr['module_path'], sr['business_hours']['line'], sr['business_hours']['text']))
    for item in sr.get('validation', []):
        lines.append('- `%s:%s`：%s' % (sr['module_path'], item['line'], item['text']))
    for item in sr.get('frontend_transform', []):
        lines.append('- `%s:%s`：%s' % (item['path'], item['line'], item['text']))
    for name, text in sorted((sr.get('member_rule_business_hours') or {}).items()):
        lines.append('- 会员规则 `%s`：%s' % (name, text))
    for name, text in sorted((sr.get('member_rule_odds_floating_notice') or {}).items()):
        lines.append('- 会员规则 `%s` 赔率声明：%s' % (name, text))
    lines += [
        '',
        '## 遗留风险',
        '',
    ]
    for item in c['remaining_risks']:
        lines.append('- %s' % item)
    lines.append('')
    return '\n'.join(lines)


def main():
    capture_odds = scan_capture_odds()
    subcompany = scan_subcompany_configs()
    static_rules = static_rule_evidence()
    local = local_behavior()
    stable_real = capture_odds['groups_with_changed_odds'] == 0
    all_disabled = bool(subcompany['matches']) and subcompany['is_enabled_values'] == [0]
    report = {
        'ticket': 'A5',
        'capture_odds': capture_odds,
        'subcompany_configs': subcompany,
        'static_rules': static_rules,
        'local_behavior': local,
        'conclusion': {
            'real_random_wave_evidence_found': not stable_real,
            'subcompany_auto_jump_all_disabled': all_disabled,
            'implemented_scope': [
                '取消种子伪随机 ±1.5% 赔率波动，保持同一 BetNo 在无人工/自动调赔事件时跨期稳定',
                '保留真实存在的人工调赔接口 /Monitor/UpdateOdds 覆盖语义；自动跳水接口保持 Main+Details 原始 schema，Details1/2 仅作前端渲染派生',
                '自动降赔在默认证据配置下视为停用，不额外制造赔率变化',
            ],
            'not_implemented_scope': [
                '未实现累计占成阶梯降赔推测算法（真实后端公式无成功证据）',
                '未实现两面/遗漏/连出降赔推测算法（仅有表单与默认值，无成功配置或赔率前后对照证据）',
                '未把 4-8 点账号配置约束当作赔率计算条件',
            ],
            'remaining_risks': [
                'A3 已补齐 type1 真实 GetBetData 蓝图；current_odds/base_odds 仍仅作旧蓝图缺失时兜底，不应再作为 type1 冠亚和有效赔率来源',
                '若后续取得 IsEnabled=1 的真实配置与赔率前后对照，应补充真实算法后再启用自动降赔引擎',
                '营业时间 4-8 的准确语义是一级代理账号授权管理约束，当前本地三端没有完整上级公司权限链，不宜硬编码拦截',
            ],
        },
    }
    OUT_JSON.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    OUT_MD.write_text(build_markdown(report), encoding='utf-8')
    print(str(OUT_JSON))
    print(str(OUT_MD))


if __name__ == '__main__':
    main()
