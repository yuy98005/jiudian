#!/usr/bin/env python3
"""切换后九款游戏资金闭环验收（隔离环境）。

私有 PG + 生产版 Go 二进制（DAXIN_DRAW_SOURCE=local）+ 隔离 member sim，
按生产路径语义逐款执行：报价 → 表单 DoBet（X-Game-Id + 桥接 cookie + 幂等键）
→ 扣款/未结/心跳桥接核对 → 等开奖结算 → 派彩退水金额独立复核（sim betno_result
交叉裁决）→ 历史/代理报表一致 → 账本不变量零违规。

运行：python3 tools/run_loopback.py python3 tools/verify_postswitch_funding_loop.py --out <dir>
只访问回环，不碰共享环境。证据不含凭据。
"""
import argparse
import http.client
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GAMES = [2001, 2002, 2003, 2102, 2103, 2202, 2203, 2300, 2301]
# 每类游戏选一个证据充分的简单大小盘：赛车冠亚大 / 时时彩总大 / 快乐彩总数大 / 快三大
PICKS = {1: 200201, 2: 100201, 3: 400201, 4: 1300201}
GAME_TYPE = {2001: 1, 2002: 1, 2003: 1, 2102: 2, 2103: 2, 2202: 3, 2203: 3, 2300: 4, 2301: 4}
MEMBER_ID = 992002
AGENT_ID = 992001
MEMBER_ACCOUNT = 'flmember01'
AGENT_ACCOUNT = 'flagent01'
STAKE = 2


def free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def wait_http(url, timeout=20):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1) as response:
                if response.status < 500:
                    return True
        except Exception:
            time.sleep(0.15)
    return False


def http_json(url, headers=None, timeout=8):
    req = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read().decode() or '{}')


def num(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def main():
    if {name for _, name in socket.if_nameindex()} != {'lo'}:
        raise SystemExit('requires a private loopback-only network namespace')
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)

    work = Path(tempfile.mkdtemp(prefix='daxin-fundloop-', dir='/tmp'))
    shutil.chown(work, user='postgres')
    pg = Path(subprocess.check_output(['pg_config', '--bindir'], text=True).strip())
    pg_port = free_port()

    def command(executable, *rest):
        return ['runuser', '-u', 'postgres', '--', str(pg / executable), *map(str, rest)]

    def run(executable, *rest, **kw):
        result = subprocess.run(command(executable, *rest), cwd='/tmp', timeout=kw.get('timeout', 120),
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if result.returncode != 0:
            raise RuntimeError('%s failed: %s' % (executable, (result.stderr or result.stdout)[-800:]))
        return result.stdout

    def sql(db, statement, fetch=True):
        return run('psql', '-h', work, '-p', str(pg_port), '-d', db, '-XAtq', '-v', 'ON_ERROR_STOP=1',
                   '-c', statement).strip()

    go_proc = member_proc = redis_proc = None
    cluster = work / 'pgdata'
    report = {'passed': False, 'games': {}, 'checks': {}, 'notes': []}
    try:
        # ---- 私有 PostgreSQL ----
        run('initdb', '-D', cluster, '-A', 'trust', '--no-locale', timeout=180)
        run('pg_ctl', '-D', cluster, '-l', work / 'postgres.log', '-o',
            "-c listen_addresses='' -c unix_socket_directories='%s' -p %s" % (work, pg_port), '-w', 'start', timeout=90)
        run('createdb', '-h', work, '-p', str(pg_port), 'fundloop')
        run('psql', '-h', work, '-p', str(pg_port), '-d', 'fundloop', '-Xq', '-v', 'ON_ERROR_STOP=1',
            '-c', 'CREATE ROLE daxin LOGIN')
        migrations = sorted((ROOT / 'daxin-server/migrations').glob('*.sql'))
        if len(migrations) < 17:
            raise RuntimeError('migrations incomplete: %d' % len(migrations))
        for migration in migrations:
            run('psql', '-h', work, '-p', str(pg_port), '-d', 'fundloop', '-Xq', '-v', 'ON_ERROR_STOP=1',
                '-f', migration, timeout=180)
        catalog_sql = work / 'catalog.sql'
        subprocess.run(['python3', 'tools/import_catalog.py', '--sql-only', str(catalog_sql)],
                       cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, timeout=120)
        shutil.chown(catalog_sql, user='postgres')
        run('psql', '-h', work, '-p', str(pg_port), '-d', 'fundloop', '-Xq', '-v', 'ON_ERROR_STOP=1',
            '-f', catalog_sql, timeout=180)

        # 账户链：二级代理(占成90) → 会员，与共享环境结构一致
        sql('fundloop', """
            INSERT INTO accounts (member_id, account, nickname, member_level, parent_id, parent_level,
                                  balance, credit, money_type, total_hold_rate, handicap_id)
            VALUES (%d, '%s', '%s', 2, 0, 0, 0, 0, 1, 90, 1),
                   (%d, '%s', '%s', 11, %d, 2, 1000, 1000, 1, 0, 1);
            INSERT INTO read_source_policies (name, source, enabled, priority, reason, updated_by)
            VALUES ('fundloop-all-go', 'go', true, 300, 'acceptance', 'acceptance');
        """ % (AGENT_ID, AGENT_ACCOUNT, AGENT_ACCOUNT, MEMBER_ID, MEMBER_ACCOUNT, MEMBER_ACCOUNT, AGENT_ID))

        # ---- 隔离 sim 状态（会员+代理）----
        secret = secrets.token_hex(32)
        state_path = work / 'sim-state.json'
        bets_path = work / 'sim-bets.json'
        os.environ.update(DAXIN_STATE_FILE=str(state_path), DAXIN_BETS_FILE=str(bets_path),
                          DAXIN_SESSION_BRIDGE_SECRET=secret)
        for key in ('DAXIN_GO_QUOTE_BASE', 'DAXIN_GO_LEDGER_BASE', 'DAXIN_GO_READ_SOURCE',
                    'DAXIN_GO_READ_STRICT', 'DAXIN_GO_QUOTE_STRICT', 'DAXIN_GO_LEDGER_STRICT',
                    'DAXIN_ADMIN_TOKEN', 'DAXIN_GO_READ_GAMES'):
            os.environ.pop(key, None)
        sys.path.insert(0, str(ROOT / 'shared'))
        import sim  # noqa: E402
        import entry_security  # noqa: E402

        state = sim._state()
        state.update(open=True, paused=False, balance=1000, credit=1000, agent_notices=[], member_sessions={})
        state['agent_accounts'] = [
            {'MemberId': AGENT_ID, 'MemberLevel': 2, 'Account': AGENT_ACCOUNT, 'CustomAccount': AGENT_ACCOUNT,
             'IsCustomAccount': True, 'Balance': 0, 'Credit': 0, 'Amount': 0, 'TotalHoldRate': 90,
             'ReturnWaterDone': True, 'OtpDone': True, 'CustomDone': True, 'AgreementDone': True},
            {'MemberId': MEMBER_ID, 'MemberLevel': 11, 'Account': MEMBER_ACCOUNT, 'CustomAccount': MEMBER_ACCOUNT,
             'IsCustomAccount': True, 'Balance': 1000, 'Credit': 1000, 'Amount': 1000, 'ParentId': AGENT_ID,
             'ParentLevel': 2, 'TotalHoldRate': 0,
             'ReturnWaterDone': True, 'OtpDone': True, 'CustomDone': True, 'AgreementDone': True},
        ]
        sim._save_json(sim.STATE_FILE, state)
        sim._save_json(sim.BETS_FILE, [])
        sid = sim.session_create(MEMBER_ID, 'member')
        bridge_cookie = entry_security.issue_bridge_session(MEMBER_ID, sid, 'member', MEMBER_ACCOUNT)

        # ---- redis + 生产版 Go 二进制（local 开奖源）----
        redis_port = free_port()
        redis_proc = subprocess.Popen(['redis-server', '--bind', '127.0.0.1', '--port', str(redis_port),
                                       '--save', '', '--appendonly', 'no', '--dir', str(work)],
                                      stdout=open(work / 'redis.log', 'wb'), stderr=subprocess.STDOUT)
        go_port = free_port()
        admin_token = secrets.token_hex(24)
        go_env = {
            'PATH': os.environ.get('PATH', '/usr/bin:/bin'), 'HOME': str(work),
            'DAXIN_ENV': 'dev', 'DAXIN_DRAW_SOURCE': 'local', 'DAXIN_AUTH_ALLOW_EMPTY_PASSWORD': 'false',
            'DAXIN_DATABASE_URL': 'host=%s port=%s user=postgres dbname=fundloop sslmode=disable' % (work, pg_port),
            'DAXIN_REDIS_ADDR': '127.0.0.1:%d' % redis_port, 'DAXIN_PORT': str(go_port),
            'DAXIN_ADMIN_TOKEN': admin_token, 'DAXIN_SESSION_BRIDGE_SECRET': secret,
            'DAXIN_BRIDGE_STATE_FILE': str(sim.STATE_FILE),
        }
        go_binary = '/opt/ops/bin/daxin-srv'
        if not Path(go_binary).exists():
            raise RuntimeError('release binary missing')
        go_proc = subprocess.Popen([go_binary], env=go_env, cwd='/tmp',
                                   stdout=open(work / 'go.log', 'wb'), stderr=subprocess.STDOUT)
        if not wait_http('http://127.0.0.1:%d/healthz' % go_port, timeout=25):
            raise RuntimeError('private Go did not become ready; see go.log in workdir')
        go_base = 'http://127.0.0.1:%d' % go_port
        admin_headers = {'X-Admin-Token': admin_token}

        # ---- 隔离 member sim（严格桥接私有 Go）----
        member_port = free_port()
        member_env = dict(os.environ, PORT=str(member_port), DAXIN_SESSION_BRIDGE_SECRET=secret,
                          DAXIN_ADMIN_TOKEN=admin_token,
                          DAXIN_GO_QUOTE_BASE=go_base, DAXIN_GO_LEDGER_BASE=go_base,
                          DAXIN_GO_QUOTE_STRICT='1', DAXIN_GO_LEDGER_STRICT='1',
                          DAXIN_GO_READ_SOURCE='1', DAXIN_GO_READ_STRICT='1')
        member_proc = subprocess.Popen(['python3', str(ROOT / 'daxin-member/server.py')],
                                       env=member_env, cwd='/tmp',
                                       stdout=open(work / 'member.log', 'wb'), stderr=subprocess.STDOUT)
        if not wait_http('http://127.0.0.1:%d/' % member_port, timeout=20):
            raise RuntimeError('member sim did not become ready')

        def sim_get(path):
            conn = http.client.HTTPConnection('127.0.0.1', member_port, timeout=8)
            try:
                conn.request('GET', path, headers={'Cookie': 'daxin_agent_memberid=%s' % member_cookie})
                response = conn.getresponse()
                return response.status, json.loads(response.read() or b'{}')
            finally:
                conn.close()

        member_cookie = entry_security.issue_member_session(MEMBER_ID, sid)

        def do_bet(game_id, bet_no, odds, period_no, key):
            conn = http.client.HTTPConnection('127.0.0.1', go_port, timeout=10)
            payload = json.dumps({'BetItems': [{'BetNo': bet_no, 'Odds': str(odds), 'BetMoney': STAKE}],
                                  'PeriodNo': str(period_no)}, separators=(',', ':'))
            body = urllib.parse.urlencode({'betParams': payload})
            headers = {'Content-Type': 'application/x-www-form-urlencoded',
                       'Cookie': 'daxin_go_session=%s' % bridge_cookie,
                       'Idempotency-Key': key, 'X-Game-Id': str(game_id)}
            try:
                conn.request('POST', '/Bet/DoBet', body=body, headers=headers)
                response = conn.getresponse()
                return response.status, json.loads(response.read() or b'{}')
            finally:
                conn.close()


        def bizdate_at(ts):
            """与 Go businessDate 同口径：东八区 04:00 前归前一业务日。"""
            import datetime as _dt
            tz = _dt.timezone(_dt.timedelta(hours=8))
            return (_dt.datetime.fromtimestamp(ts, tz) - _dt.timedelta(hours=4)).strftime('%Y-%m-%d')

        def draw_current(game_id):
            return http_json('%s/api/draw/current?game_id=%d' % (go_base, game_id)).get('Data') or {}

        # ---- 阶段一：逐款等开盘窗口下注 ----
        pending = {}
        deadline = time.time() + 480
        while len(pending) < len(GAMES) and time.time() < deadline:
            for game in GAMES:
                if game in pending:
                    continue
                try:
                    cur = draw_current(game)
                except Exception:
                    continue
                if cur.get('IsClosed') or num(cur.get('CloseCd') or 0) < 25:
                    continue
                try:
                    quotes = http_json('%s/api/bet/quotes?game_id=%d&handicap_id=1' % (go_base, game)).get('Data') or {}
                    bet_no = PICKS[GAME_TYPE[game]]
                    row = next((r for r in quotes.get('Rows') or [] if int(r.get('BetNo') or 0) == bet_no), None)
                    if not row or int(row.get('IsPaused') or 0):
                        report['notes'].append('game %d pick %d unavailable' % (game, bet_no))
                        continue
                    period_no = str(quotes.get('PeriodNo') or cur.get('PeriodNo'))
                    if not period_no or period_no != str(cur.get('PeriodNo')):
                        continue
                    key = 'fundloop-%d-%s-%s' % (game, period_no, secrets.token_hex(4))
                    status, resp = do_bet(game, bet_no, row.get('Odds'), period_no, key)
                    items = ((resp.get('Data') or {}) if isinstance(resp.get('Data'), dict) else {}).get('BetItems') or []
                    ok = status == 200 and resp.get('Status') == 1 and items and int(items[0].get('Status') or 0) == 1
                    if not ok:
                        report['notes'].append('game %d bet rejected: %r' % (game, str(resp)[:150]))
                        time.sleep(2)
                        continue
                    placed_at = time.time()
                    pending[game] = {
                        'bet_no': bet_no, 'odds': num(row.get('Odds')), 'period': period_no,
                        'bet_id': items[0].get('BetId'), 'serial': items[0].get('SerialNo'),
                        'key': key, 'placed_at': placed_at, 'bizdate': bizdate_at(placed_at),
                    }
                    # 成交后立即核对扣款与桥接未结（极速游戏 75 秒一期，必须逐款即时验，
                    # 不能等全部下注完——否则快盘已结算，未结核对必然假失败）
                    chk = {}
                    for _ in range(6):
                        try:
                            hb = http_json('%s/api/internal/member/ledger/heartbeat?%s' % (
                                go_base, urllib.parse.urlencode({'account': MEMBER_ACCOUNT, 'game_id': game})), admin_headers)
                            break
                        except Exception:
                            time.sleep(0.5)
                    else:
                        hb = {}
                    data = hb.get('Data') or {}
                    chk['debit_exact'] = num(data.get('BetMoney')) == float(STAKE)
                    chk['balance_after_debit'] = num(data.get('Balance'))
                    rows = data.get('BetData') or []
                    chk['recent_has_bet'] = any(num(r.get('BetMoney')) == float(STAKE) for r in rows)
                    sh, detail = sim_get('/App/GetBetDetails?' + urllib.parse.urlencode({'gameid': game}))
                    detail_rows = ((detail.get('Data') or {}).get('BetDetails') or []) if sh == 200 else []
                    chk['sim_open_nonempty'] = len(detail_rows) >= 1
                    chk['sim_open_matches_bet'] = any(str(r.get('BetId')) == str(items[0].get('BetId')) for r in detail_rows)
                    sh2, info = sim_get('/Member/MemberInfo?' + urllib.parse.urlencode({'gameid': game}))
                    info_data = (info.get('Data') or {}) if sh2 == 200 else {}
                    chk['sim_info_unsettled'] = num(info_data.get('BetMoney')) == float(STAKE)
                    chk['sim_info_balance'] = num(info_data.get('Balance')) == num(data.get('Balance'))
                    report['games'].setdefault(str(game), {})['post_bet'] = chk
                except Exception as exc:  # noqa: BLE001
                    report['notes'].append('game %d place error %r' % (game, str(exc)[:120]))
            if len(pending) < len(GAMES):
                time.sleep(2)
        report['checks']['all_placed'] = len(pending) == len(GAMES)
        if len(pending) != len(GAMES):
            report['notes'].append('missing games: %s' % sorted(set(GAMES) - set(pending)))

        (out / 'result.json').write_text(json.dumps(report, ensure_ascii=False, indent=1) + '\n')

        (out / 'result.json').write_text(json.dumps(report, ensure_ascii=False, indent=1) + '\n')

        # ---- 阶段三：等待结算 ----
        settle_deadline = time.time() + 640
        settled = {}
        while len(settled) < len(pending) and time.time() < settle_deadline:
            for game, row in pending.items():
                if game in settled:
                    continue
                row_out = sql('fundloop', "SELECT settle_status || '|' || COALESCE(result_status,'') FROM bets WHERE id=%s" % row['bet_id'])
                if row_out.startswith('1|'):
                    settled[game] = row_out.split('|', 1)[1]
            if len(settled) < len(pending):
                time.sleep(4)
        report['checks']['all_settled'] = len(settled) == len(pending)
        report['settled_count'] = len(settled)

        (out / 'result.json').write_text(json.dumps(report, ensure_ascii=False, indent=1) + '\n')

        # ---- 阶段四：逐款结算金额独立复核 + 桥接一致性 + 报表 ----
        for game, row in sorted(pending.items()):
            gres = report['games'].setdefault(str(game), {})
            chk = {}
            if game not in settled:
                chk['settled'] = False
                gres['settle'] = chk
                continue
            line = sql('fundloop', "SELECT row_to_json(b) FROM bets b WHERE id=%s" % row['bet_id'])
            bet = json.loads(line.splitlines()[0])
            numbers_payload = http_json('%s/api/draw/result?game_id=%d&period_no=%s' % (go_base, game, row['period']))
            numbers = (numbers_payload.get('Data') or {}).get('Numbers') or []
            oracle = sim.betno_result(row['bet_no'], numbers, game)
            go_result_text = str(bet.get('result_status') or '')
            oracle_text = {'win': '赢', 'lose': '输', 'tie': '和'}.get(oracle, '?')
            chk['result_status_match'] = go_result_text == oracle_text
            total = num(bet.get('total_money'))
            odds = num(bet.get('odds'))
            expect_payout = round(total * odds, 6) if oracle == 'win' else (float(total) if oracle == 'tie' else 0.0)
            chk['payout_exact'] = abs(num(bet.get('result_money')) - expect_payout) < 0.0001
            water_rate = num(bet.get('water_rate'))
            expect_water = round(total * water_rate / 100.0, 6)
            chk['water_exact'] = abs(num(bet.get('water_money')) - expect_water) < 0.0001
            logs = sql('fundloop', "SELECT change_type || '|' || amount::text FROM balance_logs WHERE ref_id='%s' ORDER BY id" % row['bet_id'])
            log_rows = [tuple(x.split('|')) for x in logs.splitlines() if '|' in x]
            types = [t for t, _ in log_rows]
            chk['ledger_one_debit'] = types.count('bet') == 1
            chk['ledger_payout_once'] = types.count('payout') == (1 if expect_payout > 0 else 0)
            chk['ledger_water_once'] = types.count('water') == (1 if expect_water > 0 else 0)
            amounts = {t: float(a) for t, a in log_rows}
            if expect_payout > 0:
                chk['ledger_payout_amount'] = abs(amounts.get('payout', 0) - expect_payout) < 0.0001
            if expect_water > 0:
                chk['ledger_water_amount'] = abs(amounts.get('water', 0) - expect_water) < 0.0001
            acct = sql('fundloop', "SELECT balance::text FROM accounts WHERE member_id=%d" % MEMBER_ID)
            last = sql('fundloop', "SELECT balance_after::text FROM balance_logs WHERE member_id=%d ORDER BY id DESC LIMIT 1" % MEMBER_ID)
            chk['wallet_equals_last_ledger'] = abs(float(acct) - float(last)) < 0.0001
            chk['oracle'] = oracle
            chk['numbers_len'] = len(numbers)
            gres['settle'] = chk

            # 结算后桥接一致性：心跳未结清零、最近五笔保留、历史日汇总非空
            time.sleep(2.2)  # 越过 sim 2 秒桥接缓存
            hb = http_json('%s/api/internal/member/ledger/heartbeat?%s' % (
                go_base, urllib.parse.urlencode({'account': MEMBER_ACCOUNT, 'game_id': game})), admin_headers)
            sh, info = sim_get('/Member/MemberInfo?' + urllib.parse.urlencode({'gameid': game}))
            post = {}
            post['sim_unsettled_cleared'] = num(((info.get('Data') or {}).get('BetMoney'))) == num((hb.get('Data') or {}).get('BetMoney'))
            sh, detail = sim_get('/App/GetBetDetails?' + urllib.parse.urlencode({'gameid': game}))
            open_rows = ((detail.get('Data') or {}).get('BetDetails') or []) if sh == 200 else []
            post['open_empty_after_settle'] = len(open_rows) == 0
            bizdate = row.get('bizdate') or bizdate_at(row['placed_at'])
            sh, summary = sim_get('/Member/GetBetDateSummary?' + urllib.parse.urlencode(
                {'date': bizdate, 'gameid': game, 'SettleStatus': 1}))
            gd = http_json('%s/api/internal/member/ledger/date?%s' % (go_base, urllib.parse.urlencode(
                {'account': MEMBER_ACCOUNT, 'date': bizdate, 'game_id': game, 'settle_status': 1})), admin_headers)
            sim_rows = ((summary.get('Data') or {}).get('Data') or []) if sh == 200 else []
            go_rows = gd.get('Data') if isinstance(gd.get('Data'), list) else []
            post['date_summary_nonempty'] = len(go_rows) >= 1
            post['date_summary_matches'] = len(sim_rows) == len(go_rows)
            gres['post_settle'] = post

        (out / 'result.json').write_text(json.dumps(report, ensure_ascii=False, indent=1) + '\n')

        # ---- 阶段五：代理报表一致性（admin token + viewer=代理）----
        rep_chk = {}
        try:
            qs = urllib.parse.urlencode({'viewer': AGENT_ID, 'settleStatus': 1})
            rep = http_json('%s/Report/GetReportSummary?%s' % (go_base, qs), admin_headers)
            data = rep.get('Data')
            rep_chk['http_ok'] = rep.get('Status') == 1
            rep_chk['nonempty'] = bool(data)
            # 报表总投注额应等于九款注额合计（私有库无其他注单）
            total_stake = float(STAKE * len(pending))
            rep_chk['stake_total_expected'] = total_stake
            found = []
            def walk(obj):
                if isinstance(obj, dict):
                    for k, v in obj.items():
                        if isinstance(v, (int, float)) and abs(float(v) - total_stake) < 0.001 and 'Bet' in str(k) and 'Money' in str(k):
                            found.append(str(k))
                        walk(v)
                elif isinstance(obj, list):
                    for item in obj:
                        walk(item)
            walk(data)
            rep_chk['stake_total_found_in_report'] = bool(found)
            rep_chk['matched_fields'] = sorted(set(found))[:4]
        except Exception as exc:  # noqa: BLE001
            rep_chk['error'] = str(exc)[:150]
        report['checks']['agent_report'] = rep_chk

        # ---- 阶段六：账本不变量（复用共享检查器，指向私有库）----
        inv_out = out / 'ledger-invariants.json'
        inv = subprocess.run(['python3', '/opt/ops/daxin-control/check_ledger_invariants.py',
                              '--db', 'fundloop', '--host', str(work), '--port', str(pg_port),
                              '--out', str(inv_out)],
                             capture_output=True, text=True, timeout=120, cwd='/tmp')
        try:
            inv_report = json.loads(inv.stdout)
            report['checks']['ledger_invariants'] = {'passed': inv_report.get('passed'), 'rc': inv.returncode}
        except Exception:
            report['checks']['ledger_invariants'] = {'passed': False, 'rc': inv.returncode,
                                                     'raw': (inv.stdout or inv.stderr)[-300:]}

        # ---- 汇总 ----
        def all_true(mapping):
            return all(v is True for k, v in mapping.items() if isinstance(v, bool))

        games_ok = True
        for game in GAMES:
            gres = report['games'].get(str(game), {})
            post_bet_ok = all_true(gres.get('post_bet', {}))
            settle_ok = all_true(gres.get('settle', {}))
            post_settle_ok = all_true(gres.get('post_settle', {}))
            gres['passed'] = post_bet_ok and settle_ok and post_settle_ok
            games_ok = games_ok and gres['passed']
        report['checks']['agent_report_ok'] = bool(rep_chk.get('http_ok') and rep_chk.get('stake_total_found_in_report'))
        report['passed'] = bool(report['checks'].get('all_placed') and report['checks'].get('all_settled')
                                and games_ok and report['checks']['agent_report_ok']
                                and report['checks']['ledger_invariants'].get('passed'))
        (out / 'result.json').write_text(json.dumps(report, ensure_ascii=False, indent=1) + '\n')
        print(json.dumps({'passed': report['passed'],
                          'games': {g: report['games'].get(str(g), {}).get('passed') for g in GAMES},
                          'settled': report.get('settled_count')}, ensure_ascii=False), flush=True)
        return 0 if report['passed'] else 1
    finally:
        for proc in (go_proc, member_proc, redis_proc):
            if proc is not None:
                proc.terminate()
                try:
                    proc.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    proc.kill()
        subprocess.run(command('pg_ctl', '-D', cluster, '-m', 'fast', '-w', 'stop'),
                       cwd='/tmp', stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
        shutil.rmtree(work, ignore_errors=True)


if __name__ == '__main__':
    raise SystemExit(main())
