#!/usr/bin/env python3
# G2 会员 PC 视觉配对：种子化对齐（time_freeze/draw_overrides/余额）→ 配对 diff（遮罩+区域化）
import json, sys, shutil
from pathlib import Path

ROOT = Path('/opt/workspaces/other-project')
REAL = ROOT / 'capture-evidence/real-member-pc-visual-g2'
STATE = ROOT / 'shared/state.json'


def seed_from_real():
    seeds = json.loads((REAL / 'capture-seeds.json').read_text(encoding='utf-8'))
    st = json.loads(STATE.read_text(encoding='utf-8'))
    backup = STATE.read_bytes()
    freeze = {}
    draw_ov = st.setdefault('draw_overrides', {})
    balance = None
    credit = None
    for gid, pack in seeds.items():
        gb = pack.get('GetBetData')
        if gb:
            freeze[gid] = gb['ts']
        dr = pack.get('GetDrawResults')
        if dr and isinstance(dr.get('body'), dict):
            details = (dr['body'].get('Data') or {}).get('Details') or []
            rows = {}
            for it in details:
                pn = str(it.get('PeriodNo') or '')
                num = it.get('Number') or it.get('ResultNumber') or it.get('DrawNumber')
                if pn and num:
                    rows[pn] = num
            if rows:
                draw_ov[gid] = rows
        mi = pack.get('MemberInfo')
        if mi and isinstance(mi.get('body'), dict):
            d = mi['body'].get('Data') or {}
            if 'Balance' in d: balance = d['Balance']
            if 'Credit' in d: credit = d['Credit']
    if freeze:
        st['time_freeze_by_game'] = {str(g): float(t) for g, t in freeze.items()}
    # 注入账户余额/额度（member_profile）
    mp_path = ROOT / 'shared/member_profile.json'
    if mp_path.exists() and balance is not None:
        mp = json.loads(mp_path.read_text(encoding='utf-8'))
        mp['Balance'] = balance
        if credit is not None: mp['Credit'] = credit
        mp_path.write_text(json.dumps(mp, ensure_ascii=False, indent=2), encoding='utf-8')
    STATE.write_text(json.dumps(st, ensure_ascii=False), encoding='utf-8')
    return backup, {'freeze_games': len(freeze), 'draw_games': len(draw_ov), 'balance': balance, 'credit': credit}


if __name__ == '__main__':
    if '--seed' in sys.argv:
        backup, info = seed_from_real()
        (ROOT / 'shared/state.json.g2bak').write_bytes(backup)
        print('seeded', json.dumps(info))
    elif '--restore' in sys.argv:
        bak = ROOT / 'shared/state.json.g2bak'
        if bak.exists():
            shutil.copy(bak, STATE)
            print('restored')
