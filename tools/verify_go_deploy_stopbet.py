#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Go 部署级验收：代理停押 → Go 拒单 → 恢复 → 下注成功 → 跨端核对。

真实操作生产 Go 服务（127.0.0.1:19000）：
1. 登录拿 JWT
2. 取当前期号 + 基线余额
3. 停押（UPDATE game_controls is_open=false）
4. 下注 → 期望被拒（该游戏已人工收盘）
5. 恢复开盘
6. 下注 → 期望成功，扣款 2 元
7. 核对余额/注单
8. 恢复 game_controls 原状态
"""
import json, os, subprocess, sys, time
from pathlib import Path
import urllib.request

ROOT = Path('/opt/workspaces/other-project')
OUTDIR = ROOT / 'capture-evidence/local-verification/go-deploy-stopbet'
OUTDIR.mkdir(parents=True, exist_ok=True)
BASE = 'http://127.0.0.1:19000'
ACCOUNT = 'huiyuan1111'
GAME_ID = 2001
BET_NO = 200201
BET_MONEY = 2
ODDS = 2.1982


def load_env():
    """从 secrets 读取会员密码，不打印。"""
    env = {}
    p = Path('/opt/ops/secrets/daxin.env')
    if p.exists():
        for line in p.read_text(encoding='utf-8').splitlines():
            if '=' in line and not line.startswith('#'):
                k, v = line.split('=', 1)
                env[k.strip()] = v.strip()
    return env


def api(method, path, token=None, body=None):
    url = BASE + path
    data = None
    headers = {'Content-Type': 'application/json'}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    if body is not None:
        data = json.dumps(body).encode('utf-8')
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, json.loads(r.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode('utf-8'))
        except Exception:
            return e.code, {}


def psql(sql):
    r = subprocess.run(['sudo', '-u', 'postgres', 'psql', '-d', 'daxin', '-t', '-A', '-c', sql],
                       capture_output=True, text=True, timeout=15)
    return r.stdout.strip(), r.stderr.strip()


def st(steps, name, ok, **detail):
    d = {'name': name, 'passed': bool(ok)}
    d.update(detail)
    steps.append(d)
    print(('PASS' if ok else 'FAIL'), name, json.dumps(detail, ensure_ascii=False)[:300], flush=True)


def main():
    env = load_env()
    password = env.get('DAXIN_SIM_MEMBER_PASSWORD', '')
    result = {'passed': False, 'steps': [], 'game_id': GAME_ID}
    original_open = None
    try:
        # 登录
        status, login = api('POST', '/api/auth/login', body={'account': ACCOUNT, 'password': password})
        token = ((login or {}).get('Data') or {}).get('Token')
        st(result['steps'], 'go_login', bool(token), status=status, account=ACCOUNT)
        if not token:
            raise RuntimeError('login failed: %r' % login)

        # 当前期 + 余额
        status, cur = api('GET', '/api/draw/current?game_id=%d' % GAME_ID, token=token)
        cur_data = (cur or {}).get('Data') or {}
        period_no = cur_data.get('PeriodNo')
        is_closed = cur_data.get('IsClosed')
        st(result['steps'], 'go_current_period', bool(period_no) and not is_closed,
           period_no=period_no, is_closed=is_closed, close_cd=cur_data.get('CloseCd'))
        if not period_no or is_closed:
            raise RuntimeError('game closed, cannot start stop-bet test')

        # 基线余额（从 DB）
        bal_raw, _ = psql("SELECT balance FROM accounts WHERE member_id=4327489;")
        balance_before = float(bal_raw or 0)
        st(result['steps'], 'go_baseline_balance', balance_before > 0, balance=balance_before)

        # 记录原 game_controls 状态
        open_raw, _ = psql("SELECT is_open FROM game_controls WHERE game_id=%d;" % GAME_ID)
        original_open = (open_raw.strip().lower() == 't')

        # 停押
        psql("UPDATE game_controls SET is_open=false, updated_by='devin-deploy-accept', reason='stopbet test' WHERE game_id=%d;" % GAME_ID)
        open_after, _ = psql("SELECT is_open FROM game_controls WHERE game_id=%d;" % GAME_ID)
        st(result['steps'], 'go_stopbet_applied', open_after.strip().lower() == 'f', is_open=open_after)

        # 停押下注 → 应拒
        status, resp = api('POST', '/Bet/DoBet', token=token, body={
            'gameId': GAME_ID, 'periodNo': period_no,
            'betItems': [{'betNo': BET_NO, 'betNoFullName': '冠亚和 大', 'odds': ODDS, 'betMoney': BET_MONEY}],
        })
        status_val = (resp or {}).get('Status')
        msg = str((resp or {}).get('Data') or '')
        bal_after_reject, _ = psql("SELECT balance FROM accounts WHERE member_id=4327489;")
        bal_after_reject = float(bal_after_reject or 0)
        st(result['steps'], 'go_stopbet_rejects_bet',
           status_val == 2 and '人工收盘' in msg and abs(bal_after_reject - balance_before) < 0.001,
           status=status_val, message=msg[:120], before=balance_before, after=bal_after_reject)

        # 恢复开盘
        psql("UPDATE game_controls SET is_open=true, updated_by='devin-deploy-accept', reason='restore after stopbet test' WHERE game_id=%d;" % GAME_ID)
        open_restored, _ = psql("SELECT is_open FROM game_controls WHERE game_id=%d;" % GAME_ID)
        st(result['steps'], 'go_restore_applied', open_restored.strip().lower() == 't', is_open=open_restored)

        # 恢复后下注 → 应成功
        # 重新取当前期（可能翻期）
        status, cur2 = api('GET', '/api/draw/current?game_id=%d' % GAME_ID, token=token)
        cur2_data = (cur2 or {}).get('Data') or {}
        period2 = cur2_data.get('PeriodNo')
        if cur2_data.get('IsClosed'):
            # 等待下一期开盘
            for _ in range(30):
                time.sleep(3)
                status, cur2 = api('GET', '/api/draw/current?game_id=%d' % GAME_ID, token=token)
                cur2_data = (cur2 or {}).get('Data') or {}
                if cur2_data.get('PeriodNo') and not cur2_data.get('IsClosed'):
                    period2 = cur2_data.get('PeriodNo')
                    break
        status, resp2 = api('POST', '/Bet/DoBet', token=token, body={
            'gameId': GAME_ID, 'periodNo': period2,
            'betItems': [{'betNo': BET_NO, 'betNoFullName': '冠亚和 大', 'odds': ODDS, 'betMoney': BET_MONEY}],
        })
        status2 = (resp2 or {}).get('Status')
        data2 = (resp2 or {}).get('Data') or {}
        bal_after_bet, _ = psql("SELECT balance FROM accounts WHERE member_id=4327489;")
        bal_after_bet = float(bal_after_bet or 0)
        st(result['steps'], 'go_bet_succeeds_after_restore',
           status2 == 1 and abs((balance_before - BET_MONEY) - bal_after_bet) < 0.001,
           status=status2, period=period2, before=balance_before, after=bal_after_bet,
           betid=(data2.get('BetId') if isinstance(data2, dict) else None))

        # 核对注单
        bets_raw, _ = psql("SELECT id, period_no, bet_no, bet_money, bet_status FROM bets WHERE member_id=4327489 AND game_id=%d ORDER BY id DESC LIMIT 3;" % GAME_ID)
        st(result['steps'], 'go_bet_recorded', bool(bets_raw), db_rows=bets_raw[:200])

        # history API 同单
        status, hist = api('GET', '/api/bet/history?limit=5', token=token)
        hrows = (hist or {}).get('Data') or []
        hit = next((x for x in hrows if int(x.get('GameId') or 0) == GAME_ID and float(x.get('BetMoney') or 0) == BET_MONEY), None)
        st(result['steps'], 'go_history_visible', bool(hit),
           betid=(hit or {}).get('BetId'), period=(hit or {}).get('PeriodNo'))
    except Exception as e:
        result['exception'] = repr(e)
        print('EXCEPTION', repr(e), flush=True)
    finally:
        # 恢复原 game_controls 状态
        if original_open is not None:
            psql("UPDATE game_controls SET is_open=%s, updated_by='devin-deploy-accept', reason='restore original' WHERE game_id=%d;"
                 % ('true' if original_open else 'false', GAME_ID))
            restored, _ = psql("SELECT is_open FROM game_controls WHERE game_id=%d;" % GAME_ID)
            result['controls_restored_to'] = restored
    result['passed'] = all(x['passed'] for x in result['steps']) and not result.get('exception')
    (OUTDIR / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'passed': result['passed'],
                      'steps': [(x['name'], x['passed']) for x in result['steps']],
                      'exception': result.get('exception'),
                      'controls_restored_to': result.get('controls_restored_to')}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
