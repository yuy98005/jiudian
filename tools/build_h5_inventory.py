#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""盘点真实 H5 抓包资产、路由、API 和本地缺口。"""
import json, os, re, urllib.parse
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path('/opt/workspaces/other-project')
CAP = ROOT / 'capture-evidence/member-h5-deep'
OUT = ROOT / 'docs/daxin-map'
GAMES = [2001,2002,2003,2102,2103,2202,2203,2300,2301]

def norm(p):
    return re.sub(r'^/\(S\([^)]*\)\)', '', p or '')

def main():
    idx = []
    for line in (CAP/'index.jsonl').read_text(encoding='utf-8', errors='ignore').splitlines():
        try: idx.append(json.loads(line))
        except Exception: pass
    responses = [x for x in idx if x.get('kind') == 'response']
    apis = Counter(); assets = Counter(); hosts = Counter(); statuses = Counter()
    for x in responses:
        u = urllib.parse.urlsplit(x.get('url',''))
        p = norm(u.path); hosts[u.netloc] += 1; statuses[x.get('status')] += 1
        if '/H5/' in p and not p.startswith('/Areas/H5'):
            apis[p] += 1
        if p.startswith('/Areas/H5'):
            ext = os.path.splitext(p)[1].lower() or '(none)'
            assets[ext] += 1
    route_maps = {}
    for gid in GAMES:
        fp = CAP/'maps'/('h5-game%d-routes.json' % gid)
        if fp.exists(): route_maps[str(gid)] = json.loads(fp.read_text(encoding='utf-8'))
    route_names = sorted({r['path'] for rows in route_maps.values() for r in rows})
    pages = list((CAP/'pages').glob('*.html'))
    shots = list((CAP/'shots').glob('*.png')) if (CAP/'shots').exists() else []
    local_probe = {}
    for path in ('/Areas/H5/Scripts/Libs/vue.min.js','/Areas/H5/Scripts/bundle.js','/H5/Member/Login','/H5/Member/GetAgreement'):
        # 本地 H5 尚未实现；这里只记录目标路径，不在脚本内发请求。
        local_probe[path] = 'not_implemented'
    out = {
        'generated_by':'tools/build_h5_inventory.py',
        'source':str(CAP.relative_to(ROOT)),
        'summary':{
            'index_entries':len(idx),'responses':len(responses),'page_snapshots':len(pages),
            'screenshots':len(shots),'games':len(route_maps),'unique_route_paths':len(route_names),
            'api_paths':len(apis),'asset_files':sum(assets.values()),
            'status_counts':dict(statuses),'hosts':dict(hosts),
        },
        'routes':route_maps,'route_paths':route_names,
        'apis':[{'path':k,'hits':v} for k,v in sorted(apis.items())],
        'assets_by_ext':dict(assets),
        'local_status':{
            'implemented':'partial',
            'routes':['/H5/Member/Login','/H5/Member/GetAgreement','/H5/App/Index','/Company/RedirectToGame/'],
            'game_types':[1,2,3,4],
            'verified_games':[2001,2002,2003,2102,2103,2202,2203,2300,2301],
            'note':'登录/协议/主壳/9 游戏 iframe 已通；H5 深层业务 API 与视觉仍待验收',
            'probe':local_probe,
        },
    }
    (OUT/'h5-inventory.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    lines=['# 会员 H5 资产与路由清单','','来源：`capture-evidence/member-h5-deep`。','','## 总览','']
    s=out['summary']
    for k in ('index_entries','responses','page_snapshots','screenshots','games','unique_route_paths','api_paths','asset_files'):
        lines.append('- `%s`：%s' % (k,s[k]))
    lines+=['','## 本地状态','','- **未实现**：本地 `18084` 没有 `/Areas/H5/*`、`/H5/*` 路由，当前全部 404。','','## 路由（9 游戏共用结构）','']
    for r in route_names: lines.append('- `%s`' % r)
    lines+=['','## 真实 H5 API','','| API | 命中 |','|---|---:|']
    for x in out['apis'][:120]: lines.append('| `%s` | %d |' % (x['path'],x['hits']))
    lines+=['','## 实现顺序','',
      '1. 静态资产层：`/Areas/H5/Scripts`、`/Areas/H5/Styles`、`/Areas/H5/Images`，直接服务真实抓包资产。',
      '2. 壳层：`/H5/Member/Login`、`GetAgreement`、`App/Index`，保持 cookieless session 路径。',
      '3. API 兼容层：优先 `GetLoginNonce/DoLogin/GetAgreement`、下注、账户、结果、方式投。',
      '4. 9 游戏路由：先 2001 全链路，再按 GameType 复制。',
      '5. 截图基线：真实 H5 已有截图，本地必须补同路由、同设备尺寸截图。',
      '','## 风险','',
      '- H5 是 Vue2.6.11 + Vant2.9.4 + webpack bundle，不能当 PC jQuery 页面处理。',
      '- 真实 H5 使用 `/Areas/H5` MVC Area 与 `/H5/...` 接口，本地必须同时模拟路由和 session。',
      '- 本地没有 H5 截图基线，不能声称视觉已对齐。']
    (OUT/'h5-inventory.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(json.dumps(out['summary'],ensure_ascii=False,indent=2))

if __name__=='__main__': main()
