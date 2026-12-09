#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E5 增强：把真实站 H5 取证的业务数据种子化进本地隔离仿真。

种子内容（全部来自 capture-evidence/h5-visual-real-e5-20261209 真实响应体）：
1. time_freeze_by_game：各游戏子域首个响应时间戳，本地时钟冻结到真实取证时刻；
2. draw_overrides：真实 GetDrawResults 逐期开奖号码；
3. quickselect_enabled：真实 GetPersonalInfo 的 IsSelected 项；
4. balance/credit：真实 MemberInfo 余额；
5. bets 文件：真实 GetBetDateDetail 注单行（真实账号仅 2026-12-08 业务日 2 笔已结注单）。
"""
import json, os, re, sys
from pathlib import Path

ROOT = Path('/opt/workspaces/other-project')
REAL = ROOT / 'capture-evidence/h5-visual-real-e5-20261209'
GAME_IDS = [2001,2002,2003,2102,2103,2202,2203,2300,2301]
sys.path.insert(0, str(ROOT / 'shared'))


def _period_at(ts, gid):
    try:
        import sim
        return str(sim.period_info(ts=float(ts), game_id=gid)['period_no'])
    except Exception:
        return '' 


def _load_body(base, body_file):
    fp = os.path.join(base, body_file)
    try:
        return json.loads(open(fp, encoding='utf-8').read())
    except Exception:
        return None


def collect(real_dir=REAL):
    """从真实证据 index.jsonl 汇总各游戏最新响应体与冻结时间。"""
    real_dir = str(real_dir)
    per_game = {gid: {} for gid in GAME_IDS}
    freeze = {}
    shots = {}          # (gid, route) -> ts
    betdata = {}        # gid -> [(ts, obj), ...]
    # 各路由截图时刻：同游戏不同路由在真实站截取时间不同，需路由级冻结。
    for line in open(os.path.join(real_dir, 'index.jsonl')):
        try:
            e = json.loads(line)
        except Exception:
            continue
        if e.get('kind') == 'screenshot':
            m2 = re.match(r'game(\d+)-(.+)$', str(e.get('name') or ''))
            if m2 and e.get('ts'):
                shots[(int(m2.group(1)), m2.group(2))] = float(e['ts'])
    for line in open(os.path.join(real_dir, 'index.jsonl')):
        try:
            e = json.loads(line)
        except Exception:
            continue
        if e.get('kind') != 'response':
            continue
        url = e.get('url', '')
        m = re.match(r'https://(\d{4})f2\.', url)
        if not m:
            continue
        gid = int(m.group(1))
        if gid not in per_game:
            continue
        freeze.setdefault(gid, e.get('ts'))
        if '/Bet/GetBetData' in url and e.get('body_file'):
            obj = _load_body(real_dir, e['body_file'])
            if obj:
                betdata.setdefault(gid, []).append((float(e.get('ts') or 0), obj))
        for api in ('GetDrawResults', 'GetPersonalInfo', 'GetBetDateDetail', 'GetBetDateSummary', 'MemberInfo'):
            if '/' + api in url and e.get('body_file'):
                # 后出现的响应更新：滚动页面时更接近截图时刻。
                per_game[gid][api] = (e, _load_body(real_dir, e['body_file']))
    return per_game, freeze, shots, betdata


def transform_bet_rows(detail_obj):
    """真实 GetBetDateDetail DataList → 本地 bets 文件行（剔除合计行）。"""
    rows = ((detail_obj or {}).get('Data') or {}).get('DataList') or []
    out = []
    for r in rows:
        if not r.get('BetId'):
            continue  # 小计/总计合计行
        profit = float(r.get('MemberProfitMoney') or 0)
        water = float(r.get('MemberWaterMoney') or 0)
        out.append({
            'BetId': r.get('BetId'), 'GameId': r.get('GameId'), 'GameName': r.get('GameName'),
            'EventName': r.get('GameName'), 'Account': 'huiyuan111', 'MemberId': r.get('MemberId') or 4327489,
            'SerialNo': r.get('SerialNo'),
            'PeriodNo': str(r.get('PeriodNo') or ''), 'HandicapName': str(r.get('PeriodNo') or '') + '期',
            'BetNo': r.get('BetNo'), 'BetNoFullName': r.get('BetNoName'), 'BetNoName': r.get('BetNoName'),
            'Odds': r.get('Odds'), 'BetMoney': float(r.get('BetMoney') or 0), 'TotalBetMoney': float(r.get('BetMoney') or 0),
            'BetTime': r.get('BetTime'), 'BetStatus': 1, 'IsCancel': bool(r.get('IsCancel')),
            'FailReason': '', 'ChildItem': [],
            'SettleStatus': int(r.get('SettleStatus') or 0), 'ResultStatus': r.get('ResultStatus') or '',
            'MemberProfitMoney': profit, 'ResultMoney': float(r.get('MemberResultMoney') or 0),
            'MemberWaterMoney': water, 'MemberNetProfitMoney': profit,
            'MemberReturnWaterRate': 0.865, 'HandicapId': 1,
        })
    return out


def draw_overrides_from_results(obj, gid):
    """真实 GetDrawResults Details → draw_overrides 键值。"""
    out = {}
    for row in (((obj or {}).get('Data') or {}).get('Details') or []):
        pno = row.get('PeriodNo')
        balls = [row.get('Ball%d' % i) for i in range(1, 11) if row.get('Ball%d' % i) is not None]
        if pno and balls:
            out['%s:%s' % (gid, pno)] = [int(x) for x in balls]
    return out


def seed(state_file, bets_file, real_dir=REAL):
    per_game, _freeze, shots, betdata = collect(real_dir)
    st = json.load(open(state_file, encoding='utf-8'))
    # 1. 时间冻结：bet 路由按真实状态自适应——
    #    真实截图开盘时留 15s 余量（本地渲染晚 1-2s 不跨封盘点，倒计时区已遮罩）；
    #    真实截图已封盘时冻结在截图后 5s，保持封盘态。
    def _freeze_for(shot, gid):
        """按真实 GetBetData 响应推断截图时刻的封盘显示，返回本地冻结时间戳。

        真实前端封盘显示取决于倒计时/IsPaused/EnabledStatus（2301 实测 EnabledStatus=2
        且倒计时 31s 时页面已显示“已封盘”）；同属一期的过期响应仍可用倒计时推算，
        跨期响应不可信（可能来自上一期封盘阶段）。
        """
        nearest = None
        for ts, obj in sorted(betdata.get(gid) or []):
            if nearest is None or abs(ts - shot) < abs(nearest[0] - shot):
                nearest = (ts, obj)
        closed = False
        remain = 1.0
        if nearest:
            data = nearest[1].get('Data') or {}
            same_period = _period_at(shot, gid) == str(data.get('PeriodNo') or '')
            if same_period or abs(nearest[0] - shot) <= 8.0:
                try:
                    remain = float(data.get('ActualCloseTime')) - (shot - nearest[0])
                except Exception:
                    remain = 1.0
                try:
                    paused = int(data.get('IsPaused') or 0) == 1
                    enabled = int(data.get('EnabledStatus') if data.get('EnabledStatus') is not None else 1)
                except Exception:
                    paused, enabled = False, 1
                closed = remain <= 0 or paused or enabled != 1
        # 封盘显示：冻结到本地封盘窗口内（倒计时区已遮罩，仅网格封盘态参与比对）；
        # 开盘：仅在临近封盘（<10s 渲染余量）才回退补偿，避免跨进上一期封盘尾段。
        return shot + max(2.0, remain + 2.0) if closed else shot - max(0.0, 10.0 - remain)

    freeze = {}
    for gid in GAME_IDS:
        shot = shots.get((gid, 'bet'))
        if shot:
            freeze[gid] = _freeze_for(shot, gid)
    st['time_freeze_by_game'] = {str(g): float(t) for g, t in freeze.items() if t}
    # 路由级冻结：result 页需要与真实截图时刻同期的开奖列表；wildcard 回落页同理。
    route_freeze = {}
    for (gid, route), ts in shots.items():
        if route in ('result', 'wildcard-bet'):
            if route == 'result':
                # result：真实页面先拉取列表再截图，冻结提前 6s 对齐其滞后一期的边界。
                val = ts - 6.0
                route_freeze['%s:result' % gid] = val
            else:
                # wildcard 回落页按截图时刻的封盘显示判定（遍历末尾可能已封盘）。
                route_freeze['%s:wildcard' % gid] = _freeze_for(ts, gid)
    st['time_freeze_by_game_route'] = route_freeze
    # 6. 真实 DoubleDragons：取长龙截图时刻之前最近的 GetBetData 响应。
    dragons = {}
    for gid in GAME_IDS:
        shot = shots.get((gid, 'doubledragons'))
        if not shot:
            continue
        resp = None
        for ts, obj in sorted(betdata.get(gid) or []):
            if ts <= shot:
                resp = obj
        dd = (((resp or {}).get('Data') or {}).get('DoubleDragons'))
        if isinstance(dd, list) and dd:
            dragons[str(gid)] = dd
    if dragons:
        st['dragon_overrides'] = dragons
    # 2. 开奖号码注入
    ov = st.setdefault('draw_overrides', {})
    n_draw = 0
    for gid, apis in per_game.items():
        obj = (apis.get('GetDrawResults') or (None, None))[1]
        for k, v in draw_overrides_from_results(obj, gid).items():
            ov[k] = v; n_draw += 1
    # 3. 快选启用状态
    qs = st.setdefault('quickselect_enabled', {})
    for gid, apis in per_game.items():
        obj = (apis.get('GetPersonalInfo') or (None, None))[1]
        lst = (((obj or {}).get('Data') or {}).get('MemberQuickSelectList')) or []
        sel = [str(int(x['QuickSelectId'])) for x in lst if x.get('IsSelected') and x.get('QuickSelectId')]
        if sel:
            qs[str(gid)] = sel
        lw = (((obj or {}).get('Data') or {}).get('LimitWaters'))
        if isinstance(obj, dict) and isinstance((obj.get('Data') or {}).get('LimitWaters'), list):
            st.setdefault('personal_info_limit_waters', {})[str(gid)] = (obj.get('Data') or {}).get('LimitWaters')
        if lst:
            st.setdefault('personal_info_quickselect_list', {})[str(gid)] = [
                {'QuickSelectId': x.get('QuickSelectId'), 'Name': x.get('Name'), 'IsSelected': bool(x.get('IsSelected'))}
                for x in lst if x.get('QuickSelectId')]
    # 4. 余额/额度：真实 MemberInfo Credit=500 Balance=500（余额为已结后状态）
    mi = None
    for gid, apis in per_game.items():
        obj = (apis.get('MemberInfo') or (None, None))[1]
        if obj and (obj.get('Data') or {}).get('Balance') is not None:
            mi = obj['Data']; break
    if mi:
        st['balance'] = float(mi.get('Balance'))
        st['credit'] = float(mi.get('Credit'))
    # 5. 注单：合并全部游戏中非空 detail 的真实行，按 BetId 去重
    seen = {}
    for gid, apis in per_game.items():
        obj = (apis.get('GetBetDateDetail') or (None, None))[1]
        for row in transform_bet_rows(obj):
            seen[row['BetId']] = row
    # 清空合成种子，只保留真实注单（本种子脚本专用隔离环境，不影响共享 state）
    json.dump(list(seen.values()), open(bets_file, 'w'), ensure_ascii=False)
    json.dump(st, open(state_file, 'w'), ensure_ascii=False, indent=1)
    return {
        'freeze_games': len(st['time_freeze_by_game']), 'draw_overrides': n_draw,
        'quickselect_games': sorted(qs), 'balance': st.get('balance'), 'real_bets': len(seen),
        'route_freezes': len(route_freeze), 'dragon_games': len(st.get('dragon_overrides') or {}),
    }


if __name__ == '__main__':
    state_file, bets_file = sys.argv[1], sys.argv[2]
    print(json.dumps(seed(state_file, bets_file), ensure_ascii=False))
