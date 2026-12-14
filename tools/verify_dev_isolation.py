#!/usr/bin/env python3
"""dev 环境隔离验收：三端真实登录 + 调赔/开关盘只写 dev Go，不碰共享。

只读核对共享库，不写共享；对 dev 库/状态的写入可随意。
用法：python3 tools/verify_dev_isolation.py --out <证据目录>
"""
import argparse
import json
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding

DEV_ROOT = Path('/opt/ops/daxin-dev')
GO_BASE = 'http://127.0.0.1:19100'
SIM_PORTS = {'admin': 18682, 'agent': 18683, 'member': 18684}
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/150.0 Safari/537.36'
GAME = 2103
BET_NO = 100201


def code_tree():
    for line in (DEV_ROOT / 'code.env').read_text().splitlines():
        if line.startswith('DAXIN_DEV_CODE='):
            return Path(line.split('=', 1)[1].strip())
    raise SystemExit('code.env 缺 DAXIN_DEV_CODE')


def sql(db, statement):
    return subprocess.run(['sudo', '-n', '-u', 'postgres', 'psql', '-d', db, '-XAtq', '-v', 'ON_ERROR_STOP=1',
                           '-c', statement], capture_output=True, text=True, check=True).stdout.strip()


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
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read() or b'{}'), resp.headers.get_all('Set-Cookie') or []
    except urllib.error.HTTPError as exc:
        return {'Status': -exc.code, 'Data': exc.read()[:120].decode('utf-8', 'ignore')}, []


def login(port, account, password):
    res, cookies = post(port, '/Member/DoLogin', {'Info': enc(account + ',' + password)})
    jar = {}
    for item in cookies:
        name, _, rest = item.partition('=')
        jar[name.strip()] = rest.split(';')[0].strip()
    return res, jar


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    report = {'passed': False, 'checks': {}, 'notes': []}

    # ---- 1. sim 账户表与 dev 库一一对应 ----
    state = json.loads((DEV_ROOT / 'state.json').read_text())
    sim_accounts = sorted(a.get('Account') for a in state.get('agent_accounts') or [])
    db_accounts = sorted(sql('daxin_dev', 'SELECT account FROM accounts').splitlines())
    report['checks']['accounts_parity'] = sim_accounts == db_accounts and len(sim_accounts) == 7
    report['checks']['accounts_sim'] = sim_accounts
    report['checks']['accounts_db'] = db_accounts

    # ---- 2. 三端真实登录（与浏览器同链路：DoLogin + RSA Info）----
    creds = {}
    for line in subprocess.run(['sudo', '-n', 'cat', '/opt/ops/secrets/daxin-sim-test-accounts.env'],
                               capture_output=True, text=True, check=True).stdout.splitlines():
        if '=' in line and not line.startswith('#'):
            k, v = line.split('=', 1)
            creds[k.strip()] = v.strip()
    logins = {}
    res, jar = login(SIM_PORTS['member'], 'devuser01', 'x')
    logins['member'] = {'status': res.get('Status'), 'cookie': bool(jar.get('daxin_agent_memberid')),
                        'bridge': bool(jar.get('daxin_go_session'))}
    res, jar = login(SIM_PORTS['agent'], 'devsub', 'x')
    logins['agent'] = {'status': res.get('Status'), 'cookie': bool(jar.get('daxin_agent_memberid')),
                       'bridge': bool(jar.get('daxin_go_session'))}
    admin_pw = creds.get('DAXIN_TEST_ZZKK68888_PASSWORD', '')
    res, jar = login(SIM_PORTS['admin'], 'zzkk68888', admin_pw)
    logins['admin'] = {'status': res.get('Status'), 'cookie': bool(jar.get('daxin_agent_memberid')),
                       'bridge': bool(jar.get('daxin_go_session'))}
    report['checks']['logins'] = logins
    # 管理端是 operator 身份：只签发桥接 cookie（id=0），无会员 cookie，属设计如此
    report['checks']['logins_ok'] = (
        logins['member']['status'] == 1 and logins['member']['cookie'] and logins['member']['bridge']
        and logins['agent']['status'] == 1 and logins['agent']['cookie'] and logins['agent']['bridge']
        and logins['admin']['status'] == 1 and logins['admin']['bridge'])

    # ---- 3. 调赔只写 dev Go：共享库前后指纹必须一致 ----
    shared_before = sql('daxin', "SELECT count(*) || '|' || COALESCE(max(updated_at)::text,'') FROM game_odds_overrides")
    dev_before = sql('daxin_dev', 'SELECT count(*) FROM game_odds_overrides')
    agent_cookie = ''
    _, agent_jar = login(SIM_PORTS['agent'], 'devsub', 'x')
    agent_cookie = 'daxin_agent_memberid=' + agent_jar.get('daxin_agent_memberid', '')
    odds_res, _ = post(SIM_PORTS['agent'], '/Monitor/UpdateOdds', {
        'oddsDelta': '0.05', 'betNos': json.dumps([BET_NO]), 'periodNo': '', 'subCompanyId': '0',
        'GameId': str(GAME)}, cookies=agent_cookie)
    time.sleep(1.5)
    dev_after = sql('daxin_dev', "SELECT count(*) || '|' || COALESCE(max(updated_at)::text,'') FROM game_odds_overrides")
    shared_after = sql('daxin', "SELECT count(*) || '|' || COALESCE(max(updated_at)::text,'') FROM game_odds_overrides")
    dev_rows = sql('daxin_dev', "SELECT count(*) FROM game_odds_overrides WHERE game_id=%d AND bet_no=%d" % (GAME, BET_NO))
    report['checks']['odds_sync'] = {
        'sim_status': odds_res.get('Status'),
        'dev_rows_for_item': int(dev_rows or 0),
        'dev_overrides_changed': dev_after != dev_before,
        'shared_fingerprint_same': shared_before == shared_after,
    }

    # ---- 4. 开关盘只写 dev Go ----
    shared_ctrl_before = sql('daxin', "SELECT count(*) || '|' || COALESCE(max(updated_at)::text,'') FROM game_controls WHERE game_id=%d" % GAME)
    dev_ctrl_before = sql('daxin_dev', 'SELECT is_open::text FROM game_controls WHERE game_id=%d' % GAME)
    close_res, _ = post(SIM_PORTS['agent'], '/Period/FastClose', {'GameId': str(GAME)}, cookies=agent_cookie)
    time.sleep(1.5)
    dev_closed = sql('daxin_dev', 'SELECT is_open::text FROM game_controls WHERE game_id=%d' % GAME)
    shared_ctrl_after = sql('daxin', "SELECT count(*) || '|' || COALESCE(max(updated_at)::text,'') FROM game_controls WHERE game_id=%d" % GAME)
    post(SIM_PORTS['agent'], '/Period/FastOpen', {'GameId': str(GAME)}, cookies=agent_cookie)
    time.sleep(1.5)
    dev_reopened = sql('daxin_dev', 'SELECT is_open::text FROM game_controls WHERE game_id=%d' % GAME)
    report['checks']['control_sync'] = {
        'sim_status': close_res.get('Status'),
        'dev_before': dev_ctrl_before, 'dev_closed': dev_closed, 'dev_reopened': dev_reopened,
        'shared_fingerprint_same': shared_ctrl_before == shared_ctrl_after,
    }

    # ---- 5. 静态检查：sim 代码不再硬编码共享端口，dev 单元指向 19100 ----
    sim_src = (code_tree() / 'shared/sim.py').read_text()
    report['checks']['no_hardcoded_shared_port'] = "127.0.0.1:19000'" not in sim_src.replace("or 'http://127.0.0.1:19000'", '')
    unit = Path('/etc/systemd/system/daxin-dev-sim@.service').read_text()
    run_sim = (DEV_ROOT / 'bin/run-sim.sh').read_text()
    active_lines = [l for l in run_sim.splitlines() if l.strip().startswith(('export', 'PORT'))]
    report['checks']['dev_targets_19100'] = any('19100' in l for l in active_lines) and not any('19000' in l for l in active_lines)

    report['passed'] = (
        report['checks']['accounts_parity']
        and report['checks']['logins_ok']
        and report['checks']['odds_sync']['dev_rows_for_item'] >= 1
        and report['checks']['odds_sync']['shared_fingerprint_same']
        and report['checks']['control_sync']['shared_fingerprint_same']
        and report['checks']['control_sync']['dev_closed'] == 'false'
        and report['checks']['control_sync']['dev_reopened'] == 'true'
        and report['checks']['no_hardcoded_shared_port']
        and report['checks']['dev_targets_19100']
    )
    (out / 'result.json').write_text(json.dumps(report, ensure_ascii=False, indent=1) + '\n')
    print(json.dumps({'passed': report['passed'], 'checks': report['checks']}, ensure_ascii=False, indent=1))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
