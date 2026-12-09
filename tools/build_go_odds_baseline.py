#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从已取证 GetBetData 蓝图生成 Go 后端赔率基线。

同类游戏当前真实蓝图赔率一致；按 GameType 去重，Go 启动时嵌入。
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BP = os.path.join(ROOT, 'shared', 'game-blueprints')
OUT = os.path.join(ROOT, 'daxin-server', 'internal', 'bet', 'odds_baseline.json')
REPRESENTATIVE = {1: 2001, 2: 2102, 3: 2202, 4: 2300}
TYPE_GAMES = {
    1: [2001, 2002, 2003],
    2: [2102, 2103],
    3: [2202, 2203],
    4: [2300, 2301],
}


def compact_rows(rows):
    out = []
    for row in rows:
        out.append({
            'betNo': int(row['BetNo']),
            'marketTypeId': int(row['MarketTypeId']),
            'odds': row['Odds'],
            'isPaused': int(row.get('IsPaused') or 0),
        })
    return out


def load_rows(game_id):
    path = os.path.join(BP, 'game%d_GetBetData.json' % game_id)
    with open(path, encoding='utf-8') as f:
        return json.load(f)['Data']['OddsDatas']


def main():
    result = {}
    for game_type, rep in REPRESENTATIVE.items():
        base = compact_rows(load_rows(rep))
        for gid in TYPE_GAMES[game_type][1:]:
            if compact_rows(load_rows(gid)) != base:
                raise SystemExit('game %d odds differ from representative %d' % (gid, rep))
        result[str(game_type)] = base
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, separators=(',', ':'))
        f.write('\n')
    print('wrote %s' % OUT)
    for game_type, rows in sorted(result.items()):
        print('type %s rows=%d' % (game_type, len(rows)))


if __name__ == '__main__':
    main()
