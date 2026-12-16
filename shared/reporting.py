# -*- coding: utf-8 -*-
"""代理 shell 报表动态引擎（C2）。金额按 NUMERIC(18,6) 精度复算；无真实非空证据的折扣字段按显式推断实现。"""
import os
import time
import datetime
from decimal import Decimal, ROUND_HALF_UP
import sim

ROOT_ID = 4327465
VIRTUAL_MEMBER_ID = 5000001
VIRTUAL_ACCOUNT = 'huiyuan111'

# 报表可查天数上限（真实站 2026-12-16 实测：公司 45 天 / 一级代理 30 天）。
# 默认值可用 state 的 report_limit_days 或环境变量覆盖，均不需改代码。
REPORT_LIMIT_DAYS = {'company': 45, 'middle': 30}
REPORT_LIMIT_DAYS_MAX = 45
REPORT_LIMIT_DAYS_ENV = {'company': 'DAXIN_REPORT_LIMIT_DAYS_COMPANY',
                         'middle': 'DAXIN_REPORT_LIMIT_DAYS_MIDDLE'}


def money6(v):
    return float(Decimal(str(v or 0)).quantize(Decimal('0.000001'), rounding=ROUND_HALF_UP))


def resp(data):
    return {'Status': 1, 'Data': data}


def qv(query, *names):
    for n in names:
        v = sim._query_value(query, n, None)
        if v not in (None, ''):
            return v
    return ''


def qi(query, names, default=0):
    try:
        return int(float(qv(query, *names) or default))
    except Exception:
        return default


def report_day_key(value):
    parts = str(value or '').strip().replace('/', '-').split('-')
    if len(parts) == 3 and all(str(x).isdigit() for x in parts):
        return '%04d-%02d-%02d' % (int(parts[0]), int(parts[1]), int(parts[2]))
    return str(value or '')


def report_day_display(value):
    day = report_day_key(value)
    parts = day.split('-')
    if len(parts) == 3 and all(str(x).isdigit() for x in parts):
        return '%d-%d-%d' % (int(parts[0]), int(parts[1]), int(parts[2]))
    return str(value or '')


def _limit_days_value(raw, default):
    try:
        days = int(float(raw))
    except (TypeError, ValueError):
        return default
    return min(days, REPORT_LIMIT_DAYS_MAX) if days >= 1 else default


def report_limit_days(role):
    """按角色返回可查天数：公司 45、中间商 30（与 Go reportDays 同口径）。"""
    role = 'middle' if role == 'middle' else 'company'
    days = REPORT_LIMIT_DAYS[role]
    try:
        stored = sim._state().get('report_limit_days')
    except Exception:
        stored = None
    if isinstance(stored, dict):
        days = _limit_days_value(stored.get(role), days)
    return _limit_days_value(os.environ.get(REPORT_LIMIT_DAYS_ENV[role]), days)


def report_role(row):
    """公司根账号（无上级）为公司视角，其余为中间商视角。"""
    return 'company' if int((row or {}).get('ParentId') or 0) == 0 else 'middle'


def viewer_role(query=None):
    viewer_id = qi(query or {}, ('_local_memberid',), ROOT_ID)
    row = next((r for r in sim._agent_account_rows() if int(r.get('MemberId') or 0) == viewer_id), None)
    if row is None:
        return 'company' if viewer_id == ROOT_ID else 'middle'
    return report_role(row)


def limit_error(query, chain):
    """区间超过本角色上限时由服务端拒绝，文案与 Go checkRange 一致；否则返回 None。"""
    start = report_day_key(qv(query, 'startDate', 'start'))
    end = report_day_key(qv(query, 'endDate', 'end') or start)
    if not start or not end:
        return None
    try:
        days = (datetime.date(*map(int, end.split('-'))) - datetime.date(*map(int, start.split('-')))).days + 1
    except Exception:
        return None
    limit = report_limit_days(report_role(chain[-1]))
    if days > limit:
        # 厂商客户端 G.get 只处理 Status 2/3/5/8/500；Status 0 落到 success 分支，
        # 模板拿不到 Data 就渲染成 {Template Error}。真实业务错误抓包形状为
        # {"Data": "<文案>", "Status": 2}（capture-evidence 代理端 2001/2300 样本），客户端弹层展示。
        return {'Status': 2, 'Data': '查询天数超过上限（%d 天）' % limit}
    return None


def games():
    return [{'GameId': gid, 'GameName': name, 'BalanceGroup': 1}
            for gid, name in sorted(sim.catalog_games().items())]


def selected_games(query):
    available = sim.catalog_games()
    out = []
    for part in str(qv(query, 'gameIds', 'GameIds') or '').split(','):
        try:
            gid = int(part)
            if gid in available and gid not in out:
                out.append(gid)
        except ValueError:
            pass
    return out or sorted(available)


def share_rate():
    st = sim._state(); fin = st.get('finance') if isinstance(st.get('finance'), dict) else {}
    for key in ('report_share_rate', 'stat_share_rate'):
        try:
            v = float(fin.get(key))
            if 0 <= v <= 1:
                return v
        except Exception:
            pass
    return 0.9


def discount_rate(row):
    try:
        gid = int(row.get('GameId') or sim.GAME_ID); bn = int(row.get('BetNo') or 0)
    except Exception:
        return 0.0
    ms = sim._member_settings_store()
    mid = str(row.get('MemberId') or VIRTUAL_MEMBER_ID)
    mt = 0
    try:
        mt = int((next((x for x in sim._stat_game_odds(gid) if int(x.get('BetNo') or 0) == bn), {}) or {}).get('MarketTypeId') or 0)
    except Exception:
        pass
    for item in ms.get('hold_money_discount', {}).get(mid, {}).get(str(gid), []):
        if int(item.get('MarketTypeId') or 0) == mt:
            try: return float(item.get('DiscountRate') or 0)
            except Exception: return 0.0
    return 0.0


def bet_rows(query):
    sim.settle_due_bets()
    start = report_day_key(qv(query, 'startDate', 'start') or '')
    end = report_day_key(qv(query, 'endDate', 'end') or start)
    period = str(qv(query, 'periodNo') or '0')
    settle = qi(query, ('settleStatus',), 1)
    gids = set(selected_games(query))
    out = []
    for raw in sim._bets():
        b = sim._decorate_bet_row(raw)
        day = report_day_key(str(b.get('BetTime') or '')[:10])
        try: gid = int(b.get('GameId') or sim.GAME_ID)
        except Exception: continue
        if start and day < start: continue
        if end and day > end: continue
        if gid not in gids: continue
        if period not in ('', '0') and str(b.get('PeriodNo') or '') != period: continue
        if int(b.get('SettleStatus') or 0) != settle: continue
        out.append(b)
    out.sort(key=lambda x: (str(x.get('BetTime') or ''), int(x.get('BetId') or 0)), reverse=True)
    return out


def money_parts(row):
    money = sim._bet_effective_money(row)
    odds = float(row.get('Odds') or 0)
    if int(row.get('SettleStatus') or 0) == 1:
        result = float(row.get('MemberProfitMoney') or 0)
    else:
        result = round(money * (odds - 1), 6) if odds else 0.0
    water_rate = sim._bet_water_rate(row)
    water = money6(money * water_rate / 100.0)
    return money, odds, result, water_rate, water, round(result + water, 6)


def agg(rows):
    a = {'BetCount': 0, 'MemberCount': 0, 'BetMoney': 0.0, 'MemberResultMoney': 0.0, 'MemberWaterMoney': 0.0,
         'MemberProfitMoney': 0.0, 'MemberDiscountMoney': 0.0, 'YourDiscountMoney': 0.0, 'EarnHoldMoney': 0.0}
    accounts = set()
    for b in rows:
        money, odds, result, wr, water, profit = money_parts(b)
        dr = discount_rate(b); dm = money6(money * dr / 100.0); yd = money6(dm * share_rate())
        a['BetCount'] += 1; accounts.add(b.get('Account') or VIRTUAL_ACCOUNT)
        a['BetMoney'] += money; a['MemberResultMoney'] += result; a['MemberWaterMoney'] += water; a['MemberProfitMoney'] += profit
        a['MemberDiscountMoney'] += dm; a['YourDiscountMoney'] += yd; a['EarnHoldMoney'] += dm - yd
    a['MemberCount'] = len(accounts)
    for k in list(a):
        if k not in ('BetCount', 'MemberCount'):
            a[k] = sim._round_money(a[k])
    return a


def account_chain(accounts, target_id, viewer_id):
    chain = []
    seen = set()
    while target_id in accounts and target_id not in seen:
        seen.add(target_id)
        row = accounts[target_id]
        chain.append(row)
        if target_id == viewer_id:
            return chain[::-1]
        target_id = int(row.get('ParentId') or 0)
    return []


def report_scope(query):
    accounts = {int(row['MemberId']): row for row in sim._agent_account_rows()}
    viewer_id = qi(query, ('_local_memberid',), ROOT_ID)
    target_id = qi(query, ('parentid',), 0) or viewer_id
    chain = account_chain(accounts, target_id, viewer_id)
    if not chain:
        return [], []
    members_by_name = {}
    for mid, row in accounts.items():
        if row['MemberLevel'] != 11:
            continue
        for name in (row.get('Account'), row.get('CustomAccount')):
            if name and members_by_name.setdefault(name, mid) != mid:
                members_by_name[name] = 0  # Ambiguous legacy records cannot identify an owner.
    scoped = []
    for bet in bet_rows(query):
        member_id = int(bet.get('MemberId') or 0) or members_by_name.get(bet.get('Account') or VIRTUAL_ACCOUNT, 0)
        member_chain = account_chain(accounts, member_id, target_id)
        if member_chain and member_chain[-1]['MemberLevel'] == 11:
            # Keep the stored ID (or absence) for legacy discount lookup.
            scoped.append((member_chain, dict(bet, Account=member_chain[-1]['Account'])))
    return chain, scoped


def path_info(query, name, chain, view):
    nodes = []
    for i, row in enumerate(chain):
        last = i == len(chain) - 1
        child_type = 0 if i == 0 else 1
        if view == 'detail' and row['MemberLevel'] == 11:
            child_type = 6
        elif view == 'detail' and 0 < i == len(chain) - 2:
            child_type = 2
        is_link = not last or child_type == 6 or (view == 'summary' and qi(query, ('childtype',), 0) == 2)
        nodes.append({'IsLink': int(is_link), 'NodeName': row['Account'],
                      'NodeId': row['MemberId'], 'NodeLevel': row['MemberLevel'],
                      'ReportType': qi(query, ('reportType',), 0), 'ChildType': child_type})
    return {'ReportName': name, 'NodeList': nodes}


def report_page(query, rows, keys):
    size = max(1, qi(query, ('pagesize', 'pageSize'), 100))
    page = max(1, qi(query, ('pageindex', 'pageIndex'), 1))
    start = (page - 1) * size
    data = rows[start:start + size]
    if data:
        for kind, source in (('subtotal', data), ('total', rows)):
            totals = {k: sim._round_money(sum(float(row.get(k) or 0) for row in source)) for k in keys}
            data.append(dict(totals, _total_kind=kind))
    return {'DataList': data, 'RecordCount': len(rows), 'PageSize': size,
            'PageIndex': page if rows else 0, 'PageCount': (len(rows) + size - 1) // size}


def summary(query, discount=False):
    chain, scoped = report_scope(query)
    if not chain:
        return {'Status': 0, 'Message': '无权查看该账号的报表'}
    err = limit_error(query, chain)
    if err:
        return err
    target = chain[-1]
    child_type = qi(query, ('childtype',), 0)
    groups = {}
    for member_chain, bet in scoped:
        if len(member_chain) < 2:
            continue
        # The line aggregate includes nested branches, so its member list must too.
        if child_type == 1:
            child = target
        elif child_type == 2:
            child = member_chain[-1]
        else:
            child = member_chain[1]
        groups.setdefault(child['MemberId'], (child, []))[1].append(bet)
    data_rows = []
    child_level = min((child['MemberLevel'] for child, _ in groups.values()), default=11)
    if child_type == 1:
        child_level = 11
    for child, rows in sorted(groups.values(), key=lambda group: (group[0]['MemberLevel'], group[0]['MemberId'])):
        a = agg(rows)
        level = 11 if child_type == 1 else child['MemberLevel']
        row_type = 2 if child_type == 1 else (6 if level == 11 else 1)
        account = child['Account'] + ('[会员]' if row_type == 2 else '')
        hold = round(a['BetMoney'] * share_rate(), 6); pp = round(-a['MemberResultMoney'] * share_rate(), 6); wd = round(a['MemberWaterMoney'] * share_rate(), 6)
        row = {'NodeId': child['MemberId'], 'NodeLevel': level, 'NodeName': account, 'ChildId': child['MemberId'],
               'ChildType': row_type, 'ChildLevel': level, 'ChildAccount': account,
               'ChildNickname': child.get('Nickname', ''), 'IsLink': True,
               'MemberCount': a['MemberCount'], 'BetCount': a['BetCount'], 'BetMoney': a['BetMoney'],
               'MemberDiscountMoney': a['MemberDiscountMoney'], 'ChildDiscountMoneyTurnOver': a['YourDiscountMoney'],
               'ChildHoldMoney': hold, 'ChildHoldMoneyTurnOver': hold, 'ChildHoldMoneyTurnOverRate': share_rate() * 100,
               'ChildProfitMoney': pp, 'ChildProfitMoneyTurnOver': pp, 'ParentHoldMoney': hold,
               'ParentHoldMoneyRate': share_rate() * 100, 'ParentHoldMoneyTurnOver': hold, 'ParentProfitMoney': pp,
               'ParentProfitMoneyRate': round(pp * 100.0 / a['BetMoney'], 2) if a['BetMoney'] else 0,
               'ParentProfitMoneyFix': pp, 'ParentProfitMoneyTurnOver': pp, 'ParentTotalProfitMoney': pp,
               'ParentCrossHoldMoney': 0, 'ParentCrossHoldProfit': 0, 'ParentCrossHoldRate': 0,
               'ParentDiffWaterMoney': wd, 'ParentOddsDiffMoney': 0,
               'MemberProfitMoney': a['MemberProfitMoney'], 'MemberResultMoney': a['MemberResultMoney'], 'MemberWaterMoney': a['MemberWaterMoney'],
               'ActualHoldRateHoldMoney': hold, 'ActualHoldRateHoldRate': share_rate() * 100, 'ActualHoldRateProfitMoney': pp,
               'EarnOddsDiffMoney': 0, 'TradingBackendOddsDiffMoney': 0, 'SelfSellAward': 0, 'SelfSellEarnWater': 0,
               'YourDiscountMoney': a['YourDiscountMoney'], 'EarnHoldMoney': a['EarnHoldMoney']}
        if discount:
            row.update({'ChildRateTurnOver': round(a['MemberDiscountMoney'] * 100.0 / a['BetMoney'], 2) if a['BetMoney'] else 0,
                        'ChildRateTurnOverRate': round(a['MemberDiscountMoney'] * 100.0 / a['BetMoney'], 2) if a['BetMoney'] else 0,
                        'CompanyDiscountRateTurnOver': round(a['YourDiscountMoney'] * 100.0 / a['MemberDiscountMoney'], 2) if a['MemberDiscountMoney'] else 0})
        data_rows.append(row)
    keys = ('BetMoney','MemberDiscountMoney','ChildDiscountMoneyTurnOver','ChildHoldMoney','ChildHoldMoneyTurnOver','ChildProfitMoney','ChildProfitMoneyTurnOver','ParentHoldMoney','ParentHoldMoneyTurnOver','ParentProfitMoney','ParentProfitMoneyTurnOver','ParentTotalProfitMoney','ParentDiffWaterMoney','MemberProfitMoney','MemberResultMoney','MemberWaterMoney','ActualHoldRateHoldMoney','ActualHoldRateProfitMoney','YourDiscountMoney','EarnHoldMoney')
    return resp({'PathInfo': path_info(query, '退水报表' if discount else '报表', chain, 'summary'),
                 **report_page(query, data_rows, ('BetCount', 'MemberCount', *keys)),
                 'ParentLevel': target['MemberLevel'], 'ChildLevel': child_level,
                 'ViewDetail': 1, 'IsAllowOverOdds': 0, 'IsOddsDiff': 1, 'LevelPath': None})


def member_summary(query, discount=False):
    chain, scoped = report_scope(query)
    if not chain:
        return {'Status': 0, 'Message': '无权查看该账号的报表'}
    err = limit_error(query, chain)
    if err:
        return err
    rows = [bet for _, bet in scoped]
    by = {}
    for b in rows: by.setdefault(str(b.get('BetTime') or '')[:10], []).append(b)
    data = []
    for day in sorted(by, reverse=True):
        a = agg(by[day])
        periods = []
        for bet in by[day]:
            try:
                period = int(str(bet.get('PeriodNo') or 0))
            except Exception:
                period = 0
            if period:
                periods.append(period)
        data.append({'ReportDay': report_day_display(day), 'PeriodNo': min(periods) if periods else 0,
                     'ChildType': 5, 'BetCount': a['BetCount'], 'BetMoney': a['BetMoney'],
                     'MemberResultMoney': a['MemberResultMoney'], 'MemberWaterMoney': a['MemberWaterMoney'],
                     'MemberProfitMoney': a['MemberProfitMoney'], 'MemberDiscountMoney': a['MemberDiscountMoney']})
    keys = ('BetCount','BetMoney','MemberResultMoney','MemberWaterMoney','MemberProfitMoney','MemberDiscountMoney')
    page = report_page(query, data, keys)
    for row in page['DataList']:
        row.setdefault('PeriodNo', 0)
    return resp({'PathInfo': path_info(query, '会员退水汇总' if discount else '会员汇总', chain, 'daily'),
                 **page, 'ChildLevel': 11, 'NodeLevel': 11})


LEDGER_MONEY_KEYS = ('BetCount', 'BetMoney', 'MemberResultMoney', 'MemberWaterMoney', 'MemberProfitMoney',
                     'ChildHoldMoney', 'ChildProfitMoney', 'ChildHoldMoneyTurnOver',
                     'ChildProfitMoneyTurnOver', 'ParentHoldMoney', 'ParentHoldMoneyTurnOver',
                     'ParentDiffWaterMoney', 'ParentSellRewardMoney', 'ParentSellWaterMoney',
                     'ParentProfitMoney', 'ParentOddsDiffMoney', 'ParentProfitMoneyTurnOver',
                     'ParentTotalProfitMoney')


def ledger_row(name, rows, category_id):
    a = agg(rows)
    rate = share_rate()
    hold = round(a['BetMoney'] * rate, 2)
    profit = round(-a['MemberResultMoney'] * rate, 2)
    water = round(a['MemberWaterMoney'] * rate, 2)
    return {
        'NodeId': category_id, 'NodeLevel': 1, 'NodeName': name, 'CategoryName': name,
        'MarketCategoryId': category_id, 'BetNo': 0, 'LedgerLargerId': 0, 'GameId': 0,
        'ChildType': 1, 'IsLink': True, 'IsLastLayer': False,
        'BetCount': a['BetCount'], 'BetMoney': a['BetMoney'], 'MemberResultMoney': a['MemberResultMoney'],
        'MemberWaterMoney': a['MemberWaterMoney'], 'MemberProfitMoney': a['MemberProfitMoney'],
        'ChildHoldMoney': hold, 'ChildProfitMoney': profit,
        'ChildHoldMoneyTurnOver': hold, 'ChildHoldMoneyTurnOverRate': rate,
        'ChildProfitMoneyTurnOver': profit,
        'ParentHoldMoneyRate': rate, 'ParentHoldMoney': hold,
        'ParentHoldMoneyTurnOver': hold, 'ParentDiffWaterMoney': water,
        'ParentSellRewardMoney': 0.0, 'ParentSellWaterMoney': 0.0,
        'ParentProfitMoney': profit, 'ParentOddsDiffMoney': 0.0,
        'ParentProfitMoneyTurnOver': profit, 'ParentTotalProfitMoney': profit,
    }


def ledger(query):
    """分类账（/Report/GetLedgerSummary）：按玩法分类聚合，区间按角色上限校验。

    真实响应体无存档证据（docs/daxin-map/schema-evidence-gaps.json 标 no_real_api_evidence，
    本地 mock 为 8 行演示数据）；字段按厂商模板 Htmls/Report/Ledger/list.html 与同族 summary
    金额口径推导，仅 reportType=1（分类账）建模。大项分类/更大层级视图无样本，返回空表而不是伪造行。
    """
    chain, scoped = report_scope(query)
    if not chain:
        return {'Status': 0, 'Message': '无权查看该账号的报表'}
    err = limit_error(query, chain)
    if err:
        return err
    target = chain[-1]
    current_level = int(target['MemberLevel'])
    data = {'DataList': [], 'PathInfo': path_info(query, '分类账', chain, 'summary'),
            'CurrentLevel': current_level, 'NodeLevel': int(chain[0]['MemberLevel']),
            'ChildLevel': min((c[-1]['MemberLevel'] for c, _ in scoped), default=11),
            'PageIndex': 0, 'PageSize': max(1, qi(query, ('pagesize', 'pageSize'), 100)), 'PageCount': 0,
            'RecordCount': 0}
    if qi(query, ('reportType',), 1) != 1 or qi(query, ('ledgerlargerid',), 0):
        return resp(data)
    groups = {}
    for _, bet in scoped:
        groups.setdefault(sim._profit_category(bet), []).append(bet)
    rows = [ledger_row(name, groups[name], i + 1) for i, name in enumerate(sorted(groups))]
    if not rows:
        return resp(data)
    page = report_page(query, rows, LEDGER_MONEY_KEYS)
    page.update({'PathInfo': data['PathInfo'], 'CurrentLevel': current_level,
                 'NodeLevel': data['NodeLevel'], 'ChildLevel': data['ChildLevel']})
    return resp(page)


def detail_row(b):
    money, odds, result, wr, water, profit = money_parts(b)
    sh = share_rate(); dr = discount_rate(b); dm = money6(money * dr / 100.0); yd = money6(dm * sh)
    gid = int(b.get('GameId') or sim.GAME_ID)
    return {'BetId': int(b.get('BetId') or 0), 'SerialNo': b.get('SerialNo') or b.get('BetId'), 'BetTime': b.get('BetTime'),
            'PeriodNo': int(b.get('PeriodNo') or 0) if str(b.get('PeriodNo') or '').isdigit() else b.get('PeriodNo'),
            'GameId': gid, 'GameName': b.get('GameName') or sim.game_config(gid)['GameName'],
            'BetNo': int(b.get('BetNo') or 0) if str(b.get('BetNo') or '').isdigit() else b.get('BetNo'),
            'BetNoName': b.get('BetNoName') or b.get('BetNoFullName'), 'BetNoFullName': b.get('BetNoFullName') or b.get('BetNoName'),
            'CategoryName': (b.get('BetNoFullName') or '').split(' ')[0], 'HandicapId': int(b.get('HandicapId') or 1), 'HandicapName': 'A盘',
            'BetMoney': sim._round_money(money), 'Odds': odds, 'ReturnWaterRate': wr, 'MemberWaterRate': wr / 100.0,
            'MemberResultMoney': sim._round_money(result), 'MemberWaterMoney': water, 'MemberProfitMoney': profit,
            'YourResultResultMoney': round(-result * sh, 6), 'YourResultWaterMoney': money6(water * sh),
            'ResultStatus': b.get('ResultStatus') or '-', 'SettleStatus': int(b.get('SettleStatus') or 0), 'IsCancel': 1 if b.get('IsCancel') else 0,
            'BetWay': int(b.get('BetWay') or 0), 'PackageCount': int(b.get('PackageCount') or 0), 'Account': b.get('Account') or VIRTUAL_ACCOUNT,
            'Parents': [{'Id': 1, 'HoldRate': sh * 100, 'WaterRate': wr, 'Odds': odds}],
            'MemberDiscountRate': dr, 'MemberDiscountMoney': dm, 'YourDiscountMoney': yd, 'EarnHoldMoney': round(dm - yd, 6)}


def detail(query, discount=False):
    chain, scoped = report_scope(query)
    if not chain:
        return {'Status': 0, 'Message': '无权查看该账号的报表'}
    err = limit_error(query, chain)
    if err:
        return err
    cur = max(0, qi(query, ('gameId', 'GameId'), 0))
    rows = [detail_row(bet) for _, bet in scoped
            if not cur or int(bet.get('GameId') or sim.GAME_ID) == cur]
    keys = ('BetMoney','MemberResultMoney','MemberWaterMoney','MemberProfitMoney','YourResultResultMoney','YourResultWaterMoney','MemberDiscountMoney','YourDiscountMoney','EarnHoldMoney')
    page = report_page(query, rows, keys)
    if page['DataList']:
        for x in page['DataList'][-2:]:
            x.update({'BetId': 0, 'BetTime': '', 'PeriodNo': '', 'GameName': '', 'BetNoName': '', 'HandicapId': None,
                      'Parents': [], 'IsCancel': 0, 'ResultStatus': '', 'MemberWaterRate': 0, 'MemberDiscountRate': 0})
    sel = selected_games(query)
    gl = [{'GameId': 0, 'GameName': '全部'}] + [{'GameId': g, 'GameName': sim.GAME_CONFIGS[g]['GameName']} for g in sel]
    return resp({'PathInfo': path_info(query, '退水明细' if discount else '报表明细', chain, 'detail'), 'GameList': gl, 'CurrentGameId': cur,
                 **page, 'Details': page['DataList'], 'ChildLevel': 11, 'NodeLevel': 11,
                 'LevelLow': 2, 'LevelHigh': 2})


def limit_days(query=None):
    # 真实证据（2026-12 抓取）：Last3Months 为最近三个已完结月份，升序，格式 yyyy/MM。
    now = datetime.datetime.now()
    months = []
    y, m = now.year, now.month
    for _ in range(3):
        m -= 1
        if m == 0:
            m = 12; y -= 1
        months.append('%d/%02d' % (y, m))
    months.reverse()
    return resp({'LimitDays': report_limit_days(viewer_role(query)), 'Games': games(), 'Last3Months': months,
                 'IsTradingBackendFieldsVisible': False, 'IsEnabledOddsRecudeFieldsVisible': False,
                 'IsAllowHoldMoneyDiscountReport': False, 'IsTradingBackendCompany': False,
                 'EnabledProfitReportStatus': 0})


def period_data(query):
    gid = qi(query, ('gameId', 'GameId'), sim.GAME_ID); day = str(qv(query, 'endDate', 'end') or time.strftime('%Y-%m-%d'))
    return resp([{'Period': str(x.get('PeriodNo') or ''), 'EventName': str(x.get('PeriodNo') or '')}
                 for x in sim._bets() if int(x.get('GameId') or 0) == gid and str(x.get('BetTime') or '')[:10] == day])
