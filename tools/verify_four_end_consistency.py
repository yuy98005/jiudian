#!/usr/bin/env python3
"""四端业务同源验收（dev 环境）：同一批注单在会员、代理、管理端与 Go 账房的一致性。

链路：会员真实登录 → 逐款下注 → 代理/管理端即时注单 vs Go 真值 → 开奖结算 →
分账合计 → 代理报表 vs 库内真值。

用法：
  python3 tools/verify_four_end_consistency.py --out <证据目录> [--games 2103,2001]
  不带 --games 时跑九款。
"""
import argparse
import json
import secrets
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from decimal import Decimal
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding

DEV_ROOT = Path('/opt/ops/daxin-dev')
GO_BASE = 'http://127.0.0.1:19100'
SIM = {'admin': 18682, 'agent': 18683, 'member': 18684}
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/150.0 Safari/537.36'
STAKE = 2
MEMBER_ID, MEMBER_ACCOUNT = 20001, 'devuser01'
AGENT_ID, AGENT_ACCOUNT = 10002, 'devsub'
PICKS = {1: 200201, 2: 100201, 3: 400201, 4: 1300201}
GAME_TYPE = {2001: 1, 2002: 1, 2003: 1, 2102: 2, 2103: 2, 2202: 3, 2203: 3, 2300: 4, 2301: 4}
ALL_GAMES = sorted(GAME_TYPE)


def code_tree():
    for line in (DEV_ROOT / 'code.env').read_text().splitlines():
        if line.startswith('DAXIN_DEV_CODE='):
            return Path(line.split('=', 1)[1].strip())
    raise SystemExit('code.env 缺 DAXIN_DEV_CODE')


def sql(db, statement):
    return subprocess.run(['sudo', '-n', '-u', 'postgres', 'psql', '-d', db, '-XAtq', '-v', 'ON_ERROR_STOP=1',
                           '-c', statement], capture_output=True, text=True, check=True).stdout.strip()


def admin_token():
    out = subprocess.run(['sudo', '-n', 'cat', '/opt/ops/secrets/daxin-dev.env'],
                         capture_output=True, text=True, check=True).stdout
    for line in out.splitlines():
        if line.startswith('DAXIN_ADMIN_TOKEN='):
            return line.split('=', 1)[1].strip()
    raise SystemExit('缺 DAXIN_ADMIN_TOKEN')


def enc(text):
    pem = (code_tree() / 'shared/local_rsa_private.pem').read_bytes()
    key = serialization.load_pem_private_key(pem, password=None).public_key()
    return key.encrypt(text.encode(), padding.PKCS1v15()).hex().upper()


def post(port, path, body, cookies=''):
    headers = {'Content-Type': 'application/x-www-form-urlencoded', 'User-Agent': UA}
    if cookies:
        headers['Cookie'] = cookies
    req = urllib.request.Request('http://127.0.0.1:%d%s' % (port, path),
                                 data=urllib.parse.urlencode(body).encode(), headers=headers)
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read() or b'{}'), resp.headers.get_all('Set-Cookie') or []


def get(port, path, cookies=''):
    headers = {'User-Agent': UA}
    if cookies:
        headers['Cookie'] = cookies
    req = urllib.request.Request('http://127.0.0.1:%d%s' % (port, path), headers=headers)
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read() or b'{}')


def go_get(path, token=None, session=None):
    headers = {'Cookie': 'daxin_go_session=' + session} if session else {'X-Admin-Token': token}
    req = urllib.request.Request(GO_BASE + path, headers=headers)
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read() or b'{}')


def login(port, account, password):
    res, cookies = post(port, '/Member/DoLogin', {'Info': enc(account + ',' + password)})
    jar = {}
    for item in cookies:
        name, _, rest = item.partition('=')
        jar[name.strip()] = rest.split(';')[0].strip()
    return res, jar


def monitor_odds_map(port, cookie, game):
    """即时注单页每投注项注额：MainData.OddsData[].TotalMoney。"""
    res = get(port, '/Monitor/GetPageInit?GameId=%d&MarketTypeIds=%%5B%%5D' % game, cookie)
    data = res.get('Data') or {}
    main = data.get('MainData') or {}
    out = {}
    for row in main.get('OddsData') or []:
        try:
            bet_no = int(row.get('BetNo'))
        except (TypeError, ValueError):
            continue
        money = float(row.get('TotalMoney') or 0)
        if money:
            out[bet_no] = round(out.get(bet_no, 0.0) + money, 2)
    return out


def db_open_stakes(game, period):
    rows = sql('daxin_dev', "SELECT bet_no || '|' || SUM(total_money)::text FROM bets WHERE game_id=%d AND period_no='%s' "
                            "AND settle_status=0 GROUP BY bet_no" % (game, period))
    out = {}
    for line in rows.splitlines():
        if '|' in line:
            bet_no, money = line.split('|', 1)
            out[int(bet_no)] = round(float(money), 2)
    return out


def verify_monitor(game, info, agent_cookie, admin_cookie, token):
    truth = db_open_stakes(game, int(info['period']))
    agent = monitor_odds_map(SIM['agent'], agent_cookie, game)
    admin = monitor_odds_map(SIM['admin'], admin_cookie, game)
    page = go_get('/Monitor/GetPageInit?' + urllib.parse.urlencode(
        {'gameId': game, 'viewer': AGENT_ID, 'MarketTypeIds': '[]'}), token)
    go_map = {}
    for row in ((page.get('Data') or {}).get('MainData') or {}).get('OddsData') or []:
        try:
            bet_no = int(row.get('BetNo'))
        except (TypeError, ValueError):
            continue
        money = float(row.get('TotalMoney') or 0)
        if money:
            go_map[bet_no] = round(go_map.get(bet_no, 0.0) + money, 2)
    own_stake_present = truth.get(info['bet_no'], 0) >= STAKE
    return {'truth': truth, 'agent': agent, 'admin': admin, 'go_api': go_map,
            'agent_ok': own_stake_present and agent == truth,
            'admin_ok': own_stake_present and admin == truth,
            'go_api_ok': own_stake_present and go_map == truth}


def verify_reports(pending, agent_session, admin_session):
    fields = ('BetMoney', 'MemberResultMoney', 'MemberWaterMoney', 'MemberProfitMoney')

    def matches(row, amounts):
        return all(row.get(key) is not None and Decimal(str(row[key])) == Decimal(value)
                   for key, value in zip(fields, amounts))

    def rows(endpoint, session, query):
        result = go_get('/Report/' + endpoint + '?' + urllib.parse.urlencode(query), session=session)
        if result.get('Status') != 1:
            return []
        return (result.get('Data') or {}).get('DataList') or []

    checks = {}
    for game, info in sorted(pending.items()):
        bet_id = int(info['bet_id'])
        truth = sql('daxin_dev', f"""
            SELECT to_char((created_at AT TIME ZONE 'Asia/Shanghai') - interval '4 hours', 'YYYY-MM-DD'),
                   period_no, total_money, profit_money, water_money, profit_money + water_money,
                   (SELECT count(*) FROM balance_logs WHERE member_id = {MEMBER_ID}
                    AND ref_id = bets.id::text AND change_type = 'bet' AND amount = -bets.total_money)
            FROM bets WHERE id = {bet_id} AND member_id = {MEMBER_ID} AND game_id = {game} AND settle_status = 1
        """)
        if not truth:
            checks[str(game)] = {'ok': False, 'bet_id': bet_id}
            continue
        day, period, *values, debit_count = truth.split('|')
        day_start = f"(DATE '{day}' + TIME '04:00') AT TIME ZONE 'Asia/Shanghai'"
        day_end = f"(DATE '{day}' + TIME '04:00' + INTERVAL '1 day') AT TIME ZONE 'Asia/Shanghai'"
        count, *totals = sql('daxin_dev', f"""
            SELECT count(*), sum(total_money), sum(profit_money), sum(water_money), sum(profit_money + water_money)
            FROM bets WHERE member_id = {MEMBER_ID} AND game_id = {game} AND period_no = '{int(period)}'
                AND settle_status = 1 AND created_at >= ({day_start}) AND created_at < ({day_end})
        """).split('|')
        query = dict(startDate=day, endDate=day, gameIds=game, periodNo=period, settleStatus=1)
        summary = [r for r in rows('GetReportSummary', agent_session, query) if r.get('ChildId') == MEMBER_ID]
        summary_ok = (len(summary) == 1 and summary[0].get('BetCount') == int(count)
                      and matches(summary[0], totals)
                      and summary[0].get('MemberBetMoney') is not None
                      and Decimal(str(summary[0]['MemberBetMoney'])) == Decimal(totals[0]))
        detail_query = dict(query, parentId=MEMBER_ID)
        detail_ok = {}
        for role, session in (('agent', agent_session), ('admin', admin_session)):
            detail = [r for r in rows('GetReportBetDetail', session, detail_query) if r.get('BetId') == bet_id]
            detail_ok[role] = (len(detail) == 1 and detail[0].get('GameId') == game
                               and detail[0].get('PeriodNo') == period and detail[0].get('SettleStatus') == 1
                               and matches(detail[0], values))
        checks[str(game)] = {'bet_id': bet_id, 'business_day': day, 'stake': values[0],
                             'db_bet_count': int(count), 'db_total': totals[0],
                             'debit_ok': debit_count == '1', 'agent_summary_ok': summary_ok,
                             'agent_detail_ok': detail_ok['agent'], 'admin_detail_ok': detail_ok['admin'],
                             'ok': debit_count == '1' and summary_ok and all(detail_ok.values())}
    return checks


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--games', default='')
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True)
    games = [int(x) for x in args.games.split(',') if x.strip()] or ALL_GAMES
    report = {'passed': False, 'games': {}, 'checks': {}, 'notes': []}
    token = admin_token()

    # ---- 登录（会员 + 代理 + 管理）----
    mres, mjar = login(SIM['member'], MEMBER_ACCOUNT, 'x')
    if mres.get('Status') != 1:
        raise SystemExit('会员登录失败')
    bridge = mjar['daxin_go_session']
    ares, ajar = login(SIM['agent'], AGENT_ACCOUNT, 'x')
    agent_cookie = 'daxin_agent_memberid=' + ajar.get('daxin_agent_memberid', '')
    admres, admjar = login(SIM['admin'], 'zzkk68888', subprocess.run(
        ['sudo', '-n', 'grep', '^DAXIN_TEST_ZZKK68888_PASSWORD=', '/opt/ops/secrets/daxin-sim-test-accounts.env'],
        capture_output=True, text=True).stdout.split('=', 1)[1].strip())
    admin_cookie = 'daxin_agent_memberid=' + admjar.get('daxin_agent_memberid', '')
    report['checks']['logins'] = {'member': mres.get('Status'), 'agent': ares.get('Status'),
                                  'admin': admres.get('Status')}
    if not all(status == 1 for status in report['checks']['logins'].values()):
        raise SystemExit('三端登录未通过')

    # ---- 逐款等窗口下注 ----
    pending = {}
    monitor_rows = {}
    deadline = time.time() + 600
    while len(pending) < len(games) and time.time() < deadline:
        for game in games:
            if game in pending:
                continue
            try:
                cur = go_get('/api/draw/current?game_id=%d' % game, token).get('Data') or {}
                if cur.get('IsClosed') or float(cur.get('CloseCd') or 0) < 25:
                    continue
                quotes = go_get('/api/bet/quotes?game_id=%d&handicap_id=1' % game, token).get('Data') or {}
                bet_no = PICKS[GAME_TYPE[game]]
                row = next((r for r in quotes.get('Rows') or [] if int(r.get('BetNo') or 0) == bet_no), None)
                if not row or int(row.get('IsPaused') or 0):
                    continue
                period = str(quotes.get('PeriodNo'))
                payload = json.dumps({'BetItems': [{'BetNo': bet_no, 'Odds': str(row.get('Odds')), 'BetMoney': STAKE}],
                                      'PeriodNo': period}, separators=(',', ':'))
                body = urllib.parse.urlencode({'betParams': payload}).encode()
                req = urllib.request.Request(GO_BASE + '/Bet/DoBet', data=body, headers={
                    'Content-Type': 'application/x-www-form-urlencoded',
                    'Cookie': 'daxin_go_session=%s' % bridge,
                    'Idempotency-Key': 'four-end-%s' % secrets.token_hex(4), 'X-Game-Id': str(game)})
                with urllib.request.urlopen(req, timeout=10) as resp:
                    rj = json.loads(resp.read() or b'{}')
                items = ((rj.get('Data') or {}) if isinstance(rj.get('Data'), dict) else {}).get('BetItems') or []
                if rj.get('Status') == 1 and items and int(items[0].get('Status') or 0) == 1:
                    pending[game] = {'bet_id': items[0].get('BetId'), 'period': period, 'bet_no': bet_no}
                    monitor_rows[str(game)] = verify_monitor(game, pending[game], agent_cookie, admin_cookie, token)
            except Exception as exc:  # noqa: BLE001
                report['notes'].append('game %d: %r' % (game, str(exc)[:100]))
        if len(pending) < len(games):
            time.sleep(2)
    report['checks']['all_placed'] = len(pending) == len(games)
    if len(pending) != len(games):
        report['notes'].append('missing: %s' % sorted(set(games) - set(pending)))

    # ---- 即时注单：代理 / 管理 vs Go 真值（未结期）----
    report['games'] = monitor_rows
    for key in ('agent_ok', 'admin_ok', 'go_api_ok'):
        report['checks']['monitor_' + key] = (len(monitor_rows) == len(games)
                                              and all(v[key] for v in monitor_rows.values()))
    (out / 'result.json').write_text(json.dumps(report, ensure_ascii=False, indent=1) + '\n')

    # ---- 等结算 ----
    settled = {}
    settle_deadline = time.time() + 660
    while len(settled) < len(pending) and time.time() < settle_deadline:
        for game, info in pending.items():
            if game in settled:
                continue
            row = sql('daxin_dev', "SELECT settle_status || '|' || COALESCE(result_status,'') FROM bets WHERE id=%s" % info['bet_id'])
            if row.startswith('1|'):
                settled[game] = row.split('|', 1)[1]
        if len(settled) < len(pending):
            time.sleep(4)
    report['checks']['all_settled'] = len(settled) == len(pending)
    report['settled_count'] = len(settled)
    (out / 'result.json').write_text(json.dumps(report, ensure_ascii=False, indent=1) + '\n')

    # ---- 分账合计 100%（每张已结注单）----
    share_bad = []
    for game, info in sorted(pending.items()):
        if game not in settled:
            continue
        total = sql('daxin_dev', "SELECT COALESCE(SUM(hold_rate),0)::text FROM bet_shares WHERE bet_id=%s" % info['bet_id'])
        if abs(float(total or 0) - 100.0) > 0.001:
            share_bad.append({'game': game, 'bet_id': info['bet_id'], 'share_sum': total})
    report['checks']['shares_sum_100'] = not share_bad
    report['checks']['share_bad'] = share_bad

    report['checks']['report'] = verify_reports(
        {game: pending[game] for game in settled}, ajar['daxin_go_session'], admjar['daxin_go_session'])
    report['checks']['report_ok'] = (len(report['checks']['report']) == len(games)
                                     and all(row['ok'] for row in report['checks']['report'].values()))

    report['passed'] = (
        report['checks']['all_placed'] and report['checks']['all_settled']
        and report['checks']['monitor_agent_ok'] and report['checks']['monitor_admin_ok']
        and report['checks']['monitor_go_api_ok'] and report['checks']['shares_sum_100']
        and report['checks']['report_ok'])
    (out / 'result.json').write_text(json.dumps(report, ensure_ascii=False, indent=1) + '\n')
    summary = {k: v for k, v in report['checks'].items() if not isinstance(v, (dict, list))}
    print(json.dumps({'passed': report['passed'], 'checks': summary}, ensure_ascii=False, indent=1))
    for game, v in report['games'].items():
        print(game, 'agent_ok=%s admin_ok=%s go_api_ok=%s truth=%s agent=%s' % (
            v['agent_ok'], v['admin_ok'], v['go_api_ok'], v['truth'], v['agent']))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
