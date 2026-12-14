#!/usr/bin/env python3
"""常驻 dev 环境管理（daxin_dev + dev Go 19100 + dev sim 18682-18684）。

开发环境纪律：这里随便折腾、随便搞坏，reset 一键恢复。
共享环境（daxin 库 / 19000 / 1808x）绝不从这里写入。

用法：
  python3 tools/dev_env.py status
  python3 tools/dev_env.py use <代码树路径>      # 切换 dev sim 代码树并重启 sim
  python3 tools/dev_env.py redeploy [代码树]     # 从代码树构建 Go 并重启 go+sim
  python3 tools/dev_env.py reset                # 重建 daxin_dev 与 sim 状态，重启全部
  python3 tools/dev_env.py smoke                # 登录→下注→扣款→等开奖结算→核对
"""
import json
import secrets
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

DEV_ROOT = Path('/opt/ops/daxin-dev')
CODE_ENV = DEV_ROOT / 'code.env'
DB = 'daxin_dev'
GO_PORT = 19100
SIM_PORTS = {'admin': 18682, 'agent': 18683, 'member': 18684}
GO_BASE = 'http://127.0.0.1:%d' % GO_PORT
MEMBER_ID = 20001
MEMBER_ACCOUNT = 'devuser01'
STAKE = 2
UNITS = ['daxin-dev-go', 'daxin-dev-sim@admin', 'daxin-dev-sim@agent', 'daxin-dev-sim@member']


def code_tree():
    for line in CODE_ENV.read_text().splitlines():
        if line.startswith('DAXIN_DEV_CODE='):
            return Path(line.split('=', 1)[1].strip())
    raise SystemExit('code.env 缺少 DAXIN_DEV_CODE')


def run(cmd, **kw):
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, **kw)
    if result.returncode != 0:
        raise SystemExit('%s 失败：%s' % (cmd[0], result.stdout[-1200:]))
    return result.stdout


def sql(statement, db=DB):
    return run(['sudo', '-n', '-u', 'postgres', 'psql', '-d', db, '-XAtq', '-v', 'ON_ERROR_STOP=1', '-c', statement]).strip()


def systemctl(*args):
    return run(['systemctl', *args])


def admin_token():
    out = run(['sudo', '-n', 'cat', '/opt/ops/secrets/daxin-dev.env'])
    for line in out.splitlines():
        if line.startswith('DAXIN_ADMIN_TOKEN='):
            return line.split('=', 1)[1].strip()
    raise SystemExit('dev secrets 缺 DAXIN_ADMIN_TOKEN')


def http_json(url, headers=None, body=None):
    req = urllib.request.Request(url, data=body, headers=headers or {})
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read() or b'{}')


def guard():
    """任何写操作前断言连的是 daxin_dev。"""
    current = sql('SELECT current_database()', db=DB)
    if current != DB:
        raise SystemExit('目标库不是 %s（实际 %s），拒绝执行' % (DB, current))


def cmd_status():
    print('代码树：%s' % code_tree())
    print('服务：' + ' '.join('%s=%s' % (u.split('@')[-1], systemctl('is-active', u).strip()) for u in UNITS))
    try:
        print('healthz：%s' % http_json(GO_BASE + '/healthz'))
        print('readyz：%s' % http_json(GO_BASE + '/readyz'))
    except Exception as exc:  # noqa: BLE001
        print('healthz/readyz 失败：%r' % exc)
    for end, port in SIM_PORTS.items():
        try:
            code = urllib.request.urlopen('http://127.0.0.1:%d/' % port, timeout=5).status
        except Exception:  # noqa: BLE001
            code = 'down'
        print('sim %-6s :%d %s' % (end, port, code))
    if sql('SELECT 1 FROM information_schema.tables WHERE table_name=%s' % "'accounts'") == '1':
        print('库 %s：accounts=%s bets=%s draws=%s' % (
            DB, sql('SELECT count(*) FROM accounts'), sql('SELECT count(*) FROM bets'), sql('SELECT count(*) FROM draws')))
    else:
        print('库 %s：未初始化（先跑 reset）' % DB)


def build_and_restart(tree):
    build = tree / 'daxin-server'
    if not build.exists():
        raise SystemExit('%s 缺 daxin-server' % tree)
    out = run(['/usr/local/go/bin/go', 'build', '-o', str(DEV_ROOT / 'bin/daxin-srv'), './cmd/server'], cwd=build)
    if out.strip():
        print(out.strip())
    rev = [l.strip() for l in run(['/usr/local/go/bin/go', 'version', '-m', str(DEV_ROOT / 'bin/daxin-srv')]).splitlines() if 'vcs.revision' in l]
    print('dev Go 构建完成 %s' % (rev[0] if rev else ''))
    systemctl('restart', *UNITS)
    print('dev 栈已重启（Go+三端 sim 同代码树 %s）' % tree)


def cmd_use(path):
    tree = Path(path).resolve()
    if not (tree / 'daxin-member/server.py').exists():
        raise SystemExit('%s 不像代码树（缺 daxin-member/server.py）' % tree)
    CODE_ENV.write_text('# 常驻 dev 环境代码树。dev_env.py use <path> 原子替换本文件。\nDAXIN_DEV_CODE=%s\n' % tree)
    build_and_restart(tree)


def cmd_redeploy(path=None):
    build_and_restart(Path(path).resolve() if path else code_tree())


def seed_accounts():
    sql("""
        INSERT INTO accounts (member_id, account, nickname, member_level, parent_id, parent_level, balance, credit, money_type, total_hold_rate, handicap_id, is_custom_account, custom_account)
        VALUES
          (10001, 'devagent', 'devagent', 1, 0, 0, 0, 0, 1, 100, 1, true, 'devagent'),
          (10002, 'devsub',   'devsub',   2, 10001, 1, 0, 0, 1, 90, 1, true, 'devsub'),
          (10003, 'devsub2',  'devsub2',  2, 10001, 1, 0, 0, 1, 80, 1, true, 'devsub2'),
          (20001, 'devuser01','devuser01',11, 10002, 2, 1000, 1000, 1, 0, 1, true, 'devuser01'),
          (20002, 'devuser02','devuser02',11, 10002, 2, 1000, 1000, 1, 0, 1, true, 'devuser02'),
          (20003, 'devuser03','devuser03',11, 10003, 2, 1000, 1000, 1, 0, 1, true, 'devuser03'),
          (4327489, 'huiyuan111','本地演示会员',11, 10002, 2, 98500, 100000, 1, 0, 1, true, 'huiyuan1111')
        ON CONFLICT (member_id) DO NOTHING;
        INSERT INTO read_source_policies (name, source, enabled, priority, reason, updated_by)
        VALUES ('dev-all-go', 'go', true, 300, 'dev environment default', 'dev-env');
    """)


def seed_state():
    shared = Path('/opt/workspaces/other-project/shared/state.json')
    if shared.exists():
        state = json.loads(shared.read_text())
        state['member_sessions'] = {}
        state['agent_notices'] = []
    else:
        state = {'open': True, 'paused': False, 'agent_accounts': []}
    dev_accounts = [
        {'MemberId': 10001, 'MemberLevel': 1, 'Account': 'devagent', 'CustomAccount': 'devagent',
         'IsCustomAccount': True, 'Balance': 0, 'Credit': 0, 'Amount': 0, 'TotalHoldRate': 100,
         'ReturnWaterDone': True, 'OtpDone': True, 'CustomDone': True, 'AgreementDone': True},
        {'MemberId': 10002, 'MemberLevel': 2, 'Account': 'devsub', 'CustomAccount': 'devsub',
         'IsCustomAccount': True, 'Balance': 0, 'Credit': 0, 'Amount': 0, 'TotalHoldRate': 90,
         'ParentId': 10001, 'ParentLevel': 1,
         'ReturnWaterDone': True, 'OtpDone': True, 'CustomDone': True, 'AgreementDone': True},
        {'MemberId': 20001, 'MemberLevel': 11, 'Account': 'devuser01', 'CustomAccount': 'devuser01',
         'IsCustomAccount': True, 'Balance': 1000, 'Credit': 1000, 'Amount': 1000, 'ParentId': 10002,
         'ParentLevel': 2, 'TotalHoldRate': 0,
         'ReturnWaterDone': True, 'OtpDone': True, 'CustomDone': True, 'AgreementDone': True},
        {'MemberId': 20002, 'MemberLevel': 11, 'Account': 'devuser02', 'CustomAccount': 'devuser02',
         'IsCustomAccount': True, 'Balance': 1000, 'Credit': 1000, 'Amount': 1000, 'ParentId': 10002,
         'ParentLevel': 2, 'TotalHoldRate': 0,
         'ReturnWaterDone': True, 'OtpDone': True, 'CustomDone': True, 'AgreementDone': True},
        {'MemberId': 10003, 'MemberLevel': 2, 'Account': 'devsub2', 'CustomAccount': 'devsub2',
         'IsCustomAccount': True, 'Balance': 0, 'Credit': 0, 'Amount': 0, 'TotalHoldRate': 80,
         'ParentId': 10001, 'ParentLevel': 1,
         'ReturnWaterDone': True, 'OtpDone': True, 'CustomDone': True, 'AgreementDone': True},
        {'MemberId': 20003, 'MemberLevel': 11, 'Account': 'devuser03', 'CustomAccount': 'devuser03',
         'IsCustomAccount': True, 'Balance': 1000, 'Credit': 1000, 'Amount': 1000, 'ParentId': 10003,
         'ParentLevel': 2, 'TotalHoldRate': 0,
         'ReturnWaterDone': True, 'OtpDone': True, 'CustomDone': True, 'AgreementDone': True},
        # sim 内置演示会员（_agent_account_rows 缺 4327489 会自动补），dev 必须与库同步存在
        {'MemberId': 4327489, 'MemberLevel': 11, 'Account': 'huiyuan111', 'CustomAccount': 'huiyuan1111',
         'IsCustomAccount': True, 'Balance': 98500, 'Credit': 100000, 'Amount': 100000, 'ParentId': 10002,
         'ParentLevel': 2, 'TotalHoldRate': 0,
         'ReturnWaterDone': True, 'OtpDone': True, 'CustomDone': True, 'AgreementDone': True},
    ]
    # 只保留 dev 账户：sim 账户表与 daxin_dev 库必须一一对应，混入共享账户会造成
    # “sim 能登录、Go 查无此人”的分裂状态
    state['agent_accounts'] = dev_accounts
    (DEV_ROOT / 'state.json').write_text(json.dumps(state, ensure_ascii=False, indent=1))
    (DEV_ROOT / 'bets.json').write_text('[]')


def cmd_reset():
    guard()
    systemctl('stop', *UNITS)
    run(['sudo', '-n', '-u', 'postgres', 'dropdb', '--if-exists', DB])
    run(['sudo', '-n', '-u', 'postgres', 'createdb', '-O', 'daxin', DB])
    tree = code_tree()
    migrations = sorted((tree / 'daxin-server/migrations').glob('*.sql'))
    for migration in migrations:
        run(['sudo', '-n', '-u', 'postgres', 'psql', '-d', DB, '-Xq', '-v', 'ON_ERROR_STOP=1', '-f', str(migration)])
    catalog = DEV_ROOT / 'catalog.sql'
    run(['python3', str(tree / 'tools/import_catalog.py'), '--sql-only', str(catalog)], cwd=tree)
    run(['sudo', '-n', '-u', 'postgres', 'psql', '-d', DB, '-Xq', '-v', 'ON_ERROR_STOP=1', '-f', str(catalog)])
    # 迁移以 postgres 执行会留下 postgres 属主，daxin 角色读写拒绝（AGENTS 已知陷阱）
    run(['sudo', '-n', '-u', 'postgres', 'psql', '-d', DB, '-Xq', '-v', 'ON_ERROR_STOP=1', '-c', """
        DO $$
        DECLARE r record;
        BEGIN
          FOR r IN SELECT tablename FROM pg_tables WHERE schemaname='public' LOOP
            EXECUTE format('ALTER TABLE public.%I OWNER TO daxin', r.tablename);
          END LOOP;
          FOR r IN SELECT sequencename FROM pg_sequences WHERE schemaname='public' LOOP
            EXECUTE format('ALTER SEQUENCE public.%I OWNER TO daxin', r.sequencename);
          END LOOP;
        END $$;
    """])
    seed_accounts()
    seed_state()
    systemctl('start', *UNITS)
    time.sleep(3)
    print('reset 完成：%d 个迁移、catalog、账户树、sim 状态已重建' % len(migrations))


def cmd_smoke():
    """真实登录冒烟：走会员端 DoLogin（与浏览器同链路），不是内部造会话。"""
    guard()
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import padding
    token = admin_token()
    headers = {'X-Admin-Token': token}
    tree = code_tree()
    member_port = SIM_PORTS['member']
    UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/150.0 Safari/537.36'

    def enc(text):
        pem = open(tree / 'shared/local_rsa_private.pem', 'rb').read()
        key = serialization.load_pem_private_key(pem, password=None).public_key()
        return key.encrypt(text.encode(), padding.PKCS1v15()).hex().upper()

    # ---- 1. 真实登录：POST /Member/DoLogin（演示密码 x 仅本机直连有效）----
    body = urllib.parse.urlencode({'Info': enc(MEMBER_ACCOUNT + ',x')}).encode()
    req = urllib.request.Request('http://127.0.0.1:%d/Member/DoLogin' % member_port, data=body,
                                 headers={'Content-Type': 'application/x-www-form-urlencoded', 'User-Agent': UA})
    with urllib.request.urlopen(req, timeout=10) as resp:
        login = json.loads(resp.read() or b'{}')
        set_cookies = resp.headers.get_all('Set-Cookie') or []
    if login.get('Status') != 1:
        raise SystemExit('smoke: 登录失败 %r' % login)
    jar = {}
    for item in set_cookies:
        name, _, rest = item.partition('=')
        jar[name.strip()] = rest.split(';')[0].strip()
    member_cookie = jar.get('daxin_agent_memberid', '')
    bridge = jar.get('daxin_go_session', '')
    if not member_cookie or not bridge:
        raise SystemExit('smoke: 登录未签发会员/桥接 cookie（%s）' % sorted(jar))
    print('登录成功：会员 cookie 与 Go 桥接 cookie 均已签发')

    def sim_get(path):
        req = urllib.request.Request('http://127.0.0.1:%d%s' % (member_port, path),
                                     headers={'Cookie': 'daxin_agent_memberid=' + member_cookie, 'User-Agent': UA})
        with urllib.request.urlopen(req, timeout=8) as resp:
            return json.loads(resp.read() or b'{}')

    # 登录后会员心跳应可用（证明会话被 sim 认可）
    info0 = sim_get('/Member/MemberInfo?gameid=2103').get('Data') or {}
    if not info0:
        raise SystemExit('smoke: 登录后 MemberInfo 为空')
    print('登录后会员心跳：余额 %s' % info0.get('Balance'))

    # ---- 2. 下注（快盘 2103，75 秒期）----
    game = 2103

    def heartbeat():
        return http_json(GO_BASE + '/api/internal/member/ledger/heartbeat?' + urllib.parse.urlencode(
            {'account': MEMBER_ACCOUNT, 'game_id': game}), headers).get('Data') or {}

    deadline = time.time() + 120
    placed = None
    while time.time() < deadline and not placed:
        cur = http_json(GO_BASE + '/api/draw/current?game_id=%d' % game).get('Data') or {}
        if not cur.get('IsClosed') and float(cur.get('CloseCd') or 0) >= 25:
            quotes = http_json(GO_BASE + '/api/bet/quotes?game_id=%d&handicap_id=1' % game).get('Data') or {}
            row = next((r for r in quotes.get('Rows') or [] if int(r.get('BetNo') or 0) == 100201), None)
            if row and not int(row.get('IsPaused') or 0):
                payload = json.dumps({'BetItems': [{'BetNo': int(row.get('BetNo')), 'Odds': str(row.get('Odds')),
                                                    'BetMoney': STAKE}],
                                      'PeriodNo': str(quotes.get('PeriodNo'))}, separators=(',', ':'))
                body = urllib.parse.urlencode({'betParams': payload}).encode()
                req = urllib.request.Request(GO_BASE + '/Bet/DoBet', data=body, headers={
                    'Content-Type': 'application/x-www-form-urlencoded',
                    'Cookie': 'daxin_go_session=%s' % bridge,
                    'Idempotency-Key': 'dev-smoke-%s' % secrets.token_hex(4),
                    'X-Game-Id': str(game)})
                with urllib.request.urlopen(req, timeout=10) as resp:
                    resp_json = json.loads(resp.read() or b'{}')
                items = ((resp_json.get('Data') or {}) if isinstance(resp_json.get('Data'), dict) else {}).get('BetItems') or []
                if resp_json.get('Status') == 1 and items and int(items[0].get('Status') or 0) == 1:
                    placed = {'bet_id': items[0].get('BetId'), 'period': str(quotes.get('PeriodNo'))}
        if not placed:
            time.sleep(2)
    if not placed:
        raise SystemExit('smoke: 下注窗口内未成交')
    print('下注成交：bet_id=%s period=%s' % (placed['bet_id'], placed['period']))

    # ---- 3. 扣款核对：Go 心跳 == 库内未结真值，且 sim 页面同源 ----
    ok = False
    for _ in range(5):
        hb = heartbeat()
        db_unsettled = float(sql('SELECT COALESCE(SUM(total_money),0) FROM bets WHERE member_id=%d AND settle_status=0' % MEMBER_ID))
        if abs(float(hb.get('BetMoney') or 0) - db_unsettled) < 0.0001:
            ok = True
            break
        time.sleep(0.5)
    assert ok, '心跳未结与库内未结不一致：hb=%r db=%s' % (hb.get('BetMoney'), db_unsettled)
    info = sim_get('/Member/MemberInfo?gameid=%d' % game).get('Data') or {}
    assert abs(float(info.get('BetMoney') or 0) - float(hb.get('BetMoney') or 0)) < 0.0001, 'sim 与 Go 未结不一致'
    print('扣款核对：未结=库内真值 %s，余额 %s，sim 一致' % (hb.get('BetMoney'), hb.get('Balance')))

    # ---- 4. 等开奖结算，核对流水 ----
    settle_deadline = time.time() + 240
    settled = None
    while time.time() < settle_deadline:
        row = sql("SELECT settle_status || '|' || COALESCE(result_status,'') FROM bets WHERE id=%s" % placed['bet_id'])
        if row.startswith('1|'):
            settled = row.split('|', 1)[1]
            break
        time.sleep(4)
    if not settled:
        raise SystemExit('smoke: 240 秒内未结算（检查 dev Go 开奖调度器日志）')
    logs = sql("SELECT change_type || '|' || amount::text FROM balance_logs WHERE ref_id='%s' ORDER BY id" % placed['bet_id']).splitlines()
    print('结算：result=%s 流水=%s' % (settled, logs))
    if settled in ('赢', '和'):
        assert any(x.startswith('payout|') for x in logs), '派彩流水缺失'
    assert sum(1 for x in logs if x.startswith('bet|')) == 1, '扣款流水应恰好一条'
    # 结算后 sim 历史应能看到该注单（会员读源走 Go）
    biz = time.strftime('%Y-%m-%d', time.localtime(time.time() - 4 * 3600))
    hist = sim_get('/Member/GetBetDateSummary?' + urllib.parse.urlencode(
        {'date': biz, 'gameid': game, 'SettleStatus': 1})).get('Data') or {}
    rows = hist.get('Data') or []
    assert rows, '结算后会员日汇总为空'
    print('会员历史：业务日 %s 日汇总 %d 行' % (biz, len(rows)))
    print('smoke PASS')


def main():
    argv = sys.argv[1:]
    command = argv[0] if argv else 'status'
    if command == 'status':
        cmd_status()
    elif command == 'use' and len(argv) == 2:
        cmd_use(argv[1])
    elif command == 'redeploy':
        cmd_redeploy(argv[1] if len(argv) > 1 else None)
    elif command == 'reset':
        cmd_reset()
    elif command == 'smoke':
        cmd_smoke()
    else:
        raise SystemExit(__doc__)


if __name__ == '__main__':
    main()
