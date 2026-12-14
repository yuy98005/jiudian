#!/usr/bin/env python3
"""基于冻结批次 manifest 的快速复核：不重下注、不等开奖，核 frozen 行、分账公式和报表金额。"""
import argparse
import json
import subprocess
import sys
import urllib.parse
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_four_end_consistency as base  # noqa: E402

TOL = Decimal('0.000001')
BET_FIELDS = ('member_id', 'game_id', 'period_no', 'bet_no', 'market_type_id', 'odds', 'bet_money',
              'unit_count', 'total_money', 'water_rate', 'bet_status', 'settle_status', 'result_status',
              'result_money', 'profit_money', 'water_money', 'net_profit_money', 'serial_no', 'handicap_id')
NUMERIC_BET_FIELDS = {'odds', 'bet_money', 'total_money', 'water_rate', 'result_money', 'profit_money',
                      'water_money', 'net_profit_money'}
SHARE_FIELDS = ('level', 'member_id', 'hold_rate', 'upper_hold_sum', 'water_rate', 'odds')
RESULT_FIELDS = ('result_money', 'water_money', 'commission_diff', 'odds_diff', 'profit', 'total_profit',
                 'hold_turnover', 'profit_turnover')


def dec(value):
    return Decimal(str(value))


def same_num(left, right):
    return abs(dec(left) - dec(right)) <= TOL


def sql_rows(statement):
    out = base.sql('daxin_dev', statement)
    return [json.loads(line) for line in out.splitlines() if line.strip()]


def ids_sql(ids):
    return ','.join(str(int(x)) for x in sorted(ids))


def compare_bet_rows(expected_bets):
    ids = [row['id'] for row in expected_bets]
    live = {int(row['id']): row for row in sql_rows(
        'SELECT row_to_json(b) FROM bets b WHERE id IN (%s)' % ids_sql(ids))}
    mismatches = []
    for expected in expected_bets:
        bet_id = int(expected['id'])
        row = live.get(bet_id)
        if not row:
            mismatches.append({'bet_id': bet_id, 'field': 'row', 'expected': 'present', 'actual': 'missing'})
            continue
        for field in BET_FIELDS:
            if field not in expected:
                continue
            exp = expected.get(field)
            got = row.get(field)
            if field in NUMERIC_BET_FIELDS:
                ok = same_num(exp, got)
            else:
                ok = str(exp) == str(got)
            if not ok:
                mismatches.append({'bet_id': bet_id, 'field': field, 'expected': exp, 'actual': got})
    return {'ok': not mismatches, 'mismatches': mismatches, 'rows_checked': len(expected_bets)}


def group_by_bet(rows):
    grouped = {}
    for row in rows:
        grouped.setdefault(int(row['bet_id']), []).append(row)
    for rows_in_bet in grouped.values():
        rows_in_bet.sort(key=lambda row: int(row['level']))
    return grouped


def compare_share_rows(manifest):
    bet_ids = [row['id'] for row in manifest['bets']]
    expected = group_by_bet(manifest.get('bet_shares') or [])
    live = group_by_bet(sql_rows('SELECT row_to_json(s) FROM bet_shares s WHERE bet_id IN (%s)' % ids_sql(bet_ids)))
    mismatches = []
    sums = {}
    for bet_id in sorted(int(x) for x in bet_ids):
        exp_rows = expected.get(bet_id, [])
        got_rows = live.get(bet_id, [])
        sums[str(bet_id)] = sum(dec(row['hold_rate']) for row in got_rows)
        if len(exp_rows) != len(got_rows):
            mismatches.append({'bet_id': bet_id, 'field': 'share_count', 'expected': len(exp_rows), 'actual': len(got_rows)})
            continue
        for exp, got in zip(exp_rows, got_rows):
            for field in SHARE_FIELDS:
                if field in {'hold_rate', 'upper_hold_sum', 'water_rate', 'odds'}:
                    ok = same_num(exp[field], got[field])
                else:
                    ok = int(exp[field]) == int(got[field])
                if not ok:
                    mismatches.append({'bet_id': bet_id, 'level': exp.get('level'), 'field': field,
                                       'expected': exp.get(field), 'actual': got.get(field)})
    sum_bad = {bet_id: str(total) for bet_id, total in sums.items() if abs(total - Decimal('100')) > Decimal('0.000001')}
    return {'ok': not mismatches and not sum_bad, 'mismatches': mismatches,
            'share_sums': {key: str(value) for key, value in sums.items()}, 'sum_bad': sum_bad}


def expected_share_results(bet, shares):
    by_level = {int(row['level']): row for row in shares}
    levels = sorted(by_level)
    hundred = Decimal('100')
    ten4 = Decimal('10000')
    stake = dec(bet['total_money'])
    member_result = dec(bet['profit_money'])
    member_water = dec(bet['water_rate'])
    member_win = str(bet.get('result_status')) == '赢'
    out = {}
    for idx, level in enumerate(levels):
        row = by_level[level]
        if idx == len(levels) - 1:
            child_water = member_water
            child_upper = hundred
            child_odds = dec(row['odds'])
        else:
            child = by_level[levels[idx + 1]]
            child_water = dec(child['water_rate'])
            child_upper = dec(child['upper_hold_sum'])
            child_odds = dec(child['odds'])
        hold = dec(row['hold_rate'])
        upper = dec(row['upper_hold_sum'])
        water_rate = dec(row['water_rate'])
        odds = dec(row['odds'])
        result = -(hold / hundred * member_result)
        water = stake * (water_rate * upper - child_water * child_upper) / ten4
        commission = stake * (water_rate - child_water) * upper / ten4
        odds_diff = Decimal('0')
        if member_win:
            odds_diff = stake * (odds - child_odds) * upper / hundred
        profit = result + water
        out[level] = {
            'result_money': result,
            'water_money': water,
            'commission_diff': commission,
            'odds_diff': odds_diff,
            'profit': profit,
            'total_profit': profit + odds_diff,
            'hold_turnover': stake * upper / hundred,
            'profit_turnover': upper / hundred * (member_result + stake * water_rate / hundred),
        }
    return out


def verify_share_results(manifest):
    bets = {int(row['id']): row for row in manifest['bets']}
    expected_shares = group_by_bet(manifest.get('bet_shares') or [])
    live_results = group_by_bet(sql_rows(
        'SELECT row_to_json(r) FROM bet_share_results r WHERE bet_id IN (%s)' % ids_sql(bets)))
    mismatches = []
    checked = 0
    for bet_id, bet in sorted(bets.items()):
        expected = expected_share_results(bet, expected_shares.get(bet_id, []))
        got_rows = {int(row['level']): row for row in live_results.get(bet_id, [])}
        if sorted(expected) != sorted(got_rows):
            mismatches.append({'bet_id': bet_id, 'field': 'result_levels', 'expected': sorted(expected),
                               'actual': sorted(got_rows)})
            continue
        for level, exp in sorted(expected.items()):
            checked += 1
            got = got_rows[level]
            for field in RESULT_FIELDS:
                if not same_num(exp[field], got[field]):
                    mismatches.append({'bet_id': bet_id, 'level': level, 'field': field,
                                       'expected': str(exp[field]), 'actual': got.get(field)})
    return {'ok': not mismatches, 'mismatches': mismatches, 'rows_checked': checked}


def report_rows(endpoint, session, query):
    result = base.go_get('/Report/' + endpoint + '?' + urllib.parse.urlencode(query), session=session)
    if result.get('Status') != 1:
        return []
    return (result.get('Data') or {}).get('DataList') or []


def verify_agent_parent_amounts(manifest, agent_session):
    checks = {}
    bets = {int(row['id']): row for row in manifest['bets']}
    share_results = group_by_bet(sql_rows(
        'SELECT row_to_json(r) FROM bet_share_results r WHERE bet_id IN (%s)' % ids_sql(bets)))
    for bet_id, bet in sorted(bets.items()):
        created = str(bet['created_at'])[:10]
        day_row = base.sql('daxin_dev', "SELECT to_char((timestamptz '%s' AT TIME ZONE 'Asia/Shanghai') - interval '4 hours','YYYY-MM-DD')" % created)
        day = day_row or created
        query = dict(startDate=day, endDate=day, gameIds=int(bet['game_id']), periodNo=str(bet['period_no']), settleStatus=1)
        rows = [row for row in report_rows('GetReportSummary', agent_session, query)
                if int(row.get('ChildId') or 0) == base.MEMBER_ID]
        level_rows = {int(row['level']): row for row in share_results.get(bet_id, [])}
        direct = level_rows.get(2)
        if not rows or not direct:
            checks[str(bet['game_id'])] = {'ok': False, 'bet_id': bet_id, 'reason': 'missing report row or level2 share result'}
            continue
        row = rows[0]
        stake = dec(bet['total_money'])
        hold_rate = dec(next(r['hold_rate'] for r in manifest['bet_shares']
                             if int(r['bet_id']) == bet_id and int(r['level']) == 2))
        expected = {
            'ParentHoldMoney': stake * hold_rate / Decimal('100'),
            'ParentProfitMoney': dec(direct['profit']),
            'ParentTotalProfitMoney': dec(direct['total_profit']),
            'ParentHoldMoneyTurnOver': dec(direct['hold_turnover']),
            'ParentProfitMoneyTurnOver': -dec(direct['profit_turnover']),
            'ParentOddsDiffMoney': dec(direct['odds_diff']),
        }
        mismatches = []
        for field, want in expected.items():
            if row.get(field) is None or not same_num(row[field], want):
                mismatches.append({'field': field, 'expected': str(want), 'actual': row.get(field)})
        checks[str(bet['game_id'])] = {'ok': not mismatches, 'bet_id': bet_id, 'mismatches': mismatches,
                                       'parent_account': base.AGENT_ACCOUNT}
    return {'ok': all(row['ok'] for row in checks.values()) and len(checks) == len(bets), 'games': checks}


def login_sessions():
    ares, ajar = base.login(base.SIM['agent'], base.AGENT_ACCOUNT, 'x')
    password = subprocess.run(
        ['sudo', '-n', 'grep', '^DAXIN_TEST_ZZKK68888_PASSWORD=', '/opt/ops/secrets/daxin-sim-test-accounts.env'],
        capture_output=True, text=True).stdout.split('=', 1)[1].strip()
    admres, admjar = base.login(base.SIM['admin'], 'zzkk68888', password)
    logins = {'agent': ares.get('Status'), 'admin': admres.get('Status')}
    if not all(status == 1 for status in logins.values()):
        raise SystemExit('代理/管理登录失败: %r' % logins)
    return logins, ajar['daxin_go_session'], admjar['daxin_go_session']


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--batch', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    manifest = json.loads(args.batch.read_text())
    if manifest.get('schema') != 'daxin-four-end-batch-v1':
        raise SystemExit('未知 batch manifest schema')
    args.out.mkdir(parents=True, exist_ok=True)
    result = {'passed': False, 'batch': str(args.batch), 'checks': {}, 'notes': []}
    result['checks']['frozen_integrity'] = compare_bet_rows(manifest['bets'])
    result['checks']['share_rows'] = compare_share_rows(manifest)
    result['checks']['share_results'] = verify_share_results(manifest)
    logins, agent_session, admin_session = login_sessions()
    result['checks']['logins'] = logins
    pending = {}
    for bet in manifest['bets']:
        pending[int(bet['game_id'])] = {'bet_id': int(bet['id']), 'period': str(bet['period_no']),
                                        'bet_no': int(bet['bet_no'])}
    report = base.verify_reports(pending, agent_session, admin_session)
    result['checks']['report'] = report
    result['checks']['report_ok'] = len(report) == len(pending) and all(row.get('ok') for row in report.values())
    result['checks']['agent_parent_amounts'] = verify_agent_parent_amounts(manifest, agent_session)
    result['passed'] = all([
        result['checks']['frozen_integrity']['ok'],
        result['checks']['share_rows']['ok'],
        result['checks']['share_results']['ok'],
        result['checks']['report_ok'],
        result['checks']['agent_parent_amounts']['ok'],
    ])
    (args.out / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=1) + '\n')
    summary = {}
    for key, value in result['checks'].items():
        if key == 'report':
            continue
        if key == 'logins' and isinstance(value, dict):
            summary[key] = all(status == 1 for status in value.values())
        else:
            summary[key] = value if not isinstance(value, dict) else value.get('ok')
    summary['report_ok'] = result['checks']['report_ok']
    print(json.dumps({'passed': result['passed'], 'checks': summary}, ensure_ascii=False, indent=1))
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
