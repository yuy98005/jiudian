"""Fixed synthetic settled-history seed for RIZ-1329."""

import copy
import json
from datetime import datetime
from zoneinfo import ZoneInfo


DATE = '2026-12-10'
MEMBER_ID = 4330044
ACCOUNT = 'hyqa03'
GAMES = (
    (2001, 200201, 931001),
    (2102, 100201, 931002),
    (2202, 400201, 931003),
    (2300, 1300104, 931004),
)


def member():
    return {
        'MemberId': MEMBER_ID,
        'Account': ACCOUNT,
        'CustomAccount': ACCOUNT,
        'MemberLevel': 11,
        'IsCustomAccount': True,
        'Balance': 100,
        'Credit': 100,
    }


def rows():
    out = []
    for index, (game_id, bet_no, bet_id) in enumerate(GAMES, 1):
        amount = index * 10
        out.append({
            'MemberId': MEMBER_ID,
            'Account': ACCOUNT,
            'GameId': game_id,
            'BetId': bet_id,
            'PeriodNo': '20261210%03d' % index,
            'BetTime': DATE + ' 10:00:00',
            'BetNo': bet_no,
            'BetNoName': 'QA settled fixture',
            'BetNoFullName': 'QA settled fixture',
            'BetMoney': amount,
            'TotalBetMoney': amount,
            'Odds': 2.0,
            'ResultMoney': amount * 2,
            'MemberProfitMoney': amount,
            'MemberWaterMoney': 0,
            'ResultStatus': '赢',
            'BetStatus': 1,
            'SettleStatus': 1,
            'IsCancel': False,
            'HandicapName': 'A',
        })
    return copy.deepcopy(out)


def state():
    frozen = int(datetime(2026, 12, 12, 12, 0, tzinfo=ZoneInfo('Asia/Shanghai')).timestamp())
    return {
        'agent_accounts': [member()],
        'open': True,
        'paused': False,
        'time_freeze_ts': frozen,
    }


def canonical():
    return json.dumps({'state': state(), 'rows': rows()}, ensure_ascii=False,
                      sort_keys=True, separators=(',', ':'))
