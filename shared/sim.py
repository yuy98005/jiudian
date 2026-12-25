# -*- coding: utf-8 -*-
"""
三端共享仿真引擎 —— 让 mock 平台"活"起来
期号滚动 / 自动开奖 / 赔率基线 / 注单流水 / 余额记账
三端 server 各自 import 本模块；全局一致性靠"期号种子确定性伪随机"，
只有注单/余额/开闭盘状态走共享文件。
"""
import json, os, time, random, threading, datetime, hashlib, re, ipaddress, io
import math
import hmac
import http.client
import urllib.parse
from contextvars import ContextVar
from functools import lru_cache
try:
    from urllib.parse import unquote
except ImportError:
    from urllib import unquote
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding

BASE = os.path.dirname(os.path.abspath(__file__))
import sim_isolation
import entry_security
STATE_FILE, BETS_FILE, STATE_ISOLATED = sim_isolation.default_state_paths()
SHARED_STATE_FILE = sim_isolation.SHARED_STATE_FILE
SHARED_BETS_FILE = sim_isolation.SHARED_BETS_FILE
BASE_ODDS_FILE = os.path.join(BASE, 'base_odds.json')

DAY_START_HOUR = 0          # 每天 0 点起算
GAME_ID = 2001
GAME_NAME = '英国赛车'

# 会员端真实启用游戏清单（来自会员 shell 抓取）。
# implemented=True 表示当前已有对应游戏类型的真实前端模板；其它类型先建数据模型，
# 不用赛车模板冒充，待补抓对应游戏域原始页后再开放。
GAME_CONFIGS = {
    2001: {'GameId': 2001, 'GameName': '英国赛车', 'GameType': 1, 'GameTypeName': '赛车', 'PeriodSeconds': 180, 'OpenPhase': 70, 'CloseBeforeDraw': 27, 'PeriodDigits': 3, 'PeriodsPerDay': 480, 'BusinessDayPeriods': 380, 'implemented': True},
    2002: {'GameId': 2002, 'GameName': '英国极速赛车', 'GameType': 1, 'GameTypeName': '赛车', 'PeriodSeconds': 75, 'OpenPhase': -15, 'CloseBeforeDraw': 16, 'PeriodDigits': 4, 'PeriodsPerDay': 1152, 'BusinessDayPeriods': 912, 'implemented': True},
    2003: {'GameId': 2003, 'GameName': '英国飞艇', 'GameType': 1, 'GameTypeName': '赛车', 'PeriodSeconds': 300, 'OpenPhase': 190, 'CloseBeforeDraw': 75, 'PeriodDigits': 3, 'PeriodsPerDay': 288, 'BusinessDayPeriods': 229, 'implemented': True},
    2102: {'GameId': 2102, 'GameName': '英国时时彩', 'GameType': 2, 'GameTypeName': '时时彩', 'PeriodSeconds': 180, 'OpenPhase': 10, 'CloseBeforeDraw': 27, 'PeriodDigits': 3, 'PeriodsPerDay': 480, 'BusinessDayPeriods': 380, 'implemented': True},
    2103: {'GameId': 2103, 'GameName': '英国极速时时彩', 'GameType': 2, 'GameTypeName': '时时彩', 'PeriodSeconds': 75, 'OpenPhase': -45, 'CloseBeforeDraw': 16, 'PeriodDigits': 4, 'PeriodsPerDay': 1152, 'BusinessDayPeriods': 912, 'implemented': True},
    2202: {'GameId': 2202, 'GameName': '英国快乐彩', 'GameType': 3, 'GameTypeName': '快乐彩', 'PeriodSeconds': 180, 'OpenPhase': 10, 'CloseBeforeDraw': 35, 'PeriodDigits': 3, 'PeriodsPerDay': 480, 'BusinessDayPeriods': 380, 'implemented': True},
    2203: {'GameId': 2203, 'GameName': '英国极速快乐彩', 'GameType': 3, 'GameTypeName': '快乐彩', 'PeriodSeconds': 75, 'OpenPhase': -45, 'CloseBeforeDraw': 22, 'PeriodDigits': 4, 'PeriodsPerDay': 1152, 'BusinessDayPeriods': 912, 'implemented': True},
    2300: {'GameId': 2300, 'GameName': '英国快三', 'GameType': 4, 'GameTypeName': '快三', 'PeriodSeconds': 180, 'OpenPhase': 10, 'CloseBeforeDraw': 35, 'PeriodDigits': 3, 'PeriodsPerDay': 480, 'BusinessDayPeriods': 380, 'implemented': True},
    2301: {'GameId': 2301, 'GameName': '英国极速快三', 'GameType': 4, 'GameTypeName': '快三', 'PeriodSeconds': 75, 'OpenPhase': -45, 'CloseBeforeDraw': 22, 'PeriodDigits': 4, 'PeriodsPerDay': 1152, 'BusinessDayPeriods': 912, 'implemented': True},
}
# 兼容旧常量：未传 game_id 时仍按 2001/英国赛车处理，避免破坏既有测试与后台 monitor。
PERIOD_SECONDS = GAME_CONFIGS[GAME_ID]['PeriodSeconds']
CLOSE_BEFORE_DRAW = GAME_CONFIGS[GAME_ID]['CloseBeforeDraw']

# 开奖结果列表的真实营业首条期号索引（由既有 2026-12-07 真实响应逐游戏核对）。
RESULT_OPENING_INDEX = {
    2001: 181, 2002: 434, 2003: 108,
    2102: 181, 2103: 433,
    2202: 181, 2203: 434,
    2300: 181, 2301: 433,
}

_lock = threading.RLock()


def game_config(game_id=None):
    try:
        gid = int(game_id or GAME_ID)
    except Exception:
        gid = GAME_ID
    return dict(GAME_CONFIGS.get(gid, GAME_CONFIGS[GAME_ID]))


def game_id_from_sources(*sources):
    for src in sources:
        if not src:
            continue
        for key in ('GameId', 'gameid', 'gameId'):
            v = src.get(key) if isinstance(src, dict) else None
            if isinstance(v, list):
                v = v[0] if v else None
            if v not in (None, ''):
                try:
                    gid = int(v)
                    if gid in GAME_CONFIGS:
                        return gid
                except Exception:
                    pass
    return GAME_ID

# ---------- 基础读写 ----------
def _load_json(fp, default):
    try:
        with io.open(fp, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return default

def _save_json(fp, obj):
    tmp = fp + '.%s.%s.tmp' % (os.getpid(), threading.get_ident())
    with io.open(tmp, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False)
    if hasattr(os, 'replace'):
        os.replace(tmp, fp)
    else:
        os.rename(tmp, fp)

def _configured_credit(row, default=None):
    for key in ('Credit', 'Amount'):
        value = row.get(key)
        if value not in (None, ''):
            return value
    return default


def _credit_daily_reset(s):
    """信用模式每日重置（用户定案 2026-12-09）：跨自然日首次访问时，
    信用模式(MoneyType=1)账户 Balance 重置为配置额度；现金模式(MoneyType=2)不重置。
    首次无 credit_reset_day 字段时只初始化日期、不重置（避免污染既有余额/测试种子）。"""
    today = time.strftime('%Y%m%d')
    last = s.get('credit_reset_day')
    if last is None:
        s['credit_reset_day'] = today
        _save_json(STATE_FILE, s)
        return s
    if last == today:
        return s
    audits = []
    account_rows = s.get('agent_accounts') or []
    for row in account_rows:
        if int(row.get('MoneyType') or 1) == 1:
            # Go 管辖账户短路：余额事实源在 PostgreSQL，sim 不重置该行
            # （下级配置额度合计仍按配置值算，不受跳过影响）。
            if not _sim_manages_account(row.get('Account')):
                continue
            before = float(row.get('Balance') or 0)
            try:
                row_id = int(row.get('MemberId') or 0)
            except Exception:
                row_id = 0
            child_credit = sum(
                float(_configured_credit(child, 0) or 0)
                for child in account_rows
                if int(child.get('ParentId') or 0) == row_id and row_id
            )
            after = float(_configured_credit(row, 100000.0)) - child_credit
            row['Balance'] = after
            if before != after and row.get('MemberId'):
                audits.append({
                    'MemberId': int(row['MemberId']), 'GameId': 0,
                    'Description': '信用额度日重置',
                    'BeforeDescription': '余额 %s' % _json_money(before),
                    'AfterDescription': '余额 %s' % _json_money(after),
                    'OperatorAccount': 'system', 'OperatorLevel': 0,
                    'CreatedIp': '', 'CreatedTime': _audit_now(),
                })
    _credit_prepend_audits(s, audits)
    s['credit_reset_day'] = today
    _save_json(STATE_FILE, s)
    return s


def _credit_prepend_audits(s, audits):
    if audits:
        # Persist with balances; _audit_append would re-enter _state().
        rows = _audit_rows_from_state(s, 'member_manage_logs')
        last_id = max((int(r.get('Id') or 0) for r in rows), default=0)
        for i, audit in enumerate(audits, start=1):
            audit['Id'] = last_id + i
        s['member_manage_logs'] = (audits[::-1] + rows)[:1000]


def _credit_shanghai_now():
    return datetime.datetime.now(datetime.timezone.utc).astimezone(
        datetime.timezone(datetime.timedelta(hours=8)))


def _credit_apply_next_day(s, now):
    if now.hour < 6:
        return s
    today = now.date().isoformat()
    rows = s.get('agent_accounts') or []
    due = [row for row in rows if row.get('IsNextDayAmountEnabled') is True
           and row.get('NextDayAmountDate') == today and row.get('MemberId')]
    if not due:
        return s
    accounts = {int(row['MemberId']): row for row in rows
                if row.get('MemberId')}
    audits = []

    def audit(row, label, before, after, ref):
        audits.append({
            'MemberId': int(row['MemberId']), 'GameId': 0, 'Description': label,
            'BeforeDescription': before, 'AfterDescription': after,
            'OperatorAccount': 'system', 'OperatorLevel': 0, 'CreatedIp': '',
            'CreatedTime': now.strftime('%Y-%m-%d %H:%M:%S'), 'RefId': ref,
        })

    for row in due:
        if (int(row.get('MoneyType') or 1) != 1 or int(row.get('MemberLevel') or 0) != 11
                or _go_credit_setting_required(row) or not _sim_manages_account(row.get('Account'))):
            continue
        mid = int(row['MemberId'])
        old_credit = float(_configured_credit(row, 0))
        credit = row['NextDayAmount']
        delta = credit - old_credit
        before = float(row.get('Balance') or 0)
        balance = round(before + delta, 6)
        ref = 'credit-next-day-%s-%s' % (mid, today.replace('-', ''))
        row.update(Amount=credit, Balance=balance, IsNextDayAmountEnabled=False, NextDayAmount=None)
        if 'Credit' in row:
            row['Credit'] = credit
        row.pop('NextDayAmountDate', None)
        audit(row, '次日信用额度生效', '额度 %s / 余额 %s' % (_json_money(old_credit), _json_money(before)),
              '额度 %s / 余额 %s' % (_json_money(credit), _json_money(balance)), ref)
        parent = accounts.get(int(row.get('ParentId') or 0))
        if (delta and parent and int(parent.get('MoneyType') or 1) == 1
                and not _go_credit_setting_required(parent) and _sim_manages_account(parent.get('Account'))):
            parent_before = float(parent.get('Balance') or 0)
            parent['Balance'] = round(parent_before - delta, 6)
            audit(parent, '下级次日信用额度生效', '余额 %s' % _json_money(parent_before),
                  '余额 %s' % _json_money(parent['Balance']), ref)
    if audits:
        _credit_prepend_audits(s, audits)
        _save_json(STATE_FILE, s)
    return s


def _state():
    with _lock:
        s = _load_json(STATE_FILE, None)
        if not s:
            s = {'open': True, 'paused': False, 'balance': 98500.0, 'credit': 100000.0,
                 'adjust': {}}
            _save_json(STATE_FILE, s)
        return _credit_apply_next_day(_credit_daily_reset(s), _credit_shanghai_now())

def _bets():
    return _load_json(BETS_FILE, [])

_BASE_ODDS = None
def base_odds():
    global _BASE_ODDS
    if _BASE_ODDS is None:
        _BASE_ODDS = _load_json(BASE_ODDS_FILE, [])
    return _BASE_ODDS

# ---------- 期号 ----------
BUSINESS_OPEN_HOUR = 9
BUSINESS_CLOSE_HOUR = 4


def is_business_open(ts=None):
    """真实营业约束：09:00（含）至次日 04:00（不含）可投注。"""
    lt = time.localtime(ts or time.time())
    return lt.tm_hour >= BUSINESS_OPEN_HOUR or lt.tm_hour < BUSINESS_CLOSE_HOUR


def _parse_sim_ts(value):
    if isinstance(value, list):
        value = value[0] if value else ''
    if value in (None, ''):
        return None
    try:
        return float(value)
    except Exception:
        pass
    text = str(value).strip()
    for fmt in ('%Y-%m-%d %H:%M:%S', '%Y-%m-%dT%H:%M:%S'):
        try:
            return time.mktime(time.strptime(text, fmt))
        except Exception:
            pass
    return None


def sim_time_from_sources(*sources):
    """本地仿真测试时间注入；真实前端不会携带该参数，线上默认仍用系统时间。"""
    for src in sources:
        if not isinstance(src, dict):
            continue
        for key in ('_sim_ts', 'sim_ts', 'SimTs'):
            if key in src:
                ts = _parse_sim_ts(src.get(key))
                if ts is not None:
                    return ts
    return None


def periods_per_day(cfg):
    seconds = int(cfg['PeriodSeconds'])
    return int(cfg.get('PeriodsPerDay') or int(86400 // seconds))


def format_period_no(day_start, idx, digits):
    return ('%s%0' + str(digits) + 'd') % (time.strftime('%Y%m%d', time.localtime(day_start)), int(idx))


def _sim_now(game_id=None, context=None):
    """仿真时钟：默认真实 time.time()；state 注入 time_freeze_by_game/time_freeze_ts/
    time_offset_seconds 时按注入值走，用于把本地视觉/业务状态冻结到真实取证时刻。

    context 为路由族（result/wildcard 等）：优先用 time_freeze_by_game_route['<gid>:<ctx>']，
    因为同一游戏不同路由在真实站的截图时刻不同（极速游戏周期短，状态会翻转）。
    """
    try:
        st = _state()
        if game_id is not None and context:
            v = (st.get('time_freeze_by_game_route') or {}).get('%s:%s' % (game_id, context))
            if v:
                return float(v)
        if game_id is not None:
            v = (st.get('time_freeze_by_game') or {}).get(str(game_id))
            if v:
                return float(v)
        v = st.get('time_freeze_ts')
        if v:
            return float(v)
        off = st.get('time_offset_seconds')
        if off:
            return time.time() + float(off)
    except Exception:
        pass
    return time.time()


def period_info(ts=None, game_id=None):
    """返回指定游戏当前期信息：期号/开奖时间/封盘剩余/开奖剩余/上一期。"""
    cfg = game_config(game_id)
    seconds = int(cfg['PeriodSeconds'])
    close_before = int(cfg['CloseBeforeDraw'])
    open_phase = int(cfg.get('OpenPhase', 0))
    digits = int(cfg.get('PeriodDigits', 3))
    per_day = periods_per_day(cfg)
    ts = ts or _sim_now(game_id)
    lt = time.localtime(ts)
    day_start = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, DAY_START_HOUR, 0, 0, 0, 0, -1))
    raw_idx = int((ts - day_start - open_phase) // seconds) + 1
    idx = raw_idx
    period_day_start = day_start
    while idx < 1:
        idx += per_day
        period_day_start -= 86400
    while idx > per_day:
        idx -= per_day
        period_day_start += 86400
    date_str = time.strftime('%Y%m%d', time.localtime(period_day_start))
    period_no = format_period_no(period_day_start, idx, digits)
    period_start = period_day_start + open_phase + (idx - 1) * seconds
    draw_ts = period_start + seconds                   # 开奖时刻=本期结束
    close_ts = draw_ts - close_before                  # 封盘时刻
    close_cd = max(0, int(close_ts - ts))
    draw_cd = max(0, int(draw_ts - ts))
    if idx > 1:
        prev_no = format_period_no(period_day_start, idx - 1, digits)
    else:
        prev_no = format_period_no(period_day_start - 86400, per_day, digits)
    return {
        'period_no': period_no, 'prev_no': prev_no, 'index': idx,
        'close_cd': close_cd, 'draw_cd': draw_cd,
        'draw_ts': draw_ts, 'close_ts': close_ts, 'period_start': period_start,
        'is_closed': ts >= close_ts,
        'game_id': cfg['GameId'], 'game_name': cfg['GameName'], 'game_type': cfg['GameType'],
        'period_day_start': period_day_start, 'raw_index': raw_idx,
    }


def period_no_to_ts(period_no, game_id=None):
    """期号 -> 指定游戏开奖时间戳。"""
    cfg = game_config(game_id)
    date_part, idx = period_no[:8], int(period_no[8:])
    lt = time.strptime(date_part, '%Y%m%d')
    day_start = time.mktime(lt[:3] + (0, 0, 0, 0, 0, -1))
    return day_start + int(cfg.get('OpenPhase', 0)) + idx * int(cfg['PeriodSeconds'])

# ---------- 确定性伪随机 ----------
def _rng(*seed_parts):
    s = '|'.join(str(x) for x in seed_parts)
    h = hashlib.md5(s.encode()).hexdigest()
    return random.Random(int(h[:12], 16))

# ---------- 开奖 ----------
def draw_numbers(period_no, game_id=None):
    """某游戏某期的开奖号码（游戏+期号种子决定，三端一致），球型按真实游戏类型分开。

    本地仿真验收可用 state.draw_overrides['<game>:<period>'] 注入可控号码；
    未注入时仍走确定性伪随机，不破坏三端一致性。
    """
    cfg = game_config(game_id)
    try:
        overrides = (_state().get('draw_overrides') or {})
        raw = overrides.get('%s:%s' % (cfg['GameId'], period_no))
        if isinstance(raw, str):
            raw = [int(x) for x in re.split(r'[,\s]+', raw.strip()) if x]
        if isinstance(raw, list) and raw:
            nums = [int(x) for x in raw]
            expected = {1: 10, 2: 5, 3: 8, 4: 3}.get(int(cfg['GameType']), 5)
            if len(nums) == expected:
                return nums
    except Exception:
        pass
    r = _rng('draw', cfg['GameId'], period_no)
    gt = int(cfg['GameType'])
    if gt == 1:       # 赛车/飞艇：1-10 不重复排列
        nums = list(range(1, 11)); r.shuffle(nums); return nums
    if gt == 2:       # 时时彩：5 个 0-9，可重复
        return [r.randrange(10) for _ in range(5)]
    if gt == 3:       # 快乐彩：1-20 取 8 个不重复
        nums = list(range(1, 21)); r.shuffle(nums); return nums[:8]
    if gt == 4:       # 快三：3 个 1-6 骰子
        return [r.randrange(1, 7) for _ in range(3)]
    return [r.randrange(10) for _ in range(5)]


_GO_DRAW_CACHE = {}
_GO_DRAW_CACHE_TTL = 30


def _go_official_draw(game_id, period_no):
    """从 Go 拉官方开奖号码；失败返回 None，调用方降级本地。

    展示层与结算必须同源：结算已强制 official，若展示仍用本地生成号码，
    用户会看到“开奖结果”和“实际结算”不一致。Go 不可达时（测试/降级）
    回退本地，不阻断仿真。
    """
    key = (int(game_id), str(period_no))
    now = time.time()
    hit = _GO_DRAW_CACHE.get(key)
    if hit and now - hit[0] < _GO_DRAW_CACHE_TTL:
        return hit[1]
    try:
        import urllib.request
        url = (_go_config_base_url() or 'http://127.0.0.1:19000') + '/api/draw/result?game_id=%d&period_no=%s' % (int(game_id), period_no)
        with urllib.request.urlopen(url, timeout=2) as r:
            obj = json.loads(r.read().decode('utf-8'))
        if obj.get('Status') == 1:
            data = obj.get('Data') or {}
            nums = data.get('Numbers')
            if isinstance(nums, list) and nums:
                nums = [int(n) for n in nums]
                _GO_DRAW_CACHE[key] = (now, nums)
                return nums
    except Exception:
        pass
    return None


def draw_info(period_no, game_id=None):
    cfg = game_config(game_id)
    nums = _go_official_draw(cfg['GameId'], period_no) or draw_numbers(period_no, cfg['GameId'])
    gy_sum = (nums[0] + nums[1]) if int(cfg['GameType']) == 1 else sum(nums)   # 赛车冠亚和；其它游戏总和
    draw_ts = period_no_to_ts(period_no, cfg['GameId'])
    return {
        'PeriodNo': period_no,
        'GameId': cfg['GameId'], 'GameName': cfg['GameName'], 'GameType': cfg['GameType'],
        'DrawTime': time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(draw_ts)),
        'Number': ','.join('%02d' % n for n in nums),
        'numbers': nums,
        'SumValue': gy_sum,
        'BigSmall': '大' if gy_sum > 11 else ('和' if gy_sum == 11 else '小'),
        'SingleDouble': '双' if gy_sum % 2 == 0 else '单',
    }


def recent_draws(count=8, game_id=None, ts=None):
    """近期开奖：指定游戏当前期之前已开奖的期，跨日时继续回溯前一天。"""
    cfg = game_config(game_id)
    info = period_info(ts, game_id=cfg['GameId'])
    out = []
    idx = info['index'] - 1
    day = datetime.datetime.strptime(str(info['period_no'])[:8], '%Y%m%d').date()
    per_day = max(1, periods_per_day(cfg))
    digits = int(cfg.get('PeriodDigits', 3))
    while len(out) < count:
        if idx < 1:
            day -= datetime.timedelta(days=1)
            idx = per_day
        pno = ('%s%0' + str(digits) + 'd') % (day.strftime('%Y%m%d'), idx)
        out.append(draw_info(pno, cfg['GameId']))
        idx -= 1
    return out



def _live_draw_rows_from_template(template_rows, game_id, ts=None):
    """按真实蓝图行 schema 用实时开奖重建 RecentDraws/MoreRecentDraws。

    蓝图是取证当天的静态快照；若直接透传，右侧“开奖结果”/近期开奖会永远停在取证日。
    保留蓝图字段集合与时间间隔（开盘/封盘/实际开奖相对开奖时刻的偏移），号码派生字段
    按游戏类型重新计算。
    """
    if not isinstance(template_rows, list) or not template_rows or not isinstance(template_rows[0], dict):
        return template_rows
    tpl = template_rows[0]
    fmt = '%Y-%m-%d %H:%M:%S'
    def _ts(v):
        try:
            return time.mktime(time.strptime(str(v), fmt))
        except Exception:
            return None
    base = _ts(tpl.get('DrawTime'))
    offsets = {}
    for k in ('OpenTime', 'ActualOpenTime', 'CloseTime', 'ActualCloseTime', 'ActualDrawTime'):
        t = _ts(tpl.get(k))
        if base is not None and t is not None:
            offsets[k] = t - base
    gtype = int(game_config(game_id)['GameType'])
    out = []
    for d in recent_draws(len(template_rows), game_id, ts):
        row = dict(tpl)
        pno = str(d['PeriodNo'])
        row['PeriodNo'] = int(pno)
        if 'PeriodLogicDay' in row:
            row['PeriodLogicDay'] = int(pno[:8])
        row['DrawTime'] = d['DrawTime']
        dt = _ts(d['DrawTime'])
        for k, off in offsets.items():
            if dt is not None:
                row[k] = time.strftime(fmt, time.localtime(dt + off))
        fields = _type_draw_fields(d['numbers'], gtype)
        for k, v in fields.items():
            if k in row:
                row[k] = v
        if 'ResultNumber' in row:
            row['ResultNumber'] = d.get('Number')
        out.append(row)
    return out

def dragon_list(game_id=None):
    """两面长龙：{BetNo, Name, CountNo} 对齐真实格式。

    不同游戏的球数/盘口规则差异很大，不能用赛车 10 名算法套时时彩、快乐彩、快三。
    本地优先使用对应游戏真实 GetBetData 蓝图中的 DoubleDragons 结构；蓝图缺失时
    才走赛车兼容计算，并按实际开奖球数截断，避免越界后被 server 回退成 type1 mock。
    """
    gid = game_id_from_sources({'GameId': game_id} if game_id else None)
    injected = (_state().get('dragon_overrides') or {}).get(str(gid))
    if isinstance(injected, list) and injected:
        return json.loads(json.dumps(injected, ensure_ascii=False))
    bp = game_blueprint(gid, 'GetBetData')
    if bp and isinstance(bp.get('Data'), dict) and isinstance(bp['Data'].get('DoubleDragons'), list):
        return json.loads(json.dumps(bp['Data']['DoubleDragons'], ensure_ascii=False))
    draws = recent_draws(30, gid)
    if len(draws) < 3:
        return []
    result = []
    pos_names = ['冠军', '亚军', '第三名', '第四名', '第五名', '第六名', '第七名', '第八名', '第九名', '第十名']
    # BetNo 规则：名次大小单双龙虎 201xxy —— 近似映射（视觉对齐即可）
    ball_count = min(10, min(len(d.get('numbers') or []) for d in draws))
    for pos in range(ball_count):
        for kind, label, suffix in [(lambda n: n >= 6, '大', 1), (lambda n: n <= 5, '小', 2),
                                    (lambda n: n % 2 == 1, '单', 3), (lambda n: n % 2 == 0, '双', 4)]:
            cnt = 0
            for d in draws:
                if kind(d['numbers'][pos]):
                    cnt += 1
                else:
                    break
            if cnt >= 3:
                result.append({'BetNo': int('20%d2%02d' % (pos + 1, suffix)), 'Name': '%s %s' % (pos_names[pos], label), 'CountNo': cnt})
    # 冠亚和大小单双
    for kind, label, suffix in [(lambda s: s > 11, '大', 1), (lambda s: s < 11, '小', 2),
                            (lambda s: s % 2 == 1, '单', 3), (lambda s: s % 2 == 0, '双', 4)]:
        cnt = 0
        for d in draws:
            if kind(d['SumValue']):
                cnt += 1
            else:
                break
        if cnt >= 3:
            result.append({'BetNo': int('2002%02d' % suffix), 'Name': '冠亚和 %s' % label, 'CountNo': cnt})
    result.sort(key=lambda x: -x['CountNo'])
    return result[:14]

# ---------- 赔率 ----------
def current_odds(period_no=None, game_id=None):
    """指定游戏当前赔率：真实证据不支持随机波动；基准赔率 + 人工调赔覆盖。"""
    cfg = game_config(game_id)
    st = _state()
    out = []
    for row in base_odds():
        base = row['Odds']
        adjust = st.get('adjust', {})
        adj = adjust.get('%s:%s' % (cfg['GameId'], row['BetNo']), adjust.get(str(row['BetNo'])))
        odds = round(adj if adj else base, 4)
        out.append({
            'BetNo': row['BetNo'], 'MarketTypeId': row.get('MarketTypeId', 2001),
            'Odds': odds, 'IsPaused': row.get('IsPaused', 0),
        })
    return out


@lru_cache(maxsize=9)
def _handicap_catalog(game_id):
    for family in _game_catalog_families().values():
        if any(game['id'] == game_id for game in family['games']):
            groups = {group['id']: group for group in family['setting_groups']}
            by_number = {item['bet_no']: item['setting_group']
                         for market in family['bet_markets'] for item in market['items']}
            return groups, by_number
    return {}, {}


def _apply_handicap_odds(rows, game_id, handicap_id):
    if int(handicap_id) == 1:
        return rows
    groups, by_number = _handicap_catalog(int(game_id))
    letter = _handicap_letter(handicap_id)
    out = []
    for row in rows:
        item = dict(row)
        try:
            group = groups.get(by_number.get(int(item.get('BetNo') or 0)), {})
            gap = group.get('handicaps', {}).get(letter, {}).get('gap')
            if gap is not None:
                item['Odds'] = round(float(item.get('Odds') or 0) + gap, 4)
        except (TypeError, ValueError):
            pass
        out.append(item)
    return out

# ---------- 注单 ----------
def betno_name(bn):
    """BetNo → 中文名。6位规则：AAA B CC。AAA: 200=冠亚和 201=冠军 202=亚军 ... 210=第十名；B: 2=大小 3=单双 4=龙虎；CC: 01/02"""
    try:
        bn = int(bn)
    except Exception:
        return str(bn)
    groups = {200: '冠亚和', 201: '冠军', 202: '亚军', 203: '第三名', 204: '第四名',
              205: '第五名', 206: '第六名', 207: '第七名', 208: '第八名', 209: '第九名', 210: '第十名'}
    head = bn // 1000
    grp = bn // 100 % 10
    tail = bn % 100
    name = groups.get(head, str(head))
    kinds = {2: {1: '大', 2: '小'}, 3: {1: '单', 2: '双'}, 4: {1: '龙', 2: '虎'}}
    return name + ' ' + kinds.get(grp, {}).get(tail, str(tail))

def _to_float(value, default=None):
    try:
        if value is None or value == '':
            return default
        v = float(value)
        if v != v or v in (float('inf'), float('-inf')):
            return default
        return v
    except Exception:
        return default


def _bet_sub_items(item):
    """统一 PC 的 SubBetItem 与 H5 的 ChildItems；连码每组算一个子注。"""
    vals = item.get('SubBetItem')
    if vals in (None, '', []):
        vals = item.get('ChildItems')
    if isinstance(vals, str):
        vals = [x for x in re.split(r'[;|]\s*', vals) if x]
    if not isinstance(vals, list):
        vals = []
    return [str(x) for x in vals if str(x)]


def _current_odds_map(game_id, ts=None, account=None, handicap_id=None):
    """用户当前可见赔率。下注校验必须以下注页展示赔率为准，而不是内部基础赔率。"""
    query = {"_sim_ts": [str(int(ts))]} if ts is not None else {}
    member_row = _member_account_row(account) if account else None
    if member_row:
        query['_local_memberid'] = [str(member_row.get('MemberId') or 0)]
    if handicap_id is not None:
        query['HandicapId'] = [str(handicap_id)]
    payload = api_bet_data(query, {}, game_id)
    if not isinstance(payload, dict) or payload.get('Status') != 1:
        return {}, {}
    data = payload.get('Data') if isinstance(payload.get('Data'), dict) else {}
    rows = data.get('OddsDatas') or []
    out = {}
    for row in rows:
        try:
            out[str(int(row.get('BetNo')))] = row
        except Exception:
            continue
    return out, data


def _member_account_row(account):
    a = str(account or '').strip().lower()
    for row in _agent_account_rows():
        if a and a in (str(row.get('Account') or '').lower(), str(row.get('CustomAccount') or '').lower()):
            return row
    return None


def _bet_hierarchy_fields(row):
    out = {'MemberId': 0, 'Lv2Account': '', 'Lv3Account': '', 'Lv4Account': '', 'Lv5Account': '',
           'Lv6Account': '', 'Lv7Account': '', 'Lv8Account': '', 'Lv9Account': '', 'Lv10Account': ''}
    if not row:
        return out
    out['MemberId'] = int(row.get('MemberId') or 0)
    parent = _agent_account_find(row.get('ParentId'))
    while parent:
        lv = int(parent.get('MemberLevel') or 0)
        if 2 <= lv <= 10:
            out['Lv%dAccount' % lv] = parent.get('CustomAccount') or parent.get('Account') or ''
        pid = parent.get('ParentId')
        parent = _agent_account_find(pid) if pid and int(pid or 0) != int(parent.get('MemberId') or 0) else None
    return out


def _current_member_account(default='huiyuan111'):
    try:
        acc = (_state().get('member_login_account') or '').strip()
        return acc or default
    except Exception:
        return default


def _member_context(query=None, default='huiyuan111'):
    explicit = isinstance(query, dict) and '_local_memberid' in query
    row = None
    if explicit:
        try:
            mid = int(_query_value(query, '_local_memberid', 0) or 0)
        except Exception:
            mid = 0
        candidate = session_account_row(mid, 'member') if mid else None
        row = candidate
        account = (row.get('Account') or row.get('CustomAccount') or '') if row else ''
    else:
        account = _current_member_account(default)
        row = _member_account_row(account)
    return {
        'account': account,
        'row': row,
        'member_id': int(row.get('MemberId') or 0) if row else 0,
        'explicit': explicit,
    }


def _member_bet_matches(bet, context):
    try:
        mid = int((context or {}).get('member_id') or 0)
    except Exception:
        mid = 0
    if mid:
        try:
            bet_mid = int(bet.get('MemberId') or 0)
        except Exception:
            bet_mid = 0
        if bet_mid:
            return bet_mid == mid
    aliases = set()
    account = str((context or {}).get('account') or '').lower()
    if account:
        aliases.add(account)
    row = (context or {}).get('row') or {}
    for key in ('Account', 'CustomAccount'):
        val = str(row.get(key) or '').lower()
        if val:
            aliases.add(val)
    return bool(aliases) and str(bet.get('Account') or '').lower() in aliases


def _member_wallet_values(st, context):
    ledger = _go_ledger((context or {}).get('account'))
    if ledger is not None:
        try:
            return float(ledger.get('Credit')), float(ledger.get('Balance'))
        except (TypeError, ValueError) as exc:
            if os.environ.get('DAXIN_GO_LEDGER_STRICT') == '1':
                raise MemberLedgerUnavailable('invalid member ledger wallet') from exc
    return _local_wallet_values(st, context)


def _local_wallet_values(st, context):
    row = (context or {}).get('row')
    account = str((context or {}).get('account') or '').lower()
    if row and account != 'huiyuan111':
        return _configured_credit(row), row.get('Balance')
    return st.get('credit', 100000), st.get('balance', 98500)


# ---------- F2 资金快照基础 ----------
def _finance_float(v, default=0.0):
    try:
        if v in (None, ''):
            return default
        return float(v)
    except Exception:
        return default


def _finance_chain_rows(member_row, find_account=None):
    """自下而上返回会员/代理链 [member, parent, ..., level2]，防环。"""
    chain = []
    cur = member_row
    seen = set()
    while cur:
        try:
            mid = int(cur.get('MemberId') or 0)
        except Exception:
            break
        if not mid or mid in seen:
            break
        seen.add(mid)
        chain.append(cur)
        pid = cur.get('ParentId')
        if not pid:
            break
        cur = (find_account or _agent_account_find)(pid)
    return chain


def _account_chain_status(row, find_account=None):
    """账号及上级链状态。F4 真实证据用该链判断登录/下注传播，防环逻辑复用资金链。"""
    rows = _finance_chain_rows(row, find_account) if row else []
    return {
        'disabled': any(bool(x.get('IsDisabled')) for x in rows),
        # 2026-12-09 层级实测：上级停用/停押会传播到下级；上级锁定只锁定本人，不阻断下级新登录。
        'locked': bool((row or {}).get('IsLocked')),
        'paused': any(bool(x.get('IsPaused')) for x in rows),
        'own_disabled': bool((row or {}).get('IsDisabled')),
        'own_locked': bool((row or {}).get('IsLocked')),
        'own_paused': bool((row or {}).get('IsPaused')),
    }


def _demo_password_allowed(query):
    """演示密码 x 仅本机直连有效：客户端为 loopback 且未经代理（无 XFF 链）。
    公网经 nginx 访问必带转发头，种子账号必须用强密码。"""
    ip = str(_query_value(query or {}, '_client_ip', '') or '')
    proxied = str(_query_value(query or {}, '_proxied', '') or '') == '1'
    if proxied:
        return False
    if not ip:
        return True  # in-process 直接调用（无 HTTP 层注入）即本地可信通道
    return ip in ('127.0.0.1', '::1', 'localhost')


def _account_login_status_error(row):
    """F4 真实 DoLogin 文案：禁用/锁定阻断登录；停押不阻断登录。"""
    st = _account_chain_status(row)
    if st['disabled']:
        return '您的账号已经被禁用'
    if st['locked']:
        return '您的账号已经被锁定'
    return None


def _finance_hold_rate_percent(row, game_id):
    """账号对某游戏的合同占成率（百分数）：逐游戏 HoldSetting 优先，其次 TotalHoldRate。"""
    if not row:
        return 0.0
    try:
        gid = int(game_id)
    except Exception:
        gid = GAME_ID
    for item in row.get('HoldSetting') or []:
        if not isinstance(item, dict):
            continue
        try:
            if int(item.get('GameId') or 0) == gid:
                return max(0.0, min(100.0, _finance_float(item.get('HoldRate'), 0.0)))
        except Exception:
            pass
    return max(0.0, min(100.0, _finance_float(row.get('TotalHoldRate'), 0.0)))


def _finance_limit_water_rate_percent(row, game_id, market_type=None, handicap=None):
    """账号显式退水率（百分数）。无设置返回 None，便于层级继承。"""
    if not row or not isinstance(row.get('LimitWaterSettings'), dict):
        return None
    try:
        gid = int(game_id)
    except Exception:
        gid = GAME_ID
    payload = row['LimitWaterSettings'].get(str(gid)) or row['LimitWaterSettings'].get(gid)
    if not isinstance(payload, dict):
        return None
    groups = payload.get('LimitWaterSetting')
    if not isinstance(groups, list) or not groups:
        return None
    try:
        mt = int(market_type or 0)
    except Exception:
        mt = 0
    group = None
    if mt:
        group = next((x for x in groups if isinstance(x, dict) and int(x.get('MarketTypeId') or 0) == mt), None)
    if group is None:
        group = groups[0] if isinstance(groups[0], dict) else None
    if not group:
        return None
    rows = [x for x in group.get('WaterSetting') or [] if isinstance(x, dict)]
    if not rows:
        return None
    if handicap not in (None, ''):
        hs = str(handicap)
        hit = next((x for x in rows if str(x.get('HandicapId') or '') == hs), None)
        if hit:
            rows = [hit]
    return _finance_float(rows[0].get('WaterRate'), 0.0)


def _finance_default_member_water_rate():
    st = _state()
    fin = st.get('finance') if isinstance(st.get('finance'), dict) else {}
    for key in ('report_member_water_rate', 'default_member_water_rate'):
        if key in fin:
            return max(0.0, _finance_float(fin.get(key), 0.0))
    return 0.0


def _finance_market_type_for_bet(bet):
    try:
        mt = int(bet.get('MarketTypeId') or 0)
        if mt:
            return mt
    except Exception:
        pass
    try:
        gid = int(bet.get('GameId') or GAME_ID)
        bn = int(bet.get('BetNo') or 0)
    except Exception:
        return 0
    for row in _stat_game_odds(gid):
        try:
            if int(row.get('BetNo') or 0) == bn:
                return int(row.get('MarketTypeId') or 0)
        except Exception:
            pass
    return 0


def _finance_bet_member_row(bet):
    row = _agent_account_find((bet or {}).get('MemberId'))
    if row:
        return row
    return _member_account_row((bet or {}).get('Account'))


def _finance_bet_water_rate(bet):
    """注单会员退水率：下注快照优先；旧注单按当前会员设置/显式默认值推断。"""
    for key in ('MemberReturnWaterRate', 'ReturnWaterRate', 'MemberWaterRate', 'WaterRate'):
        if key in bet and bet.get(key) not in (None, ''):
            return max(0.0, _finance_float(bet.get(key), 0.0))
    row = _finance_bet_member_row(bet)
    mt = _finance_market_type_for_bet(bet)
    rate = _finance_limit_water_rate_percent(row, bet.get('GameId') or GAME_ID, mt, bet.get('HandicapId'))
    if rate is not None:
        return max(0.0, rate)
    account = str((row or {}).get('Account') or bet.get('Account') or '').lower()
    if account == 'huiyuan111':
        return 0.865
    return _finance_default_member_water_rate()


def _bet_finance_snapshot(member_row, game_id, market_type, handicap=None, setting_id=None):
    """下注时固化层级占成/退水参数，避免后续改配置污染历史注单。"""
    out = {}
    if not member_row:
        return out
    chain = _finance_chain_rows(member_row)
    member_rate = None
    if member_row.get('HandicapId') and setting_id:
        # 换盘后其它游戏可能只有旧盘格。新注不能借用旧盘或其它玩法的退水。
        settings = (member_row.get('LimitWaterSettings') or {}).get(str(game_id)) or {}
        markets = {int(m['MarketTypeId']): m for m in settings.get('LimitWaterSetting') or []}
        market = markets.get(setting_id) or markets.get(market_type) or {}
        cell = next((w for w in market.get('WaterSetting') or []
                     if int(w['HandicapId']) == handicap), None)
        if cell:
            member_rate = _finance_float(cell.get('WaterRate', cell.get('ReturnWaterRate')), 0.0)
        else:
            groups, _ = _handicap_catalog(game_id)
            member_rate = groups[setting_id]['handicaps'][_handicap_letter(handicap)]['full_water']
    else:
        member_rate = _finance_limit_water_rate_percent(member_row, game_id, market_type, handicap)
    if member_rate is None:
        member_rate = _finance_default_member_water_rate()
        if str((member_row or {}).get('Account') or '').lower() == 'huiyuan111' and not member_rate:
            member_rate = 0.865
    out['MemberReturnWaterRate'] = member_rate
    out['MemberWaterRate'] = member_rate
    for row in chain[1:]:
        try:
            lv = int(row.get('MemberLevel') or 0)
        except Exception:
            continue
        if not (2 <= lv <= 10):
            continue
        out['Lv%dId' % lv] = int(row.get('MemberId') or 0)
        out['Lv%dAccount' % lv] = row.get('CustomAccount') or row.get('Account') or ''
        out['Lv%dHoldRate' % lv] = _finance_hold_rate_percent(row, game_id)
        out['Lv%dWaterRate' % lv] = _finance_limit_water_rate_percent(row, game_id, market_type, handicap)
    return out


def _json_money(value):
    try:
        num = float(value or 0)
    except Exception:
        return value
    return int(num) if num.is_integer() else num


def place_bet(bet_items, account='huiyuan111', game_id=None, ts=None, handicap_id=None):
    """指定游戏下注记账，并按 PC/H5 前端契约返回逐项结果。

    2026-12-09 真实成功响应已取证；PC/H5 均要求 `Data.BetItems[].Status/FailReason`，
    本地按真实 2001/200201 单笔契约返回逐项结果，不能返回字符串假成功。
    请求参数 handicap_id 和注单项里的 HandicapId 不参与成交。
    当前盘是该会员该游戏授权集合的第一个；没有配置时集合是 [1]。
    """
    del handicap_id
    cfg = game_config(game_id)
    with _lock:
        st = _state()
        now_ts = ts or time.time()
        info = period_info(now_ts, game_id=cfg['GameId'])
        if not cfg.get('implemented'):
            return {'Status': 2, 'Data': '该游戏本地模板尚未补抓，暂未开放'}
        if not is_business_open(now_ts):
            return {'Status': 2, 'Data': '休市中，停止投注'}
        if _game_fast_closed(st, game_id) or info['is_closed']:
            return {'Status': 2, 'Data': '已封盘，停止投注'}

        member_row = _member_account_row(account)
        allowed_handicaps = _member_handicap_ids(member_row, cfg['GameId'])
        if not allowed_handicaps:
            return {'Status': 2, 'Data': '当前账号无可用盘口'}
        handicap_id = int(allowed_handicaps[0])
        odds_map, bet_data = _current_odds_map(
            cfg['GameId'], now_ts, account=account, handicap_id=handicap_id)
        bets = _bets()
        now = time.strftime('%Y-%m-%d %H:%M:%S')
        max_id = max([int(b.get('BetId', 900000) or 900000) for b in bets] + [900000])
        if member_row and _account_chain_status(member_row)['paused']:
            return {'Status': 2, 'Data': '用户当前账号已被停押'}
        use_member_wallet = bool(member_row and str(account or '').lower() != 'huiyuan111')
        available = float(member_row.get('Balance') or 0) if use_member_wallet else float(st.get('balance', 98500) or 0)
        hierarchy = _bet_hierarchy_fields(member_row)
        result_items = []
        inserted = []
        total_money = 0.0

        for item in bet_items:
            bn_raw = item.get('BetNo')
            try:
                bn_key = str(int(bn_raw))
            except Exception:
                bn_key = str(bn_raw or '')
            money = _to_float(item.get('BetMoney'), 0.0) or 0.0
            odds = _to_float(item.get('Odds'), 0.0) or 0.0
            sub_items = _bet_sub_items(item)
            units = max(1, len(sub_items))
            effective_money = round(money * units, 2)
            current = odds_map.get(bn_key)
            status = 1
            fail_reason = ''
            current_odds = _to_float((current or {}).get('Odds'), odds) or odds

            if not bn_key or current is None:
                status, fail_reason = 3, '投注项不存在'
            elif money <= 0:
                status, fail_reason = 3, '请输入正确的下注金额'
            elif odds <= 0:
                status, fail_reason = 3, '赔率参数错误'
            elif int((current or {}).get('IsPaused') or 0) != 0:
                status, fail_reason = 3, '该投注项已停押'
            elif abs(current_odds - odds) > 0.000051:
                status, fail_reason = 3, '赔率已变动，请确认后重新投注'
            elif effective_money > available + 0.000001:
                status, fail_reason = 3, '余额不足'

            display_name = item.get('BetNoFullName') or item.get('Name') or betno_name(bn_raw)
            out = {
                'BetId': 0,
                'SerialNo': 0,
                'BetNo': int(bn_key) if bn_key.isdigit() else bn_raw,
                'Odds': current_odds,
                'BetMoney': _json_money(money),
                'BetTime': now,
                'Status': status,
                'FailStatus': 0 if status == 1 else status,
                'FailReason': '已确定' if status == 1 else fail_reason,
                # 2026-12-09 真实证据：SupposeWinMoney 是可赢额/净盈利，不是含本金总赔付。
                'SupposeWinMoney': round(effective_money * (current_odds - 1), 4) if status == 1 else 0,
                'CompareNumber': item.get('Compare') if item.get('Compare') not in (None, '') else None,
                'ChildItem': item.get('ChildItem') if item.get('ChildItem') not in (None, '') else None,
                'ChildItems': sub_items if sub_items else None,
                'RefBetId': 0,
                'TargetBetId': 0,
                'SplitSerialNo': 0,
                'TargetBackendId': 0,
                'TargetCompanyId': 0,
                'FollowBetSettingId': 0,
                'WayBetPkId': int(item.get('WayBetPkId') or item.get('WayBetSettingId') or 0),
                'WayBetMoney': _json_money(item.get('WayBetMoney') or (effective_money if item.get('WayBetPkId') or item.get('WayBetSettingId') else 0)),
            }

            if status == 1:
                max_id += 1
                serial_no = int(time.time() * 1000) * 10000 + (int(max_id) % 10000)
                out['BetId'] = max_id
                out['SerialNo'] = serial_no
                available = round(available - effective_money, 2)
                total_money = round(total_money + effective_money, 2)
                market_type = int((current or {}).get('MarketTypeId') or 0)
                _, by_number = _handicap_catalog(cfg['GameId'])
                setting_id = by_number.get(int(out['BetNo']))
                finance_snapshot = _bet_finance_snapshot(member_row, cfg['GameId'], market_type, handicap_id, setting_id)
                bet_row = {
                    'BetId': max_id, 'SerialNo': serial_no, 'GameId': cfg['GameId'], 'GameName': cfg['GameName'],
                    'EventName': cfg['GameName'], 'HandicapName': info['period_no'] + '期',
                    'HandicapId': handicap_id,
                    'PeriodNo': info['period_no'],
                    'BetNo': out['BetNo'], 'BetNoFullName': display_name,
                    'BetNoName': display_name,
                    'Odds': current_odds, 'BetMoney': money,
                    'BetUnitCount': units, 'TotalBetMoney': effective_money,
                    'BetTime': now,
                    'BetStatus': 1, 'IsCancel': False, 'IsPrint': False,
                    'FailReason': '', 'ChildItem': item.get('ChildItem') or [],
                    'SubBetItem': sub_items, 'ChildItems': sub_items,
                    'ResultMoney': 0,
                    'MarketTypeId': market_type,
                    # huiyuan111 真实 2026-12-09 注单退水为 0.865%；动态会员设置/资金快照优先。
                    'MemberReturnWaterRate': 0.865,
                    'WayBetPkId': int(item.get('WayBetPkId') or item.get('WayBetSettingId') or 0),
                    'WayBetMoney': float(item.get('WayBetMoney') or (effective_money if item.get('WayBetPkId') or item.get('WayBetSettingId') else 0) or 0),
                    'IsWayBet': bool(item.get('WayBetPkId') or item.get('WayBetSettingId')),
                    'Account': account,
                }
                bet_row.update(hierarchy)
                bet_row.update(finance_snapshot)
                inserted.append(bet_row)
            result_items.append(out)

        if inserted:
            # 先扣源单金额，再以扣后余额判断跟投会员是否足额，避免同一账户透支。
            if use_member_wallet:
                member_row['Balance'] = round(float(member_row.get('Balance') or 0) - total_money, 2)
                _agent_account_replace(member_row)
                st['agent_accounts'] = _agent_account_rows()
            else:
                st['balance'] = round(float(st.get('balance', 98500) or 0) - total_money, 2)
            all_inserted = list(inserted)
            for source_row in list(inserted):
                follow_rows, max_id = followbet_copies_for_source(source_row, st, odds_map, max_id)
                all_inserted.extend(follow_rows)
            for row in reversed(all_inserted):
                bets.insert(0, row)
            _save_json(BETS_FILE, bets[:500])   # 只留最近 500 条
            _save_json(STATE_FILE, st)

        return resp({
            'BetWay': 1,
            'PeriodNo': int((bet_data or {}).get('PeriodNo') or info['period_no']),
            'BetItems': result_items,
            'UseLastOdds': 0,
            'HandicapId': int((bet_data or {}).get('HandicapId') or handicap_id),
            'ThewaySettingId': 0,
            'ThewayTypeId': 0,
            'ThewayTypePkId': 0,
            'ThewayTypePkIds': None,
            'PostTicks': 0,
        })


# ---------- 真实接口蓝本 ----------
_BLUEPRINT_CACHE = {}
def game_blueprint(game_id, leaf):
    """读取无头抓包保存的真实接口样本，作为本地响应结构蓝本。"""
    key = (int(game_id), leaf)
    if key in _BLUEPRINT_CACHE:
        return json.loads(json.dumps(_BLUEPRINT_CACHE[key], ensure_ascii=False))
    fp = os.path.join(BASE, 'game-blueprints', 'game%d_%s.json' % (int(game_id), leaf))
    obj = _load_json(fp, None)
    if obj is not None:
        _BLUEPRINT_CACHE[key] = obj
        return json.loads(json.dumps(obj, ensure_ascii=False))
    return None

# ---------- 接口生成 ----------
def resp(data):
    return {'Status': 1, 'Data': data}

def quick_selects():
    """真实站内置 16 项快选：1-14 固定两面，23021/23022 为长龙追同/追反。"""
    names = ['冠, 亚+冠亚和-小', '冠, 亚+冠亚和-大', '冠, 亚+冠亚和-单', '冠, 亚+冠亚和-双',
             '1-5名小', '1-5名大', '1-5名单', '1-5名双',
             '1-5名龙', '1-5名虎',
             '6-10名小', '6-10名大', '6-10名单', '6-10名双',
             '长龙>=2 追同', '长龙>=2 追反']
    ids = list(range(1, 15)) + [23021, 23022]
    return [{'QuickSelectId': qid, 'Name': n, 'IsSelected': 0, 'IsDefault': 1, 'IsFixedNo': 1, 'SortNo': 0}
            for qid, n in zip(ids, names)]

def history_stats(game_id=None):
    """两面历史统计：各市场近期走势（简化生成，格式对齐）"""
    draws = recent_draws(25, game_id)
    if not draws:
        return []
    # 冠亚和值走势
    vals = []
    for d in draws:
        gy = d['SumValue']
        vals.append(str(gy))
    return [{'MarketTypeId': '2001', 'StatHistoryData': vals}]

_GO_QUOTE_CACHE = {}


_GO_READ_SOURCE_CACHE = {}


def _go_read_source(account, gid, require_current=False):
    """查询数据库读源策略：返回 'go'/'sim'；未启用 DB 模式返回 None。"""
    import urllib.request
    if os.environ.get('DAXIN_GO_READ_SOURCE') != '1':
        return None
    base = (os.environ.get('DAXIN_GO_LEDGER_BASE') or os.environ.get('DAXIN_GO_QUOTE_BASE') or '').rstrip('/')
    if not base or not account:
        if require_current:
            raise ValueError('missing read-source configuration')
        return 'sim'
    key = (base, str(account).lower(), int(gid or 0))
    now = time.time()
    cached = _GO_READ_SOURCE_CACHE.get(key)
    if not require_current and cached and now - cached[0] < 2:
        return cached[1]
    try:
        url = '%s/api/internal/member/read-source?account=%s&game_id=%d' % (
            base, urllib.parse.quote(str(account)), int(gid or 0))
        request = urllib.request.Request(url, headers={'X-Admin-Token': os.environ.get('DAXIN_ADMIN_TOKEN', '')})
        with urllib.request.urlopen(request, timeout=2) as response:
            payload = json.loads(response.read().decode('utf-8'))
        if not isinstance(payload, dict) or payload.get('Status') != 1:
            raise ValueError('read-source status not ok')
        source = (payload.get('Data') or {}).get('Source')
        if source not in ('go', 'sim'):
            raise ValueError('invalid read-source decision')
        _GO_READ_SOURCE_CACHE[key] = (now, source)
        return source
    except Exception:
        if require_current or os.environ.get('DAXIN_GO_READ_STRICT') == '1':
            raise
        return 'sim'


def _sim_manages_account(account):
    """sim 账户级资金引擎（结算入账/信用日重置）管辖判定。

    口径与 `_go_ledger` 一致（gid=0 账户级）：仅裁决明确为 go 时 sim 短路；
    裁决关闭(None)/sim/异常一律保持 sim 管辖——不确定时维持 legacy 行为，
    不在资金引擎里引入 strict 耦合故障。
    """
    try:
        return _go_read_source(account, 0) != 'go'
    except Exception:
        return True


def _quote_response_handicap(quote):
    try:
        return int((quote or {}).get('HandicapId') or 0)
    except (TypeError, ValueError):
        return 0


def _member_quotes(base, gid, bridge):
    # 与连码明细相同，只向配置的服务发送桥接 cookie，不经代理或重定向。
    target = urllib.parse.urlsplit(base)
    if target.scheme not in ('http', 'https') or not target.hostname:
        raise ValueError('invalid quote base')
    client = http.client.HTTPSConnection if target.scheme == 'https' else http.client.HTTPConnection
    conn = client(target.hostname, target.port, timeout=2)
    try:
        path = target.path.rstrip('/') + '/api/bet/quotes?game_id=%d' % int(gid)
        conn.request('GET', path, headers={'Cookie': 'daxin_go_session=' + bridge})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError('quote request failed')
        return json.load(response)
    finally:
        conn.close()


def _unavailable_member_quote(data):
    # Failed batch read: no price in this view is authoritative. Preserve row
    # order for the polling clients and distinguish this from a closed market.
    data['QuoteUnavailable'] = True
    for row in data.get('OddsDatas') or []:
        row.update(Odds=0, IsPaused=1)
    return data


def _go_quote_overlay(gid, data, sim_ts, account=None, handicap_id=1, *, bridge=None):
    """隔离环境把下注页的期号/赔率/停押叠加为 Go 权威报价。

    DAXIN_GO_QUOTE_BASE 指向 Go 后端时启用；请求失败默认保留原数据，
    已验证桥且明确 go 的读取失败单独标记；其他链路维持原严格模式。
    Go 没有独立 GetBetData。这里仍走 /api/bet/quotes。
    盘号来自调用方已经解析的会员当前盘，不使用匿名缺省盘。
    盘号不符时受信 go 显示重试，其他路径保留原行为，不写入该盘缓存。
    """
    import urllib.request
    base = os.environ.get('DAXIN_GO_QUOTE_BASE', '').rstrip('/')
    if not base:
        return data
    decision = _go_read_source(account, gid)
    if decision is not None and decision != 'go':
        return data
    accounts = os.environ.get('DAXIN_GO_QUOTE_ACCOUNTS', '').strip() if decision is None else ''
    if accounts:
        names = {x.strip().lower() for x in accounts.split(',') if x.strip()}
        if str(account or '').lower() not in names:
            return data
    allowed = os.environ.get('DAXIN_GO_READ_GAMES', '').strip()
    if allowed:
        try:
            if int(gid) not in {int(x) for x in allowed.split(',') if x.strip()}:
                return data
        except ValueError:
            return data
    live_member = bool(bridge and account and decision == 'go')
    want = int(handicap_id or 1)
    key = (base, int(gid), int(sim_ts or 0), want, str(account or ''))
    # 每次由 Go 核验会员当前盘，避免复用匿名或已失效会话的报价。
    cached = None if bridge else _GO_QUOTE_CACHE.get(key)
    now = time.time()
    if cached and now - cached[0] < 2 and _quote_response_handicap(cached[1]) == want:
        quote = cached[1]
    else:
        if not bridge and key in _GO_QUOTE_CACHE:
            _GO_QUOTE_CACHE.pop(key, None)
        try:
            if bridge:
                payload = _member_quotes(base, gid, bridge)
            else:
                url = '%s/api/bet/quotes?game_id=%d&handicap_id=%d' % (base, int(gid), want)
                with urllib.request.urlopen(url, timeout=2) as response:
                    payload = json.loads(response.read().decode('utf-8'))
            if not isinstance(payload, dict) or payload.get('Status') != 1:
                raise ValueError('quote status not ok')
            quote = payload.get('Data') or {}
            if _quote_response_handicap(quote) != want:
                return _unavailable_member_quote(data) if live_member else data
            if live_member:
                if int(quote.get('GameId')) != int(gid):
                    raise ValueError('wrong game')
                # An incomplete batch must not expose fallback prices from sim.
                received = {int(r['BetNo']): r for r in quote['Rows']}
                for item in data.get('OddsDatas') or []:
                    row = received[int(item['BetNo'])]
                    if (int(row['MarketTypeId']) != int(item['MarketTypeId'])
                            or not 0 < float(row['Odds']) < float('inf')
                            or row['IsPaused'] not in (0, 1)):
                        raise ValueError('invalid member quote')
            if not bridge:
                _GO_QUOTE_CACHE[key] = (now, quote)
        except Exception:
            if live_member:
                return _unavailable_member_quote(data)
            if os.environ.get('DAXIN_GO_QUOTE_STRICT') == '1':
                raise
            return data
    by_bet = {}
    for row in quote.get('Rows') or []:
        try:
            by_bet[int(row.get('BetNo'))] = row
        except (TypeError, ValueError):
            continue
    for row in data.get('OddsDatas') or []:
        try:
            q = by_bet.get(int(row.get('BetNo') or 0))
        except (TypeError, ValueError):
            continue
        if q:
            row['Odds'] = float(q.get('Odds') or 0)
            row['IsPaused'] = int(row.get('IsPaused') or q.get('IsPaused') or 0)
    try:
        if quote.get('PeriodNo'):
            data['PeriodNo'] = int(quote['PeriodNo'])
        if quote.get('PrevNo'):
            data['PrevPeriodNo'] = int(quote['PrevNo'])
    except (TypeError, ValueError):
        pass
    if quote.get('PeriodClosed') or quote.get('GameClosed') or quote.get('BusinessOpen') is False:
        data['Status'] = 2
        data['EnabledStatus'] = 0
        data['IsPaused'] = 1
        for row in data.get('OddsDatas') or []:
            row['IsPaused'] = 1
    return data


def api_bet_data(query, body=None, game_id=None, *, quote_bridge=None, end='member'):
    """会员端核心：Bet/GetBetData —— 字段对齐真实站结构；游戏上下文由本地游戏域传入。"""
    gid = game_id_from_sources(query, body, {'GameId': game_id} if game_id else None)
    cfg = game_config(gid)
    sim_ts = sim_time_from_sources(query or {}, body or {})
    settle_due_bets(sim_ts)
    if 'run_waybet_engine' in globals():
        run_waybet_engine(gid, sim_ts)
    info = period_info(sim_ts, game_id=gid)
    st = _state()
    paused = _game_fast_closed(st, gid)
    draws = recent_draws(6, gid, sim_ts)
    prev = draw_info(info['prev_no'], gid)
    # MarketTypeIds 过滤（两面/冠亚/名次视图）。GET 在 query，POST 才在 body。
    mt_filter = None
    link = str(_query_value(query, 'Link', '') or '').lower()
    mt_raw = _query_value(query, 'MarketTypeIds', '')
    if not mt_raw and body:
        mt = body.get('MarketTypeIds')
        if isinstance(mt, list) and mt:
            mt = mt[0]
        mt_raw = mt if isinstance(mt, str) else ''
    if isinstance(mt_raw, str) and mt_raw:
        try:
            mt_filter = set(int(x) for x in json.loads(mt_raw))
        except Exception:
            mt_filter = None
    # 真实 2102/2103 证据：zongh/sebo/guoguan 视图接口本身返回业务错误，
    # 本地不能伪造成功赔率让模板继续渲染坏数据。
    type2_error_mts = {1001, 1800, 1810, 1820, 1110, 1120, 1130, 1140, 1830, 1832, 1833, 1834, 1835, 1836, 1837, 1838, 1839}
    if int(cfg.get('GameType', 0)) == 2 and (link in ('zongh', 'sebo', 'guoguan') or (mt_filter and type2_error_mts & mt_filter)):
        return {'Status': 2, 'Data': '获取号码赔率错误'}
    member_ctx = _member_context(query)
    allowed_handicaps = _member_handicap_ids(member_ctx.get('row'), gid)
    if not allowed_handicaps:
        return {'Status': 2, 'Data': '当前账号无可用盘口'}
    # 高频彩当前盘由上级指定，忽略会员请求盘号。
    handicap_id = int(allowed_handicaps[0])
    allowed_handicaps = [handicap_id]
    rows = current_odds(info['period_no'], gid) if cfg.get('implemented') else []
    # 期号 int 型；CloseTime=距开奖、ActualCloseTime=距封盘（浮点秒）
    is_closed = info['is_closed'] or paused or not is_business_open(sim_ts)
    paused_markets = _paused_markets(st, gid)
    account_paused = _account_chain_status(member_ctx.get('row'))['paused']
    # 优先使用真实抓包蓝本：各游戏类型字段、OddsDatas、快选、统计结构不混用。
    # 注意：赛车蓝本已补齐 171 项；仍保留基础盘口合并作为旧蓝图/个别缺行兜底，
    # 重复 BetNo 以真实蓝本赔率覆盖基础占位赔率。
    bp = game_blueprint(gid, 'GetBetData')
    if bp and isinstance(bp.get('Data'), dict):
        data = json.loads(json.dumps(bp['Data'], ensure_ascii=False))
        odds_rows = data.get('OddsDatas') if isinstance(data.get('OddsDatas'), list) else []
        if int(cfg.get('GameType', 1)) == 1:
            merged = {}
            order = []
            for row in list(rows) + list(odds_rows):
                try:
                    bn = int(row.get('BetNo'))
                except Exception:
                    continue
                if bn not in merged:
                    order.append(bn)
                merged[bn] = dict(row)
            odds_rows = [merged[bn] for bn in order]
        odds_rows = list(_catalog_market_rows(gid, odds_rows))
        if mt_filter:
            odds_rows = [r for r in odds_rows if int(r.get('MarketTypeId', 0)) in mt_filter]
        data['OddsDatas'] = _apply_handicap_odds(odds_rows, gid, handicap_id)
        data['HandicapId'] = handicap_id
        data['HandicapIds'] = allowed_handicaps
        data['HandicapNames'] = ','.join(_handicap_letter(h) for h in allowed_handicaps)
        data['PeriodNo'] = int(info['period_no'])
        data['PrevPeriodNo'] = int(info['prev_no'])
        data['CloseTime'] = float(info['draw_cd'])
        data['ActualCloseTime'] = 0.0 if is_closed else float(info['close_cd'])
        data['IsPaused'] = 1 if (is_closed or account_paused) else 0
        data['EnabledStatus'] = 0 if is_closed else 1
        data['PrevDrawNumbers'] = prev['numbers']
        data['SumValue'] = prev['SumValue']
        for _k in ('RecentDraws', 'MoreRecentDraws'):
            if isinstance(data.get(_k), list) and data[_k]:
                data[_k] = _live_draw_rows_from_template(data[_k], gid, sim_ts)
        # 真实取证注入的长龙必须覆盖蓝图静态值（H5 长龙页直接读 GetBetData.DoubleDragons）。
        inj_dd = (_state().get('dragon_overrides') or {}).get(str(gid))
        if isinstance(inj_dd, list) and inj_dd:
            data['DoubleDragons'] = json.loads(json.dumps(inj_dd, ensure_ascii=False))
        if isinstance(data.get('OddsDatas'), list):
            for row in data['OddsDatas']:
                row['IsPaused'] = int(is_closed or str(row.get('MarketTypeId')) in paused_markets)
        _apply_member_saved_board_quickselects(data, gid, query, end=end)
        return resp(_go_quote_overlay(gid, data, sim_ts, member_ctx.get('account'), handicap_id, bridge=quote_bridge))
    rows = list(_catalog_market_rows(gid, rows))
    if mt_filter:
        rows = [r for r in rows if r['MarketTypeId'] in mt_filter]
    rows = _apply_handicap_odds(rows, gid, handicap_id)
    data = {
        'OddsDatas': [{'BetNo': r['BetNo'], 'Odds': r['Odds'], 'MarketTypeId': r['MarketTypeId'],
                      'IsPaused': int(is_closed or r['IsPaused'] or str(r['MarketTypeId']) in paused_markets)} for r in rows],
        'HandicapId': handicap_id,
        'HandicapIds': allowed_handicaps,
        'HandicapNames': ','.join(_handicap_letter(h) for h in allowed_handicaps),
        'PeriodNo': int(info['period_no']),
        'PrevPeriodNo': int(info['prev_no']),
        'CloseTime': float(info['draw_cd']),
        'ActualCloseTime': float(info['close_cd']),
        'DrawPeriodId': int(info['prev_no']),
        'TodayProfit': 1,
        'HistoryStats': history_stats(gid) if cfg.get('implemented') else [],
        'HistoryModel': [],
        'RecentDraws': [{
            'PeriodNo': int(d['PeriodNo']), 'PeriodLogicDay': int(d['PeriodNo'][:8]),
            'OpenTime': d['DrawTime'], 'ActualOpenTime': d['DrawTime'],
            'CloseTime': d['DrawTime'], 'ActualCloseTime': d['DrawTime'],
            'DrawTime': d['DrawTime'], 'ActualDrawTime': d['DrawTime'],
            'PeriodStatus': 4, 'ResultNumber': d['Number'],
        } for d in draws],
        'PrevDrawNumbers': prev['numbers'],
        'SumValue': prev['SumValue'],
        'DoubleDragons': dragon_list(gid) if cfg.get('implemented') else [],
        'QuickSelects': quick_selects() if cfg.get('implemented') else [],
        'IsMultipleBet': 1,
        'FantanCode': 0, 'FantanSum': 0,
        'Status': 2 if is_closed else 1,
        'EnabledStatus': 0 if is_closed else 1,
        'IsPaused': 1 if (is_closed or account_paused) else 0,
    }
    _apply_member_saved_board_quickselects(data, gid, query, end=end)
    return resp(_go_quote_overlay(gid, data, sim_ts, member_ctx.get('account'), handicap_id, bridge=quote_bridge))

def _query_value(query, name, default=''):
    v = query.get(name) or query.get(name.lower()) or query.get(name.capitalize()) or default
    if isinstance(v, list):
        v = v[0] if v else default
    return v


def _query_int(query, name, default):
    try:
        return max(1, int(_query_value(query, name, default)))
    except Exception:
        return default


def betno_win(bet_no, numbers):
    """按 PK10 规则判断 BetNo 是否中奖。numbers 为 1-10 的名次排列。"""
    try:
        bn = int(bet_no)
    except Exception:
        return False
    head = bn // 1000
    grp = bn // 100 % 10
    tail = bn % 100
    if head == 200:
        total = numbers[0] + numbers[1]
        if grp == 1:
            return total == tail
        if grp == 2:
            return False if total == 11 else ((total > 11) if tail == 1 else (total < 11))
        if grp == 3:
            if total == 11:
                return False
            return (total % 2 == 1) if tail == 1 else (total % 2 == 0)
        return False
    pos = head - 201
    if not (0 <= pos < 10):
        return False
    n = numbers[pos]
    if grp == 1:
        return n == tail
    if grp == 2:
        return (n >= 6) if tail == 1 else (n <= 5)
    if grp == 3:
        return (n % 2 == 1) if tail == 1 else (n % 2 == 0)
    if grp == 4 and pos < 5:
        dragon = numbers[pos] > numbers[9 - pos]
        return dragon if tail == 1 else not dragon
    return False


def _betno_result_typed(bet_no, numbers, game_id):
    """方式投覆盖到的标准位置/两面盘口结算。

    type2/3/4 的非标准特色盘口（三五组合、连码、鱼虾蟹等）不在本函数扩展；
    这些盘口未被自动策略的标准映射生成。和局口径：赛车冠亚和 11、快乐彩总和 84、
    时时彩龙虎相等退本金。
    """
    try:
        bn = int(bet_no)
        gt = int(game_config(game_id)['GameType'])
    except Exception:
        return 'lose'
    try:
        if gt == 1:
            if bn // 1000 == 200 and (bn // 100 % 10) in (2, 3) and numbers[0] + numbers[1] == 11:
                return 'tie'
            return 'win' if betno_win(bn, numbers) else 'lose'
        mt = bn // 100
        tail = bn % 100
        if gt == 2:
            if mt == 1002:
                return 'win' if ((sum(numbers[:5]) >= 23) == (tail == 1)) else 'lose'
            if mt == 1003:
                return 'win' if ((sum(numbers[:5]) % 2 == 1) == (tail == 1)) else 'lose'
            pos_group = mt // 10 - 100
            kind = mt % 10
            if not 1 <= pos_group <= 5:
                return 'lose'
            n = numbers[pos_group - 1]
            if kind == 1:
                return 'win' if n == tail else 'lose'
            if kind == 2:
                return 'win' if ((n >= 5) == (tail == 1)) else 'lose'
            if kind == 3:
                return 'win' if ((n % 2 == 1) == (tail == 1)) else 'lose'
            if kind == 4 and pos_group == 1:
                a, b = numbers[0], numbers[4]
                if a == b:
                    return 'tie' if tail == 3 else 'lose'
                return 'win' if ((a > b) == (tail == 1)) else 'lose'
        elif gt == 3:
            if mt in (4002, 4003, 4006):
                total = sum(numbers[:8])
                if mt == 4002:
                    if total == 84:
                        return 'tie'
                    return 'win' if ((total > 84) == (tail == 1)) else 'lose'
                if mt == 4003:
                    return 'win' if ((total % 2 == 1) == (tail == 1)) else 'lose'
                return 'win' if ((total % 10 >= 5) == (tail == 1)) else 'lose'
            pos_group = mt // 10 - 400
            kind = mt % 10
            if not 1 <= pos_group <= 8:
                return 'lose'
            n = numbers[pos_group - 1]
            if kind == 1:
                return 'win' if n == tail else 'lose'
            if kind == 2:
                return 'win' if ((n >= 11) == (tail == 1)) else 'lose'
            if kind == 3:
                return 'win' if ((n % 2 == 1) == (tail == 1)) else 'lose'
            if kind == 4 and pos_group <= 4:
                a, b = numbers[pos_group - 1], numbers[8 - pos_group]
                if a == b:
                    return 'tie'
                return 'win' if ((a > b) == (tail == 1)) else 'lose'
            if kind == 6:
                return 'win' if ((n % 10 >= 5) == (tail == 1)) else 'lose'
            if kind == 7:
                return 'win' if ((((n // 10) + (n % 10)) % 2 == 1) == (tail == 1)) else 'lose'
        elif gt == 4:
            total = sum(numbers[:3])
            # 真实规则：豹子(三同号)通吃——大小/单双/4-17点各注全输（与 Go rules.go 一致）。
            triple = len(numbers) >= 3 and numbers[0] == numbers[1] == numbers[2]
            if mt == 13002:
                if triple:
                    return 'lose'
                return 'win' if ((total >= 11) == (tail == 1)) else 'lose'
            if mt == 13003:
                if triple:
                    return 'lose'
                return 'win' if ((total % 2 == 1) == (tail == 1)) else 'lose'
    except Exception:
        return 'lose'
    return 'lose'


def betno_result(bet_no, numbers, game_id=None):
    """返回 win/lose/tie；按游戏类型结算标准盘口，赛车口径保持原有实现。"""
    if game_id is not None:
        return _betno_result_typed(bet_no, numbers, game_id)
    try:
        bn = int(bet_no)
    except Exception:
        return 'lose'
    if bn // 1000 == 200 and (bn // 100 % 10) in (2, 3):
        if numbers[0] + numbers[1] == 11:
            return 'tie'
    return 'win' if betno_win(bet_no, numbers) else 'lose'


_KENO_SERIAL = {
    '431000': ('任选二', 2), '432000': ('任选二连组', 2),
    '433000': ('任选三', 3), '434000': ('选三前组', 3),
    '435000': ('任选四', 4), '436000': ('任选五', 5),
}


def _keno_play(bet):
    if (str(bet.get('GameId')) in ('2202', '2203') and not bet.get('IsPackage')
            and not bet.get('PackageCount')):
        return _KENO_SERIAL.get(str(bet.get('BetNo')))


def _keno_serial_results(bet, numbers, odds):
    play = _keno_play(bet)
    # Retain the previous 4310 settlement for legacy rows identified only by market.
    if not play and str(bet.get('GameId')) in ('2202', '2203') and str(bet.get('MarketTypeId')) == '4310':
        play = _KENO_SERIAL['431000']
    if not play:
        return None
    balls = numbers[:8]
    drawn = set(balls) if len(balls) == 8 else set()
    unit_stake = _to_float(bet.get('BetMoney'), 0)
    win_payout = round(unit_stake * odds, 6)
    results = []
    for group in _bet_sub_items(bet):
        try:
            selected = {int(part) for part in group.split(',')}
        except ValueError:
            selected = set()
        won = group.count(',') + 1 == len(selected) == play[1] and selected <= drawn
        if won and play == _KENO_SERIAL['432000']:
            won = any(selected == {x, y} for x, y in zip(balls, balls[1:]))
        elif won and play == _KENO_SERIAL['434000']:
            won = selected == set(balls[:3])
        payout = win_payout if won else 0.0
        results.append({
            'ChildItem': group, 'BetMoney': unit_stake,
            'ResultStatus': '赢' if won else '输',
            'ResultMoney': payout,
            'MemberResultMoney': round(payout - unit_stake, 6),
        })
    return results


def settle_due_bets(ts=None):
    """结算所有已到开奖时刻的未结算注单；幂等，可重复调用。

    F2 口径：组合/连码按 TotalBetMoney 结算；派彩不含会员退水，退水作为独立金额
    与派彩一起入账。MemberProfitMoney 仍是输赢净额（不含退水），
    MemberNetProfitMoney=MemberProfitMoney+MemberWaterMoney，供资金链对账。
    金额计算保留 6 位小数；真实站派彩/退水不按分位截断。
    """
    now = ts or time.time()
    with _lock:
        bets = _bets()
        st = _state()
        changed = False
        state_changed_box = [False]
        credit_box = [0.0]
        wallet_credits = {}

        def queue_credit(bet, amount):
            amount = round(float(amount or 0), 6)
            if not amount:
                return
            account = str(bet.get('Account') or '')
            if bet.get('IsFollowBet') and account != 'huiyuan111':
                acc = _followbet_member_account(st, account)
                acc['Balance'] = round(float(acc.get('Balance') or 0) + amount, 6)
                state_changed_box[0] = True
                return
            row = _finance_bet_member_row(bet)
            if row and account.lower() != 'huiyuan111':
                mid = int(row.get('MemberId') or 0)
                wallet_credits[mid] = round(wallet_credits.get(mid, 0.0) + amount, 6)
                state_changed_box[0] = True
            else:
                credit_box[0] += amount

        for bet in bets:
            money = _bet_effective_money(bet)
            if bet.get('IsCancel'):
                if int(bet.get('SettleStatus') or 0) == 0:
                    # Go 管辖账户短路：stray 注单不在 sim 结算/退款，避免双引擎各算。
                    if not _sim_manages_account(bet.get('Account')):
                        continue
                    # 注销单退回本金，不退水；ResultMoney 沿用“派彩/退款金额（含本金）”口径。
                    refund = round(money, 6)
                    bet['SettleStatus'] = 2
                    bet['SettleTime'] = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(now))
                    bet['ResultStatus'] = '注销'
                    bet['ResultMoney'] = refund
                    bet['MemberProfitMoney'] = 0.0
                    bet['MemberWaterMoney'] = 0.0
                    bet['MemberNetProfitMoney'] = 0.0
                    queue_credit(bet, refund)
                    changed = True
                continue
            if int(bet.get('SettleStatus') or 0) != 0:
                continue
            period_no = str(bet.get('PeriodNo') or '')
            bet_game_id = bet.get('GameId') or GAME_ID
            try:
                draw_ts = period_no_to_ts(period_no, bet_game_id)
            except Exception:
                continue
            if draw_ts > now:
                continue
            # Go 管辖账户短路：判定放在到期检查之后，只有真正要结算的注单
            # 才消耗 read-source 查询（2 秒缓存），轮询热路径零额外开销。
            if not _sim_manages_account(bet.get('Account')):
                continue
            try:
                odds = float(bet.get('Odds') or 0)
            except Exception:
                odds = 0.0
            numbers = draw_numbers(period_no, bet_game_id)
            child_results = _keno_serial_results(bet, numbers, odds)
            if child_results is not None:
                bet['ChildDatas'] = child_results
                payout = round(sum(group['ResultMoney'] for group in child_results), 6)
                profit = round(payout - money, 6)
                status_text = '赢' if any(group['ResultStatus'] == '赢' for group in child_results) else '输'
            elif (result := betno_result(bet.get('BetNo'), numbers, bet_game_id)) == 'win':
                profit = round(money * (odds - 1), 6)
                payout = round(money * odds, 6)
                status_text = '赢'
            elif result == 'tie':
                profit = 0.0
                payout = round(money, 6)
                status_text = '和'
            else:
                profit = round(-money, 6)
                payout = 0.0
                status_text = '输'
            water_rate = _finance_bet_water_rate(bet)
            water = round(money * water_rate / 100.0, 6)
            bet['SettleStatus'] = 1
            bet['SettleTime'] = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(now))
            bet['ResultStatus'] = status_text
            bet['MemberProfitMoney'] = profit
            bet['MemberWaterMoney'] = water
            bet['MemberNetProfitMoney'] = round(profit + water, 6)
            bet['ResultMoney'] = payout
            if '_waybet_note_settled_bet' in globals() and _waybet_note_settled_bet(st, bet):
                state_changed_box[0] = True
            credit_amount = round(payout + water, 6)
            if bet.get('IsFollowBet') and str(bet.get('Account') or '') != 'huiyuan111':
                acc = _followbet_member_account(st, str(bet.get('Account') or ''))
                acc['Profit'] = round(float(acc.get('Profit') or 0) + profit + water, 6)
                state_changed_box[0] = True
            queue_credit(bet, credit_amount)
            changed = True
        if changed:
            if wallet_credits:
                rows = _agent_account_rows()
                by_id = {int(x.get('MemberId') or 0): x for x in rows}
                for mid, amount in wallet_credits.items():
                    row = by_id.get(int(mid))
                    if row:
                        row['Balance'] = round(float(row.get('Balance') or 0) + amount, 6)
                st['agent_accounts'] = rows
                state_changed_box[0] = True
            if credit_box[0]:
                st['balance'] = round(float(st.get('balance', 98500)) + credit_box[0], 6)
            if credit_box[0] or state_changed_box[0]:
                _save_json(STATE_FILE, st)
            _save_json(BETS_FILE, bets)
        return changed

def _bets_after_settlement():
    settle_due_bets()
    return _bets()


def _type1_market_type_name(bet_no, fallback=''):
    """2001 注单详情 MarketTypeName；按真实冠亚和大小证据反推同类两面命名。"""
    try:
        bn = int(bet_no)
    except Exception:
        return fallback
    if bn // 1000 == 200 and bn % 100 in (1, 2):
        return '冠亚和大小'
    if bn // 1000 == 200 and bn % 100 in (3, 4):
        return '冠亚和单双'
    pos = bn // 1000
    suffix = (bn // 100) % 10
    names = {201: '冠军', 202: '亚军', 203: '第三名', 204: '第四名', 205: '第五名',
             206: '第六名', 207: '第七名', 208: '第八名', 209: '第九名', 210: '第十名'}
    base = names.get(pos)
    if not base:
        return fallback
    if suffix == 2:
        return base + '大小'
    if suffix == 3:
        return base + '单双'
    if suffix == 4:
        return base + '龙虎'
    return base


def _display_water_rate(value):
    """内部流水水率为百分比；会员注单详情真实 API 用小数率（0.00865）。"""
    try:
        rate = float(value or 0)
    except Exception:
        return 0
    return round(rate / 100.0, 6) if rate > 0.1 else rate


def _member_stake(row):
    return _history_bet_money(row) if _keno_play(row) else float(row.get('BetMoney') or 0)


def _decorate_bet_row(row):
    """补齐会员注单模板字段；不改动共享文件中的原始行。"""
    b = dict(row)
    play = _keno_play(b)
    try:
        money = _member_stake(b)
    except Exception:
        money = 0.0
    try:
        odds = float(b.get('Odds') or 0)
    except Exception:
        odds = 0.0
    potential_profit = round(money * (odds - 1), 4) if odds else 0
    possible = round(money * odds, 2) if odds else 0
    settled = int(b.get('SettleStatus') or 0) == 1
    if settled:
        try:
            profit = float(b.get('MemberProfitMoney'))
        except Exception:
            profit = potential_profit if str(b.get('ResultStatus')) == '赢' else round(-money, 2)
    else:
        profit = potential_profit
    b['BetMoney'] = money
    b['Odds'] = odds
    b['ChildDatas'] = b.get('ChildDatas', [])
    b['MarketTypeName'] = betno_name(b.get('BetNo')).split(' ')[0]
    if play:
        b.update(MarketTypeName=play[0], BetNoName=play[0], BetNoFullName=play[0],
                 IsSerial=int(bool(_bet_sub_items(b)) or str(b.get('IsSerial')) == '1'))
    b['MemberReturnWaterRate'] = b.get('MemberReturnWaterRate', 0)
    b['MemberWaterRate'] = b.get('MemberWaterRate', b['MemberReturnWaterRate'])
    b['MemberProfitMoney'] = round(profit, 4)
    b['MemberResultMoneyPossible'] = possible
    b['ResultStatus'] = b.get('ResultStatus') or '-'
    b['SettleStatus'] = int(b.get('SettleStatus') or 0)
    b['HandicapId'] = b.get('HandicapId', 1)
    b['PackageCount'] = b.get('PackageCount', 0)
    b['SerialNo'] = b.get('SerialNo', b.get('BetId'))
    b['OddsStr'] = b.get('OddsStr')
    b['OddsStatus'] = b.get('OddsStatus', 0)
    b['PrintTime'] = b.get('PrintTime')
    return b


_GO_LEDGER_CACHE = {}


class MemberLedgerUnavailable(ValueError):
    """Strict member ledger failure; the HTTP entrypoint must not use a static fallback."""


def _go_ledger(account):
    """读取 Go 会员账本快照（余额/信用/按业务日汇总）；未配置或失败返回 None。"""
    import urllib.request
    base = os.environ.get('DAXIN_GO_LEDGER_BASE', '').rstrip('/')
    if not base or not account:
        return None
    decision = _go_read_source(account, 0)
    if decision is not None and decision != 'go':
        return None
    allowed = os.environ.get('DAXIN_GO_LEDGER_ACCOUNTS', '').strip() if decision is None else ''
    if allowed:
        names = {x.strip().lower() for x in allowed.split(',') if x.strip()}
        if str(account).lower() not in names:
            return None
    key = (base, str(account).lower())
    now = time.time()
    cached = _GO_LEDGER_CACHE.get(key)
    if cached and now - cached[0] < 2:
        return cached[1]
    try:
        url = '%s/api/internal/member/ledger?account=%s&days=21' % (
            base, urllib.parse.quote(str(account)))
        request = urllib.request.Request(url, headers={'X-Admin-Token': os.environ.get('DAXIN_ADMIN_TOKEN', '')})
        with urllib.request.urlopen(request, timeout=2) as response:
            payload = json.loads(response.read().decode('utf-8'))
        if not isinstance(payload, dict) or payload.get('Status') != 1:
            raise ValueError('ledger status not ok')
        data = payload.get('Data')
        if not isinstance(data, dict):
            raise ValueError('invalid ledger snapshot')
        _GO_LEDGER_CACHE[key] = (now, data)
        return data
    except Exception as exc:
        if os.environ.get('DAXIN_GO_LEDGER_STRICT') == '1':
            raise MemberLedgerUnavailable('member ledger snapshot unavailable') from exc
        return None


def _go_ledger_days(account):
    ledger = _go_ledger(account)
    if ledger is None:
        return None
    rows = ledger.get('Days')
    if not isinstance(rows, list) or any(not isinstance(r, dict) or not r.get('Date') for r in rows):
        if os.environ.get('DAXIN_GO_LEDGER_STRICT') == '1':
            raise MemberLedgerUnavailable('invalid ledger days')
        return None
    return {row['Date']: row for row in rows}


def _go_member_heartbeat(account, gid):
    def number(value):
        result = float(value)
        if isinstance(value, bool) or not math.isfinite(result):
            raise ValueError('invalid ledger number')
        return result

    data = _go_ledger_query('heartbeat', {'game_id': gid}, account)
    if data is None:
        return None
    try:
        if not isinstance(data['BetData'], list) or len(data['BetData']) > 5:
            raise ValueError('invalid recent bets')
        recent = []
        for row in data['BetData']:
            if not isinstance(row['BetNoFullName'], str) or not isinstance(row['BetTime'], str):
                raise ValueError('invalid bet display fields')
            recent.append({'BetNoFullName': row['BetNoFullName'], 'BetTime': row['BetTime'],
                           'Odds': number(row['Odds']), 'BetMoney': number(row['BetMoney'])})
        return {'Credit': number(data['Credit']), 'Balance': number(data['Balance']),
                'BetMoney': round(number(data['BetMoney']), 2), 'BetData': recent}
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        if os.environ.get('DAXIN_GO_LEDGER_STRICT') == '1':
            raise MemberLedgerUnavailable('invalid member heartbeat') from exc
        return None


def api_member_info(game_id=None, query=None):
    settle_due_bets()
    gid = game_id_from_sources({'GameId': game_id} if game_id else None)
    st = _state()
    member_ctx = _member_context(query)
    paused = 1 if (_game_fast_closed(st, gid) or _account_chain_status(member_ctx.get('row'))['paused']) else 0
    snapshot = _go_member_heartbeat(member_ctx.get('account'), gid)
    if snapshot is not None:
        return resp(dict(snapshot, IsPaused=paused))
    # Keep all money fields local on fail-soft, never mix in a cached Go wallet.
    all_bets = [b for b in _bets() if _member_bet_matches(b, member_ctx) and int(b.get('GameId') or GAME_ID) == gid]
    latest = [_decorate_bet_row(row) if _keno_play(row) else row for row in all_bets[:5]]
    active = [b for b in all_bets if int(b.get('SettleStatus') or 0) == 0 and not b.get('IsCancel')]
    credit, balance = _local_wallet_values(st, member_ctx)
    return resp({
        'Credit': credit, 'Balance': balance,
        'BetMoney': round(sum(_member_stake(b) for b in active), 2),
        'IsPaused': paused,
        'BetData': [
            {'BetNoFullName': b['BetNoFullName'], 'Odds': b['Odds'],
             'BetMoney': b['BetMoney'], 'BetTime': b['BetTime']} for b in latest
        ],
    })

def _bet_detail_api_row(raw):
    """/App/GetBetDetails 行 schema；以 2026-12-09 真实成功行做白名单。"""
    b = _decorate_bet_row(raw)
    odds = float(b.get('Odds') or 0)
    return {
        'GameId': int(b.get('GameId') or 0),
        'BetId': b.get('BetId'),
        'PeriodNo': int(b.get('PeriodNo') or 0) if str(b.get('PeriodNo') or '').isdigit() else b.get('PeriodNo'),
        'GameName': b.get('GameName') or '',
        'HandicapName': '%s盘' % _handicap_letter(b.get('HandicapId') or 1),
        'BetTime': b.get('BetTime') or '',
        'MarketTypeName': (b['MarketTypeName'] if _keno_play(b)
                           else _type1_market_type_name(b.get('BetNo'), b.get('MarketTypeName') or '')),
        'BetNoFullName': None,
        'Odds': odds,
        'OddsExtend': b.get('OddsExtend'),
        'OddsStr': b.get('OddsStr') if b.get('OddsStr') not in (None, '') else ('%s' % odds).rstrip('0').rstrip('.') if '.' in ('%s' % odds) else ('%s' % odds),
        'BetMoney': _json_money(b.get('BetMoney') or 0),
        'MemberReturnWaterRate': _display_water_rate(b.get('MemberReturnWaterRate')),
        'MemberProfitMoney': round(float(b.get('MemberProfitMoney') or 0), 4),
        'MemberResultMoneyPossible': 0 if int(b.get('SettleStatus') or 0) == 0 else round(float(b.get('MemberResultMoneyPossible') or 0), 2),
        'BetStatus': str(b.get('BetStatus') if b.get('BetStatus') not in (None, '') else '1'),
        'FailReason': b.get('FailReason') or None,
        'IsSerial': int(b.get('IsSerial') or 0),
        'BetNo': int(b.get('BetNo') or 0) if str(b.get('BetNo') or '').isdigit() else b.get('BetNo'),
        'BetNoName': b.get('BetNoName') or b.get('BetNoFullName') or betno_name(b.get('BetNo')),
        'IsCancel': 1 if b.get('IsCancel') else 0,
        'CanCancel': False,
        'SerialNo': b.get('SerialNo') or b.get('BetId'),
        'IsPrint': 1 if b.get('IsPrint') else 0,
        'PrintTime': b.get('PrintTime'),
        'PackageCount': int(b.get('PackageCount') or 0),
        'OddsStatus': int(b.get('OddsStatus') or 0),
        'EventId': int(b.get('EventId') or 0),
        'EventName': b.get('EventName') or '',
    }


# A row can outlive a read-source change. Bind its actual origin and the
# policy that selected it, independently for every page/tab. Restart expires rows.
_SERIAL_KEY = os.urandom(32)
_SERIAL_FIELDS = ('BetId', 'GameId', 'PeriodNo')


def _serial_policy(account):
    if not os.environ.get('DAXIN_GO_LEDGER_BASE'):
        return 'local'
    try:
        decision = _go_read_source(account, 0, require_current=True)
    except Exception as exc:
        if os.environ.get('DAXIN_GO_READ_STRICT') == '1':
            raise MemberLedgerUnavailable('read source unavailable') from exc
        return 'unknown'
    return decision or ('go' if _go_wallet_eligible(account) else 'sim')


def _serial_mac(query, ctx, values, stamp):
    binding = [stamp, _query_value(query, '_local_sessionid'), ctx['member_id'],
               ctx['account'], os.environ.get('DAXIN_GO_LEDGER_BASE', ''), *values]
    return hmac.digest(_SERIAL_KEY, json.dumps(binding).encode(), 'sha256').hex()


def _serial_rows(rows, query, ctx, policy, origin):
    if not _query_value(query, '_local_sessionid'):
        return
    stamp = '%s.%s.%d' % (policy, origin, time.time() + 300)
    for row in rows:
        if str(row.get('IsSerial')) == '1' and _keno_play(row):
            values = tuple(str(row.get(k)) for k in _SERIAL_FIELDS)
            row['SerialSource'] = stamp + '.' + _serial_mac(query, ctx, values, stamp)


def _go_serial_children(query, values):
    # No ambient proxy, redirects, admin credential, or unrelated cookies.
    bridge = _query_value(query, '_serial_bridge')
    if not bridge:
        return None
    base = urllib.parse.urlsplit(os.environ['DAXIN_GO_LEDGER_BASE'])
    if base.scheme not in ('http', 'https') or not base.hostname:
        return None
    client = http.client.HTTPSConnection if base.scheme == 'https' else http.client.HTTPConnection
    conn = client(base.hostname, base.port, timeout=2)
    try:
        path = base.path.rstrip('/') + '/App/GetBetChildList?'
        params = urllib.parse.urlencode(dict(zip(('betId', 'gameId', 'periodNo'), values)))
        conn.request('GET', path + params, headers={'Cookie': 'daxin_go_session=' + bridge})
        response = conn.getresponse()
        if response.status == 200:
            result = json.load(response)
            if not isinstance(result, dict):
                return None
            data = result.get('Data')
            if (result.get('Status') == 1 and isinstance(data, dict)
                    and tuple(str(data.get(k)) for k in _SERIAL_FIELDS) == values):
                return result
    finally:
        conn.close()


def _go_open_bet_rows(account, game_id, fail, policy):
    """下注状况的 Go 桥：view=open 未结仓 / view=failed 失败撤销；None 表示未桥接。"""
    params = {'view': 'failed' if fail == '1' else 'open'}
    if game_id and game_id != '0':
        params['game_id'] = game_id
    data = _go_ledger_query('open', params, account, policy)
    if data is None:
        return None
    rows = data.get('Rows')
    if not isinstance(rows, list):
        if os.environ.get('DAXIN_GO_LEDGER_STRICT') == '1':
            raise MemberLedgerUnavailable('invalid open rows snapshot')
        return None
    return rows


def _sim_bet_from_go_open(row, member_ctx):
    """把 Go open 行适配成 sim 注单字典，后续走同一个 _bet_detail_api_row 白名单装饰。"""
    def num(value, default=0.0):
        try:
            return float(value)
        except (TypeError, ValueError):
            return default
    bet_status = int(num(row.get('BetStatus'), 1))
    return {
        'BetId': row.get('BetId'),
        'Account': (member_ctx or {}).get('account'),
        'GameId': int(num(row.get('GameId'))),
        'PeriodNo': row.get('PeriodNo'),
        'BetTime': row.get('BetTime'),
        'BetNo': row.get('BetNo'),
        'BetNoName': row.get('BetNoName'),
        'BetNoFullName': row.get('BetNoName'),
        'MarketTypeId': row.get('MarketTypeId'),
        'Odds': num(row.get('Odds')),
        'BetMoney': num(row.get('TotalMoney'), num(row.get('BetMoney'))),
        'MemberReturnWaterRate': num(row.get('MemberReturnWaterRate')),
        'IsSerial': int(num(row.get('IsSerial'))),
        'SerialNo': row.get('SerialNo'),
        'SettleStatus': int(num(row.get('SettleStatus'))),
        'BetStatus': bet_status,
        'IsCancel': 1 if bet_status not in (0, 1) else 0,
        'UnitCount': int(num(row.get('UnitCount'), 1) or 1),
        'HandicapId': int(num(row.get('HandicapId'), 1) or 1),
        'ResultStatus': row.get('ResultStatus') or '',
    }


def api_bet_child_list(query):
    missing = {'Status': 2, 'Data': '无法获取玩法明细，请刷新列表'}
    keys = ('betId', 'gameId', 'periodNo')
    if any(len(query.get(key, [])) != 1 for key in keys):
        return missing
    values = tuple(str(_query_value(query, key)) for key in keys)
    if '_local_memberid' not in query or not all(re.fullmatch(r'[1-9][0-9]{0,31}', x) for x in values):
        return missing
    ctx = _member_context(query)
    if not ctx['row'] or not ctx['account'] or not ctx['member_id']:
        return missing
    # Legacy three-key reads remain unambiguous only in standalone sim.
    if 'serialSource' in query or os.environ.get('DAXIN_GO_LEDGER_BASE'):
        try:
            token, = query.get('serialSource', [])
            policy, origin, expiry, mac = token.split('.')
            if (policy == 'unknown' or not _query_value(query, '_local_sessionid')
                    or not hmac.compare_digest(mac, _serial_mac(query, ctx, values, token.rsplit('.', 1)[0]))
                    or int(expiry) <= time.time() or policy != _serial_policy(ctx['account'])):
                return missing
            if origin == 'go':
                return _go_serial_children(query, values) or missing
            if origin != 'sim':
                return missing
        except (ValueError, TypeError, OSError, http.client.HTTPException, MemberLedgerUnavailable):
            return missing
    for row in _bets():
        if tuple(str(row.get(k)) for k in ('BetId', 'GameId', 'PeriodNo')) != values:
            continue
        if not _member_bet_matches(row, ctx):
            continue
        play = _keno_play(row)
        groups = _bet_sub_items(row)
        if (not play or not groups or row.get('IsCancel') or row.get('FailReason')
                or str(row.get('BetStatus', 1)) != '1' or str(row.get('SettleStatus', 0)) not in ('0', '1')):
            return missing
        return _serial_detail(row, play, groups) or missing
    return missing


def _serial_detail(row, play, groups):
    """Reject partial or inconsistent snapshots. Never synthesize missing children."""
    name, size = play
    stake = _to_float(row.get('BetMoney'), 0)
    odds = _to_float(row.get('Odds'), 0)
    total = _history_bet_money(row)
    if not all(math.isfinite(v) and v > 0 for v in (stake, odds, total)):
        return None
    if not math.isclose(total, stake * len(groups), rel_tol=0, abs_tol=1e-6):
        return None
    pool = {}
    children = []
    seen = set()
    for group in groups:
        parts = group.split(',')
        if len(parts) != size or not all(re.fullmatch(r'0?[1-9]|1[0-9]|20', n) for n in parts):
            return None
        key = frozenset(map(int, parts))
        if len(key) != size or key in seen:
            return None
        seen.add(key)
        pool.update((int(n), n) for n in parts)
        children.append(dict(ChildItem=group, BetNoName=name, BetMoney=stake, Odds=odds))
    if len(pool) > 10 or math.comb(len(pool), size) != len(groups):
        return None
    # Some older tickets only stored the groups. Prefer the original pool when present.
    original = row.get('ChildItem')
    if isinstance(original, list):
        original = ','.join(map(str, original))
    if original:
        if not isinstance(original, str) or not re.fullmatch(r'[0-9]{1,2}(,[0-9]{1,2})+', original):
            return None
        if sorted(map(int, original.split(','))) != sorted(pool):
            return None
    return resp(dict(BetId=row['BetId'], GameId=row['GameId'], PeriodNo=row['PeriodNo'],
                     BetNo=row['BetNo'], BetNoName=name, BetCount=len(groups),
                     ChildItem=original or ','.join(pool[n] for n in sorted(pool)),
                     TotalMoney=total, ChildDatas=children))


def api_bet_details(query):
    """会员端下注状况：按 pageindex/pagesize 返回真实分页字段。"""
    page_index = _query_int(query, 'pageindex', 1)
    page_size = _query_int(query, 'pagesize', 30)
    fail = str(_query_value(query, 'fail', '0'))
    game_id = str(_query_value(query, 'gameid', ''))
    member_ctx = _member_context(query)
    policy = _serial_policy(member_ctx['account'])
    go_rows = _go_open_bet_rows(member_ctx['account'], game_id, fail, policy)
    if go_rows is not None:
        bets = [_sim_bet_from_go_open(r, member_ctx) for r in go_rows]
        # 防御性过滤：即使 Go 行异常也不许已结算单进入未结仓视图。
        if fail == '1':
            bets = [b for b in bets if int(b.get('BetStatus') or 1) != 1]
        else:
            bets = [b for b in bets if int(b.get('BetStatus') or 1) == 1 and int(b.get('SettleStatus') or 0) == 0]
    else:
        bets = [dict(b) for b in _bets_after_settlement() if _member_bet_matches(b, member_ctx)]
        if game_id and game_id != '0':
            bets = [b for b in bets if str(b.get('GameId', '')) == game_id]
        if fail == '1':
            bets = [b for b in bets if b.get('IsCancel') or b.get('FailReason')]
        else:
            # 真实“下注状况”只保留未结算成功注单：2026-12-09 2002 方式投跨期证据中，
            # 上一期注单结算后立即从列表消失，下一期新注单成为唯一可见行。
            bets = [b for b in bets if not b.get('IsCancel') and not b.get('FailReason') and int(b.get('SettleStatus') or 0) == 0]
    total_profit = 0.0
    total_possible = 0.0
    decorated = []
    for raw in bets:
        b = _bet_detail_api_row(raw)
        total_profit += float(b.get('MemberProfitMoney') or 0)
        total_possible += float(b.get('MemberResultMoneyPossible') or 0)
        decorated.append(b)
    bets = decorated
    record_count = len(bets)
    start = (page_index - 1) * page_size
    page_rows = bets[start:start + page_size]
    total_money = round(sum(float(b.get('BetMoney') or 0) for b in bets), 2)
    _serial_rows(page_rows, query, member_ctx, policy, 'go' if go_rows is not None else 'sim')
    return resp({
        'BetDetails': page_rows,
        'TotalBetMoney': _json_money(total_money),
        'TotalProfitMoney': round(total_profit, 4),
        'TotalMemberResultMoneyPossible': round(total_possible, 2),
        'WaterMode': 0,
        'IsEnablePackage': 0,
        'PageIndex': page_index,
        'PageSize': page_size,
        'RecordCount': record_count,
        'PageCount': int((record_count + page_size - 1) // page_size),
    })

def _three_kind(vals):
    """时时彩三位形态：豹子/对子/顺子/半顺/杂六。"""
    vals=sorted(vals)
    if len(set(vals))==1: return '豹子'
    if len(set(vals))==2: return '对子'
    def linked(a, b):
        return (a - b) % 10 in (1, 9)
    for center in vals:
        others=[x for x in vals if x != center]
        if len(others)==2 and linked(center, others[0]) and linked(center, others[1]):
            return '顺子'
    if any(linked(a, b) for i, a in enumerate(vals) for b in vals[i + 1:]):
        return '半顺'
    return '杂六'


def _type_draw_fields(nums, game_type):
    """按游戏类型生成真实开奖字段。"""
    out={}
    for i,n in enumerate(nums): out['Ball%d'%(i+1)]=n
    total=sum(nums)
    out['SumValue']=total
    if game_type==1:
        gy=nums[0]+nums[1]; out['SumValue']=gy
        out['BigSmall']='冠亚大' if gy>11 else '冠亚小'
        out['SingleDouble']='冠亚单' if gy%2 else '冠亚双'
        for i in range(5): out['Code%dDragonTiger'%(i+1)]='龙' if nums[i]>nums[9-i] else '虎'
    elif game_type==2:
        out['BigSmall']='总大' if total>=23 else '总小'
        out['SingleDouble']='总单' if total%2 else '总双'
        out['DragonTiger']='龙' if nums[0]>nums[-1] else ('虎' if nums[0]<nums[-1] else '和')
        out['FrontThree']=_three_kind(nums[:3]); out['MiddleThree']=_three_kind(nums[1:4]); out['BackThree']=_three_kind(nums[2:5])
        out['SiJi']=['春','夏','秋','冬'][total%4]; out['WuXing']=['金','木','水','火','土'][total%5]
        low_special={3:('春','金'),4:('春','金'),6:('春','木'),7:('夏','水')}
        if total in low_special:
            out['SiJi'],out['WuXing']=low_special[total]
    elif game_type==3:
        out['BigSmall']='总和大' if total>84 else ('总和和' if total==84 else '总和小')
        out['SingleDouble']='总和单' if total%2 else '总和双'
        out['TailBigSmall']='总尾大' if total%10>=5 else '总尾小'
        for i in range(4): out['Code%dDragonTiger'%(i+1)]='龙' if nums[i]>nums[7-i] else '虎'
    elif game_type==4:
        # 真实证据（2300 GetDrawResults 多行一致）：豹子(三同号)通吃——SumValue 置 0、
        # 大小/单双均显示"通吃"；普通行按和值计算。
        if len(nums) >= 3 and nums[0] == nums[1] == nums[2]:
            out['SumValue'] = 0
            out['BigSmall'] = '通吃'
            out['SingleDouble'] = '通吃'
        else:
            out['BigSmall']='大' if total>=11 else '小'
            out['SingleDouble']='单' if total%2 else '双'
    return out


def _draw_result_row(draw, game_type):
    fields=_type_draw_fields(draw['numbers'], game_type)
    row={'PeriodNo': int(draw['PeriodNo']), 'DrawTime': draw['DrawTime']}
    ball_count=len([k for k in fields if k.startswith('Ball')])
    keys=['Ball%d' % i for i in range(1, ball_count + 1)]
    if game_type==1:
        keys += ['SumValue','BigSmall','SingleDouble'] + ['Code%dDragonTiger' % i for i in range(1, 6)]
    elif game_type==2:
        keys += ['SumValue','BigSmall','SingleDouble','DragonTiger','FrontThree','MiddleThree','BackThree']
        for key in keys:
            row[key]=fields[key]
        total=int(fields.get('SumValue') or 0)
        row['FantanSum']=0
        row['FantanCode']=0
        row['SeBo']=total % 3 + 1
        row['SiJi']=fields['SiJi']
        row['WuXing']=fields['WuXing']
        return row
    elif game_type==3:
        keys += ['SumValue','BigSmall','SingleDouble','TailBigSmall'] + ['Code%dDragonTiger' % i for i in range(1, 5)]
    else:
        keys += ['SumValue','BigSmall','SingleDouble']
    for key in keys:
        row[key]=fields[key]
    return row


def api_draw_results(query, game_id=None):
    query=query or {}
    gid = game_id_from_sources(query, {'GameId': game_id} if game_id else None)
    cfg=game_config(gid)
    seconds=int(cfg['PeriodSeconds'])
    open_phase=int(cfg.get('OpenPhase', 0))
    digits=int(cfg.get('PeriodDigits', 3))
    now=_sim_now(gid, 'result')
    today_dt=datetime.date.fromtimestamp(now)
    date_s=str(_query_value(query, 'Date', '') or time.strftime('%Y-%m-%d', time.localtime(now)))
    try:
        day_dt=datetime.datetime.strptime(date_s, '%Y-%m-%d').date()
    except Exception:
        try:
            day_dt=datetime.datetime.strptime(date_s, '%Y%m%d').date()
            date_s=day_dt.isoformat()
        except Exception:
            day_dt=today_dt
            date_s=day_dt.isoformat()
    first_idx=int(RESULT_OPENING_INDEX.get(cfg['GameId'], 1))
    if day_dt == today_dt:
        info=period_info(game_id=gid)
        prev_no=str(info['prev_no'])
        last_idx=int(prev_no[8:]) if prev_no[:8] == day_dt.strftime('%Y%m%d') else 0
    elif day_dt < today_dt:
        last_idx=int((86400 - open_phase - 1) // seconds) + 1
    else:
        last_idx=0
    details=[]
    if last_idx >= first_idx:
        date_part=day_dt.strftime('%Y%m%d')
        for idx in range(last_idx, first_idx - 1, -1):
            pno=('%s%0' + str(digits) + 'd') % (date_part, idx)
            details.append(_draw_result_row(draw_info(pno, gid), int(cfg['GameType'])))
    period_filter=str(_query_value(query, 'PeriodNo', '') or '').strip()
    if period_filter:
        details=[r for r in details if str(r.get('PeriodNo')) == period_filter]
    return resp({'Details': details})


def api_latest_draw(query=None, game_id=None):
    """顶部开奖 iframe 的 Ajax 数据：字段按游戏类型对齐真实 GetLatestDrawResult。"""
    gid = game_id_from_sources(query or {}, {'GameId': game_id} if game_id else None)
    cfg=game_config(gid)
    info = period_info(game_id=gid)
    d = draw_info(info['prev_no'], gid)
    nums = d['numbers']
    data = {
        'GameName': cfg['GameName'], 'PeriodNo': int(d['PeriodNo']), 'GameType': int(cfg['GameType']),
    }
    data.update(_type_draw_fields(nums,int(cfg['GameType'])))
    return resp(data)

def _bet_date(row):
    """注单业务日期：真实站按业务日（04:00 边界）归集，00:00-04:00 属前一日期。

    真实证据（h5-visual-real-e5-20261209）：BetTime 2026-12-09 03:08/03:25 的两笔注单，
    真实站 weekstat/detail 均归在 2026-12-08。
    """
    raw = str(row.get('BetTime') or '')
    try:
        dt = datetime.datetime.strptime(raw[:19], '%Y-%m-%d %H:%M:%S')
        if dt.hour < BUSINESS_CLOSE_HOUR:
            dt = dt - datetime.timedelta(days=1)
        return dt.strftime('%Y-%m-%d')
    except Exception:
        return raw[:10]


def _member_rows(query=None):
    member_ctx = _member_context(query)
    return [_decorate_bet_row(b) for b in _bets_after_settlement() if _member_bet_matches(b, member_ctx)]


def _sum_money(rows, key):
    return round(sum(float(r.get(key) or 0) for r in rows), 2)


def _history_money(value):
    """会员历史接口保留数据库金额精度，不把四位派彩/退水压成两位。"""
    return round(float(value or 0), 6)


def _sum_history_money(rows, key):
    return _history_money(sum(float(r.get(key) or 0) for r in rows))


def _history_time_name(date):
    try:
        wd = datetime.datetime.strptime(date, '%Y-%m-%d').weekday()
        return date + ' ' + ['星期一', '星期二', '星期三', '星期四', '星期五', '星期六', '星期日'][wd]
    except Exception:
        return date


def _history_bet_money(row):
    """用已存整单额展示，不为旧注单重新推算金额。"""
    try:
        total = float(row.get('TotalBetMoney') or 0)
    except (TypeError, ValueError, OverflowError):
        total = 0
    if total > 0 and math.isfinite(total):
        return total
    return float(row.get('BetMoney') or 0)


def _actual_profit(row):
    if int(row.get('SettleStatus') or 0) != 1:
        return 0.0
    try:
        if row.get('MemberNetProfitMoney') is not None:
            return float(row.get('MemberNetProfitMoney') or 0)
        return float(row.get('MemberProfitMoney') or 0) + float(row.get('MemberWaterMoney') or 0)
    except Exception:
        return 0.0


def _history_result_profit(row):
    """历史明细 MemberResultMoney：净输赢，不含退水，也不同于含本金的派彩。"""
    if int(row.get('SettleStatus') or 0) != 1:
        return 0.0
    try:
        if row.get('MemberProfitMoney') not in (None, ''):
            return _history_money(row.get('MemberProfitMoney'))
        return _history_money(float(row.get('ResultMoney') or 0) - _bet_effective_money(row))
    except Exception:
        return 0.0


def _member_rows_for_game(rows, query):
    """账户历史游戏过滤；前端“全部”会显式传 gameid=0。"""
    game_id = str(_query_value(query or {}, 'gameid', '')).strip()
    if not game_id or game_id == '0':
        return list(rows)
    return [r for r in rows if str(r.get('GameId') or '') == game_id]


def api_history(query=None):
    """会员账户历史首页：上周/本周按日汇总。"""
    days = _go_ledger_days(_member_context(query).get('account'))
    # Only None selects local history. An empty Go snapshot is authoritative.
    if days is None:
        rows = _member_rows_for_game(_member_rows(query), query or {})
    lt = time.localtime(_sim_now())
    today = datetime.date(lt.tm_year, lt.tm_mon, lt.tm_mday)
    current_monday = today - datetime.timedelta(days=today.weekday())
    week_names = ['星期一', '星期二', '星期三', '星期四', '星期五', '星期六', '星期日']
    out = []
    for label, monday in [('上周', current_monday - datetime.timedelta(days=7)), ('本周', current_monday)]:
        total = {'BetCount': 0, 'BetMoney': 0.0, 'WaterMoney': 0.0, 'ProfitMoney': 0.0}
        for i in range(7):
            day = monday + datetime.timedelta(days=i)
            ds = day.isoformat()
            item = {'Date': ds, 'WeekDayName': week_names[i]}
            if days is not None:
                source = days.get(ds, {})
                item['BetCount'] = int(source.get('BetCount') or 0)
                for key in ('BetMoney', 'WaterMoney', 'ProfitMoney'):
                    item[key] = _history_money(source.get(key))
            else:
                day_rows = [r for r in rows if _bet_date(r) == ds]
                item.update({
                    'BetCount': len(day_rows),
                    'BetMoney': _history_money(sum(_history_bet_money(r) for r in day_rows)),
                    'WaterMoney': _sum_history_money(day_rows, 'MemberWaterMoney'),
                    'ProfitMoney': _history_money(sum(_actual_profit(r) for r in day_rows)),
                })
            for key in total:
                total[key] += item[key]
            out.append(item)
        out.append({
            'Date': None, 'WeekDayName': label,
            'BetCount': total['BetCount'], 'BetMoney': _history_money(total['BetMoney']),
            'WaterMoney': _history_money(total['WaterMoney']), 'ProfitMoney': _history_money(total['ProfitMoney']),
        })
    return resp({'BetHistory': out})


def api_member_package_bets(query, game_id=None):
    """会员方式投/包注列表。真实空态 schema 已取证（9 游戏一致）：
    {PeriodNo,PackageCount,PageIndex,PageCount,RecordCount,Bets[],BetMoneySum,ProfitMoneySum}。
    本地按注单文件中的包注如实填充；无则空态。"""
    rows = _bets()
    gid = int(game_id or GAME_ID)
    member_ctx = _member_context(query)
    items = []
    for b in rows:
        if gid and int(b.get('GameId') or 0) != gid:
            continue
        if not _member_bet_matches(b, member_ctx):
            continue
        if not b.get('IsPackage') and not b.get('PackageCount'):
            continue
        items.append(b)
    money = sum(float(x.get('BetMoney') or 0) for x in items)
    profit = sum(float(x.get('WinMoney') or 0) for x in items)
    return resp({
        'PeriodNo': int(items[0].get('PeriodNo') or 0) if items else 0,
        'PackageCount': len(items), 'PageIndex': 0,
        'PageCount': 1 if items else 0, 'RecordCount': len(items),
        'Bets': items, 'BetMoneySum': money, 'ProfitMoneySum': profit,
    })


def _go_wallet_eligible(account):
    """与 `_go_ledger` 完全一致的管辖口径：裁决为 go 才桥接；
    裁决未启用(None)时按白名单过滤，无白名单则全部桥接。"""
    if not account:
        return False
    decision = _go_read_source(account, 0)
    if decision is not None:
        return decision == 'go'
    allowed = os.environ.get('DAXIN_GO_LEDGER_ACCOUNTS', '').strip()
    if allowed:
        names = {x.strip().lower() for x in allowed.split(',') if x.strip()}
        return str(account).lower() in names
    return True


def _go_wallet_batch(accounts):
    """批量拉取 Go 管辖账户的权威钱包（代理端账户树金额桥接）。

    返回 {account_lower: {'Credit','Balance','MoneyType'}}；无配置/无账户返回 {}，
    查询失败返回 None（fail-soft 调用方保持 sim 值），strict 抛 MemberLedgerUnavailable。

    顺序刻意为"先批量后裁决"：批量请求是单次 HTTP，Go 故障时最多 2 秒即整批
    fail-soft；若先逐行裁决，Go 故障时每行各吃 2 秒超时，一页 30 行卡 60 秒。
    裁决过滤在响应应用阶段逐行进行，语义与 _go_ledger 口径不变。"""
    import urllib.request
    base = os.environ.get('DAXIN_GO_LEDGER_BASE', '').rstrip('/')
    if not base:
        return {}
    names = []
    seen = set()
    for account in accounts:
        key = str(account or '').strip().lower()
        if not key or key in seen:
            continue
        seen.add(key)
        names.append(str(account).strip())
    if not names:
        return {}
    raw = {}
    for start in range(0, len(names), 200):
        chunk = names[start:start + 200]
        url = '%s/api/internal/agent/wallets?accounts=%s' % (
            base, urllib.parse.quote(','.join(chunk)))
        try:
            request = urllib.request.Request(url, headers={'X-Admin-Token': os.environ.get('DAXIN_ADMIN_TOKEN', '')})
            with urllib.request.urlopen(request, timeout=2) as response:
                payload = json.loads(response.read().decode('utf-8'))
            if not isinstance(payload, dict) or payload.get('Status') != 1:
                raise ValueError('agent wallets status not ok')
            rows = (payload.get('Data') or {}).get('Wallets')
            if not isinstance(rows, list):
                raise ValueError('agent wallets invalid')
            for row in rows:
                if not isinstance(row, dict) or not row.get('Account'):
                    continue
                try:
                    raw[str(row['Account']).lower()] = {
                        'Credit': float(row.get('Credit')),
                        'Balance': float(row.get('Balance')),
                        'MoneyType': int(row.get('MoneyType') or 1),
                    }
                except (TypeError, ValueError):
                    if os.environ.get('DAXIN_GO_LEDGER_STRICT') == '1':
                        raise MemberLedgerUnavailable('invalid agent wallet row')
        except Exception as exc:
            if os.environ.get('DAXIN_GO_LEDGER_STRICT') == '1':
                if isinstance(exc, MemberLedgerUnavailable):
                    raise
                raise MemberLedgerUnavailable('agent wallets unavailable') from exc
            return None
    return {key: value for key, value in raw.items() if _go_wallet_eligible(key)}


def _wallet_overlay_rows(rows):
    """对 sim 账户行做 Go 钱包覆盖：返回等长同序的行副本列表，
    Go 管辖行的 Amount(信用额度)/Balance(余额) 换为 Go 账房实时值；
    未桥接/失败/裁决为 sim 的行原样保留。只复制命中行，不改原 state。"""
    rows = list(rows or [])
    overlay = _go_wallet_batch([r.get('Account') for r in rows])
    if not overlay:
        return rows
    out = []
    for row in rows:
        hit = overlay.get(str((row or {}).get('Account') or '').lower())
        if not hit:
            out.append(row)
            continue
        clone = dict(row)
        clone['Amount'] = hit['Credit']
        clone['Balance'] = hit['Balance']
        out.append(clone)
    return out


def _go_ledger_query(path, params, account, policy=None):
    """按 Go 账本下钻接口取数据；未配置或失败返回 None（严格模式抛错）。"""
    import urllib.request
    base = os.environ.get('DAXIN_GO_LEDGER_BASE', '').rstrip('/')
    if not base or not account:
        return None
    eligible = _go_wallet_eligible(account) if policy is None else policy == 'go'
    if not eligible:
        return None
    query = {'account': account}
    query.update({k: v for k, v in params.items() if v not in (None, '')})
    url = '%s/api/internal/member/ledger/%s?%s' % (base, path, urllib.parse.urlencode(query))
    try:
        request = urllib.request.Request(url, headers={'X-Admin-Token': os.environ.get('DAXIN_ADMIN_TOKEN', '')})
        with urllib.request.urlopen(request, timeout=2) as response:
            payload = json.loads(response.read().decode('utf-8'))
        if not isinstance(payload, dict) or payload.get('Status') != 1:
            raise ValueError('ledger drill status not ok')
        if path == 'heartbeat' and not isinstance(payload.get('Data'), dict):
            raise ValueError('missing heartbeat snapshot')
        return payload.get('Data')
    except Exception as exc:
        if os.environ.get('DAXIN_GO_LEDGER_STRICT') == '1':
            raise MemberLedgerUnavailable('member ledger drilldown unavailable') from exc
        return None


def _ledger_params(query, extra=None):
    game = _query_value(query, 'gameid', '')
    params = {
        'date': str(_query_value(query, 'date', '')),
        'game_id': '' if str(game) in ('', '0') else str(game),
        'settle_status': int(_query_value(query, 'SettleStatus', _query_value(query, 'settlestatus', '1')) or 0),
        'page_index': _query_int(query, 'pageindex', 1),
        'page_size': _query_int(query, 'pagesize', 30),
    }
    if extra:
        params.update(extra)
    return params


def api_bet_date_summary(query):
    """账户历史-当天汇总：按结算状态与游戏分组，格式由前端 G.format.history_date 二次分组。"""
    if not str(_query_value(query, 'date', '')):
        return {'Status': 2, 'Data': '参数错误(C1)'}
    date = str(_query_value(query, 'date', time.strftime('%Y-%m-%d')))
    rows = _go_ledger_query('date', _ledger_params(query), _member_context(query).get('account'))
    if rows is not None:
        return resp({'TimeName': date, 'Data': rows})
    date = str(_query_value(query, 'date', time.strftime('%Y-%m-%d')))
    rows = [r for r in _member_rows_for_game(_member_rows(query), query) if _bet_date(r) == date]
    grouped = {}
    for r in rows:
        key = (int(r.get('SettleStatus') or 0), int(r.get('GameId') or 0))
        grouped.setdefault(key, []).append(r)
    data = []
    for (settle_status, game_id), items in sorted(grouped.items(), key=lambda x: (x[0][0], x[0][1])):
        data.append({
            'SettleStatus': settle_status, 'GameId': game_id,
            'BetCount': len(items), 'BetMoney': _history_money(sum(_history_bet_money(r) for r in items)),
            'ResultMoney': _history_money(sum(_history_result_profit(r) for r in items)), 'WaterMoney': _sum_history_money(items, 'MemberWaterMoney'),
            'ProfitMoney': _history_money(sum(_actual_profit(r) for r in items)),
        })
    return resp({'TimeName': _history_time_name(date), 'Data': data})


def api_bet_period_summary(query):
    """账户历史-按期数查看。"""
    if not str(_query_value(query, 'date', '')):
        return {'Status': 2, 'Data': '参数错误(C1)'}
    payload = _go_ledger_query('period', _ledger_params(query), _member_context(query).get('account'))
    if payload is not None:
        return resp(payload)
    date = str(_query_value(query, 'date', time.strftime('%Y-%m-%d')))
    game_id = str(_query_value(query, 'gameid', ''))
    settle_status = int(_query_value(query, 'SettleStatus', _query_value(query, 'settlestatus', '1')) or 0)
    rows = [r for r in _member_rows(query) if _bet_date(r) == date and int(r.get('SettleStatus') or 0) == settle_status]
    if game_id and game_id != '0':
        rows = [r for r in rows if str(r.get('GameId', '')) == game_id]
    grouped = {}
    for r in rows:
        grouped.setdefault(str(r.get('PeriodNo') or ''), []).append(r)
    grouped_rows = []
    for period_no, items in grouped.items():
        grouped_rows.append({
            'PeriodNo': period_no, 'BetCount': len(items),
            'BetMoney': _history_money(sum(_history_bet_money(r) for r in items)),
            'ProfitMoney': _history_money(sum(_actual_profit(r) for r in items)),
        })
    grouped_rows.sort(key=lambda x: x['PeriodNo'], reverse=True)
    page_index = _query_int(query, 'pageindex', 1)
    page_size = _query_int(query, 'pagesize', 30)
    record_count = len(grouped_rows)
    start = (page_index - 1) * page_size
    page_rows = grouped_rows[start:start + page_size]
    return resp({
        'TimeName': _history_time_name(date), 'Data': page_rows,
        'RecordCount': record_count, 'PageIndex': page_index, 'PageSize': page_size,
        'PageCount': int((record_count + page_size - 1) // page_size),
        'SubTotalBetMoney': _sum_history_money(page_rows, 'BetMoney'),
        'SubTotalMemberProfitMoney': _sum_history_money(page_rows, 'ProfitMoney'),
        'TotalBetMoney': _sum_history_money(grouped_rows, 'BetMoney'),
        'TotalMemberProfitMoney': _sum_history_money(grouped_rows, 'ProfitMoney'),
    })


def api_bet_date_detail(query):
    """账户历史-注单明细；DataList 末尾按模板约定追加小计/总计两行。"""
    # H5 WeekStatDetail sends GameId; preserve existing gameid precedence.
    if 'GameId' in query and 'gameid' not in query and 'Gameid' not in query:
        query = dict(query, gameid=query['GameId'])
    date = str(_query_value(query, 'date', time.strftime('%Y-%m-%d')))
    ctx = _member_context(query)
    policy = _serial_policy(ctx['account'])
    payload = _go_ledger_query('detail', _ledger_params(query, {
        'period': str(_query_value(query, 'period', '')),
        'win_lose': str(_query_value(query, 'WinLoseStatus', _query_value(query, 'winlosestatus', ''))),
    }), ctx['account'], policy)
    if payload is not None:
        _serial_rows(payload.get('DataList') or [], query, ctx, policy, 'go')
        return resp(payload)
    game_id = str(_query_value(query, 'gameid', ''))
    period_no = str(_query_value(query, 'period', ''))
    settle_status = int(_query_value(query, 'SettleStatus', _query_value(query, 'settlestatus', '1')) or 0)
    winlose = str(_query_value(query, 'WinLoseStatus', _query_value(query, 'winlosestatus', '')))
    rows = [r for r in _member_rows(query) if _bet_date(r) == date and int(r.get('SettleStatus') or 0) == settle_status]
    if game_id and game_id != '0':
        rows = [r for r in rows if str(r.get('GameId', '')) == game_id]
    if period_no:
        rows = [r for r in rows if str(r.get('PeriodNo') or '') == period_no]
    if winlose in ('1', '-1', '0'):
        def hit(r):
            profit = _actual_profit(r)
            return (profit > 0) if winlose == '1' else ((profit < 0) if winlose == '-1' else (profit == 0))
        rows = [r for r in rows if hit(r)]
    page_index = _query_int(query, 'pageindex', 1)
    page_size = _query_int(query, 'pagesize', 30)
    record_count = len(rows)
    start = (page_index - 1) * page_size
    page_items = rows[start:start + page_size]
    page_rows = [dict(r, BetMoney=_history_bet_money(r), MemberWaterRate=_display_water_rate(r.get('MemberWaterRate')), MemberProfitMoney=_actual_profit(r), MemberResultMoney=_history_result_profit(r)) for r in page_items]

    def aggregate(items):
        return {
            'GameId': 0, 'BetId': 0, 'BetTime': '', 'PeriodNo': '', 'BetNoName': '',
            'Odds': 0, 'HandicapId': 0,
            'BetMoney': _history_money(sum(_history_bet_money(r) for r in items)),
            'MemberWaterRate': 0, 'ResultStatus': '-',
            'MemberProfitMoney': _history_money(sum(_actual_profit(r) for r in items)),
            'MemberResultMoney': _history_money(sum(_history_result_profit(r) for r in items)),
            'MemberWaterMoney': _sum_history_money(items, 'MemberWaterMoney'),
            'MemberResultMoneyPossible': 0, 'SettleStatus': settle_status,
            'IsCancel': False, 'PackageCount': 0,
        }

    _serial_rows(page_rows, query, ctx, policy, 'sim')
    if page_rows:
        page_rows.append(aggregate(page_items))
        page_rows.append(aggregate(rows))
    return resp({
        'PageIndex': page_index,
        'PageCount': int((record_count + page_size - 1) // page_size),
        'PageSize': page_size, 'RecordCount': record_count,
        'LevelLow': 0, 'LevelHigh': 0, 'DataList': page_rows,
        'PathInfo': None, 'WaterMode': 0, 'IsEnablePackage': 0,
        'GameList': None, 'CurrentGameId': int(game_id or 0),
    })


def _monitor_category_sets():
    """monitor 四个顶部汇总的 MarketTypeId 集合，对齐游戏域 app.js 的 G.marketTypeId。"""
    guanyh = {2001, 2002, 2003}
    lm_pairs = set()
    for pos in range(201, 211):
        lm_pairs.add(pos * 10 + 2)
        lm_pairs.add(pos * 10 + 3)
    liangm = lm_pairs | {2002, 2003} | {pos * 10 + 4 for pos in range(201, 206)}
    first5 = set()
    for pos in range(201, 206):
        first5.update(pos * 10 + x for x in (1, 2, 3, 4))
    last5 = set()
    for pos in range(206, 211):
        last5.update(pos * 10 + x for x in (1, 2, 3))
    return guanyh, liangm, first5, last5



_GO_MONITOR_CACHE = {}


def _monitor_scope(query=None, admin=False):
    """返回 (viewer_id, visible_member_ids)；visible=None 表示不限制（管理端或测试直连）。"""
    if admin:
        return 0, None
    try:
        viewer_id = int(_query_value(query or {}, '_local_memberid', 0) or 0)
    except Exception:
        viewer_id = 0
    if not viewer_id:
        return 0, None
    _, branch, _, _ = _account_branch({'_local_memberid': viewer_id}, include_viewer=True)
    visible = set()
    for row in branch:
        try:
            visible.add(int(row.get('MemberId') or 0))
        except Exception:
            pass
    return viewer_id, visible


def _monitor_bet_visible(bet, visible):
    if visible is None:
        return True
    raw = bet.get('MemberId')
    if raw in (None, ''):
        return True
    try:
        return int(raw or 0) in visible
    except Exception:
        return False


def _go_monitor_rows(period_no, gid, viewer_id=0):
    """即时注单注额取 Go 账房真值（未结注单）。

    结构字段（盘口、赔率目录、长龙）仍由 sim 提供；只替换“注单从哪来”。
    读源启用 DB 策略（DAXIN_GO_READ_SOURCE=1）或旧全局开关 DAXIN_GO_MONITOR_SOURCE=1
    时取 Go；两者都关闭时返回 None，保持本地 bets.json 语义。
    """
    import urllib.request
    base = (os.environ.get('DAXIN_GO_LEDGER_BASE') or os.environ.get('DAXIN_GO_QUOTE_BASE') or '').rstrip('/')
    policy_on = os.environ.get('DAXIN_GO_READ_SOURCE') == '1'
    if not base or (not policy_on and os.environ.get('DAXIN_GO_MONITOR_SOURCE') != '1'):
        return None
    key = (base, int(gid), str(period_no), int(viewer_id or 0))
    now = time.time()
    hit = _GO_MONITOR_CACHE.get(key)
    if hit and now - hit[0] < 2:
        return hit[1]
    try:
        url = '%s/api/internal/monitor/open-bets?game_id=%d&period_no=%s' % (
            base, int(gid), urllib.parse.quote(str(period_no)))
        if viewer_id:
            url += '&viewer_id=%d' % int(viewer_id)
        request = urllib.request.Request(url, headers={'X-Admin-Token': os.environ.get('DAXIN_ADMIN_TOKEN', '')})
        with urllib.request.urlopen(request, timeout=2) as response:
            payload = json.loads(response.read().decode('utf-8'))
        if not isinstance(payload, dict) or payload.get('Status') != 1:
            raise ValueError('monitor open-bets status not ok')
        rows = []
        for r in payload.get('Data') or []:
            bet = {'BetId': r.get('BetId'), 'MemberId': r.get('MemberId'), 'Account': r.get('Account'),
                   'GameId': r.get('GameId'), 'PeriodNo': str(r.get('PeriodNo') or ''),
                   'BetNo': r.get('BetNo'), 'BetNoName': r.get('BetNoName') or '',
                   'Odds': r.get('Odds'), 'BetMoney': r.get('BetMoney'),
                   'BetTime': r.get('BetTime') or '', 'IsCancel': False}
            for k, v in (r.get('Hierarchy') or {}).items():
                bet[k] = v
            rows.append(bet)
        _GO_MONITOR_CACHE[key] = (now, rows)
        return rows
    except Exception:
        if os.environ.get('DAXIN_GO_MONITOR_STRICT') == '1':
            raise
        return None


_GO_READ_SOURCE_BATCH_CACHE = {}


def _go_read_source_batch(accounts, gid):
    """批量读源裁决：返回 {account_lower: 'go'|'sim'}。

    口径与 `_go_read_source` 相同（同一 DB 策略表）。未启用 DB 模式、缺少配置或
    调用失败返回 None，调用方据此保持旧的整页单一来源口径；严格模式直接抛错。
    """
    import urllib.request
    if os.environ.get('DAXIN_GO_READ_SOURCE') != '1':
        return None
    base = (os.environ.get('DAXIN_GO_LEDGER_BASE') or os.environ.get('DAXIN_GO_QUOTE_BASE') or '').rstrip('/')
    if not base:
        return None
    names = []
    seen = set()
    for account in accounts:
        key = str(account or '').strip().lower()
        if not key or key in seen:
            continue
        seen.add(key)
        names.append(str(account).strip())
    if not names:
        return {}
    cache_key = (base, int(gid or 0), tuple(sorted(seen)))
    now = time.time()
    cached = _GO_READ_SOURCE_BATCH_CACHE.get(cache_key)
    if cached and now - cached[0] < 2:
        return cached[1]
    try:
        url = '%s/api/internal/member/read-source/batch?accounts=%s&game_id=%d' % (
            base, urllib.parse.quote(','.join(names)), int(gid or 0))
        request = urllib.request.Request(url, headers={'X-Admin-Token': os.environ.get('DAXIN_ADMIN_TOKEN', '')})
        with urllib.request.urlopen(request, timeout=2) as response:
            payload = json.loads(response.read().decode('utf-8'))
        if not isinstance(payload, dict) or payload.get('Status') != 1:
            raise ValueError('read-source batch status not ok')
        raw = (payload.get('Data') or {}).get('Decisions')
        if not isinstance(raw, dict):
            raise ValueError('read-source batch invalid')
        decisions = {}
        for name, source in raw.items():
            if source not in ('go', 'sim'):
                raise ValueError('invalid read-source decision')
            decisions[str(name).lower()] = source
    except Exception:
        if os.environ.get('DAXIN_GO_READ_STRICT') == '1':
            raise
        return None
    _GO_READ_SOURCE_BATCH_CACHE[cache_key] = (now, decisions)
    return decisions


def _monitor_fund_rows(period_no, gid, viewer_id=0):
    """即时注单资金读源合并，返回 [(bet, from_go)]。

    与会员账本、代理钱包同一 DB 策略逐账户裁决：go 管辖账户取 Go 账房未结注单，
    sim 管辖账户取本地 bets，同一账户同一 BetId 以 Go 为准。策略未启用或批量裁决
    失败时退回全局开关 DAXIN_GO_MONITOR_SOURCE（1=整页取 Go，否则整页取 sim）。
    """
    period = str(period_no)
    go_rows = _go_monitor_rows(period, gid, viewer_id=viewer_id)
    sim_rows = []
    for bet in _bets():
        if str(bet.get('PeriodNo')) != period or bet.get('IsCancel'):
            continue
        try:
            if int(bet.get('GameId') or GAME_ID) != int(gid):
                continue
        except (TypeError, ValueError):
            continue
        sim_rows.append(bet)
    if go_rows is None:
        return [(bet, False) for bet in sim_rows]
    decisions = _go_read_source_batch(
        [bet.get('Account') for bet in go_rows] + [bet.get('Account') for bet in sim_rows], gid)
    if decisions is None:
        if os.environ.get('DAXIN_GO_MONITOR_SOURCE') == '1':
            return [(bet, True) for bet in go_rows]
        return [(bet, False) for bet in sim_rows]
    merged = []
    go_keys = set()
    for bet in go_rows:
        if decisions.get(str(bet.get('Account') or '').lower(), 'sim') != 'go':
            continue
        merged.append((bet, True))
        go_keys.add(_monitor_bet_identity(bet))
    for bet in sim_rows:
        if decisions.get(str(bet.get('Account') or '').lower(), 'sim') == 'go':
            continue
        if _monitor_bet_identity(bet) in go_keys:
            continue
        merged.append((bet, False))
    return merged


def _monitor_bet_identity(bet):
    """跨源同一笔的判定依据：同一账户 + 同一 BetId。

    sim 的 BetId 自 900001 递增，Go 的 bets.id 是独立 BIGSERIAL，两侧区间不互斥，
    裸 BetId 相等不能证明是同一笔；不同账户的同号注单必须各计一次。
    """
    return (str(bet.get('Account') or '').strip().lower(), str(bet.get('BetId')))


def _current_monitor_rows(period_no, gid, viewer_id=0, visible=None):
    """Use the same current-period records for monitor totals and their drill-down."""
    for bet, _from_go in _monitor_fund_rows(period_no, gid, viewer_id=viewer_id):
        try:
            number = int(bet.get('BetNo'))
            money = float(bet.get('BetMoney') or 0)
        except (TypeError, ValueError, OverflowError):
            continue
        if money > 0 and math.isfinite(money) and _monitor_bet_visible(bet, visible):
            yield bet, number, money


def _current_period_bet_stats(period_no, game_id=None, viewer_id=0, visible=None):
    """当前期注单聚合：注额按 BetNo/MarketTypeId 汇总，并按游戏隔离。"""
    gid = game_id_from_sources({'GameId': game_id} if game_id else None)
    bet_meta = {int(r['BetNo']): r for r in _monitor_game_odds(None, gid)}
    stake_by_betno = {}
    stake_by_market = {}
    total_stake = 0.0
    for _, bet_no, money in _current_monitor_rows(period_no, gid, viewer_id=viewer_id, visible=visible):
        if bet_no not in bet_meta:
            continue
        market_type = int(bet_meta[bet_no].get('MarketTypeId', 2001))
        stake_by_betno[bet_no] = round(stake_by_betno.get(bet_no, 0.0) + money, 2)
        stake_by_market[market_type] = round(stake_by_market.get(market_type, 0.0) + money, 2)
        total_stake += money
    return bet_meta, stake_by_betno, stake_by_market, round(total_stake, 2)


def _monitor_total_stat_data(base_rows, bet_meta, stake_by_betno):
    """右侧总计表：名次行聚合该名次全部玩法；冠亚和三行按 MarketTypeId 精确聚合。"""
    out = []
    for row in base_rows:
        item = dict(row)
        mt = int(row.get('MarketTypeId', 0))
        total = 0.0
        for bet_no, money in stake_by_betno.items():
            row_mt = int(bet_meta.get(bet_no, {}).get('MarketTypeId', 0))
            if mt in (2001, 2002, 2003):
                hit = row_mt == mt
            else:
                hit = bet_no // 1000 == mt
            if hit:
                total += money
        item['SumMoney'] = round(total, 2)
        out.append(item)
    return out


@lru_cache(maxsize=1)
def _game_catalog_families():
    path = os.path.join(BASE, '..', 'docs', 'data', 'game-catalog.json')
    with open(path, encoding='utf-8') as f:
        return json.load(f)['families']


def catalog_games():
    return {game['id']: game['name']
            for family in _game_catalog_families().values() for game in family['games']}


@lru_cache(maxsize=9)
def _catalog_market_by_betno(game_id):
    for family in _game_catalog_families().values():
        if any(game['id'] == game_id for game in family['games']):
            return {item['bet_no']: market['id']
                    for market in family['bet_markets'] for item in market['items']}
    return {}


def _catalog_market_rows(game_id, rows):
    # Blueprints supply odds and display fields; the Go seed catalog owns market IDs.
    market_by_betno = _catalog_market_by_betno(int(game_id))
    for row in rows:
        try:
            number = int(row.get('BetNo'))
        except (TypeError, ValueError):
            continue
        if number in market_by_betno:
            yield dict(row, BetNo=number, MarketTypeId=market_by_betno[number])


def _monitor_game_odds_catalog(game_id):
    """monitor 使用的游戏赔率行：优先真实 GetPageInit 蓝图，其次会员 GetBetData 蓝图。

    type1 会员蓝图只覆盖两面盘等常见玩法，赛车 monitor 还需要 base_odds 里的
    冠亚和/名次数字玩法；非 type1 不能混入赛车 base_odds。
    """
    direct_rows = []
    mon_bp = game_blueprint(game_id, 'GetPageInit')
    if mon_bp and isinstance(mon_bp.get('Data'), dict):
        direct_rows = (((mon_bp['Data'].get('MainData') or {}).get('OddsData')) or [])
    if direct_rows:
        rows = [dict(x) for x in direct_rows]
        gtype = int(game_config(game_id).get('GameType', 1))
        if gtype in (1, 3):
            # 真实 GetPageInit 只返回当前首标签视图：2003 仅冠亚和 21 行、2203 仅正码 26 行。
            # monitor 切玩法时不能直接拿首标签蓝图冒充全量盘口；必须并入该游戏完整赔率行，
            # 其中 type1 还要补 base_odds 的冠亚和/名次数字玩法，type3 用 A1 已补齐的 320 行。
            merged = {}
            order = []
            source_rows = list(rows)
            if gtype == 1:
                source_rows = list(base_odds()) + list(game_odds_rows(game_id, catalog_only=True)) + source_rows
            else:
                source_rows = list(game_odds_rows(game_id, catalog_only=True)) + source_rows
            for row in source_rows:
                try:
                    bn = int(row.get('BetNo'))
                except Exception:
                    continue
                if bn not in merged:
                    order.append(bn)
                merged[bn] = row
            rows = [merged[bn] for bn in order]
    else:
        bp_rows = game_odds_rows(game_id, catalog_only=True)
        if int(game_config(game_id).get('GameType', 1)) == 1:
            merged = {}
            order = []
            for row in list(base_odds()) + list(bp_rows):
                try:
                    bn = int(row.get('BetNo'))
                except Exception:
                    continue
                if bn not in merged:
                    order.append(bn)
                merged[bn] = row
            rows = [merged[bn] for bn in order]
        else:
            rows = bp_rows
    return list(_catalog_market_rows(game_id, rows))


@lru_cache(maxsize=8)
def _agent_2001_handicap_odds(handicap_id):
    racing = _game_catalog_families()['racing']
    handicap = 'ABCDEFGHI'[handicap_id - 1]
    by_group = {}
    for group in racing.get('setting_groups', []):
        odds = group.get('handicaps', {}).get(handicap, {}).get('odds')
        if odds is not None:
            by_group[group['id']] = odds
    return {
        item['bet_no']: by_group[item['setting_group']]
        for market in racing.get('bet_markets', [])
        for item in market['items'] if item['setting_group'] in by_group
    }


def _monitor_game_odds(period_no, game_id, display_prices=None):
    st = _state()
    adjust = st.get('adjust', {})
    out = []
    for row in _monitor_game_odds_catalog(game_id):
        item = dict(row)
        try:
            bet_no = int(item.get('BetNo'))
        except Exception:
            continue
        adj = adjust.get('%s:%s' % (game_id, bet_no), adjust.get(str(bet_no)))
        if adj:
            item['Odds'] = adj
        elif display_prices and bet_no in display_prices:
            item['DisplayOdds'] = display_prices[bet_no]
        # 会员蓝图字段叫 OddsExtend（"2.9829,3.9829"）；代理/管理 monitor 字段叫
        # OddsExtension（[2.9829, 3.9829]），类型不同，必须按 monitor 契约转换。
        if 'OddsExtension' not in item and 'OddsExtend' in item:
            item['OddsExtension'] = _odds_extension_list(item.get('OddsExtend'))
        out.append(item)
    return out


def _odds_extension_list(value):
    """把会员蓝图的扩展赔率转成 monitor 契约的数值数组；无值为 None。"""
    if isinstance(value, list):
        return value
    if not value:
        return None
    try:
        return [float(x) for x in str(value).split(',') if str(x).strip()]
    except Exception:
        return None


def _sum_mts(stake_by_market, mts):
    return round(sum(v for mt, v in stake_by_market.items() if mt in mts), 2)


def _type2_monitor_total_stat_data(stake_by_market):
    """时时彩 monitor 右侧汇总行，结构对齐 2103 真实 GetPageInit 蓝图。

    聚合为推断：第一球=该球全部玩法(1011-1014)，总和-龙虎和=总和大小单双+各球龙虎和。
    """
    def ball(n):
        return _sum_mts(stake_by_market, {n * 10 + x for x in (1, 2, 3, 4)})
    rows = [
        (101, '第一球', ball(101)), (102, '第二球', ball(102)), (103, '第三球', ball(103)),
        (104, '第四球', ball(104)), (105, '第五球', ball(105)),
        (1004, '总和-龙虎和', _sum_mts(stake_by_market, {1002, 1003, 1014, 1024, 1034, 1044, 1125, 1135, 1145})),
        (1125, '前三', stake_by_market.get(1125, 0.0)),
        (1135, '中三', stake_by_market.get(1135, 0.0)),
        (1145, '后三', stake_by_market.get(1145, 0.0)),
    ]
    return [
        {'MarketTypeId': mt, 'MarketTypeName': name, 'SumMoney': round(val, 2)}
        for mt, name, val in rows
    ]


# type3 快乐彩 monitor 标签分组，照抄真实前端 type3 G.marketTypeId。
_TYPE3_MONITOR_GROUPS = {
    'zhengm': [{4201}, {4002, 4003, 4006}],
    'liangm': [{4012, 4013, 4016, 4017}, {4032, 4033, 4036, 4037}, {4052, 4053, 4056, 4057},
               {4072, 4073, 4076, 4077}, {4022, 4023, 4026, 4027}, {4042, 4043, 4046, 4047},
               {4062, 4063, 4066, 4067}, {4082, 4083, 4086, 4087}, {4002, 4003, 4006, 4014, 4024, 4034, 4044}],
    'first': [{4011}, {4012, 4013, 4016, 4017, 4018, 4019, 4014}],
    'second': [{4021}, {4022, 4023, 4026, 4027, 4028, 4029, 4024}],
    'third': [{4031}, {4032, 4033, 4036, 4037, 4038, 4039, 4034}],
    'fourth': [{4041}, {4042, 4043, 4046, 4047, 4048, 4049, 4044}],
    'fifth': [{4051}, {4052, 4053, 4056, 4057, 4058, 4059}],
    'sixth': [{4061}, {4062, 4063, 4066, 4067, 4068, 4069}],
    'seventh': [{4071}, {4072, 4073, 4076, 4077, 4078, 4079}],
    'eighth': [{4081}, {4082, 4083, 4086, 4087, 4088, 4089}],
    'other': [{4310, 4330, 4350, 4360, 4320, 4340}],
}
_TYPE3_TAB_ORDER = ['zhengm', 'liangm', 'first', 'second', 'third', 'fourth', 'fifth', 'sixth', 'seventh', 'eighth', 'other']


def _type3_group_market_types(tab):
    mts = set()
    for g in _TYPE3_MONITOR_GROUPS[tab]:
        mts |= g
    return mts


def _type3_group_stake(stake_by_market, tab):
    return _sum_mts(stake_by_market, _type3_group_market_types(tab))


def _type3_monitor_total_stat_data(stake_by_market):
    """快乐彩 monitor 右侧汇总行，结构对齐 2203 真实 GetPageInit 蓝图。聚合为推断。"""
    def ball(n):
        # 第 N 球 stat(401-408)聚合该球全部玩法(4011-4019 段)
        base = 400 + n
        mts = {base * 10 + x for x in range(1, 10)}
        return _sum_mts(stake_by_market, mts)
    rows = [(400 + n, '第%s球' % '一二三四五六七八'[n - 1], ball(n)) for n in range(1, 9)]
    rows += [
        (4002, '总数大小', stake_by_market.get(4002, 0.0)),
        (4003, '总数单双', stake_by_market.get(4003, 0.0)),
        (4006, '总数尾大小', stake_by_market.get(4006, 0.0)),
        (4201, '正码', stake_by_market.get(4201, 0.0)),
        (4310, '任选二', stake_by_market.get(4310, 0.0)),
        (4320, '任选二连组', stake_by_market.get(4320, 0.0)),
        (4330, '任选三', stake_by_market.get(4330, 0.0)),
        (4340, '选三前组', stake_by_market.get(4340, 0.0)),
        (4350, '任选四', stake_by_market.get(4350, 0.0)),
        (4360, '任选五', stake_by_market.get(4360, 0.0)),
    ]
    return [
        {'MarketTypeId': mt, 'MarketTypeName': name, 'SumMoney': round(val, 2)}
        for mt, name, val in rows
    ]


def _type4_monitor_total_stat_data(stake_by_market):
    """快三 monitor 右侧汇总行，顺序和名称对齐 2300 真实 GetPageInit。"""
    rows = [
        (13001, '点数'), (13002, '大小'), (13003, '单双'), (13010, '全骰'),
        (13011, '围骰'), (13021, '三军/鱼虾蟹'), (13030, '长牌'), (13037, '短牌'),
    ]
    return [
        {'MarketTypeId': mt, 'MarketTypeName': name, 'SumMoney': round(stake_by_market.get(mt, 0.0), 2)}
        for mt, name in rows
    ]


def _type4_recent_draw_result_data(game_id):
    """快三 monitor 右侧近期开奖结果，字段对齐真实 RecentDrawResultData。"""
    out = []
    for row in recent_draws(20, game_id):
        nums = row.get('numbers') or []
        if len(nums) < 3:
            continue
        out.append({
            'PeriodNo': int(row['PeriodNo']), 'Ball1': nums[0], 'Ball2': nums[1], 'Ball3': nums[2],
            'SumValue': row.get('SumValue'), 'BigSmall': row.get('BigSmall'), 'SingleDouble': row.get('SingleDouble'),
        })
    return out


# ---------- 代理端盈亏统计（stat） ----------
STAT_DEFAULT_SHARE_RATE = 0.05


def _round_money(v):
    # 财务金额保留数据库 NUMERIC(18,6) 精度；先消除二进制浮点尾差，再半入（远离零）。
    from decimal import Decimal, ROUND_HALF_UP
    x = round(float(v or 0), 8)
    out = float(Decimal(str(x)).quantize(Decimal('0.000001'), rounding=ROUND_HALF_UP))
    return 0.0 if out == -0.0 else out


def _bet_effective_money(row):
    """注单实际计额。组合/多倍注单优先用 TotalBetMoney；旧数据只有单注金额。"""
    try:
        total = float(row.get('TotalBetMoney') or 0)
        if total > 0:
            return total
    except Exception:
        pass
    try:
        money = float(row.get('BetMoney') or 0)
    except Exception:
        return 0.0
    try:
        units = int(row.get('BetUnitCount') or 1)
    except Exception:
        units = 1
    return money * max(1, units)


def _stat_share_rate():
    """本地盈亏统计占成率。

    早期非空 schema 样本可反推出 RiskMoney=BetMoney*5%。当前共享注单尚未记录
    层级占成，先用该证据推断值；F2 完成层级资金模型后可经 state.finance 覆盖。
    """
    st = _state()
    fin = st.get('finance') if isinstance(st.get('finance'), dict) else {}
    for v in (fin.get('stat_share_rate'), st.get('stat_share_rate')):
        try:
            rate = float(v)
            if 0 <= rate <= 1:
                return rate
        except Exception:
            pass
    return STAT_DEFAULT_SHARE_RATE


def _stat_game_odds(game_id):
    """stat 使用的完整赔率元数据；type1 合并基础盘口，非 type1 不串赛车。"""
    rows = [dict(x) for x in game_odds_rows(game_id)]
    if int(game_config(game_id).get('GameType', 1)) == 1:
        merged = {}
        order = []
        for row in list(base_odds()) + rows:
            try:
                bn = int(row.get('BetNo'))
            except Exception:
                continue
            if bn not in merged:
                order.append(bn)
            merged[bn] = dict(row)
        rows = [merged[bn] for bn in order]
    st = _state()
    adjust = st.get('adjust', {}) if isinstance(st.get('adjust'), dict) else {}
    out = []
    for item in _catalog_market_rows(game_id, rows):
        bn = item['BetNo']
        adj = adjust.get('%s:%s' % (game_id, bn), adjust.get(str(bn)))
        if adj:
            item['Odds'] = adj
        out.append(item)
    return out


def _stat_market_groups(game_type):
    """stat 顶部“货量”分组，按各游戏真实 stat.html 标签。"""
    if int(game_type) == 2:
        return [
            {n * 10 + 1 for n in range(101, 106)},
            {1002, 1003} | {n * 10 + x for n in range(101, 106) for x in (2, 3)},
            {n * 10 + 4 for n in range(101, 106)},
            {1125}, {1135}, {1145},
        ]
    if int(game_type) == 3:
        return [
            {n * 10 + 1 for n in range(401, 409)},
            {4201},
            {4002, 4003, 4006} | {n * 10 + x for n in range(401, 409) for x in (2, 3, 6, 7)},
            {n * 10 + 9 for n in range(401, 409)},
            {n * 10 + 8 for n in range(401, 409)},
            {n * 10 + 4 for n in range(401, 405)},
            {4310, 4320, 4330, 4340, 4350, 4360},
        ]
    if int(game_type) == 4:
        return [
            {13001}, {13002, 13003}, {13010, 13011}, {13021, 13041}, {13030, 13037},
        ]
    return [
        {n * 10 + 1 for n in range(201, 211)},
        {n * 10 + x for n in range(201, 211) for x in (2, 3, 4)},
        {2001, 2002, 2003},
    ]


def _stat_default_market_types(game_type):
    return {2: '1011', 3: '4011', 4: '13001'}.get(int(game_type), '2011')


def _parse_stat_market_filter(query, game_type):
    raw = str(_query_value(query, 'marketTypeIds', _query_value(query, 'MarketTypeIds', '')) or '').strip()
    if not raw:
        raw = _stat_default_market_types(game_type)
    out = set()
    for part in raw.replace('[', '').replace(']', '').replace('"', '').split(','):
        try:
            out.add(int(part.strip()))
        except Exception:
            pass
    return out or {int(_stat_default_market_types(game_type))}


def _bet_water_rate(row):
    for key in ('MemberReturnWaterRate', 'ReturnWaterRate', 'WaterRate'):
        try:
            rate = float(row.get(key) or 0)
            if rate:
                return rate
        except Exception:
            pass
    return 0.0


def _current_bet_rows_for_stat(period_no, game_id, viewer_id=0, visible=None):
    rows = []
    meta_rows = _stat_game_odds(game_id)
    meta = {int(r['BetNo']): r for r in meta_rows}
    for bet, from_go in _monitor_fund_rows(period_no, game_id, viewer_id=viewer_id):
        try:
            if bet.get('IsCancel') or bet.get('IsSell') or bet.get('IsCompanyOuterBet'):
                continue
            bet_no = int(bet.get('BetNo'))
        except Exception:
            continue
        money = float(bet.get('BetMoney') or 0) if from_go else _bet_effective_money(bet)
        if money <= 0 or bet_no not in meta or not _monitor_bet_visible(bet, visible):
            continue
        rows.append((bet, bet_no, money, meta[bet_no]))
    return rows, meta_rows


def _bet_display_name(bet, bet_no, game_id):
    name = (bet.get('BetNoFullName') or bet.get('BetNoName') or '') if isinstance(bet, dict) else ''
    if name:
        return name
    if int(game_config(game_id).get('GameType', 1)) == 1:
        return betno_name(bet_no)
    return str(bet_no)


def api_stat_get_bet_data(query, game_id=None, *, is_admin=False):
    """管理/代理端 Stat/GetBetData：真实 schema + 共享注单动态货量/盈亏。

    非空行计算口径（由早期非空 schema 样本反推，F2 后续接层级资金）：
    RiskMoney=下注金额*占成率；AvgOdds=注额加权平均赔率；
    MaxLoss=RiskMoney*AvgOdds；ProfitMoney=RiskMoney-MaxLoss；
    PreProfitMoney=同 MarketType 总占成+总退水-本项 MaxLoss-DiffMaxLoss。
    当前本地无赔率历史差与补货，DiffMaxLoss/AllSellMoney 为 0。
    """
    gid = game_id_from_sources(query, {'GameId': game_id} if game_id else None)
    cfg = game_config(gid)
    gtype = int(cfg.get('GameType', 1))
    info = period_info(game_id=gid)
    prev = draw_info(info['prev_no'], gid)
    st = _state()
    closed = bool(info['is_closed'] or _game_fast_closed(st, gid))
    mt_filter = _parse_stat_market_filter(query, gtype)
    viewer_id, visible = _monitor_scope(query, admin=is_admin)
    bet_rows, meta_rows = _current_bet_rows_for_stat(info['period_no'], gid, viewer_id=viewer_id, visible=visible)
    meta_by_no = {int(r['BetNo']): r for r in meta_rows}
    share_rate = _stat_share_rate()

    # 顶部货量不受当前 radio 过滤影响；按 stat.html 各分组统计原始计额。
    stake_by_market = {}
    for _bet, _bn, money, meta in bet_rows:
        mt = int(meta.get('MarketTypeId') or 0)
        stake_by_market[mt] = round(stake_by_market.get(mt, 0.0) + money, 2)
    sum_money = [_round_money(sum(v for mt, v in stake_by_market.items() if mt in group))
                 for group in _stat_market_groups(gtype)]

    # 每个 MarketTypeId 是互斥盘口；预计盈亏要用同盘口全部注单对冲。
    market_totals = {}
    for bet, bn, money, meta in bet_rows:
        mt = int(meta.get('MarketTypeId') or 0)
        odds = float(bet.get('Odds') or meta.get('Odds') or 0)
        water = -money * _bet_water_rate(bet) / 100.0
        cur = market_totals.setdefault(mt, {'risk': 0.0, 'water': 0.0})
        cur['risk'] += money * share_rate
        cur['water'] += water

    grouped = {}
    order = []
    for bet, bn, money, meta in bet_rows:
        mt = int(meta.get('MarketTypeId') or 0)
        if mt not in mt_filter:
            continue
        if bn not in grouped:
            order.append(bn)
            grouped[bn] = {'count': 0, 'money': 0.0, 'weighted': 0.0, 'water': 0.0,
                           'names': [], 'meta': meta, 'bets': []}
        g = grouped[bn]
        odds = float(bet.get('Odds') or meta.get('Odds') or 0)
        g['count'] += 1
        g['money'] += money
        g['weighted'] += money * odds
        g['water'] += -money * _bet_water_rate(bet) / 100.0
        g['names'].append(_bet_display_name(bet, bn, gid))
        g['bets'].append(bet)

    datas = []
    for idx, bn in enumerate(order, 1):
        g = grouped[bn]
        meta = g['meta']
        mt = int(meta.get('MarketTypeId') or 0)
        money = g['money']
        avg_odds = (g['weighted'] / money) if money else 0.0
        risk = money * share_rate
        max_loss = risk * avg_odds
        profit = risk - max_loss
        totals = market_totals.get(mt, {'risk': 0.0, 'water': 0.0})
        diff_max_loss = 0.0
        pre_profit = totals['risk'] + totals['water'] - max_loss - diff_max_loss
        first_bet = g['bets'][0] if g['bets'] else {}
        datas.append({
            'SerialNumber': idx,
            'MarketTypeId': mt,
            'BetNo': bn,
            'BetNoFullName': g['names'][0] if g['names'] else str(bn),
            'BetCount': g['count'],
            'BetMoney': _round_money(money),
            'RiskMoney': _round_money(risk),
            'WaterMoney': _round_money(g['water']),
            'AvgOdds': round(avg_odds, 9),
            'Odds': float(meta_by_no.get(bn, meta).get('Odds') or 0),
            'MaxLoss': _round_money(max_loss),
            'DiffMaxLoss': _round_money(diff_max_loss),
            'ProfitMoney': _round_money(profit),
            'PreProfitMoney': _round_money(pre_profit),
            'AllSellMoney': 0,
            'SellCompanyOdds': [],
            'SettingValue': 0,
            'BetChildIds': first_bet.get('BetChildIds') or first_bet.get('ChildItem') or '',
        })

    # 今日盈亏按已结算注单反推代理侧收益；未结算不进今日已实现盈亏。
    today_profit = 0.0
    today = time.strftime('%Y-%m-%d')
    for bet in _bets():
        try:
            if int(bet.get('GameId') or GAME_ID) != gid or int(bet.get('SettleStatus') or 0) != 1:
                continue
        except Exception:
            continue
        if str(bet.get('SettleTime') or bet.get('BetTime') or '')[:10] != today:
            continue
        money = _bet_effective_money(bet)
        try:
            result_money = float(bet.get('ResultMoney') or 0)
        except Exception:
            result_money = 0.0
        today_profit += (money - result_money) * share_rate

    cur = {
        'PeriodNo': int(info['period_no']), 'PeriodStatus': 2 if closed else 1,
        'IsOpened': True, 'IsClosed': closed, 'IsDrawed': False, 'IsSettled': False,
        'DrawNumber': None, 'CloseCountDown': int(info['close_cd']), 'DrawCountDown': int(info['draw_cd']),
    }
    data = {
        'Level': 1 if is_admin else 2,
        'TodayProfit': _round_money(today_profit),
        'IsReadOnly': False,
        'IsOpenSellCompanyFunction': False,
        'IsAllowSell': False,
        'HandicapIds': [1, 2, 3, 4, 5, 6, 7, 8, 9],
        'CurrentPeriodNo': int(info['period_no']),
        'CurrentPeriod': cur,
        'LastDrawPeriodNo': int(info['prev_no']),
        'LastDrawNumbers': prev['numbers'],
        'ProxyList': None,
    }
    if gtype == 4:
        data['RecentDrawResultData'] = _type4_recent_draw_result_data(gid)
    else:
        data['DoubleDragon'] = dragon_list(gid)
        if gtype in (2, 3):
            data['RecentDrawResult'] = None
    data.update({
        'SellCompanyNames': None,
        'SumMoney': sum_money,
        'Datas': datas,
    })
    return resp(data)


def _stat_market_category_rows(game_id):
    rows = []
    seen = set()
    for row in _stat_game_odds(game_id):
        mt = int(row.get('MarketTypeId') or 0)
        if not mt or mt in seen:
            continue
        seen.add(mt)
        rows.append({'MarketCategoryId': mt, 'CategoryName': str(mt)})
    return rows


def api_stat_sell_detail_initial(query, game_id=None):
    """代理端 Stat/SellDetailInitial。

    真实裸调证据：Status=2「传入的期号错误：0」。本地普通会员注单不是补货，
    只有显式 IsSell/IsCompanyOuterBet 的共享注单才进入补货明细，避免伪造业务。
    """
    gid = game_id_from_sources(query, {'GameId': game_id} if game_id else None)
    raw_period = _query_value(query, 'periodNo', _query_value(query, 'PeriodNo', '0'))
    try:
        period_no = int(str(raw_period or '0'))
    except Exception:
        period_no = 0
    if not period_no:
        return {'Status': 2, 'Data': '传入的期号错误：0'}
    mt_filter = _parse_stat_market_filter(query, int(game_config(gid).get('GameType', 1)))
    mc_raw = str(_query_value(query, 'marketCategoryIds', '') or '').strip()
    try:
        mc_filter = int(mc_raw) if mc_raw else 0
    except Exception:
        mc_filter = 0
    meta = {int(r['BetNo']): r for r in _stat_game_odds(gid)}
    rows = []
    periods = set()
    for bet in _bets():
        try:
            if int(bet.get('GameId') or GAME_ID) != gid:
                continue
            pno = int(bet.get('PeriodNo') or 0)
            bn = int(bet.get('BetNo'))
        except Exception:
            continue
        if pno:
            periods.add(pno)
        if pno != period_no:
            continue
        if not (bet.get('IsSell') or bet.get('IsCompanyOuterBet')):
            continue
        mt = int((meta.get(bn) or {}).get('MarketTypeId') or bet.get('MarketTypeId') or 0)
        if mt not in mt_filter and not mc_filter:
            continue
        if mc_filter and mt != mc_filter:
            continue
        money = _bet_effective_money(bet)
        rows.append({
            'BetId': bet.get('BetId'), 'BetWayName': bet.get('BetWayName') or '补货',
            'BetNo': bn, 'BetNoFullName': _bet_display_name(bet, bn, gid),
            'BetChildIds': bet.get('BetChildIds') or '', 'BetTime': bet.get('BetTime') or '',
            'OperatorAccount': bet.get('OperatorAccount') or bet.get('Account') or '',
            'SellCompanySystemName': bet.get('SellCompanySystemName') or '',
            'SellAccount': bet.get('SellAccount') or '',
            'BetMoney': _round_money(money), 'HandicapName': bet.get('HandicapName') or 'A',
            'Odds': float(bet.get('Odds') or 0), 'MemberReturnWaterRate': _bet_water_rate(bet),
            'IsCancel': 1 if bet.get('IsCancel') else 0,
            'SettleStatus': int(bet.get('SettleStatus') or 0),
            'IsDisplayActionButton': bool(bet.get('IsDisplayActionButton')),
            'LogicDate': str(bet.get('LogicDate') or str(bet.get('BetTime') or '')[:10].replace('-', '')),
            'PeriodNo': pno, 'MarketCategoryId': mt,
        })
    if period_no not in periods:
        periods.add(period_no)
    return resp({
        'PeriodNo': period_no,
        'MarketCategorys': _stat_market_category_rows(gid),
        'Periods': sorted(periods, reverse=True),
        'Datas': rows,
        'Details': [],
        'SellDetails': [],
    })


def _monitor_proxy_list(query):
    """monitor ProxyList=当前账号的上级代理链（Key=MemberId, Value=自定义账号）。
    真实证据：zzkk688888（顶层代理）为 null——没有上级代理可选；
    下级代理应列出其上级链。无上级时返回 None，与真实一致。"""
    row = _agent_row_from_session(query)
    if not row:
        return None
    rows = (_state().get('agent_accounts') or [])
    by_id = {}
    for r in rows:
        try:
            by_id[int(r.get('MemberId') or 0)] = r
        except Exception:
            pass
    out = []
    cur = row
    for _ in range(12):
        try:
            pid = int(cur.get('ParentId') or 0)
        except Exception:
            pid = 0
        parent = by_id.get(pid)
        if not pid or not parent:
            break
        if int(parent.get('MemberLevel') or 99) >= 11:
            break
        out.append({'Key': pid, 'Value': parent.get('CustomAccount') or parent.get('Account') or str(pid)})
        cur = parent
    return out or None


def _monitor_company_level1_proxy_list():
    """公司即时注单下拉是一级代理，不是当前登录账号的上级链。

    模板按 ProxyList 决定「选择一级代理」是否出现。代理端无上级时仍由
    _monitor_proxy_list 返回空，不在这里补公司名下的一级代理。
    """
    out = []
    seen = set()
    for row in _agent_account_rows():
        try:
            level = int(row.get('MemberLevel') or 0)
            mid = int(row.get('MemberId') or 0)
        except Exception:
            continue
        if level != 2 or mid <= 0 or mid in seen:
            continue
        seen.add(mid)
        out.append({
            'Key': mid,
            'Value': row.get('CustomAccount') or row.get('Account') or str(mid),
        })
    out.sort(key=lambda item: (str(item['Value']), item['Key']))
    return out or None


def _monitor_viewer_level(end, query):
    """Display context only; keep the existing fixture for callers without a viewer."""
    if end == 'admin':
        return 1
    if end == 'agent':
        mid = _query_value(query or {}, '_local_memberid', '')
        if mid:
            row = session_account_row(mid, 'agent', snapshot=state_snapshot(), allow_operator=False)
            if row and row.get('MemberLevel') is not None:
                return int(row['MemberLevel'])
    return None


def _monitor_detail_rows(gid, period, bet_no, action, viewer_id=0, visible=None):
    if action == 'stat.detail':
        # Drill down into the same effective stakes as the selected statistics row.
        stat_rows, _ = _current_bet_rows_for_stat(period, gid, viewer_id=viewer_id, visible=visible)
        for bet, number, money, _ in stat_rows:
            if number == bet_no:
                yield bet, money
        return
    for bet, number, money in _current_monitor_rows(period, gid, viewer_id=viewer_id, visible=visible):
        if number == bet_no:
            yield bet, money


def api_monitor_bet_list(query, game_id=None, viewer_level=None, is_admin=False):
    """代理 monitor 行内注单明细 dialog。

    真实裸调证据为 Status:2 参数错误bl1；带 betNo 的成功 schema 由
    betdetail 模板契约和已有真实响应结构确定。行数据只取当前游戏本地注单，
    没有注单时返回合法空列表，不借用其它游戏的演示行。
    """
    gid = game_id_from_sources(query, {'GameId': game_id} if game_id else None)
    bet_no_raw = str(_query_value(query, 'betNo', '') or '').strip()
    if not bet_no_raw:
        return {'Status': 2, 'Data': '参数错误bl1'}
    try:
        want_bet_no = int(bet_no_raw)
    except Exception:
        return {'Status': 2, 'Data': '参数错误bl1'}
    cfg = game_config(gid)
    page_index = _query_int(query, 'pageIndex', 1)
    page_size = _query_int(query, 'pageSize', 20)
    # 即时注单详情是 monitor 行内弹窗：前端只传 betNo/subCompanyId，按期号语义推断
    # 服务端只看当前期、且只回该投注项的注单。早期本地实现忽略 betNo 直接回全量，
    # 导致“冠亚和 3”的弹窗里出现“第三名 龙”，属已确认的仿真缺陷。
    cur_period = str(period_info(game_id=gid)['period_no'])
    viewer_id, visible = _monitor_scope(query, admin=is_admin)
    all_rows = []
    for b, money in _monitor_detail_rows(gid, cur_period, want_bet_no, _query_value(query, 'action', ''),
                                         viewer_id=viewer_id, visible=visible):
        all_rows.append({
            'BetId': b.get('BetId'), 'HandicapName': b.get('HandicapName') or 'A',
            'BetNoFullName': b.get('BetNoFullName') or b.get('BetNoName') or '',
            'BetTime': b.get('BetTime') or '', 'MemberAccount': b.get('Account') or '',
            'BetMoney': money, 'Odds': b.get('Odds') or 0,
            'ReturnWaterRate': 0.5, 'OddsExtension': '',
            'Lv2Account': b.get('Lv2Account', ''), 'Lv3Account': b.get('Lv3Account', ''), 'Lv4Account': b.get('Lv4Account', ''), 'Lv5Account': b.get('Lv5Account', ''),
            'Lv6Account': b.get('Lv6Account', ''), 'Lv7Account': b.get('Lv7Account', ''), 'Lv8Account': b.get('Lv8Account', ''), 'Lv9Account': b.get('Lv9Account', ''), 'Lv10Account': b.get('Lv10Account', ''),
            'HoldMoney': money, 'SellStatus': '-',
            'BetStatus': b.get('ResultStatus') or '未结算',
        })
    start = max(0, (page_index - 1) * page_size)
    rows = all_rows[start:start + page_size]
    page_count = max(1, (len(all_rows) + page_size - 1) // page_size)
    total_money = round(sum(float(x['BetMoney']) for x in all_rows), 2)
    return resp({
        'BetList': rows,
        'GameList': [{'GameId': cfg['GameId'], 'GameName': cfg['GameName']}],
        'Details': [],
        'RecordCount': len(all_rows),
        'PageCount': page_count,
        'Condition': {
            'PageIndex': page_index, 'PageSize': page_size,
            'RecordCount': len(all_rows), 'PageCount': page_count,
        },
        'CurrentMemberLevel': 2 if viewer_level is None else viewer_level,
        'TotalBetMoney': total_money,
        'TotalHoldMoney': total_money,
    })


def api_monitor_real_bet_list(query, game_id=None):
    """代理 monitor 注单列表滚动页。

    真实成功响应只有空列表证据；因此这里精确复刻其外层 schema，
    当前游戏/勾选状态/查询条件按上下文动态生成，不用旧假注单冒充真实行结构。
    """
    gid = game_id_from_sources(query, {'GameId': game_id} if game_id else None)
    raw_ids = str(_query_value(query, 'GameIds', '') or '').strip()
    ids = []
    for part in raw_ids.split(','):
        try:
            val = int(part)
        except Exception:
            continue
        if val in GAME_CONFIGS and val not in ids:
            ids.append(val)
    if not ids:
        ids = [gid]
    page_index = _query_int(query, 'pageindex', 1)
    page_size = _query_int(query, 'pagesize', 30)
    try:
        bet_money = float(str(_query_value(query, 'betMoney', '0') or 0))
    except Exception:
        bet_money = 0.0
    game_list = []
    for cfg_gid in sorted(GAME_CONFIGS):
        cfg = GAME_CONFIGS[cfg_gid]
        game_list.append({
            'GameId': cfg['GameId'],
            'GameName': cfg['GameName'],
            'IsChecked': cfg['GameId'] in ids,
        })
    return resp({
        'CurrentGameId': gid,
        'GameList': game_list,
        'Condition': {
            'GameIds': ids,
            'SubCompanyId': int(_query_value(query, 'SubCompanyId', 0) or 0),
            'Account': str(_query_value(query, 'Account', '') or ''),
            'BetMoney': bet_money,
            'IsRefresh': int(_query_value(query, 'IsRefresh', 0) or 0),
            'PageIndex': page_index,
            'PageSize': page_size,
            'RecordCount': 0,
            'PageCount': 1,
        },
        'BetList': [],
    })


def api_monitor_init(query, game_id=None, viewer_level=None, is_admin=False, end=None):
    """管理/代理端即时注单：结构对齐真实接口，注额/盈亏/汇总由共享注单实时聚合。"""
    gid = game_id_from_sources(query, {'GameId': game_id} if game_id else None)
    st = _state()
    info = period_info(game_id=gid)
    prev = draw_info(info['prev_no'], gid)
    handicap = _query_int(query, 'handicapId', 1)
    display_prices = (
        _agent_2001_handicap_odds(handicap)
        if end == 'agent' and gid == 2001 and 2 <= handicap <= 9 else None
    )
    odds = _monitor_game_odds(info['period_no'], gid, display_prices)
    gtype = int(game_config(gid).get('GameType', 1))
    # 真实前端按当前 monitor 视图传 MarketTypeIds；非空时必须过滤。
    # type3 未显式传 MarketTypeIds 时不能暴露 320 行全量盘口：裸调/缺省视图按首标签
    # zhengm，只有 Link 且无 MarketTypeIds 时按 Link 对应玩法；显式空数组保留旧的全量语义。
    try:
        mt_raw = _query_value(query, 'MarketTypeIds', '')
        mt_filter = set(int(x) for x in json.loads(mt_raw)) if mt_raw else set()
    except Exception:
        mt_raw = ''
        mt_filter = set()
    if mt_filter:
        odds = [r for r in odds if int(r.get('MarketTypeId') or 0) in mt_filter]
    elif gtype == 3 and not mt_raw:
        link = str(_query_value(query, 'Link', '') or '').lower()
        tab = link if link in _TYPE3_MONITOR_GROUPS else 'zhengm'
        type3_filter = _type3_group_market_types(tab)
        odds = [r for r in odds if int(r.get('MarketTypeId') or 0) in type3_filter]
    closed = info['is_closed'] or _game_fast_closed(st, gid)
    dd = dragon_list(gid)
    # 结构基线（照抄真实抓取结构，动态字段用引擎值覆盖）
    base = _load_json(os.path.join(os.path.dirname(__file__), 'monitor_base.json'), {})
    viewer_id, visible = _monitor_scope(query, admin=is_admin)
    bet_meta, stake_by_betno, stake_by_market, total_stake = _current_period_bet_stats(
        info['period_no'], gid, viewer_id=viewer_id, visible=visible)
    guanyh, liangm, first5, last5 = _monitor_category_sets()
    sum_money = [
        round(sum(money for mt, money in stake_by_market.items() if mt in guanyh), 2),
        round(sum(money for mt, money in stake_by_market.items() if mt in liangm), 2),
        round(sum(money for mt, money in stake_by_market.items() if mt in first5), 2),
        round(sum(money for mt, money in stake_by_market.items() if mt in last5), 2),
    ]
    gtype = int(game_config(gid).get('GameType', 1))
    if gtype == 4:
        sum_money = [total_stake]
        total_stat = _type4_monitor_total_stat_data(stake_by_market)
    elif gtype == 2:
        # 时时彩：真实蓝图 SumMoney len=1（只有一个“整合”标签）
        sum_money = [total_stake]
        total_stat = _type2_monitor_total_stat_data(stake_by_market)
    elif gtype == 3:
        # 快乐彩：真实蓝图 SumMoney len=11（正码/两面盘/第一~八球/其他）
        sum_money = [_type3_group_stake(stake_by_market, tab) for tab in _TYPE3_TAB_ORDER]
        total_stat = _type3_monitor_total_stat_data(stake_by_market)
    else:
        total_stat = _monitor_total_stat_data(base.get('TotalStatData', []), bet_meta, stake_by_betno)
    cur = {
        'PeriodNo': int(info['period_no']), 'PeriodStatus': 2 if closed else 1,
        'IsOpened': True, 'IsClosed': bool(closed), 'IsDrawed': False, 'IsSettled': False,
        'DrawNumber': None,
        'CloseCountDown': int(info['close_cd']), 'DrawCountDown': int(info['draw_cd']),
    }
    prev_p = {
        'PeriodNo': int(info['prev_no']), 'PeriodStatus': 4, 'IsOpened': False, 'IsClosed': True,
        'IsDrawed': True, 'IsSettled': True, 'DrawNumber': prev['numbers'],
        'CloseCountDown': 0, 'DrawCountDown': 0,
    }
    odds_data = []
    paused_markets = _paused_markets(st, gid)
    for r in odds:
        bet_no = int(r['BetNo'])
        market_type = int(r['MarketTypeId'])
        total_money = round(stake_by_betno.get(bet_no, 0.0), 2)
        group_total = round(stake_by_market.get(market_type, 0.0), 2)
        # 仿真盈亏：若该 BetNo 中奖，公司净盈亏 = 盘口总进账 - 该项总赔付。
        # 赔率在业务上按含本赔付理解；切换展示盘口不改变跨盘口汇总口径。
        hold_money = round(group_total - total_money * float(r['Odds']), 2) if group_total else 0
        item = {
            'MarketTypeId': market_type, 'BetNo': bet_no, 'Odds': r.get('DisplayOdds', r['Odds']),
            'IsPaused': closed or str(market_type) in paused_markets, 'TotalMoney': total_money,
            'HoldMoney': hold_money, 'RiskMoney': 0, 'MaxLoss': 0,
        }
        # type4 真实响应每行都带 OddsExtension（多数为 null），三同号六行另有两档扩展赔率；
        # 只透传蓝图来源值，不替缺值行补常量，其他游戏类型不新增该字段。
        if 'OddsExtension' in r:
            item['OddsExtension'] = r['OddsExtension']
        odds_data.append(item)
    is_type4 = int(game_config(gid).get('GameType', 1)) == 4
    is_type3 = int(game_config(gid).get('GameType', 1)) == 3
    data = {
        'Level': base.get('Level', 1) if viewer_level is None else viewer_level,
        'IsReadOnly': base.get('IsReadOnly', False),
        'IsUseQuickOdds': True if is_admin else base.get('IsUseQuickOdds', True),
        'IsAllowSell': base.get('IsAllowSell', 1),
        'HoldSellMoney': base.get('HoldSellMoney', 0), 'HandicapIds': base.get('HandicapIds', [1, 2, 3]),
        'PrevPeriod': prev_p,
        'ProxyList': _monitor_company_level1_proxy_list() if is_admin else _monitor_proxy_list(query),
        'RecentDrawResultData': _type4_recent_draw_result_data(gid) if is_type4 else None,
        'MissData': _type3_miss_data(gid) if is_type3 else None,
        'DoubleDragonData': dd, 'FantanData': None,
        'MainData': {
            'LastDrawPeriodNo': int(info['prev_no']), 'CurrentPeriod': cur,
            'SumMoney': sum_money, 'TotalStatData': total_stat,
            'OddsData': odds_data,
            'TodayProfit': base.get('TodayProfit', 0),
        },
    }
    return resp(data)

def _type3_miss_data(game_id, ts=None):
    """快乐彩(type3)遗漏数据：1~20 每个数字连续未开出期数（0=最近期开出）。
    真实 GetPageInit 证据为 20 个整数的列表，按号码 1..20 顺序。回溯最近开奖计算。"""
    try:
        draws = recent_draws(count=60, game_id=game_id, ts=ts)
    except Exception:
        draws = []
    misses = []
    for num in range(1, 21):
        cnt = 0
        for d in draws:
            nums = d.get('numbers') or []
            if num in nums:
                break
            cnt += 1
        else:
            pass
        misses.append(cnt)
    return misses


def _game_fast_closed(st, gid):
    """按游戏停押判定。fast_closed 是 FastClose/FastOpen 的按游戏状态；
    遗留全局 paused/open 仍兼容（验证种子直接用它们构造停押态）。"""
    try:
        gid = int(gid or 0)
    except Exception:
        gid = 0
    fc = st.get('fast_closed') or {}
    if str(gid) in fc:
        return bool(fc[str(gid)])
    return bool(st.get('paused')) or not st.get('open', True)


def _paused_markets(st, gid):
    return (st.get('paused_markets') or {}).get(str(gid), {})


def api_update_market_status(body, gid, query=None):
    try:
        paused = str(_case_value(body, 'isPaused'))
        ids = json.loads(_case_value(body, 'marketTypeIds'))
        if paused not in ('0', '1') or not isinstance(ids, list) or not ids:
            raise ValueError
        ids = {int(str(value)) for value in ids}
        known = {int(row['MarketTypeId']) for row in _monitor_game_odds_catalog(gid) if row.get('MarketTypeId')}
        if not ids <= known:
            raise ValueError
    except (TypeError, ValueError):
        return {'Status': 2, 'Data': '玩法停押参数错误'}
    with _CONTROL_UPDATE_LOCK:
        if not _isolated_state():
            if (_go_sync_blocked('DAXIN_GO_CONTROL_SYNC') or
                    not sim_isolation.truthy(os.environ.get('DAXIN_GO_MARKET_CONTROL_SYNC'))):
                return {'Status': 2, 'Data': '共享玩法停押尚未启用'}
            member_id = str(_query_value(query or {}, '_local_memberid', ''))
            allowed = {value.strip() for value in os.environ.get('DAXIN_GO_MARKET_CONTROL_AGENT_IDS', '').split(',')}
            agent = None
            if member_id and member_id in allowed:
                agent = session_account_row(member_id, 'agent', snapshot=state_snapshot(), allow_operator=False)
            if not agent or int(agent.get('MemberLevel') or 0) != 2:
                return {'Status': 2, 'Data': '无权修改全局玩法停押'}
            if not _go_market_status_sync(gid, sorted(ids), paused == '1'):
                return {'Status': 2, 'Data': '玩法停押未获成交服务确认，请重试'}
        with _lock:
            st = _state()
            market_flags = st.setdefault('paused_markets', {}).setdefault(str(gid), {})
            for market in ids:
                if paused == '1':
                    market_flags[str(market)] = True
                else:
                    market_flags.pop(str(market), None)
            _save_json(STATE_FILE, st)
    return resp(None)


_GO_CONTROL_CACHE = {'token': None, 'checked': False, 'failed_until': 0}


def _go_admin_token():
    """读取 Go 管理令牌：环境变量优先，其次本机 secrets 文件。不打印值。"""
    tok = os.environ.get('DAXIN_ADMIN_TOKEN')
    if tok:
        return tok
    if not _GO_CONTROL_CACHE['checked']:
        _GO_CONTROL_CACHE['checked'] = True
        try:
            with io.open('/opt/ops/secrets/daxin.env', encoding='utf-8') as f:
                for line in f:
                    if line.startswith('DAXIN_ADMIN_TOKEN='):
                        _GO_CONTROL_CACHE['token'] = line.split('=', 1)[1].strip()
                        break
        except Exception:
            pass
    return _GO_CONTROL_CACHE['token']


def _isolated_state():
    return STATE_ISOLATED or any(
        sim_isolation.truthy(os.environ.get(name))
        for name in ('DAXIN_STATE_ISOLATED', 'DAXIN_ISOLATE_STATE')
    )


def _go_sync_blocked(switch_name):
    return os.environ.get(switch_name, '1') == '0' or _isolated_state()


def _go_market_status_sync(game_id, market_ids, paused):
    tok = _go_admin_token()
    if not tok:
        return False
    try:
        import urllib.request
        body = json.dumps({'gameId': game_id, 'marketTypeIds': market_ids, 'isPaused': paused}).encode('utf-8')
        req = urllib.request.Request((_go_config_base_url() or 'http://127.0.0.1:19000') + '/api/admin/odds/market-status', data=body, method='POST',
                                     headers={'Content-Type': 'application/json', 'X-Admin-Token': tok})
        with urllib.request.urlopen(req, timeout=2) as response:
            return response.status == 200 and json.load(response).get('Status') == 1
    except (OSError, ValueError, AttributeError):
        return False


def _go_control_sync(game_id, is_open):
    """代理停押/开盘同步到 Go game_controls。

    真实运营入口：会员 /Bet/DoBet 走 Go，Go 只认 game_controls。代理 UI 若只写
    sim 的 fast_closed，停押不会拦截 Go 下注。这里把开闭盘写穿到 Go。
    失败时静默降级（sim 本地仍生效），60 秒内不重复探测不可达的 Go。
    """
    if _go_sync_blocked('DAXIN_GO_CONTROL_SYNC'):
        return False
    if time.time() < _GO_CONTROL_CACHE['failed_until']:
        return False
    tok = _go_admin_token()
    if not tok:
        return False
    try:
        import urllib.request
        url = (_go_config_base_url() or 'http://127.0.0.1:19000') + '/api/draw/control/' + ('open' if is_open else 'close')
        body = json.dumps({'gameId': int(game_id), 'actor': 'agent-sim',
                           'reason': 'FastOpen/FastClose from agent UI'}).encode('utf-8')
        req = urllib.request.Request(url, data=body, method='POST', headers={
            'Content-Type': 'application/json', 'X-Admin-Token': tok})
        with urllib.request.urlopen(req, timeout=2) as r:
            return r.status == 200
    except Exception:
        _GO_CONTROL_CACHE['failed_until'] = time.time() + 60
        return False


_GO_ODDS_CACHE = {'failed_until': 0}
_CONTROL_UPDATE_LOCK = threading.RLock()
_ODDS_UPDATE_LOCK = threading.RLock()


def _go_odds_sync(game_id, rows):
    if not rows or _go_sync_blocked('DAXIN_GO_ODDS_SYNC'):
        return False
    if time.time() < _GO_ODDS_CACHE['failed_until']:
        return False
    tok = _go_admin_token()
    if not tok:
        return False
    try:
        import urllib.request
        items = [{
            'gameId': int(game_id),
            'betNo': int(row['BetNo']),
            'odds': float(row['Odds']),
            'isPaused': int(row.get('IsPaused') or 0),
        } for row in rows]
        body = json.dumps({'actor': 'agent-sim', 'items': items}).encode('utf-8')
        req = urllib.request.Request((_go_config_base_url() or 'http://127.0.0.1:19000') + '/api/admin/odds', data=body, method='POST', headers={
            'Content-Type': 'application/json', 'X-Admin-Token': tok})
        with urllib.request.urlopen(req, timeout=2) as r:
            return r.status == 200
    except Exception:
        _GO_ODDS_CACHE['failed_until'] = time.time() + 60
        return False


def _strict_config_number(value, allow_blank=False, blank_default=0.0):
    """严格数值解析（RIZ-1370 owner-review-3）：区分合法显式零与解析失败。

    返回 (ok, number)：int/float/数值字符串（含 "0"）合法；None/空串仅在 allow_blank 时取
    blank_default，否则失败；布尔、非数值文本、NaN/Inf 均失败——调用方必须显式拒绝，
    不得再走 _finance_float 静默转零路径。
    """
    import math
    if value is None or (isinstance(value, str) and value.strip() == ''):
        if allow_blank:
            return True, blank_default
        return False, 0.0
    if isinstance(value, bool):
        return False, 0.0
    try:
        number = float(value)
    except Exception:
        return False, 0.0
    if not math.isfinite(number):
        return False, 0.0
    return True, number


def _strict_config_int(value):
    """严格整数解析：数值/数值字符串合法，其余失败。返回 (ok, int)。"""
    if isinstance(value, bool) or value is None:
        return False, 0
    try:
        if isinstance(value, str) and not value.strip():
            return False, 0
        f = float(value)
    except Exception:
        return False, 0
    if not math.isfinite(f) or f != int(f):
        return False, 0
    return True, int(f)


def _go_config_base_url():
    """显式指定的 Go 写穿目标（隔离演练用）；缺省为空表示用共享默认。"""
    return (os.environ.get('DAXIN_GO_BASE_URL') or '').strip().rstrip('/')


def _go_config_sync_blocked():
    """QA 隔离默认不写穿共享 Go；显式指定 base url 视为有意指向，允许定向演练。"""
    if os.environ.get('DAXIN_GO_CONFIG_SYNC', '1') == '0':
        return True
    if _isolated_state() and not _go_config_base_url():
        return True
    return False


def _go_config_post(path, payload):
    """POST 写穿到 Go 管理接口。返回 (ok, errmsg)；网络/拒绝都转为显式错误串。"""
    tok = _go_admin_token()
    if not tok:
        return False, '缺少 Go 管理令牌'
    base = _go_config_base_url() or 'http://127.0.0.1:19000'
    try:
        import urllib.request
        import urllib.error
        body = json.dumps(payload).encode('utf-8')
        req = urllib.request.Request(base + path, data=body, method='POST', headers={
            'Content-Type': 'application/json', 'X-Admin-Token': tok})
        with urllib.request.urlopen(req, timeout=3) as r:
            if r.status == 200:
                return True, ''
            return False, 'Go 返回 HTTP %s' % r.status
    except urllib.error.HTTPError as e:
        detail = ''
        try:
            detail = e.read().decode('utf-8')[:200]
        except Exception:
            pass
        return False, 'Go 拒绝 HTTP %s %s' % (e.code, detail)
    except Exception as e:
        return False, '连接异常 %s' % type(e).__name__


def _go_config_post_json(path, payload):
    """POST 写穿并保留响应 JSON。返回 (ok, response_json, errmsg)。"""
    tok = _go_admin_token()
    if not tok:
        return False, {}, '缺少 Go 管理令牌'
    base = _go_config_base_url() or 'http://127.0.0.1:19000'
    try:
        import urllib.request
        import urllib.error
        body = json.dumps(payload).encode('utf-8')
        req = urllib.request.Request(base + path, data=body, method='POST', headers={
            'Content-Type': 'application/json', 'X-Admin-Token': tok})
        with urllib.request.urlopen(req, timeout=3) as r:
            raw = r.read().decode('utf-8', 'replace')
            try:
                obj = json.loads(raw) if raw else {}
            except ValueError:
                obj = {}
            if r.status == 200:
                return True, obj, ''
            return False, obj, 'Go 返回 HTTP %s' % r.status
    except urllib.error.HTTPError as e:
        detail = ''
        obj = {}
        try:
            detail = e.read().decode('utf-8')[:300]
            obj = json.loads(detail)
        except Exception:
            pass
        msg = ''
        if isinstance(obj, dict):
            msg = str(obj.get('Data') or obj.get('Message') or '')
        return False, obj if isinstance(obj, dict) else {}, ('Go 拒绝 HTTP %s %s' % (e.code, msg or detail)).strip()
    except Exception as e:
        return False, {}, '连接异常 %s' % type(e).__name__


def _strict_hold_items(hold_rows):
    """把真实表单 HoldSetting 严格转换为 Go 占成行。返回 (items, errmsg)。"""
    items = []
    for x in hold_rows or []:
        if not isinstance(x, dict):
            return [], '占成项格式错误'
        gid_ok, gid = _strict_config_int(x.get('GameId'))
        if not gid_ok or gid <= 0:
            return [], '占成游戏号非法'
        rate_ok, rate = _strict_config_number(x.get('HoldRate'))
        if not rate_ok:
            return [], u'游戏 %s 占成率须为数值' % gid
        intercept_ok, intercept = _strict_config_number(x.get('InterceptHoldRate'), allow_blank=True)
        if not intercept_ok:
            return [], u'游戏 %s 拦截占成率须为数值' % gid
        items.append({
            'gameId': gid,
            'parentHoldRate': rate,
            'interceptHoldRate': intercept,
            'isInterceptHold': bool(x.get('IsInterceptHold')),
        })
    return items, ''


def _account_go_member_id(row):
    """返回已核对的 Go 权威账户 ID；无显式映射时返回 0，强制 Go 按账号解析。"""
    try:
        return int((row or {}).get('GoMemberId') or 0)
    except Exception:
        return 0


def _create_total_hold_rate(payload):
    value = payload.get('TotalHoldRate')
    if value in (None, ''):
        value = ((payload.get('BalanceGroupSetting') or [{}])[0] or {}).get('TotalHoldRate')
    return value


def _go_account_create_sync(payload, parent_row, account, password, amount, money_type):
    """开户写穿 Go。返回 (attempted, ok, errmsg, data)。"""
    if _go_config_sync_blocked():
        return False, True, '', {}
    holds, hold_err = _strict_hold_items(payload.get('HoldSetting') or [])
    if hold_err:
        return True, False, hold_err, {}
    total_ok, total_hold = _strict_config_number(_create_total_hold_rate(payload), allow_blank=True)
    if not total_ok:
        return True, False, '线总占成须为数值', {}
    body = {
        'account': account,
        'password': password,
        'nickname': str(payload.get('Nickname') or ''),
        'memo': str(payload.get('AccountMemo') or ''),
        'parentMemberId': _account_go_member_id(parent_row),
        'parentAccount': str((parent_row or {}).get('Account') or ''),
        'memberLevel': int(payload.get('MemberLevel') or 0),
        'moneyType': int(money_type),
        'credit': float(amount),
        'totalHoldRate': total_hold,
        'handicapId': 1,
        'isMultipleBet': str(payload.get('IsMultipleBet')).lower() in ('1', 'true') or payload.get('IsMultipleBet') is True,
        'overLevelSaveDraw': str(payload.get('IsOverLevelSaveDraw')).lower() in ('1', 'true') or payload.get('IsOverLevelSaveDraw') is True,
        'holds': holds,
        'actor': 'agent-sim',
    }
    ok, obj, err = _go_config_post_json('/api/manage/account/create', body)
    if not ok:
        return True, False, err, {}
    if int(obj.get('Status') or 0) != 1:
        return True, False, str(obj.get('Data') or obj.get('Message') or 'Go 开户失败'), obj
    data = obj.get('Data') if isinstance(obj.get('Data'), dict) else {}
    try:
        if int(data.get('memberId') or 0) <= 0:
            raise ValueError
    except Exception:
        return True, False, 'Go 开户响应缺少 memberId', data
    return True, True, '', data


def _go_account_update_sync(row, fields, hold_rows=None):
    """账户资料/额度写穿 Go。返回 (attempted, ok, errmsg, data)。"""
    if _go_config_sync_blocked():
        return False, True, '', {}
    body = {
        'memberId': _account_go_member_id(row),
        'account': str((row or {}).get('Account') or ''),
        'actor': 'agent-sim',
    }
    body.update(fields or {})
    if hold_rows is not None:
        holds, hold_err = _strict_hold_items(hold_rows)
        if hold_err:
            return True, False, hold_err, {}
        body['holds'] = holds
    ok, obj, err = _go_config_post_json('/api/manage/account/update', body)
    if not ok:
        return True, False, err, {}
    if int(obj.get('Status') or 0) != 1:
        return True, False, str(obj.get('Data') or obj.get('Message') or 'Go 账户写入失败'), obj
    data = obj.get('Data') if isinstance(obj.get('Data'), dict) else {}
    return True, True, '', data


def _go_credit_setting_required(row):
    if not _go_config_sync_blocked():
        return True
    target = _go_config_base_url() or os.environ.get('DAXIN_GO_LEDGER_BASE')
    # Isolated sim with no Go target must never use the shared default.
    if _isolated_state() and not target:
        return False
    return bool(target or _account_go_member_id(row))


def _go_credit_setting(row):
    if _go_config_sync_blocked():
        return None
    ok, obj, _ = _go_config_post_json('/api/manage/account/credit-setting', {
        'memberId': _account_go_member_id(row), 'account': str(row.get('Account') or ''),
    })
    data = obj.get('Data') if ok and isinstance(obj, dict) and obj.get('Status') == 1 else None
    if not isinstance(data, dict) or type(data.get('nextDayEnabled')) is not bool:
        return None
    try:
        return {
            'Amount': float(data['credit']), 'Balance': float(data['balance']),
            'IsNextDayAmountEnabled': data['nextDayEnabled'],
            'NextDayAmount': int(data['nextDayAmount']) if data['nextDayEnabled'] else None,
        }
    except (KeyError, ValueError, TypeError):
        return None


def _go_account_status_sync(row, field, value):
    """账户状态写穿 Go。返回 (attempted, ok, errmsg)。"""
    if _go_config_sync_blocked():
        return False, True, ''
    key = {'IsDisabled': 'isDisabled', 'IsLocked': 'isLocked', 'IsPaused': 'isPaused'}.get(field)
    if not key:
        return True, False, '状态字段非法'
    body = {
        'memberId': _account_go_member_id(row),
        'account': str((row or {}).get('Account') or ''),
        key: bool(value),
        'actor': 'agent-sim',
    }
    ok, obj, err = _go_config_post_json('/api/manage/account/status', body)
    if not ok:
        return True, False, err
    if int(obj.get('Status') or 0) != 1:
        return True, False, str(obj.get('Data') or obj.get('Message') or 'Go 状态写入失败')
    return True, True, ''


def _save_draw_uses_go(row, operator):
    """A cash transfer cannot use one Go wallet and one sim wallet."""
    if os.environ.get('DAXIN_GO_READ_SOURCE') == '1':
        sources = [_go_read_source(r.get('Account'), 0, require_current=True) for r in (row, operator)]
        if sources[0] != sources[1]:
            raise ValueError('mixed cash wallet sources')
        if sources[0] == 'sim':
            return False
        if _go_config_sync_blocked():
            raise ValueError('Go cash writes disabled')
        return True
    return not _go_config_sync_blocked()


def _go_save_draw_refs(row, operator):
    return {
        'memberId': _account_go_member_id(row),
        'account': str((row or {}).get('Account') or ''),
        'operatorMemberId': _account_go_member_id(operator),
        'operatorAccount': str((operator or {}).get('Account') or ''),
    }


def _go_save_draw(row, operator, payload=None, amounts=()):
    body = _go_save_draw_refs(row, operator)
    path = '/api/manage/account/save-draw'
    if payload is None:
        path += '-balances'
    else:
        body.update({
            'saveToken': str(payload.get('SaveToken') or ''),
            'saveDrawType': int(payload.get('SaveDrawType') or 0),
            'amountList': [{'balanceGroup': bg, 'amount': amount} for bg, amount in amounts],
        })
    ok, obj, err = _go_config_post_json(path, body)
    if not ok:
        return None, err
    try:
        if obj.get('Status') != 1:
            raise ValueError
        data = obj['Data']
        data['balance'], data['operatorBalance'] = float(data['balance']), float(data['operatorBalance'])
        if not all(math.isfinite(data[k]) for k in ('balance', 'operatorBalance')):
            raise ValueError
    except (AttributeError, KeyError, ValueError, TypeError, OverflowError):
        return None, 'Go 存取款响应无有效余额'
    return data, ''


def _go_recycle_sync(row):
    """剩余额度回收写穿 Go。返回 (attempted, ok, errmsg, data)。"""
    if _go_config_sync_blocked():
        return False, True, '', {}
    body = {
        'memberId': _account_go_member_id(row),
        'account': str((row or {}).get('Account') or ''),
        'actor': 'agent-sim',
    }
    ok, obj, err = _go_config_post_json('/api/manage/account/recycle', body)
    if not ok:
        return True, False, err, {}
    if int(obj.get('Status') or 0) != 1:
        return True, False, str(obj.get('Data') or obj.get('Message') or 'Go 剩余额度回收失败'), obj
    data = obj.get('Data') if isinstance(obj.get('Data'), dict) else {}
    return True, True, '', data


def _plate_post(body, confirm=False):
    """同键重发。只有匹配本次请求的完整业务回执才允许继续。"""
    change = body['plate']
    request = dict(body, plate=dict(change, confirm=confirm))
    for _ in range(2):
        ok, obj, err = _go_config_post_json('/api/manage/member/limit-water', request)
        if isinstance(obj, dict) and obj.get('Status') == 0:
            return None, err or 'Go 拒绝盘口同步'
        if not ok or not isinstance(obj, dict) or obj.get('Status') != 1:
            continue
        try:
            result = obj['Data']
            if (result['account'] != body['account'] or result['gameId'] != body['gameId']
                    or result['memberId'] <= 0 or body['memberId'] not in (0, result['memberId'])
                    or result['requestId'] != change['requestId']
                    or result['version'] != change['expectedVersion'] + 1
                    or result['handicapId'] != change['handicapId']
                    or (confirm and result['confirmed'] is not True)
                    or len(result['items']) != len(body['items'])):
                raise ValueError
            grids = []
            for sent, saved in zip(body['items'], result['items']):
                if (saved['settingMarketId'] != sent['settingMarketId']
                        or any(float(saved[k]) != sent[k] for k in ('oneBetMin', 'oneBetMax', 'oneItemMax'))):
                    raise ValueError
                cells = saved['water']
                if [w['handicapId'] for w in cells] != list(range(1, 10)):
                    raise ValueError
                grid = []
                for cell in cells:
                    valid, rate = _strict_config_number(cell['waterRate'])
                    if not valid or rate < 0:
                        raise ValueError
                    grid.append({'HandicapId': cell['handicapId'], 'WaterRate': rate,
                                 'MarketTypeId': saved['settingMarketId']})
                hid = change['handicapId']
                if grid[hid-1]['WaterRate'] != next(w['waterRate'] for w in sent['water'] if w['handicapId'] == hid):
                    raise ValueError
                grids.append(grid)
            return grids, ''
        except (ValueError, TypeError, KeyError, StopIteration, OverflowError):
            err = '盘口回执不一致'
    return None, err or '盘口回执未确认'


def _sync_member_plate(body, payload, row, operator):
    hid = payload['EarnWaterHandicap'][0]['HandicapIds'][0]
    body['plate'] = {
        'handicapId': hid, 'allowed': _member_plate(row)[1],
        'operator': operator.get('Account', ''), 'operatorId': _account_go_member_id(operator),
        'expectedVersion': row.get('PlateVersion', 0),
    }
    # 落盘前失败时，原始账户及旧格不变，相同提交可重建同一个请求键。
    body['plate']['requestId'] = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
    grids, err = _plate_post(body)
    if not grids:
        return True, False, err
    for market, grid in zip(payload['LimitWaterSetting'], grids):
        market['WaterSetting'] = grid
    row['PlateVersion'] = body['plate']['expectedVersion'] + 1
    row['PlateConfirmation'] = body
    return True, True, ''


def _go_limit_water_sync(member_id, game_id, payload, member=None, operator=None):
    """退水/限额写穿。返回 (attempted, ok, errmsg)：attempted=False 表示按设计跳过（QA 隔离/开关关闭）。

    Go-first 语义：调用方在 attempted 且失败时必须中止本地保存并返回错误，不得静默降级。
    """
    if _go_config_sync_blocked():
        return False, True, ''
    items = []
    for item in payload.get('LimitWaterSetting') or []:
        if not isinstance(item, dict):
            return True, False, '退水限额项格式错误'
        waters = item.get('WaterSetting') or item.get('WaterSettingList') or []
        cells = []
        for w in waters:
            if not isinstance(w, dict):
                return True, False, '退水格格式错误'
            rate = w.get('WaterRate', w.get('ReturnWaterRate'))
            rate_ok, rate_num = _strict_config_number(rate)
            if not rate_ok:
                return True, False, u'盘口 %s 退水率须为数值' % w.get('HandicapId')
            hid_ok, hid = _strict_config_int(w.get('HandicapId'))
            if not hid_ok or hid <= 0:
                return True, False, '退水盘口号非法'
            cells.append({'handicapId': hid, 'waterRate': rate_num})
        mtid_ok, mtid = _strict_config_int(item.get('MarketTypeId'))
        if not mtid_ok or mtid <= 0:
            return True, False, '退水限额玩法号非法'
        limits = {}
        for field in ('OneBetMin', 'OneBetMax', 'OneItemMax'):
            ok, num = _strict_config_number(item.get(field), allow_blank=True)
            if not ok:
                return True, False, u'玩法 %s 限额 %s 须为数值' % (mtid, field)
            limits[field] = num
        items.append({
            'settingMarketId': mtid,
            'oneBetMin': limits['OneBetMin'],
            'oneBetMax': limits['OneBetMax'],
            'oneItemMax': limits['OneItemMax'],
            'water': cells,
        })
    account_row = _agent_account_find(member_id) or {}
    body = {'memberId': _account_go_member_id(account_row), 'account': str(account_row.get('Account') or ''), 'gameId': int(game_id), 'actor': 'agent-sim', 'items': items}
    if member is not None:
        return _sync_member_plate(body, payload, member, operator)
    ok, err = _go_config_post('/api/manage/member/limit-water', body)
    return True, ok, err


def _go_hold_sync(member_id, hold_rows):
    """占成写穿（逐游戏）。返回约定同 _go_limit_water_sync。

    严格转换：非数值/缺失占成率或非法游戏号一律写穿失败（显式错误），
    不再 _finance_float 静默转零或静默丢弃条目。
    """
    if _go_config_sync_blocked():
        return False, True, ''
    items, item_err = _strict_hold_items(hold_rows)
    if item_err:
        return True, False, item_err
    account_row = _agent_account_find(member_id) or {}
    body = {'memberId': _account_go_member_id(account_row), 'account': str(account_row.get('Account') or ''), 'actor': 'agent-sim', 'items': items}
    ok, err = _go_config_post('/api/manage/member/hold', body)
    return True, ok, err


def _api_fast_openclose_impl(is_open, game_id=None):
    gid = int(game_id or 0)
    with _lock:
        st = _state()
        fc = dict(st.get('fast_closed') or {})
        fc[str(gid)] = not is_open
        st['fast_closed'] = fc
        _save_json(STATE_FILE, st)
    _go_control_sync(gid, is_open)
    return resp('操作成功')


def api_fast_openclose(is_open, game_id=None):
    with _CONTROL_UPDATE_LOCK:
        return _api_fast_openclose_impl(is_open, game_id)

# ---------- 代理调赔与调赔记录 ----------
_BETNO_MAPPING_CACHE = {}


def _betno_mapping(game_id):
    """从代理端真实游戏 app.js 提取 betnoMapping，供日志行显示中文投注选项。"""
    gtype = int(game_config(game_id).get('GameType', 1))
    if gtype in _BETNO_MAPPING_CACHE:
        return dict(_BETNO_MAPPING_CACHE[gtype])
    fp = os.path.normpath(os.path.join(BASE, '..', 'daxin-agent', 'webroot', 'game-assets', 'type%d' % gtype, 'Scripts', 'app.js'))
    mapping = {}
    try:
        with io.open(fp, encoding='utf-8', errors='replace') as f:
            text = f.read()
        start = text.find('betnoMapping={')
        end = text.find('},G.monitorControlSelectedBet', start)
        if start >= 0 and end > start:
            chunk = text[start:end]
            for key, pre, suf in re.findall(r'([0-9A-Za-z]+):\["((?:[^"\\]|\\.)*)","((?:[^"\\]|\\.)*)"\]', chunk):
                try:
                    mapping[int(key)] = (pre, suf)
                except Exception:
                    # type4 有 1301e3 这类前端压缩 key；不是数值 BetNo，日志映射可跳过。
                    pass
    except Exception:
        pass
    _BETNO_MAPPING_CACHE[gtype] = mapping
    return dict(mapping)


def _betno_display_name(bet_no, game_id):
    try:
        bn = int(bet_no)
    except Exception:
        return str(bet_no)
    pair = _betno_mapping(game_id).get(bn)
    if pair:
        return ('%s %s' % (pair[0], pair[1])).strip()
    return betno_name(bn)


def api_systemlog_playtypes(game_id=None):
    """SystemLog/GetPlayTypes：type1/type3 用真实成功 schema；type2/type4 暂按盘口结构推断。"""
    cfg = game_config(game_id)
    obj = _load_json(os.path.join(BASE, 'systemlog_playtypes.json'), {})
    rows = ((obj.get('types') or {}).get(str(int(cfg.get('GameType', 1)))) or [])
    return resp({'List': json.loads(json.dumps(rows, ensure_ascii=False))})


def _period_no_for_date(day_ts, idx, digits):
    return ('%s%0' + str(digits) + 'd') % (time.strftime('%Y%m%d', time.localtime(day_ts)), int(idx))


def api_systemlog_data_periods(query, game_id=None):
    """SystemLog/GetDataPeriods：按真实口径返回当天 09:00 营业开始后的期号倒序。"""
    cfg = game_config(game_id)
    seconds = int(cfg['PeriodSeconds'])
    open_phase = int(cfg.get('OpenPhase', 0))
    digits = int(cfg.get('PeriodDigits', 3))
    date_s = str(_query_value(query or {}, 'Date', '') or time.strftime('%Y-%m-%d'))
    try:
        day_ts = time.mktime(time.strptime(date_s, '%Y-%m-%d'))
    except Exception:
        date_s = time.strftime('%Y-%m-%d')
        day_ts = time.mktime(time.strptime(date_s, '%Y-%m-%d'))
    today_s = time.strftime('%Y-%m-%d')
    open_offset = 9 * 3600
    first_idx = int((open_offset - open_phase + seconds - 1) // seconds) + 1
    if date_s == today_s:
        current = period_info(game_id=cfg['GameId'])
        last_idx = int(current['index'])
        # 跨午夜后期号已从 1 重新编号；凌晨 00:00-09:00 不能把当天 09:00 才开始的
        # 181 期当作起点。真实证据只覆盖营业主时段（181 起），凌晨口径按自然日期号模型推断。
        if last_idx < first_idx:
            first_idx = 1
    else:
        # 非当天查询时给出该自然日营业时段内全部期号；跨日收尾口径未取证，按本地期号模型推断。
        last_idx = int((86400 - open_phase - 1) // seconds) + 1
    if last_idx < first_idx:
        first_idx = max(1, last_idx)
    periods = [int(_period_no_for_date(day_ts, idx, digits)) for idx in range(last_idx, first_idx - 1, -1)]
    return resp({'Periods': periods})


def _oddslog_operator_account(st):
    rows = st.get('agent_accounts') or []
    row = next((x for x in rows if int(x.get('MemberLevel') or 0) == 2), rows[0] if rows else {})
    return row.get('CustomAccount') or row.get('Account') or 'zzkk688888'


def _oddslog_handicap_belong(sub_company_id, st):
    try:
        sid = int(sub_company_id or 0)
    except Exception:
        sid = 0
    if sid == 0:
        return '公司后台'
    base = _load_json(os.path.join(BASE, 'monitor_base.json'), {})
    for row in base.get('ProxyList') or []:
        if int(row.get('Key') or 0) == sid:
            return row.get('Value') or str(sid)
    for row in st.get('agent_accounts') or []:
        if int(row.get('MemberId') or 0) == sid:
            return row.get('CustomAccount') or row.get('Account') or str(sid)
    return str(sid)


def api_admin_operation_log_empty_page(query):
    """管理端操盘记录在没有已取证日志时返回空分页。

    停押、账号、开关盘、开奖结果、系统设定和快速调赔都走这里。
    不合成行，避免把空分类签成真实非空。SystemSettingTypeId 只作为筛选条件，
    空库下系统设定和快速调赔都是同一份空页。
    """
    return resp(_audit_page([], query or {}, 'Details'))


def api_subcompany_adjust_odds_data(query, game_id=None):
    """systemLog/GetSubCompanyAdjustOddsData：空态 schema 有真实证据，非空行字段按前端契约推断。"""
    gid = game_id_from_sources(query, {'GameId': game_id} if game_id else None)
    date_s = str(_query_value(query or {}, 'Date', '') or '')
    period = str(_query_value(query or {}, 'Period', '') or '')
    market_type = str(_query_value(query or {}, 'MarketType', '') or '')
    # 下拉「全部」是空值。给出具体代理编号时排除其他代理，不把 0 当成全部。
    sub_company = str(_query_value(query or {}, 'SubCompanyId', '') or '').strip()
    st = _state()
    rows = [dict(x) for x in (st.get('odds_adjust_logs') or []) if int(x.get('GameId') or 0) == int(gid)]
    if date_s:
        rows = [x for x in rows if str(x.get('CreatedTimeString') or '').startswith(date_s)]
    if period and period != '0':
        rows = [x for x in rows if str(x.get('PeriodNo') or '') == period]
    if market_type and market_type != '0':
        rows = [x for x in rows if str(x.get('MarketTypeId') or '') == market_type]
    if sub_company:
        rows = [x for x in rows if str(x.get('SubCompanyId') if x.get('SubCompanyId') is not None else '').strip() == sub_company]
    rows.sort(key=lambda x: (int(x.get('Id') or 0), str(x.get('CreatedTimeString') or '')), reverse=True)
    return resp(_audit_page(rows, query or {}, 'Details'))


def _api_update_odds_impl(body, game_id=None):
    """代理 monitor 调赔：真实前端契约是 oddsDelta + betNos(JSON array) + subCompanyId/periodNo。

    真实站写成功 schema 尚未取证；这里只闭合本地仿真，不冒充真实写响应。
    """
    gid = game_id_from_sources(body, {'GameId': game_id} if game_id else None)
    try:
        delta = float(_query_value(body or {}, 'oddsDelta', 0) or 0)
    except Exception:
        delta = 0.0
    raw_betnos = _query_value(body or {}, 'betNos', '')
    try:
        betnos = json.loads(raw_betnos) if isinstance(raw_betnos, str) else raw_betnos
    except Exception:
        betnos = []
    if not isinstance(betnos, list):
        betnos = [betnos]
    betnos = [int(x) for x in betnos if str(x).isdigit()]
    if not betnos or abs(delta) < 0.0000001:
        return {'Status': 2, 'Data': '调赔参数错误'}

    rows = {int(r['BetNo']): r for r in _monitor_game_odds(None, gid) if str(r.get('BetNo', '')).isdigit()}
    valid = [bn for bn in betnos if bn in rows]
    if not valid:
        return {'Status': 2, 'Data': '投注项不存在'}
    now = time.time()
    now_s = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(now))
    period_no = str(_query_value(body or {}, 'periodNo', '') or period_info(game_id=gid)['period_no'])
    sub_company_id = _query_value(body or {}, 'subCompanyId', 0)
    with _lock:
        st = _state()
        adjust = st.setdefault('adjust', {})
        logs = st.setdefault('odds_adjust_logs', [])
        next_id = max([int(x.get('Id') or 0) for x in logs] + [0]) + 1
        operator = _oddslog_operator_account(st)
        belong = _oddslog_handicap_belong(sub_company_id, st)
        sync_rows = []
        for bn in valid:
            before = float(rows[bn].get('Odds') or 0)
            after = round(before + delta, 4)
            if after <= 0:
                continue
            adjust['%s:%s' % (gid, bn)] = after
            logs.append({
                'Id': next_id,
                'GameId': int(gid),
                'GameName': game_config(gid).get('GameName'),
                'CreatedTime': round(now, 3),
                'CreatedTimeString': now_s,
                'CreatedDate': now_s[:10],
                'PeriodNo': int(period_no),
                'HandicapBelong': belong,
                'OperatorAccount': operator,
                'HandicapName': 'A',
                'HandicapId': 1,
                'MarketTypeId': int(rows[bn].get('MarketTypeId') or 0),
                'BetNo': int(bn),
                'BetNoName': _betno_display_name(bn, gid),
                'BeforeValue': round(before, 4),
                'AfterValue': round(after, 4),
                'ChangeValue': round(delta, 4),
                'SubCompanyId': int(sub_company_id or 0),
            })
            next_id += 1
            rows[bn]['Odds'] = after
            sync_rows.append({'BetNo': int(bn), 'Odds': after, 'IsPaused': int(rows[bn].get('IsPaused') or 0)})
        st['odds_adjust_logs'] = logs[-1000:]
        _save_json(STATE_FILE, st)
    _go_odds_sync(gid, sync_rows)
    return resp('调赔成功')


def api_update_odds(body, game_id=None):
    with _ODDS_UPDATE_LOCK:
        return _api_update_odds_impl(body, game_id)


def api_do_bet(body, raw='', game_id=None, query=None):
    """会员端下注：解析 PC/H5 真实提交格式；游戏上下文来自本地游戏域。"""
    items = []
    parsed_payload = {}
    raw_items = None
    # 真实格式优先：betParams={"BetItems":[...],"PeriodNo":"..."}
    bp = (body or {}).get('betParams')
    if isinstance(bp, list) and bp:
        bp = bp[0]
    if isinstance(bp, str) and bp.strip().startswith('{'):
        try:
            parsed_payload = json.loads(bp)
            raw_items = parsed_payload.get('BetItems') or []
        except Exception:
            parsed_payload = {}
            raw_items = None
    elif isinstance(bp, dict):
        parsed_payload = bp
        raw_items = bp.get('BetItems') or []

    # 其他容错格式只用于本地调试；不能解析时必须返回业务错误，不能假成功。
    if raw_items is None:
        for key in ('BetData', 'betData', 'Bets', 'data', 'Info'):
            v = (body or {}).get(key)
            if isinstance(v, list) and v:
                v = v[0]
            if isinstance(v, str) and v.strip().startswith('['):
                try:
                    raw_items = json.loads(v)
                    break
                except Exception:
                    pass
    if raw_items is None and raw:
        try:
            raw_items = json.loads(raw)
            if isinstance(raw_items, dict):
                parsed_payload = raw_items
                raw_items = raw_items.get('BetItems') or raw_items.get('Bets') or raw_items.get('BetData') or []
        except Exception:
            raw_items = None

    if not isinstance(raw_items, list):
        return {'Status': 2, 'Data': '投注参数错误'}

    for it in raw_items:
        if isinstance(it, dict):
            bn = it.get('BetNo')
            items.append({
                'BetNo': bn,
                'BetNoFullName': it.get('BetNoFullName') or it.get('Name') or betno_name(bn),
                'Odds': it.get('Odds', 0),
                'BetMoney': it.get('BetMoney') if it.get('BetMoney') not in (None, '') else it.get('Money', 0),
                'SubBetItem': it.get('SubBetItem'),
                'ChildItem': it.get('ChildItem'),
                'ChildItems': it.get('ChildItems'),
                'Compare': it.get('Compare'),
                'BetOptions': it.get('BetOptions'),
                'WayBetPkId': it.get('WayBetPkId') or it.get('WayBetSettingId'),
                'WayBetMoney': it.get('WayBetMoney'),
            })
    if not items:
        return {'Status': 2, 'Data': '投注参数错误'}

    submit_period = parsed_payload.get('PeriodNo')
    if submit_period in (None, ''):
        submit_period = (body or {}).get('PeriodNo')
        if isinstance(submit_period, list) and submit_period:
            submit_period = submit_period[0]
    sim_ts = sim_time_from_sources(body or {}, parsed_payload)
    current_period = str(period_info(sim_ts, game_id=game_id)['period_no'])
    if submit_period not in (None, '') and str(submit_period) != current_period:
        return {'Status': 2, 'Data': '期数参数不正确'}
    member_ctx = _member_context(query)
    if member_ctx['explicit'] and not member_ctx['row']:
        return {'Status': 2, 'Data': '登录已失效，请重新登录'}
    return place_bet(items, account=member_ctx['account'], game_id=game_id, ts=sim_ts)

def game_odds_rows(game_id, catalog_only=False):
    """当前游戏赔率行：优先真实 GetBetData 蓝本，避免非赛车快选回退到赛车赔率。"""
    bp = game_blueprint(game_id, 'GetBetData')
    if bp and isinstance(bp.get('Data'), dict) and isinstance(bp['Data'].get('OddsDatas'), list):
        return bp['Data']['OddsDatas']
    if catalog_only:
        return base_odds()
    info = period_info(game_id=game_id)
    return current_odds(info['period_no'], game_id)


def quickselect_betnos(qid, game_id):
    """按游戏类型计算快选 BetNo。固定快选为确定映射；追同/追反按上一期结果动态选择。"""
    cfg = game_config(game_id)
    gtype = cfg.get('GameType')
    qid = str(qid)
    # 赛车类沿用真实抓包反推的 1-14 固定映射；23021/23022 按当前 DoubleDragons 动态展开。
    if gtype == 1:
        if qid in ('23021', '23022'):
            data = api_bet_data({}, {}, game_id).get('Data') or {}
            out = []
            for dragon in data.get('DoubleDragons') or []:
                try:
                    bn = int(dragon.get('BetNo'))
                except Exception:
                    continue
                if qid == '23022':
                    tail = bn % 100
                    if tail == 1:
                        bn += 1
                    elif tail == 2:
                        bn -= 1
                    else:
                        continue
                out.append(bn)
            return out
        try:
            with open(os.path.join(os.path.dirname(__file__), 'quickselect_map.json')) as f:
                mapping = json.load(f)
        except Exception:
            mapping = {}
        v = mapping.get(qid) or []
        return [int(x) for x in v] if isinstance(v, list) else []
    # 时时彩：每个球市场头为 101/102/103/104/105；x02=大小、x03=单双。
    if gtype == 2:
        heads = [101, 102, 103, 104, 105]
        fixed = {
            '1': [h * 100 + 201 % 100 for h in heads],
            '2': [h * 100 + 202 % 100 for h in heads],
            '3': [h * 100 + 301 % 100 for h in heads],
            '4': [h * 100 + 302 % 100 for h in heads],
        }
        # 上面的表达式保持 BetNo 规则：101201/102201/...，直接显式修正更可靠。
        fixed = {
            '1': [h * 100 + 1 for h in heads],
            '2': [h * 100 + 2 for h in heads],
            '3': [h * 100 + 101 for h in heads],
            '4': [h * 100 + 102 for h in heads],
        }
        # 实际 BetNo 是 MarketTypeId*100+两位子项：101201 应写为 1012*100+1。
        fixed = {
            '1': [(h * 10 + 2) * 100 + 1 for h in heads],
            '2': [(h * 10 + 2) * 100 + 2 for h in heads],
            '3': [(h * 10 + 3) * 100 + 1 for h in heads],
            '4': [(h * 10 + 3) * 100 + 2 for h in heads],
        }
        if qid in fixed:
            return fixed[qid]
        prev = draw_info(period_info(game_id=game_id)['prev_no'], game_id)['numbers']
        if len(prev) >= 5:
            big = [1 if n >= 5 else 2 for n in prev[:5]]
            odd = [1 if n % 2 else 2 for n in prev[:5]]
            if qid == '11021':
                return [(heads[i] * 10 + 2) * 100 + big[i] for i in range(5)]
            if qid == '11022':
                return [(heads[i] * 10 + 2) * 100 + (3 - big[i]) for i in range(5)]
            if qid == '11031':
                return [(heads[i] * 10 + 3) * 100 + odd[i] for i in range(5)]
            if qid == '11032':
                return [(heads[i] * 10 + 3) * 100 + (3 - odd[i]) for i in range(5)]
        # 长龙追同/追反需要历史长龙口径；先用两面大小/单双首球近似，避免空响应。
        if qid in ('13021', '13022') and len(prev) >= 1:
            n = prev[0]
            side = 1 if n >= 5 else 2
            if qid == '13022':
                side = 3 - side
            return [(101 * 10 + 2) * 100 + side]
        return []
    # 快乐彩：球位市场头 401..408；x02大小、x03单双、x06尾大小、x07合单双、x04龙虎。
    if gtype == 3:
        heads = [401, 402, 403, 404, 405, 406, 407, 408]
        def bn(pos, kind, tail):
            return ((heads[pos] * 10 + kind) * 100 + tail)
        fixed = {
            '1': [bn(i, 2, 1) for i in range(8)],
            '2': [bn(i, 2, 2) for i in range(8)],
            '3': [bn(i, 3, 1) for i in range(8)],
            '4': [bn(i, 3, 2) for i in range(8)],
            '5': [bn(i, 6, 1) for i in range(8)],
            '6': [bn(i, 6, 2) for i in range(8)],
            '7': [bn(i, 7, 1) for i in range(8)],
            '8': [bn(i, 7, 2) for i in range(8)],
            '9': [bn(i, 4, 1) for i in range(4)],
            '10': [bn(i, 4, 2) for i in range(4)],
        }
        if qid in fixed:
            return fixed[qid]
        prev = draw_info(period_info(game_id=game_id)['prev_no'], game_id)['numbers']
        if len(prev) >= 8:
            big = [1 if n >= 11 else 2 for n in prev[:8]]
            odd = [1 if n % 2 else 2 for n in prev[:8]]
            tailbig = [1 if n % 10 >= 5 else 2 for n in prev[:8]]
            digit_sum_odd = [1 if ((n // 10 + n % 10) % 2) else 2 for n in prev[:8]]
            series = {
                '41021': (2, big, False), '41022': (2, big, True),
                '41031': (3, odd, False), '41032': (3, odd, True),
                '41061': (6, tailbig, False), '41062': (6, tailbig, True),
                '41071': (7, digit_sum_odd, False), '41072': (7, digit_sum_odd, True),
            }
            if qid in series:
                kind, arr, rev = series[qid]
                return [bn(i, kind, (3 - arr[i]) if rev else arr[i]) for i in range(8)]
            if qid in ('43021', '43022'):
                side = big[0]
                if qid == '43022':
                    side = 3 - side
                return [bn(0, 2, side)]
        return []
    # 快三真实 GetBetData 本身没有 QuickSelects，空列表是正确行为。
    return []


def api_quickselect(query, game_id=None):
    """快选 → 投注项列表（真实结构：{Data:{BetNoOddsData:[{MarketTypeId,BetNo,Odds,IsPaused}]},Status:1}）"""
    gid = game_id_from_sources(query, {'GameId': game_id} if game_id else None)
    # H5 布局 B 的请求键是 QuickSelectId；PC 与既有调用仍用 quickSelectId。
    # 缺值或非整数保持空数组，不回退到任意一项。
    qv = (query.get('quickSelectId') or query.get('quickSelectId[]')
          or query.get('QuickSelectId') or query.get('QuickSelectId[]') or '')
    if isinstance(qv, list):
        qv = qv[0] if qv else ''
    qid = str(qv).strip()
    try:
        qid = str(int(qid))
    except Exception:
        return resp({'BetNoOddsData': []})
    betnos = quickselect_betnos(qid, gid)
    info = period_info(game_id=gid)
    rows = {int(r['BetNo']): r for r in game_odds_rows(gid)}
    st = _state()
    paused = info['is_closed'] or _game_fast_closed(st, gid)
    paused_markets = _paused_markets(st, gid)
    return resp({'BetNoOddsData': [
        {'MarketTypeId': rows.get(int(b), {}).get('MarketTypeId', 0), 'BetNo': int(b), 'Odds': rows.get(int(b), {}).get('Odds', 1.95),
         'IsPaused': int(paused or str(rows.get(int(b), {}).get('MarketTypeId')) in paused_markets)}
        for b in betnos
    ]})


def _personal_info_mock():
    fp = os.path.normpath(os.path.join(BASE, '..', 'daxin-member', 'mock', 'data', 'App', 'GetPersonalInfo.json'))
    return _load_json(fp, None) or {'Status': 1, 'Data': {}}


def _quickselect_settings_catalog(st, gid, personal_data=None):
    injected = (st.get('personal_info_quickselect_list') or {}).get(str(gid))
    if isinstance(injected, list):
        return [dict(row) for row in injected]
    if gid == 2001:
        if personal_data is None:
            personal_data = _personal_info_mock().get('Data') or {}
        return [dict(row) for row in (personal_data.get('MemberQuickSelectList') or [])]
    blueprint = game_blueprint(gid, 'GetBetData') or {}
    return (blueprint.get('Data') or {}).get('QuickSelects') or []


def _member_setting_key(member_ctx=None):
    """个人设置（快选勾选等）按会员隔离的存储键：优先 MemberId，其次账号名。"""
    ctx = member_ctx or {}
    try:
        mid = int(ctx.get('member_id') or 0)
    except Exception:
        mid = 0
    if mid:
        return 'member:%d' % mid
    account = str(ctx.get('account') or '').strip().lower()
    return 'account:%s' % account if account else 'default'


def _member_quickselect_selected(st, key, gid):
    """会员本人保存的快选勾选；无本人记录时才回退旧版按游戏共享的种子。"""
    saved = st.get('quickselect_enabled') or {}
    mine = saved.get(key)
    if isinstance(mine, dict):
        return list(mine.get(str(gid)) or [])
    legacy = saved.get(str(gid))
    return list(legacy) if isinstance(legacy, list) else []


def _apply_member_saved_board_quickselects(data, gid, query=None, end='member'):
    """盘面快选跟随会员已保存且非空的勾选。

    只在会员端、且请求带有已认证会员身份时过滤。管理端与代理端保持蓝图默认列表。
    无显式会员身份时不回落默认会员。无本人记录或空保存时保持蓝图默认列表。
    只保留当前盘面目录里仍被勾选的项，不把个人资讯里的目录外项目补进盘面。
    """
    if str(end or '') != 'member':
        return data
    if not isinstance(data, dict):
        return data
    rows = data.get('QuickSelects')
    if not isinstance(rows, list) or not rows:
        return data
    ctx = _member_context(query)
    try:
        member_id = int(ctx.get('member_id') or 0)
    except Exception:
        member_id = 0
    if not ctx.get('explicit') or not ctx.get('row') or not member_id:
        return data
    saved = _member_quickselect_selected(
        _state(), _member_setting_key(ctx), gid)
    if not saved:
        return data
    enabled = {str(x) for x in saved}
    data['QuickSelects'] = [
        row for row in rows
        if str((row or {}).get('QuickSelectId')) in enabled
    ]
    return data


def api_update_member_quickselect(body, game_id=None, query=None):
    """保存会员启用的快选方案，并按当前游戏校验可用 QuickSelectId。"""
    gid = game_id_from_sources(body, {'GameId': game_id} if game_id else None)
    v = (body or {}).get('QuickSelectIds', '')
    if isinstance(v, list):
        v = v[0] if v else ''
    raw_ids = [x.strip() for x in str(v).split(',') if x.strip()]
    ids = []
    for x in raw_ids:
        try:
            n = int(x)
            if n not in ids:
                ids.append(n)
        except Exception:
            return {'Status': 2, 'Data': '参数错误'}
    # Validate without triggering the daily reset or any other write on rejection.
    snapshot = _load_json(STATE_FILE, {}) or {}
    valid = {int(row['QuickSelectId']) for row in _quickselect_settings_catalog(snapshot, gid)}
    if any(x not in valid for x in ids):
        return {'Status': 2, 'Data': '参数错误'}
    st = _state()
    key = _member_setting_key(_member_context(query))
    q = st.setdefault('quickselect_enabled', {})
    q.setdefault(key, {})[str(gid)] = [str(x) for x in ids]
    _save_json(STATE_FILE, st)
    return {'Status': 1, 'Data': '保存成功'}


def _handicap_letter(handicap_id):
    try:
        n = int(handicap_id)
    except Exception:
        return str(handicap_id or '')
    return chr(64 + n) if 1 <= n <= 26 else str(n)


def _plate_ids(values):
    if not isinstance(values, list):
        return []
    return [int(v) for v in values if len(str(v)) == 1 and str(v) in '123456789']


def _member_plate(row):
    """高频彩共用账户指针。旧档按游戏号顺序取首个有效配置。"""
    row = row or {}
    selected = _plate_ids([row.get('HandicapId')])
    pool = _plate_ids(row.get('ParentHandicapIds'))
    if selected and pool:
        return selected[0], pool
    for _, settings in sorted((row.get('LimitWaterSettings') or {}).items(), key=lambda pair: str(pair[0])):
        if not isinstance(settings, dict):
            continue
        for earn in settings.get('EarnWaterHandicap') or []:
            if not isinstance(earn, dict) or str(earn.get('BalanceGroup', 1)) != '1':
                continue
            pool = pool or _plate_ids(earn.get('ParentHandicapIds'))
            if not selected:
                own = _plate_ids(earn.get('HandicapIds'))
                selected = sorted(set(own).intersection(pool or [1]))
        if pool and selected:
            break
    return (selected or [1])[0], pool or list(range(1, 10))


def _member_handicap_ids(row, gid):
    return [_member_plate(row)[0]]


def _limit_water_market_names_for_game(gid):
    """按游戏类型补玩法名：2001 模板名（真实管理日志口径）优先，其余取该类型玩法目录。"""
    names = {}
    try:
        gt = str(int(game_config(gid)['GameType']))
    except Exception:
        gt = ''
    catalog = _load_json(os.path.join(BASE, 'systemlog_playtypes.json'), {}) or {}
    for item in ((catalog.get('types') or {}).get(gt) or []):
        try:
            names[int(item.get('PlayTypeId') or 0)] = str(item.get('PlayTypeName') or '')
        except Exception:
            continue
    names.update(_limit_water_market_names())
    if gid == 2300:
        # 日志目录只有点数类别 13001，显式限额使用快三设置组的细项 ID。
        groups, _ = _handicap_catalog(gid)
        names.update({mid: group['name'] for mid, group in groups.items() if 13101 <= mid <= 13114})
    return names


def _member_limit_water_row(base, configured, names):
    """把代理端保存的一行玩法配置转成会员个人资讯的展示行。"""
    row = dict(base or {})
    try:
        mtid = int(configured.get('MarketTypeId') or row.get('MarketTypeId') or 0)
    except Exception:
        mtid = int(row.get('MarketTypeId') or 0)
    row['MarketTypeId'] = mtid
    if not row.get('MarketTypeName'):
        row['MarketTypeName'] = names.get(mtid) or str(mtid)
    # 模板按 MarketTypeSubName == "" 判断是否渲染玩法名单元格，缺键会导致整格空白
    row.setdefault('MarketTypeSubName', '')
    for field in ('OneBetMin', 'OneBetMax', 'OneItemMax'):
        if configured.get(field) is not None:
            row[field] = configured[field]
    waters = []
    for w in configured.get('WaterSetting') or []:
        if not isinstance(w, dict):
            continue
        try:
            hid = int(w.get('HandicapId') or 0)
        except Exception:
            continue
        waters.append({'HandicapId': hid, 'MarketTypeId': mtid,
                       'MarketTypeName': _handicap_letter(hid),
                       'ReturnWaterRate': w.get('WaterRate', w.get('ReturnWaterRate')),
                       'ReturnWaterRateLimit': 0})
    if waters:
        # 表头 HandicapIds 升序，模板按数组位置填格：行内必须按盘口号排序才不串列
        waters.sort(key=lambda x: x['HandicapId'])
        row['WaterSettingList'] = waters
    row.setdefault('WaterRowSpanCount', 0)
    return row


def _personal_info_limit_waters_from_account(row, gid, base_rows):
    """代理端 LimitWaterSettings[gid] → 会员 LimitWaters；无配置返回 None 走默认。

    默认模板只有 2001 的玩法清单，其他游戏只用本账号配置的玩法行，不拼 2001 的模板行。
    """
    settings = ((row or {}).get('LimitWaterSettings') or {}).get(str(gid))
    if not isinstance(settings, dict):
        return None
    configured = [x for x in settings.get('LimitWaterSetting') or [] if isinstance(x, dict)]
    if not configured:
        return None
    names = _limit_water_market_names_for_game(gid)
    by_market = {}
    for item in configured:
        try:
            by_market[int(item.get('MarketTypeId') or 0)] = item
        except Exception:
            continue
    out = []
    seen = set()
    try:
        template_gid = int(gid) == 2001
    except Exception:
        template_gid = False
    for base in (base_rows or []) if template_gid else []:
        try:
            mtid = int((base or {}).get('MarketTypeId') or 0)
        except Exception:
            mtid = 0
        seen.add(mtid)
        out.append(_member_limit_water_row(base, by_market[mtid], names) if mtid in by_market else dict(base))
    for mtid, item in by_market.items():
        if mtid not in seen:
            out.append(_member_limit_water_row({}, item, names))
    return out


def _current_plate_waters(rows, gid, hid):
    groups, _ = _handicap_catalog(gid)
    letter = _handicap_letter(hid)
    # 未单独配置的游戏没有当前盘模板时，从本游戏对应的满水格取默认值。
    for item in rows:
        mtid = int(item.get('MarketTypeId') or 0)
        cell = next((w for w in item.get('WaterSettingList') or []
                     if int(w.get('HandicapId') or 0) == hid), None)
        if cell is None:
            setting = groups.get(mtid, {}).get('handicaps', {}).get(letter)
            if setting:
                cell = {'HandicapId': hid, 'MarketTypeId': mtid,
                        'ReturnWaterRate': setting['full_water'], 'ReturnWaterRateLimit': 0}
        item['WaterSettingList'] = [dict(cell, MarketTypeName=letter)] if cell else []
    return rows


def api_personal_info(game_id=None, query=None):
    """会员个人资讯：以真实 grab3 响应为蓝本，补当前安全模板需要的 BindIp。"""
    obj = _personal_info_mock()
    data = obj.setdefault('Data', {})
    st = _state()
    cfg = game_config(game_id)
    member_ctx = _member_context(query)
    credit, balance = _member_wallet_values(st, member_ctx)
    data['Credit'] = credit
    data['Balance'] = balance
    row = member_ctx.get('row') or {}
    if row:
        data['Account'] = row.get('Account') or row.get('CustomAccount') or data.get('Account')
        data['Nickname'] = row.get('Nickname') or data.get('Nickname')
        data['MoneyType'] = int(row.get('MoneyType') or data.get('MoneyType') or 1)
    data['IsPaused'] = _game_fast_closed(st, game_id)
    data['GameType'] = cfg.get('GameType', data.get('GameType', 1))
    data['BindIp'] = st.get('binding_ips', [])
    from_account = _personal_info_limit_waters_from_account(row, cfg['GameId'], data.get('LimitWaters') or [])
    hid = _member_handicap_ids(row, cfg['GameId'])[0]
    data['HandicapIds'] = [hid]
    data['HandicapNames'] = _handicap_letter(hid)
    waters = from_account or (st.get('personal_info_limit_waters') or {}).get(str(cfg['GameId']))
    # 2300 的 A 盘也必须用快三目录，静态 A 盘模板只含赛车玩法。
    if not waters and (hid != 1 or cfg['GameId'] == 2300):
        groups, _ = _handicap_catalog(cfg['GameId'])
        waters = [dict(MarketTypeId=mid, MarketTypeName=g['name'], MarketTypeSubName='',
                       OneBetMin=g['one_bet_min'], OneBetMax=g['one_bet_max'],
                       OneItemMax=g['one_item_max'], WaterRowSpanCount=0) for mid, g in groups.items()]
    data['LimitWaters'] = _current_plate_waters(waters or data.get('LimitWaters') or [], cfg['GameId'], hid)
    catalog = _quickselect_settings_catalog(st, cfg['GameId'], data)
    enabled = set(_member_quickselect_selected(st, _member_setting_key(member_ctx), cfg['GameId']))
    for row in catalog:
        row['IsSelected'] = str(int(row['QuickSelectId'])) in enabled
    data['MemberQuickSelectList'] = catalog
    return obj


def api_member_binding_ip():
    return resp({'BindIp': _state().get('binding_ips', [])})


def api_add_member_binding_ips(body):
    raw = (body or {}).get('BindingIps', '')
    if isinstance(raw, list):
        raw = raw[0] if raw else ''
    vals = []
    for x in re.split(r'[,\s]+', str(raw)):
        x = x.strip()
        if x and x not in vals:
            vals.append(x)
    if not vals:
        return {'Status': 2, 'Data': '請填寫IP'}
    for x in vals:
        try:
            ipaddress.ip_address(x)
        except Exception:
            return {'Status': 2, 'Data': 'IP格式错误'}
    st = _state()
    cur = st.setdefault('binding_ips', [])
    merged = list(cur)
    for x in vals:
        if x not in merged:
            merged.append(x)
    if len(merged) > 3:
        return {'Status': 2, 'Data': '最多只能绑定3个IP'}
    st['binding_ips'] = merged
    _save_json(STATE_FILE, st)
    return {'Status': 1, 'Data': '保存成功'}


def api_delete_member_binding_ip(body):
    raw = (body or {}).get('BindingIp', '')
    if isinstance(raw, list):
        raw = raw[0] if raw else ''
    raw = str(raw).strip()
    if not raw:
        return {'Status': 2, 'Data': '参数错误'}
    st = _state()
    cur = list(st.get('binding_ips', []))
    if raw not in cur:
        return {'Status': 2, 'Data': '绑定IP不存在'}
    st['binding_ips'] = [x for x in cur if x != raw]
    _save_json(STATE_FILE, st)
    return {'Status': 1, 'Data': '保存成功'}


def api_ga_qrcode():
    # 本地仿真不提供真实 OTP 密钥；结构对齐前端模板，二维码使用本地图片路由。
    return resp({'QrCodeUrl': '/captcha.png', 'ManualEntryKey': 'MOCK2FAKEY234567'})


def api_member_change_password(body, query=None, *, end='member'):
    """会员 PC 和 H5 共用登录账号记录；管理端保留原有独立模拟行为。"""
    try:
        oldpwd, newpwd = _split_secret_info(_case_value(body or {}, 'Info', 'info'), 2)
    except Exception:
        return {'Status': 2, 'Data': '加密参数错误'}
    if not newpwd or len(newpwd) < 6:
        return {'Status': 2, 'Data': '新密码格式错误'}
    if end == 'admin':
        return _admin_change_password_legacy(oldpwd, newpwd)

    mid = _query_value(query or {}, '_local_memberid', '')
    with _lock:
        state = state_snapshot()
        row = session_account_row(mid, 'member', snapshot=state)
        if row is None:
            return {'Status': 2, 'Data': '账号不存在'}
        if row.get('PasswordHash') != _hash_local_password(oldpwd):
            return {'Status': 2, 'Data': '旧密码错误'}
        if oldpwd == newpwd:
            return {'Status': 2, 'Data': '新密码不应与旧密码相同！'}
        new_hash = _hash_local_password(newpwd)
        row['PasswordHash'] = new_hash
        row['UpdatedTime'] = time.strftime('%Y-%m-%d %H:%M:%S')
        try:
            _save_json(STATE_FILE, state)
        except OSError:
            return {'Status': 2, 'Data': '密码保存失败'}
        saved = session_account_row(mid, 'member', snapshot=state_snapshot())
        if not saved or saved.get('PasswordHash') != new_hash:
            return {'Status': 2, 'Data': '密码保存失败'}
    return {'Status': 1, 'Data': None}


def _admin_change_password_legacy(oldpwd, newpwd):
    st = _state()
    old_hash = st.get('member_pc_password_hash') or _hash_local_password('x')
    if old_hash != _hash_local_password(oldpwd):
        return {'Status': 2, 'Data': '旧密码错误'}
    st['member_pc_password_hash'] = _hash_local_password(newpwd)
    _save_json(STATE_FILE, st)
    return {'Status': 1, 'Data': None}


def api_member_bind_ga_otp(body):
    """会员 PC OTP 绑定本地闭环；未伪造真实 Google Authenticator 服务端算法。"""
    key = str(_case_value(body or {}, 'Google2faKey', 'google2fakey') or '').strip()
    code = str(_case_value(body or {}, 'GaOtpCode', 'gaotpcode') or '').strip()
    expected = api_ga_qrcode()['Data']['ManualEntryKey']
    if key != expected:
        return {'Status': 2, 'Data': '密钥错误'}
    if not re.match(r'^\d{6}$', code):
        return {'Status': 2, 'Data': '验证码错误'}
    st = _state()
    st['member_otp_bound'] = True
    st['member_otp_key'] = key
    _save_json(STATE_FILE, st)
    return {'Status': 1, 'Data': None}


# ---------- 代理个人中心 / 密码 / 安全码（C7；错误文案除已证上游外均标注为本地推断） ----------
# 本地演示主号的初始密码/安全码只用于仿真验证，不对应真实站凭据；状态里只保存 sha256。
AGENT_LOCAL_DEMO_PASSWORD = 'pw123456'
AGENT_LOCAL_DEMO_SAFE_CODE = 'safe123'


def _agent_current_or_main(query=None):
    row = _agent_account_find(_query_value(query or {}, '_local_memberid', ''))
    return row or _agent_account_find(4327465)


def _agent_row_password_hash(row):
    if not row:
        return ''
    if row.get('PasswordHash'):
        return row.get('PasswordHash')
    if int(row.get('MemberId') or 0) == 4327465:
        return _hash_local_password(AGENT_LOCAL_DEMO_PASSWORD)
    return ''


def _agent_row_safe_hash(row):
    if not row:
        return ''
    if row.get('SafeCodeHash'):
        return row.get('SafeCodeHash')
    if int(row.get('MemberId') or 0) == 4327465 and row.get('IsSafeCode'):
        return _hash_local_password(AGENT_LOCAL_DEMO_SAFE_CODE)
    return ''


def _decrypt_safe_code_value(value):
    plain = decrypt_info(value)
    # shell 端会把 nonce 拼成 code,N:nonce；真实 nonce 当前证据为空串。
    if ',N:' in plain:
        plain = plain.split(',N:', 1)[0]
    elif ',' in plain:
        plain = plain.split(',', 1)[0]
    return unquote(plain).strip()


def api_agent_change_password(body, query=None):
    """代理 shell 修改密码。前端契约：Info=RSA(encodeURIComponent(old),encodeURIComponent(new))。"""
    try:
        oldpwd, newpwd = _split_secret_info(_case_value(body or {}, 'Info', 'info'), 2)
    except Exception:
        return {'Status': 2, 'Data': '加密参数错误'}
    if not newpwd:
        return {'Status': 2, 'Data': '密码不能为空'}
    row = _agent_current_or_main(query)
    if not row:
        return {'Status': 2, 'Data': '账号不存在'}
    if _agent_row_password_hash(row) != _hash_local_password(oldpwd):
        return {'Status': 2, 'Data': '旧密码错误'}
    row['PasswordHash'] = _hash_local_password(newpwd)
    row['UpdatedTime'] = time.strftime('%Y-%m-%d %H:%M:%S')
    _agent_account_replace(row)
    session_revoke_member(int(row.get('MemberId') or 0), u'修改密码',
                          except_sid=_query_value(query or {}, '_local_sessionid', ''))
    return {'Status': 1, 'Data': None}


def api_agent_member_security_info(query=None):
    row = _agent_current_or_main(query)
    return resp({'IsBindingOtp': bool((row or {}).get('IsBindingOtp'))})


def api_agent_safe_code_nonce():
    # 真实证据（2026-12-08 多次安全码流程）Data 为空字符串，不是对象。
    return {'Status': 1, 'Data': ''}


def api_agent_set_safe_code(body, query=None):
    raw = _case_value(body or {}, 'InfoS', 'infos')
    try:
        code = _decrypt_safe_code_value(raw)
    except Exception:
        return {'Status': 2, 'Data': '加密参数错误'}
    if not code:
        return {'Status': 2, 'Data': '安全设置密码不能为空'}
    row = _agent_current_or_main(query)
    if not row:
        return {'Status': 2, 'Data': '账号不存在'}
    row['SafeCodeHash'] = _hash_local_password(code)
    row['IsSafeCode'] = True
    row['SafeCodeSkipped'] = False
    row['UpdatedTime'] = time.strftime('%Y-%m-%d %H:%M:%S')
    _agent_account_replace(row)
    return {'Status': 1, 'Data': None}


def api_agent_skip_safe_code(body=None, query=None):
    row = _agent_current_or_main(query)
    if row:
        row['SafeCodeSkipped'] = True
        row['UpdatedTime'] = time.strftime('%Y-%m-%d %H:%M:%S')
        _agent_account_replace(row)
    return {'Status': 1, 'Data': None}


def api_agent_check_safe_code(body, query=None):
    """安全码两段式守卫：无码未跳过→8；有码未带→7；带错→2；正确→None。

    只用于代理端写操作。前端 shell 的 Status=8 由 G.post 统一打开
    SetUserSafePassword；Status=7 由各写操作自己的 success 分支打开 usesafepassword。
    """
    row = _agent_current_or_main(query)
    if not row:
        return {'Status': 2, 'Data': '账号不存在'}
    raw = _case_value(body or {}, 'InfoS', 'infos')
    if raw:
        try:
            code = _decrypt_safe_code_value(raw)
        except Exception:
            return {'Status': 2, 'Data': '安全设置密码错误'}
        if _agent_row_safe_hash(row) and _agent_row_safe_hash(row) == _hash_local_password(code):
            return None
        return {'Status': 2, 'Data': '安全设置密码错误'}
    if row.get('IsSafeCode') or row.get('SafeCodeHash'):
        return {'Status': 7, 'Data': ''}
    if row.get('SafeCodeSkipped'):
        return None
    return {'Status': 8, 'Data': ''}


def api_agent_reset_safe_code(query, body):
    raw = _case_value(body or {}, 'MemberId', 'memberid') or _query_value(query or {}, 'memberid', _query_value(query or {}, 'MemberId', ''))
    row = _agent_account_find(raw)
    if not row:
        return {'Status': 2, 'Data': '账号不存在'}
    row.pop('SafeCodeHash', None)
    row['IsSafeCode'] = False
    row['SafeCodeSkipped'] = False
    row['UpdatedTime'] = time.strftime('%Y-%m-%d %H:%M:%S')
    _agent_account_replace(row)
    return {'Status': 1, 'Data': None}



# ---------- C6 审计日志：系统/会员登录/会员管理/管理员登录 ----------
def _audit_now():
    return time.strftime('%Y-%m-%d %H:%M:%S')


def _audit_rows_from_state(st, key):
    rows = st.get(key)
    return rows if isinstance(rows, list) else []


def _audit_append(key, row, cap=1000, state=None):
    """追加一条审计日志（新行在前），只记录业务字段，不记录密码/安全码。"""
    st = state if state is not None else _state()
    rows = list(_audit_rows_from_state(st, key))
    row = dict(row)
    row['Id'] = max([int(x.get('Id') or 0) for x in rows] + [0]) + 1
    rows.insert(0, row)
    st[key] = rows[:cap]
    if state is None:
        _save_json(STATE_FILE, st)
    return dict(row)


def _audit_page(rows, query, list_key):
    try:
        page_size = int(_query_value(query or {}, 'pagesize', '30') or 30)
    except Exception:
        page_size = 30
    page_size = max(1, page_size)
    try:
        page_index = int(_query_value(query or {}, 'pageindex', '1') or 1)
    except Exception:
        page_index = 1
    page_index = max(1, page_index)
    total = len(rows)
    page_count = max(1, (total + page_size - 1) // page_size)
    page_index = min(page_index, page_count)
    start = (page_index - 1) * page_size
    return {
        list_key: rows[start:start + page_size],
        'PageIndex': page_index,
        'PageSize': page_size,
        'RecordCount': total,
        'PageCount': page_count,
    }


def _audit_int_query(query, name):
    try:
        return int(_query_value(query or {}, name, _query_value(query or {}, name.lower(), '0')) or 0)
    except Exception:
        return 0


def _audit_public(row, keys):
    return dict((k, row.get(k) or '') for k in keys)


def _audit_login_public(rows, mask_ip=False):
    keys = ('LoginTime', 'ClientIp', 'LogoutTime', 'LogoutReason')
    out = []
    for row in rows:
        item = _audit_public(row, keys)
        if mask_ip:
            item['ClientIp'] = ''
        out.append(item)
    return out


def _audit_manage_public(rows):
    keys = ('Description', 'BeforeDescription', 'AfterDescription', 'OperatorAccount',
            'OperatorLevel', 'CreatedIp', 'CreatedTime')
    out = []
    for row in rows:
        item = _audit_public(row, keys)
        item['OperatorLevel'] = int(row.get('OperatorLevel') or 0)
        out.append(item)
    return out


def _audit_notice_public(rows):
    keys = ('CreatedTime', 'CreatedAccount', 'Operation', 'UpdateItem', 'BeforeValue', 'AfterValue')
    return [_audit_public(x, keys) for x in rows]


def _audit_filter_member(rows, query):
    mid = _audit_int_query(query or {}, 'memberid')
    if not mid:
        return []
    return [x for x in rows if int(x.get('MemberId') or 0) == mid]


def _audit_filter_date(rows, query, field):
    date_s = str(_query_value(query or {}, 'Date', '') or '').strip()
    if date_s:
        rows = [x for x in rows if str(x.get(field) or '').startswith(date_s)]
    return rows


def _audit_actor():
    """当前本地代理 persona；写日志不泄露密码，Level 对齐一级代理=2。"""
    try:
        rows = _agent_account_rows()
        row = next((x for x in rows if int(x.get('MemberLevel') or 0) == 2), rows[0] if rows else {})
        return (row.get('CustomAccount') or row.get('Account') or 'zzkk688888',
                int(row.get('MemberLevel') or 2))
    except Exception:
        return ('zzkk688888', 2)


def _agent_manage_actor(query):
    # _local_memberid 由代理 server 的已认证主体注入。账号与层级只取服务端行。
    # 无主体时显式留空，-1 让 membermanage 模板不显示层级，不走默认 L2。
    mid = _query_value(query or {}, '_local_memberid', '')
    actor = session_account_row(mid, 'agent') if mid else None
    if not actor or not actor.get('Account'):
        return '', -1
    level = actor.get('MemberLevel')
    return actor['Account'], int(level) if level is not None else -1


def _append_member_manage_log(member_id, description, before='', after='', game_id=None, operator=None, state=None):
    try:
        mid = int(member_id or 0)
    except Exception:
        mid = 0
    if not mid:
        return None
    account, level = operator or _audit_actor()
    row = {
        'MemberId': mid,
        'GameId': int(game_id or 0),
        'Description': description,
        'BeforeDescription': before,
        'AfterDescription': after,
        'OperatorAccount': account,
        'OperatorLevel': level,
        'CreatedIp': '',
        'CreatedTime': _audit_now(),
    }
    return _audit_append('member_manage_logs', row, state=state)


def _append_system_notice_log(operation, update_item, before_value='', after_value=''):
    account, _level = _audit_actor()
    row = {
        'CreatedTime': _audit_now(),
        'CreatedAccount': account,
        'Operation': operation,
        'UpdateItem': update_item,
        'BeforeValue': before_value,
        'AfterValue': after_value,
    }
    return _audit_append('system_notice_logs', row)


def _append_login_log(kind, member_id, account, client_ip=''):
    try:
        mid = int(member_id or 0)
    except Exception:
        mid = 0
    if not mid:
        return None
    key = 'operator_login_logs' if kind == 'operator' else 'member_login_logs'
    now = _audit_now()
    if kind == 'operator':
        # 真实 operator 日志：同一管理员重复登录时，前一条未登出记录在新登录同一时间以“重复登录”闭合。
        st = _state()
        rows = list(_audit_rows_from_state(st, key))
        changed = False
        for old in rows:
            if int(old.get('MemberId') or 0) == mid and not old.get('LogoutTime'):
                old['LogoutTime'] = now
                old['LogoutReason'] = u'重复登录'
                changed = True
        if changed:
            st[key] = rows
            _save_json(STATE_FILE, st)
    row = {
        'MemberId': mid,
        'Account': account or '',
        'LoginTime': now,
        'ClientIp': client_ip or '0.0.0.0',
        'LogoutTime': '',
        'LogoutReason': '',
    }
    return _audit_append(key, row)


def _close_login_log(member_id):
    """登出闭环：会员沿用 C6 既有口径；operator 按真实证据写“手动退出”。"""
    try:
        mid = int(member_id or 0)
    except Exception:
        mid = 0
    if not mid:
        return False
    closed = False
    st = _state()
    now = _audit_now()
    for key, reason in (('member_login_logs', u'手动退出'), ('operator_login_logs', u'手动退出')):
        rows = list(_audit_rows_from_state(st, key))
        for row in rows:
            if int(row.get('MemberId') or 0) == mid and not row.get('LogoutTime'):
                row['LogoutTime'] = now
                row['LogoutReason'] = reason
                closed = True
                break
        st[key] = rows
    if closed:
        _save_json(STATE_FILE, st)
    return closed


def api_member_login_log(query):
    rows = _audit_filter_member(_audit_rows_from_state(_state(), 'member_login_logs'), query or {})
    rows = _audit_filter_date(rows, query or {}, 'LoginTime')
    rows.sort(key=lambda x: (str(x.get('LoginTime') or ''), int(x.get('Id') or 0)), reverse=True)
    return resp(_audit_page(_audit_login_public(rows, mask_ip=True), query or {}, 'Data'))


def _api_operator_login_log_state(query):
    rows = _audit_filter_member(_audit_rows_from_state(_state(), 'operator_login_logs'), query or {})
    rows = _audit_filter_date(rows, query or {}, 'LoginTime')
    rows.sort(key=lambda x: (str(x.get('LoginTime') or ''), int(x.get('Id') or 0)), reverse=True)
    return resp(_audit_page(_audit_login_public(rows), query or {}, 'Data'))


def api_member_manage_log(query):
    rows = _audit_filter_member(_audit_rows_from_state(_state(), 'member_manage_logs'), query or {})
    gid = _audit_int_query(query or {}, 'gameid')
    if gid:
        rows = [x for x in rows if not int(x.get('GameId') or 0) or int(x.get('GameId') or 0) == gid]
    rows = _audit_filter_date(rows, query or {}, 'CreatedTime')
    rows.sort(key=lambda x: (str(x.get('CreatedTime') or ''), int(x.get('Id') or 0)), reverse=True)
    return resp(_audit_page(_audit_manage_public(rows), query or {}, 'Details'))


def api_system_notice_logs(query):
    # 2026-12-09 真实 zzk688/一级代理证据：Status=2/Data=对不起，您没有操作权限。
    # 本地授权管理上下文需显式打开开关；默认不伪造可读系统日志。
    if not _state().get('agent_system_notice_log_view_enabled'):
        return {'Status': 2, 'Data': '对不起，您没有操作权限。'}
    rows = list(_audit_rows_from_state(_state(), 'system_notice_logs'))
    rows = _audit_filter_date(rows, query or {}, 'CreatedTime')
    rows.sort(key=lambda x: (str(x.get('CreatedTime') or ''), int(x.get('Id') or 0)), reverse=True)
    return resp(_audit_page(_audit_notice_public(rows), query or {}, 'Details'))


def api_agent_logout(query, body=None):
    mid = _audit_int_query(query or {}, '_local_memberid')
    _close_login_log(mid)
    # 真登出：撤销服务端会话（旧 cookie 立即失效）+ IsOnline 回 false。
    session_revoke(_query_value(query or {}, '_local_sessionid', ''))
    row = _agent_account_find(mid)
    if row is not None and row.get('IsOnline'):
        row['IsOnline'] = False
        _agent_account_replace(row)
    return {'Status': 1, 'Data': ''}


def _notice_log_value(v):
    if isinstance(v, bool):
        return u'启用' if v else u'停用'
    return str(v)


def _notice_diff_parts(old, new):
    labels = [
        ('NoticeContent', u'公告内容'), ('IsUsed', u'是否启用'), ('ShowOrder', u'显示次序'),
        ('IsOperatorEnabled', u'代理可见'), ('IsMemberEnabled', u'会员可见'),
    ]
    for i in range(1, 10):
        labels.append(('IsLv%dEnabled' % i, u'Lv%d可见' % i))
    items = []
    before = []
    after = []
    for key, label in labels:
        ov = (old or {}).get(key)
        nv = (new or {}).get(key)
        if ov != nv:
            items.append(label)
            before.append(u'%s=%s' % (label, _notice_log_value(ov)))
            after.append(u'%s=%s' % (label, _notice_log_value(nv)))
    return items, before, after

_AGENT_NOTICE_BASELINE = None


def _agent_notice_baseline_rows():
    """读取代理端静态公告基线；写操作会在此基础上持久化到 shared/state.json。"""
    global _AGENT_NOTICE_BASELINE
    if _AGENT_NOTICE_BASELINE is not None:
        return json.loads(json.dumps(_AGENT_NOTICE_BASELINE, ensure_ascii=False))
    fp = os.path.join(os.path.dirname(BASE), 'daxin-agent', 'mock', 'data', 'Notice', 'GetNoticeList.json')
    try:
        with io.open(fp, encoding='utf-8') as f:
            rows = (((json.load(f) or {}).get('Data') or {}).get('Details') or [])
    except Exception:
        rows = []
    _AGENT_NOTICE_BASELINE = rows
    return json.loads(json.dumps(rows, ensure_ascii=False))


def _agent_notice_rows(create=False):
    st = _state()
    rows = st.get('agent_notices')
    if not isinstance(rows, list):
        rows = _agent_notice_baseline_rows()
        if create:
            st['agent_notices'] = rows
            _save_json(STATE_FILE, st)
    return json.loads(json.dumps(rows, ensure_ascii=False))


def _save_agent_notice_rows(rows):
    st = _state()
    st['agent_notices'] = rows
    _save_json(STATE_FILE, st)


def _case_value(mapping, *names):
    if not isinstance(mapping, dict):
        return ''
    lower = {str(k).lower(): v for k, v in mapping.items()}
    for name in names:
        v = lower.get(str(name).lower())
        if isinstance(v, list):
            return v[0] if v else ''
        if v not in (None, ''):
            return v
    return ''


def _boolish(v):
    if isinstance(v, bool):
        return v
    return str(v).lower() in ('1', 'true', 'yes', 'on')


def _notice_from_payload(raw):
    if not isinstance(raw, dict):
        return None, '参数错误'
    content = str(raw.get('NoticeContent') or '').strip()
    if not content:
        return None, '请输入公告内容'
    try:
        show_order = int(raw.get('ShowOrder') or 0)
    except Exception:
        return None, '显示次序错误'
    row = {
        'NoticeId': int(raw.get('NoticeId') or 0),
        'CreatedTime': str(raw.get('CreatedTime') or time.strftime('%Y-%m-%d %H:%M:%S')),
        'NoticeContent': content[:1024],
        'IsUsed': _boolish(raw.get('IsUsed')),
        'ShowOrder': show_order,
        'IsOperatorEnabled': _boolish(raw.get('IsOperatorEnabled')),
        'IsMemberEnabled': _boolish(raw.get('IsMemberEnabled')),
    }
    for i in range(1, 10):
        row['IsLv%dEnabled' % i] = _boolish(raw.get('IsLv%dEnabled' % i))
    return row, None


def _sorted_notice_rows(rows):
    """公告排序：显示次序大者靠前；同次序按公告编号倒序。

    真实基线全部为 ShowOrder=0，无法从上游证据区分升降序；此处按后台
    “显示次序”通常语义实现为本地结构推断，并在测试中固定行为。
    """
    return sorted(rows, key=lambda x: (-int(x.get('ShowOrder') or 0), -int(x.get('NoticeId') or 0)))


def api_agent_notice_list(query, end='agent'):
    # 真实 zzk688/一级代理只读取证（2026-12-09）：GetNoticeList 返回
    # Status=2/Data=对不起，您没有操作权限。授权管理上下文必须显式打开本地开关。
    # 管理端（公司）真实 shell 的 Global.Privileges 带 NotifyUpdate，列表与维护均可用。
    if not _notice_manage_allowed(end):
        return {'Status': 2, 'Data': '对不起，您没有操作权限。'}
    rows = _sorted_notice_rows(_agent_notice_rows())
    page_size = min(100, _query_int(query, 'PageSize', 30))
    try:
        page_index = max(1, int(_query_value(query, 'PageIndex', '1') or 1))
    except Exception:
        page_index = 1
    start = (page_index - 1) * page_size
    details = rows[start:start + page_size]
    return resp({
        'Details': details,
        'IsTradingBackendCompany': False,
        'PageIndex': page_index,
        'PageSize': page_size,
        'RecordCount': len(rows),
        'PageCount': max(1, (len(rows) + page_size - 1) // page_size),
    })


def api_agent_notice_data(query, end='agent'):
    if not _notice_manage_allowed(end):
        return {'Status': 2, 'Data': '对不起，您没有操作权限。'}
    raw_id = _query_value(query, 'NoticeId', '') or _query_value(query, 'noticeid', '')
    try:
        nid = int(raw_id or 0)
    except Exception:
        nid = 0
    if not nid:
        return {'Status': 2, 'Data': '参数错误'}
    row = next((x for x in _agent_notice_rows() if int(x.get('NoticeId') or 0) == nid), None)
    if not row:
        return {'Status': 2, 'Data': '公告不存在'}
    return resp(row)


def _agent_notice_write_allowed():
    # 当前本地代理 persona 对齐真实 zzk688/一级代理：Global.Privileges 无 NotifyUpdate。
    # 授权公司/上级场景的公告管理引擎保留，但必须显式打开该本地仿真开关，不能默认假放权。
    return bool((_state().get('agent_notice_write_enabled')))


def _notice_manage_allowed(end='agent'):
    """公告维护权限：管理端公司身份带 NotifyUpdate；代理端仍按本地开关。"""
    return (end or 'agent') == 'admin' or _agent_notice_write_allowed()


def agent_notice_write_enabled():
    """代理 server 渲染 shell 权限时读取的公开开关。"""
    return _agent_notice_write_allowed()


def api_agent_notice_save(body, create=True, end='agent'):
    if not _notice_manage_allowed(end):
        return {'Status': 2, 'Data': '未授权的操作'}
    raw = _case_value(body or {}, 'data', 'Data')
    try:
        payload = json.loads(raw) if isinstance(raw, str) else raw
    except Exception:
        payload = None
    row, err = _notice_from_payload(payload)
    if err:
        return {'Status': 2, 'Data': err}
    rows = _agent_notice_rows(create=True)
    if create:
        if row['NoticeId']:
            return {'Status': 2, 'Data': '参数错误'}
        row['NoticeId'] = max([int(x.get('NoticeId') or 0) for x in rows] or [0]) + 1
        row['CreatedTime'] = time.strftime('%Y-%m-%d %H:%M:%S')
        rows.insert(0, row)
    else:
        nid = int(row['NoticeId'] or 0)
        if not nid:
            return {'Status': 2, 'Data': '参数错误'}
        idx = next((i for i, x in enumerate(rows) if int(x.get('NoticeId') or 0) == nid), -1)
        if idx < 0:
            return {'Status': 2, 'Data': '公告不存在'}
        old_row = dict(rows[idx])
        row['CreatedTime'] = rows[idx].get('CreatedTime') or row['CreatedTime']
        rows[idx] = row
    _save_agent_notice_rows(rows)
    if create:
        _append_system_notice_log(u'新增公告', u'公告内容', '', row.get('NoticeContent') or '')
    else:
        items, before, after = _notice_diff_parts(old_row, row)
        _append_system_notice_log(u'修改公告', u'、'.join(items) if items else u'无变化',
                                  u'；'.join(before), u'；'.join(after))
    return {'Status': 1, 'Data': '保存成功'}


def api_agent_notice_delete(body, end='agent'):
    if not _notice_manage_allowed(end):
        return {'Status': 2, 'Data': '未授权的操作'}
    raw_id = _case_value(body or {}, 'NoticeId', 'noticeid')
    try:
        nid = int(raw_id or 0)
    except Exception:
        nid = 0
    if not nid:
        return {'Status': 2, 'Data': '参数错误'}
    rows = _agent_notice_rows(create=True)
    doomed = next((x for x in rows if int(x.get('NoticeId') or 0) == nid), None)
    keep = [x for x in rows if int(x.get('NoticeId') or 0) != nid]
    if len(keep) == len(rows):
        return {'Status': 2, 'Data': '公告不存在'}
    _save_agent_notice_rows(keep)
    _append_system_notice_log(u'删除公告', u'公告内容', (doomed or {}).get('NoticeContent') or '', '')
    return {'Status': 1, 'Data': '删除成功'}


def _notice_visible_for_audience(row, audience='member', level=None):
    """公告受众过滤。

    管理端「公告设定」按 管理员 / 一级~九级代理 / 会员 逐项勾选，读取时按登录身份取对应字段：
    公司级(Level 0/1) → IsOperatorEnabled；一级~九级代理(Level 2~10) → IsLv{level-1}Enabled；
    会员(Level 11) → IsMemberEnabled。level 缺省时沿用本地一级代理 persona（IsLv1Enabled）。
    管理列表不过滤，受众过滤只作用于 GetLatestNotices/GetUpdateData。
    """
    if not row.get('IsUsed'):
        return False
    audience = (audience or 'member').lower()
    if audience in ('admin', 'operator', 'company'):
        return bool(row.get('IsOperatorEnabled'))
    if audience in ('member', 'h5'):
        return bool(row.get('IsMemberEnabled'))
    try:
        lv = int(level) if level not in (None, '') else 2
    except Exception:
        lv = 2
    if lv in (0, 1):
        return bool(row.get('IsOperatorEnabled'))
    if lv == 11:
        return bool(row.get('IsMemberEnabled'))
    if 2 <= lv <= 10:
        return bool(row.get('IsLv%dEnabled' % (lv - 1)))
    return bool(row.get('IsLv1Enabled'))


def _notice_viewer_level(query, audience='member'):
    """当前会话的公告可见层级：会员 11、公司 1、代理取会话账号 MemberLevel。"""
    audience = (audience or 'member').lower()
    if audience in ('member', 'h5'):
        return 11
    if audience in ('admin', 'operator', 'company'):
        return 1
    mid = _query_value(query or {}, '_local_memberid', '')
    try:
        mid = int(mid)
    except Exception:
        mid = 0
    if mid:
        row = session_account_row(mid, 'agent') or {}
        try:
            lv = int(row.get('MemberLevel'))
        except Exception:
            lv = 0
        if lv:
            return lv
        if row:
            # 操作员（公司/总控）不在代理树上，按公司级公告字段读取。
            return 1
    return 2


def notice_rows(limit=4, audience='member', level=None):
    # 会员/代理/管理端公告同源，但按受众字段过滤；无匹配时保持真实空列表语义，
    # 不回退演示公告，否则“取消会员可见”会错误地重新显示旧公告。
    rows = []
    try:
        for x in _sorted_notice_rows(_agent_notice_rows()):
            if _notice_visible_for_audience(x, audience, level):
                rows.append({'CreatedTime': x.get('CreatedTime'), 'NoticeContent': x.get('NoticeContent')})
    except Exception:
        rows = []
    try:
        n = max(1, int(limit))
    except Exception:
        n = 4
    return rows[:n]


def api_latest_notices(query, audience='member', level=None):
    lim = _query_value(query, 'DataLimit', '1')
    return resp({'Details': notice_rows(lim, audience, level)})


def api_notice_update(query, audience='member', level=None):
    now = time.strftime('%Y-%m-%d %H:%M:%S')
    begin = _query_value(query, 'BeginTime', '')
    details = []
    if begin:
        # 首次调用不带 BeginTime，只建立服务端时间基线；后续轮询返回该时间之后
        # 新发布且对当前受众可见的公告。日期格式固定为 Y-m-d H:i:s，可直接按字符串比较。
        for x in notice_rows(1000, audience, level):
            if str(x.get('CreatedTime') or '') > str(begin):
                details.append(x)
    # 与真实捕获一致：即使无增量也带通用分页/状态字段。
    return resp({'Details': details, 'DataTime': now, 'IsPaused': False, 'Data': None,
                 'PageIndex': 1, 'PageSize': 30, 'RecordCount': len(details), 'PageCount': 1})

# ---------- 方式投 ----------
WAYBET_NAMES = {1: '指定位置投注', 2: '跟上期两面', 3: '长龙投注', 4: '开某投某', 5: '追号'}


def _first(mapping, key, default=''):
    v = (mapping or {}).get(key, default)
    if isinstance(v, list):
        v = v[0] if v else default
    return default if v is None else v


def _json_arg(value, default=None):
    if isinstance(value, list):
        value = value[0] if value else ''
    try:
        return json.loads(value)
    except Exception:
        return default


def _waybet_store():
    st = _state()
    wb = st.setdefault('waybet', {})
    return st, wb


def _waybet_rows(game_id=None):
    st, wb = _waybet_store()
    rows = []
    for gid, items in wb.items():
        try:
            gid_int = int(gid)
        except Exception:
            continue
        if game_id and gid_int != int(game_id):
            continue
        for item in items:
            row = dict(item)
            row.setdefault('GameId', gid_int)
            row.setdefault('GameName', game_config(gid_int)['GameName'])
            rows.append(row)
    rows.sort(key=lambda x: int(x.get('SettingId') or 0))
    return rows


def _waybet_save_rows(game_id, rows):
    st, wb = _waybet_store()
    wb[str(int(game_id))] = rows
    _save_json(STATE_FILE, st)


def _waybet_display_bet_money(data):
    vals = str(data.get('MoneyBetList') or '').split(',')
    try:
        return float(vals[0]) if vals and vals[0] else 0
    except Exception:
        return vals[0] if vals else 0


def _waybet_normalize(data, game_id, setting_id=None):
    try:
        way_id = int(data.get('WayBetId') or data.get('Type') or data.get('type') or 1)
    except Exception:
        way_id = 1
    # 前端 payload 不直接带 WayBetId 时，由调用端根据 Create/Update 路径补齐。
    row = dict(data)
    row['SettingId'] = int(setting_id or row.get('SettingId') or 0)
    row['GameId'] = int(game_id)
    row['GameName'] = game_config(game_id)['GameName']
    row['WayBetId'] = way_id
    row['WayBetName'] = WAYBET_NAMES.get(way_id, WAYBET_NAMES[1])
    row['SettingName'] = row.get('SettingName') or row['WayBetName']
    row['BetMoney'] = _waybet_display_bet_money(row)
    row['MaxWinMoney'] = float(row.get('MaxWinMoney') or 0)
    row['MaxLoseMoney'] = float(row.get('MaxLoseMoney') or 0)
    row['TodayProfitMoney'] = float(row.get('TodayProfitMoney') or 0)
    row['IsEnabled'] = int(row.get('IsEnabled') or 0)
    if way_id == 3 and row.get('IsPositiveBet') in (None, '') and row.get('IsBetSame') not in (None, ''):
        row['IsPositiveBet'] = str(row.get('IsBetSame')).lower() in ('1', 'true', 'yes')
    return row


WAYBET_POSITION_TITLES = {
    1: ['冠军', '亚军', '第三名', '第四名', '第五名', '第六名', '第七名', '第八名', '第九名', '第十名', '冠亚'],
    2: ['第一球', '第二球', '第三球', '第四球', '第五球', '总和'],
    3: ['第一球', '第二球', '第三球', '第四球', '第五球', '第六球', '第七球', '第八球', '总和'],
    4: ['第一球', '第二球', '第三球', '总和'],
}
WAYBET_OPTION_NAMES = {'11': '大', '12': '小', '13': '单', '14': '双', '15': '龙', '16': '虎'}


def _waybet_position_name(game_id, pos):
    try:
        idx = int(pos) - 1
    except Exception:
        return str(pos)
    gt = int(game_config(game_id)['GameType'])
    titles = WAYBET_POSITION_TITLES.get(gt, WAYBET_POSITION_TITLES[1])
    return titles[idx] if 0 <= idx < len(titles) else str(pos)


def _waybet_option_name(value):
    v = str(value)
    return WAYBET_OPTION_NAMES.get(v, v)


# ---------- 方式投自动策略引擎（本地结构推断；说明文案来自真实前端模板） ----------
_WAYBET_ENGINE_RUNNING = False


def _waybet_ladder(row):
    vals = []
    for x in str(row.get('MoneyBetList') or '').split(','):
        try:
            v = float(str(x).strip())
            if v > 0:
                vals.append(v)
        except Exception:
            pass
    return vals[:20] or [0.0]


def _waybet_runtime(st):
    rt = st.setdefault('waybet_runtime', {})
    rt.setdefault('progress', {})
    rt.setdefault('evaluated', {})
    return rt


def _waybet_progress_key(setting_id, bet_no):
    return '%s:%s' % (int(setting_id or 0), int(bet_no or 0))


def _waybet_amount(row, st, bet_no):
    ladder = _waybet_ladder(row)
    rt = _waybet_runtime(st)
    key = _waybet_progress_key(row.get('SettingId'), bet_no)
    try:
        idx = int((rt.get('progress') or {}).get(key) or 0)
    except Exception:
        idx = 0
    idx = max(0, min(idx, len(ladder) - 1))
    return ladder[idx]


def _waybet_note_settled_bet(st, bet):
    """按真实说明按单个投注项推进翻倍层级。

    MoneyMode=1 中翻倍；=2 不中翻倍。触发反向结果后 MoneyReturnMode=1 回第一个，
    -1 回上一个。和局不推进。该状态机是依据真实页面说明实现的本地推断。
    """
    try:
        sid = int(bet.get('WayBetPkId') or 0)
    except Exception:
        sid = 0
    if not sid:
        return False
    row = _waybet_find(sid, bet.get('GameId'))
    if not row:
        return False
    try:
        mode = int(row.get('MoneyMode') or 0)
    except Exception:
        mode = 0
    if mode not in (1, 2):
        return False
    status = str(bet.get('ResultStatus') or '')
    if status == '和':
        return False
    won = status == '赢'
    trigger = won if mode == 1 else not won
    rt = _waybet_runtime(st)
    key = _waybet_progress_key(sid, bet.get('BetNo'))
    try:
        idx = int((rt.get('progress') or {}).get(key) or 0)
    except Exception:
        idx = 0
    ladder_len = max(1, len(_waybet_ladder(row)))
    if trigger:
        idx = min(idx + 1, ladder_len - 1)
    else:
        try:
            ret = int(row.get('MoneyReturnMode') or 1)
        except Exception:
            ret = 1
        idx = max(0, idx - 1) if ret == -1 else 0
    if int((rt.get('progress') or {}).get(key) or 0) == idx:
        return False
    rt['progress'][key] = idx
    return True


def _waybet_type1_betno(pos, opt):
    pos = int(pos); opt = int(opt)
    if pos == 11:
        if opt in (11, 12):
            return 200200 + (opt - 10)
        if opt in (13, 14):
            return 200300 + (opt - 12)
        if 3 <= opt <= 19:
            return 200100 + opt
        return None
    if not 1 <= pos <= 10:
        return None
    base = (200 + pos) * 1000
    if opt in (11, 12):
        return base + 200 + (opt - 10)
    if opt in (13, 14):
        return base + 300 + (opt - 12)
    if opt in (15, 16) and pos <= 5:
        return base + 400 + (opt - 14)
    if 1 <= opt <= 10:
        return base + 100 + opt
    return None


def _waybet_type2_betno(pos, opt):
    pos = int(pos); opt = int(opt)
    if pos == 6:
        if opt in (11, 12):
            return 100200 + (opt - 10)
        if opt in (13, 14):
            return 100300 + (opt - 12)
        return None
    if not 1 <= pos <= 5:
        return None
    head = (100 + pos) * 10
    if opt in (11, 12):
        return (head + 2) * 100 + (opt - 10)
    if opt in (13, 14):
        return (head + 3) * 100 + (opt - 12)
    if opt in (15, 16, 17) and pos == 1:
        return (head + 4) * 100 + (opt - 14)
    if 0 <= opt <= 9:
        return (head + 1) * 100 + opt
    return None


def _waybet_position_betno(game_id, pos, opt):
    """位置玩法 BetNo。type1/type2 使用前端抽象选项；type3/type4 payload 本身即完整 BetNo。"""
    gt = int(game_config(game_id)['GameType'])
    try:
        opt_int = int(opt)
    except Exception:
        return None
    if gt == 1:
        return _waybet_type1_betno(pos, opt_int)
    if gt == 2:
        return _waybet_type2_betno(pos, opt_int)
    # 快乐彩/快三模板直接提交完整 BetNo；只接受当前赔率表中存在的项。
    if opt_int >= 10000 or (gt == 3 and opt_int >= 400000):
        return opt_int
    return opt_int if opt_int >= 100000 else None



def _waybet_double_cat(value):
    """跟上期/长龙的两面类型归一。

    真实模板提交 1/2/3...；早期本地 CRUD 回归沿用抽象 BetOption 11/13/15。
    引擎兼容后者：11/12→大小，13/14→单双，15/16→龙虎。
    """
    try:
        v = int(value)
    except Exception:
        return 0
    if v in (11, 12):
        return 1
    if v in (13, 14):
        return 2
    if v in (15, 16):
        return 3
    return v


def _waybet_group_outcome(game_id, pos, cat, nums):
    """两面组上期结果：1=大/单/龙/尾大/合单，2=小/双/虎/尾小/合双，3=和。"""
    gt = int(game_config(game_id)['GameType'])
    pos = int(pos); cat = int(cat)
    try:
        if gt == 1:
            if pos in (0, 11):
                total = nums[0] + nums[1]
                if cat in (1, 4):
                    return None if total == 11 else (1 if total > 11 else 2)
                if cat in (2, 5):
                    return None if total == 11 else (1 if total % 2 else 2)
                return None
            n = nums[pos - 1]
            if cat == 1:
                return 1 if n >= 6 else 2
            if cat == 2:
                return 1 if n % 2 else 2
            if cat == 3 and pos <= 5:
                a, b = nums[pos - 1], nums[10 - pos]
                return 1 if a > b else (2 if a < b else 3)
        elif gt == 2:
            if pos == 6:
                total = sum(nums[:5])
                if cat in (1, 4):
                    return 1 if total >= 23 else 2
                if cat in (2, 5):
                    return 1 if total % 2 else 2
                return None
            n = nums[pos - 1]
            if cat == 1:
                return 1 if n >= 5 else 2
            if cat == 2:
                return 1 if n % 2 else 2
            if cat == 3 and pos == 1:
                a, b = nums[0], nums[4]
                return 1 if a > b else (2 if a < b else 3)
        elif gt == 3:
            if pos == 0:
                total = sum(nums[:8])
                if cat in (1, 6):
                    return None if total == 84 else (1 if total > 84 else 2)
                if cat in (2, 7):
                    return 1 if total % 2 else 2
                if cat in (4, 8):
                    return 1 if total % 10 >= 5 else 2
                return None
            n = nums[pos - 1]
            if cat == 1:
                return 1 if n >= 11 else 2
            if cat == 2:
                return 1 if n % 2 else 2
            if cat == 3 and pos <= 4:
                a, b = nums[pos - 1], nums[8 - pos]
                return 1 if a > b else (2 if a < b else 3)
            if cat == 4:
                return 1 if n % 10 >= 5 else 2
            if cat == 5:
                return 1 if ((n // 10 + n % 10) % 2) else 2
        elif gt == 4:
            total = sum(nums[:3])
            if cat == 1:
                return 1 if total >= 11 else 2
            if cat == 2:
                return 1 if total % 2 else 2
    except Exception:
        return None
    return None


def _waybet_group_betno(game_id, pos, cat, side):
    gt = int(game_config(game_id)['GameType'])
    pos = int(pos); cat = int(cat); side = int(side)
    if side not in (1, 2):
        return None
    if gt == 1:
        if pos in (0, 11):
            if cat in (1, 4):
                return 200200 + side
            if cat in (2, 5):
                return 200300 + side
            return None
        base = (200 + pos) * 1000
        kind = {1: 2, 2: 3, 3: 4}.get(cat)
        return base + kind * 100 + side if kind and (cat != 3 or pos <= 5) else None
    if gt == 2:
        if pos == 6:
            if cat in (1, 4):
                return 100200 + side
            if cat in (2, 5):
                return 100300 + side
            return None
        head = (100 + pos) * 10
        kind = {1: 2, 2: 3, 3: 4}.get(cat)
        if not kind or (cat == 3 and pos != 1):
            return None
        return (head + kind) * 100 + side
    if gt == 3:
        if pos == 0:
            if cat in (1, 6):
                return 400200 + side
            if cat in (2, 7):
                return 400300 + side
            if cat in (4, 8):
                return 400600 + side
            return None
        head = (400 + pos) * 10
        kind = {1: 2, 2: 3, 3: 4, 4: 6, 5: 7}.get(cat)
        if not kind or (cat == 3 and pos > 4):
            return None
        return (head + kind) * 100 + side
    if gt == 4:
        if cat == 1:
            return 1300200 + side
        if cat == 2:
            return 1300300 + side
    return None


def _waybet_draw_matches(game_id, pos, draw_result, nums):
    try:
        val = int(draw_result)
    except Exception:
        return False
    mapping = {11: (1, 1), 12: (1, 2), 13: (2, 1), 14: (2, 2), 15: (3, 1), 16: (3, 2), 17: (3, 3)}
    if val in mapping:
        cat, side = mapping[val]
        return _waybet_group_outcome(game_id, pos, cat, nums) == side
    try:
        return nums[int(pos) - 1] == val
    except Exception:
        return False


def _waybet_dragon_positions(game_id, cat):
    gt = int(game_config(game_id)['GameType'])
    cat = int(cat)
    if gt == 1:
        if cat in (1, 2):
            return list(range(1, 11))
        if cat == 3:
            return list(range(1, 6))
        if cat in (4, 5):
            return [11]
    elif gt == 2:
        if cat in (1, 2):
            return list(range(1, 6))
        if cat == 3:
            return [1]
        if cat in (4, 5):
            return [6]
    elif gt == 3:
        if cat in (1, 2, 4, 5):
            return list(range(1, 9))
        if cat == 3:
            return list(range(1, 5))
        if cat in (6, 7, 8):
            return [0]
    elif gt == 4 and cat in (1, 2):
        return [1]
    return []


def _waybet_dragon_streak(game_id, pos, cat, ts=None):
    draws = recent_draws(30, game_id, ts)
    last = None
    count = 0
    for draw in draws:
        side = _waybet_group_outcome(game_id, pos, cat, draw['numbers'])
        if side not in (1, 2):
            break
        if last is None:
            last = side
            count = 1
        elif side == last:
            count += 1
        else:
            break
    return last, count


def _waybet_target_betnos(row, ts=None):
    """按五类真实前端说明计算本期目标 BetNo；无法支持的项返回空而不是伪造。"""
    gid = int(row.get('GameId') or GAME_ID)
    info = period_info(ts, game_id=gid)
    nums = draw_info(info['prev_no'], gid)['numbers']
    way = int(row.get('WayBetId') or 1)
    out = []
    if way == 1:
        for detail in row.get('Details') or []:
            for opt in detail.get('BetOption') or []:
                bn = _waybet_position_betno(gid, detail.get('Position'), opt)
                if bn:
                    out.append(bn)
    elif way == 2:
        for detail in row.get('Details') or []:
            pos = int(detail.get('Position') or 0)
            positive = str(detail.get('IsPositiveBet')).lower() in ('1', 'true', 'yes')
            for cat in detail.get('BetOption') or []:
                cat = _waybet_double_cat(cat)
                side = _waybet_group_outcome(gid, pos, cat, nums)
                if side in (1, 2):
                    if not positive:
                        side = 3 - side
                    bn = _waybet_group_betno(gid, pos, cat, side)
                    if bn:
                        out.append(bn)
    elif way == 3:
        try:
            min_len = int(row.get('MinLength') or 2)
            length_type = int(row.get('LengthType') or 1)
        except Exception:
            min_len, length_type = 2, 1
        positive = bool(row.get('IsPositiveBet')) or str(row.get('IsPositiveBet')).lower() in ('1', 'true')
        cats = row.get('DoubleType') or []
        if not isinstance(cats, list):
            cats = [cats]
        for cat in cats:
            cat = _waybet_double_cat(cat)
            for pos in _waybet_dragon_positions(gid, cat):
                side, count = _waybet_dragon_streak(gid, pos, cat, ts)
                if side not in (1, 2):
                    continue
                matched = count == min_len if length_type == 1 else count >= min_len
                if not matched:
                    continue
                if not positive:
                    side = 3 - side
                bn = _waybet_group_betno(gid, pos, cat, side)
                if bn:
                    out.append(bn)
    elif way == 4:
        pos = row.get('Position')
        if pos and _waybet_draw_matches(gid, pos, row.get('DrawResult'), nums):
            for opt in row.get('BetOption') or []:
                bn = _waybet_position_betno(gid, pos, opt)
                if bn:
                    out.append(bn)
    elif way == 5:
        if int(game_config(gid)['GameType']) == 1:
            try:
                car = int(row.get('CarNo') or 0)
                pos = nums.index(car) + 1
            except Exception:
                pos = 0
            if pos:
                for opt in row.get('BetOption') or []:
                    bn = _waybet_type1_betno(pos, opt)
                    if bn:
                        out.append(bn)
    # 去重但保持顺序；同一投注项只下一笔，金额层级按投注项独立推进。
    seen = set()
    uniq = []
    for bn in out:
        try:
            bn = int(bn)
        except Exception:
            continue
        if bn not in seen:
            seen.add(bn)
            uniq.append(bn)
    return uniq


def _waybet_stop_for_profit(row):
    stats = _waybet_linked_stats(row.get('SettingId'))
    profit = float(stats.get('profit') or 0)
    try:
        max_win = float(row.get('MaxWinMoney') or 0)
        max_lose = float(row.get('MaxLoseMoney') or 0)
    except Exception:
        max_win = max_lose = 0
    return (max_win > 0 and profit >= max_win) or (max_lose > 0 and profit <= -max_lose)


def run_waybet_engine(game_id=None, ts=None):
    """执行启用方式投的当前期自动投注；幂等、按方案/期号只评估一次。

    触发时机：本地仿真无独立后台守护进程，因此挂在会员投注资料轮询与结算路径上；
    这等价于本地调度器.tick。生成规则来自真实页面“设置说明”，具体阈值/反向结果
    仍属本地结构推断，测试也把该边界写明。
    """
    global _WAYBET_ENGINE_RUNNING
    if _WAYBET_ENGINE_RUNNING:
        return {'running': True, 'generated': 0, 'evaluated': 0}
    _WAYBET_ENGINE_RUNNING = True
    generated = 0
    evaluated = 0
    try:
        st, wb = _waybet_store()
        rt = _waybet_runtime(st)
        changed = False
        rows_to_run = []
        for gid_key, rows in list(wb.items()):
            try:
                gid = int(gid_key)
            except Exception:
                continue
            if game_id and gid != int(game_id):
                continue
            for row in rows:
                if not int(row.get('IsEnabled') or 0):
                    continue
                if _waybet_stop_for_profit(row):
                    row['IsEnabled'] = 0
                    row['StoppedReason'] = '达到当日止盈/止损金额'
                    changed = True
                    continue
                rows_to_run.append((gid, row))
        if changed:
            _save_json(STATE_FILE, st)
        member_account = _current_member_account()
        for gid, row in rows_to_run:
            info = period_info(ts, game_id=gid)
            if info.get('is_closed') or _game_fast_closed(st, gid):
                continue
            sid = int(row.get('SettingId') or 0)
            eval_key = '%s:%s:%s' % (sid, gid, info['period_no'])
            if eval_key in (rt.get('evaluated') or {}):
                continue
            # 闸门：Go 管辖账户不在 sim 出单（出单即与 Go 账房分叉）；
            # 记入评估锁避免逐请求重试，read-source 未启用时返回 None 不拦截。
            if _go_read_source(member_account, gid) == 'go':
                evaluated += 1
                rt['evaluated'][eval_key] = {
                    'time': time.strftime('%Y-%m-%d %H:%M:%S'),
                    'period_no': info['period_no'], 'planned': 0, 'created': 0,
                    'skipped': 'go-managed-account',
                }
                st['waybet_runtime'] = rt
                _save_json(STATE_FILE, st)
                continue
            betnos = _waybet_target_betnos(row, ts)
            odds_rows = {int(x.get('BetNo') or 0): x for x in game_odds_rows(gid)}
            items = []
            for bn in betnos:
                odds_row = odds_rows.get(int(bn))
                if not odds_row or int(odds_row.get('IsPaused') or 0):
                    continue
                money = _waybet_amount(row, st, bn)
                if money <= 0:
                    continue
                items.append({
                    'BetNo': int(bn), 'Odds': float(odds_row.get('Odds') or 0), 'BetMoney': money,
                    'WayBetPkId': sid, 'WayBetMoney': money,
                })
            evaluated += 1
            rt['evaluated'][eval_key] = {'time': time.strftime('%Y-%m-%d %H:%M:%S'), 'planned': len(items), 'created': 0}
            # 先持久化评估锁，再下注，避免 place_bet 内保存 state 时覆盖 runtime。
            st['waybet_runtime'] = rt
            _save_json(STATE_FILE, st)
            created = 0
            error = ''
            if items:
                result = place_bet(items, account=_current_member_account(), game_id=gid, ts=ts)
                if int(result.get('Status') or 0) == 1:
                    created = sum(1 for x in (result.get('Data') or {}).get('BetItems') or [] if int(x.get('Status') or 0) == 1)
                else:
                    error = str(result.get('Data') or '')
            generated += created
            st2 = _state()
            rt2 = _waybet_runtime(st2)
            rt2['evaluated'][eval_key] = {
                'time': time.strftime('%Y-%m-%d %H:%M:%S'),
                'period_no': info['period_no'], 'planned': len(items), 'created': created,
                'error': error, 'betnos': [x['BetNo'] for x in items],
            }
            # 控制状态文件大小，只保留最近 1000 个评估键。
            if len(rt2['evaluated']) > 1000:
                for old_key in list(rt2['evaluated'].keys())[:-1000]:
                    rt2['evaluated'].pop(old_key, None)
            st2['waybet_runtime'] = rt2
            _save_json(STATE_FILE, st2)
        return {'running': False, 'generated': generated, 'evaluated': evaluated}
    finally:
        _WAYBET_ENGINE_RUNNING = False


def _waybet_linked_stats(setting_id):
    """方式投列表数值与注单联动：按本日已结算联动注单聚合投注额/净盈亏。

    2026-12-09 2002 真实跨期证据确认：未结算注单不进入 TodayProfitMoney，
    结算后该字段会随输赢变化；但样本首亏后赢的合计接近 0，尚不足以区分
    是否包含退水；本地按 NUMERIC(18,6) 精确聚合。注单上的
    WayBetPkId/WayBetMoney 联结字段也未在真实响应中出现。
    """
    try:
        sid = int(setting_id or 0)
    except Exception:
        sid = 0
    today = time.strftime('%Y-%m-%d')
    money = 0.0
    profit = 0.0
    count = 0
    for bet in _bets():
        if int(bet.get('WayBetPkId') or 0) != sid:
            continue
        if str(bet.get('BetTime') or '')[:10] != today:
            continue
        count += 1
        money += float(bet.get('WayBetMoney') or bet.get('TotalBetMoney') or bet.get('BetMoney') or 0)
        if int(bet.get('SettleStatus') or 0) == 1:
            if bet.get('MemberNetProfitMoney') is not None:
                profit += float(bet.get('MemberNetProfitMoney') or 0)
            else:
                profit += float(bet.get('MemberProfitMoney') or 0) + float(bet.get('MemberWaterMoney') or 0)
    return {'count': count, 'money': round(money, 6), 'profit': round(profit, 6)}



def _waybet_compact_money(value):
    try:
        num = float(value)
        return str(int(num)) if num.is_integer() else str(num)
    except Exception:
        return str(value or '')


def _waybet_api_list_row(row, all_games=False):
    """/WayBet/List 输出行对齐 2026-12-09 真实非空证据。

    真实游戏内 List 行：GameId=0/GameName=null/PlayTypeId=0，IsEnabled 是布尔，
    BetMoney 是配置金额字符串，Details 已是“冠军/大”展示结构；成功写响应 Data=null。
    AllList 需要 GameId/GameName 供前端跨游戏操作，保留实际值。
    """
    out = dict(row)
    stats = _waybet_linked_stats(row.get('SettingId'))
    if all_games:
        out['GameId'] = int(row.get('GameId') or 0)
        out['GameName'] = row.get('GameName') or game_config(out['GameId'])['GameName']
    else:
        out['GameId'] = 0
        out['GameName'] = None
    out['PlayTypeId'] = int(row.get('PlayTypeId') or 0)
    # 真实证据确认 BetMoney 是配置金额字符串，不是当日累计投注额。
    first_money = str(row.get('MoneyBetList') or '').split(',')[0]
    out['BetMoney'] = _waybet_compact_money(first_money or row.get('BetMoney') or '0')
    out['MaxWinMoney'] = _json_money(row.get('MaxWinMoney') or 0)
    out['MaxLoseMoney'] = _json_money(row.get('MaxLoseMoney') or 0)
    out['TodayProfitMoney'] = _json_money(stats['profit'] if stats['count'] else (row.get('TodayProfitMoney') or 0))
    out['IsEnabled'] = bool(int(row.get('IsEnabled') or 0))
    if int(row.get('WayBetId') or 0) == 1:
        out['WayBetName'] = '指定位置'  # 真实非空 List 证据；编辑页标题仍是“指定位置投注”。
    out['Details'] = _waybet_detail_text(row)
    return out

def api_waybet_list(query, body, game_id, all_games=False):
    gid = None if all_games else int(game_id or GAME_ID)
    rows = [_waybet_api_list_row(row, all_games) for row in _waybet_rows(gid)]
    data = {'Settings': rows}
    if not all_games:
        data['GameId'] = int(gid)  # 真实抓包 List.json 包含当前游戏 id
    return resp(data)


def _waybet_find(row_id, game_id=None):
    for row in _waybet_rows(game_id):
        if int(row.get('SettingId') or 0) == int(row_id):
            return row
    return None


def _waybet_detail_text(row):
    details = row.get('Details')
    out = []
    if isinstance(details, list):
        for item in details:
            pos = item.get('Position')
            opts = item.get('BetOption') or []
            if not isinstance(opts, list):
                opts = [opts]
            out.append({'Position': _waybet_position_name(row.get('GameId') or GAME_ID, pos), 'Content': '、'.join(_waybet_option_name(x) for x in opts)})
    elif row.get('Position'):
        opts = row.get('BetOption') or []
        if not isinstance(opts, list):
            opts = [opts]
        out.append({'Position': _waybet_position_name(row.get('GameId') or GAME_ID, row.get('Position')), 'Content': '、'.join(_waybet_option_name(x) for x in opts)})
    elif row.get('CarNo'):
        opts = row.get('BetOption') or []
        if not isinstance(opts, list):
            opts = [opts]
        out.append({'Position': '车号 %s' % row.get('CarNo'), 'Content': '、'.join(_waybet_option_name(x) for x in opts)})
    elif row.get('DoubleType'):
        types = row.get('DoubleType') or []
        if not isinstance(types, list):
            types = [types]
        out.append({'Position': '两面类型', 'Content': '、'.join(_waybet_option_name(x) for x in types)})
    return out


def api_waybet_detail(query, body, game_id):
    rid = _first(query, 'Id', _first(query, 'id', _first(body, 'Id', '')))
    if not str(rid or ''):
        return {'Status': 2, 'Data': '参数错误(C1)'}
    row = _waybet_find(rid, None)
    if not row:
        return {'Status': 2, 'Data': '方案不存在'}
    return resp(_waybet_detail_text(row))


def api_waybet_get_edit_detail(kind, query, body, game_id):
    rid = _first(query, 'Id', _first(query, 'id', _first(body, 'Id', '')))
    if not str(rid or ''):
        return {'Status': 2, 'Data': '参数错误(C1)'}
    row = _waybet_find(rid, game_id)
    if not row:
        return {'Status': 2, 'Data': '方案不存在'}
    data = dict(row)
    # 编辑页模板要求这些键始终存在，即使新建/空数据也不能 undefined。
    data.setdefault('Details', [])
    data.setdefault('DoubleType', [])
    data.setdefault('BetOption', [])
    return resp(data)


def _waybet_list_value(value):
    if isinstance(value, list):
        return [x for x in value if str(x) != '']
    if value in (None, ''):
        return []
    return [x.strip() for x in str(value).split(',') if x.strip()]


def _waybet_validate_payload(kind, payload):
    """按真实前端 beforeSend 的最小必填契约校验方式投保单。

    真实服务端写响应尚未抓到；这些错误用于本地结构推断，不能当成真实站原文。
    """
    money_vals = _waybet_list_value(payload.get('MoneyBetList'))
    money_nums = []
    for x in money_vals:
        try:
            money_nums.append(float(x))
        except Exception:
            money_nums.append(0)
    if not money_vals or len(money_vals) > 20 or any(x <= 0 for x in money_nums):
        return '投注金额参数错误'
    try:
        money_mode = int(payload.get('MoneyMode') or 0)
    except Exception:
        money_mode = 0
    if money_mode in (1, 2) and any(money_nums[i] >= money_nums[i + 1] for i in range(len(money_nums) - 1)):
        return '翻倍金额必须递增且金额不能重复!!'
    for key in ('MaxWinMoney', 'MaxLoseMoney'):
        try:
            if float(payload.get(key) or 0) > 5000000:
                return '当日止盈金额与当日止损金额皆不得大于5,000,000!'
        except Exception:
            return '止盈止损金额参数错误'

    details = payload.get('Details')
    if kind == 'position':
        if not isinstance(details, list) or not details:
            return '请选择玩法!'
        for item in details:
            if not isinstance(item, dict) or not item.get('Position') or not _waybet_list_value(item.get('BetOption')):
                return '请选择玩法!'
    elif kind == 'double':
        if not isinstance(details, list) or not details:
            return '最少须选取一项玩法'
        kept = []
        for item in details:
            if not isinstance(item, dict):
                return '最少须选取一项玩法'
            if not _waybet_list_value(item.get('BetOption')):
                continue
            if item.get('IsPositiveBet') in (None, ''):
                return '请选择正/反跟'
            kept.append(item)
        if not kept:
            return '最少须选取一项玩法'
        payload['Details'] = kept
        return None
    elif kind == 'dragon':
        if not _waybet_list_value(payload.get('DoubleType')):
            return '未选择任何两面类型!'
        try:
            if float(payload.get('MinLength') or 0) <= 0:
                return '长龙期数参数错误'
        except Exception:
            return '长龙期数参数错误'
    elif kind == 'draw':
        if not payload.get('Position') or not payload.get('DrawResult') or not _waybet_list_value(payload.get('BetOption')):
            return '未添加任何规则!'
    elif kind == 'track':
        if not payload.get('CarNo') or not _waybet_list_value(payload.get('BetOption')):
            return '未添加任何规则!'
    return None


def api_waybet_save(kind, body, game_id, create=True):
    payload = _json_arg(_first(body, 'data', _first(body, 'Data', '')), {})
    if not isinstance(payload, dict) or not payload:
        return {'Status': 2, 'Data': '参数错误'}
    way_id = {'position': 1, 'double': 2, 'dragon': 3, 'draw': 4, 'track': 5}[kind]
    invalid = _waybet_validate_payload(kind, payload)
    if invalid:
        return {'Status': 2, 'Data': invalid}
    payload['WayBetId'] = way_id
    gid = int(game_id or GAME_ID)
    rows = _waybet_rows(gid)
    if create:
        all_ids = [int(x.get('SettingId') or 0) for x in _waybet_rows(None)]
        sid = max(all_ids or [0]) + 1
        row = _waybet_normalize(payload, gid, sid)
        rows.append(row)
    else:
        sid = int(payload.get('SettingId') or 0)
        old = None
        for item in rows:
            if int(item.get('SettingId') or 0) == sid:
                old = item
                break
        if not old:
            return {'Status': 2, 'Data': '方案不存在'}
        enabled = int(old.get('IsEnabled') or 0)
        merged = dict(old)
        merged.update(payload)
        merged['IsEnabled'] = enabled
        row = _waybet_normalize(merged, gid, sid)
        rows[rows.index(old)] = row
    _waybet_save_rows(gid, rows)
    return {'Status': 1, 'Data': None}


def api_waybet_delete(body, game_id):
    ids = _json_arg(_first(body, 'SettingIds', ''), [])
    ids = set(int(x) for x in ids if str(x).isdigit())
    if not ids:
        return {'Status': 2, 'Data': '参数错误'}
    matched = 0
    for gid in list((_waybet_store()[1] or {}).keys()):
        rows = _waybet_rows(int(gid))
        matched += sum(1 for x in rows if int(x.get('SettingId') or 0) in ids)
        rows = [x for x in rows if int(x.get('SettingId') or 0) not in ids]
        _waybet_save_rows(int(gid), rows)
    if not matched:
        return {'Status': 2, 'Data': '方案不存在'}
    return {'Status': 1, 'Data': None}


def api_waybet_switch(body, game_id, all_games=False):
    try:
        status = int(_first(body, 'Status', '0'))
    except Exception:
        return {'Status': 2, 'Data': '参数错误'}
    if status not in (0, 1):
        return {'Status': 2, 'Data': '参数错误'}
    # 闸门：Go 管辖账户禁止启用方式投（引擎只在 sim 出单，启用即三端不一致）；
    # 停止永不拦截。read-source 未启用时返回 None，旧行为不变。
    if status == 1 and _go_read_source(_current_member_account(), game_id or 0) == 'go':
        return {'Status': 2, 'Data': '当前账户方式投暂不可用（账务迁移中）'}
    if all_games:
        data = _json_arg(_first(body, 'Data', ''), {})
        wanted = set()
        if isinstance(data, dict):
            for vals in data.values():
                if isinstance(vals, list):
                    wanted.update(int(x) for x in vals if str(x).isdigit())
    else:
        vals = _json_arg(_first(body, 'SettingIds', ''), [])
        wanted = set(int(x) for x in vals if str(x).isdigit())
    if not wanted:
        return {'Status': 2, 'Data': '参数错误'}
    matched = 0
    for gid in list((_waybet_store()[1] or {}).keys()):
        rows = _waybet_rows(int(gid))
        changed = False
        for row in rows:
            if int(row.get('SettingId') or 0) in wanted:
                row['IsEnabled'] = status  # 前端 JS 已把“启动”换算成 Status=1，“停止”换算成 Status=0
                matched += 1
                changed = True
        if changed:
            _waybet_save_rows(int(gid), rows)
    if not matched:
        return {'Status': 2, 'Data': '方案不存在'}
    return {'Status': 1, 'Data': None}


# ---------- 代理端跟投 ----------
def _followbet_rows():
    st = _state()
    rows = st.get('agent_followbets')
    return json.loads(json.dumps(rows if isinstance(rows, list) else [], ensure_ascii=False))


def _followbet_save_rows(rows):
    st = _state()
    st['agent_followbets'] = rows
    _save_json(STATE_FILE, st)


def _followbet_log_rows():
    st = _state()
    rows = st.get('agent_followbet_logs')
    return json.loads(json.dumps(rows if isinstance(rows, list) else [], ensure_ascii=False))


def _followbet_log_entry(row, before, after, desc, log_type='状态变化', game_id=0, extra=None):
    item = {
        'FollowBetSettingId': int(row.get('FollowBetSettingId') or 0),
        'FollowBetName': row.get('FollowBetName') or '',
        'LogType': log_type,
        'BeforeStatus': before,
        'AfterStatus': after,
        'Description': desc,
        'CreatedTime': time.strftime('%Y-%m-%d %H:%M:%S'),
        'GameId': int(game_id or 0),
    }
    if extra:
        item.update(extra)
    return item


def _followbet_add_log(row, before, after, desc, log_type='状态变化', game_id=0, extra=None):
    st = _state()
    rows = st.get('agent_followbet_logs')
    if not isinstance(rows, list):
        rows = []
    rows.insert(0, _followbet_log_entry(row, before, after, desc, log_type, game_id, extra))
    st['agent_followbet_logs'] = rows[:500]
    _save_json(STATE_FILE, st)


def _followbet_builtin_member():
    # 真实 GetFollowBetDetail 证据里的原始会员账号；会员端本地下注也一直使用该账号。
    return {
        'MemberId': 4327489, 'ParentId': 4327465, 'ParentLevel': 2, 'MoneyType': 1,
        'Account': 'huiyuan111', 'CustomAccount': '', 'IsCustomAccount': False,
        'Nickname': 'A', 'AccountMemo': '', 'MemberLevel': 11,
        'Amount': 100000, 'Balance': 100000, 'TotalHoldRate': 0,
        'IsDisabled': False, 'IsPaused': False, 'IsLocked': False, 'IsOnline': False,
        'IsBindingIp': False, 'IsBindingOtp': False, 'IsSafeCode': True,
        'IsCanDelete': False, 'IsCanSaveDraw': False,
        'ReturnWaterDone': True, 'OtpDone': True, 'CustomDone': True, 'AgreementDone': True,
        'CreatedTime': '2026-12-07 04:00:00', 'UpdatedTime': '2026-12-07 04:00:00',
    }


def _followbet_targets():
    """真实账号池结构：直属/下层级账号与会员，字段以 2026-12-09 真实成功响应为准。"""
    rows = []
    try:
        source_rows = _agent_account_rows()
    except Exception:
        source_rows = []
    if not any(str(x.get('Account') or '') == 'huiyuan111' for x in source_rows):
        source_rows = list(source_rows) + [_followbet_builtin_member()]
    for x in source_rows:
        try:
            level = int(x.get('MemberLevel') or 0)
        except Exception:
            continue
        if level < 3:
            continue
        account = str(x.get('Account') or '')
        nickname = x.get('Nickname') or ''
        if account == 'huiyuan111':
            # 2026-12-09 真实 Targets：huiyuan111 的 Nickname 是 A；不要使用本地演示昵称。
            nickname = 'A'
        rows.append({
            'MemberId': int(x.get('MemberId') or 0),
            'Nickname': nickname,
            'Account': account,
            'MemberLevel': level,
            'IsPaused': bool(x.get('IsPaused')),
            'IsDisabled': bool(x.get('IsDisabled')),
        })
    rows.sort(key=lambda x: (int(x.get('MemberLevel') or 0), int(x.get('MemberId') or 0)))
    return rows


def _followbet_target_map():
    out = {}
    for row in _followbet_targets():
        out[str(row.get('Account') or '')] = int(row.get('MemberId') or 0)
    return out


def _followbet_match_target_ids(account):
    """源注单账号命中的 target MemberId 集合。

    推断规则（无真实证据）：target 为 level11 会员时只监听该会员本人的注单；
    target 为 level3-10 代理时监听其下级账号（沿 ParentId 链）的注单。
    账号直接命中始终生效。
    """
    out = set()
    account = str(account or '')
    direct = _followbet_target_map().get(account)
    if direct:
        out.add(int(direct))
    try:
        rows = _agent_account_rows()
    except Exception:
        rows = []
    by_id = {}
    src = None
    for x in rows:
        try:
            by_id[int(x.get('MemberId') or 0)] = x
        except Exception:
            pass
        if account and account in (str(x.get('Account') or ''), str(x.get('CustomAccount') or '')):
            src = x
    if src is not None:
        try:
            out.add(int(src.get('MemberId') or 0))
        except Exception:
            pass
        seen = set()
        try:
            pid = int(src.get('ParentId') or 0)
        except Exception:
            pid = 0
        while pid and pid not in seen and pid in by_id:
            seen.add(pid)
            out.add(pid)
            try:
                pid = int(by_id[pid].get('ParentId') or 0)
            except Exception:
                pid = 0
    out.discard(0)
    return out


def _followbet_auth_state(st):
    rec = st.setdefault('agent_followbet_auth', {})
    if not isinstance(rec, dict):
        rec = {}
        st['agent_followbet_auth'] = rec
    rec.setdefault('failures', 0)
    return rec


def _followbet_auth_disabled(st):
    """真实 UI 明示：输入错误10次跟投功能禁用一天，隔日自动解除。"""
    rec = _followbet_auth_state(st)
    day = str(rec.get('disabled_date') or '')
    if not day:
        return False
    today = time.strftime('%Y-%m-%d')
    if day < today:
        rec['disabled_date'] = ''
        rec['failures'] = 0
        return False
    return True


def _followbet_verify_credential(st, account, password):
    """投注会员凭证验证（本地推断，无真实 schema 证据）。

    state['followbet_member_credentials'] 显式登记的账号按登记密码验证；
    代理账户体系中带 PasswordHash 的账号按本地哈希验证；其余账号本地无从验证，
    按格式正确即接受（推断）。
    """
    account = str(account or '')
    creds = st.get('followbet_member_credentials') or {}
    if account in creds:
        return str(creds.get(account)) == str(password)
    try:
        row = _agent_account_by_login(account)
    except Exception:
        row = None
    if row and row.get('PasswordHash'):
        return str(row.get('PasswordHash')) == _hash_local_password(password)
    return True


def _followbet_record_auth_failure(st):
    rec = _followbet_auth_state(st)
    rec['failures'] = int(rec.get('failures') or 0) + 1
    if rec['failures'] >= 10:
        rec['disabled_date'] = time.strftime('%Y-%m-%d')
    return int(rec['failures'])


def _followbet_secret_parts(info):
    plain = decrypt_info(info)
    arr = plain.split(',')
    if len(arr) != 3:
        raise ValueError('bad parts')
    return [unquote(x) for x in arr]


def _followbet_member_nickname(account):
    account = str(account or '')
    for row in _followbet_targets():
        if str(row.get('Account') or '') == account:
            return row.get('Nickname') or account
    return account


def _followbet_payload(body, existing_members=None):
    raw = _case_value(body or {}, 'Data', 'data')
    if isinstance(raw, list):
        raw = raw[0] if raw else ''
    try:
        data = json.loads(raw) if isinstance(raw, str) else raw
    except Exception:
        data = None
    if not isinstance(data, dict):
        return None, '参数错误'
    try:
        fid = int(data.get('FollowBetSettingId') or 0)
    except Exception:
        return None, '参数错误'
    name = str(data.get('FollowBetName') or '').strip()
    if not name:
        return None, '请输入组名'
    targets = data.get('FollowBetTargetIds')
    if isinstance(targets, str):
        targets = [x for x in targets.split(',') if x.strip()]
    if not isinstance(targets, list) or not targets:
        return None, '请选择帐号'
    games = data.get('GameIds')
    if isinstance(games, str):
        games = [x for x in games.split(',') if x.strip()]
    try:
        games = sorted({int(x) for x in (games or [])})
    except Exception:
        return None, '请选择游戏'
    if not games or any(x not in GAME_CONFIGS for x in games):
        return None, '请选择游戏'
    try:
        rate = float(data.get('FollowBetRate') or 0)
    except Exception:
        return None, '必须输入跟投比例'
    if rate <= 0 or rate > 999999:
        return None, '必须输入跟投比例'
    try:
        orientation = int(data.get('FollowBetOrientation') or 1)
    except Exception:
        orientation = 0
    if orientation not in (1, 2):
        return None, '参数错误'
    members = data.get('FollowBetMembers')
    if not isinstance(members, list) or not members:
        return None, '请添加投注会员'
    if len(members) > 5:
        return None, '投注会员最多五个'
    total = 0.0
    clean_members = []
    existing_members = existing_members if isinstance(existing_members, list) else []
    valid_ids = {str(x['MemberId']) for x in _followbet_targets()}
    if any(str(x) not in valid_ids for x in targets):
        return None, '跟投帐号不存在'
    for idx, item in enumerate(members, 1):
        if not isinstance(item, dict):
            return None, '投注会员参数错误'
        try:
            dispatch = float(item.get('DispatchRate') or 0)
        except Exception:
            return None, '投注会员 %d 分配比例不得为空' % idx
        if dispatch <= 0 or dispatch > 100:
            return None, '投注会员 %d 分配比例错误' % idx
        info = str(item.get('Info') or '')
        if not info.strip():
            return None, '投注会员 %d 密码不得为空' % idx
        try:
            account, password, safe_code = _followbet_secret_parts(info)
        except Exception:
            return None, '投注会员 %d 帐号密码验证失败' % idx
        old = existing_members[idx - 1] if idx - 1 < len(existing_members) else None
        # 编辑回填只含掩码，密码留空代表“不修改请留空”；按序号沿用原加密凭据。
        if not password and old and old.get('Info'):
            info = str(old.get('Info') or '')
            try:
                account, password, safe_code = _followbet_secret_parts(info)
            except Exception:
                account = str(item.get('SystemName') or '')
        elif not account or not password or not safe_code:
            return None, '投注会员 %d 密码不得为空' % idx
        else:
            # 真实 UI 明示：保存时确认帐号密码，错误累计10次禁用跟投一天。
            # 本地验证规则为推断（见 _followbet_verify_credential）；沿用旧凭证不重新验证。
            st_cred = _state()
            if not _followbet_verify_credential(st_cred, account, password):
                _followbet_record_auth_failure(st_cred)
                _save_json(STATE_FILE, st_cred)
                return None, '投注会员 %d 帐号密码验证失败' % idx
        total += dispatch
        clean_members.append({
            'SystemName': str(item.get('SystemName') or _followbet_member_nickname(account)),
            'SafeCode': '******',
            'Account': '******',
            'DispatchRate': int(dispatch) if dispatch.is_integer() else dispatch,
            'Info': info,
        })
    if abs(total - 100.0) > 0.0001:
        return None, '投注会员分配比例总和不等于100'
    return {
        'FollowBetSettingId': fid,
        'FollowBetName': name[:16],
        'FollowBetTargetIds': [int(x) for x in targets],
        'FollowBetRate': int(rate) if rate.is_integer() else rate,
        'GameIds': games,
        'FollowBetOrientation': orientation,
        'FollowBetMembers': clean_members,
        'UpdatedTime': time.strftime('%Y-%m-%d %H:%M:%S'),
    }, None


def _followbet_member_accounts(st):
    rows = st.setdefault('agent_followbet_member_accounts', {})
    if not isinstance(rows, dict):
        rows = {}
        st['agent_followbet_member_accounts'] = rows
    return rows


def _followbet_member_account(st, account):
    account = str(account or '')
    rows = _followbet_member_accounts(st)
    if account not in rows:
        rows[account] = {'Account': account, 'Credit': 100000.0, 'Balance': 100000.0, 'Profit': 0.0}
    row = rows[account]
    row.setdefault('Credit', 100000.0)
    row.setdefault('Balance', 100000.0)
    row.setdefault('Profit', 0.0)
    # OneBetMax 默认 50000 为本地推断（会员常见单注限红默认量级）；可用 state 覆盖以测试拆单。
    row.setdefault('OneBetMax', 50000.0)
    row.setdefault('FollowBetDisabled', False)
    return row


def _followbet_member_account_name(member):
    try:
        account, _password, _safe = _followbet_secret_parts(member.get('Info'))
        return account
    except Exception:
        return str(member.get('SystemName') or '')


def _followbet_sync_member_accounts(row):
    st = _state()
    for member in row.get('FollowBetMembers') or []:
        account = _followbet_member_account_name(member)
        if account:
            _followbet_member_account(st, account)
    _save_json(STATE_FILE, st)


def _followbet_target_money(row, st):
    target_ids = {int(x) for x in (row.get('FollowBetTargetIds') or [])}
    credit = balance = 0.0
    for target in _followbet_targets():
        if int(target.get('MemberId') or 0) not in target_ids:
            continue
        account = str(target.get('Account') or '')
        if account == 'huiyuan111':
            credit += float(st.get('credit', 100000.0) or 0)
            balance += float(st.get('balance', 98500.0) or 0)
            continue
        acc = _agent_account_find(target.get('MemberId')) or {}
        credit += float(acc.get('Amount') or 0)
        balance += float(acc.get('Balance') or 0)
    return credit, balance


def _followbet_member_money(row, st):
    credit = balance = profit = 0.0
    for member in row.get('FollowBetMembers') or []:
        account = _followbet_member_account_name(member)
        if not account:
            continue
        if account == 'huiyuan111':
            credit += float(st.get('credit', 100000.0) or 0)
            balance += float(st.get('balance', 98500.0) or 0)
            continue
        acc = _followbet_member_account(st, account)
        credit += float(acc.get('Credit') or 0)
        balance += float(acc.get('Balance') or 0)
        profit += float(acc.get('Profit') or 0)
    return credit, balance, profit


def _followbet_list_row(row):
    st = _state()
    target_credit, target_balance = _followbet_target_money(row, st)
    member_credit, member_balance, member_profit = _followbet_member_money(row, st)
    out = dict(row)
    out.update({
        'TargetCredit': round(target_credit, 2), 'TargetBalance': round(target_balance, 2),
        'TargetCreditMarkSixTw': 0, 'TargetBalanceMarkSixTw': 0,
        'MemberCredit': round(member_credit, 2), 'MemberBalance': round(member_balance, 2),
        'MemberCreditMarkSixTw': 0, 'MemberBalanceMarkSixTw': 0,
        'MemberProfit': round(member_profit, 2), 'SwitchingTime': 0,
    })
    out.pop('FollowBetMembers', None)
    return out


def api_followbet_list():
    return resp({'Details': [_followbet_list_row(x) for x in _followbet_rows()]})


def api_followbet_detail(query):
    try:
        fid = int(_query_value(query, 'followBetSettingId', '') or _query_value(query, 'FollowBetSettingId', '') or 0)
    except Exception:
        fid = 0
    if fid == 0:
        # 2026-12-09 真实成功响应：新增上下文使用 null/0，不是空串/空数组。
        data = {
            'FollowBetSettingId': 0, 'FollowBetName': None, 'FollowBetRate': 0,
            'GameIds': None, 'FollowBetStatus': 0, 'FollowBetOrientation': 0,
            'FollowBetTargetIds': None, 'Targets': _followbet_targets(),
            'FollowBetMembers': None,
        }
        return resp(data)
    row = next((x for x in _followbet_rows() if int(x.get('FollowBetSettingId') or 0) == fid), None)
    if not row:
        return {'Status': 2, 'Data': '跟投设置不存在'}
    data = dict(row)
    data['Targets'] = _followbet_targets()
    target_by_id = {int(x.get('MemberId') or 0): x for x in data['Targets']}
    # 编辑上下文前端契约字段；真实 id=0 新增响应不带这两项，非空编辑按模板需要推断补齐。
    names = []
    for tid in data.get('FollowBetTargetIds') or []:
        target = target_by_id.get(int(tid))
        if target:
            names.append(str(target.get('Account') or ''))
    data['TargetMemberNames'] = names
    data['LotterySelected'] = {str(int(x)): True for x in (data.get('GameIds') or [])}
    return resp(data)


def api_followbet_save(body, create=True):
    # 真实 UI 明示：错误10次禁用跟投功能一天，隔日自动解除；禁用期拒绝新增/修改（推断文案）。
    st_auth = _state()
    if _followbet_auth_disabled(st_auth):
        return {'Status': 2, 'Data': '跟投功能已禁用，隔日自动解除'}
    rows = _followbet_rows()
    fid_probe = 0
    try:
        raw = _case_value(body or {}, 'Data', 'data')
        if isinstance(raw, list):
            raw = raw[0] if raw else ''
        probe = json.loads(raw) if isinstance(raw, str) else raw
        fid_probe = int((probe or {}).get('FollowBetSettingId') or 0) if isinstance(probe, dict) else 0
    except Exception:
        fid_probe = 0
    old = next((x for x in rows if int(x.get('FollowBetSettingId') or 0) == fid_probe), None) if fid_probe else None
    row, err = _followbet_payload(body, existing_members=(old or {}).get('FollowBetMembers'))
    if err:
        return {'Status': 2, 'Data': err}
    fid = int(row['FollowBetSettingId'] or 0)
    if create:
        if fid:
            return {'Status': 2, 'Data': '参数错误'}
        if len(rows) >= 5:
            return {'Status': 2, 'Data': '跟投配置最多增加五条'}
        row['FollowBetSettingId'] = max([int(x.get('FollowBetSettingId') or 0) for x in rows] or [0]) + 1
        row['FollowBetStatus'] = 0
        row['CreatedTime'] = row['UpdatedTime']
        rows.append(row)
        _followbet_save_rows(rows)
        _followbet_sync_member_accounts(row)
        _followbet_add_log(row, '-', '未启动', '新增跟投设置', '设置')
    else:
        idx = next((i for i, x in enumerate(rows) if int(x.get('FollowBetSettingId') or 0) == fid), -1)
        if idx < 0:
            return {'Status': 2, 'Data': '跟投设置不存在'}
        row['FollowBetStatus'] = rows[idx].get('FollowBetStatus', 0)
        row['CreatedTime'] = rows[idx].get('CreatedTime') or row['UpdatedTime']
        rows[idx] = row
        _followbet_save_rows(rows)
        _followbet_sync_member_accounts(row)
        _followbet_add_log(row, row['FollowBetStatus'], row['FollowBetStatus'], '修改跟投设置', '设置')
    # 保存成功清零凭证错误计数（推断：验证通过即重置）。
    st_done = _state()
    rec_done = _followbet_auth_state(st_done)
    if rec_done.get('failures'):
        rec_done['failures'] = 0
        _save_json(STATE_FILE, st_done)
    return {'Status': 1, 'Data': ''}


def api_followbet_delete(body):
    try:
        fid = int(_case_value(body or {}, 'followBetSettingId', 'FollowBetSettingId') or 0)
    except Exception:
        fid = 0
    if not fid:
        return {'Status': 2, 'Data': '参数错误'}
    rows = _followbet_rows()
    row = next((x for x in rows if int(x.get('FollowBetSettingId') or 0) == fid), None)
    if not row:
        return {'Status': 2, 'Data': '跟投设置不存在'}
    _followbet_save_rows([x for x in rows if int(x.get('FollowBetSettingId') or 0) != fid])
    _followbet_add_log(row, row.get('FollowBetStatus', 0), '已删除', '删除跟投设置', '设置')
    return {'Status': 1, 'Data': '操作成功'}


def api_followbet_change_status(body):
    try:
        fid = int(_case_value(body or {}, 'followBetSettingId', 'FollowBetSettingId') or 0)
        status = int(_case_value(body or {}, 'followBetStatus', 'FollowBetStatus'))
    except Exception:
        return {'Status': 2, 'Data': '参数错误'}
    if status not in (0, 1):
        return {'Status': 2, 'Data': '参数错误'}
    rows = _followbet_rows()
    row = next((x for x in rows if int(x.get('FollowBetSettingId') or 0) == fid), None)
    if not row:
        return {'Status': 2, 'Data': '跟投设置不存在'}
    before = int(row.get('FollowBetStatus') or 0)
    row['FollowBetStatus'] = status
    row['UpdatedTime'] = time.strftime('%Y-%m-%d %H:%M:%S')
    _followbet_save_rows(rows)
    _followbet_add_log(row, before, status, '启用跟投' if status else '停止跟投')
    return {'Status': 1, 'Data': '操作成功'}


def api_followbet_log(query):
    # 列表「日志」链接用 followBetSettingId。缺省值不能用 '0'：
    # '0' 为真，会挡住后面的驼峰键，组筛选被当成未传。
    raw_fid = ''
    for key, value in (query or {}).items():
        if str(key).lower() != 'followbetsettingid':
            continue
        raw_fid = value[0] if isinstance(value, list) and value else value
        break
    try:
        fid = int(raw_fid or 0)
    except Exception:
        fid = 0
    rows = _followbet_log_rows()
    if fid:
        rows = [x for x in rows if int(x.get('FollowBetSettingId') or 0) == fid]
    log_date = str(_query_value(query, 'LogDate', '') or '').strip()
    if log_date:
        rows = [x for x in rows if str(x.get('CreatedTime') or '').startswith(log_date)]
    try:
        q_game = int(_query_value(query, 'GameId', '0') or 0)
    except Exception:
        q_game = 0
    if q_game:
        rows = [x for x in rows if int(x.get('GameId') or 0) == q_game]
    else:
        rows = [x for x in rows if int(x.get('GameId') or 0) == 0]
    try:
        page_size = max(1, int(_query_value(query, 'pagesize', '30') or 30))
    except Exception:
        page_size = 30
    try:
        page_index = max(1, int(_query_value(query, 'pageindex', '1') or 1))
    except Exception:
        page_index = 1
    start = (page_index - 1) * page_size
    data = rows[start:start + page_size]
    return resp({
        'FollowBetSettingId': fid,
        'LogDate': log_date or time.strftime('%Y-%m-%d'),
        'DataList': data,
        'PageIndex': page_index,
        'PageSize': page_size,
        'RecordCount': len(rows),
        'PageCount': max(1, (len(rows) + page_size - 1) // page_size),
    })


def followbet_reverse_betno(bet_no, game_id=None):
    """两面玩法反向 BetNo；非两面/无对立项返回 None。

    本地推断规则：MarketTypeId 个位 2/3/4/6/7 是大小、单双、龙虎、尾大小、合单双
    等两面类市场；这些市场内 01/02 互为反向。指定号码、顺子、方向、点数等不反跟。
    """
    try:
        bn = int(bet_no)
    except Exception:
        return None
    row = next((x for x in game_odds_rows(game_id or GAME_ID) if int(x.get('BetNo') or 0) == bn), None)
    if not row:
        return None
    try:
        mt = int(row.get('MarketTypeId') or 0)
    except Exception:
        return None
    if mt % 10 not in (2, 3, 4, 6, 7):
        return None
    tail = bn % 100
    if tail == 1:
        return bn + 1
    if tail == 2:
        return bn - 1
    return None


def followbet_copies_for_source(source, st, odds_map, max_id):
    """按启用中的跟投配置为源注单生成跟投注单。

    金额口径（本地推断）：源单 BetMoney × 跟投比例% × 投注会员分配比例%，
    连码/子注按同一单注金额复制。跟投注单带 SourceBetId/FollowBetSettingId，
    不会再次作为源单触发，避免递归。
    """
    if not source or source.get('IsFollowBet'):
        return [], max_id
    account = str(source.get('Account') or '')
    matched_target_ids = _followbet_match_target_ids(account)
    if not matched_target_ids:
        return [], max_id
    try:
        gid = int(source.get('GameId') or GAME_ID)
    except Exception:
        gid = GAME_ID
    rows = st.get('agent_followbets')
    if not isinstance(rows, list):
        return [], max_id
    out = []
    logs = st.get('agent_followbet_logs')
    if not isinstance(logs, list):
        logs = []
    now = time.strftime('%Y-%m-%d %H:%M:%S')
    for setting in rows:
        try:
            fid = int(setting.get('FollowBetSettingId') or 0)
        except Exception:
            continue
        if int(setting.get('FollowBetStatus') or 0) != 1:
            continue
        setting_targets = {int(x) for x in (setting.get('FollowBetTargetIds') or [])}
        if not (matched_target_ids & setting_targets):
            continue
        if gid not in [int(x) for x in (setting.get('GameIds') or [])]:
            continue
        orientation = int(setting.get('FollowBetOrientation') or 1)
        bet_no = source.get('BetNo')
        if orientation == 2:
            bet_no = followbet_reverse_betno(bet_no, gid)
            if not bet_no:
                continue
        try:
            bet_no_int = int(bet_no)
        except Exception:
            continue
        odds_row = odds_map.get(str(bet_no_int)) or {}
        try:
            odds = float(odds_row.get('Odds') or source.get('Odds') or 0)
        except Exception:
            odds = float(source.get('Odds') or 0)
        if odds <= 0:
            continue
        for member in setting.get('FollowBetMembers') or []:
            member_account = _followbet_member_account_name(member)
            if not member_account:
                continue
            # 闸门：Go 管辖目标不在 sim 生成复制单（复制单 Go 无感即分叉）。
            if _go_read_source(member_account, gid) == 'go':
                continue
            acc = _followbet_member_account(st, member_account)
            # 该投注会员已被系统判定异常停止跟投（拆单超限）后不再生成 copy。
            if acc.get('FollowBetDisabled'):
                continue
            try:
                raw_money = float(source.get('BetMoney') or 0) * float(setting.get('FollowBetRate') or 0) / 100.0 * float(member.get('DispatchRate') or 0) / 100.0
            except Exception:
                raw_money = 0.0
            # 金额舍入 half-up 两位（推断，博彩惯例）；无真实舍入证据。
            money = int(raw_money * 100 + 0.5) / 100.0 if raw_money > 0 else 0.0
            if money <= 0:
                continue
            try:
                units = max(1, int(source.get('BetUnitCount') or 1))
            except Exception:
                units = 1
            # 拆单（真实 UI 明示）：copy 单注金额超过投注会员单注限红时按限红拆多笔；
            # 超过 100 笔系统判断异常，停止这个投注会员的跟投功能。
            try:
                one_bet_max = float(acc.get('OneBetMax') or 50000.0)
            except Exception:
                one_bet_max = 50000.0
            if one_bet_max <= 0:
                one_bet_max = 50000.0
            money_cents = int(round(money * 100))
            max_cents = max(1, int(round(one_bet_max * 100)))
            split_count = (money_cents + max_cents - 1) // max_cents
            if split_count > 100:
                acc['FollowBetDisabled'] = True
                logs.insert(0, _followbet_log_entry(setting, '跟投中', '跟投停止', '源注单 %s 需拆单 %d 笔超过100笔，系统判断异常，停止该投注会员跟投' % (source.get('BetId'), split_count), '跟投注单', gid, {'SourceBetId': source.get('BetId')}))
                continue
            amounts = []
            remaining = money_cents
            for _split_i in range(split_count):
                per = min(max_cents, remaining)
                amounts.append(per / 100.0)
                remaining -= per
            effective = round(money * units, 2)
            insufficient = False
            if member_account == 'huiyuan111':
                if float(st.get('balance', 0) or 0) + 0.000001 < effective:
                    insufficient = True
                else:
                    st['balance'] = round(float(st.get('balance', 0) or 0) - effective, 2)
            else:
                if float(acc.get('Balance') or 0) + 0.000001 < effective:
                    insufficient = True
                else:
                    acc['Balance'] = round(float(acc.get('Balance') or 0) - effective, 2)
            if insufficient:
                logs.insert(0, _followbet_log_entry(setting, '跟投中', '余额不足', '源注单 %s 跟投失败：投注会员余额不足' % source.get('BetId'), '跟投注单', gid, {'SourceBetId': source.get('BetId')}))
                continue
            if orientation == 2:
                name = _betno_display_name(bet_no_int, gid)
            else:
                name = source.get('BetNoFullName') or source.get('BetNoName') or _betno_display_name(bet_no_int, gid)
            bet_ids = []
            for per_money in amounts:
                max_id += 1
                copy_row = dict(source)
                copy_row.update({
                    'BetId': max_id,
                    'BetNo': bet_no_int,
                    'BetNoFullName': name,
                    'BetNoName': name,
                    'Odds': odds,
                    'BetMoney': per_money,
                    'TotalBetMoney': round(per_money * units, 2),
                    'BetTime': now,
                    'Account': member_account,
                    'IsFollowBet': True,
                    'FollowBetSettingId': fid,
                    'FollowBetOrientation': orientation,
                    'FollowBetSourceAccount': account,
                    'SourceBetId': source.get('BetId'),
                    'FollowBetSplitCount': split_count,
                    'SettleStatus': 0,
                    'ResultStatus': '未结算',
                    'ResultMoney': 0,
                })
                out.append(copy_row)
                bet_ids.append(str(max_id))
            logs.insert(0, _followbet_log_entry(setting, '跟投中', '已下注', '源注单 %s 生成跟投注单 %s' % (source.get('BetId'), ','.join(bet_ids)), '跟投注单', gid, {'SourceBetId': source.get('BetId'), 'BetId': bet_ids[0]}))
    st['agent_followbet_logs'] = logs[:500]
    return out, max_id


# ---------- 代理操作员 / 操作员组 / 游戏排序写操作 ----------
_OPERATOR_GROUP_SEED_VERSION = 'c4-real-groups-20261209'
_OPERATOR_SEED_VERSION = 'c4-real-operators-20261209'
_OPERATOR_END = ContextVar('operator_end', default='agent')
_OPERATOR_PRIVILEGE_FILE = os.path.join(BASE, '..', 'daxin-agent', 'mock', 'data', 'Operator', 'GetPrivilegeList.json')
_OPERATOR_LIST_KEYS = ('MemberId', 'Account', 'IsCustomAccount', 'OperatorName', 'HideDigits', 'Telephone', 'IsDisabled', 'IsLocked', 'IsOnline', 'IsBindingIp', 'IsBindingOtp', 'GroupName', 'UpdatedTime', 'LastLoginTime', 'IsCanDelete', 'ViewCompany')
_OPERATOR_DEFAULT_PRIVILEGES = {
    'AccountView': True, 'AccountUpdate': True, 'AccountLog': True,
    'MonitoringView': True, 'MonitoringUpdate': True, 'MonitoringQuickOdds': True, 'MonitoringSell': True,
    'ProfitView': True, 'DrawNumView': True, 'DrawNumUpdate': True,
    'SystemSettingView': True, 'SystemSettingUpdate': True,
    'OperatorView': True, 'OperatorUpdate': True, 'OperatorLog': True,
    'OperatorGroupView': True, 'OperatorGroupUpdate': True,
    'FollowBetView': True, 'FollowBetUpdate': True,
    'ReportAward': True, 'ReportAwardDetail': True,
}


def _json_data_payload(body):
    raw = _case_value(body or {}, 'data', 'Data')
    if isinstance(raw, list): raw = raw[0] if raw else ''
    try: return json.loads(raw), None
    except Exception: return None, '参数错误'


def _operator_privilege_catalog():
    data = _load_json(_OPERATOR_PRIVILEGE_FILE, {}).get('Data', {}).get('Privileges', [])
    out = []
    for row in data:
        try:
            out.append({
                'PrivilegeId': int(row.get('PrivilegeId')),
                'Name': row.get('Name') or '',
                'CategoryName': row.get('CategoryName') or '',
                'ShowOrder': int(row.get('ShowOrder') or 0),
            })
        except Exception:
            pass
    return out


def _operator_privilege_ids():
    return set(x['PrivilegeId'] for x in _operator_privilege_catalog())


def _operator_state_key(key):
    return 'company_' + key if _OPERATOR_END.get() == 'admin' else key


def _operator_seed_file(name):
    directory = 'daxin-frontend' if _OPERATOR_END.get() == 'admin' else 'daxin-agent'
    return os.path.join(BASE, '..', directory, 'mock', 'data', 'Operator', name + '.json')


def _operator_group_seed():
    fp = _operator_seed_file('GetOperatorGroupList')
    rows = [dict(x) for x in _load_json(fp, {}).get('Data', {}).get('Data', [])]
    # 2026-12-09 真实 zzk688 组 68665 在 GetPrivilegeList 中全量勾选。
    all_ids = sorted(_operator_privilege_ids())
    for row in rows:
        row.setdefault('PrivilegeId', list(all_ids) if _OPERATOR_END.get() == 'agent'
                       and int(row.get('GroupId') or 0) == 68665 else [])
    return rows


def _operator_group_rows():
    st = _state()
    if _OPERATOR_END.get() == 'admin':
        key = _operator_state_key('operator_groups')
        if key not in st:
            st[key] = _operator_group_seed()
            _save_json(STATE_FILE, st)
        return st[key]
    if st.get('operator_group_seed_version') != _OPERATOR_GROUP_SEED_VERSION:
        st['operator_groups'] = _operator_group_seed()
        st['operator_group_seed_version'] = _OPERATOR_GROUP_SEED_VERSION
        _save_json(STATE_FILE, st)
    if 'operator_groups' not in st:
        st['operator_groups'] = _operator_group_seed()
        _save_json(STATE_FILE, st)
    return st['operator_groups']


def _operator_group_save_rows(rows):
    st = _state(); st[_operator_state_key('operator_groups')] = rows; _save_json(STATE_FILE, st)


def _operator_group_find(gid):
    try: gid = int(gid)
    except Exception: return None
    return next((x for x in _operator_group_rows() if int(x.get('GroupId') or 0) == gid), None)


def _operator_session_row(query=None):
    mid = _query_value(query or {}, '_local_memberid', '')
    try: mid = int(mid)
    except Exception: return None
    return next((x for x in _operator_rows() if int(x.get('MemberId') or 0) == mid), None)


def operator_privileges_for_member(member_id):
    """按操作员所属管理员组推导本地会话权限；主代理/未知会话保持真实 zzk688 全权限。"""
    try: member_id = int(member_id or 0)
    except Exception: member_id = 0
    row = next((x for x in _operator_rows() if int(x.get('MemberId') or 0) == member_id), None)
    if not row:
        return dict(_OPERATOR_DEFAULT_PRIVILEGES)
    cur = dict((k, False) for k in _OPERATOR_DEFAULT_PRIVILEGES)
    group = _operator_group_find(row.get('GroupId') or 0) or {}
    ids = set(int(x) for x in (group.get('PrivilegeId') or []))
    if 44 in ids:
        cur['AccountView'] = True; cur['AccountUpdate'] = True; cur['AccountLog'] = True
    if 45 in ids:
        cur['MonitoringView'] = True; cur['MonitoringUpdate'] = True; cur['MonitoringQuickOdds'] = True; cur['MonitoringSell'] = True
    if 46 in ids:
        cur['ProfitView'] = True
    if 48 in ids:
        cur['ReportAward'] = True; cur['ReportAwardDetail'] = True
    if 49 in ids:
        cur['DrawNumView'] = True; cur['DrawNumUpdate'] = True
    if 50 in ids:
        cur['SystemSettingView'] = True; cur['SystemSettingUpdate'] = True
    if 51 in ids:
        cur['OperatorView'] = True; cur['OperatorUpdate'] = True; cur['OperatorLog'] = True
    if 52 in ids:
        cur['OperatorGroupView'] = True; cur['OperatorGroupUpdate'] = True
    if 56 in ids:
        cur['FollowBetView'] = True; cur['FollowBetUpdate'] = True
    return cur


def _operator_privileges_current(query=None):
    st = _state()
    override = st.get(_operator_state_key('operator_current_privileges')) or {}
    if isinstance(override, dict) and override:
        cur = dict(_OPERATOR_DEFAULT_PRIVILEGES)
        for key, val in override.items():
            cur[key] = bool(val)
        return cur
    row = _operator_session_row(query)
    if row:
        return operator_privileges_for_member(row.get('MemberId'))
    return dict(_OPERATOR_DEFAULT_PRIVILEGES)


def _operator_privilege_allowed(key, query=None):
    return bool(_operator_privileges_current(query).get(key))


def _operator_group_privilege_id_set(group):
    if not isinstance(group, dict):
        return set()
    out = set()
    for x in (group.get('PrivilegeId') or []):
        try: out.add(int(x))
        except Exception: pass
    return out


def _operator_actor_catalog_ids(query=None):
    """当前 actor 可分配的权限目录。主代理/未知会话为目录全集；子管理员仅为其所属组权限子集。"""
    row = _operator_session_row(query)
    if not row:
        return _operator_privilege_ids()
    return _operator_group_privilege_id_set(_operator_group_find(row.get('GroupId') or 0) or {})


def _operator_privilege_scope_allowed(ids, query=None):
    return set(int(x) for x in (ids or [])) <= _operator_actor_catalog_ids(query)


def _operator_group_scope_allowed(group, query=None):
    return _operator_privilege_scope_allowed(_operator_group_privilege_id_set(group), query)


def _operator_target_scope_allowed(operator_row, query=None):
    # 子管理员不能修改/删除权限范围超出自身的目标；主代理不受此限。
    if not _operator_session_row(query):
        return True
    group = _operator_group_find((operator_row or {}).get('GroupId') or 0) or {}
    return _operator_group_scope_allowed(group, query)


def _operator_game_scope_allowed(games, query=None):
    row = _operator_session_row(query)
    if not row:
        return True
    allowed = set(int(x) for x in (row.get('GameIds') or []))
    return set(int(x) for x in (games or [])) <= allowed


def _operator_denied():
    return {'Status': 2, 'Data': '未授权的操作'}


def _operator_parse_privilege_ids(payload):
    ids = payload.get('PrivilegeId') or []
    if isinstance(ids, (str, int)): ids = [ids]
    try:
        ids = sorted(set(int(x) for x in ids if str(x).strip() != ''))
    except Exception:
        return None, '权限参数错误'
    valid = _operator_privilege_ids()
    if any(x not in valid for x in ids):
        return None, '权限参数错误'
    return ids, None


def api_operator_group_list(query):
    if not _operator_privilege_allowed('OperatorGroupView', query):
        return _operator_denied()
    rows = [{'GroupId': x.get('GroupId'), 'GroupName': x.get('GroupName'), 'UpdatedTime': x.get('UpdatedTime')} for x in _operator_group_rows()]
    # 与 api_operator_list 同口径：keyword 按名称包含匹配（大小写不敏感），先筛后分页。
    keyword = str(_query_value(query, 'keyword', '') or '').strip().lower()
    if keyword:
        rows = [x for x in rows if keyword in str(x.get('GroupName') or '').lower()]
    try: page_size = max(1, int(_query_value(query, 'pagesize', '30') or 30))
    except Exception: page_size = 30
    try: page_index = max(1, int(_query_value(query, 'pageindex', '1') or 1))
    except Exception: page_index = 1
    start = (page_index - 1) * page_size
    return resp({'Data': rows[start:start + page_size], 'PageIndex': page_index, 'PageSize': page_size, 'RecordCount': len(rows), 'PageCount': max(1, (len(rows) + page_size - 1) // page_size)})


def api_operator_group_data(query):
    if not _operator_privilege_allowed('OperatorGroupView', query):
        return _operator_denied()
    gid = _query_value(query, 'GroupId', _query_value(query, 'groupid', '0'))
    try: gid = int(gid)
    except Exception: gid = 0
    if not gid:
        return resp({'GroupId': 0, 'GroupName': '', 'Remark': ''})
    row = _operator_group_find(gid)
    if not row: return {'Status': 2, 'Data': '管理员组不存在'}
    return resp({'GroupId': row.get('GroupId'), 'GroupName': row.get('GroupName'), 'Remark': row.get('Remark') or ''})


def api_operator_privilege_list(body=None, query=None):
    if not _operator_privilege_allowed('OperatorGroupView', query):
        return _operator_denied()
    body = body or {}; query = query or {}
    raw = _case_value(body, 'groupid', 'GroupId')
    if raw in (None, ''): raw = _query_value(query, 'groupid', _query_value(query, 'GroupId', '0'))
    if isinstance(raw, list): raw = raw[0] if raw else ''
    try: gid = int(raw or 0)
    except Exception: gid = 0
    row = _operator_group_find(gid) if gid else None
    checked = set(int(x) for x in (row.get('PrivilegeId') or [])) if row else set()
    privileges = []
    for item in _operator_privilege_catalog():
        x = dict(item); x['IsChecked'] = x['PrivilegeId'] in checked; privileges.append(x)
    return resp({'Privileges': privileges})


def api_operator_group_save(body, create=True, query=None):
    if not _operator_privilege_allowed('OperatorGroupUpdate', query):
        return _operator_denied()
    payload, err = _json_data_payload(body)
    if err or not isinstance(payload, dict): return {'Status': 2, 'Data': '参数错误'}
    name = str(payload.get('GroupName') or '').strip()
    if not name: return {'Status': 2, 'Data': '请输入名称'}
    if len(name) > 32: return {'Status': 2, 'Data': '名称长度不能超过32'}
    ids, err = _operator_parse_privilege_ids(payload)
    if err: return {'Status': 2, 'Data': err}
    if not _operator_privilege_scope_allowed(ids, query):
        return _operator_denied()
    rows = _operator_group_rows()
    now = time.strftime('%Y-%m-%d %H:%M:%S')
    if create:
        if str(payload.get('GroupId') or '') not in ('', '0', 'None'): return {'Status': 2, 'Data': '新增不允许带管理员组ID'}
        nid = max([int(x.get('GroupId') or 0) for x in rows] + [0]) + 1
        row = {'GroupId': nid, 'GroupName': name, 'Remark': str(payload.get('Remark') or ''), 'PrivilegeId': ids, 'UpdatedTime': now}
        rows.append(row); _operator_group_save_rows(rows)
        return {'Status': 1, 'Data': '保存成功'}
    try: gid = int(payload.get('GroupId') or 0)
    except Exception: gid = 0
    row = next((x for x in rows if int(x.get('GroupId') or 0) == gid), None)
    if not row: return {'Status': 2, 'Data': '管理员组不存在'}
    if not _operator_group_scope_allowed(row, query):
        return _operator_denied()
    row['GroupName'] = name; row['Remark'] = str(payload.get('Remark') or ''); row['PrivilegeId'] = ids; row['UpdatedTime'] = now
    _operator_group_save_rows(rows)
    return {'Status': 1, 'Data': '保存成功'}


def api_operator_group_delete(body, query=None):
    if not _operator_privilege_allowed('OperatorGroupUpdate', query):
        return _operator_denied()
    raw = _case_value(body or {}, 'GroupId', 'groupid')
    if isinstance(raw, list): raw = raw[0] if raw else ''
    try: gid = int(raw)
    except Exception: return {'Status': 2, 'Data': '参数错误'}
    rows = _operator_group_rows(); row = _operator_group_find(gid)
    if not row: return {'Status': 2, 'Data': '管理员组不存在'}
    if not _operator_group_scope_allowed(row, query):
        return _operator_denied()
    if any(int(x.get('GroupId') or 0) == gid for x in _operator_rows()):
        return {'Status': 2, 'Data': '管理员组已被使用'}
    _operator_group_save_rows([x for x in rows if int(x.get('GroupId') or 0) != gid])
    return {'Status': 1, 'Data': '删除成功'}


_MEMBER_GAME_SORT_LOCK = threading.Lock()


def member_game_sort(member_id):
    return (state_snapshot().get('member_game_sort_by_member') or {}).get(str(member_id), [])


def api_set_member_game_sort(body, member_id):
    if not str(member_id).isdigit() or int(member_id) <= 0:
        return {'Status': 2, 'Data': '请先登录'}
    raw = _case_value(body or {}, 'GameSort', 'gamesort')
    if isinstance(raw, list): raw = raw[0] if raw else ''
    try: arr = json.loads(raw)
    except Exception: return {'Status': 2, 'Data': '参数错误'}
    if not isinstance(arr, list) or not arr: return {'Status': 2, 'Data': '至少选择一个游戏'}
    out=[]; seen=set()
    for item in arr:
        if not isinstance(item, dict): return {'Status': 2, 'Data': '参数错误'}
        try: gid=int(item.get('GameId') or 0); sort=int(item.get('Sort') or 0)
        except Exception: return {'Status': 2, 'Data': '参数错误'}
        if gid not in GAME_CONFIGS: return {'Status': 2, 'Data': '游戏不存在'}
        if sort < 1 or gid in seen: return {'Status': 2, 'Data': '排序参数错误'}
        display = item.get('IsDisplay', 0)
        if display not in (0, 1, '0', '1'): return {'Status': 2, 'Data': '参数错误'}
        seen.add(gid); out.append({'GameId':gid,'Sort':sort,'IsDisplay':display in (1, '1')})
    if not any(x['IsDisplay'] for x in out): return {'Status': 2, 'Data': '至少选择一个游戏'}
    with _MEMBER_GAME_SORT_LOCK:
        st = state_snapshot()
        st.setdefault('member_game_sort_by_member', {})[str(member_id)] = sorted(out, key=lambda x: x['Sort'])
        _save_json(STATE_FILE, st)
    return {'Status': 1, 'Data': '保存成功'}


def api_unset_member_game_sort(member_id):
    if not str(member_id).isdigit() or int(member_id) <= 0:
        return {'Status': 2, 'Data': '请先登录'}
    with _MEMBER_GAME_SORT_LOCK:
        st = state_snapshot()
        if (st.get('member_game_sort_by_member') or {}).pop(str(member_id), None) is not None:
            _save_json(STATE_FILE, st)
    return {'Status': 1, 'Data': '重置成功'}


# ---------- 本地 RSA 加密写操作支持 ----------
_RSA_PRIV = None
def _rsa_private_key():
    global _RSA_PRIV
    if _RSA_PRIV is None:
        fp = os.path.join(BASE, 'local_rsa_private.pem')
        with open(fp, 'rb') as f:
            _RSA_PRIV = serialization.load_pem_private_key(f.read(), password=None)
    return _RSA_PRIV


def decrypt_info(info):
    """解密前端 callSecret/RSA PKCS1v15 的 Info；本地前端公钥已替换为本地密钥对。"""
    if isinstance(info, list): info = info[0] if info else ''
    info = str(info or '').strip()
    if not info: raise ValueError('empty')
    key = _rsa_private_key()
    parts = []
    for block in info.split():
        raw = bytes.fromhex(block)
        parts.append(key.decrypt(raw, padding.PKCS1v15()))
    return b''.join(parts).decode('utf-8')


def _split_secret_info(info, expect=2):
    plain = decrypt_info(info)
    arr = plain.split(',')
    if len(arr) != expect or any(x == '' for x in arr): raise ValueError('bad parts')
    return [unquote(x) for x in arr]


def _operator_seed_rows():
    fp = _operator_seed_file('GetOperatorList')
    rows = [dict(x) for x in _load_json(fp, {}).get('Data', {}).get('Data', [])]
    groups = _operator_group_rows()
    for row in rows:
        name = str(row.get('OperatorName') or '')
        parts = name.split(' ', 1)
        row.setdefault('FirstName', parts[0])
        row.setdefault('LastName', parts[1] if len(parts) > 1 else '')
        row.setdefault('Remark', '')
        row.setdefault('HideDigits', 0)
        row.setdefault('PasswordSet', False)
        row.setdefault('GameIds', sorted(GAME_CONFIGS.keys()))
        group = next((g for g in groups if g.get('GroupName') == row.get('GroupName')), None)
        if group and not row.get('GroupId'):
            row['GroupId'] = group.get('GroupId')
    return rows


def _operator_rows():
    st = _state()
    if _OPERATOR_END.get() == 'admin':
        key = _operator_state_key('operators')
        if key not in st:
            rows = _operator_seed_rows()
            st = _state()
            st[key] = rows
            _save_json(STATE_FILE, st)
        return st[key]
    if st.get('operator_seed_version') != _OPERATOR_SEED_VERSION:
        rows = _operator_seed_rows()
        st = _state()
        st['operators'] = rows
        st['operator_seed_version'] = _OPERATOR_SEED_VERSION
        _save_json(STATE_FILE, st)
    if 'operators' not in st:
        rows = _operator_seed_rows()
        st = _state()
        st['operators'] = rows
        _save_json(STATE_FILE, st)
    return st['operators']


def _operator_save_rows(rows):
    st=_state(); st[_operator_state_key('operators')]=rows; _save_json(STATE_FILE,st)


def _list_values(v):
    if v in (None,''): return []
    if isinstance(v,list): return v
    if isinstance(v,str):
        try:
            x=json.loads(v)
            return x if isinstance(x,list) else [v]
        except Exception: return [v]
    return [v]


def _operator_group_ids():
    return set(str(x.get('GroupId')) for x in _operator_group_rows())


def _operator_public_row(row):
    public = dict((k, row.get(k)) for k in _OPERATOR_LIST_KEYS if k in row)
    group = _operator_group_find(row.get('GroupId'))
    if group:
        public['GroupName'] = group.get('GroupName')
    return public


def api_operator_list(query):
    if not _operator_privilege_allowed('OperatorView', query):
        return _operator_denied()
    rows=list(_operator_rows())
    status = _query_value(query, 'status', '')
    if status not in ('', None):
        try:
            stv = int(status)
            # 前端契约：0=全部，1=启用，2=停用。
            if stv == 1: rows = [x for x in rows if not x.get('IsDisabled')]
            elif stv == 2: rows = [x for x in rows if x.get('IsDisabled')]
        except Exception:
            pass
    keyword = str(_query_value(query, 'keyword', _query_value(query, 'Keyword', '')) or '').strip().lower()
    if keyword:
        rows = [x for x in rows if keyword in str(x.get('Account') or '').lower() or keyword in str(x.get('OperatorName') or '').lower()]
    try: page_size=max(1,int(_query_value(query,'pagesize','30') or 30))
    except Exception: page_size=30
    try: page_index=max(1,int(_query_value(query,'pageindex','1') or 1))
    except Exception: page_index=1
    start=(page_index-1)*page_size
    data=[_operator_public_row(x) for x in rows[start:start+page_size]]
    return resp({'MemberLevel':1 if _OPERATOR_END.get() == 'admin' else 2,'Data':data,'PageIndex':page_index,'PageSize':page_size,'RecordCount':len(rows),'PageCount':max(1,(len(rows)+page_size-1)//page_size),'IsCanUpdateViewCompany':False})


def _operator_detail(row):
    name=str(row.get('OperatorName') or '')
    parts=name.split(' ',1)
    groups=[]
    rid=int(row.get('GroupId') or 0)
    for g in _operator_group_rows():
        checked = int(g.get('GroupId') or 0) == rid if rid else g.get('GroupName') == row.get('GroupName')
        groups.append({'GroupId':g.get('GroupId'),'GroupName':g.get('GroupName'),'IsChecked':checked})
    # 真实一级代理(Level=2) 2026-12-09 响应中 Games 为 null；游戏/隐藏位表单不渲染。
    games = None
    return {'MemberId':row.get('MemberId'),'Account':row.get('Account',''),'FirstName':row.get('FirstName') or parts[0],'LastName':row.get('LastName') or (parts[1] if len(parts)>1 else ''),'Telephone':row.get('Telephone',''),'HideDigits':row.get('HideDigits',0),'Remark':row.get('Remark',''),'Groups':groups,'Games':games}


def api_operator_data(query):
    if not _operator_privilege_allowed('OperatorView', query):
        return _operator_denied()
    raw=_query_value(query,'MemberId',_query_value(query,'memberid','0'))
    try: mid=int(raw)
    except Exception: mid=0
    if not mid:
        return resp({'Account':'','FirstName':'','LastName':'','MemberId':0,'Telephone':'','Remark':'','HideDigits':0,'Games':None,'Groups':[{'GroupId':g.get('GroupId'),'GroupName':g.get('GroupName'),'IsChecked':False} for g in _operator_group_rows()]})
    row=next((x for x in _operator_rows() if int(x.get('MemberId') or 0)==mid),None)
    if not row: return {'Status':2,'Data':'管理员不存在'}
    return resp(_operator_detail(row))


def _operator_validate_games(payload, required=True):
    games=[]
    for x in _list_values(payload.get('GameId') if 'GameId' in payload else payload.get('game')):
        try: games.append(int(x))
        except Exception: pass
    if required and not games: return None, '未选择任何游戏'
    if any(g not in GAME_CONFIGS for g in games): return None, '未选择任何游戏'
    return sorted(set(games)), None


def api_operator_create(body, query=None):
    if not _operator_privilege_allowed('OperatorUpdate', query):
        return _operator_denied()
    payload,err=_json_data_payload(body)
    if err or not isinstance(payload,dict): return {'Status':2,'Data':'参数错误'}
    groups=[str(x) for x in _list_values(payload.get('GroupId') if 'GroupId' in payload else payload.get('group'))]
    if not groups or not set(groups) <= _operator_group_ids(): return {'Status':2,'Data':'未选择任何管理员组'}
    games,err=_operator_validate_games(payload,True)
    if err: return {'Status':2,'Data':err}
    try: account,pwd=_split_secret_info(payload.get('Info'),2)
    except Exception: return {'Status':2,'Data':'加密参数错误'}
    account=str(account or '').strip()
    if not account or not pwd: return {'Status':2,'Data':'账号或密码不能为空'}
    if len(account) > 12 or len(pwd) > 12: return {'Status':2,'Data':'账号或密码长度不能超过12'}
    rows=_operator_rows()
    if any(str(x.get('Account','')).lower()==account.lower() for x in rows): return {'Status':2,'Data':'账号已存在'}
    gid=groups[0]
    group=next((x for x in _operator_group_rows() if str(x.get('GroupId'))==gid),{})
    if not _operator_group_scope_allowed(group, query) or not _operator_game_scope_allowed(games, query):
        return {'Status':2,'Data':'未授权的操作'}
    mid=max([int(x.get('MemberId') or 0) for x in rows]+[0])+1
    first=str(payload.get('FirstName') or '').strip(); last=str(payload.get('LastName') or '').strip()
    now=time.strftime('%Y-%m-%d %H:%M:%S')
    row={'MemberId':mid,'Account':account,'IsCustomAccount':True,'OperatorName':(first+' '+last).strip(),'FirstName':first,'LastName':last,'Telephone':str(payload.get('Telephone') or ''),'Remark':str(payload.get('Remark') or ''),'HideDigits':int(payload.get('HideDigits') or 0),'IsDisabled':str(payload.get('IsDisabled') or '').lower() in ('1','true','on'),'IsLocked':False,'IsOnline':False,'IsBindingIp':False,'IsBindingOtp':False,'GroupId':int(gid),'GroupName':group.get('GroupName',''),'GameIds':games,'UpdatedTime':now,'LastLoginTime':'','IsCanDelete':True,'ViewCompany':None,'PasswordSet':True,'PasswordHash':_hash_local_password(pwd)}
    rows.append(row); _operator_save_rows(rows)
    return {'Status':1,'Data':'保存成功'}


def api_operator_update(body, query=None):
    if not _operator_privilege_allowed('OperatorUpdate', query):
        return _operator_denied()
    payload,err=_json_data_payload(body)
    if err or not isinstance(payload,dict): return {'Status':2,'Data':'参数错误'}
    try: mid=int(payload.get('MemberId') or 0)
    except Exception: mid=0
    rows=_operator_rows(); row=next((x for x in rows if int(x.get('MemberId') or 0)==mid),None)
    if not row: return {'Status':2,'Data':'管理员不存在'}
    if not _operator_target_scope_allowed(row, query): return {'Status':2,'Data':'未授权的操作'}
    first=str(payload.get('FirstName') or '').strip(); last=str(payload.get('LastName') or '').strip()
    row.update({'FirstName':first,'LastName':last,'OperatorName':(first+' '+last).strip(),'Telephone':str(payload.get('Telephone') or ''),'Remark':str(payload.get('Remark') or ''),'UpdatedTime':time.strftime('%Y-%m-%d %H:%M:%S')})
    if 'HideDigits' in payload:
        try: row['HideDigits']=int(payload.get('HideDigits') or 0)
        except Exception: pass
    # 兼容旧调用：真实前端已拆到 UpdateOperatorGroupMapping；传入时才改，不再强制要求。
    if payload.get('GroupId') not in (None, ''):
        groups=[str(x) for x in _list_values(payload.get('GroupId'))]
        if not groups or not set(groups) <= _operator_group_ids(): return {'Status':2,'Data':'未选择任何管理员组'}
        gid=groups[0]; group=next((x for x in _operator_group_rows() if str(x.get('GroupId'))==gid),{})
        if not _operator_group_scope_allowed(group, query): return {'Status':2,'Data':'未授权的操作'}
        row['GroupId']=int(gid); row['GroupName']=group.get('GroupName','')
    if payload.get('GameId') not in (None, ''):
        games,err=_operator_validate_games(payload,True)
        if err: return {'Status':2,'Data':err}
        if not _operator_game_scope_allowed(games, query): return {'Status':2,'Data':'未授权的操作'}
        row['GameIds']=games
    _operator_save_rows(rows)
    return {'Status':1,'Data':'保存成功'}


def api_operator_update_group_mapping(body, query=None):
    if not _operator_privilege_allowed('OperatorUpdate', query):
        return _operator_denied()
    payload,err=_json_data_payload(body)
    if err or not isinstance(payload,dict): return {'Status':2,'Data':'参数错误'}
    try: mid=int(payload.get('MemberId') or 0)
    except Exception: mid=0
    rows=_operator_rows(); row=next((x for x in rows if int(x.get('MemberId') or 0)==mid),None)
    if not row: return {'Status':2,'Data':'管理员不存在'}
    if not _operator_target_scope_allowed(row, query): return {'Status':2,'Data':'未授权的操作'}
    groups=[str(x) for x in _list_values(payload.get('GroupId') if 'GroupId' in payload else payload.get('group'))]
    if len(groups) != 1 or not set(groups) <= _operator_group_ids(): return {'Status':2,'Data':'未选择任何管理员组'}
    gid=groups[0]; group=next((x for x in _operator_group_rows() if str(x.get('GroupId'))==gid),{})
    if not _operator_group_scope_allowed(group, query): return {'Status':2,'Data':'未授权的操作'}
    row['GroupId']=int(gid); row['GroupName']=group.get('GroupName','')
    if payload.get('GameId') not in (None, ''):
        games,err=_operator_validate_games(payload,False)
        if err: return {'Status':2,'Data':err}
        if games and not _operator_game_scope_allowed(games, query): return {'Status':2,'Data':'未授权的操作'}
        if games: row['GameIds']=games
    if payload.get('HideDigits') not in (None, ''):
        try: row['HideDigits']=int(payload.get('HideDigits') or 0)
        except Exception: pass
    row['UpdatedTime']=time.strftime('%Y-%m-%d %H:%M:%S')
    _operator_save_rows(rows)
    return {'Status':1,'Data':'保存成功'}


def api_operator_update_password(body, query=None):
    if not _operator_privilege_allowed('OperatorUpdate', query):
        return _operator_denied()
    payload,err=_json_data_payload(body)
    if err or not isinstance(payload,dict): return {'Status':2,'Data':'参数错误'}
    try: mid_s,pwd=_split_secret_info(payload.get('Info'),2); mid=int(mid_s)
    except Exception: return {'Status':2,'Data':'加密参数错误'}
    if not pwd: return {'Status':2,'Data':'密码不能为空'}
    if len(pwd) > 12: return {'Status':2,'Data':'密码长度不能超过12'}
    rows=_operator_rows(); row=next((x for x in rows if int(x.get('MemberId') or 0)==mid),None)
    if not row: return {'Status':2,'Data':'管理员不存在'}
    if not _operator_target_scope_allowed(row, query): return {'Status':2,'Data':'未授权的操作'}
    row['PasswordSet']=True; row['PasswordHash']=_hash_local_password(pwd); row['UpdatedTime']=time.strftime('%Y-%m-%d %H:%M:%S')
    _operator_save_rows(rows)
    return {'Status':1,'Data':'保存成功'}


def _operator_member_id_from_body(body):
    raw = _case_value(body or {}, 'memberid', 'MemberId')
    if raw in (None, ''): raw = _case_value(body or {}, 'memberId', 'memberID')
    if isinstance(raw, list): raw = raw[0] if raw else ''
    try: return int(raw or 0)
    except Exception: return 0


def api_operator_status_write(body, field, value, query=None):
    if not _operator_privilege_allowed('OperatorUpdate', query):
        return _operator_denied()
    mid = _operator_member_id_from_body(body)
    rows = _operator_rows(); row = next((x for x in rows if int(x.get('MemberId') or 0) == mid), None)
    if not row: return {'Status': 2, 'Data': '管理员不存在'}
    if not _operator_target_scope_allowed(row, query): return {'Status': 2, 'Data': '未授权的操作'}
    row[field] = bool(value); row['UpdatedTime'] = time.strftime('%Y-%m-%d %H:%M:%S')
    _operator_save_rows(rows)
    return {'Status': 1, 'Data': '保存成功'}


def api_operator_reset_binding(body, field, query=None):
    if not _operator_privilege_allowed('OperatorUpdate', query):
        return _operator_denied()
    mid = _operator_member_id_from_body(body)
    rows = _operator_rows(); row = next((x for x in rows if int(x.get('MemberId') or 0) == mid), None)
    if not row: return {'Status': 2, 'Data': '管理员不存在'}
    if not _operator_target_scope_allowed(row, query): return {'Status': 2, 'Data': '未授权的操作'}
    row[field] = False; row['UpdatedTime'] = time.strftime('%Y-%m-%d %H:%M:%S')
    _operator_save_rows(rows)
    return {'Status': 1, 'Data': '重置成功'}


def api_operator_delete_member(body, query=None):
    if not _operator_privilege_allowed('OperatorUpdate', query):
        return _operator_denied()
    mid = _operator_member_id_from_body(body)
    rows = _operator_rows(); row = next((x for x in rows if int(x.get('MemberId') or 0) == mid), None)
    if not row: return {'Status': 2, 'Data': '管理员不存在'}
    if not _operator_target_scope_allowed(row, query): return {'Status': 2, 'Data': '未授权的操作'}
    if not row.get('IsCanDelete'): return {'Status': 2, 'Data': '该管理员不允许删除'}
    _operator_save_rows([x for x in rows if int(x.get('MemberId') or 0) != mid])
    return {'Status': 1, 'Data': '删除成功'}


def api_operator_login_log(query):
    if not _operator_privilege_allowed('OperatorLog', query):
        return _operator_denied()
    return _api_operator_login_log_state(query)


# ---------- 一级代理/子公司设置写操作 ----------
def _subcompany_seed_rows():
    fp = os.path.join(BASE, '..', 'daxin-agent', 'mock', 'data', 'SubCompany', 'GetSubCompanyList.json')
    return [dict(x) for x in _load_json(fp, {}).get('Data', {}).get('Details', [])]


def _subcompany_store():
    st = _state()
    if 'subcompanies' not in st:
        st['subcompanies'] = _subcompany_seed_rows()
    if 'subcompany_candidates' not in st:
        # 真实抓取 GetNoSettingSubCompanies 为空：初始没有未设置一级代理。
        # 删除本地设置后才把该 SubCompanyId 放回候选池。
        st['subcompany_candidates'] = []
    _save_json(STATE_FILE, st)
    return st, st['subcompanies'], st['subcompany_candidates']


def _subcompany_save(rows, candidates):
    st=_state(); st['subcompanies']=rows; st['subcompany_candidates']=candidates; _save_json(STATE_FILE,st)


def api_subcompany_list(query):
    _, rows, _c = _subcompany_store()
    keyword=str(_query_value(query,'keyword','') or '').strip().lower()
    if keyword: rows=[x for x in rows if keyword in str(x.get('Account','')).lower()]
    try: page_size=max(1,int(_query_value(query,'pagesize','30') or 30))
    except Exception: page_size=30
    try: page_index=max(1,int(_query_value(query,'pageindex','1') or 1))
    except Exception: page_index=1
    start=(page_index-1)*page_size
    return resp({'Details':rows[start:start+page_size],'PageIndex':page_index,'PageSize':page_size,'RecordCount':len(rows),'PageCount':max(1,(len(rows)+page_size-1)//page_size)})


def api_subcompany_no_setting(query):
    _, _rows, candidates = _subcompany_store()
    keyword=str(_query_value(query,'keyword','') or '').strip().lower()
    rows=list(candidates)
    if keyword: rows=[x for x in rows if keyword in str(x.get('Account','')).lower()]
    return resp({'Details':rows,'Data':rows})


def _valid_subcompany_payload(payload):
    try: sid=int(payload.get('SubCompanyId') or 0)
    except Exception: sid=0
    name=str(payload.get('SystemName') or '').strip()
    safe=str(payload.get('SafeCode') or '').strip()
    stype=str(payload.get('SafeCodeType') or '').strip()
    if not sid: return None,'一级代理参数错误'
    if not name or len(name)>20: return None,'系统名称不能为空且不能超过20字'
    if not re.fullmatch(r'[A-Za-z0-9]{6}',safe or ''): return None,'安全码必须为6个字母数字组成'
    if not stype: return None,'安全码类型不能为空'
    return {'SubCompanyId':sid,'SystemName':name,'SafeCode':safe,'SafeCodeType':stype},None


def api_subcompany_create(body):
    payload,err=_json_data_payload(body)
    if err or not isinstance(payload,dict): return {'Status':2,'Data':'参数错误'}
    valid,err=_valid_subcompany_payload(payload)
    if err: return {'Status':2,'Data':err}
    _, rows, candidates = _subcompany_store()
    cand=next((x for x in candidates if int(x.get('SubCompanyId') or 0)==valid['SubCompanyId']),None)
    if not cand: return {'Status':2,'Data':'该一级代理不可设置'}
    nid=max([int(x.get('Id') or 0) for x in rows]+[0])+1
    row={'Id':nid,'SubCompanyId':valid['SubCompanyId'],'Account':cand.get('Account',''),'SystemName':valid['SystemName'],'SafeCode':valid['SafeCode'],'SafeCodeType':valid['SafeCodeType']}
    rows.append(row)
    candidates=[x for x in candidates if int(x.get('SubCompanyId') or 0)!=valid['SubCompanyId']]
    _subcompany_save(rows,candidates)
    return {'Status':1,'Data':'添加成功'}


def api_subcompany_update(body):
    payload,err=_json_data_payload(body)
    if err or not isinstance(payload,dict): return {'Status':2,'Data':'参数错误'}
    valid,err=_valid_subcompany_payload(payload)
    if err: return {'Status':2,'Data':err}
    try: rid=int(payload.get('Id') or 0)
    except Exception: rid=0
    _, rows, candidates = _subcompany_store()
    row=next((x for x in rows if int(x.get('Id') or 0)==rid),None)
    if not row: return {'Status':2,'Data':'一级代理设置不存在'}
    row.update({'SystemName':valid['SystemName'],'SafeCode':valid['SafeCode'],'SafeCodeType':valid['SafeCodeType']})
    _subcompany_save(rows,candidates)
    return {'Status':1,'Data':'保存成功'}


def api_subcompany_delete(body):
    raw=_case_value(body or {},'id','Id')
    if isinstance(raw,list): raw=raw[0] if raw else ''
    try: rid=int(raw)
    except Exception: return {'Status':2,'Data':'参数错误'}
    _, rows, candidates = _subcompany_store()
    row=next((x for x in rows if int(x.get('Id') or 0)==rid),None)
    if not row: return {'Status':2,'Data':'一级代理设置不存在'}
    rows=[x for x in rows if int(x.get('Id') or 0)!=rid]
    sid=int(row.get('SubCompanyId') or 0)
    still_has_rows=any(int(x.get('SubCompanyId') or 0)==sid for x in rows)
    already_candidate=any(int(x.get('SubCompanyId') or 0)==sid for x in candidates)
    if (not still_has_rows) and (not already_candidate):
        candidates.append({'Account':row.get('Account',''),'Nickname':'','SubCompanyId':row.get('SubCompanyId')})
    _subcompany_save(rows,candidates)
    return {'Status':1,'Data':'删除成功'}


# ---------- 代理账户设置写操作（结构推断；真实非空 schema 未取证） ----------
def _member_settings_store():
    st=_state()
    st.setdefault('member_settings',{})
    st['member_settings'].setdefault('actual_hold_rate',{})
    st['member_settings'].setdefault('hold_money_discount',{})
    st['member_settings'].setdefault('odds_gap',{})
    _save_json(STATE_FILE,st)
    return st['member_settings']


def _save_member_settings(ms):
    st=_state(); st['member_settings']=ms; _save_json(STATE_FILE,st)


def _positive_member_id(payload):
    try: return int(payload.get('MemberId') or payload.get('memberid') or 0)
    except Exception: return 0


def _market_types_for_game(game_id):
    rows=[]
    seen=set()
    for x in _load_json(BASE_ODDS_FILE,[]):
        try: mt=int(x.get('MarketTypeId') or 0)
        except Exception: continue
        if not mt or mt in seen: continue
        # base_odds 只覆盖当前 9 个游戏；type5 赔率差分无本地市场清单，更新接口仍按结构保存。
        if str(game_id).startswith(str(mt)[0]) or int(game_id) in GAME_CONFIGS:
            seen.add(mt)
            rows.append({'MarketTypeId':mt,'MarketTypeName':betno_name(x.get('BetNo')).split(' ')[0] if x.get('BetNo') else str(mt),'DiscountRate':0})
    return rows


def api_member_get_actual_hold_rate(query):
    ms=_member_settings_store(); mid=str(_query_value(query,'MemberId',_query_value(query,'memberid','0')) or 0)
    rows=ms['actual_hold_rate'].get(mid)
    if rows is None:
        rows=[{'BalanceGroup':1,'BalanceGroupName':'高频彩','CompetitionId':0,'ActualHoldRate':0},{'BalanceGroup':2,'BalanceGroupName':'低频彩','CompetitionId':0,'ActualHoldRate':0}]
    return resp({'ActualHoldRateSetting':rows,'Details':rows,'ActualHoldRate':0,'HoldRateList':rows})


def api_member_update_actual_hold_rate(body):
    payload,err=_json_data_payload(body)
    if err or not isinstance(payload,dict): return {'Status':2,'Data':'参数错误'}
    mid=_positive_member_id(payload)
    if not mid: return {'Status':2,'Data':'账户参数错误'}
    rows=payload.get('ActualHoldRateSetting')
    if not isinstance(rows,list) or not rows: return {'Status':2,'Data':'占成设置不能为空'}
    out=[]; seen=set()
    for item in rows:
        if not isinstance(item,dict): return {'Status':2,'Data':'占成设置格式错误'}
        try:
            bg=int(item.get('BalanceGroup')); comp=int(item.get('CompetitionId') or 0); rate=float(item.get('ActualHoldRate'))
        except Exception: return {'Status':2,'Data':'占成设置格式错误'}
        if rate<0 or rate>100 or rate!=int(rate): return {'Status':2,'Data':'占成比例必须为0-100的整数'}
        key=(bg,comp)
        if key in seen: return {'Status':2,'Data':'占成设置重复'}
        seen.add(key)
        out.append({'BalanceGroup':bg,'BalanceGroupName':{1:'高频彩',2:'低频彩'}.get(bg,'分组'+str(bg)),'CompetitionId':comp,'ActualHoldRate':int(rate)})
    ms=_member_settings_store(); before_rows=ms['actual_hold_rate'].get(str(mid)) or []
    ms['actual_hold_rate'][str(mid)]=out; _save_member_settings(ms)
    _append_member_manage_log(mid, u'修改实际占成', json.dumps(before_rows, ensure_ascii=False),
                              json.dumps(out, ensure_ascii=False))
    return {'Status':1,'Data':'保存成功'}


def api_member_get_hold_money_discount(query):
    ms=_member_settings_store(); mid=str(_query_value(query,'MemberId',_query_value(query,'memberid','0')) or 0)
    try: gid=int(_query_value(query,'GameId',_query_value(query,'gameid','2001')) or 2001)
    except Exception: gid=2001
    base=_market_types_for_game(gid)
    saved={(int(x.get('MarketTypeId') or 0)):x for x in ms['hold_money_discount'].get(mid,{}).get(str(gid),[])}
    rows=[]
    for x in base:
        y=dict(x); y.update(saved.get(x['MarketTypeId'],{})); rows.append(y)
    for x in saved.values():
        if not any(y['MarketTypeId']==int(x.get('MarketTypeId') or 0) for y in rows): rows.append(dict(x))
    games=[{'GameId':gid0,'GameName':cfg['GameName']} for gid0,cfg in sorted(GAME_CONFIGS.items())]
    return resp({'List':rows,'Games':games,'Details':rows,'DiscountList':rows})


def api_member_update_hold_money_discount(body):
    payload,err=_json_data_payload(body)
    if err or not isinstance(payload,dict): return {'Status':2,'Data':'参数错误'}
    mid=_positive_member_id(payload)
    try: gid=int(payload.get('GameId') or 0)
    except Exception: gid=0
    if not mid: return {'Status':2,'Data':'账户参数错误'}
    if gid not in GAME_CONFIGS: return {'Status':2,'Data':'游戏不存在'}
    rows=payload.get('Data')
    if not isinstance(rows,list) or not rows: return {'Status':2,'Data':'折扣设置不能为空'}
    out=[]; seen=set()
    for item in rows:
        try: mt=int(item.get('MarketTypeId')); rate=float(item.get('DiscountRate'))
        except Exception: return {'Status':2,'Data':'折扣设置格式错误'}
        if mt<=0 or rate<0: return {'Status':2,'Data':'折扣必须为非负数'}
        if mt in seen: return {'Status':2,'Data':'折扣玩法重复'}
        seen.add(mt); out.append({'MarketTypeId':mt,'MarketTypeName':str(item.get('MarketTypeName') or mt),'DiscountRate':rate})
    ms=_member_settings_store(); before_rows=ms['hold_money_discount'].get(str(mid),{}).get(str(gid),[])
    ms['hold_money_discount'].setdefault(str(mid),{})[str(gid)]=out; _save_member_settings(ms)
    _append_member_manage_log(mid, u'修改货量折扣', json.dumps(before_rows, ensure_ascii=False),
                              json.dumps(out, ensure_ascii=False), game_id=gid)
    return {'Status':1,'Data':'保存成功'}


def api_member_get_odds_gap_setting(query):
    ms=_member_settings_store(); mid=str(_query_value(query,'MemberId',_query_value(query,'memberid','0')) or 0)
    try: gid=int(_query_value(query,'GameId',_query_value(query,'gameid','0')) or 0)
    except Exception: gid=0
    rows=ms['odds_gap'].get(mid,{}).get(str(gid),[])
    return resp({'MemberLevel':2,'Account':'','GameId':gid,'OddsGapSetting':rows,'Details':rows,'OddsGapList':rows})


def api_member_update_odds_gap_setting(body):
    payload,err=_json_data_payload(body)
    if err or not isinstance(payload,dict): return {'Status':2,'Data':'参数错误'}
    mid=_positive_member_id(payload)
    try: gid=int(payload.get('GameId') or 0)
    except Exception: gid=0
    if not mid: return {'Status':2,'Data':'账户参数错误'}
    if not gid: return {'Status':2,'Data':'游戏参数错误'}
    rows=payload.get('OddsGapSetting')
    if not isinstance(rows,list) or not rows: return {'Status':2,'Data':'赔率差分设置不能为空'}
    out=[]; seen=set()
    for item in rows:
        try: mt=int(item.get('MarketTypeId')); gap1=float(item.get('Gap1'))
        except Exception: return {'Status':2,'Data':'赔率差分格式错误'}
        gap2v=item.get('Gap2')
        try: gap2=None if gap2v in (None,'') else float(gap2v)
        except Exception: return {'Status':2,'Data':'赔率差分格式错误'}
        if mt<=0 or gap1>0 or (gap2 is not None and gap2>0): return {'Status':2,'Data':'赔率差分不能大于0'}
        if mt in seen: return {'Status':2,'Data':'赔率差分玩法重复'}
        seen.add(mt)
        out.append({'MarketTypeId':mt,'Gap1':gap1,'Gap2':gap2,'Remaining1':gap1,'Remaining2':gap2})
    ms=_member_settings_store(); before_rows=ms['odds_gap'].get(str(mid),{}).get(str(gid),[])
    ms['odds_gap'].setdefault(str(mid),{})[str(gid)]=out; _save_member_settings(ms)
    _append_member_manage_log(mid, u'修改赔率差分设置', json.dumps(before_rows, ensure_ascii=False),
                              json.dumps(out, ensure_ascii=False), game_id=gid)
    return {'Status':1,'Data':'保存成功'}


# ---------- 代理账户生命周期：开户/退水初始化/自定义账号 ----------
def _hash_local_password(pw):
    return hashlib.sha256(('daxin-local:' + str(pw or '')).encode('utf-8')).hexdigest()


def _agent_balance_group(amount=0, balance=0):
    return {
        'BalanceGroup': 1, 'BalanceGroupName': '高频彩', 'Amount': amount, 'Balance': balance,
        'MaxLostMoney': 0.0, 'PreAddMaxLose': 0.0, 'ProfitLimitRate': None,
        'ParentAmount': 0, 'ParentBalance': 0, 'ParentMaxLostMoney': None,
        'IsNextDayAmountEnabled': None, 'NextDayAmount': None,
        'ParentHoldRateQuick': 0.0, 'TotalHoldRate': 90.0, 'MaxTotalHoldRate': 90.0,
        'InterceptHoldRateQuick': 0.0, 'FixateHoldRate': None, 'MaxFixateHoldRate': None,
        'IsFixateHoldRateChanged': None, 'BackendHoldRate': None, 'BackendCrossHoldRate': None,
        'IsBackendHoldRateChanged': None, 'CompanyHoldRate': None, 'IsCompanyHoldRateChanged': None,
        'IsCanUpdateOddsSetting': None,
    }


def _agent_hold_setting(rate=0):
    return [{'GameId': gid, 'GameName': cfg['GameName'], 'BalanceGroup': 1,
             'HoldRate': rate, 'InterceptHoldRate': 0, 'IsInterceptHold': False}
            for gid, cfg in sorted(GAME_CONFIGS.items())]


def _agent_account_seed_rows():
    now = '2026-12-08 20:11:51'
    return [
        {
            'MemberId': 4327465, 'ParentId': 0, 'ParentLevel': 1, 'MoneyType': 1,
            'Account': 'zzk688', 'CustomAccount': 'zzkk688888', 'IsCustomAccount': True,
            'Nickname': 'a a', 'AccountMemo': '', 'MemberLevel': 2,
            'Amount': 500, 'Balance': 0, 'TotalHoldRate': 90,
            'IsDisabled': False, 'IsPaused': False, 'IsLocked': False, 'IsOnline': False,
            'IsBindingIp': False, 'IsBindingOtp': False, 'IsSafeCode': True,
            'IsCanDelete': False, 'IsCanSaveDraw': False,
            'ReturnWaterDone': True, 'OtpDone': True, 'CustomDone': True, 'AgreementDone': True,
            'CreatedTime': '2026-12-07 04:00:00', 'UpdatedTime': now,
        },
        {
            'MemberId': 4329962, 'ParentId': 4327465, 'ParentLevel': 2, 'MoneyType': 1,
            'Account': 'dx78132730', 'CustomAccount': 'zk53790077', 'IsCustomAccount': True,
            'Nickname': '本地仿真测试', 'AccountMemo': '', 'MemberLevel': 3,
            'Amount': 0, 'Balance': 0, 'TotalHoldRate': 0,
            'IsDisabled': False, 'IsPaused': False, 'IsLocked': False, 'IsOnline': False,
            'IsBindingIp': False, 'IsBindingOtp': False, 'IsSafeCode': False,
            'IsCanDelete': False, 'IsCanSaveDraw': False,
            'ReturnWaterDone': True, 'OtpDone': True, 'CustomDone': True, 'AgreementDone': True,
            'CreatedTime': now, 'UpdatedTime': now,
        },
        {
            'MemberId': 4330039, 'ParentId': 4327465, 'ParentLevel': 2, 'MoneyType': 1,
            'Account': 'dx84985991', 'CustomAccount': 'zk67028487', 'IsCustomAccount': True,
            'Nickname': '本地仿真测试', 'AccountMemo': '', 'MemberLevel': 3,
            'Amount': 0, 'Balance': 0, 'TotalHoldRate': 0,
            'IsDisabled': False, 'IsPaused': False, 'IsLocked': False, 'IsOnline': False,
            'IsBindingIp': False, 'IsBindingOtp': False, 'IsSafeCode': False,
            'IsCanDelete': False, 'IsCanSaveDraw': False,
            'ReturnWaterDone': True, 'OtpDone': True, 'CustomDone': True, 'AgreementDone': True,
            'CreatedTime': '2026-12-08 21:07:00', 'UpdatedTime': '2026-12-08 21:09:00',
        },
        {
            'MemberId': 4327489, 'ParentId': 4327465, 'ParentLevel': 2, 'MoneyType': 1,
            'Account': 'huiyuan111', 'CustomAccount': 'huiyuan1111', 'IsCustomAccount': True,
            'Nickname': '本地演示会员', 'AccountMemo': '', 'MemberLevel': 11,
            'Amount': 100000, 'Balance': 98500, 'TotalHoldRate': 0,
            'IsDisabled': False, 'IsPaused': False, 'IsLocked': False, 'IsOnline': False,
            'IsBindingIp': False, 'IsBindingOtp': False, 'IsSafeCode': False,
            'IsCanDelete': False, 'IsCanSaveDraw': False,
            'ReturnWaterDone': True, 'OtpDone': True, 'CustomDone': True, 'AgreementDone': True,
            'CreatedTime': '2026-12-07 04:00:00', 'UpdatedTime': now,
        },
    ]


def _agent_account_rows():
    st = _state()
    if not isinstance(st.get('agent_accounts'), list) or not st.get('agent_accounts'):
        st['agent_accounts'] = _agent_account_seed_rows()
        _save_json(STATE_FILE, st)
    elif not any(int(x.get('MemberId') or 0) == 4327489 for x in st['agent_accounts']):
        seed = next((x for x in _agent_account_seed_rows() if int(x.get('MemberId') or 0) == 4327489), None)
        if seed:
            st['agent_accounts'].append(seed)
            _save_json(STATE_FILE, st)
    return st['agent_accounts']


def _agent_account_save(rows):
    st = _state(); st['agent_accounts'] = rows; _save_json(STATE_FILE, st)


# ---- 会话守卫（2026-12 登录态审计 P0 修复）----
PUBLIC_PAGES = {'/', '/App/TestSpeed', '/Member/Login', '/H5/Member/Login'}
PUBLIC_APIS = {
    '/Member/DoLogin', '/Member/GetLoginNonce', '/Member/Logout',
    '/H5/Member/DoLogin', '/H5/Member/GetLoginNonce', '/H5/Member/Logout',
}


def is_public_request(path):
    """无需登录即可访问的路径：入口/测速/登录页、登录提交、静态资源。
    规则：带扩展名的按静态资源放行；其余页面/API 默认受保护。"""
    if path in PUBLIC_PAGES or path in PUBLIC_APIS:
        return True
    if path.startswith(('/static-captcha', '/NetTest', '/Url/')):
        return True
    base = path.rsplit('/', 1)[-1]
    if '.' in base:
        return True
    return False


def _session_store_rows(st):
    rows = st.get('member_sessions')
    return rows if isinstance(rows, dict) else {}


def _admin_operator_session_key(st, login_name):
    """公司操作员的会话键。桥接 id 仍是 0，不能拿操作员 MemberId 当主体。
    操作员可用原始 Account 或自定义登录别名进入；会话键一律归一到原始 Account。"""
    typed = str(login_name or '').strip()
    if not typed:
        return ''
    wanted = typed.lower()
    rows = st.get('company_operators') or []
    if isinstance(rows, list):
        for row in rows:
            if wanted in (str(row.get('Account') or '').strip().lower(),
                          str(row.get('CustomAccount') or '').strip().lower()):
                canonical = str(row.get('Account') or '').strip()
                return canonical or typed
    return typed


def session_create(member_id, issuer='', operator=''):
    """登录成功建立服务端会话。单会话语义：同账号旧会话以“重复登录”撤销
    （真实证据：重复登录时前一条登录日志以该原因闭合）。

    管理端桥接主体保持公司 id 0。同一公司操作员只撤销自己的旧桥接，
    不清理其他操作员，也不撤销没有操作员标记的管理会话。"""
    import secrets as _sec
    try:
        mid = int(member_id or 0)
    except Exception:
        mid = 0
    if mid < 0 or (mid == 0 and issuer != 'admin'):
        return ''
    st = _state()
    operator_key = _admin_operator_session_key(st, operator) if issuer == 'admin' and mid == 0 else ''
    rows = dict(_session_store_rows(st))
    for k, v in rows.items():
        if v.get('Revoked'):
            continue
        same_account = mid and int(v.get('MemberId') or 0) == mid
        same_admin_operator = (
            operator_key and v.get('Issuer') == 'admin' and int(v.get('MemberId') or 0) == 0
            and str(v.get('OperatorAccount') or '') == operator_key)
        if same_account or same_admin_operator:
            v['Revoked'] = True
            v['RevokeReason'] = u'重复登录'
    sid = _sec.token_hex(16)
    row = {'MemberId': mid, 'Issuer': issuer, 'Created': _audit_now(), 'Revoked': False, 'RevokeReason': '',
           'UrlSids': {'0': _sec.token_hex(12)}, 'H5Token': _sec.token_hex(112).upper()}
    if operator_key:
        row['OperatorAccount'] = operator_key
    rows[sid] = row
    st['member_sessions'] = rows
    _save_json(STATE_FILE, st)
    return sid


def session_revoke(session_id, reason=u'手动退出'):
    sid = str(session_id or '')
    if not sid:
        return False
    st = _state()
    rows = dict(_session_store_rows(st))
    row = rows.get(sid)
    if not row or row.get('Revoked'):
        return False
    row['Revoked'] = True
    row['RevokeReason'] = reason
    st['member_sessions'] = rows
    _save_json(STATE_FILE, st)
    return True


def session_revoke_member(member_id, reason, except_sid=None):
    """撤销某账号全部活动会话（改密/强制下线用）。"""
    try:
        mid = int(member_id or 0)
    except Exception:
        mid = 0
    st = _state()
    rows = dict(_session_store_rows(st))
    n = 0
    for k, v in rows.items():
        if except_sid and k == str(except_sid):
            continue
        if int(v.get('MemberId') or 0) == mid and not v.get('Revoked'):
            v['Revoked'] = True
            v['RevokeReason'] = reason
            n += 1
    if n:
        st['member_sessions'] = rows
        _save_json(STATE_FILE, st)
    return n


def state_snapshot():
    return _load_json(STATE_FILE, {}) or {}


def session_active(session_id, member_id, snapshot=None):
    sid = str(session_id or '')
    if not sid:
        return False
    rows = _session_store_rows(_state() if snapshot is None else snapshot)
    row = rows.get(sid)
    if not row or row.get('Revoked'):
        return False
    try:
        return int(row.get('MemberId') or 0) == int(member_id or 0)
    except Exception:
        return False


def session_account_row(member_id, end, snapshot=None, allow_operator=True):
    """签名 cookie 对应的有效会话账号行；不存在/链路禁用/锁定返回 None。
    end='member' 要求 11 级会员；end='agent' 要求非会员层级代理账号或操作员。
    状态口径与 _account_login_status_error 一致：禁用沿链传播、锁定看本人。"""
    try:
        mid = int(member_id or 0)
    except Exception:
        return None
    if not mid:
        return None
    def find_account(account_id):
        if snapshot is None:
            return _agent_account_find(account_id)
        return next((r for r in snapshot.get('agent_accounts') or []
                     if int(r.get('MemberId') or 0) == int(account_id)), None)

    row = find_account(mid)
    if row is not None:
        st = _account_chain_status(row, find_account)
        if st['disabled'] or st['locked']:
            return None
        level = int(row.get('MemberLevel') or 0)
        if end == 'member' and level != 11:
            return None
        if end == 'agent' and level == 11:
            return None
        return row
    if end == 'agent' and allow_operator:
        operators = _operator_rows() if snapshot is None else snapshot.get('operators') or []
        op = next((x for x in operators if int(x.get('MemberId') or 0) == mid), None)
        if op and not op.get('IsDisabled') and not op.get('IsLocked'):
            return op
    return None


def _agent_account_find(member_id):
    try: mid = int(member_id or 0)
    except Exception: mid = 0
    return next((x for x in _agent_account_rows() if int(x.get('MemberId') or 0) == mid), None)


def _agent_account_replace(row):
    rows = _agent_account_rows()
    for i, x in enumerate(rows):
        if int(x.get('MemberId') or 0) == int(row.get('MemberId') or 0):
            rows[i] = row
            break
    _agent_account_save(rows)


def _agent_account_by_login(account):
    a = str(account or '').strip().lower()
    return next((x for x in _agent_account_rows()
                 if a and a in (str(x.get('Account') or '').lower(), str(x.get('CustomAccount') or '').lower())), None)


def _account_branch(query, admin=False, *, include_viewer=False):
    """Resolve the viewer and optional drill-down against a single tree snapshot."""
    accounts = {int(r['MemberId']): r for r in _agent_account_rows()}
    try:
        viewer_id = 0 if admin else int(_query_value(query, '_local_memberid', 0) or 0)
        parent_id = int(_query_value(query, 'ParentId', 0) or 0)
    except (TypeError, ValueError):
        return accounts, [], 1 if admin else 2, 0
    if viewer_id and viewer_id not in accounts:
        return accounts, [], 2, parent_id
    viewer = accounts.get(viewer_id, {})
    level = 1 if admin else int(viewer.get('MemberLevel') or 2)
    children = {}
    for mid, row in accounts.items():
        children.setdefault(int(row.get('ParentId') or 0), []).append(mid)

    def descendants(mid):
        pending = list(children.get(mid, []))
        found = set()
        while pending:
            child = pending.pop()
            if child != mid and child not in found:
                found.add(child)
                pending.extend(children.get(child, []))
        return found

    visible = descendants(viewer_id) if viewer_id else set(accounts)
    if parent_id and parent_id != viewer_id:
        visible = descendants(parent_id) & visible if parent_id in visible else set()
    elif include_viewer and viewer_id:
        visible.add(viewer_id)
    minimum = level if include_viewer else level + 1
    rows = [row for mid, row in accounts.items() if mid in visible and int(row['MemberLevel']) >= minimum]
    return accounts, rows, level, parent_id


def _agent_member_list_row(row, accounts, viewer_level, counts):
    amount = float(row.get('Amount') or 0)
    balance = float(row.get('Balance') or 0)
    ancestors = {}
    parent = accounts.get(int(row.get('ParentId') or 0))
    while parent and int(parent['MemberLevel']) >= viewer_level:
        level = int(parent['MemberLevel'])
        if level in ancestors:
            break
        ancestors[level] = parent
        parent = accounts.get(int(parent.get('ParentId') or 0))
    proxy = []
    for lv in range(viewer_level, 12):
        ancestor = ancestors.get(lv, {})
        proxy.append({'MemberId': ancestor.get('MemberId', 0), 'MemberLevel': lv,
                      'Account': ancestor.get('Account', None if lv == 11 else ''),
                      'HoldRate': float(ancestor.get('TotalHoldRate') or 0) / 100,
                      'Count': counts.get(lv, 0)})
    return {
        'MemberId': row.get('MemberId'), 'ParentId': row.get('ParentId'), 'ParentLevel': row.get('ParentLevel'),
        'MoneyType': row.get('MoneyType', 1), 'Account': row.get('Account'), 'Nickname': row.get('Nickname'),
        'AccountMemo': row.get('AccountMemo') or '', 'TotalHoldRate': row.get('TotalHoldRate', 0),
        'BalanceGroupInfo': [{'BalanceGroup': 1, 'Amount': amount, 'Balance': balance,
                              'Handicap': 'A,B,C,D,E,F,G,H,I', 'IsHaveA1Handicap': False,
                              'FixateHoldRate': 0, 'BackendHoldRate': 0, 'BackendCrossHoldRate': 0}],
        'CompetitionInfo': None, 'IsFollowBet': bool(row.get('IsFollowBet')), 'IsWayBet': bool(row.get('IsWayBet')),
        'CreatedTime': row.get('CreatedTime') or '', 'IsDisabled': bool(row.get('IsDisabled')),
        'IsPaused': bool(row.get('IsPaused')), 'IsLocked': bool(row.get('IsLocked')),
        'IsOnline': bool(row.get('IsOnline')), 'ProxyArray': proxy,
        'IsCanSaveDraw': bool(row.get('IsCanSaveDraw')), 'IsCustomAccount': bool(row.get('IsCustomAccount')),
        'IsBindingIp': bool(row.get('IsBindingIp')), 'IsBindingOtp': bool(row.get('IsBindingOtp')),
        'IsCanDelete': bool(row.get('IsCanDelete')), 'IsSafeCode': bool(row.get('IsSafeCode')),
        'IsCanOddsGapSetting': False, 'IsViewSummaryReport': False, 'IsAllowSell': False,
        'IsCompanyHoldLeft': True, 'IsMaxLostMoneyEnabled': False, 'IsMaxLostMoneyLimited': False,
        'HoldSetting': row.get('HoldSetting'), 'HoldType': row.get('HoldType', 0),
        'OddsTypeName': row.get('OddsTypeName'), 'IsJointOdds': False, 'TradingBackendId': 0,
    }


# 真实取证（SettingSell/GetSettingSellData）的各类型 MarketCategory 清单，同类型游戏一致。
_SETTING_SELL_CATEGORIES = {
    1: [2011, 2012, 2014, 2002, 2003, 2001],
    2: [1011, 1012, 1014, 1015, 1125, 1126, 1127, 1128, 1129],
    3: [4011, 4012, 4018, 4019, 4014, 4201, 4002, 4310, 4320, 4330, 4340, 4350, 4360],
    4: [13001, 13002, 13010, 13011, 13021, 13030, 13037],
}


# 真实取证降赔率默认配置（SubCompanyOddsReduce）：Main 按盘口类、Details 按 ItemType/ItemValue。
_ODDS_REDUCE_SEED = json.loads('{"3":{"Main":[{"MarketCategoryId":4011,"HoldMoney":25555,"OddsReduce":0.03},{"MarketCategoryId":4012,"HoldMoney":88888,"OddsReduce":0.003}],"Details":[{"ItemType":1,"ItemValue":4360,"HoldMoney":10000,"OddsReduce":0.01},{"ItemType":1,"ItemValue":4350,"HoldMoney":10000,"OddsReduce":0.01},{"ItemType":1,"ItemValue":4340,"HoldMoney":10000,"OddsReduce":0.01},{"ItemType":1,"ItemValue":4330,"HoldMoney":10000,"OddsReduce":0.01},{"ItemType":1,"ItemValue":4320,"HoldMoney":10000,"OddsReduce":0.01},{"ItemType":1,"ItemValue":4310,"HoldMoney":10000,"OddsReduce":0.01},{"ItemType":1,"ItemValue":4201,"HoldMoney":88888,"OddsReduce":0.003},{"ItemType":1,"ItemValue":4019,"HoldMoney":100000,"OddsReduce":0.01},{"ItemType":1,"ItemValue":4018,"HoldMoney":100000,"OddsReduce":0.01},{"ItemType":1,"ItemValue":4014,"HoldMoney":88888,"OddsReduce":0.003},{"ItemType":2,"ItemValue":4006,"HoldMoney":88888,"OddsReduce":0.003},{"ItemType":2,"ItemValue":4003,"HoldMoney":88888,"OddsReduce":0.003},{"ItemType":2,"ItemValue":4002,"HoldMoney":88888,"OddsReduce":0.003},{"ItemType":2,"ItemValue":40124,"HoldMoney":88888,"OddsReduce":0.003},{"ItemType":2,"ItemValue":40123,"HoldMoney":88888,"OddsReduce":0.003},{"ItemType":2,"ItemValue":40122,"HoldMoney":88888,"OddsReduce":0.003},{"ItemType":2,"ItemValue":40121,"HoldMoney":88888,"OddsReduce":0.003},{"ItemType":2,"ItemValue":4081,"HoldMoney":25555,"OddsReduce":0.03},{"ItemType":2,"ItemValue":4071,"HoldMoney":25555,"OddsReduce":0.03},{"ItemType":2,"ItemValue":4061,"HoldMoney":25555,"OddsReduce":0.03},{"ItemType":2,"ItemValue":4051,"HoldMoney":25555,"OddsReduce":0.03},{"ItemType":2,"ItemValue":4041,"HoldMoney":25555,"OddsReduce":0.03},{"ItemType":2,"ItemValue":4031,"HoldMoney":25555,"OddsReduce":0.03},{"ItemType":2,"ItemValue":4021,"HoldMoney":25555,"OddsReduce":0.03},{"ItemType":2,"ItemValue":4011,"HoldMoney":25555,"OddsReduce":0.03},{"ItemType":1,"ItemValue":4002,"HoldMoney":0,"OddsReduce":0}],"IsEnabled":0,"SyncGameList":[{"GameId":2203,"GameName":"英国极速快乐彩","GameType":3}]},"4":{"Main":[{"MarketCategoryId":13001,"HoldMoney":5000,"OddsReduce":0.05},{"MarketCategoryId":13002,"HoldMoney":50000,"OddsReduce":0.001}],"Details":[{"ItemType":1,"ItemValue":13037,"HoldMoney":50000,"OddsReduce":0.01},{"ItemType":1,"ItemValue":13030,"HoldMoney":50000,"OddsReduce":0.01},{"ItemType":1,"ItemValue":13021,"HoldMoney":50000,"OddsReduce":0.001},{"ItemType":1,"ItemValue":13011,"HoldMoney":5000,"OddsReduce":1},{"ItemType":1,"ItemValue":13010,"HoldMoney":5000,"OddsReduce":0.5},{"ItemType":1,"ItemValue":13002,"HoldMoney":50000,"OddsReduce":0.001},{"ItemType":2,"ItemValue":13114,"HoldMoney":5000,"OddsReduce":0.05},{"ItemType":2,"ItemValue":13113,"HoldMoney":5000,"OddsReduce":0.05},{"ItemType":2,"ItemValue":13112,"HoldMoney":5000,"OddsReduce":0.05},{"ItemType":2,"ItemValue":13111,"HoldMoney":5000,"OddsReduce":0.05},{"ItemType":2,"ItemValue":13110,"HoldMoney":5000,"OddsReduce":0.05},{"ItemType":2,"ItemValue":13109,"HoldMoney":5000,"OddsReduce":0.05},{"ItemType":2,"ItemValue":13108,"HoldMoney":5000,"OddsReduce":0.05},{"ItemType":2,"ItemValue":13107,"HoldMoney":5000,"OddsReduce":0.05},{"ItemType":2,"ItemValue":13106,"HoldMoney":5000,"OddsReduce":0.05},{"ItemType":2,"ItemValue":13105,"HoldMoney":5000,"OddsReduce":0.05},{"ItemType":2,"ItemValue":13104,"HoldMoney":5000,"OddsReduce":0.05},{"ItemType":2,"ItemValue":13103,"HoldMoney":5000,"OddsReduce":0.05},{"ItemType":2,"ItemValue":13102,"HoldMoney":5000,"OddsReduce":0.05},{"ItemType":2,"ItemValue":13101,"HoldMoney":5000,"OddsReduce":0.05}],"IsEnabled":0,"SyncGameList":[{"GameId":2301,"GameName":"英国极速快三","GameType":4}]},"1":{"Main":[{"MarketCategoryId":2011,"HoldMoney":25555,"OddsReduce":0.03},{"MarketCategoryId":2012,"HoldMoney":88888,"OddsReduce":0.003}],"Details":[{"ItemType":1,"ItemValue":2001,"HoldMoney":5000,"OddsReduce":0.1},{"ItemType":1,"ItemValue":2002,"HoldMoney":88888,"OddsReduce":0.003},{"ItemType":1,"ItemValue":2003,"HoldMoney":88888,"OddsReduce":0.003},{"ItemType":1,"ItemValue":2014,"HoldMoney":88888,"OddsReduce":0.003},{"ItemType":2,"ItemValue":2011,"HoldMoney":25555,"OddsReduce":0.03},{"ItemType":2,"ItemValue":2021,"HoldMoney":25555,"OddsReduce":0.03},{"ItemType":2,"ItemValue":2031,"HoldMoney":25555,"OddsReduce":0.03},{"ItemType":2,"ItemValue":2041,"HoldMoney":25555,"OddsReduce":0.03},{"ItemType":2,"ItemValue":2051,"HoldMoney":25555,"OddsReduce":0.03},{"ItemType":2,"ItemValue":2061,"HoldMoney":25555,"OddsReduce":0.03},{"ItemType":2,"ItemValue":2071,"HoldMoney":25555,"OddsReduce":0.03},{"ItemType":2,"ItemValue":2081,"HoldMoney":25555,"OddsReduce":0.03},{"ItemType":2,"ItemValue":2091,"HoldMoney":25555,"OddsReduce":0.03},{"ItemType":2,"ItemValue":2101,"HoldMoney":25555,"OddsReduce":0.03},{"ItemType":2,"ItemValue":20121,"HoldMoney":88888,"OddsReduce":0.003},{"ItemType":2,"ItemValue":20122,"HoldMoney":88888,"OddsReduce":0.003}],"IsEnabled":0,"SyncGameList":[{"GameId":2002,"GameName":"英国极速赛车","GameType":1},{"GameId":2003,"GameName":"英国飞艇","GameType":1}]},"2":{"Main":[{"MarketCategoryId":1011,"HoldMoney":25555,"OddsReduce":0.3},{"MarketCategoryId":1012,"HoldMoney":88888,"OddsReduce":0.003}],"Details":[{"ItemType":1,"ItemValue":1129,"HoldMoney":9999,"OddsReduce":0.01},{"ItemType":1,"ItemValue":1128,"HoldMoney":9999,"OddsReduce":0.01},{"ItemType":1,"ItemValue":1127,"HoldMoney":9999,"OddsReduce":0.01},{"ItemType":1,"ItemValue":1126,"HoldMoney":9999,"OddsReduce":0.01},{"ItemType":1,"ItemValue":1125,"HoldMoney":9999,"OddsReduce":0.01},{"ItemType":1,"ItemValue":1015,"HoldMoney":9999,"OddsReduce":0.01},{"ItemType":1,"ItemValue":1014,"HoldMoney":88888,"OddsReduce":0.003},{"ItemType":2,"ItemValue":1003,"HoldMoney":88888,"OddsReduce":0.003},{"ItemType":2,"ItemValue":1002,"HoldMoney":88888,"OddsReduce":0.003},{"ItemType":2,"ItemValue":10122,"HoldMoney":88888,"OddsReduce":0.003},{"ItemType":2,"ItemValue":10121,"HoldMoney":88888,"OddsReduce":0.003},{"ItemType":2,"ItemValue":1051,"HoldMoney":25555,"OddsReduce":0.3},{"ItemType":2,"ItemValue":1041,"HoldMoney":25555,"OddsReduce":0.3},{"ItemType":2,"ItemValue":1031,"HoldMoney":25555,"OddsReduce":0.3},{"ItemType":2,"ItemValue":1021,"HoldMoney":25555,"OddsReduce":0.3},{"ItemType":2,"ItemValue":1011,"HoldMoney":25555,"OddsReduce":0.3}],"IsEnabled":0,"SyncGameList":[{"GameId":2103,"GameName":"英国极速时时彩","GameType":2}]}}')


_PSI_SEED = None


def _psi_seed_rows():
    global _PSI_SEED
    if _PSI_SEED is None:
        try:
            _PSI_SEED = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'seed_personal_setting_info.json'), encoding='utf-8'))
        except Exception:
            _PSI_SEED = {}
    return _PSI_SEED


def api_agent_personal_setting_info(query, game_id=None):
    """代理端个人设置信息。真实 schema 按游戏类型取证（2001/2102/2202/2300 证据在手）：
    静态部分（限红/退水矩阵 LimitWaters）按类型种子，动态部分（账号/层级/额度/状态/占成）
    用当前登录账号实时值覆盖。"""
    # Personal info must not fall back to an unrelated pending account.
    row = session_account_row(_query_value(query or {}, '_local_memberid', ''), 'agent')
    if not row:
        return _operator_denied()
    _gid = int(game_id or GAME_ID)
    tp = str(int((GAME_CONFIGS.get(_gid) or {}).get('GameType') or 1))
    seed = _psi_seed_rows().get(tp) or _psi_seed_rows().get('1') or {}
    data = json.loads(json.dumps(seed))
    st = _account_chain_status(row)
    data['MemberLevel'] = int(row.get('MemberLevel') or 0)
    data['Account'] = row.get('CustomAccount') or row.get('Account') or ''
    data['Nickname'] = row.get('Nickname') or row.get('OperatorName') or ''
    data['Credit'] = float(row.get('Credit') or 0)
    data['TotalHoldRate'] = float(row.get('TotalHoldRate') or 0)
    data['Status'] = '正常' if not (st['disabled'] or st['locked']) else '异常'
    data['IsMultipleBet'] = bool(row.get('IsMultipleBet', True))
    data['GameType'] = int(tp)
    data['MarketTypeSubFlag'] = tp in ('1', '3')
    return resp(data)


def _admin_2001_auto_reduce_fixture(subcompany_id):
    # Synthetic selector entries and neutral display values, not a saved odds policy.
    companies = [{'MemberId': 1, 'Account': '公司后台'},
                 {'MemberId': 2, 'Account': '示例一级代理'}]
    selected = next((row['MemberId'] for row in companies if str(row['MemberId']) == str(subcompany_id)), 1)
    return resp({
        'SubCompanyId': selected,
        'SubCompanys': companies,
        'TypeDatas': [{
            'TypeId': 1,
            'StatusRate': {'SettingStatus': 0, 'RelativeDropMultiple': 0},
            'Details': [{'TypeId': 1, 'NumOfPeriod': period, 'MissOutOddsReduce': 0, 'RepeatOddsReduce': 0}
                        for period in range(1, 26)],
        }],
        'Details': [], 'Main': [], 'SettingOddsAutoReduce': [],
    })


def _admin_2001_odds_reduce_archive():
    fp = os.path.join(BASE, '..', 'daxin-frontend', 'mock', 'data',
                      'SettingOddsReduce', 'GetSettingOddsReduce.json')
    payload = _load_json(fp, {})
    data = payload.get('Data') if isinstance(payload, dict) else None
    if not isinstance(data, dict) or 'SubCompanyId' not in data:
        return None
    return json.loads(json.dumps(data, ensure_ascii=False))


def _admin_2001_odds_reduce_fixture(subcompany_id):
    # The company sample is the only archived object. Another listed id is selected
    # the same way as auto-reduce: return that id, and do not copy the company's
    # saved rows. An id outside the directory falls back to the company sample.
    archive = _admin_2001_odds_reduce_archive()
    if archive is None:
        return None
    companies = archive.get('SubCompanys') or []
    company_id = archive.get('SubCompanyId')
    selected = next((row.get('MemberId') for row in companies
                     if isinstance(row, dict) and str(row.get('MemberId')) == str(subcompany_id)), None)
    if selected is None or str(selected) == str(company_id):
        return resp(archive)
    return resp({
        'SubCompanyId': selected,
        'SubCompanys': json.loads(json.dumps(companies, ensure_ascii=False)),
        'Main': [],
        'Details': [],
        'IsRelativeDrop': False,
        'RelativeDropMultiple': 0,
        'SyncGameList': [],
    })


def _admin_2001_odds_company_fixture(query, *, configured):
    """Read-only dialog fixture: archived selections vs. unselected local level-2 rows."""
    archive = _admin_2001_odds_reduce_archive()
    if archive is None:
        return None
    selected = archive.get('SubCompanys') or []
    excluded = {str(archive['SubCompanyId'])}
    if configured:
        source = selected
    else:
        excluded.update(str(row['MemberId']) for row in selected)
        # Avoid _agent_account_rows(): it can seed the state file on a read.
        source = (row for row in state_snapshot().get('agent_accounts') or []
                  if str(row.get('MemberLevel')) == '2')
    keyword = str(_query_value(query, 'keyword', '') or '').strip().casefold()
    rows = []
    for row in source:
        mid = row.get('MemberId')
        account = row.get('CustomAccount') or row.get('Account')
        if not mid or str(mid) in excluded or not account or keyword not in account.casefold():
            continue
        excluded.add(str(mid))
        rows.append({'MemberId': mid, 'Account': account})
    page = _query_int(query, 'pageindex', 1)
    size = _query_int(query, 'pagesize', 30)
    start = (page - 1) * size
    return resp({'Company': rows[start:start + size], 'RecordCount': len(rows),
                 'PageIndex': page, 'PageSize': size})


def api_subcompany_odds_reduce(query, game_id=None):
    """降赔率设置。真实 schema：{Main:[{MarketCategoryId,HoldMoney,OddsReduce}],
    Details:[{ItemType,ItemValue,HoldMoney,OddsReduce}]}。默认种子为真实取证值，state 可覆盖。"""
    _gid = int(game_id or GAME_ID)
    tp = str(int((GAME_CONFIGS.get(_gid) or {}).get('GameType') or 1))
    base = _ODDS_REDUCE_SEED.get(tp) or _ODDS_REDUCE_SEED['1']
    st = _state()
    saved = ((st.get('odds_reduce') or {}).get(str(_gid)) or {})
    main = saved.get('Main') or base['Main']
    details = saved.get('Details') or base['Details']
    # SyncGameList=同类型其他游戏（真实证据含 GameId/GameName/GameType），IsEnabled 默认 0。
    tp_int = int((GAME_CONFIGS.get(_gid) or {}).get('GameType') or 1)
    sync = [{'GameId': g, 'GameName': (GAME_CONFIGS.get(g) or {}).get('GameName') or '',
             'GameType': tp_int}
            for g in sorted(GAME_CONFIGS)
            if int((GAME_CONFIGS.get(g) or {}).get('GameType') or 0) == tp_int and g != _gid]
    return resp({'Main': json.loads(json.dumps(main)), 'Details': json.loads(json.dumps(details)),
                 'IsEnabled': int(saved.get('IsEnabled') or 0), 'SyncGameList': sync})


def api_update_subcompany_odds_reduce(body, gid):
    tp = GAME_CONFIGS[gid]['GameType']
    base = _ODDS_REDUCE_SEED[str(tp)]
    try:
        payload = json.loads(_case_value(body, 'Data'))
        enabled = str(payload['IsEnabled'])
        sync = payload.get('SyncGameIds', [])
        if enabled not in ('0', '1') or not isinstance(sync, list):
            raise ValueError
        targets = {gid, *(int(str(g)) for g in sync)}
        if any(GAME_CONFIGS.get(g, {}).get('GameType') != tp for g in targets):
            raise ValueError

        saved = {'IsEnabled': int(enabled)}
        for section, keys in (('Main', ('MarketCategoryId',)), ('Details', ('ItemType', 'ItemValue'))):
            allowed = {tuple(row[key] for key in keys) for row in base[section]}
            updates = {}
            if not isinstance(payload[section], list):
                raise ValueError
            for row in payload[section]:
                row_id = tuple(int(str(row[key])) for key in keys)
                hold_money = float(row['HoldMoney'])
                odds_reduce = float(row['OddsReduce'])
                if (row_id not in allowed or row_id in updates or
                        not all(math.isfinite(v) and v >= 0 for v in (hold_money, odds_reduce))):
                    raise ValueError
                updates[row_id] = {'HoldMoney': hold_money, 'OddsReduce': odds_reduce}
            saved[section] = updates
    except (AttributeError, KeyError, OverflowError, TypeError, ValueError):
        return {'Status': 2, 'Data': '自动跳水设置参数错误'}

    with _lock:
        st = _state()
        configs = st.setdefault('odds_reduce', {})
        for game in targets:
            config = configs.setdefault(str(game), {})
            config['IsEnabled'] = saved['IsEnabled']
            for section, keys in (('Main', ('MarketCategoryId',)), ('Details', ('ItemType', 'ItemValue'))):
                config[section] = [
                    dict(row, **saved[section].get(tuple(row[key] for key in keys), {}))
                    for row in (config.get(section) or base[section])
                ]
        _save_json(STATE_FILE, st)
    return resp(None)


def api_setting_sell_data(query, game_id=None):
    """补货设置数据。真实 schema：{SettingSellData:[{MarketCategoryId,SettingValue,SellType}]}。
    分类清单按游戏类型取证固定；SettingValue/SellType 读 state 可配，默认 0/1。"""
    _gid = int(game_id or GAME_ID)
    tp = int((GAME_CONFIGS.get(_gid) or {}).get('GameType') or 1)
    cats = _SETTING_SELL_CATEGORIES.get(tp) or _SETTING_SELL_CATEGORIES[1]
    st = _state()
    saved = ((st.get('setting_sell') or {}).get(str(int(game_id or GAME_ID))) or {})
    rows = []
    for cid in cats:
        row = dict(saved.get(str(cid)) or {})
        rows.append({
            'MarketCategoryId': cid,
            'SettingValue': float(row.get('SettingValue') or 0),
            'SellType': int(row.get('SellType') or 1),
        })
    return resp({'SettingSellData': rows})


def api_games_hold_money(query):
    """各游戏占成金额映射。真实 schema：17 个游戏 id 字符串键（含本地未运营游戏，金额为 0）。"""
    keys = ['2001', '2002', '2003', '2102', '2103', '2202', '2203', '2300', '2301',
            '2401', '2402', '2007', '2008', '2106', '2107', '2108', '2109']
    return resp({k: 0 for k in keys})


def api_agent_lower_member_count(query, admin=False):
    # Count descendants within the same branch as the account list.
    _, rows, viewer_level, _ = _account_branch(query, admin)
    names = {2: '一级代理', 3: '二级代理', 4: '三级代理', 5: '四级代理', 6: '五级代理', 7: '六级代理',
             8: '七级代理', 9: '八级代理', 10: '九级代理', 11: '会员'}
    counts = {}
    for x in rows:
        try: lv = int(x.get('MemberLevel') or 0)
        except Exception: lv = 0
        if lv in names:
            counts[lv] = counts.get(lv, 0) + 1
    return resp({
        # 真实 schema 含 CurrentMemberLevel（当前登录账号层级）。
        'CurrentMemberLevel': viewer_level,
        'MemberCountList': [{'Level': lv, 'LevelName': names[lv], 'MemberCount': counts.get(lv, 0)}
                            for lv in sorted(names) if lv > viewer_level],
        'OnlineMemberCount': 0, 'OnlineMiddlemanCount': 0,
        'OnlineMaxMemberCount': 0, 'OnlineMaxMiddlemanCount': 0,
    })


def api_agent_account_list(query, admin=False):
    # 真实浏览器账户列表初始加载就是不带参数的裸调，返回当前代理的直接下级；
    # 早期“裸调回退静态 zzk 演示证据”导致列表页与动态账户体系完全脱节，已确认是错误口径。
    accounts, branch, viewer_level, parent_id = _account_branch(query, admin)
    default_level = viewer_level + 1
    try: level = int(_query_value(query, 'MemberLevel', _query_value(query, 'memberlevel', default_level)) or default_level)
    except (ValueError, TypeError): level = default_level
    rows = [x for x in branch if int(x.get('MemberLevel') or 0) == level]
    try: status = int(_query_value(query, 'status', '1') or 1)
    except Exception: status = 1
    if status == 1:
        rows = [x for x in rows if not x.get('IsDisabled') and not x.get('IsPaused') and not x.get('IsLocked') and not x.get('IsMaxLostMoneyLimited')]
    elif status == 2:
        rows = [x for x in rows if x.get('IsPaused')]
    elif status == 3:
        rows = [x for x in rows if x.get('IsDisabled')]
    elif status == 4:
        rows = [x for x in rows if x.get('IsLocked')]
    account = str(_query_value(query, 'account', '') or '').strip().lower()
    if account:
        rows = [x for x in rows if account in str(x.get('Account') or '').lower() or account in str(x.get('Nickname') or '').lower()]
    rows = _wallet_overlay_rows(rows)
    try: page_size = max(1, int(_query_value(query, 'pageSize', '30') or 30))
    except Exception: page_size = 30
    try: page_index = max(1, int(_query_value(query, 'pageIndex', '1') or 1))
    except Exception: page_index = 1
    start = (page_index - 1) * page_size
    total_balance = round(sum(float(x.get('Balance') or 0) for x in rows), 6)
    page = rows[start:start + page_size]
    # Count every descendant once for the displayed ancestor, before paging children.
    counts = {int(r['MemberId']): {} for r in page}
    if level < 11 and counts:
        for child in branch:
            child_level = int(child['MemberLevel'])
            parent = child
            while int(parent['MemberLevel']) > level:
                previous = parent
                parent = accounts.get(int(previous.get('ParentId') or 0))
                if not parent or int(parent['MemberLevel']) >= int(previous['MemberLevel']):
                    break
                bucket = counts.get(int(parent['MemberId']))
                if bucket is not None:
                    bucket[child_level] = bucket.get(child_level, 0) + 1
                    break
    return resp({
        'SearchModel': {'MemberLevel': level, 'ParentId': parent_id, 'Status': status, 'MoneyType': 0, 'MemberType': 0,
                         'Account': account or None, 'RecordCount': len(rows), 'PageIndex': page_index, 'PageSize': page_size},
        'MemberList': [_agent_member_list_row(x, accounts, viewer_level, counts[int(x['MemberId'])]) for x in page],
        'BalanceGroupSummary': [{'BalanceGroup': 1, 'BalanceGroupName': '高频彩', 'TotalBalance': total_balance}],
        'CompetitionSummary': None, 'IsSupportMiddleSell': True, 'IsSupportFollowBet': True,
        'IsSupportWayBet': True, 'IsOnlySevenStarGame': None, 'IsEnableMaxLostLimit': True,
        'MaxMemberLevel': max([int(x['MemberLevel']) for x in branch] + [level]),
        'MemberLevelLimit': 10,
    })


def _agent_member_setting_template():
    fp = os.path.join(BASE, '..', 'daxin-agent', 'mock', 'data', 'Member', 'GetMemberSetting.json')
    x = _load_json(fp, {})
    return json.loads(json.dumps(x.get('Data') or {}, ensure_ascii=False))


def api_agent_member_setting(query, admin=False):
    data = _agent_member_setting_template()
    try: mid = int(_query_value(query, 'memberid', _query_value(query, 'MemberId', '0')) or 0)
    except Exception: mid = 0
    scope = {'_local_memberid': query.get('_local_memberid', '')}
    accounts, branch, _, _ = _account_branch(scope, admin, include_viewer=True)
    by_id = {int(x['MemberId']): x for x in branch}
    row = by_id.get(mid) if mid else None
    if mid and not row:
        return {'Status': 2, 'Data': '账户不在当前分支'}
    if row:
        data['Account'] = row.get('Account')
        data['Nickname'] = row.get('Nickname')
        data['AccountMemo'] = row.get('AccountMemo') or ''
        data['MoneyType'] = row.get('MoneyType', 1)
        data['IsOverLevelSaveDraw'] = bool(row.get('IsOverLevelSaveDraw'))
        bgs = data.get('BalanceGroupSetting') or [_agent_balance_group()]
        if bgs:
            credit_member = int(row.get('MoneyType') or 1) == 1 and int(row.get('MemberLevel') or 0) == 11
            pending = {}
            if credit_member:
                if _go_credit_setting_required(row):
                    pending = _go_credit_setting(row)
                    if pending is None:
                        return {'Status': 2, 'Data': '无法读取 Go 次日信用额度设置'}
                else:
                    enabled = row.get('IsNextDayAmountEnabled') is True
                    pending = {'IsNextDayAmountEnabled': enabled, 'NextDayAmount': row.get('NextDayAmount') if enabled else None}
            parent = accounts.get(int(row.get('ParentId') or 0), {})
            if 'Amount' in pending:
                parent = _wallet_overlay_rows([parent])[0] or {}
            else:
                overlaid = _wallet_overlay_rows([row, parent])
                row, parent = overlaid[0], overlaid[1] or {}
            bgs[0]['Amount'] = float(row.get('Amount') or 0)
            bgs[0]['Balance'] = float(row.get('Balance') or 0)
            bgs[0]['ParentAmount'] = float(parent.get('Amount') or 0)
            bgs[0]['ParentBalance'] = float(parent.get('Balance') or 0)
            bgs[0].update(pending)
        data['BalanceGroupSetting'] = bgs
        data['HoldSetting'] = row.get('HoldSetting') or _agent_hold_setting()
    else:
        data['Account'] = None; data['Nickname'] = None; data['AccountMemo'] = None
        # 新增表单的上级可用额度必须按动态父级计算。type1 模板新增时直接用
        # BalanceGroupSetting[0].Balance 作为 Amount 的 max；静态 mock 是编辑态证据，
        # 若不修正会把新增额度上限锁成 0。Parent* 口径为本地按表单语义推断。
        parent_id = _query_value(query, 'ParentId', '') or _query_value(query, 'parent_id', '')
        if not parent_id or str(parent_id) == '0':
            parent_id = _query_value(query, '_local_memberid', 4327465)
        try:
            parent = by_id.get(int(parent_id or 0), {})
        except (TypeError, ValueError):
            return {'Status': 2, 'Data': '上级账户无效'}
        bgs = data.get('BalanceGroupSetting') or []
        (parent,) = _wallet_overlay_rows([parent])
        parent = parent or {}
        if bgs:
            bgs[0]['Amount'] = 0
            bgs[0]['Balance'] = float(parent.get('Balance') or 0)
            bgs[0]['ParentAmount'] = float(parent.get('Amount') or 0)
            bgs[0]['ParentBalance'] = float(parent.get('Balance') or 0)
        data['BalanceGroupSetting'] = bgs
    return resp(data)


def _agent_parse_data(body):
    payload, err = _json_data_payload(body)
    if err or not isinstance(payload, dict):
        return None, '参数错误'
    return payload, None


def _agent_config_target_allowed(query, target):
    try:
        viewer = int(_query_value(query, '_local_memberid', 0) or 0)
        target = int(target or 0)
    except (TypeError, ValueError, OverflowError):
        return False
    if viewer <= 0 or target <= 0 or viewer == target:
        return False
    _, branch, level, _ = _account_branch({'_local_memberid': viewer})
    return 1 <= level <= 10 and any(int(row['MemberId']) == target for row in branch)


def api_agent_create_member(body, query=None):
    payload, err = _agent_parse_data(body)
    if err: return {'Status': 2, 'Data': err}
    try: account, pwd = _split_secret_info(payload.get('Info'), 2)
    except Exception: return {'Status': 2, 'Data': '加密参数错误'}
    account = str(account or '').strip()
    if not account or len(account) > 12: return {'Status': 2, 'Data': '账号格式错误'}
    rows = _agent_account_rows()
    if any(account.lower() in (str(x.get('Account') or '').lower(), str(x.get('CustomAccount') or '').lower()) for x in rows):
        return {'Status': 2, 'Data': '账号已存在'}
    try: level = int(payload.get('MemberLevel') or 0)
    except Exception: level = 0
    if level < 3 or level > 11: return {'Status': 2, 'Data': '级别错误'}
    amount_ok, amount = _strict_config_int((payload.get('BalanceGroupSetting') or [{}])[0].get('Amount') if (payload.get('BalanceGroupSetting') or [{}])[0].get('Amount') not in (None, '') else payload.get('Amount') or 0)
    if not amount_ok or amount < 0:
        return {'Status': 2, 'Data': '额度格式错误'}
    mid = max([int(x.get('MemberId') or 0) for x in rows] + [4329962]) + 1
    now = time.strftime('%Y-%m-%d %H:%M:%S')
    try:
        viewer_id = int(_query_value(query or {}, '_local_memberid', 4327465))
        parent_id = int(payload.get('ParentId') or 0) or viewer_id
    except (TypeError, ValueError):
        return {'Status': 2, 'Data': '上级账户无效'}
    _, branch, _, _ = _account_branch({'_local_memberid': viewer_id}, include_viewer=True)
    parent_row = next((r for r in branch if int(r['MemberId']) == parent_id), None)
    if not parent_row or not 2 <= int(parent_row['MemberLevel']) < level:
        return {'Status': 2, 'Data': '上级账户无效'}
    parent_level = int(parent_row['MemberLevel'])
    try: money_type = int(payload.get('MoneyType') or 1)
    except Exception: money_type = 1
    total_ok, total_hold = _strict_config_number(_create_total_hold_rate(payload), allow_blank=True)
    if not total_ok or total_hold < 0 or total_hold > 100:
        return {'Status': 2, 'Data': '占成格式错误'}
    attempted, sync_ok, sync_err, go_data = _go_account_create_sync(payload, parent_row, account, pwd, amount, money_type)
    if attempted and not sync_ok:
        return {'Status': 2, 'Data': u'开户写穿 Go 失败，本地未保存：%s' % sync_err}
    row = {
        'MemberId': mid, 'ParentId': parent_id, 'ParentLevel': parent_level, 'MoneyType': money_type,
        'Account': account, 'CustomAccount': '', 'IsCustomAccount': False,
        'Nickname': str(payload.get('Nickname') or ''), 'AccountMemo': str(payload.get('AccountMemo') or ''),
        'MemberLevel': level, 'Amount': amount, 'Balance': amount, 'TotalHoldRate': total_hold,
        'HoldSetting': payload.get('HoldSetting') or _agent_hold_setting(),
        'IsMultipleBet': str(payload.get('IsMultipleBet')).lower() in ('1', 'true') or payload.get('IsMultipleBet') is True,
        'IsDisabled': False, 'IsPaused': False, 'IsLocked': False, 'IsOnline': False,
        'IsBindingIp': False, 'IsBindingOtp': False, 'IsSafeCode': False,
        'IsCanDelete': True, 'IsCanSaveDraw': money_type == 2,
        'IsOverLevelSaveDraw': str(payload.get('IsOverLevelSaveDraw')).lower() in ('1', 'true') or payload.get('IsOverLevelSaveDraw') is True,
        'ReturnWaterDone': False, 'OtpDone': False, 'CustomDone': False, 'AgreementDone': False,
        'PasswordHash': _hash_local_password(pwd), 'CreatedTime': now, 'UpdatedTime': now,
    }
    if go_data:
        row['GoMemberId'] = int(go_data.get('memberId') or 0)
        row['GoParentId'] = int(go_data.get('parentMemberId') or 0)
    rows.append(row)
    if amount:
        # 真实树快照证明额度划拨会扣上级剩余额度：zzk688 2500-直属下线700=1800；
        # dx84985991 200-下级100=100。sim 本地缓存也必须同步这条双记账语义。
        for x in rows:
            if int(x.get('MemberId') or 0) == parent_id:
                try:
                    x['Balance'] = round(float(x.get('Balance') or 0) - float(amount), 6)
                    x['UpdatedTime'] = now
                except Exception:
                    pass
                break
    _agent_account_save(rows)
    actor = _agent_manage_actor(query)
    desc = u'新增会员' if level == 11 else u'新增代理'
    _append_member_manage_log(mid, desc, u'--', u'新建(名称:%s)' % (row.get('Nickname') or ''), operator=actor)
    # 真实 2026-12-09 Level11 开户证据：开户同时按游戏写占成比例日志。
    hold_rows = row.get('HoldSetting') if isinstance(row.get('HoldSetting'), list) else []
    hold_map = {}
    for item in hold_rows:
        try:
            hold_map[int(item.get('GameId') or 0)] = item.get('HoldRate')
        except Exception:
            pass
    for gid in sorted(GAME_CONFIGS):
        rate = hold_map.get(gid, 0)
        _append_member_manage_log(mid, u'修改占成设定 - [%s] 占成比例' % GAME_CONFIGS[gid]['GameName'],
                                  '', u'%s%%' % rate, game_id=gid, operator=actor)
    return {'Status': 1, 'Data': str(mid)}


def api_agent_update_member_setting(body, query=None):
    payload, err = _agent_parse_data(body)
    if err: return {'Status': 2, 'Data': err}
    if query is not None and not _agent_config_target_allowed(query, payload.get('MemberId')):
        return {'Status': 2, 'Data': '账户不在当前分支'}
    row = _agent_account_find(payload.get('MemberId'))
    if not row: return {'Status': 2, 'Data': '账号不存在'}
    before = json.loads(json.dumps(row, ensure_ascii=False))
    password_changed = False
    plain_password = ''
    info = payload.get('Info')
    if info not in (None, ''):
        try: mid_s, pwd = _split_secret_info(info, 2)
        except Exception: return {'Status': 2, 'Data': '加密参数错误'}
        if int(mid_s) != int(row.get('MemberId')): return {'Status': 2, 'Data': '加密参数错误'}
        if pwd:
            row['PasswordHash'] = _hash_local_password(pwd)
            password_changed = True
            plain_password = pwd
    row['Nickname'] = str(payload.get('Nickname') or row.get('Nickname') or '')
    row['AccountMemo'] = str(payload.get('AccountMemo') or row.get('AccountMemo') or '')
    if 'IsOverLevelSaveDraw' in payload:
        row['IsOverLevelSaveDraw'] = str(payload.get('IsOverLevelSaveDraw')).lower() in ('1', 'true') or payload.get('IsOverLevelSaveDraw') is True
    if 'IsMultipleBet' in payload:
        row['IsMultipleBet'] = str(payload.get('IsMultipleBet')).lower() in ('1', 'true') or payload.get('IsMultipleBet') is True
    bgs = payload.get('BalanceGroupSetting') or []
    if not isinstance(bgs, list) or (bgs and not isinstance(bgs[0], dict)):
        return {'Status': 2, 'Data': '额度格式错误'}
    group = bgs[0] if bgs else {}
    pending_enabled = group.get('IsNextDayAmountEnabled')
    pending_amount = group.get('NextDayAmount')
    pending_requested = pending_enabled is not None or pending_amount not in (None, '')
    pending_go = False
    if pending_requested:
        if int(row.get('MoneyType') or 1) != 1 or int(row.get('MemberLevel') or 0) != 11:
            return {'Status': 2, 'Data': '仅信用会员支持次日额度'}
        if type(pending_enabled) is not bool:
            return {'Status': 2, 'Data': '次日信用额度开关格式错误'}
        if pending_enabled:
            if (type(pending_amount) not in (int, str) or
                    not re.fullmatch(r'[0-9]{1,12}', str(pending_amount))):
                return {'Status': 2, 'Data': '次日信用额度格式错误'}
            pending_amount = int(pending_amount)
        else:
            pending_amount = None
        pending_go = _go_credit_setting_required(row)
    old_amount = _configured_credit(before, 0) if int(row.get('MoneyType') or 1) == 1 else before.get('Amount') or 0
    submitted_amount = None
    new_amount = old_amount
    if bgs:
        submitted_amount = group.get('Amount')
        if submitted_amount not in (None, ''):
            amount_ok, parsed_amount = _strict_config_int(submitted_amount)
            if not amount_ok or parsed_amount < 0:
                return {'Status': 2, 'Data': '额度格式错误'}
            new_amount = parsed_amount
            if int(row.get('MoneyType') or 1) == 1:
                row['Balance'] = round(float(row.get('Balance') or 0) + (new_amount - float(old_amount)), 6)
                if 'Credit' in row:
                    row['Credit'] = new_amount
            row['Amount'] = new_amount
        else:
            submitted_amount = None
    if pending_requested and not pending_go:
        if pending_enabled and (pending_amount >= float(new_amount) or
                                pending_amount < float(old_amount) - float(before.get('Balance') or 0)):
            return {'Status': 2, 'Data': '次日信用额度须为整数、不低于已用额度且小于当前信用额度'}
        row['IsNextDayAmountEnabled'] = pending_enabled
        row['NextDayAmount'] = pending_amount
        if pending_enabled:
            row['NextDayAmountDate'] = (_credit_shanghai_now().date() + datetime.timedelta(days=1)).isoformat()
        else:
            row.pop('NextDayAmountDate', None)
    if isinstance(payload.get('HoldSetting'), list):
        for x in payload.get('HoldSetting'):
            if not isinstance(x, dict):
                return {'Status': 2, 'Data': u'参数错误：占成项格式错误'}
            gid_ok, gid = _strict_config_int(x.get('GameId'))
            if not gid_ok or gid <= 0:
                return {'Status': 2, 'Data': u'参数错误：占成游戏号非法'}
            rate_ok, _rate = _strict_config_number(x.get('HoldRate'))
            if not rate_ok:
                return {'Status': 2, 'Data': u'参数错误：游戏 %s 占成率须为数值' % gid}
            ic_ok, _ic = _strict_config_number(x.get('InterceptHoldRate'), allow_blank=True)
            if not ic_ok:
                return {'Status': 2, 'Data': u'参数错误：游戏 %s 拦截占成率须为数值' % gid}
        row['HoldSetting'] = _merge_hold_setting(row.get('HoldSetting'), payload.get('HoldSetting'))
    fields = {}
    if password_changed:
        fields['password'] = plain_password
    if 'Nickname' in payload:
        fields['nickname'] = row.get('Nickname') or ''
    if 'AccountMemo' in payload:
        fields['memo'] = row.get('AccountMemo') or ''
    if 'IsMultipleBet' in payload:
        fields['isMultipleBet'] = bool(row.get('IsMultipleBet'))
    if 'IsOverLevelSaveDraw' in payload:
        fields['overLevelSaveDraw'] = bool(row.get('IsOverLevelSaveDraw'))
    if submitted_amount is not None:
        fields['credit'] = float(new_amount)
    if pending_go:
        fields.update(nextDayEnabled=pending_enabled, nextDayAmount=pending_amount)
    hold_rows = payload.get('HoldSetting') if isinstance(payload.get('HoldSetting'), list) else None
    attempted, sync_ok, sync_err, go_data = _go_account_update_sync(row, fields, hold_rows)
    if attempted and not sync_ok:
        return {'Status': 2, 'Data': u'账户写穿 Go 失败，本地未保存：%s' % sync_err}
    if pending_go:
        if not attempted or go_data.get('nextDayEnabled') is not pending_enabled:
            return {'Status': 2, 'Data': 'Go 未确认保存次日信用额度'}
        if submitted_amount is not None and go_data.get('creditChanged') is False:
            # An unchanged amount echoed from Go must not adjust a stale sim wallet.
            for key in ('Amount', 'Balance', 'Credit'):
                if key in before:
                    row[key] = before[key]
                else:
                    row.pop(key, None)
            submitted_amount = None
    if go_data and int(go_data.get('memberId') or 0) > 0:
        row['GoMemberId'] = int(go_data.get('memberId') or 0)
    row['UpdatedTime'] = time.strftime('%Y-%m-%d %H:%M:%S')
    rows = _agent_account_rows()
    replaced = False
    for i, x in enumerate(rows):
        if int(x.get('MemberId') or 0) == int(row.get('MemberId') or 0):
            rows[i] = row
            replaced = True
            break
    if replaced and submitted_amount is not None and int(row.get('MoneyType') or 1) == 1:
        delta = float(new_amount) - float(old_amount)
        if delta:
            for x in rows:
                if int(x.get('MemberId') or 0) == int(row.get('ParentId') or 0):
                    try:
                        x['Balance'] = round(float(x.get('Balance') or 0) - delta, 6)
                        x['UpdatedTime'] = row['UpdatedTime']
                    except Exception:
                        pass
                    break
    if not replaced:
        return {'Status': 2, 'Data': '账号不存在，本地未保存'}
    try:
        _agent_account_save(rows)
    except OSError:
        return {'Status': 2, 'Data': '无法保存本地账户设置'}
    mid = int(row.get('MemberId') or 0)
    if password_changed:
        _append_member_manage_log(mid, u'修改密码', u'原密码不展示', u'密码已重置')
    current_amount = _configured_credit(row, 0) if int(row.get('MoneyType') or 1) == 1 else row.get('Amount') or 0
    if float(old_amount) != float(current_amount):
        _append_member_manage_log(mid, u'修改会员额度', u'额度 %s' % _json_money(float(old_amount)),
                                  u'额度 %s' % _json_money(float(current_amount)))
    if before.get('Nickname') != row.get('Nickname'):
        _append_member_manage_log(mid, u'修改会员设置 - 名称变更(来自上级)',
                                  before.get('Nickname') or '', row.get('Nickname') or '')
    if before.get('AccountMemo') != row.get('AccountMemo') or before.get('HoldSetting') != row.get('HoldSetting'):
        _append_member_manage_log(mid, u'修改会员资料',
                                  before.get('AccountMemo') or '', row.get('AccountMemo') or '')
    return {'Status': 1, 'Data': None}


def _agent_returnwater_template():
    fp = os.path.join(BASE, '..', 'daxin-agent', 'mock', 'data', 'Member', 'GetMemberQuickLimitWater.json')
    x = _load_json(fp, {})
    data = json.loads(json.dumps(x.get('Data') or {}, ensure_ascii=False))
    # 非会员沿用原有多选默认值。
    for earn in data.get('EarnWaterHandicap') or []:
        earn['HandicapIds'] = list(earn['ParentHandicapIds'])
    return data


def _limit_water_markets(row, gid, group):
    """旧档可缺组号。显式分组不匹配时不能用作本组的值或约束。"""
    settings = (row or {}).get('LimitWaterSettings')
    saved = settings.get(str(gid)) if isinstance(settings, dict) else None
    if not isinstance(saved, dict):
        return {}
    if str(saved.get('BalanceGroup', group)) != str(group):
        return {}
    groups = {str(x['BalanceGroup']) for x in saved.get('EarnWaterHandicap') or []
              if isinstance(x, dict) and x.get('BalanceGroup') is not None}
    if groups and str(group) not in groups:
        return {}
    result = {}
    for item in saved.get('LimitWaterSetting') or []:
        if not isinstance(item, dict) or str(item.get('BalanceGroup', group)) != str(group):
            continue
        ok, market = _strict_config_int(item.get('MarketTypeId'))
        if ok and market > 0:
            result[market] = item
    return result


def _limit_water_cells(item):
    # 旧展示行和精简写入行可以并存，逐格采用写入值，0 是有效退水。
    cells = {}
    for field in ('WaterSettingList', 'WaterSetting'):
        for cell in item.get(field) or []:
            if not isinstance(cell, dict):
                continue
            ok, hid = _strict_config_int(cell.get('HandicapId'))
            if not ok or hid <= 0:
                continue
            merged = cells.setdefault(hid, {})
            merged.update({k: v for k, v in cell.items() if k != 'WaterRate' and v is not None})
            rate = cell.get('WaterRate')
            if rate not in (None, ''):
                merged['ReturnWaterRate'] = rate
    return cells


LIMIT_WATER_VIEW = '/g/Htmls/Account/account_returnwater.html'


def render_limit_water_view(data):
    """登录态普通行模板，首开和切换游戏重绘共用。保留公开文件及快捷行。"""
    page = data.decode('utf-8')
    head, marker, rest = page.partition('id="tpl_limitwater">')
    body, end, tail = rest.partition('</script>')
    if not marker or not end:
        return data
    for field, count in (('OneBetMax', 2), ('OneItemMax', 1)):
        bound = 'setting.Parent' + field
        attr = ' max="{{' + bound + '}}"'
        value = re.escape('{{setting.' + field + '}}') + r'(\s+)\{\{/if\}\}'
        if body.count(attr) != count:
            return data
        flag = bound + 'Unlimited'
        body = body.replace(attr, '{{if !' + flag + '}}' + attr + '{{/if}}')
        label = '{{if ' + flag + '}}<small>上级不限</small>{{/if}}'
        body, matches = re.subn(value, r'\g<0>\1' + label, body)
        if matches != 1:
            return data
    return (head + marker + body + end + tail).encode('utf-8')


def _agent_limit_water_rows(data, row, gid, *, agent_view=False):
    """按同游戏、组、玩法和盘口重建表单。只读直接父，不反写或裁剪存量。"""
    group = data['BalanceGroup']
    saved = _limit_water_markets(row, gid, group)
    parent = _agent_account_find(row['ParentId']) if row.get('ParentId') else None
    caps = _limit_water_markets(parent, gid, group)
    templates = {int(m['MarketTypeId']): m for m in data['LimitWaterSetting']}
    names = _limit_water_market_names_for_game(gid) if saved.keys() - templates.keys() else {}
    result = []
    # 沿用已保存玩法的顺序，追加模板中未提交的玩法。
    for market in dict.fromkeys([*saved, *templates]):
        template = templates.get(market, {})
        own = saved.get(market, {})
        cap = caps.get(market, {})
        item = dict(template, **own)
        item['MarketTypeId'] = market
        item.setdefault('MarketTypeName', names.get(market) or str(market))
        item.setdefault('MarketTypeSubName', '')
        item.setdefault('WaterRowSpanCount', 0)
        for field in ('OneBetMin', 'OneBetMax', 'OneItemMax'):
            bound = 'Parent' + field
            if agent_view:
                item.pop(bound + 'Unlimited', None)  # 展示标记只由直接父计算。
            limit = cap.get(field)
            valid, number = _strict_config_number(limit)
            if valid and (field == 'OneBetMin' or number > 0):
                item[bound] = limit
                if own.get(field) in (None, ''):
                    item[field] = limit
            else:
                # 直接父显式零额表示不限。子级初值仍取模板，缺失或无效的父值沿用原回退。
                if agent_view and valid and number == 0:
                    item[bound] = 0
                    item[bound + 'Unlimited'] = True
                else:
                    item[bound] = template.get(bound, item.get(bound))
                if own.get(field) in (None, ''):
                    item[field] = template.get(field)

        cells = _limit_water_cells(template)
        own_cells = _limit_water_cells(own)
        cap_cells = _limit_water_cells(cap)
        for hid in sorted(cells.keys() | own_cells.keys()):
            cell = cells.setdefault(hid, {})
            current = own_cells.get(hid, {})
            limit = cap_cells.get(hid, {}).get('ReturnWaterRate')
            has_parent_rate = _strict_config_number(limit)[0]
            if not has_parent_rate:
                limit = cell.get('ReturnWaterRateLimit', current.get('ReturnWaterRateLimit'))
            cell.update(current)
            cell.update(HandicapId=hid, MarketTypeId=market, ReturnWaterRateLimit=limit)
            cell.setdefault('MarketTypeName', '')
            if current.get('ReturnWaterRate') in (None, '') and has_parent_rate:
                cell['ReturnWaterRate'] = limit
        item['WaterSettingList'] = [cells[hid] for hid in sorted(cells)]
        result.append(item)
    return result


def api_agent_member_quick_limit_water(query, *, agent_view=False):
    data = _agent_returnwater_template()
    try: mid = int(_query_value(query, 'memberid', _query_value(query, 'MemberId', '0')) or 0)
    except Exception: mid = 0
    row = _agent_account_find(mid)
    if not row:
        # 2300/typeN 等静态目录保存了真实上游按游戏/参数返回的错误或数据结构。
        # 本地不认识的 MemberId 不能硬编账号错误，应回退给这些证据文件。
        return None
    data['MemberId'] = mid
    gid = game_id_from_sources(query)
    data['GameId'] = gid
    data['GameType'] = game_config(gid)['GameType']
    data['LimitWaterSetting'] = _agent_limit_water_rows(data, row, gid, agent_view=agent_view)
    if int(row.get('MemberLevel') or 0) == 11:
        hid, pool = _member_plate(row)
        if not _go_config_sync_blocked():
            data['PlateVersion'] = row.get('PlateVersion', 0)
        for earn in data['EarnWaterHandicap']:
            if earn.get('BalanceGroup') == 1:
                earn.update(HandicapIds=[hid], ParentHandicapIds=pool, IsMemberMultiHandicap=False)
    return resp(data)


def api_agent_limit_water_setting(query, *, agent_view=False):
    response = api_agent_member_quick_limit_water(query, agent_view=agent_view)
    if response is None:
        return {'Status': 2, 'Data': '账号不存在'}
    data = response['Data']
    mid, gid = data['MemberId'], data['GameId']
    result = {'MemberId': mid, 'GameId': gid, 'CompetitionId': 0,
              'LimitWaterSetting': data.get('LimitWaterSetting') or [],
              'EarnWaterHandicap': data.get('EarnWaterHandicap') or []}
    # changeGame 单独重绘 tpl_limitwater，缺少分组会整列跳过退水及其上限。
    if 'PlateVersion' in data:
        result['PlateVersion'] = data['PlateVersion']
    if agent_view:
        for key in ('BalanceGroup', 'WaterStep', 'IsCanNotModifyWater', 'GameType'):
            if key in data:
                result[key] = data[key]
    return resp(result)


def _limit_water_log_num(v):
    try:
        f = float(v)
        return str(int(f)) if f.is_integer() else str(f)
    except Exception:
        return str(v or '')


def _limit_water_log_value(item):
    if not isinstance(item, dict):
        return ''
    return u'单注下限[%s]\r\n单注上限[%s]\r\n单项上限[%s]\r\n' % (
        _limit_water_log_num(item.get('OneBetMin')),
        _limit_water_log_num(item.get('OneBetMax')),
        _limit_water_log_num(item.get('OneItemMax')))


def _limit_water_market_names():
    """MarketTypeId -> 真实管理日志使用的市场名。type1 证据齐全；未知类型回退 ID。"""
    out = {}
    for row in (_agent_returnwater_template().get('LimitWaterSetting') or []):
        try:
            mtid = int(row.get('MarketTypeId') or 0)
        except Exception:
            continue
        name = str(row.get('MarketTypeName') or '')
        sub = str(row.get('MarketTypeSubName') or '')
        if sub and sub not in name:
            name += sub
        out[mtid] = name or str(mtid)
    return out


def _limit_water_rate_text(v):
    try:
        f = float(v)
        s = str(int(f)) if f.is_integer() else str(f).rstrip('0').rstrip('.')
    except Exception:
        s = str(v or '')
    return s


def _limit_water_market_label(item, names):
    try:
        mtid = int((item or {}).get('MarketTypeId') or 0)
    except Exception:
        mtid = 0
    market = str((item or {}).get('MarketTypeName') or names.get(mtid) or mtid)
    sub = str((item or {}).get('MarketTypeSubName') or '')
    if sub and sub not in market:
        market += sub
    return market


def _limit_water_summary_value(payload, names, hid=1):
    parts = []
    for item in (payload or {}).get('LimitWaterSetting') or []:
        market = _limit_water_market_label(item, names)
        waters = item.get('WaterSetting') or item.get('WaterSettingList') or []
        chosen = None
        for w in waters:
            if str(w.get('HandicapId') or '') == str(hid):
                chosen = w; break
        if chosen is None and waters and hid == 1:
            chosen = waters[0]
        rate = _limit_water_rate_text((chosen or {}).get('WaterRate', (chosen or {}).get('ReturnWaterRate', '')))
        parts.append(u'%s[%s%%]' % (market, rate))
    return u'\r\n'.join(parts) + (u'\r\n' if parts else '')


def _append_limit_water_manage_logs(row, gid, payload, previous_payload, actor, state=None):
    names = _limit_water_market_names()
    old_rows = {}
    for old in ((previous_payload or {}).get('LimitWaterSetting') or []):
        try:
            old_rows[int(old.get('MarketTypeId') or 0)] = old
        except Exception:
            pass
    for item in payload.get('LimitWaterSetting') or []:
        try:
            mtid = int(item.get('MarketTypeId') or 0)
        except Exception:
            mtid = 0
        market = _limit_water_market_label(item, names)
        desc = u'修改投注限制 - [%s] %s' % (game_config(gid)['GameName'], market)
        before = _limit_water_log_value(old_rows.get(mtid)) if previous_payload else ''
        after = _limit_water_log_value(item)
        _append_member_manage_log(row.get('MemberId'), desc, before, after, game_id=gid, operator=actor, state=state)
    hid = row.get('HandicapId', 1) if int(row.get('MemberLevel') or 0) == 11 else 1
    before_water = _limit_water_summary_value(previous_payload, names, hid) if previous_payload else ''
    after_water = _limit_water_summary_value(payload, names, hid)
    _append_member_manage_log(row.get('MemberId'), u'修改退水设定 - [%s] %s盘' % (game_config(gid)['GameName'], _handicap_letter(hid)),
                              before_water, after_water, game_id=gid, operator=actor, state=state)


def _merge_limit_water_payload(previous_payload, payload):
    """按 MarketTypeId 合并退水载荷：提交的玩法整格替换，未提交的玩法保留。

    契约（与 Go 写入口一致）：玩法是合并粒度——sim 不再按游戏整体替换，
    否则第二次只提交部分玩法时未提交玩法会在 sim 侧消失而 Go 侧保留，形成静默分歧
    （RIZ-1370 owner-review-1）。玩法内水格须整盘（Go 端强制校验），故玩法级整格替换不产生格级分歧。
    """
    if not isinstance(previous_payload, dict):
        return payload
    prev_items = previous_payload.get('LimitWaterSetting')
    if not isinstance(prev_items, list) or not prev_items:
        return payload
    merged = dict(payload)
    new_items = payload.get('LimitWaterSetting') or []
    def _mtid(x):
        try:
            return int((x or {}).get('MarketTypeId') or 0)
        except Exception:
            return 0
    new_by_id = {}
    for item in new_items:
        if isinstance(item, dict):
            new_by_id[_mtid(item)] = item
    out = []
    used = set()
    for old in prev_items:
        key = _mtid(old)
        if key in new_by_id:
            out.append(new_by_id[key])
            used.add(key)
        else:
            out.append(old)
    for item in new_items:
        key = _mtid(item)
        if key not in used and key not in {_mtid(x) for x in out}:
            out.append(item)
    merged['LimitWaterSetting'] = out
    return merged


def _merge_hold_setting(previous_rows, submitted_rows):
    """按 GameId 合并占成设置：提交的游戏整项替换，未提交的游戏保留。

    契约（与 Go account_parent_hold 逐游戏版本语义一致）：游戏是合并粒度——
    sim 不再整体替换 HoldSetting，否则第二次只提交部分游戏时未提交游戏在 sim 侧
    回退 TotalHoldRate 而 Go 侧保留显式版本，形成静默分歧（RIZ-1370 owner-review-2）。
    """
    if not isinstance(submitted_rows, list):
        return previous_rows
    if not isinstance(previous_rows, list) or not previous_rows:
        return list(submitted_rows)
    def _gid(x):
        try:
            return int((x or {}).get('GameId') or 0)
        except Exception:
            return 0
    sub_by_id = {}
    for item in submitted_rows:
        if isinstance(item, dict):
            sub_by_id[_gid(item)] = item
    out = []
    for old in previous_rows:
        key = _gid(old)
        if key in sub_by_id:
            out.append(sub_by_id[key])
        else:
            out.append(old)
    existing = {_gid(x) for x in out}
    for item in submitted_rows:
        if isinstance(item, dict) and _gid(item) not in existing:
            out.append(item)
            existing.add(_gid(item))
    return out


def _prepare_member_plate(row, previous, payload):
    earns = payload.get('EarnWaterHandicap')
    if not isinstance(earns, list) or len(earns) != 1 or not isinstance(earns[0], dict):
        return None
    earn = earns[0]
    ids = earn.get('HandicapIds')
    _, pool = _member_plate(row)
    if str(earn.get('BalanceGroup', 1)) != '1' or not isinstance(ids, list) or len(ids) != 1:
        return None
    selected = _plate_ids(ids)
    if not selected or selected[0] not in pool or (
            'ParentHandicapIds' in earn and selected[0] not in _plate_ids(earn['ParentHandicapIds'])):
        return None
    hid = selected[0]
    earn.update(BalanceGroup=1, HandicapIds=[hid], ParentHandicapIds=pool, IsMemberMultiHandicap=False)
    old = {int(m['MarketTypeId']): m for m in (previous or {}).get('LimitWaterSetting') or []}
    seen = set()
    for market in payload['LimitWaterSetting']:
        mtid = int(market['MarketTypeId'])
        if mtid in seen:
            return None
        seen.add(mtid)
        # 浏览器只能改选中格。隐藏格只取本地旧档，Go 已有同格时以 Go 为准。
        cells = market['WaterSetting']
        incoming = {int(w['HandicapId']): w for w in cells}
        if len(incoming) != len(cells) or hid not in incoming or not set(incoming) <= set(range(1, 10)):
            return None
        chosen = incoming[hid]
        archived = old.get(mtid, {})
        prior = archived.get('WaterSetting') or archived.get('WaterSettingList') or []
        merged = {int(w['HandicapId']): w for w in prior}
        if len(merged) != len(prior):
            return None
        merged[hid] = {'HandicapId': hid, 'MarketTypeId': mtid,
                       'WaterRate': chosen.get('WaterRate', chosen.get('ReturnWaterRate'))}
        market.pop('WaterSettingList', None)
        market['WaterSetting'] = list(merged.values())
    return hid


def api_agent_update_member_limit_water(body, query=None):
    with _lock:
        try:
            if _go_config_sync_blocked():
                return _update_limit_water(body, query)
            # 管理、代理 sim 可在不同进程读写同一 state。锁独立文件，避免原子替换换掉锁。
            import fcntl
            with open(STATE_FILE + '.plate.lock', 'a') as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                return _update_limit_water(body, query)
        except OSError:
            return {'Status': 2, 'Data': '本地落盘失败，Go 可能已提交，请重试原请求'}


def _update_limit_water(body, query):
    payload, err = _agent_parse_data(body)
    if err: return {'Status': 2, 'Data': err}
    if query is not None and not _agent_config_target_allowed(query, payload.get('MemberId')):
        return {'Status': 2, 'Data': '账户不在当前分支'}
    row = _agent_account_find(payload.get('MemberId'))
    if not row: return {'Status': 2, 'Data': '账号不存在'}
    settings = payload.get('LimitWaterSetting')
    if not isinstance(settings, list) or not settings:
        return {'Status': 2, 'Data': '参数错误(UMLW16)'}
    for item in settings:
        if not isinstance(item, dict) or not isinstance(item.get('WaterSetting'), list) or not item.get('WaterSetting'):
            return {'Status': 2, 'Data': '参数错误(UMLW16)'}
        mtid_ok, mtid = _strict_config_int(item.get('MarketTypeId'))
        if not mtid_ok or mtid <= 0:
            return {'Status': 2, 'Data': u'参数错误：玩法号非法(UMLW16)'}
        for field in ('OneBetMin', 'OneBetMax', 'OneItemMax'):
            ok, _num = _strict_config_number(item.get(field), allow_blank=True)
            if not ok:
                return {'Status': 2, 'Data': u'参数错误：玩法 %s 限额须为数值(UMLW16)' % mtid}
        for w in item.get('WaterSetting'):
            if not isinstance(w, dict):
                return {'Status': 2, 'Data': '参数错误(UMLW16)'}
            rate = w.get('WaterRate', w.get('ReturnWaterRate'))
            rate_ok, _rn = _strict_config_number(rate)
            hid_ok, hid = _strict_config_int(w.get('HandicapId'))
            if not rate_ok:
                return {'Status': 2, 'Data': u'参数错误：盘口 %s 退水率须为数值(UMLW16)' % w.get('HandicapId')}
            if not hid_ok or hid <= 0:
                return {'Status': 2, 'Data': u'参数错误：退水盘口号非法(UMLW16)'}
    gid = int(payload.get('GameId') or GAME_ID)
    if gid not in GAME_CONFIGS: return {'Status': 2, 'Data': '参数错误(UMLW16)'}
    previous_payload = None
    if isinstance(row.get('LimitWaterSettings'), dict) and str(gid) in row.get('LimitWaterSettings'):
        previous_payload = row['LimitWaterSettings'][str(gid)]
    hid = None
    if int(row.get('MemberLevel') or 0) == 11:
        submission = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
        pending = row.get('PlateConfirmation')
        if pending:
            if _go_config_sync_blocked() or not _plate_post(pending, confirm=True)[0]:
                return {'Status': 2, 'Data': '上次盘口保存待确认'}
            row.pop('PlateConfirmation')
            _agent_account_replace(row)
            if row.get('PlateSubmission') == submission:
                return {'Status': 1, 'Data': None}
        if 'PlateVersion' in payload and payload['PlateVersion'] != row.get('PlateVersion', 0):
            return {'Status': 2, 'Data': '盘口已变更，请刷新'}
        try:
            hid = _prepare_member_plate(row, previous_payload, payload)
        except (KeyError, TypeError, ValueError, OverflowError, AttributeError):
            return {'Status': 2, 'Data': '旧档或提交盘口格式错误'}
        if not hid:
            return {'Status': 2, 'Data': '高频彩会员须指定一个有效盘口及对应退水格(UMLW16)'}
    operator = {}
    if hid and query is not None:
        operator = _agent_account_find(_query_value(query, '_local_memberid', 0))
        if not operator or not operator.get('Account'):
            return {'Status': 2, 'Data': '操作员映射缺失'}
    attempted, sync_ok, sync_err = _go_limit_water_sync(
        payload.get('MemberId'), gid, payload, row if hid else None, operator)
    if attempted and not sync_ok:
        return {'Status': 2, 'Data': u'退水限额写穿 Go 失败，本地未保存，请核对或重试原请求：%s' % sync_err}
    row.setdefault('LimitWaterSettings', {})[str(gid)] = _merge_limit_water_payload(previous_payload, payload)
    if hid:
        row['HandicapId'] = hid
        row['ParentHandicapIds'] = payload['EarnWaterHandicap'][0]['ParentHandicapIds']
        for saved in row['LimitWaterSettings'].values():
            if not isinstance(saved, dict):
                continue
            for earn in saved.get('EarnWaterHandicap') or []:
                if isinstance(earn, dict) and str(earn.get('BalanceGroup', 1)) == '1':
                    earn['HandicapIds'] = [hid]
    row['ReturnWaterDone'] = True
    row['UpdatedTime'] = time.strftime('%Y-%m-%d %H:%M:%S')
    actor = _agent_manage_actor(query)
    if hid and attempted:
        row['PlateSubmission'] = submission
        # 账户、版本、待确认请求及审计日志通过同一次文件替换保存。
        state = _state()
        accounts = state['agent_accounts']
        index = next(i for i, x in enumerate(accounts) if x['MemberId'] == row['MemberId'])
        for key in ('PlateSubmission', 'PlateConfirmation', 'PlateVersion', 'HandicapId',
                    'ParentHandicapIds', 'LimitWaterSettings', 'UpdatedTime', 'ReturnWaterDone'):
            accounts[index][key] = row[key]
        _append_limit_water_manage_logs(row, gid, payload, previous_payload, actor, state)
        _save_json(STATE_FILE, state)
        if not _plate_post(row['PlateConfirmation'], confirm=True)[0]:
            return {'Status': 2, 'Data': '本地已保存，Go 盘口待确认，请重试'}
        current = _agent_account_find(row['MemberId'])
        current.pop('PlateConfirmation', None)
        _agent_account_replace(current)
    else:
        _agent_account_replace(row)
        _append_limit_water_manage_logs(row, gid, payload, previous_payload, actor)
    return {'Status': 1, 'Data': None}


def api_agent_lower_member(query, admin=False):
    """选择上级列表：Level11 开户可任取当前代理或其下级代理作为直属上级。"""
    try: level = int(_query_value(query, 'MemberLevel', _query_value(query, 'memberlevel', '10')) or 10)
    except Exception: level = 10
    rows = []
    _, branch, _, _ = _account_branch(query, admin, include_viewer=True)
    for x in branch:
        try: lv = int(x.get('MemberLevel') or 0)
        except Exception: lv = 0
        if lv == level and 2 <= lv <= 10 and not x.get('IsDisabled'):
            rows.append({'MemberId': x.get('MemberId'), 'Account': x.get('Account'), 'Nickname': x.get('Nickname'),
                         'MemberLevel': lv})
    rows.sort(key=lambda x: int(x.get('MemberId') or 0))
    return resp({'MemberList': rows, 'RecordCount': len(rows), 'PageIndex': 1, 'PageSize': 20, 'PageCount': 1})


def _money_balance(row):
    try:
        return round(float((row or {}).get('Balance') or 0), 2)
    except Exception:
        return 0.0


def _agent_current_operator_row(query=None):
    """本地代理 shell 当前操作员；缺省为一级代理 zzk(4327465)，测试可用 _local_memberid 覆盖。"""
    mid = _query_value(query or {}, '_local_memberid', '')
    row = _agent_account_find(mid) if mid not in (None, '') else None
    return row or _agent_account_find(4327465)


def _agent_is_ancestor_row(ancestor, row):
    cur = _agent_account_find((row or {}).get('ParentId'))
    seen = set()
    while cur:
        try:
            mid = int(cur.get('MemberId') or 0)
        except Exception:
            break
        if not mid or mid in seen:
            break
        if ancestor and mid == int(ancestor.get('MemberId') or 0):
            return True
        seen.add(mid)
        cur = _agent_account_find(cur.get('ParentId'))
    return False


def _savedraw_permission(row, operator):
    """现金存取款权限：直属上级可操作；IsOverLevelSaveDraw=true 时上级链可跨层级操作。"""
    if not row or not operator:
        return False
    try:
        opid = int(operator.get('MemberId') or 0)
        parent_id = int(row.get('ParentId') or 0)
    except Exception:
        return False
    if opid == parent_id:
        return True
    return bool(row.get('IsOverLevelSaveDraw')) and _agent_is_ancestor_row(operator, row)


def api_agent_get_save_draw(query):
    try:
        mid = int(_query_value(query or {}, 'memberid', _query_value(query or {}, 'MemberId', '0')) or 0)
    except Exception:
        mid = 0
    row = _agent_account_find(mid)
    operator = _agent_current_operator_row(query)
    # 2026-12-09 真实信用账号探测：GetSaveDraw 返回 参数错误(GSD2)。现金/权限不满足时复用该边界。
    if not row or int(row.get('MoneyType') or 1) != 2 or not row.get('IsCanSaveDraw') or not _savedraw_permission(row, operator):
        return {'Status': 2, 'Data': '参数错误(GSD2)'}
    parent = operator or _agent_account_find(row.get('ParentId')) or {}
    try:
        use_go = _save_draw_uses_go(row, parent)
    except Exception:
        return {'Status': 2, 'Data': '存取款余额来源不可用'}
    if use_go:
        data, err = _go_save_draw(row, parent)
        if data is None:
            return {'Status': 2, 'Data': 'Go 存取款余额不可用：%s' % err}
        balance, parent_balance = data['balance'], data['operatorBalance']
    else:
        balance, parent_balance = _money_balance(row), _money_balance(parent)
    token = os.urandom(16).hex()
    row['SaveDrawToken'] = token
    _agent_account_replace(row)
    return resp({
        'SaveToken': token,
        'ParentAccount': parent.get('CustomAccount') or parent.get('Account') or '',
        'ParentLevel': int(parent.get('MemberLevel') or row.get('ParentLevel') or 0),
        'MemberAccount': row.get('CustomAccount') or row.get('Account') or '',
        'MemberLevel': int(row.get('MemberLevel') or 0),
        'BalanceList': [{
            'BalanceGroup': 1, 'BalanceGroupName': '高频彩',
            'ParentBalance': _json_money(parent_balance),
            'Balance': _json_money(balance),
        }],
    })


def _savedraw_log_rows():
    st = _state()
    rows = st.setdefault('savedraw_logs', [])
    return rows


def api_agent_do_save_draw(query, body):
    payload, err = _agent_parse_data(body)
    if err:
        return {'Status': 2, 'Data': err}
    row = _agent_account_find(payload.get('MemberId'))
    operator = _agent_current_operator_row(query)
    if not row or int(row.get('MoneyType') or 1) != 2 or not row.get('IsCanSaveDraw') or not _savedraw_permission(row, operator):
        return {'Status': 2, 'Data': '参数错误(DSD2)'}
    token = str(payload.get('SaveToken') or '')
    if row.get('SaveDrawToken') and token != row.get('SaveDrawToken'):
        return {'Status': 2, 'Data': '参数错误(DSD3)'}
    try:
        save_type = int(payload.get('SaveDrawType') or 0)
    except Exception:
        save_type = 0
    if save_type not in (1, 2):
        return {'Status': 2, 'Data': '参数错误(DSD4)'}
    # 现金存取是与实际操作上级结账；直属上级场景等价于 ParentId，跨层级场景使用跨层操作员。
    parent = operator or _agent_account_find(row.get('ParentId'))
    if not parent:
        return {'Status': 2, 'Data': '参数错误(DSD5)'}
    amounts = []
    for item in payload.get('AmountList') or []:
        if not isinstance(item, dict):
            continue
        try:
            amount = round(float(item.get('Amount') or 0), 2)
        except Exception:
            amount = 0.0
        if math.isfinite(amount) and amount > 0:
            amounts.append((int(item.get('BalanceGroup') or 1), amount))
    if not amounts:
        return {'Status': 2, 'Data': '金额至少有一个大于0'}
    total = round(sum(x[1] for x in amounts), 2)
    try:
        use_go = _save_draw_uses_go(row, parent)
    except Exception:
        return {'Status': 2, 'Data': '存取款余额来源不可用，本地未保存'}
    if use_go:
        # Go validates the current debit balance while holding both wallet locks.
        data, err = _go_save_draw(row, parent, payload, amounts)
        if data is None:
            return {'Status': 2, 'Data': u'存取款写穿 Go 失败，本地未保存：%s' % err}
        if data.get('replayed'):
            return {'Status': 1, 'Data': None}
        row['Balance'], parent['Balance'] = data['balance'], data['operatorBalance']
    elif save_type == 1:
        if total > _money_balance(parent) + 0.000001:
            return {'Status': 2, 'Data': '不得大于上级金额'}
        parent['Balance'] = round(_money_balance(parent) - total, 2)
        row['Balance'] = round(_money_balance(row) + total, 2)
    else:
        if total > _money_balance(row) + 0.000001:
            return {'Status': 2, 'Data': '不得大于本级金额'}
        row['Balance'] = round(_money_balance(row) - total, 2)
        parent['Balance'] = round(_money_balance(parent) + total, 2)
    op_type = '存' if save_type == 1 else '取'
    now = _audit_now()
    for bg, amount in amounts:
        before_text = u'余额 %s' % _json_money(round((float(row.get('Balance') or 0) - amount) if save_type == 1 else (float(row.get('Balance') or 0) + amount), 2))
        after_text = u'余额 %s' % _json_money(_money_balance(row))
        _append_member_manage_log(row.get('MemberId'), u'现金%s款' % op_type, before_text, after_text)
    rows = _savedraw_log_rows()
    rows.insert(0, {
        'Id': max([int(x.get('Id') or 0) for x in rows] + [0]) + 1,
        'MemberId': int(row.get('MemberId') or 0), 'ParentId': int(parent.get('MemberId') or 0),
        'OperatorAccount': operator.get('CustomAccount') or operator.get('Account') or '',
        'Time': now, 'OperatorType': op_type,
        'OperatorContent': u'%s %s' % (op_type, _json_money(total)),
        'AfterBalance': _json_money(_money_balance(row)),
        'MemberAccount': row.get('CustomAccount') or row.get('Account') or '',
        'SaveDrawType': save_type, 'Amount': _json_money(total), 'BalanceGroup': 1,
    })
    row.pop('SaveDrawToken', None)
    st = _state()
    # Persist both local balances and the display log together, using Go's committed values in bridge mode.
    balances = {row['MemberId']: row['Balance'], parent['MemberId']: parent['Balance']}
    for account in st.get('agent_accounts', []):
        if account.get('MemberId') in balances:
            account['Balance'] = balances[account['MemberId']]
        if account.get('MemberId') == row['MemberId'] and account.get('SaveDrawToken') == token:
            account.pop('SaveDrawToken', None)
    st['savedraw_logs'] = rows[:1000]
    _save_json(STATE_FILE, st)
    return {'Status': 1, 'Data': None}


def api_agent_savedraw_log(query):
    payload = {}
    raw = _query_value(query or {}, 'Data', '')
    if isinstance(raw, str) and raw.strip().startswith('{'):
        try: payload = json.loads(raw)
        except Exception: payload = {}
    rows = list(_savedraw_log_rows())
    page_index = _query_int(payload, 'PageIndex', 1)
    page_size = _query_int(payload, 'PageSize', 20)
    total = len(rows)
    start = (page_index - 1) * page_size
    page_rows = rows[start:start + page_size]
    save_total = round(sum(float(x.get('Amount') or 0) for x in rows if int(x.get('SaveDrawType') or 0) == 1), 2)
    draw_total = round(sum(float(x.get('Amount') or 0) for x in rows if int(x.get('SaveDrawType') or 0) == 2), 2)
    return resp({
        'ListData': page_rows, 'RecordCount': total, 'PageCount': max(1, (total + page_size - 1) // page_size),
        'PageIndex': page_index, 'PageSize': page_size,
        'SaveTotalMoney': _json_money(save_total), 'GetTotalMoney': _json_money(draw_total),
    })


def api_agent_recycle_balance(query, body):
    payload, err = _agent_parse_data(body)
    if err:
        return {'Status': 2, 'Data': err}
    row = _agent_account_find(payload.get('MemberId'))
    operator = _agent_current_operator_row(query)
    # 前端真实条件：仅公司 Level==0 可见“剩余额度回收”；一级代理 Level2 无该权限。
    if not operator or int(operator.get('MemberLevel') or 0) != 0:
        # 2026-12-09 真实 Level2 代理对 0 余额信用会员探测：参数错误(RB3)。
        return {'Status': 2, 'Data': '参数错误(RB3)'}
    if not row or int(row.get('MoneyType') or 1) != 1:
        return {'Status': 2, 'Data': '参数错误(RB2)'}
    amount = _money_balance(row)
    if amount <= 0:
        return {'Status': 2, 'Data': '参数错误(RB3)'}
    attempted, sync_ok, sync_err, _go_data = _go_recycle_sync(row)
    if attempted and not sync_ok:
        return {'Status': 2, 'Data': u'剩余额度回收写穿 Go 失败，本地未保存：%s' % sync_err}
    parent = _agent_account_find(row.get('ParentId'))
    row['Amount'] = round(float(row.get('Amount') or 0) - amount, 2)
    row['Balance'] = 0
    if parent:
        parent['Balance'] = round(_money_balance(parent) + amount, 2)
        _agent_account_replace(parent)
    _agent_account_replace(row)
    _append_member_manage_log(row.get('MemberId'), u'剩余额度回收', u'余额 %s' % _json_money(amount), u'余额 0')
    return {'Status': 1, 'Data': None}


def api_member_delete_dispatch(query, body):
    """统一 /Member/DeleteMember：先识别操作员，再落入会员账号安全码删除流程。"""
    mid = _operator_member_id_from_body(body)
    if not mid:
        raw = _query_value(query or {}, 'memberId', _query_value(query or {}, 'memberid', ''))
        try: mid = int(raw or 0)
        except Exception: mid = 0
    if mid and any(int(x.get('MemberId') or 0) == mid for x in _operator_rows()):
        return api_operator_delete_member(body or {'memberid': str(mid)}, query)
    return _agent_safe_wrapped(query, body or {}, lambda: api_agent_delete_member(query, body or {}))


def api_agent_delete_member(query, body):
    raw = _case_value(body or {}, 'memberId', 'memberid') or _query_value(query, 'memberId', _query_value(query, 'memberid', ''))
    if isinstance(raw, list): raw = raw[0] if raw else ''
    row = _agent_account_find(raw)
    if not row: return {'Status': 2, 'Data': '账号不存在'}
    if not row.get('IsCanDelete'): return {'Status': 2, 'Data': '该账号不可删除'}
    mid = int(row.get('MemberId') or 0)
    if any(int(b.get('MemberId') or 0) == mid for b in _bets()):
        return {'Status': 2, 'Data': '该账号已有注单，不可删除'}
    rows = [x for x in _agent_account_rows() if int(x.get('MemberId') or 0) != mid]
    _agent_account_save(rows)
    _append_member_manage_log(mid, u'删除会员', row.get('Account') or '', u'已删除')
    return {'Status': 1, 'Data': None}


def api_agent_member_status_write(body, field, value, query=None):
    """代理账号状态写操作。真实前端直接表单提交 MemberId/GameId/InfoS，成功响应 Data:null,Status:1。"""
    mid = _case_value(body or {}, 'MemberId', 'memberid')
    row = _agent_account_find(mid)
    if not row:
        return {'Status': 2, 'Data': '账号不存在'}
    attempted, sync_ok, sync_err = _go_account_status_sync(row, field, value)
    if attempted and not sync_ok:
        return {'Status': 2, 'Data': u'状态写穿 Go 失败，本地未保存：%s' % sync_err}
    before_value = bool(row.get(field))
    row[field] = bool(value)
    row['UpdatedTime'] = time.strftime('%Y-%m-%d %H:%M:%S')
    _agent_account_replace(row)
    subject = '会员' if int(row['MemberLevel']) == 11 else '代理'
    status_names = {
        ('IsLocked', True): ('锁定' + subject, u'正常', u'锁定'),
        ('IsLocked', False): (u'解除锁定', u'锁定', u'正常'),
        ('IsPaused', True): ('停押' + subject, u'正常', u'停押'),
        ('IsPaused', False): (u'恢复停押', u'停押', u'正常'),
        ('IsDisabled', True): ('停用' + subject, u'启用', u'停用'),
        ('IsDisabled', False): ('启用' + subject, u'停用', u'启用'),
    }
    desc, before_s, after_s = status_names.get((field, bool(value)), (u'修改会员状态', str(before_value), str(bool(value))))
    gid = _case_value(body or {}, 'GameId', 'gameid') or 0
    _append_member_manage_log(row.get('MemberId'), desc, before_s, after_s, game_id=gid,
                              operator=_agent_manage_actor(query))
    return {'Status': 1, 'Data': None}


def api_agent_uncustom_account(query, body):
    raw = _case_value(body or {}, 'memberId', 'memberid') or _query_value(query, 'memberId', _query_value(query, 'memberid', ''))
    if isinstance(raw, list): raw = raw[0] if raw else ''
    row = _agent_account_find(raw)
    if not row: return {'Status': 2, 'Data': '账号不存在'}
    old_custom = row.get('CustomAccount') or row.get('Account') or ''
    row['CustomAccount'] = ''; row['IsCustomAccount'] = False; row['CustomDone'] = False
    row['UpdatedTime'] = time.strftime('%Y-%m-%d %H:%M:%S')
    _agent_account_replace(row)
    _append_member_manage_log(row.get('MemberId'), u'重置自定义账号', old_custom, u'待重新设置')
    return {'Status': 1, 'Data': None}


def _agent_first_pending_custom():
    rows = sorted(_agent_account_rows(), key=lambda x: int(x.get('MemberId') or 0), reverse=True)
    return next((x for x in rows if int(x.get('MemberLevel') or 0) >= 3 and not x.get('CustomDone')), None)


def _operator_account_by_login(account):
    """操作员登录名识别：原始 Account 或自定义登录别名（CustomAccount）都可进。"""
    account = str(account or '').lower()
    for row in _operator_rows():
        if account and account in (str(row.get('Account') or '').lower(),
                                   str(row.get('CustomAccount') or '').lower()):
            return row
    return None


def api_agent_do_login(query, body):
    """代理端本地登录：识别原始/自定义账号，并按初始化状态决定是否允许进入。

    真实登录 Info 是 RSA(账号,密码[,N:nonce])。本地已知账号有 hash 时校验密码；
    种子账号不保存真实密码；本地仅接受显式演示密码 x，未知账号一律拒绝。
    成功登录会写会员/管理员登录日志；失败尝试没有确定身份，不伪造审计行。
    """
    token = _case_value(body or {}, 'Token', 'token') or _case_value(query or {}, 'Token', 'token')
    if token and not entry_security.validate_speed_token(token, consume=False):
        return {'Status': 2, 'Data': '登录凭证已失效，请重新进入'}
    info = _case_value(body or {}, 'Info', 'info') or _case_value(query or {}, 'Info', 'info')
    try:
        plain = decrypt_info(info)
        arr = plain.split(',')
        if len(arr) < 2:
            raise ValueError('bad parts')
        account = unquote(arr[0]); pwd = unquote(arr[1])
    except Exception:
        return {'Status': 2, 'Data': '加密参数错误'}
    if not account or not pwd:
        return {'Status': 2, 'Data': '您输入的用户名或密码不正确，请检查'}
    client_ip = _query_value(query or {}, '_client_ip', '') or '0.0.0.0'

    op = _operator_account_by_login(account)
    if op:
        if not op.get('PasswordHash') or op.get('PasswordHash') != _hash_local_password(pwd):
            return {'Status': 2, 'Data': '您输入的用户名或密码不正确，请检查'}
        if op.get('IsDisabled') or op.get('IsLocked'):
            return {'Status': 2, 'Data': '您的账号已被停用或锁定'}
        mid = int(op.get('MemberId') or 0)
        _append_login_log('operator', mid, op.get('Account') or account, client_ip)
        rows = _operator_rows()
        for row in rows:
            if int(row.get('MemberId') or 0) == mid:
                row['LastLoginTime'] = _audit_now()
                row['IsOnline'] = True
        _operator_save_rows(rows)
        return {'Status': 1, 'Data': None, '_local_memberid': mid, '_local_operator': True}

    row = _agent_account_by_login(account)
    if not row:
        return {'Status': 2, 'Data': '您输入的用户名或密码不正确，请检查'}
    hash_ok = bool(row.get('PasswordHash')) and row.get('PasswordHash') == _hash_local_password(pwd)
    demo_ok = pwd == 'x' and _demo_password_allowed(query)
    if not hash_ok and not demo_ok:
        return {'Status': 2, 'Data': '您输入的用户名或密码不正确，请检查'}
    status_error = _account_login_status_error(row)
    if status_error:
        return {'Status': 2, 'Data': status_error}
    if int(row.get('MemberLevel') or 0) >= 3 and not row.get('ReturnWaterDone'):
        return {'Status': 2, 'Data': '您的初始设置未完成，请联系上级'}
    mid = int(row.get('MemberId') or 0)
    _append_login_log('member', mid, row.get('CustomAccount') or row.get('Account') or account, client_ip)
    row['IsOnline'] = True
    row['LastLoginTime'] = _audit_now()
    if int(row.get('MemberLevel') or 0) == 11:
        row['IsCanDelete'] = False
    _agent_account_replace(row)
    if int(row.get('MemberLevel') or 0) == 11:
        st = _state(); st['member_login_account'] = row.get('Account') or row.get('CustomAccount') or account
        _save_json(STATE_FILE, st)
    return {'Status': 1, 'Data': None, '_local_memberid': mid}

def agent_initial_redirect(member_id):
    """返回初始化强制页面；None 表示可进后台。"""
    row = _agent_account_find(member_id)
    if not row or int(row.get('MemberLevel') or 0) < 3:
        return None
    if not row.get('ReturnWaterDone'):
        return None  # 未退水在 DoLogin 阶段已拦截
    if not row.get('OtpDone'):
        return '/Member/BindOtp'
    if not row.get('CustomDone'):
        return '/Member/ChangeCustomAccount'
    return None


def _agent_row_from_session(query):
    mid = _query_value(query or {}, '_local_memberid', '')
    row = _agent_account_find(mid)
    return row or _agent_first_pending_custom()


def member_initial_redirect(member_id):
    """会员端初始化强制页：OTP -> 协议 -> 自定义账号。"""
    row = _agent_account_find(member_id)
    if not row or int(row.get('MemberLevel') or 0) != 11:
        return agent_initial_redirect(member_id)
    if not row.get('ReturnWaterDone'):
        return None
    if not row.get('OtpDone'):
        return '/Member/BindOtp'
    if not row.get('AgreementDone'):
        return '/Member/GetAgreement'
    if not row.get('CustomDone'):
        return '/Member/ChangeCustomAccount'
    return None


def api_member_accept_agreement(query=None, body=None):
    row = _agent_row_from_session(query or {})
    if row:
        row['AgreementDone'] = True
        row['UpdatedTime'] = time.strftime('%Y-%m-%d %H:%M:%S')
        _agent_account_replace(row)
    return {'Status': 1, 'Data': None}


# ---------- E1：会员 H5 登录/初始化状态机 ----------
def h5_enabled_games():
    """会员 H5 外层 ENABLE_GAMES 契约；顺序与真实 H5 Index 内嵌快照一致。"""
    sort_map = {2001: 2, 2002: 3, 2003: 4, 2102: 7, 2103: 8, 2202: 16, 2203: 17, 2300: 21, 2301: 22}
    rows = []
    for gid in sorted(GAME_CONFIGS, key=lambda x: sort_map.get(x, 999)):
        cfg = game_config(gid)
        rows.append({
            'GameType': cfg['GameType'], 'GameTypeName': cfg['GameTypeName'],
            'GameId': cfg['GameId'], 'GameName': cfg['GameName'],
            'Sort': sort_map.get(gid, 999), 'IsDisplay': True,
            'BalanceGroup': 1, 'BalanceGroupName': '高频彩',
        })
    return rows


def _active_session_for_member(member_id):
    try:
        mid = int(member_id or 0)
    except Exception:
        return None
    if not mid:
        return None
    rows = _session_store_rows(_state())
    for sid, row in rows.items():
        if int(row.get('MemberId') or 0) == mid and not row.get('Revoked'):
            return sid, row
    return None


def session_url_sid(member_id, game_id=None):
    """会话绑定的 cookieless URL SID（24 位随机 hex，不含包装）。
    主会话 game_id=0；各游戏 iframe 独立 SID（真实证据：内层 SID 与外层 sessionid 不同），
    同会话内按游戏稳定、跨会话随机。无活动会话返回 ''。"""
    found = _active_session_for_member(member_id)
    if not found:
        return ''
    sid, row = found
    key = str(int(game_id or 0))
    url_sids = row.setdefault('UrlSids', {})
    if key not in url_sids:
        import secrets as _sec
        url_sids[key] = _sec.token_hex(12)
        st = _state()
        rows = dict(_session_store_rows(st))
        if sid in rows:
            rows[sid]['UrlSids'] = url_sids
            st['member_sessions'] = rows
            _save_json(STATE_FILE, st)
    return url_sids[key]


def session_member_by_url_sid(url_sid, snapshot=None):
    """cookieless 语义：URL SID 即会话凭证。活动会话命中返回 member_id，否则 0。"""
    val = str(url_sid or '')
    if len(val) != 24:
        return 0
    rows = _session_store_rows(_state() if snapshot is None else snapshot)
    for row in rows.values():
        if row.get('Revoked'):
            continue
        if val in (row.get('UrlSids') or {}).values():
            return int(row.get('MemberId') or 0)
    return 0


def h5_session_id(member_id, game_id=None):
    """cookieless session 形状。优先会话绑定随机 SID；无会话（登录前）回退确定性形状。"""
    val = session_url_sid(member_id, game_id)
    if val:
        return '(S(%s))' % val
    seed = 'daxin-h5-session:%s:%s' % (member_id or 0, game_id or 0)
    return '(S(%s))' % hashlib.md5(seed.encode('utf-8')).hexdigest()[:24]


def h5_session_token(member_id):
    """H5 Global.TOKEN：会话绑定随机值（224 位大写 hex），随登出/重复登录失效。
    无会话（登录前）回退确定性形状，避免泄露会员身份的可预测 token。"""
    found = _active_session_for_member(member_id)
    if found:
        token = str((found[1] or {}).get('H5Token') or '')
        if token:
            return token
    seed = hashlib.sha256(('daxin-h5-token:%s' % (member_id or 0)).encode('utf-8')).hexdigest().upper()
    return (seed * 4)[:224]


def _h5_member_row_from_query(query):
    mid = _query_value(query or {}, '_local_memberid', '')
    row = _agent_account_find(mid)
    if row and int(row.get('MemberLevel') or 0) == 11:
        return row
    return None


def h5_initial_redirect(member_id):
    """H5 初始化守卫；None 表示允许进入 H5 App/游戏 iframe。"""
    row = _agent_account_find(member_id)
    if not row or int(row.get('MemberLevel') or 0) != 11:
        return '/H5/Member/Login'
    if not row.get('ReturnWaterDone'):
        return '/H5/Member/Login'
    if not row.get('OtpDone'):
        return '/Member/BindOtp'
    if not row.get('AgreementDone'):
        return '/H5/Member/GetAgreement'
    if not row.get('CustomDone'):
        return '/Member/ChangeCustomAccount'
    return None


def api_h5_get_login_nonce():
    # 真实 2026-12-07/12-09 取证均为 Status=1/Data 空串；前端拿到空串后按无 nonce 提交。
    return {'Status': 1, 'Data': ''}


def api_h5_do_login(query, body):
    """H5 真实登录初始化入口。

    与代理/PC 演示登录不同，H5 不再接受任意 Info：必须能解密为 account,password，
    且账号必须是本地动态账户体系中的 Level11 会员。无 PasswordHash 的演示会员
    只接受本地约定演示密码 ``x``；真实密码不落地、不复制到仿真。
    """
    info = _case_value(body or {}, 'Info', 'info') or _case_value(query or {}, 'Info', 'info')
    try:
        plain = decrypt_info(info)
        arr = plain.split(',')
        if len(arr) < 2:
            raise ValueError('bad parts')
        account = unquote(arr[0]); pwd = unquote(arr[1])
    except Exception:
        return {'Status': 2, 'Data': '加密参数错误'}
    if not account or not pwd:
        return {'Status': 2, 'Data': '您输入的用户名或密码不正确，请检查'}

    row = _agent_account_by_login(account)
    if not row or int(row.get('MemberLevel') or 0) != 11:
        return {'Status': 2, 'Data': '您输入的用户名或密码不正确，请检查'}
    hash_ok = bool(row.get('PasswordHash')) and row.get('PasswordHash') == _hash_local_password(pwd)
    demo_ok = pwd == 'x' and _demo_password_allowed(query)
    if not hash_ok and not demo_ok:
        return {'Status': 2, 'Data': '您输入的用户名或密码不正确，请检查'}
    status_error = _account_login_status_error(row)
    if status_error:
        return {'Status': 2, 'Data': status_error}
    if not row.get('ReturnWaterDone'):
        return {'Status': 2, 'Data': '您的初始设置未完成，请联系上级'}

    mid = int(row.get('MemberId') or 0)
    client_ip = _query_value(query or {}, '_client_ip', '') or '0.0.0.0'
    _append_login_log('member', mid, row.get('CustomAccount') or row.get('Account') or account, client_ip)
    row['IsOnline'] = True
    row['LastLoginTime'] = _audit_now()
    if int(row.get('MemberLevel') or 0) == 11:
        row['IsCanDelete'] = False
    _agent_account_replace(row)
    st = _state(); st['member_login_account'] = row.get('Account') or row.get('CustomAccount') or account
    _save_json(STATE_FILE, st)
    return {'Status': 1, 'Data': None, '_local_memberid': mid}


def api_h5_logout(query, body=None):
    return api_agent_logout(query or {}, body or {})


def api_agent_set_custom_account(body, query=None):
    info = _case_value(body or {}, 'Info', 'info')
    try: custom, newpwd, oldpwd = _split_secret_info(info, 3)
    except Exception: return {'Status': 2, 'Data': '加密参数错误'}
    row = _agent_row_from_session(query)
    if not row: return {'Status': 2, 'Data': '无需设置自定义账号'}
    custom = str(custom or '').strip()
    if not custom or len(custom) > 15: return {'Status': 2, 'Data': '自定义账号格式错误'}
    if any(custom.lower() in (str(x.get('Account') or '').lower(), str(x.get('CustomAccount') or '').lower()) for x in _agent_account_rows()):
        return {'Status': 2, 'Data': '自定义账号已存在'}
    # 本地开户时保存了密码 hash；老种子账号没有 hash 时不校验旧密码。
    if row.get('PasswordHash') and row.get('PasswordHash') != _hash_local_password(oldpwd):
        return {'Status': 2, 'Data': '密码错误'}
    old_custom = row.get('CustomAccount') or row.get('Account') or ''
    row['CustomAccount'] = custom; row['IsCustomAccount'] = True; row['CustomDone'] = True
    row['PasswordHash'] = _hash_local_password(newpwd)
    row['UpdatedTime'] = time.strftime('%Y-%m-%d %H:%M:%S')
    _agent_account_replace(row)
    _append_member_manage_log(row.get('MemberId'), u'设置自定义账号', u'--', u'--',
                              operator=(row.get('Account') or '', int(row.get('MemberLevel') or 0)))
    return {'Status': 1, 'Data': None}


def api_agent_skip_otp(body=None, query=None):
    row = _agent_row_from_session(query)
    if row:
        row['OtpDone'] = True; row['UpdatedTime'] = time.strftime('%Y-%m-%d %H:%M:%S')
        _agent_account_replace(row)
        _append_member_manage_log(row.get('MemberId'), u'变更安全登入绑定状态', u'待綁定', u'未綁定',
                                  operator=(row.get('Account') or '', int(row.get('MemberLevel') or 0)))
    return {'Status': 1, 'Data': None}


def _agent_safe_wrapped(query, body, fn):
    guard = api_agent_check_safe_code(body or {}, query)
    if guard is not None:
        return guard
    return fn()


# F7：前端契约确认需要安全码两段式的代理写端点（审计 evidence: /opt/ops/tmp/f7-callsite-audit*.json）。
# 判定依据是各端点前端调用点存在 usesafepassword/Global.UseSafePassword + InfoS/Infos 传参
# 或 Status==7 分支 + fn 重试回调。以下端点的前端没有这些处理，明确不加守卫：
# FollowBet/*、Games/*GameSort、Member/AddMemberBindingIps、Member/DeleteMemberBindingIp、
# Member/BindGaOtpCode、Member/SkipOtp、Member/ChangePassword、Member/SetCustomAccount、
# Monitor/Update*、Period/FastOpen|FastClose、SettingSell/UpdateOneSettingSell、Stat/*OuterBet、
# Member/SetSafeCode、Member/SkipSafeCode（安全码设置流程自身）、SettingExtra/SetSafePassword
# （系统级安全密码，非个人安全码流程）、Member/Logout（非业务写）。
AGENT_SAFE_GATED_ENDPOINTS = frozenset(x.lower() for x in (
    '/Member/ChangeJointOdds',
    '/Member/CreateMember',
    '/Member/DeleteMember',
    '/Member/DisableMember',
    '/Member/LockMember',
    '/Member/PauseMember',
    '/Member/ResetMemberBindingIp',
    '/Member/ResetMemberBindingOtp',
    '/Member/ResetSafeCode',
    '/Member/ResumeDisabledMember',
    '/Member/ResumeLockedMember',
    '/Member/ResumePausedMember',
    '/Member/UnCustomAccount',
    '/Member/UpdateActualHoldRate',
    '/Member/UpdateHoldMoneyDiscount',
    '/Member/UpdateMemberLimitWater',
    '/Member/UpdateMemberSetting',
    '/Member/UpdateOddsGapSetting',
    '/Notice/CreateNoticeData',
    '/Notice/DeleteNoticeData',
    '/Notice/UpdateNoticeData',
    '/Operator/CreateOperator',
    '/Operator/CreateOperatorGroup',
    '/Operator/DeleteOperatorGroup',
    '/Operator/DisableOperator',
    '/Operator/EnableOperator',
    '/Operator/ResetMemberBindingIp',
    '/Operator/ResetMemberBindingOtp',
    '/Operator/UnlockOperator',
    '/Operator/UpdateOperator',
    '/Operator/UpdateOperatorCompanyMapping',
    '/Operator/UpdateOperatorGroup',
    '/Operator/UpdateOperatorGroupMapping',
    '/Operator/UpdateOperatorPassword',
    '/SettingBasic/UpdateBasicSetting',
    '/SettingBetLimit/UpdateSetting',
    '/SettingExtra/UpdateExtraSetting',
    '/SettingOddsReduce/UpdateSettingOddsAutoReduce',
    '/SettingOddsReduce/UpdateSettingOddsReduce',
    '/SettingOddsWater/UpdateSettingOdds',
    '/SettingSell/UpdateSettingSell',
    '/SettingSubCompanyOddsReduce/UpdateSubCompanySettingOddsReduce',
    '/SubCompany/CreateSubCompany',
    '/SubCompany/Delete',
    '/SubCompany/UpdateSubCompany',
))


def agent_safe_guard_for_path(path, end, query, body):
    """F7 统一入口守卫：命中清单的代理写端点先过安全码两段式，再放行业务逻辑。

    返回 None 表示放行（由调用方继续业务分发）；返回 dict 表示守卫拒绝（8/7/2）。
    """
    if end != 'agent':
        return None
    norm = (path or '').rstrip('/') or '/'
    if norm.lower() not in AGENT_SAFE_GATED_ENDPOINTS:
        return None
    return api_agent_check_safe_code(body or {}, query)



# ---------- 代理端盈亏报表（profit_report） ----------
def _profit_rate(name, default):
    st = _state()
    fin = st.get('finance') if isinstance(st.get('finance'), dict) else {}
    for v in (fin.get(name), st.get(name)):
        try:
            x = float(v)
            if 0 <= x <= 100:
                return x
        except Exception:
            pass
    return default


def _profit_hold_rate():
    # 小数占成；缺省沿用 B10 反推值，state.finance.report_hold_rate 可覆盖。
    try:
        v = float((_state().get('finance') or {}).get('report_hold_rate'))
        if 0 <= v <= 1:
            return v
    except Exception:
        pass
    return _stat_share_rate()


def _profit_member_water_rate():
    # 百分数退水；真实下注链未记录逐注退水前的本地显式模型，缺省 0.5%。
    return _profit_rate('report_member_water_rate', 0.5)


def _profit_member_id(bet):
    for key in ('MemberId', 'MemberID'):
        try:
            mid = int(bet.get(key) or 0)
            if mid:
                return mid
        except Exception:
            pass
    account = str(bet.get('Account') or '')
    return 600000000 + (int(hashlib.md5(account.encode('utf-8')).hexdigest()[:8], 16) % 100000000)


def _profit_day(text):
    m = re.search(r'(20\d\d)[-/]?(\d\d)[-/]?(\d\d)', str(text or ''))
    return '%s-%s-%s' % (m.group(1), m.group(2), m.group(3)) if m else ''


PROFIT_CURRENT_AGENT_ID = 4327465


def _profit_display_account(row):
    return str((row or {}).get('CustomAccount') or (row or {}).get('Account') or '')


def _profit_synthetic_member_row(bet):
    account = str(bet.get('Account') or '')
    return {'MemberId': _profit_member_id(bet), 'ParentId': PROFIT_CURRENT_AGENT_ID, 'ParentLevel': 2,
            'Account': account, 'CustomAccount': '', 'Nickname': account, 'MemberLevel': 11,
            'TotalHoldRate': 0, 'HoldSetting': []}


def _profit_member_row_for_bet(bet):
    row = _finance_bet_member_row(bet)
    if row and int(row.get('MemberLevel') or 0) == 11:
        return row
    return _profit_synthetic_member_row(bet)


def _profit_chain_topdown(bet):
    """返回当前一级代理以下的层级链 [直属下级, ..., 会员]。链外/旧数据按直属会员兜底。"""
    member = _profit_member_row_for_bet(bet)
    bottom = _finance_chain_rows(member)  # [member, parent, ..., root]
    root_index = -1
    for i, row in enumerate(bottom):
        if int(row.get('MemberId') or 0) == PROFIT_CURRENT_AGENT_ID:
            root_index = i
            break
    if root_index >= 0:
        below = bottom[:root_index]
        return list(reversed(below)) if below else [member]
    return [member]


def _profit_current_agent():
    return _agent_account_find(PROFIT_CURRENT_AGENT_ID) or {
        'MemberId': PROFIT_CURRENT_AGENT_ID, 'MemberLevel': 2, 'Account': 'zzk688', 'CustomAccount': 'zzkk688888',
        'TotalHoldRate': 90, 'HoldSetting': []}


def _profit_parent_row(query):
    try:
        parentid = int(_query_value(query or {}, 'parentid', _query_value(query or {}, 'MemberId', 0)) or 0)
    except Exception:
        parentid = 0
    return _agent_account_find(parentid) if parentid else _profit_current_agent()


def _profit_bet_in_scope(bet, parent_row):
    if not parent_row:
        return True
    try:
        pid = int(parent_row.get('MemberId') or 0)
    except Exception:
        return True
    if not pid or pid == PROFIT_CURRENT_AGENT_ID:
        return True
    if int(parent_row.get('MemberLevel') or 0) == 11:
        return _profit_member_id(bet) == pid
    chain = _profit_chain_topdown(bet)
    return any(int(x.get('MemberId') or 0) == pid for x in chain)


def _profit_filter_by_parent(rows, parent_row):
    return [x for x in rows if _profit_bet_in_scope(x, parent_row)]


def _profit_direct_child_for_bet(bet, parent_row):
    chain = _profit_chain_topdown(bet)
    member = _profit_member_row_for_bet(bet)
    try:
        pid = int((parent_row or {}).get('MemberId') or PROFIT_CURRENT_AGENT_ID)
    except Exception:
        pid = PROFIT_CURRENT_AGENT_ID
    if pid == PROFIT_CURRENT_AGENT_ID:
        return chain[0] if chain else member
    for i, row in enumerate(chain):
        if int(row.get('MemberId') or 0) == pid:
            if i + 1 < len(chain):
                return chain[i + 1]
            return member
    return member


def _profit_group_by_child(rows, parent_row):
    groups = {}
    for bet in rows:
        child = _profit_direct_child_for_bet(bet, parent_row)
        cid = int(child.get('MemberId') or _profit_member_id(bet))
        if cid not in groups:
            account = _profit_display_account(child) or str(bet.get('Account') or '')
            groups[cid] = {'id': cid, 'account': account, 'row': child, 'rows': []}
        groups[cid]['rows'].append(bet)
    return [groups[k] for k in sorted(groups, key=lambda x: groups[x]['account'])]


def _profit_rate_override():
    try:
        v = float((_state().get('finance') or {}).get('report_hold_rate'))
        if 0 <= v <= 1:
            return v
    except Exception:
        pass
    return None


def _profit_level_hold_rate(bet, row, level, parent=False):
    key = 'Lv%dHoldRate' % int(level)
    if key in bet and bet.get(key) not in (None, ''):
        return max(0.0, min(1.0, _finance_float(bet.get(key), 0.0) / 100.0))
    if parent:
        override = _profit_rate_override()
        if override is not None:
            return override
    if row:
        return max(0.0, min(1.0, _finance_hold_rate_percent(row, bet.get('GameId') or GAME_ID) / 100.0))
    return 0.0


def _profit_level_water_rate(bet, row, level):
    key = 'Lv%dWaterRate' % int(level)
    if key in bet and bet.get(key) not in (None, ''):
        return max(0.0, _finance_float(bet.get(key), 0.0) / 100.0)
    if row:
        mt = _finance_market_type_for_bet(bet)
        rate = _finance_limit_water_rate_percent(row, bet.get('GameId') or GAME_ID, mt, bet.get('HandicapId'))
        if rate is not None:
            return max(0.0, rate / 100.0)
    return None


def _profit_query_dates(query):
    today = time.strftime('%Y-%m-%d')
    start = str(_query_value(query or {}, 'startDate', _query_value(query or {}, 'start', today)) or today)
    end = str(_query_value(query or {}, 'endDate', _query_value(query or {}, 'end', start)) or start)
    return start[:10], end[:10]


def _profit_game_ids(query):
    raw = str(_query_value(query or {}, 'gameIds', _query_value(query or {}, 'gameId', '')) or '')
    ids = []
    for part in raw.replace('[', '').replace(']', '').replace('"', '').split(','):
        try:
            gid = int(part.strip())
            if gid in GAME_CONFIGS:
                ids.append(gid)
        except Exception:
            pass
    return ids or sorted(GAME_CONFIGS)


def _profit_bet_member_profit(bet):
    money = _bet_effective_money(bet)
    try:
        if bet.get('MemberProfitMoney') not in (None, ''):
            return float(bet.get('MemberProfitMoney') or 0)
    except Exception:
        pass
    try:
        return float(bet.get('ResultMoney') or 0) - money
    except Exception:
        return 0.0


def _profit_filtered_bets(query):
    settle_due_bets()
    start, end = _profit_query_dates(query)
    ids = set(_profit_game_ids(query))
    try:
        settle_status = int(_query_value(query or {}, 'settleStatus', 1) or 1)
    except Exception:
        settle_status = 1
    out = []
    for bet in _bets():
        try:
            gid = int(bet.get('GameId') or GAME_ID)
        except Exception:
            gid = GAME_ID
        day = _profit_day(bet.get('BetTime') or bet.get('SettleTime'))
        if gid not in ids or not day or day < start or day > end:
            continue
        if settle_status == 1 and int(bet.get('SettleStatus') or 0) != 1:
            continue
        if settle_status != 1 and int(bet.get('SettleStatus') or 0) == 1:
            continue
        out.append(dict(bet))
    return out


def _profit_metrics(rows, parent_row=None, child_row=None):
    """按层级合同占成/退水差聚合。金额均为内部可复算口径：

    G=-会员输赢净额；下级自留 G*child_rate，当前层自留 G*(parent_rate-child_rate)，
    上缴公司/上级 G*(1-parent_rate)。退水差只在上级显式退水率高于下级时产生，
    无配置时继承下级且不伪造佣金差。
    """
    parent_row = parent_row or _profit_current_agent()
    money = 0.0; member_profit = 0.0; payout = 0.0; water = 0.0
    child_hold_money = child_profit = hold_money = hold_profit = 0.0
    pay_profit = lower_pay_profit = water_diff = 0.0
    for bet in rows:
        bm = _bet_effective_money(bet)
        mp = _profit_bet_member_profit(bet)
        gross = -mp
        money += bm; member_profit += mp
        try:
            payout += float(bet.get('ResultMoney') or 0)
        except Exception:
            pass
        member_wr = _finance_bet_water_rate(bet) / 100.0
        water += bm * member_wr
        child = child_row or _profit_direct_child_for_bet(bet, parent_row)
        try:
            plevel = int(parent_row.get('MemberLevel') or 2)
        except Exception:
            plevel = 2
        try:
            clevel = int((child or {}).get('MemberLevel') or 11)
        except Exception:
            clevel = 11
        pr = _profit_level_hold_rate(bet, parent_row, plevel, parent=True)
        cr = 0.0
        if child and 2 <= clevel <= 10:
            cr = _profit_level_hold_rate(bet, child, clevel, parent=False)
        cr = max(0.0, min(cr, pr))
        residual = max(0.0, pr - cr)
        child_hold_money += bm * cr
        child_profit += gross * cr
        hold_money += bm * residual
        hold_profit += gross * residual
        pay_profit += gross * max(0.0, 1.0 - pr)
        lower_pay_profit += gross * max(0.0, 1.0 - cr)

        if clevel == 11:
            child_wr = member_wr
        else:
            child_wr = _profit_level_water_rate(bet, child, clevel)
            if child_wr is None:
                child_wr = member_wr
        parent_wr = _profit_level_water_rate(bet, parent_row, plevel)
        if parent_wr is None:
            parent_wr = child_wr
        water_diff += bm * max(0.0, parent_wr - child_wr)
    agent_profit = -member_profit
    return {
        'BetCount': len(rows), 'BetMoney': _round_money(money),
        'MemberProfitMoney': _round_money(member_profit), 'MemberResultMoney': _round_money(payout),
        'MemberWaterMoney': _round_money(water), 'MemberDiffOddsAward': 0.0,
        'AgentProfitMoney': _round_money(agent_profit),
        'HoldRate': (hold_money / money) if money else 0.0,
        'ChildHoldRate': (child_hold_money / money) if money else 0.0,
        'ChildHoldMoney': _round_money(child_hold_money), 'ChildProfitMoney': _round_money(child_profit),
        'HoldMoney': _round_money(hold_money), 'HoldProfitMoney': _round_money(hold_profit),
        'PayProfitMoney': _round_money(pay_profit), 'LowerPayProfitMoney': _round_money(lower_pay_profit),
        'ParentDiffWaterMoney': _round_money(water_diff),
    }


def _profit_group_by_member(rows):
    groups = {}
    for bet in rows:
        member = _profit_member_row_for_bet(bet)
        mid = int(member.get('MemberId') or _profit_member_id(bet))
        account = _profit_display_account(member) or str(bet.get('Account') or '')
        item = groups.setdefault(mid, {'id': mid, 'account': account, 'row': member, 'rows': []})
        item['rows'].append(bet)
    return [groups[k] for k in sorted(groups, key=lambda x: groups[x]['account'])]


def _profit_modern_money_fields(m):
    """新 ProfitReport 模板字段。未建模的赔率差/中间商字段显式为 0，不用旧 mock 伪造。"""
    agent = m['AgentProfitMoney']; hold_p = m['HoldProfitMoney']; pay_p = m['PayProfitMoney']
    return {
        'BetCount': m['BetCount'], 'BetMoney': m['BetMoney'],
        'MemberDiffOddsAward': 0.0, 'MemberProfitMoney': m['MemberProfitMoney'],
        'LowerPayDiffOddsAward': 0.0, 'LowerPayProfitMoney': m['LowerPayProfitMoney'],
        'SelfHoldDiffOddsAward': 0.0, 'SelfHoldProfitMoney': hold_p,
        'SelfPayDiffOddsAward': 0.0, 'SelfPayProfitMoney': pay_p,
        'SelfMiddleHoldDiffOddsTotalMoney': 0.0, 'SelfMiddleHoldProfitTotalMoney': 0.0,
        'LowerPercentPayDiffOddsMoney': 0.0, 'LowerPercentPayProfitMoney': 0.0,
        'SelfPercentPayDiffOddsMoney': 0.0, 'SelfPercentPayProfitMoney': 0.0,
        'SelfHoldMoney': m['HoldMoney'], 'SelfDiffOddsMoney': 0.0, 'SelfProfitMoney': agent,
        'HigherInitialDiffOddsMoney': 0.0, 'HigherInitialProfitMoney': 0.0,
        'HigherDiffOddsPercent': 0.0, 'HigherProfitPercent': 0.0,
        'HigherDiffOddsMoney': 0.0, 'HigherProfitMoney': 0.0,
        'SelfInitialDiffOddsMoney': 0.0, 'SelfInitialProfitMoney': 0.0,
        'SelfDiffOddsPercent': 0.0, 'SelfProfitPercent': 0.0,
    }


def _profit_member_summary_row(group, parent_row=None):
    parent_row = parent_row or _profit_current_agent()
    node = group.get('row') or {}
    level = int(node.get('MemberLevel') or 11)
    childtype = 6 if level == 11 else 1
    account = group.get('account') or _profit_display_account(node)
    nickname = str(node.get('Nickname') or account)
    m = _profit_metrics(group['rows'], parent_row, node)
    row = _profit_modern_money_fields(m)
    row.update({
        'NodeId': group['id'], 'NodeLevel': level, 'NodeName': account,
        'ChildId': group['id'], 'ChildType': childtype, 'ChildLevel': level,
        'ChildAccount': account, 'ChildNickname': nickname,
        'IsLink': True, 'BackendId': 0, 'TradingBackendId': 0, 'SourceBackendName': '',
        'MemberResultMoney': m['MemberResultMoney'], 'MemberWaterMoney': m['MemberWaterMoney'],
        'ParentHoldMoneyRate': m['HoldRate'], 'ParentHoldMoney': m['HoldMoney'],
        'ParentOddsDiffMoney': 0.0, 'ParentProfitMoney': m['HoldProfitMoney'],
        'ParentDiffWaterMoney': m['ParentDiffWaterMoney'],
        'ChildHoldMoney': m['ChildHoldMoney'], 'ChildProfitMoney': m['ChildProfitMoney'],
        'ChildHoldMoneyTurnOver': m['ChildHoldMoney'], 'ChildProfitMoneyTurnOver': m['ChildProfitMoney'],
    })
    return row


def _profit_subtotal_rows(rows, parent_row=None):
    parent_row = parent_row or _profit_current_agent()
    m = _profit_metrics(rows, parent_row, None)
    base = _profit_modern_money_fields(m)
    a = dict(base); b = dict(base)
    for row in (a, b):
        row.update({'NodeId': 0, 'NodeLevel': 0, 'NodeName': '', 'ChildId': 0, 'ChildType': 0,
                    'ChildAccount': '', 'ChildNickname': '', 'IsLink': False, 'BackendId': 0, 'TradingBackendId': 0,
                    'MemberResultMoney': m['MemberResultMoney'], 'MemberWaterMoney': m['MemberWaterMoney'],
                    'ParentHoldMoneyRate': m['HoldRate'], 'ParentHoldMoney': m['HoldMoney'],
                    'ParentOddsDiffMoney': 0.0, 'ParentProfitMoney': m['HoldProfitMoney'],
                    'ParentDiffWaterMoney': m['ParentDiffWaterMoney']})
    return [a, b]


def _profit_path(query, rows, report_name='总账'):
    nodes = []
    parent = _profit_parent_row(query)
    try:
        pid = int((parent or {}).get('MemberId') or 0)
    except Exception:
        pid = 0
    if parent and pid and pid != PROFIT_CURRENT_AGENT_ID:
        bottom = _finance_chain_rows(parent)
        chain = list(reversed(bottom))
        for i, row in enumerate(chain):
            if int(row.get('MemberId') or 0) == PROFIT_CURRENT_AGENT_ID:
                continue
            level = int(row.get('MemberLevel') or 0)
            nodes.append({'NodeId': int(row.get('MemberId') or 0), 'NodeLevel': level,
                          'NodeName': _profit_display_account(row), 'ChildType': 6 if level == 11 else 1,
                          'IsLink': i < len(chain) - 1})
    return {'NodeList': nodes, 'ReportName': report_name}


def api_profit_report_init(query=None):
    now = datetime.date.today()
    months = []
    y, m = now.year, now.month
    for _ in range(3):
        m -= 1
        if m == 0:
            y -= 1; m = 12
        months.append('%04d/%02d' % (y, m))
    return resp({
        'LimitDays': 30,
        'Games': [{'GameId': gid, 'GameName': GAME_CONFIGS[gid]['GameName'], 'BalanceGroup': 1} for gid in sorted(GAME_CONFIGS)],
        'Last3Months': months,
        'IsTradingBackendFieldsVisible': False,
        'IsEnabledOddsRecudeFieldsVisible': False,
        'IsAllowHoldMoneyDiscountReport': False,
        'IsTradingBackendCompany': False,
        'EnabledProfitReportStatus': 0,
    })


def api_profit_report_period_data(query):
    try:
        data = json.loads(str(_query_value(query or {}, 'Data', '{}') or '{}'))
    except Exception:
        data = query or {}
    rows = _profit_filtered_bets(data)
    groups = {}
    for bet in rows:
        groups.setdefault(str(bet.get('PeriodNo') or ''), []).append(bet)
    out = []
    for period in sorted(groups, reverse=True):
        m = _profit_metrics(groups[period])
        day = _profit_day(groups[period][0].get('BetTime'))
        out.append({'PeriodNo': period, 'LogicDate': day, 'BetCount': m['BetCount'], 'BetMoney': m['BetMoney'],
                    'HoldMoney': m['HoldMoney'], 'MemberResultMoney': m['MemberResultMoney'],
                    'WaterMoney': m['MemberWaterMoney'], 'ProfitMoney': m['AgentProfitMoney']})
    return resp({'DataList': out, 'Details': []})


def api_profit_report_summary(query):
    parent = _profit_parent_row(query)
    rows = _profit_filter_by_parent(_profit_filtered_bets(query), parent)
    groups = _profit_group_by_child(rows, parent)
    data_rows = [_profit_member_summary_row(g, parent) for g in groups]
    all_rows = data_rows + _profit_subtotal_rows(rows, parent) if data_rows else []
    pageindex = _query_int(query or {}, 'pageindex', 1); pagesize = _query_int(query or {}, 'pagesize', 100)
    child_levels = [int((g.get('row') or {}).get('MemberLevel') or 11) for g in groups]
    child_level = min(child_levels) if child_levels else 11
    return resp({'DataList': all_rows, 'PathInfo': _profit_path(query, rows),
                 'ParentLevel': int((parent or {}).get('MemberLevel') or 2), 'ChildLevel': child_level, 'NodeLevel': 1,
                 'PageIndex': pageindex, 'PageSize': pagesize,
                 'PageCount': 1 if all_rows else 0, 'RecordCount': len(data_rows)})


def _profit_category(bet):
    name = str(bet.get('BetNoFullName') or bet.get('BetNoName') or '')
    if ' ' in name:
        return name.split(' ', 1)[0]
    try:
        bn = int(bet.get('BetNo') or 0)
        if 2001 <= bn <= 2003:
            return '冠亚和'
        pos = (bn // 100) % 100
        names = ['冠军', '亚军', '第三名', '第四名', '第五名', '第六名', '第七名', '第八名', '第九名', '第十名']
        if 1 <= pos <= 10:
            return names[pos - 1]
    except Exception:
        pass
    return '其它'


def _profit_ledger_row(name, rows, category_id=0, bet_no=0, childtype=10, last=False):
    m = _profit_metrics(rows); row = _profit_modern_money_fields(m)
    row.update({'NodeId': category_id or bet_no, 'NodeLevel': 1, 'NodeName': name, 'CategoryName': name,
                'MarketCategoryId': category_id, 'BetNo': bet_no, 'GameId': int(rows[0].get('GameId') or GAME_ID) if rows else GAME_ID,
                'ChildType': childtype, 'IsLink': not last, 'IsLastLayer': last,
                'SelfMiddleHoldDiffOddsTotalMone': 0.0})
    return row


def api_profit_ledger_summary(query):
    parent = _profit_parent_row(query)
    rows = _profit_filter_by_parent(_profit_filtered_bets(query), parent)
    report_type = int(_query_value(query or {}, 'reportType', 1) or 1)
    larger_id = str(_query_value(query or {}, 'ledgerlargerid', '') or '')
    # larger 是同 endpoint 的片段口径：按当前节点的直属下级列出层级占成/上缴/佣金差。
    if report_type == 2 or larger_id:
        out = []
        for g in _profit_group_by_child(rows, parent):
            m = _profit_metrics(g['rows'], parent, g.get('row'))
            nickname = str((g.get('row') or {}).get('Nickname') or g['account'])
            out.append({'ParentAccount': g['account'], 'ParentNickname': nickname, 'BetCount': m['BetCount'],
                        'BetMoney': m['BetMoney'], 'MemberResultMoney': m['MemberResultMoney'],
                        'MemberWaterMoney': m['MemberWaterMoney'], 'MemberProfitMoney': m['MemberProfitMoney'],
                        'ChildProfitMoney': m['ChildProfitMoney'], 'ChildHoldMoneyTurnOver': m['ChildHoldMoney'],
                        'ChildProfitMoneyTurnOver': m['ChildProfitMoney'], 'ParentHoldMoneyRate': m['HoldRate'],
                        'ParentHoldMoney': m['HoldMoney'], 'ParentDiffWaterMoney': m['ParentDiffWaterMoney'],
                        'ParentProfitMoney': m['HoldProfitMoney'], 'ParentHoldMoneyTurnOver': m['HoldMoney'],
                        'ParentProfitMoneyTurnOver': m['HoldProfitMoney']})
        if out:
            m = _profit_metrics(rows, parent, None)
            total = dict(out[0])
            total.update({'ParentAccount': '', 'ParentNickname': '', 'BetCount': m['BetCount'], 'BetMoney': m['BetMoney'],
                          'MemberResultMoney': m['MemberResultMoney'], 'MemberWaterMoney': m['MemberWaterMoney'],
                          'MemberProfitMoney': m['MemberProfitMoney'], 'ChildProfitMoney': m['AgentProfitMoney'],
                          'ChildHoldMoneyTurnOver': m['HoldMoney'], 'ChildProfitMoneyTurnOver': m['HoldProfitMoney'],
                          'ParentHoldMoney': m['HoldMoney'], 'ParentDiffWaterMoney': m['MemberWaterMoney'],
                          'ParentProfitMoney': m['HoldProfitMoney'], 'ParentHoldMoneyTurnOver': m['HoldMoney'],
                          'ParentProfitMoneyTurnOver': m['HoldProfitMoney']})
            out += [dict(total), dict(total)]
        return resp({'DataList': out, 'ChildLevel': 11, 'CurrentLevel': 2, 'PageIndex': 1, 'PageSize': 100})
    try:
        cat_filter = int(_query_value(query or {}, 'marketcategoryid', 0) or 0)
    except Exception:
        cat_filter = 0
    cats = {}
    for bet in rows:
        cats.setdefault(_profit_category(bet), []).append(bet)
    names = sorted(cats)
    if cat_filter:
        pick = names[(cat_filter - 1) % len(names)] if names else ''
        detail = {}
        for bet in cats.get(pick, []):
            detail.setdefault(str(bet.get('BetNo') or ''), []).append(bet)
        data_rows = []
        for bn in sorted(detail):
            try:
                bid = int(bn)
            except Exception:
                bid = 0
            data_rows.append(_profit_ledger_row(pick, detail[bn], cat_filter, bid, 12, False))
    else:
        data_rows = [_profit_ledger_row(name, cats[name], i + 1, 0, 10, False) for i, name in enumerate(names)]
    all_rows = data_rows + _profit_subtotal_rows(rows, parent) if data_rows else []
    return resp({'DataList': all_rows, 'PathInfo': _profit_path(query, rows, '分类账'), 'CurrentLevel': 2,
                 'NodeLevel': 1, 'PageIndex': _query_int(query or {}, 'pageindex', 1),
                 'PageSize': _query_int(query or {}, 'pagesize', 100), 'PageCount': 1 if all_rows else 0,
                 'RecordCount': len(data_rows)})


def api_profit_member_summary(query):
    parent = _profit_parent_row(query)
    rows = _profit_filter_by_parent(_profit_filtered_bets(query), parent)
    groups = {}
    for bet in rows:
        groups.setdefault(_profit_day(bet.get('BetTime')), []).append(bet)
    out = []
    for day in sorted(groups, reverse=True):
        m = _profit_metrics(groups[day])
        out.append({'NodeId': 0, 'NodeLevel': 11, 'NodeName': '', 'ReportDay': day, 'PeriodNo': '',
                    'BetCount': m['BetCount'], 'BetMoney': m['BetMoney'], 'MemberDiffOddsAward': 0.0,
                    'MemberProfitMoney': m['MemberProfitMoney'], 'ChildType': 5, 'IsLink': True})
    if out:
        m = _profit_metrics(rows)
        total = {'NodeId': 0, 'NodeLevel': 11, 'NodeName': '', 'ReportDay': '', 'PeriodNo': '',
                 'BetCount': m['BetCount'], 'BetMoney': m['BetMoney'], 'MemberDiffOddsAward': 0.0,
                 'MemberProfitMoney': m['MemberProfitMoney'], 'ChildType': 0, 'IsLink': False}
        out += [dict(total), dict(total)]
    return resp({'DataList': out, 'PathInfo': _profit_path(query, rows), 'ChildLevel': 11, 'NodeLevel': 1,
                 'PageIndex': 1, 'PageCount': 1 if out else 0, 'RecordCount': max(0, len(out) - 2)})


def _profit_detail_parent_entries(bet):
    """detail 动态层级列：按模板 LevelLow=11 到 LevelHigh=2 的顺序输出。
    当前没有赔率差引擎时各层 Odds 先回显会员成交赔率，不伪造差额。
    """
    member = _profit_member_row_for_bet(bet)
    chain = _finance_chain_rows(member)
    by_level = {}
    for row in chain:
        try:
            by_level[int(row.get('MemberLevel') or 0)] = row
        except Exception:
            pass
    odds = float(bet.get('Odds') or 0)
    member_water = _finance_bet_water_rate(bet)
    out = []
    child_water = member_water
    for lv in range(11, 1, -1):
        row = by_level.get(lv)
        if not row:
            out.append({'Id': 0, 'HoldRate': 0, 'WaterRate': 0, 'Odds': odds})
            continue
        if lv == 11:
            hold = 0.0; water = member_water
        else:
            hold = _profit_level_hold_rate(bet, row, lv, parent=False) * 100.0
            wr = _profit_level_water_rate(bet, row, lv)
            water = (wr * 100.0) if wr is not None else child_water
        child_water = water
        out.append({'Id': int(row.get('MemberId') or 0), 'HoldRate': round(hold, 4),
                    'WaterRate': round(water, 4), 'Odds': odds})
    return out


def api_profit_bet_detail(query):
    parent = _profit_parent_row(query)
    rows = _profit_filter_by_parent(_profit_filtered_bets(query), parent)
    gid_filter = str(_query_value(query or {}, 'gameId', '') or '')
    if gid_filter:
        rows = [x for x in rows if str(int(x.get('GameId') or 0)) == gid_filter]
    period = str(_query_value(query or {}, 'periodNo', '') or '')
    if period and period != '0':
        rows = [x for x in rows if str(x.get('PeriodNo') or '') == period]
    result_type = int(_query_value(query or {}, 'reportResult', 0) or 0)
    if result_type == 1:
        rows = [x for x in rows if _profit_bet_member_profit(x) > 0]
    elif result_type == 2:
        rows = [x for x in rows if _profit_bet_member_profit(x) < 0]
    elif result_type == 3:
        rows = [x for x in rows if _profit_bet_member_profit(x) == 0]
    elif result_type == 4:
        rows = [x for x in rows if x.get('IsCancel')]
    rows.sort(key=lambda x: str(x.get('BetTime') or ''), reverse=True)
    out = []
    for bet in rows:
        money = _bet_effective_money(bet); mp = _profit_bet_member_profit(bet)
        out.append({'BetId': bet.get('BetId'), 'GameId': bet.get('GameId'), 'GameName': bet.get('GameName') or game_config(bet.get('GameId')).get('GameName'),
                    'PeriodNo': bet.get('PeriodNo'), 'SerialNo': bet.get('SerialNo', 0), 'HandicapId': bet.get('HandicapId', 'A'),
                    'BetNo': bet.get('BetNo'), 'BetNoName': bet.get('BetNoFullName') or bet.get('BetNoName') or '',
                    'BetTime': bet.get('BetTime'), 'Odds': bet.get('Odds'), 'Odds1': bet.get('Odds'), 'Odds2': 0,
                    'BetMoney': _round_money(money), 'MemberWaterRate': _finance_bet_water_rate(bet),
                    'MemberDiffOddsAward': 0.0, 'MemberProfitMoney': _round_money(mp),
                    'IsWin': 1 if mp > 0 else (2 if mp < 0 else 3), 'ResultStatus': bet.get('ResultStatus') or '',
                    'IsCancel': bool(bet.get('IsCancel')), 'SettleStatus': int(bet.get('SettleStatus') or 0),
                    'IsPrint': bool(bet.get('IsPrint')), 'IsSerial': 0, 'PackageCount': 0, 'ChildItem': bet.get('ChildItem') or [],
                    'Parents': _profit_detail_parent_entries(bet), 'Parent': []})
    if out:
        m = _profit_metrics(rows)
        total = {k: 0 for k in ('BetMoney', 'MemberDiffOddsAward', 'MemberProfitMoney')}
        total.update({'BetMoney': m['BetMoney'], 'MemberProfitMoney': m['MemberProfitMoney'],
                      'HandicapId': '', 'BetNoName': '', 'BetTime': '', 'Odds': '', 'IsCancel': False, 'ChildItem': []})
        out += [dict(total), dict(total)]
    games = [{'GameId': gid, 'GameName': GAME_CONFIGS[gid]['GameName']} for gid in _profit_game_ids(query)]
    current_gid = int(gid_filter) if gid_filter else (games[0]['GameId'] if games else GAME_ID)
    return resp({'DataList': out, 'GameList': games, 'CurrentGameId': current_gid,
                 'PathInfo': _profit_path(query, rows), 'LevelLow': 11, 'LevelHigh': 2,
                 'ChildLevel': 11, 'NodeLevel': 1, 'BetCount': len(rows), 'TotalMoney': _profit_metrics(rows)['BetMoney'],
                 'PageIndex': 1, 'PageCount': 1 if out else 0, 'RecordCount': len(rows), 'Details': []})


def api_profit_contribution(query):
    parent = _profit_parent_row(query)
    rows = _profit_filter_by_parent(_profit_filtered_bets(query), parent)
    groups = _profit_group_by_child(rows, parent)
    base = [_profit_member_summary_row(g, parent) for g in groups]
    total_money = sum(float(x.get('BetMoney') or 0) for x in base)
    total_profit = sum(float(x.get('SelfHoldProfitMoney') or 0) for x in base)
    out = []
    for row in base:
        hold = float(row.get('SelfHoldMoney') or 0); profit = float(row.get('SelfHoldProfitMoney') or 0)
        item = dict(row)
        item.update({'HoldMoney': row['SelfHoldMoney'], 'TotalHoldMoney': row['BetMoney'],
                     'TotalProfitMoney': row['SelfProfitMoney'], 'ContributionProfitMoney': profit,
                     'ContributionProfitPercent': _round_money((profit / total_profit * 100.0) if total_profit else 0.0),
                     'ContributionPercent': round((float(row['BetMoney']) / total_money * 100.0) if total_money else 0.0, 2)})
        out.append(item)
    if out:
        m = _profit_metrics(rows, parent, None)
        sub = {'NodeId': 0, 'NodeLevel': 0, 'NodeName': '', 'ChildId': 0, 'ChildType': 0, 'ChildLevel': 0,
               'ChildAccount': '', 'ChildNickname': '', 'BetCount': m['BetCount'], 'HoldMoney': m['HoldMoney'],
               'TotalHoldMoney': m['BetMoney'], 'TotalProfitMoney': m['AgentProfitMoney'],
               'ContributionProfitMoney': m['HoldProfitMoney'], 'ContributionProfitPercent': 100.0 if m['HoldProfitMoney'] else 0.0,
               'ContributionPercent': 100.0 if m['BetMoney'] else 0.0, 'IsLink': False}
        out += [dict(sub), dict(sub)]
    return resp({'DataList': out, 'PathInfo': _profit_path(query, rows), 'ChildLevel': 11, 'NodeLevel': 1,
                 'PageIndex': 1, 'PageSize': 100, 'PageCount': 1 if out else 0, 'RecordCount': len(groups)})

# ---------- 路由 ----------
def handle(path, query, body, raw_body='', game_id=None, end='member', *, quote_bridge=None):
    # Scope comes from the server, never query parameters; reset even on errors
    # so threaded requests and nested dispatch cannot leak a company catalog.
    token = _OPERATOR_END.set('admin' if end == 'admin' else 'agent')
    try:
        return _handle(path, query, body, raw_body, game_id, end, quote_bridge=quote_bridge)
    finally:
        _OPERATOR_END.reset(token)


def _handle(path, query, body, raw_body='', game_id=None, end='member', *, quote_bridge=None):
    """返回 dict 则由此引擎接管；返回 None 回退静态 mock。path 不含 session 前缀与 /g。"""
    p = path
    if p.startswith('/g/'):
        p = p[2:]
    gid = game_id_from_sources(query, body, {'GameId': game_id} if game_id else None)
    safe_guard = agent_safe_guard_for_path(p, end, query, body or {})
    if safe_guard is not None:
        return safe_guard
    if end == 'admin' and gid == 2001:
        if p.rstrip('/') == '/SettingOddsReduce/GetNoIndividualOddsCompany':
            return _admin_2001_odds_company_fixture(query, configured=False)
        if p.rstrip('/') == '/SettingOddsReduce/GetIndividualOddsCompany':
            return _admin_2001_odds_company_fixture(query, configured=True)
        if p.rstrip('/') == '/SettingOddsReduce/GetSettingOddsReduce':
            selected = _case_value(query, 'SubCompanyId') or _case_value(body, 'SubCompanyId')
            return _admin_2001_odds_reduce_fixture(selected)
        if p.rstrip('/') == '/SettingOddsReduce/GetSettingOddsAutoReduce':
            selected = _case_value(query, 'SubCompanyId') or _case_value(body, 'SubCompanyId')
            return _admin_2001_auto_reduce_fixture(selected)
        if p.rstrip('/') == '/SettingExtra/GetExtraSetting':
            return resp({'CompanyReportQueryLimitDays': 45, 'MiddleReportQueryLimitDays': 30,
                         'MemberLockForNonLoginDays': 15, 'IsUseSafePassword': False})
    if p == '/Bet/GetBetData':
        return api_bet_data(query, body, gid, quote_bridge=quote_bridge, end=end)
    if p == '/Bet/DoBet':
        return api_do_bet(body or {}, raw_body, gid, query)
    if p == '/Member/GetQuickSelectBetOddsData':
        return api_quickselect(query, gid)
    if p == '/Member/UpdateMemberQuickSelect':
        return api_update_member_quickselect(body or {}, gid, query)
    if p == '/Member/MemberInfo':
        return api_member_info(gid, query)
    if p == '/App/GetPersonalInfo':
        return api_personal_info(gid, query)
    if p in ('/Member/GetMemberBindingIp', '/Member/GetMemberBindingIp/'):
        return api_member_binding_ip()
    if p == '/Member/AddMemberBindingIps':
        return api_add_member_binding_ips(body or {})
    if p == '/Member/DeleteMemberBindingIp':
        return api_delete_member_binding_ip(body or {})
    if p == '/Member/ChangePassword':
        if end == 'agent':
            return api_agent_change_password(body or {}, query)
        return api_member_change_password(body or {}, query, end=end)
    if p == '/Member/BindGaOtpCode':
        return api_member_bind_ga_otp(body or {})
    if end == 'agent' and p == '/Member/GetMemberSecurityInfo':
        return api_agent_member_security_info(query)
    if end == 'agent' and p.rstrip('/') == '/Member/GetPersonalSettingInfo':
        return api_agent_personal_setting_info(query, gid)
    if end == 'agent' and p == '/Member/GetSafeCodeNonce':
        return api_agent_safe_code_nonce()
    if end == 'agent' and p == '/Member/SetSafeCode':
        return api_agent_set_safe_code(body or {}, query)
    if end == 'agent' and p == '/Member/SkipSafeCode':
        return api_agent_skip_safe_code(body or {}, query)
    if end == 'agent' and p in ('/Member/ResetSafeCode', '/Member/ResetSafeCode/'):
        return _agent_safe_wrapped(query, body or {}, lambda: api_agent_reset_safe_code(query, body or {}))
    if p == '/H5/Member/GetLoginNonce':
        return api_h5_get_login_nonce()
    if p == '/H5/Member/DoLogin':
        return api_h5_do_login(query, body or {})
    if p == '/H5/Member/Logout':
        return api_h5_logout(query, body or {})
    if p == '/Member/DoLogin':
        return api_agent_do_login(query, body or {})
    if p == '/Member/GetGaQrCode':
        return api_ga_qrcode()
    if p == '/Member/GetMemberList':
        return api_agent_account_list(query, admin=end == 'admin')
    if p == '/SettingSubCompanyOddsReduce/GetSubCompanySettingOddsReduce' or p == '/SettingSubCompanyOddsReduce/GetSubCompanySettingOddsReduce/':
        return api_subcompany_odds_reduce(query, gid)
    if p.rstrip('/') == '/SettingSubCompanyOddsReduce/UpdateSubCompanySettingOddsReduce':
        if end != 'agent':
            return {'Status': 2, 'Data': '不支持此操作'}
        return api_update_subcompany_odds_reduce(body or {}, gid)
    if p == '/SettingSell/GetSettingSellData' or p == '/SettingSell/GetSettingSellData/':
        return api_setting_sell_data(query, gid)
    if p == '/Games/GetHoldMoney' or p == '/Games/GetHoldMoney/':
        return api_games_hold_money(query)
    if p == '/Member/GetLowerMemberCount':
        return api_agent_lower_member_count(query, admin=end == 'admin')
    if p == '/Member/GetLowerMember':
        return api_agent_lower_member(query, admin=end == 'admin')
    if p == '/Member/GetMemberSetting':
        return api_agent_member_setting(query, admin=end == 'admin')
    if p == '/Member/CreateMember' and end == 'agent':
        return _agent_safe_wrapped(query, body or {}, lambda: api_agent_create_member(body or {}, query))
    if p == '/Member/CreateMember':
        return api_agent_create_member(body or {})
    if p.rstrip('/') == '/Member/UpdateMemberSetting':
        if end == 'agent':
            return api_agent_update_member_setting(body or {}, query or {})
        if end == 'admin':
            return api_agent_update_member_setting(body or {})
        return {'Status': 2, 'Data': '不支持此操作'}
    if p == '/SystemLog/GetNoticeLogs':
        return api_system_notice_logs(query)
    if p == '/Member/GetLoginLog':
        return api_member_login_log(query)
    if p == '/Member/GetManageLog':
        return api_member_manage_log(query)
    if p == '/Operator/GetLoginLog' or p == '/Operator/GetLoginLog/':
        return api_operator_login_log(query)
    if p == '/Member/Logout' or p == '/Member/Logout/':
        return api_agent_logout(query, body or {})
    if p == '/Member/GetMemberQuickLimitWater':
        return api_agent_member_quick_limit_water(query, agent_view=end == 'agent')
    if p == '/Member/GetLimitWaterSetting':
        return api_agent_limit_water_setting(query, agent_view=end == 'agent')
    if p.rstrip('/') == '/Member/UpdateMemberLimitWater':
        if end == 'agent':
            return api_agent_update_member_limit_water(body or {}, query or {})
        if end == 'admin':
            return api_agent_update_member_limit_water(body or {})
        return {'Status': 2, 'Data': '不支持此操作'}
    actor_query = query if end == 'agent' else None
    if p in ('/Member/LockMember', '/Member/LockMember/'):
        return _agent_safe_wrapped(query, body or {}, lambda: api_agent_member_status_write(body or {}, 'IsLocked', True, actor_query))
    if p in ('/Member/ResumeLockedMember', '/Member/ResumeLockedMember/'):
        return _agent_safe_wrapped(query, body or {}, lambda: api_agent_member_status_write(body or {}, 'IsLocked', False, actor_query))
    if p in ('/Member/PauseMember', '/Member/PauseMember/'):
        return _agent_safe_wrapped(query, body or {}, lambda: api_agent_member_status_write(body or {}, 'IsPaused', True, actor_query))
    if p in ('/Member/ResumePausedMember', '/Member/ResumePausedMember/'):
        return _agent_safe_wrapped(query, body or {}, lambda: api_agent_member_status_write(body or {}, 'IsPaused', False, actor_query))
    if p in ('/Member/DisableMember', '/Member/DisableMember/'):
        return _agent_safe_wrapped(query, body or {}, lambda: api_agent_member_status_write(body or {}, 'IsDisabled', True, actor_query))
    if p in ('/Member/ResumeDisabledMember', '/Member/ResumeDisabledMember/'):
        return _agent_safe_wrapped(query, body or {}, lambda: api_agent_member_status_write(body or {}, 'IsDisabled', False, actor_query))
    if p == '/Member/GetSaveDraw':
        return api_agent_get_save_draw(query or {})
    if p in ('/Member/DoSaveDraw', '/Member/DoSaveDraw/') and end == 'agent':
        return _agent_safe_wrapped(query, body or {}, lambda: api_agent_do_save_draw(query or {}, body or {}))
    if p in ('/Member/DoSaveDraw', '/Member/DoSaveDraw/'):
        return api_agent_do_save_draw(query or {}, body or {})
    if p == '/Member/GetSaveDrawLog':
        return api_agent_savedraw_log(query or {})
    if p in ('/Member/RecycleBalance', '/Member/RecycleBalance/') and end == 'agent':
        return _agent_safe_wrapped(query, body or {}, lambda: api_agent_recycle_balance(query or {}, body or {}))
    if p in ('/Member/RecycleBalance', '/Member/RecycleBalance/'):
        return api_agent_recycle_balance(query or {}, body or {})
    if p in ('/Member/DeleteMember', '/Member/DeleteMember/'):
        return api_member_delete_dispatch(query, body or {})
    if p in ('/Member/UnCustomAccount', '/Member/UnCustomAccount/'):
        return api_agent_uncustom_account(query, body or {})
    if p == '/Member/SetCustomAccount':
        return api_agent_set_custom_account(body or {}, query)
    if p == '/Member/SkipOtp':
        return api_agent_skip_otp(body or {}, query)
    if p == '/Member/AcceptAgreement':
        return api_member_accept_agreement(query, body or {})
    if p == '/Notice/GetLatestNotices':
        return api_latest_notices(query, end, _notice_viewer_level(query, end))
    if p == '/Notice/GetUpdateData':
        return api_notice_update(query, end, _notice_viewer_level(query, end))
    if p == '/Notice/GetNoticeList':
        return api_agent_notice_list(query, end)
    if p == '/Notice/GetNoticeData':
        return api_agent_notice_data(query, end)
    if p == '/Notice/CreateNoticeData':
        return api_agent_notice_save(body or {}, create=True, end=end)
    if p == '/Notice/UpdateNoticeData':
        return api_agent_notice_save(body or {}, create=False, end=end)
    if p == '/Notice/DeleteNoticeData':
        return api_agent_notice_delete(body or {}, end=end)
    if p == '/FollowBet/GetFollowBetList':
        return api_followbet_list()
    if p == '/FollowBet/GetFollowBetDetail':
        return api_followbet_detail(query)
    if p == '/FollowBet/AddFollowBetSetting':
        return api_followbet_save(body or {}, create=True)
    if p == '/FollowBet/UpdateFollowBetSetting':
        return api_followbet_save(body or {}, create=False)
    if p == '/FollowBet/DeleteFollowBetSetting':
        return api_followbet_delete(body or {})
    if p == '/FollowBet/ChangeStatus':
        return api_followbet_change_status(body or {})
    if p == '/FollowBet/GetFollowBetLog':
        return api_followbet_log(query)
    if end == 'member' and p.rstrip('/') == '/App/GetBetChildList':
        return api_bet_child_list(query)
    if p == '/App/GetBetDetails':
        return api_bet_details(query)
    if p == '/App/GetHistory':
        return api_history(query)
    if end == 'member' and (p == '/App/GetPackageBets' or p == '/App/GetPackageBets/'):
        # 会员端有真实成功证据（空态 schema）；代理端仅裸调错误证据，保持 mock 错误不冒充成功。
        return api_member_package_bets(query, gid)
    if p == '/Member/GetBetDateSummary':
        return api_bet_date_summary(query)
    if p == '/Member/GetBetPeriodSummary':
        return api_bet_period_summary(query)
    if p == '/Member/GetBetDateDetail':
        return api_bet_date_detail(query)
    if p in ('/App/GetDrawResults', '/DrawResult/GetResultList'):
        return api_draw_results(query, gid)
    if p == '/App/GetLatestDrawResult':
        return api_latest_draw(query, gid)
    if p == '/Report/GetReportLimitDays':
        import reporting
        return reporting.limit_days(query)
    if p == '/Report/GetCompanyGames':
        import reporting
        return reporting.resp(reporting.games())
    if p == '/Report/GetPeriodData':
        import reporting
        return reporting.period_data(query)
    if p == '/Report/GetReportSummary':
        import reporting
        return reporting.summary(query, discount=False)
    if p == '/Report/GetReportDiscountSummary':
        import reporting
        return reporting.summary(query, discount=True)
    if p == '/Report/GetLedgerSummary':
        import reporting
        return reporting.ledger(query)
    if p == '/Report/GetReportMemberSummary':
        import reporting
        return reporting.member_summary(query, discount=False)
    if p == '/Report/GetReportDiscountMemberSummary':
        import reporting
        return reporting.member_summary(query, discount=True)
    if p == '/Report/GetReportBetDetail':
        import reporting
        return reporting.detail(query, discount=False)
    if p == '/Report/GetReportDiscountBetDetail':
        import reporting
        return reporting.detail(query, discount=True)
    if p == '/Stat/GetBetData':
        return api_stat_get_bet_data(query, gid, is_admin=end == 'admin')
    if p == '/Stat/SellDetailInitial':
        return api_stat_sell_detail_initial(query, gid)
    if p in ('/Monitor/GetPageInit', '/Monitor/GetPageRefresh'):
        # Refresh returns a zero placeholder, not a change of viewer.
        level = 0 if p == '/Monitor/GetPageRefresh' and end in ('admin', 'agent') else _monitor_viewer_level(end, query)
        return api_monitor_init(query, gid, viewer_level=level, is_admin=end == 'admin', end=end)
    if p == '/Monitor/GetBetList':
        return api_monitor_bet_list(query, gid, viewer_level=_monitor_viewer_level(end, query), is_admin=end == 'admin')
    if p == '/Monitor/GetRealBetList':
        return api_monitor_real_bet_list(query, gid)
    if p == '/Period/FastOpen':
        return api_fast_openclose(True, gid)
    if p == '/Period/FastClose':
        return api_fast_openclose(False, gid)
    if p == '/Monitor/UpdateOdds':
        return api_update_odds(body or {}, gid)
    if p.rstrip('/') == '/Monitor/UpdateStatus':
        if end != 'agent':
            return {'Status': 2, 'Data': '不支持此操作'}
        return api_update_market_status(body or {}, gid, query)
    if p == '/ProfitReport/GetInit' or p == '/ProfitReport/GetInit/':
        return api_profit_report_init(query)
    if p == '/ProfitReport/GetPeriodData':
        return api_profit_report_period_data(query)
    if p == '/ProfitReport/GetReportSummary':
        return api_profit_report_summary(query or {})
    if p == '/ProfitReport/GetLedgerSummary':
        return api_profit_ledger_summary(query or {})
    if p == '/ProfitReport/GetReportMemberSummary':
        return api_profit_member_summary(query or {})
    if p == '/ProfitReport/GetReportBetDetail':
        return api_profit_bet_detail(query or {})
    if p in ('/Report/GetContributionSummery', '/ProfitReport/GetContributionSummery'):
        return api_profit_contribution(query or {})
    pl = p.lower().rstrip('/')
    if pl == '/systemlog/getsystemsettingtypes':
        # Only the company-side 2001 dictionary has a verified nonempty sample.
        if end == 'admin' and gid == 2001:
            return resp({'List': _load_json(os.path.join(BASE, 'systemlog_setting_types_2001.json'), [])})
        return resp({'List': []})
    if pl == '/systemlog/getplaytypes':
        return api_systemlog_playtypes(gid)
    if pl == '/systemlog/getdataperiods':
        return api_systemlog_data_periods(query or {}, gid)
    if pl == '/systemlog/getsubcompanyadjustoddsdata':
        return api_subcompany_adjust_odds_data(query or {}, gid)
    if end == 'admin' and pl in (
            '/systemlog/getpausechangedata',
            '/systemlog/getaccountlog',
            '/systemlog/getopenchangedata',
            '/systemlog/getresultchangedata',
            '/systemlog/getsystemsettingdata'):
        return api_admin_operation_log_empty_page(query or {})
    if p == '/Member/GetActualHoldRate' or p == '/Member/GetActualHoldRate/':
        return api_member_get_actual_hold_rate(query)
    if p == '/Member/UpdateActualHoldRate' or p == '/Member/UpdateActualHoldRate/':
        return api_member_update_actual_hold_rate(body or {})
    if p == '/Member/GetHoldMoneyDiscount' or p == '/Member/GetHoldMoneyDiscount/':
        return api_member_get_hold_money_discount(query)
    if p == '/Member/UpdateHoldMoneyDiscount' or p == '/Member/UpdateHoldMoneyDiscount/':
        return api_member_update_hold_money_discount(body or {})
    if p == '/Member/GetOddsGapSetting' or p == '/Member/GetOddsGapSetting/':
        return api_member_get_odds_gap_setting(query)
    if p == '/Member/UpdateOddsGapSetting' or p == '/Member/UpdateOddsGapSetting/':
        return api_member_update_odds_gap_setting(body or {})
    if p == '/SubCompany/GetSubCompanyList':
        return api_subcompany_list(query)
    if p == '/SubCompany/GetNoSettingSubCompanies':
        return api_subcompany_no_setting(query)
    if p == '/SubCompany/CreateSubCompany':
        return api_subcompany_create(body or {})
    if p == '/SubCompany/UpdateSubCompany':
        return api_subcompany_update(body or {})
    if p == '/SubCompany/Delete':
        return api_subcompany_delete(body or {})
    if p == '/Operator/GetOperatorList':
        return api_operator_list(query)
    if p == '/Operator/GetOperatorData':
        return api_operator_data(query)
    if p == '/Operator/GetLoginLog':
        return api_operator_login_log(query)
    if p == '/Operator/CreateOperator':
        return api_operator_create(body or {}, query)
    if p == '/Operator/UpdateOperator':
        return api_operator_update(body or {}, query)
    if p == '/Operator/UpdateOperatorPassword':
        return api_operator_update_password(body or {}, query)
    if p == '/Operator/UpdateOperatorGroupMapping':
        return api_operator_update_group_mapping(body or {}, query)
    if p in ('/Operator/DisableOperator', '/Operator/DisableOperator/'):
        return api_operator_status_write(body or {}, 'IsDisabled', True, query)
    if p in ('/Operator/EnableOperator', '/Operator/EnableOperator/'):
        return api_operator_status_write(body or {}, 'IsDisabled', False, query)
    if p in ('/Operator/UnlockOperator', '/Operator/UnlockOperator/'):
        return api_operator_status_write(body or {}, 'IsLocked', False, query)
    if p in ('/Operator/ResetMemberBindingIp', '/Operator/ResetMemberBindingIp/'):
        return api_operator_reset_binding(body or {}, 'IsBindingIp', query)
    if p in ('/Operator/ResetMemberBindingOtp', '/Operator/ResetMemberBindingOtp/'):
        return api_operator_reset_binding(body or {}, 'IsBindingOtp', query)
    if p == '/Operator/GetOperatorGroupList':
        return api_operator_group_list(query)
    if p == '/Operator/GetOperatorGroupData':
        return api_operator_group_data(query)
    if p == '/Operator/GetPrivilegeList':
        return api_operator_privilege_list(body or {}, query)
    if p == '/Operator/CreateOperatorGroup':
        return api_operator_group_save(body or {}, create=True, query=query)
    if p == '/Operator/UpdateOperatorGroup':
        return api_operator_group_save(body or {}, create=False, query=query)
    if p == '/Operator/DeleteOperatorGroup':
        return api_operator_group_delete(body or {}, query)
    if p in ('/Games/SetMemberGameSort', '/Games/UnMemberGameSort'):
        mid = _query_value(query or {}, '_local_memberid', '') if end == 'member' else ''
        if p == '/Games/SetMemberGameSort':
            return api_set_member_game_sort(body or {}, mid)
        return api_unset_member_game_sort(mid)
    if p == '/App/GetStatus':
        # 真实 schema（agent 证据）：{MemberCount, IsGameFastClosed}，无 IsOpen/IsPaused。
        member_count = sum(1 for x in _agent_account_rows()
                           if int(x.get('MemberLevel') or 0) == 11 and x.get('IsOnline'))
        return resp({'MemberCount': member_count, 'IsGameFastClosed': _game_fast_closed(_state(), gid)})
    pl = p.lower().rstrip('/')
    if pl == '/waybet/list':
        return api_waybet_list(query, body, gid, all_games=False)
    if pl == '/waybet/alllist':
        return api_waybet_list(query, body, gid, all_games=True)
    if pl == '/waybet/detail':
        return api_waybet_detail(query, body, gid)
    for kind in ('position', 'double', 'dragon', 'draw', 'track'):
        if pl == '/waybet/get%sdetail' % kind:
            return api_waybet_get_edit_detail(kind, query, body, gid)
        if pl == '/waybet/create%s' % kind:
            return api_waybet_save(kind, body, gid, create=True)
        if pl == '/waybet/update%s' % kind:
            return api_waybet_save(kind, body, gid, create=False)
    if pl == '/waybet/delete':
        return api_waybet_delete(body, gid)
    if pl == '/waybet/suspendorrun':
        return api_waybet_switch(body, gid, all_games=False)
    if pl == '/waybet/switchrunstatus':
        return api_waybet_switch(body, gid, all_games=True)
    return None
