#!/usr/bin/env python3
"""切换后九款游戏会员读链路验收：浏览器同路径（nginx→sim） vs Go 权威接口。

只读：登录 QA 会员、拉取各游戏读接口、登出。不下注、不写库。
输出 sim 与 Go 的一致性比对；证据不含口令/令牌。
"""
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding

GAMES = [2001, 2002, 2003, 2102, 2103, 2202, 2203, 2300, 2301]
BASE = 'http://127.0.0.1'
HOST = 'hq888888.cc'
GO = 'http://127.0.0.1:19000'
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/150.0 Safari/537.36'
ACCOUNT = 'hyqa01'
DATES = ['2026-12-13', '2026-12-14', '2026-12-15']


def load_secret(path, key):
    for line in Path(path).read_text().splitlines():
        if line.startswith(key + '='):
            return line.split('=', 1)[1].strip()
    raise SystemExit('missing secret key: %s in %s' % (key, path))


def enc(text):
    pem = Path('/opt/ops/daxin-release/current/shared/local_rsa_private.pem').read_bytes()
    key = serialization.load_pem_private_key(pem, password=None).public_key()
    return key.encrypt(text.encode(), padding.PKCS1v15()).hex().upper()


class Sim:
    def __init__(self):
        self.jar = CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))

    def req(self, path, method='GET', info=None):
        url = BASE + path
        headers = {'Host': HOST, 'User-Agent': UA, 'X-Requested-With': 'XMLHttpRequest'}
        data = None
        if info is not None:
            data = urllib.parse.urlencode({'Info': info}).encode()
            headers['Content-Type'] = 'application/x-www-form-urlencoded'
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with self.opener.open(req, timeout=15) as r:
                return r.status, json.loads(r.read().decode() or '{}')
        except urllib.error.HTTPError as e:
            try:
                return e.code, json.loads(e.read().decode() or '{}')
            except Exception:
                return e.code, {'Status': -e.code}
        except Exception as e:  # noqa: BLE001
            return 0, {'Status': -1, 'Data': str(e)[:100]}


def go_get(path, token):
    req = urllib.request.Request(GO + path, headers={'X-Admin-Token': token, 'User-Agent': UA})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read().decode() or '{}')
    except urllib.error.HTTPError as e:
        return e.code, {'Status': -e.code}
    except Exception as e:  # noqa: BLE001
        return 0, {'Status': -1, 'Data': str(e)[:100]}


def num(value):
    try:
        return round(float(value), 6)
    except (TypeError, ValueError):
        return None


def cmp_fields(label, sim_row, go_row, keys, out):
    for key in keys:
        sv, gv = sim_row.get(key), go_row.get(key)
        if isinstance(sv, (int, float)) or isinstance(gv, (int, float)):
            if num(sv) != num(gv):
                out.append('%s.%s: sim=%r go=%r' % (label, key, sv, gv))
        elif str(sv) != str(gv):
            out.append('%s.%s: sim=%r go=%r' % (label, key, sv, gv))


def main():
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path('/tmp/postswitch-nine')
    out_dir.mkdir(parents=True, exist_ok=True)
    token = load_secret('/opt/ops/secrets/daxin-go-runtime.env', 'DAXIN_ADMIN_TOKEN')
    password = load_secret('/opt/ops/secrets/daxin-sim-test-accounts.env', 'DAXIN_TEST_HYQA01_PASSWORD')

    result = {'account': ACCOUNT, 'games': {}, 'history': {}, 'passed': True, 'notes': []}
    sim = Sim()

    status, login = sim.req('/Member/DoLogin', method='POST', info=enc(ACCOUNT + ',' + password))
    result['login'] = {'http': status, 'status': login.get('Status')}
    if login.get('Status') != 1:
        result['passed'] = False
        result['notes'].append('login failed')
        (out_dir / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=1))
        print(json.dumps({'passed': False, 'reason': 'login'}))
        return 1

    try:
        # ---- 账户历史（游戏无关，Go 桥接路径不按游戏过滤）----
        qs = urllib.parse.urlencode({'account': ACCOUNT, 'days': 21})
        gh, go_ledger = go_get('/api/internal/member/ledger?' + qs, token)
        sh, sim_hist = sim.req('/App/GetHistory')
        hist_mm = []
        if gh != 200 or go_ledger.get('Status') != 1:
            hist_mm.append('go ledger http/status: %s/%s' % (gh, go_ledger.get('Status')))
        if sh != 200 or sim_hist.get('Status') != 1:
            hist_mm.append('sim history http/status: %s/%s' % (sh, sim_hist.get('Status')))
        if not hist_mm:
            go_days = {r.get('Date'): r for r in (go_ledger.get('Data') or {}).get('Days') or []}
            rows = (sim_hist.get('Data') or {}).get('BetHistory') or []
            day_rows = [r for r in rows if r.get('Date')]
            for row in day_rows:
                ds = row['Date']
                src = go_days.get(ds, {})
                for key in ('BetCount', 'BetMoney', 'WaterMoney', 'ProfitMoney'):
                    if num(row.get(key)) != num(src.get(key) or 0):
                        hist_mm.append('history %s.%s: sim=%r go=%r' % (ds, key, row.get(key), src.get(key)))
            extra = [d for d in go_days if d not in {r['Date'] for r in day_rows}]
            if extra:
                hist_mm.append('go days missing in sim history: %s' % ','.join(sorted(extra)))
        result['history'] = {'passed': not hist_mm, 'mismatches': hist_mm,
                             'sim_http': sh, 'go_http': gh, 'go_days': len(go_days) if not hist_mm or go_days else 0}

        for game in GAMES:
            gres = {'checks': {}, 'passed': True}
            mismatches = []

            # ---- 1. 报价/期号：sim GetBetData(叠加后) vs Go quotes；防开奖滚动重试一次 ----
            for attempt in (1, 2):
                _, q1 = go_get('/api/bet/quotes?game_id=%d&handicap_id=1' % game, token)
                sh, bd = sim.req('/Bet/GetBetData?' + urllib.parse.urlencode({'gameid': game}))
                _, q2 = go_get('/api/bet/quotes?game_id=%d&handicap_id=1' % game, token)
                p1 = (q1.get('Data') or {}).get('PeriodNo')
                p2 = (q2.get('Data') or {}).get('PeriodNo')
                if p1 == p2:
                    break
                time.sleep(1.5)
            mismatches = []
            quote_cmp = {'http': sh, 'period_rolled': p1 != p2}
            if p1 == p2:
                gq, sd = q1.get('Data') or {}, bd.get('Data') or {}
                if bd.get('Status') != 1:
                    mismatches.append('sim GetBetData status %r' % bd.get('Status'))
                else:
                    if num(sd.get('PeriodNo')) != num(gq.get('PeriodNo')):
                        mismatches.append('PeriodNo: sim=%r go=%r' % (sd.get('PeriodNo'), gq.get('PeriodNo')))
                    go_rows = {}
                    for row in gq.get('Rows') or []:
                        try:
                            go_rows[int(row.get('BetNo'))] = row
                        except (TypeError, ValueError):
                            pass
                    sim_rows = {}
                    for row in sd.get('OddsDatas') or []:
                        try:
                            sim_rows[int(row.get('BetNo'))] = row
                        except (TypeError, ValueError):
                            pass
                    common = set(sim_rows) & set(go_rows)
                    diff_odds, diff_pause = 0, 0
                    for bet_no in sorted(common):
                        sr, gr = sim_rows[bet_no], go_rows[bet_no]
                        if num(sr.get('Odds')) != num(gr.get('Odds')):
                            diff_odds += 1
                            if diff_odds <= 3:
                                mismatches.append('odds BetNo %d: sim=%r go=%r' % (bet_no, sr.get('Odds'), gr.get('Odds')))
                        if int(sr.get('IsPaused') or 0) != int(gr.get('IsPaused') or 0):
                            diff_pause += 1
                    sim_only = sorted(set(sim_rows) - set(go_rows))
                    quote_cmp.update({'period_sim': sd.get('PeriodNo'), 'period_go': gq.get('PeriodNo'),
                                      'common_betnos': len(common), 'sim_only_betnos': len(sim_only),
                                      'odds_diffs': diff_odds, 'pause_diffs': diff_pause,
                                      'go_rows': len(go_rows), 'sim_rows': len(sim_rows)})
                    if diff_odds or diff_pause:
                        mismatches.append('odds_diffs=%d pause_diffs=%d' % (diff_odds, diff_pause))
                    if sim_only:
                        mismatches.append('sim-only BetNos count=%d (first %s)' % (len(sim_only), sim_only[:5]))
            else:
                mismatches.append('period rolled during quote comparison')
            quote_cmp['mismatches'] = mismatches
            gres['checks']['quote'] = quote_cmp
            gres['passed'] = gres['passed'] and not mismatches

            # ---- 2. 钱包/未结/最近五笔：sim MemberInfo vs Go heartbeat ----
            mismatches = []
            gh, hb = go_get('/api/internal/member/ledger/heartbeat?' + urllib.parse.urlencode(
                {'account': ACCOUNT, 'game_id': game}), token)
            sh, mi = sim.req('/Member/MemberInfo?' + urllib.parse.urlencode({'gameid': game}))
            info_cmp = {'sim_http': sh, 'go_http': gh}
            if gh != 200 or hb.get('Status') != 1:
                mismatches.append('go heartbeat http/status %s/%s' % (gh, hb.get('Status')))
            if sh != 200 or mi.get('Status') != 1:
                mismatches.append('sim MemberInfo http/status %s/%s' % (sh, mi.get('Status')))
            if not mismatches:
                gs, ss = hb.get('Data') or {}, mi.get('Data') or {}
                for key in ('Credit', 'Balance', 'BetMoney'):
                    if num(ss.get(key)) != num(gs.get(key)):
                        mismatches.append('MemberInfo.%s: sim=%r go=%r' % (key, ss.get(key), gs.get(key)))
                srows = ss.get('BetData') or []
                grows = gs.get('BetData') or []
                if len(srows) != len(grows):
                    mismatches.append('recent count: sim=%d go=%d' % (len(srows), len(grows)))
                else:
                    for i, (sr, gr) in enumerate(zip(srows, grows)):
                        cmp_fields('recent[%d]' % i, sr, gr, ('BetNoFullName', 'BetTime', 'Odds', 'BetMoney'), mismatches)
                info_cmp.update({'sim_balance': num(ss.get('Balance')), 'go_balance': num(gs.get('Balance')),
                                 'sim_unsettled': num(ss.get('BetMoney')), 'go_unsettled': num(gs.get('BetMoney')),
                                 'recent_rows': len(srows)})
            info_cmp['mismatches'] = mismatches
            gres['checks']['member_info'] = info_cmp
            gres['passed'] = gres['passed'] and not mismatches

            # ---- 3. 未结仓：sim GetBetDetails vs Go open ----
            mismatches = []
            gh, op = go_get('/api/internal/member/ledger/open?' + urllib.parse.urlencode(
                {'account': ACCOUNT, 'game_id': game, 'view': 'open'}), token)
            sh, dt = sim.req('/App/GetBetDetails?' + urllib.parse.urlencode({'gameid': game}))
            open_cmp = {'sim_http': sh, 'go_http': gh}
            if gh == 200 and op.get('Status') == 1 and sh == 200 and dt.get('Status') == 1:
                gd, sd = op.get('Data') or {}, dt.get('Data') or {}
                grows = gd.get('Rows') or []
                srows = sd.get('BetDetails') or []
                if len(srows) != len(grows):
                    mismatches.append('open rows: sim=%d go=%d' % (len(srows), len(grows)))
                else:
                    for i, (sr, gr) in enumerate(zip(srows, grows)):
                        if str(sr.get('BetId')) != str(gr.get('BetId')):
                            mismatches.append('open[%d].BetId mismatch' % i)
                        cmp_fields('open[%d]' % i, sr, gr, ('Odds', 'BetMoney'), mismatches)
                open_cmp['rows'] = len(srows)
                if num(sd.get('TotalBetMoney')) is not None and grows or srows:
                    pass
            else:
                mismatches.append('open endpoints http/status sim=%s/%s go=%s/%s' % (
                    sh, dt.get('Status'), gh, op.get('Status')))
            open_cmp['mismatches'] = mismatches
            gres['checks']['open_details'] = open_cmp
            gres['passed'] = gres['passed'] and not mismatches

            # ---- 4/5. 日汇总与明细（passthrough）：sim vs Go 同参数下钻 ----
            for kind, sim_path, go_path, extra in (
                ('date_summary', '/Member/GetBetDateSummary', 'date', {}),
                ('date_detail', '/Member/GetBetDateDetail', 'detail', {}),
                ('period_summary', '/Member/GetBetPeriodSummary', 'period', {}),
            ):
                kind_mm = []
                rows_seen = 0
                for date in DATES:
                    for settle in ('1', '0') if kind != 'period_summary' else ('1',):
                        params = {'account': ACCOUNT, 'date': date, 'game_id': game,
                                  'settle_status': settle, 'page_index': 1, 'page_size': 30}
                        gh, gr = go_get('/api/internal/member/ledger/%s?%s' % (go_path, urllib.parse.urlencode(params)), token)
                        sp = {'date': date, 'gameid': game, 'SettleStatus': settle, 'pageindex': 1, 'pagesize': 30}
                        sh, sr = sim.req('%s?%s' % (sim_path, urllib.parse.urlencode(sp)))
                        if gh != 200 or gr.get('Status') != 1:
                            kind_mm.append('%s %s/%s go http/status %s/%s' % (kind, date, settle, gh, gr.get('Status')))
                            continue
                        if sh != 200 or sr.get('Status') != 1:
                            kind_mm.append('%s %s/%s sim http/status %s/%s' % (kind, date, settle, sh, sr.get('Status')))
                            continue
                        gd = gr.get('Data')
                        sd = sr.get('Data')
                        if kind == 'date_summary':
                            grows = gd if isinstance(gd, list) else (gd or {}).get('Data') or []
                            srows = sd.get('Data') if isinstance(sd, dict) else []
                            rows_seen += len(grows)
                            if len(srows or []) != len(grows):
                                kind_mm.append('%s %s/%s rows sim=%s go=%s' % (kind, date, settle, len(srows or []), len(grows)))
                            else:
                                for i, (srow, grow) in enumerate(zip(srows or [], grows)):
                                    cmp_fields('%s[%d]' % (kind, i), srow, grow,
                                               ('SettleStatus', 'GameId', 'BetCount', 'BetMoney', 'ResultMoney', 'WaterMoney', 'ProfitMoney'), kind_mm)
                        else:
                            # period/detail：sim 整体透传 Go payload，比较关键计数字段
                            if isinstance(gd, dict) and isinstance(sd, dict):
                                rows_seen += int(gd.get('RecordCount') or 0)
                                for key in ('RecordCount', 'TotalBetMoney', 'TotalMemberProfitMoney'):
                                    if key in gd and key in sd and num(sd.get(key)) != num(gd.get(key)):
                                        kind_mm.append('%s %s/%s.%s: sim=%r go=%r' % (kind, date, settle, key, sd.get(key), gd.get(key)))
                                gl = len(gd.get('DataList') or gd.get('Data') or [])
                                sl = len(sd.get('DataList') or sd.get('Data') or [])
                                if gl != sl:
                                    kind_mm.append('%s %s/%s list len sim=%d go=%d' % (kind, date, settle, sl, gl))
                            elif type(gd) is not type(sd):
                                kind_mm.append('%s %s/%s payload type mismatch' % (kind, date, settle))
                gres['checks'][kind] = {'mismatches': kind_mm, 'rows_seen': rows_seen}
                gres['passed'] = gres['passed'] and not kind_mm

            result['games'][str(game)] = gres
            result['passed'] = result['passed'] and gres['passed']

    finally:
        sim.req('/Member/Logout')
        result['logout'] = 'done'

    (out_dir / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=1))
    summary = {
        'passed': result['passed'],
        'games': {g: r['passed'] for g, r in result['games'].items()},
        'history': result['history'].get('passed'),
    }
    print(json.dumps(summary, ensure_ascii=False))
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
