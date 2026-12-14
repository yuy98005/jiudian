#!/usr/bin/env python3
"""dev 双代理分支即时注单范围验收：代理只能看本分支，管理端看合并。"""
import argparse
import atexit
import json
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_four_end_consistency as base  # noqa: E402

GAME = 2102
BET_NO = 100201
STAKE = 2
DEV_STATE = Path('/opt/ops/daxin-dev/state.json')
BRANCH_ROWS = [
    {'MemberId': 10003, 'MemberLevel': 2, 'Account': 'devsub2', 'CustomAccount': 'devsub2',
     'IsCustomAccount': True, 'Balance': 0, 'Credit': 0, 'Amount': 0, 'TotalHoldRate': 80,
     'ParentId': 10001, 'ParentLevel': 1,
     'ReturnWaterDone': True, 'OtpDone': True, 'CustomDone': True, 'AgreementDone': True},
    {'MemberId': 20003, 'MemberLevel': 11, 'Account': 'devuser03', 'CustomAccount': 'devuser03',
     'IsCustomAccount': True, 'Balance': 1000, 'Credit': 1000, 'Amount': 1000, 'ParentId': 10003,
     'ParentLevel': 2, 'TotalHoldRate': 0,
     'ReturnWaterDone': True, 'OtpDone': True, 'CustomDone': True, 'AgreementDone': True},
]


def sql(statement):
    return subprocess.run(['sudo', '-n', '-u', 'postgres', 'psql', '-d', 'daxin_dev', '-XAtq',
                           '-v', 'ON_ERROR_STOP=1', '-c', statement], capture_output=True, text=True, check=True).stdout.strip()


def ensure_branch_accounts():
    if sql('SELECT current_database()') != 'daxin_dev':
        raise SystemExit('目标库不是 daxin_dev')
    sql("""
        INSERT INTO accounts (member_id, account, nickname, member_level, parent_id, parent_level, balance, credit, money_type, total_hold_rate, handicap_id, is_custom_account, custom_account)
        VALUES
          (10003, 'devsub2', 'devsub2', 2, 10001, 1, 0, 0, 1, 80, 1, true, 'devsub2'),
          (20003, 'devuser03', 'devuser03', 11, 10003, 2, 1000, 1000, 1, 0, 1, true, 'devuser03')
        ON CONFLICT (member_id) DO UPDATE SET
          account=EXCLUDED.account, nickname=EXCLUDED.nickname, member_level=EXCLUDED.member_level,
          parent_id=EXCLUDED.parent_id, parent_level=EXCLUDED.parent_level,
          total_hold_rate=EXCLUDED.total_hold_rate, custom_account=EXCLUDED.custom_account
    """)
    state = json.loads(DEV_STATE.read_text()) if DEV_STATE.exists() else {'agent_accounts': []}
    rows = state.get('agent_accounts') or []
    by_id = {int(row.get('MemberId') or 0): row for row in rows}
    for row in BRANCH_ROWS:
        if int(row['MemberId']) in by_id:
            by_id[int(row['MemberId'])].update(row)
        else:
            rows.append(dict(row))
    state['agent_accounts'] = rows
    DEV_STATE.write_text(json.dumps(state, ensure_ascii=False, indent=1) + '\n')


def cookie(jar):
    return 'daxin_agent_memberid=' + jar.get('daxin_agent_memberid', '')


def monitor_total(port, jar, game, bet_no):
    result = base.get(port, '/Monitor/GetPageInit?' + urllib.parse.urlencode(
        {'GameId': game, 'MarketTypeIds': '[]'}), cookie(jar))
    rows = ((result.get('Data') or {}).get('MainData') or {}).get('OddsData') or []
    for row in rows:
        if int(row.get('BetNo') or 0) == bet_no:
            return float(row.get('TotalMoney') or 0), result
    return 0.0, result


def monitor_detail_ids(port, jar, game, bet_no):
    result = base.get(port, '/Monitor/GetBetList?' + urllib.parse.urlencode(
        {'GameId': game, 'betNo': bet_no, 'pageIndex': 1, 'pageSize': 100}), cookie(jar))
    rows = (result.get('Data') or {}).get('BetList') or []
    return sorted(int(row.get('BetId') or 0) for row in rows), result


def stat_total(port, jar, game, bet_no):
    result = base.get(port, '/Stat/GetBetData?' + urllib.parse.urlencode(
        {'GameId': game, 'marketTypeIds': '1002'}), cookie(jar))
    rows = (result.get('Data') or {}).get('Datas') or []
    for row in rows:
        if int(row.get('BetNo') or 0) == bet_no:
            return float(row.get('BetMoney') or 0), result
    return 0.0, result


def go_total(session, game, bet_no):
    result = base.go_get('/Monitor/GetPageInit?' + urllib.parse.urlencode(
        {'gameId': game, 'MarketTypeIds': '[]'}), session=session)
    rows = ((result.get('Data') or {}).get('MainData') or {}).get('OddsData') or []
    for row in rows:
        if int(row.get('BetNo') or 0) == bet_no:
            return float(row.get('TotalMoney') or 0), result
    return 0.0, result


def internal_ids(token, game, period, viewer_id):
    query = {'game_id': game, 'period_no': period}
    if viewer_id:
        query['viewer_id'] = viewer_id
    req = urllib.request.Request(base.GO_BASE + '/api/internal/monitor/open-bets?' + urllib.parse.urlencode(query),
                                 headers={'X-Admin-Token': token})
    with urllib.request.urlopen(req, timeout=8) as resp:
        payload = json.loads(resp.read() or b'{}')
    rows = payload.get('Data') or []
    return sorted(int(row.get('BetId') or 0) for row in rows), payload


def insert_bet(member_id, period, odds, tag):
    serial = int(time.time() * 1000) * 100 + int(member_id % 100)
    row = sql("""
        INSERT INTO bets (member_id, game_id, period_no, bet_no, market_type_id, bet_no_name, odds,
                          bet_money, unit_count, total_money, water_rate, bet_status, settle_status,
                          serial_no, handicap_id, finance_snapshot, setting_market_id, item_key, created_at)
        VALUES (%d, %d, '%s', %d, 1002, '第一名 大', %s, %s, 1, %s, 0.865, 1, 0,
                %d, 1, '{}'::jsonb, 11002, '%s', now())
        RETURNING id
    """ % (member_id, GAME, period, BET_NO, odds, STAKE, STAKE, serial, BET_NO))
    bet_id = int(row)
    return bet_id


def place_pair(token):
    deadline = time.time() + 200
    while True:
        cur = base.go_get('/api/draw/current?game_id=%d' % GAME, token).get('Data') or {}
        period = str(cur.get('PeriodNo') or '')
        if period and float(cur.get('DrawCd') or 0) >= 25:
            break
        if time.time() >= deadline:
            raise SystemExit('200 秒内未找到足够长的当前期窗口')
        time.sleep(1)
    quotes = base.go_get('/api/bet/quotes?game_id=%d&handicap_id=1' % GAME, token).get('Data') or {}
    row = next((r for r in quotes.get('Rows') or [] if int(r.get('BetNo') or 0) == BET_NO), None)
    odds = str((row or {}).get('Odds') or '2')
    bet_a = insert_bet(20001, period, odds, 'a')
    bet_b = insert_bet(20003, period, odds, 'b')
    return {'game': GAME, 'period': period, 'bet_a': bet_a, 'bet_b': bet_b,
            'odds': odds, 'stake': STAKE, 'placement': 'direct-sql-open-bet-fixture'}


def login_all():
    _, aa = base.login(base.SIM['agent'], 'devsub', 'x')
    _, ab = base.login(base.SIM['agent'], 'devsub2', 'x')
    password = subprocess.run(
        ['sudo', '-n', 'grep', '^DAXIN_TEST_ZZKK68888_PASSWORD=', '/opt/ops/secrets/daxin-sim-test-accounts.env'],
        capture_output=True, text=True).stdout.split('=', 1)[1].strip()
    admin_res, admin = base.login(base.SIM['admin'], 'zzkk68888', password)
    if admin_res.get('Status') != 1:
        raise SystemExit('管理端登录失败')
    return aa, ab, admin


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    ensure_branch_accounts()
    token = base.admin_token()
    aa, ab, admin = login_all()
    base_aa, _ = monitor_total(base.SIM['agent'], aa, GAME, BET_NO)
    base_ab, _ = monitor_total(base.SIM['agent'], ab, GAME, BET_NO)
    base_admin, _ = monitor_total(base.SIM['admin'], admin, GAME, BET_NO)
    base_go_aa, _ = go_total(aa['daxin_go_session'], GAME, BET_NO)
    base_go_ab, _ = go_total(ab['daxin_go_session'], GAME, BET_NO)
    base_stat_aa, _ = stat_total(base.SIM['agent'], aa, GAME, BET_NO)
    base_stat_ab, _ = stat_total(base.SIM['agent'], ab, GAME, BET_NO)
    base_stat_admin, _ = stat_total(base.SIM['admin'], admin, GAME, BET_NO)
    batch = place_pair(token)
    atexit.register(lambda: sql('DELETE FROM bets WHERE id IN (%d,%d)' % (batch['bet_a'], batch['bet_b'])))
    time.sleep(2.2)
    game = batch['game']
    period = batch['period']
    bet_a = batch['bet_a']
    bet_b = batch['bet_b']
    result = {'passed': False, 'batch': batch, 'checks': {}, 'evidence': {}}
    total_aa, result['evidence']['agent_a_page'] = monitor_total(base.SIM['agent'], aa, game, BET_NO)
    total_ab, result['evidence']['agent_b_page'] = monitor_total(base.SIM['agent'], ab, game, BET_NO)
    total_admin, result['evidence']['admin_page'] = monitor_total(base.SIM['admin'], admin, game, BET_NO)
    detail_aa, result['evidence']['agent_a_detail'] = monitor_detail_ids(base.SIM['agent'], aa, game, BET_NO)
    detail_ab, result['evidence']['agent_b_detail'] = monitor_detail_ids(base.SIM['agent'], ab, game, BET_NO)
    detail_admin, result['evidence']['admin_detail'] = monitor_detail_ids(base.SIM['admin'], admin, game, BET_NO)
    go_aa, result['evidence']['go_agent_a_page'] = go_total(aa['daxin_go_session'], game, BET_NO)
    go_ab, result['evidence']['go_agent_b_page'] = go_total(ab['daxin_go_session'], game, BET_NO)
    stat_aa, result['evidence']['stat_agent_a'] = stat_total(base.SIM['agent'], aa, game, BET_NO)
    stat_ab, result['evidence']['stat_agent_b'] = stat_total(base.SIM['agent'], ab, game, BET_NO)
    stat_admin, result['evidence']['stat_admin'] = stat_total(base.SIM['admin'], admin, game, BET_NO)
    internal_a, result['evidence']['internal_a'] = internal_ids(token, game, period, 10002)
    internal_b, result['evidence']['internal_b'] = internal_ids(token, game, period, 10003)
    internal_all, result['evidence']['internal_all'] = internal_ids(token, game, period, 0)
    result['checks'] = {
        'agent_a_total_only_own': total_aa == base_aa + float(STAKE),
        'agent_b_total_only_own': total_ab == base_ab + float(STAKE),
        'admin_total_combined': total_admin == base_admin + float(STAKE * 2),
        'agent_a_detail_scope': bet_a in detail_aa and bet_b not in detail_aa,
        'agent_b_detail_scope': bet_b in detail_ab and bet_a not in detail_ab,
        'admin_detail_combined': bet_a in detail_admin and bet_b in detail_admin,
        'go_agent_a_total': go_aa == base_go_aa + float(STAKE),
        'go_agent_b_total': go_ab == base_go_ab + float(STAKE),
        'internal_agent_a_scope': bet_a in internal_a and bet_b not in internal_a,
        'internal_agent_b_scope': bet_b in internal_b and bet_a not in internal_b,
        'internal_admin_combined': bet_a in internal_all and bet_b in internal_all,
        'stat_agent_a_scope': stat_aa == base_stat_aa + float(STAKE),
        'stat_agent_b_scope': stat_ab == base_stat_ab + float(STAKE),
        'stat_admin_combined': stat_admin == base_stat_admin + float(STAKE * 2),
    }
    result['observed'] = {'baseline_agent_a': base_aa, 'baseline_agent_b': base_ab, 'baseline_admin': base_admin,
                          'baseline_go_agent_a': base_go_aa, 'baseline_go_agent_b': base_go_ab,
                          'baseline_stat_agent_a': base_stat_aa, 'baseline_stat_agent_b': base_stat_ab,
                          'baseline_stat_admin': base_stat_admin,
                          'stat_agent_a': stat_aa, 'stat_agent_b': stat_ab, 'stat_admin': stat_admin,
                          'total_agent_a': total_aa, 'total_agent_b': total_ab, 'total_admin': total_admin,
                          'detail_agent_a': detail_aa, 'detail_agent_b': detail_ab, 'detail_admin': detail_admin,
                          'go_agent_a': go_aa, 'go_agent_b': go_ab,
                          'internal_agent_a': internal_a, 'internal_agent_b': internal_b,
                          'internal_all': internal_all}
    result['passed'] = all(result['checks'].values())
    sql('DELETE FROM bets WHERE id IN (%d,%d)' % (bet_a, bet_b))
    result['cleanup'] = 'deleted fixture bets %d,%d' % (bet_a, bet_b)
    (args.out / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=1) + '\n')
    print(json.dumps({'passed': result['passed'], 'batch': batch, 'checks': result['checks'],
                      'observed': result['observed']}, ensure_ascii=False, indent=1))
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
