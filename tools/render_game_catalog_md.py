#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""docs/data/game-catalog.json → docs/design/game-catalog.md（可读版，脚本生成，勿手改）"""
import json,collections
from pathlib import Path
ROOT=Path('/opt/workspaces/other-project'); d=json.load(open(ROOT/'docs/data/game-catalog.json'))
L=['# 九游戏目录（脚本生成，勿手改）','',f'> 数据源：`docs/data/game-catalog.json`（{d["source"]}）；生成脚本 `tools/build_game_catalog.py` + `tools/render_game_catalog_md.py`。',
   f'> 公式：{d["formula"]}。','']
L+=['## 一、游戏与期号','','| 族 | 游戏 | 期长(秒) | 开盘偏移 | 封盘提前(当前/允许) | 期序位数 |','|---|---|---|---|---|---|']
for f in d['families'].values():
    for g in f['games']: L.append(f"| {f['name']} | {g['id']} {g['name']} | {g['period_seconds']} | {g['open_phase']} | {g['close_seconds_admin']} ({g['close_seconds_min']}–{g['close_seconds_max']}) | {g['period_digits']} |")
L+=['','同族游戏赔率、玩法、限额完全相同（实测逐项比对），只有期号参数不同。','']
for f in d['families'].values():
    c=f['counts']; L+=[f"## {f['name']}（{'/'.join(str(g['id']) for g in f['games'])}）· 设置玩法组 {c['setting_groups']} · 下注玩法 {c['bet_markets']} · 投注项 {c['bet_items']}",'']
    L+=['### 设置玩法组（水位 / 退水 / 限额）','','| 组 | 名称 | A盘赔率 | 赔率上限 | 单注最低/最高 | 单项最高 | A–I 满水退水 | A–I 盘口赔率 |','|---|---|---|---|---|---|---|---|']
    for gr in f['setting_groups']:
        hs=[gr['handicaps'][k] for k in 'ABCDEFGHI']
        L.append(f"| {gr['id']} | {gr['name']} | {gr['a_odds']} | {gr['max_odds']} | {gr['one_bet_min']}/{gr['one_bet_max']} | {gr['one_item_max']} | {'/'.join(str(h['full_water']) for h in hs)} | {'/'.join(str(h['odds']) for h in hs)} |")
    L+=['','### 下注玩法 → 设置玩法组','','| 下注玩法 | 名称 | 投注项数 | 投注编号 → 设置组 |','|---|---|---|---|']
    for m in f['bet_markets']:
        grp=collections.defaultdict(list)
        for it in m['items']: grp[it['setting_group']].append(it['bet_no'])
        desc='；'.join(f"{v[0]}{'…'+str(v[-1]) if len(v)>1 else ''}({len(v)}) → {k}" for k,v in grp.items())
        L.append(f"| {m['id']} | {m['name']} | {len(m['items'])} | {desc} |")
    L.append('')
(ROOT/'docs/design/game-catalog.md').write_text('\n'.join(L)+'\n',encoding='utf-8'); print('lines',len(L))
