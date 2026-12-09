#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把代理 2300/type4 已取证 API 响应安装为本地 type4 mock。

原则：
- 只使用 2300 游戏子域真实证据；
- 只安装可解析为 JSON 的 200 响应；
- 真实 404（如 GetOddsChangeMarquee）不伪造 JSON；
- 同一路径多次响应时取最后一次，贴近按模块主动拉取时上下文。
"""
import json
import shutil
import urllib.parse
from pathlib import Path

ROOT = Path('/opt/workspaces/other-project')
CAPTURES = [
    ROOT / 'capture-evidence/agent-2300-normal-batch-b3',
    ROOT / 'capture-evidence/agent-2300-securityInfo-line3',
    ROOT / 'capture-evidence/agent-2300-setting_basic-line4',
    ROOT / 'capture-evidence/agent-2300-betlimit-headless-b1',
    ROOT / 'capture-evidence/agent-2300-sensitive-headless-b1',
    ROOT / 'capture-evidence/agent-2300-oddsreduce2-route-b1',
    ROOT / 'capture-evidence/agent-2300-other-sell-route-b1',
]
OUT = ROOT / 'daxin-agent/mock/data/type4'

# 2300 G.map 中已确认的业务/敏感接口。html-only 模块没有 json，不应伪造。
ENDPOINTS = [
    '/Member/GetMemberSetting',
    '/Member/GetMemberQuickLimitWater',
    '/Member/GetMemberList',
    '/App/GetPackageBets',
    '/Member/GetPersonalSettingInfo',
    '/Monitor/GetRealBetList',
    '/Monitor/GetSellOddsAndWater',
    '/Monitor/GetBetList',
    '/Monitor/GetPageInit',
    '/Monitor/GetQuickOdds',
    '/SystemLog/GetOddsChangeMarquee',
    '/DrawResult/GetResultList',
    '/Stat/SellDetailInitial',
    '/Stat/GetBetData',
    '/Member/GetMemberSecurityInfo',
    '/SettingBasic/GetBasicSetting',
    '/SettingBetLimit/GetSetting',
    '/SettingOddsWater/GetSettingOdds',
    '/SettingOddsReduce/GetSettingOddsAutoReduce',
    '/SettingOddsReduce/GetSettingOddsReduce',
    '/SettingSubCompanyOddsReduce/GetSubCompanySettingOddsReduce',
    '/SettingExtra/GetExtraSetting',
    '/SettingSell/GetSettingSellData',
]


def norm_path(url):
    path = urllib.parse.urlsplit(url).path
    if path.startswith('/(S(') and ')/' in path:
        path = '/' + path.split(')/', 1)[1]
    return path


def endpoint_bodies(cap):
    idx = cap / 'index.jsonl'
    if not idx.exists():
        return {}, {}
    found = {}
    statuses = {}
    rows = [json.loads(x) for x in idx.read_text(encoding='utf-8', errors='ignore').splitlines() if x.strip()]
    for row in rows:
        if row.get('kind') != 'response':
            continue
        path = norm_path(row.get('url', ''))
        if path not in ENDPOINTS:
            continue
        try:
            status = int(row.get('status') or 0)
        except Exception:
            status = 0
        if status:
            statuses[path] = status
        if status != 200 or not row.get('body_file'):
            continue
        fp = cap / row['body_file']
        if not fp.exists():
            continue
        raw = fp.read_bytes()
        try:
            obj = json.loads(raw.decode('utf-8-sig'))
        except Exception:
            continue
        if isinstance(obj, dict) and 'Status' in obj:
            found[path] = obj
    return found, statuses


def main():
    merged = {}
    sources = {}
    statuses = {}
    missing_caps = []
    for cap in CAPTURES:
        if not cap.exists():
            missing_caps.append(cap.name)
            continue
        got, got_statuses = endpoint_bodies(cap)
        statuses.update(got_statuses)
        for path, obj in got.items():
            merged[path] = obj
            sources[path] = cap.name

    if OUT.exists():
        shutil.rmtree(str(OUT))
    installed = []
    status_installed = []
    skipped = []
    for path in ENDPOINTS:
        obj = merged.get(path)
        rel = path.strip('/') + '.json'
        fp = OUT / rel
        if obj is None:
            status = statuses.get(path)
            if status and status >= 400:
                fp.parent.mkdir(parents=True, exist_ok=True)
                fp.with_suffix('.status').write_text(str(status) + '\n', encoding='utf-8')
                status_installed.append((path, status))
            else:
                skipped.append(path)
            continue
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        installed.append((path, sources[path]))

    print(json.dumps({
        'installed': len(installed),
        'status_installed': status_installed,
        'skipped': skipped,
        'missing_captures': missing_caps,
        'sources': sources,
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
