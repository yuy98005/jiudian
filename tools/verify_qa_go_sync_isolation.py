#!/usr/bin/env python3
"""QA 隔离环境 Go 写穿阻断 canary。

验证 group9 在本地 FastClose/调赔确实生效，但不会写穿共享 Go+PostgreSQL。
证据只记录状态/键名/cookie 名，不记录密码、令牌或 cookie 值。
"""
import hashlib
import http.cookiejar
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.parse
import urllib.request

ROOT = Path('/opt/workspaces/other-project')
OUTDIR = ROOT / 'capture-evidence/local-verification/qa-go-sync-isolation'
RESULT = OUTDIR / 'result.json'
GROUP = 9
AGENT_PORT = 18083 + GROUP * 100
GAME_ID = 2001
BET_NO = 201201

sys.path.insert(0, str(ROOT / 'shared'))
import sim  # noqa: E402
from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import padding  # noqa: E402


def load_env_file(fp):
    rows = {}
    try:
        for line in Path(fp).read_text().splitlines():
            if '=' in line and not line.startswith('#'):
                k, v = line.split('=', 1)
                rows[k.strip()] = v.strip()
    except Exception:
        pass
    return rows


def rsa_enc(text):
    pem = (ROOT / 'shared/local_rsa_private.pem').read_bytes()
    key = serialization.load_pem_private_key(pem, password=None).public_key()
    return key.encrypt(text.encode(), padding.PKCS1v15()).hex().upper()


def run_cmd(cmd, timeout=30):
    proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, timeout=timeout)
    return {
        'cmd': cmd, 'returncode': proc.returncode,
        'stdout_tail': '\n'.join(proc.stdout.splitlines()[-8:]),
        'stderr_tail': '\n'.join(proc.stderr.splitlines()[-8:]),
    }


def qa_reset():
    return run_cmd(['python3', 'tools/qa_env.py', 'reset', str(GROUP)], 45)


def qa_stop():
    return run_cmd(['python3', 'tools/qa_env.py', 'stop', str(GROUP)], 20)


def read_pid(end):
    try:
        return int((Path('/opt/ops/qa-env/group%d' % GROUP) / (end + '.pid')).read_text().strip())
    except Exception:
        return 0


def process_env_flags(pid):
    try:
        raw = Path('/proc/%d/environ' % pid).read_bytes().decode('utf-8', errors='ignore')
        parts = raw.split('\0')
        values = {}
        for part in parts:
            if '=' in part:
                k, v = part.split('=', 1)
                values[k] = v
        return {
            'pid': pid,
            'has_DAXIN_ISOLATE_STATE_1': values.get('DAXIN_ISOLATE_STATE') == '1',
            'has_DAXIN_ADMIN_TOKEN': bool(values.get('DAXIN_ADMIN_TOKEN')),
            'has_DAXIN_SESSION_BRIDGE_SECRET': bool(values.get('DAXIN_SESSION_BRIDGE_SECRET')),
        }
    except Exception as exc:
        return {'pid': pid, 'error': type(exc).__name__}


def psql_lines(sql):
    proc = subprocess.run(
        ['sudo', '-u', 'postgres', 'psql', '-d', 'daxin', '-tA', '-F', '\t', '-c', sql],
        capture_output=True, text=True, timeout=10,
    )
    if proc.returncode != 0:
        raise RuntimeError('psql failed: ' + proc.stderr[-200:])
    return proc.stdout.strip()


def go_snapshot():
    sql = (
        "SELECT 'control',game_id::text,is_open::text,COALESCE(updated_by,''),COALESCE(reason,''),COALESCE(updated_at::text,'') "
        "FROM game_controls WHERE game_id=%d "
        "UNION ALL "
        "SELECT 'odds',game_id::text,bet_no::text,odds::text,is_paused::text,COALESCE(updated_at::text,'') "
        "FROM game_odds_overrides WHERE game_id=%d AND bet_no=%d "
        "ORDER BY 1"
    ) % (GAME_ID, GAME_ID, BET_NO)
    return psql_lines(sql)


def admin_read_positive_control(token):
    req = urllib.request.Request(
        'http://127.0.0.1:19000/api/admin/odds?gameId=%d' % GAME_ID,
        headers={'X-Admin-Token': token, 'User-Agent': 'qa-go-sync-isolation/1.0'},
    )
    with urllib.request.urlopen(req, timeout=6) as resp:
        payload = json.loads(resp.read().decode('utf-8'))
        return {
            'http': resp.status,
            'status': payload.get('Status'),
            'rows': len(payload.get('Data') or []),
            'token_len': len(token),
            'token_sha256_8': hashlib.sha256(token.encode()).hexdigest()[:8],
        }


def opener_login(password):
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    body = urllib.parse.urlencode({'Info': rsa_enc('dxqa01,' + password)}).encode()
    req = urllib.request.Request(
        'http://127.0.0.1:%d/Member/DoLogin' % AGENT_PORT,
        data=body,
        headers={'Content-Type': 'application/x-www-form-urlencoded', 'User-Agent': 'qa-go-sync-isolation/1.0'},
    )
    with opener.open(req, timeout=8) as resp:
        payload = json.loads(resp.read().decode('utf-8'))
    return opener, payload, sorted({c.name for c in jar})


def post_json(opener, path, form=None):
    data = None if form is None else urllib.parse.urlencode(form).encode()
    req = urllib.request.Request(
        'http://127.0.0.1:%d%s' % (AGENT_PORT, path),
        data=data,
        method='POST',
        headers={'Content-Type': 'application/x-www-form-urlencoded', 'User-Agent': 'qa-go-sync-isolation/1.0', 'X-Requested-With': 'XMLHttpRequest'},
    )
    with opener.open(req, timeout=8) as resp:
        text = resp.read().decode('utf-8')
        try:
            payload = json.loads(text)
        except Exception:
            payload = {'_non_json_prefix': text[:80]}
        return resp.status, payload


def group_state():
    fp = Path('/opt/ops/qa-env/group%d/state.json' % GROUP)
    return json.loads(fp.read_text()) if fp.exists() else {}


def main():
    OUTDIR.mkdir(parents=True, exist_ok=True)
    started = time.strftime('%Y-%m-%d %H:%M:%S')
    checks = {}
    details = {'boundary': '一次性 QA group9 canary；不触真实站；证据不含密码/令牌/cookie 值'}
    setup = None
    teardown = None
    try:
        setup = qa_reset()
        checks['canary_reset_ok'] = setup['returncode'] == 0
        env_flags = process_env_flags(read_pid('agent'))
        details['agent_process_env_flags'] = env_flags
        checks['agent_env_isolated'] = bool(env_flags.get('has_DAXIN_ISOLATE_STATE_1'))
        checks['agent_env_has_admin_token'] = bool(env_flags.get('has_DAXIN_ADMIN_TOKEN'))

        secrets = load_env_file('/opt/ops/secrets/daxin.env')
        sim_secrets = load_env_file('/opt/ops/secrets/daxin-sim-test-accounts.env')
        token = secrets.get('DAXIN_ADMIN_TOKEN', '')
        password = sim_secrets.get('DAXIN_TEST_DXQA01_PASSWORD', '')
        checks['secret_keys_available'] = bool(token and password)
        if token:
            positive = admin_read_positive_control(token)
            details['go_admin_read_positive_control'] = positive
            checks['go_admin_token_read_ok'] = positive['http'] == 200 and positive['status'] == 1

        before = go_snapshot()
        details['go_rows_before_sha256_12'] = hashlib.sha256(before.encode()).hexdigest()[:12]
        details['go_rows_before_lines'] = len([x for x in before.splitlines() if x])

        opener, login, cookie_names = opener_login(password)
        details['login'] = {'status': login.get('Status'), 'cookie_names': cookie_names}
        checks['canary_login_ok'] = login.get('Status') == 1

        fast_http, fast = post_json(opener, '/Period/FastClose')
        details['fastclose'] = {'http': fast_http, 'status': fast.get('Status'), 'data': fast.get('Data')}
        checks['fastclose_local_status1'] = fast_http == 200 and fast.get('Status') == 1
        st = group_state()
        checks['fastclose_local_state_visible'] = bool((st.get('fast_closed') or {}).get(str(GAME_ID)))

        period = str(sim.period_info(game_id=GAME_ID)['period_no'])
        odds_http, odds = post_json(opener, '/Monitor/UpdateOdds', {
            'oddsDelta': '0.005',
            'betNos': json.dumps([str(BET_NO)]),
            'subCompanyId': '0',
            'periodNo': period,
        })
        details['update_odds'] = {'http': odds_http, 'status': odds.get('Status'), 'data': odds.get('Data'), 'period_suffix': period[-4:]}
        checks['update_odds_local_status1'] = odds_http == 200 and odds.get('Status') == 1
        st = group_state()
        logs = st.get('odds_adjust_logs') or []
        details['local_odds_log_tail'] = {
            'count': len(logs),
            'last_bet_no': (logs[-1] or {}).get('BetNo') if logs else None,
            'last_game_id': (logs[-1] or {}).get('GameId') if logs else None,
        }
        checks['update_odds_local_log_visible'] = bool(logs and int((logs[-1] or {}).get('BetNo') or 0) == BET_NO)

        time.sleep(1.2)
        after = go_snapshot()
        details['go_rows_after_sha256_12'] = hashlib.sha256(after.encode()).hexdigest()[:12]
        details['go_rows_after_lines'] = len([x for x in after.splitlines() if x])
        checks['go_game_controls_unchanged'] = before == after
        # 恢复 canary 本地停押；随后 stop/下一次 reset，不依赖此状态。
        try:
            post_json(opener, '/Period/FastOpen')
        except Exception:
            pass
    except Exception as exc:
        details['exception'] = repr(exc)
        checks['no_exception'] = False
    finally:
        teardown = qa_stop()
        checks['canary_teardown_ok'] = teardown['returncode'] == 0

    passed = all(checks.values())
    payload = {
        'passed': passed,
        'started': started,
        'checks': checks,
        'details': details,
        'setup': setup,
        'teardown': teardown,
    }
    RESULT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'passed': passed, 'checks': checks, 'result': str(RESULT)}, ensure_ascii=False, indent=2))
    return 0 if passed else 1


if __name__ == '__main__':
    sys.exit(main())
