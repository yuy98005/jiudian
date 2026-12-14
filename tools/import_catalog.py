#!/usr/bin/env python3
"""把 docs/data/game-catalog.json 的真实设置导入 Go 库（W1）。
生成 SQL 后用 psql 执行；幂等（ON CONFLICT DO UPDATE），可重复跑。
用法: python3 tools/import_catalog.py [--db daxin] [--sql-only out.sql]
"""
import json, sys, subprocess, tempfile, os

CAT = 'docs/data/game-catalog.json'
H2I = {h: i + 1 for i, h in enumerate('ABCDEFGHI')}

def esc(s):
    return "'" + str(s).replace("'", "''") + "'"

def gen_sql(cat):
    out = ['BEGIN;']
    gcount = mcount = scount = 0
    for fname, fam in cat['families'].items():
        games = [g['id'] for g in fam['games']]
        # 1. game_settings
        for g in fam['games']:
            out.append(
                "INSERT INTO game_settings (game_id,name,family,period_seconds,open_phase,close_seconds,close_seconds_min,close_seconds_max,period_digits,updated_at) VALUES "
                f"({g['id']},{esc(g['name'])},{esc(fname)},{g['period_seconds']},{g['open_phase']},{g['close_seconds']},{g['close_seconds_min']},{g['close_seconds_max']},{g.get('period_digits',3)},now()) "
                "ON CONFLICT (game_id) DO UPDATE SET name=EXCLUDED.name,family=EXCLUDED.family,period_seconds=EXCLUDED.period_seconds,open_phase=EXCLUDED.open_phase,"
                "close_seconds=EXCLUDED.close_seconds,close_seconds_min=EXCLUDED.close_seconds_min,close_seconds_max=EXCLUDED.close_seconds_max,period_digits=EXCLUDED.period_digits,updated_at=now();")
            gcount += 1
        # 2. odds_matrix（逐游戏 × 组 × 九盘）
        for sg in fam['setting_groups']:
            for gid in games:
                for h, hv in sg['handicaps'].items():
                    out.append(
                        "INSERT INTO odds_matrix (game_id,setting_market_id,handicap_id,group_name,a_odds,gap,full_water,max_odds,backend_max_odds,one_bet_min,one_bet_max,one_item_max,updated_by,updated_at) VALUES "
                        f"({gid},{sg['id']},{H2I[h]},{esc(sg['name'])},{sg['a_odds']},{hv['gap']},{hv['full_water']},{sg['max_odds']},0,{sg['one_bet_min']},{sg['one_bet_max']},{sg['one_item_max']},'catalog-import',now()) "
                        "ON CONFLICT (game_id,setting_market_id,handicap_id) DO UPDATE SET group_name=EXCLUDED.group_name,a_odds=EXCLUDED.a_odds,gap=EXCLUDED.gap,full_water=EXCLUDED.full_water,"
                        "max_odds=EXCLUDED.max_odds,one_bet_min=EXCLUDED.one_bet_min,one_bet_max=EXCLUDED.one_bet_max,one_item_max=EXCLUDED.one_item_max,updated_by='catalog-import',updated_at=now();")
                    mcount += 1
        # 3. bet_item_setting_map（按族展开到每个游戏）
        for bm in fam['bet_markets']:
            for it in bm['items']:
                for gid in games:
                    out.append(
                        "INSERT INTO bet_item_setting_map (game_id,bet_no,bet_market_id,bet_market_name,setting_market_id) VALUES "
                        f"({gid},{it['bet_no']},{bm['id']},{esc(bm['name'])},{it['setting_group']}) "
                        "ON CONFLICT (game_id,bet_no) DO UPDATE SET bet_market_id=EXCLUDED.bet_market_id,bet_market_name=EXCLUDED.bet_market_name,setting_market_id=EXCLUDED.setting_market_id;")
                    scount += 1
    out.append('COMMIT;')
    return '\n'.join(out), gcount, mcount, scount

def main():
    cat = json.load(open(CAT))
    sql, gc, mc, sc = gen_sql(cat)
    db = 'daxin'
    args = sys.argv[1:]
    if '--db' in args:
        i = args.index('--db')
        db = args[i + 1]
    if len(args) > 0 and args[0] == '--sql-only':
        open(args[1], 'w').write(sql)
        print(f'sql written: games={gc} odds_rows={mc} map_rows={sc}')
        return
    r = subprocess.run(['sudo', '-u', 'postgres', 'psql', '-d', db, '-v', 'ON_ERROR_STOP=1', '-q'],
                       input=sql, capture_output=True, text=True)
    if r.returncode != 0:
        print('FAIL:', r.stderr[-2000:]); sys.exit(1)
    print(f'imported: games={gc} odds_rows={mc} map_rows={sc}')

if __name__ == '__main__':
    main()
