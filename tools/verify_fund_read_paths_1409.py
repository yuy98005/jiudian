#!/usr/bin/env python3
"""RIZ-1409 会员/代理资金读路径统一验收（隔离 sim + dev Go 19100）。

场景：同一批未结注单，会员账本、代理钱包、代理即时注单必须同源（Go/PG）。
隔离 agent sim 按共享发布口径启动：`DAXIN_GO_READ_SOURCE=1`、`DAXIN_GO_*_BASE=19100`、
**不设** `DAXIN_GO_MONITOR_SOURCE`。策略表 `dev-all-go` 覆盖全部账号。

- `--mode repro`：修复前口径，断言“Go 有未结注单、代理监控为 0”的分叉确实存在。
- `--mode verify`：修复后口径，断言逐行按读源裁决：go 账号取 Go，sim 账号取本地 bets。

只读写 daxin_dev 与一次性临时 sim；夹具注单与临时策略用后即删。
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_four_end_consistency as base  # noqa: E402
import verify_monitor_branch_scope as scope  # noqa: E402

GAME = 2102
BET_NO = 100201
GO_STAKE = 2.0
SIM_STAKE = 3.0
UA = base.UA
SECRETS = ['/opt/ops/secrets/daxin-go-runtime.env', '/opt/ops/secrets/daxin.env',
           '/opt/ops/secrets/daxin-dev.env']


def secrets_env():
    env = {}
    for path in SECRETS:
        for line in Path(path).read_text().splitlines():
            line = line.strip()
            if not line or line.startswith('#') or '=' not in line:
                continue
            key, value = line.split('=', 1)
            env[key] = value.strip().strip('"').strip("'")
    return env


END_SERVER = {'agent': 'daxin-agent/server.py', 'admin': 'daxin-frontend/server.py'}


def start_isolated(worktree, tmp, end, port):
    root = tmp / end
    root.mkdir(parents=True, exist_ok=True)
    state = json.loads(Path('/opt/ops/daxin-dev/state.json').read_text())
    state['member_sessions'] = {}
    state['agent_notices'] = []
    (root / 'state.json').write_text(json.dumps(state, ensure_ascii=False, indent=1))
    (root / 'bets.json').write_text('[]')
    env = {**os.environ, **secrets_env()}
    env.update({
        'PORT': str(port),
        'DAXIN_SHARED_STATE_EXPLICIT': '1',
        'DAXIN_STATE_FILE': str(root / 'state.json'),
        'DAXIN_BETS_FILE': str(root / 'bets.json'),
        'DAXIN_GO_BASE_URL': base.GO_BASE,
        'DAXIN_GO_QUOTE_BASE': base.GO_BASE,
        'DAXIN_GO_LEDGER_BASE': base.GO_BASE,
        'DAXIN_GO_READ_SOURCE': '1',
        'PYTHONDONTWRITEBYTECODE': '1',
    })
    # 与共享发布一致：即时注单不再由全局环境开关决定
    env.pop('DAXIN_GO_MONITOR_SOURCE', None)
    log = (root / 'sim.log').open('w')
    proc = subprocess.Popen([sys.executable, '-u', END_SERVER[end]], cwd=worktree,
                            env=env, stdout=log, stderr=subprocess.STDOUT)
    deadline = time.time() + 25
    while time.time() < deadline:
        try:
            urllib.request.urlopen('http://127.0.0.1:%d/' % port, timeout=2)
            return proc, root
        except Exception:
            if proc.poll() is not None:
                raise SystemExit('隔离 %s sim 退出，日志 %s' % (end, root / 'sim.log'))
            time.sleep(0.3)
    raise SystemExit('隔离 %s sim 25 秒未监听 %d' % (end, port))


def monitor_rows(port, jar, game):
    result = base.get(port, '/Monitor/GetPageInit?' + urllib.parse.urlencode(
        {'GameId': game, 'MarketTypeIds': '[]'}), scope.cookie(jar))
    return ((result.get('Data') or {}).get('MainData') or {}).get('OddsData') or []


def monitor_total(port, jar, game, bet_no):
    for row in monitor_rows(port, jar, game):
        if int(row.get('BetNo') or 0) == bet_no:
            return float(row.get('TotalMoney') or 0)
    return 0.0


def monitor_period(port, jar, game):
    result = base.get(port, '/Monitor/GetPageInit?' + urllib.parse.urlencode(
        {'GameId': game, 'MarketTypeIds': '[]'}), scope.cookie(jar))
    data = result.get('Data') or {}
    cur = (data.get('MainData') or {}).get('CurrentPeriod') or {}
    return str(cur.get('PeriodNo') or '')


def sim_bet(period, member_id, account, money):
    return {
        'BetId': 990000 + member_id % 1000, 'MemberId': member_id, 'Account': account,
        'GameId': GAME, 'PeriodNo': str(period), 'BetNo': BET_NO, 'BetNoName': '第一名 大',
        'Odds': 2.0, 'BetMoney': money, 'TotalBetMoney': money, 'BetUnitCount': 1,
        'BetTime': time.strftime('%Y-%m-%d %H:%M:%S'), 'IsCancel': False,
        'SettleStatus': 0, 'ResultStatus': '未结算', 'HandicapId': 1,
    }


def sql(statement):
    return scope.sql(statement)


def pin_sim(account):
    sql("""
        INSERT INTO read_source_policies (name, source, enabled, priority, reason, updated_by)
        VALUES ('pin-sim-%s', 'sim', true, 400, 'riz-1409 verify', 'frontend-2')
        ON CONFLICT (name) DO UPDATE SET enabled = true, priority = 400
    """ % account)
    sql("""
        INSERT INTO read_source_scopes (policy_id, scope_type, scope_value)
        SELECT id, 'account', '%s' FROM read_source_policies WHERE name = 'pin-sim-%s'
        ON CONFLICT DO NOTHING
    """ % (account, account))


def unpin(account):
    sql("DELETE FROM read_source_scopes WHERE policy_id IN "
        "(SELECT id FROM read_source_policies WHERE name = 'pin-sim-%s')" % account)
    sql("DELETE FROM read_source_policies WHERE name = 'pin-sim-%s'" % account)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--mode', choices=('repro', 'verify'), default='verify')
    parser.add_argument('--port', type=int, default=18783)
    parser.add_argument('--admin-port', type=int, default=18782)
    parser.add_argument('--worktree', type=Path, default=Path(__file__).resolve().parent.parent)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    scope.ensure_branch_accounts()
    token = base.admin_token()
    tmp = Path(tempfile.mkdtemp(prefix='riz1409-fundread-'))
    procs = []
    result = {'mode': args.mode, 'passed': False, 'checks': {}, 'observed': {},
              'isolation': {'agent_port': args.port, 'admin_port': args.admin_port,
                            'state': str(tmp / '<end>/state.json'), 'bets': str(tmp / '<end>/bets.json'),
                            'env': 'DAXIN_GO_READ_SOURCE=1, no DAXIN_GO_MONITOR_SOURCE'}}
    try:
        proc_a, root_a = start_isolated(args.worktree, tmp, 'agent', args.port)
        procs.append(proc_a)
        proc_m, _ = start_isolated(args.worktree, tmp, 'admin', args.admin_port)
        procs.append(proc_m)
        _, agent_a = base.login(args.port, 'devsub', 'x')
        _, agent_b = base.login(args.port, 'devsub2', 'x')
        password = subprocess.run(
            ['sudo', '-n', 'grep', '^DAXIN_TEST_ZZKK68888_PASSWORD=',
             '/opt/ops/secrets/daxin-sim-test-accounts.env'],
            capture_output=True, text=True).stdout.split('=', 1)[1].strip()
        admin_res, admin = base.login(args.admin_port, 'zzkk68888', password)
        if admin_res.get('Status') != 1:
            raise SystemExit('管理端登录失败：%r' % admin_res)
        period = monitor_period(args.port, agent_a, GAME)
        if not period:
            raise SystemExit('未取到隔离 sim 当前期号')
        result['observed']['period'] = period
        bet_a = scope.insert_bet(20001, period, '2.0', 'a')
        bet_b = scope.insert_bet(20003, period, '2.0', 'b')
        # 本地 bets 里的同账号注单：go 管辖时应被排除，sim 管辖时才计入
        (root_a / 'bets.json').write_text(json.dumps([sim_bet(period, 20001, 'devuser01', SIM_STAKE)]))
        time.sleep(2.2)
        go_ids = scope.internal_ids(token, GAME, period, 0)[0]
        total_a = monitor_total(args.port, agent_a, GAME, BET_NO)
        total_b = monitor_total(args.port, agent_b, GAME, BET_NO)
        admin_total = monitor_total(args.admin_port, admin, GAME, BET_NO)
        member_open = base.go_get('/api/internal/member/ledger/open?' + urllib.parse.urlencode(
            {'account': 'devuser01', 'game_id': GAME}), token).get('Data') or {}
        member_open_money = round(sum(float(r.get('TotalMoney') or 0)
                                      for r in member_open.get('Rows') or []), 2)
        result['observed'].update({'go_open_bet_ids': go_ids, 'agent_a_total': total_a,
                                   'agent_b_total': total_b, 'admin_total': admin_total,
                                   'member_open_total': member_open_money,
                                   'go_stake': GO_STAKE, 'sim_stake': SIM_STAKE,
                                   'fixture_bets': [bet_a, bet_b]})
        if args.mode == 'repro':
            result['checks'] = {
                'go_has_two_open_bets': len([x for x in go_ids if x in (bet_a, bet_b)]) == 2,
                'member_open_reads_go': member_open_money == GO_STAKE,
                'agent_a_ignores_go_uses_local_bets': total_a == SIM_STAKE,
                'agent_b_misses_go_open_bet': total_b == 0.0,
            }
        else:
            pin_sim('devuser01')
            time.sleep(2.2)
            total_a_pinned = monitor_total(args.port, agent_a, GAME, BET_NO)
            total_b_pinned = monitor_total(args.port, agent_b, GAME, BET_NO)
            unpin('devuser01')
            result['observed'].update({'agent_a_total_pinned_sim': total_a_pinned,
                                       'agent_b_total_pinned_sim': total_b_pinned})
            result['checks'] = {
                'go_has_two_open_bets': len([x for x in go_ids if x in (bet_a, bet_b)]) == 2,
                'member_open_reads_go': member_open_money == GO_STAKE,
                'agent_a_reads_go_own_branch': total_a == GO_STAKE,
                'agent_b_reads_go_own_branch': total_b == GO_STAKE,
                'admin_reads_go_combined': admin_total == GO_STAKE * 2,
                'pinned_sim_account_uses_local_bets': total_a_pinned == SIM_STAKE,
                'pin_does_not_leak_other_branch': total_b_pinned == GO_STAKE,
            }
        result['passed'] = all(result['checks'].values())
    finally:
        for proc in procs:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except Exception:
                proc.kill()
        try:
            sql('DELETE FROM read_source_scopes WHERE policy_id IN '
                "(SELECT id FROM read_source_policies WHERE name LIKE 'pin-sim-%')")
            sql("DELETE FROM read_source_policies WHERE name LIKE 'pin-sim-%'")
        except Exception:
            pass
        for bet in result['observed'].get('fixture_bets') or []:
            try:
                sql('DELETE FROM bets WHERE id = %d' % int(bet))
            except Exception:
                pass
        shutil.rmtree(tmp, ignore_errors=True)
        result['cleanup'] = 'fixture bets removed, pin-sim policies removed, temp sim stopped'
    (args.out / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=1) + '\n')
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
