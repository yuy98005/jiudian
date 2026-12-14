#!/usr/bin/env python3
"""W1 验收：odds_matrix / bet_item_setting_map / game_settings 读回与 game-catalog.json 逐格一致。
跑法: python3 tools/check_catalog_import.py  →  OK/FAIL 计数，非零退出即不一致。
"""
import json, subprocess, sys

DB = 'daxin'
if '--db' in sys.argv:
    DB = sys.argv[sys.argv.index('--db') + 1]

def q(sql):
    r = subprocess.run(['sudo','-u','postgres','psql','-d',DB,'-At','-F','\t','-c',sql],
                       capture_output=True, text=True)
    if r.returncode != 0:
        print('query fail:', r.stderr); sys.exit(2)
    return [l.split('\t') for l in r.stdout.strip().splitlines() if l]

cat = json.load(open('docs/data/game-catalog.json'))
H2I = {h: i+1 for i, h in enumerate('ABCDEFGHI')}
ok = fail = 0
def chk(cond, label):
    global ok, fail
    if cond: ok += 1
    else:
        fail += 1
        if fail <= 10: print('FAIL:', label)

# 1. odds_matrix 全量逐格
rows = q("SELECT game_id,setting_market_id,handicap_id,a_odds,gap,full_water,max_odds,one_bet_min,one_bet_max,one_item_max,group_name FROM odds_matrix")
db = {(int(r[0]),int(r[1]),int(r[2])): r for r in rows}
expect = 0
for fname, fam in cat['families'].items():
    games=[g['id'] for g in fam['games']]
    for sg in fam['setting_groups']:
        for gid in games:
            for h,hv in sg['handicaps'].items():
                expect += 1
                r = db.get((gid,sg['id'],H2I[h]))
                if not r: chk(False,f'missing {gid}/{sg["id"]}/{h}'); continue
                vals=[float(r[3]),float(r[4]),float(r[5]),float(r[6]),float(r[7]),float(r[8]),float(r[9])]
                exp=[float(sg['a_odds']),float(hv['gap']),float(hv['full_water']),float(sg['max_odds']),float(sg['one_bet_min']),float(sg['one_bet_max']),float(sg['one_item_max'])]
                chk(all(abs(a-b)<1e-6 for a,b in zip(vals,exp)) and r[10]==sg['name'],
                    f'{gid}/{sg["id"]}/{h}: {vals} vs {exp} name={r[10]!r} vs {sg["name"]!r}')
print(f'odds_matrix: expect {expect}, db rows {len(rows)}')

# 2. bet_item_setting_map
rows2 = q("SELECT game_id,bet_no,bet_market_id,bet_market_name,setting_market_id FROM bet_item_setting_map")
db2 = {(int(r[0]),int(r[1])): r for r in rows2}
expect2 = 0
for fname, fam in cat['families'].items():
    games=[g['id'] for g in fam['games']]
    for bm in fam['bet_markets']:
        for it in bm['items']:
            for gid in games:
                expect2 += 1
                r = db2.get((gid,it['bet_no']))
                chk(r is not None and int(r[2])==bm['id'] and int(r[4])==it['setting_group'],
                    f'map {gid}/{it["bet_no"]}')
print(f'bet_item_setting_map: expect {expect2}, db rows {len(rows2)}')

# 3. game_settings
rows3 = q("SELECT game_id,name,family,period_seconds,open_phase,close_seconds,close_seconds_min,close_seconds_max,period_digits FROM game_settings")
db3 = {int(r[0]): r for r in rows3}
for fname, fam in cat['families'].items():
    for g in fam['games']:
        r = db3.get(g['id'])
        chk(r is not None and r[1]==g['name'] and r[2]==fname and int(r[3])==g['period_seconds']
            and int(r[4])==g['open_phase'] and int(r[5])==g['close_seconds']
            and int(r[6])==g['close_seconds_min'] and int(r[7])==g['close_seconds_max'] and int(r[8])==g.get('period_digits',3),
            f'game_settings {g["id"]}: {r}')

print(f'OK {ok} FAIL {fail}')
sys.exit(1 if fail else 0)
