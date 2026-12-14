#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""真实 sim→Go 账户开户写穿演练核验。

前提：目标 Go 服务已用隔离 rehearsal 数据库启动；--state 中的账户树已通过
migrate_sim_to_go.py 导入同一数据库。脚本在隔离 sim state 中调用真实
api_agent_create_member，使其经 HTTP 写穿运行中的 Go，再同时核对 Go PostgreSQL
与 sim 本地镜像：新账户、上级扣减、GoMemberId 回写和双方资金流水。
"""
import argparse
import json
import os
import secrets
import subprocess
import sys
import time
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'shared'))
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'tests'))

import reconcile_account_tree as recon  # noqa: E402


def psql_rows(db, sql):
    cmd = ['sudo', '-n', '-u', 'postgres', 'psql', '-X', '-q', '-h', '/var/run/postgresql',
           '-d', db, '-v', 'ON_ERROR_STOP=1', '-t', '-A', '-c', sql]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or 'psql failed').strip()[:300])
    raw = r.stdout.strip()
    return json.loads(raw.splitlines()[-1], parse_float=Decimal) if raw else []


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state', required=True, type=Path)
    parser.add_argument('--db', required=True)
    parser.add_argument('--go-base-url', required=True)
    parser.add_argument('--admin-token', required=True)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()

    os.environ['DAXIN_GO_BASE_URL'] = args.go_base_url.rstrip('/')
    os.environ['DAXIN_ADMIN_TOKEN'] = args.admin_token
    os.environ.pop('DAXIN_GO_CONFIG_SYNC', None)
    import daxin_test_isolation  # noqa: F401
    import sim
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import padding

    fixture = json.loads(args.state.read_text(encoding='utf-8'), parse_float=Decimal)
    sim._agent_account_save(fixture.get('agent_accounts') or [])
    parent = next((x for x in fixture.get('agent_accounts') or [] if x.get('Account') == 'migagent'), None)
    if not parent:
        raise RuntimeError('fixture must contain migagent')
    account = 'mignew%d' % (time.time_ns() % 1000000)
    password = 'Aa123456'
    key = serialization.load_pem_private_key(
        (Path(sim.BASE) / 'local_rsa_private.pem').read_bytes(), password=None).public_key()
    info = key.encrypt((account + ',' + password).encode(), padding.PKCS1v15()).hex()
    before_parent = sim._agent_account_find(parent['MemberId'])
    result = sim.api_agent_create_member({'Data': json.dumps({
        'Info': info, 'ParentId': parent['MemberId'], 'MemberLevel': 11, 'MoneyType': 1,
        'Nickname': '写穿演练', 'BalanceGroupSetting': [{'Amount': 10}],
        'HoldSetting': [{'GameId': 2001, 'HoldRate': 50, 'InterceptHoldRate': 0, 'IsInterceptHold': False}],
    }, ensure_ascii=False)}, {'_local_memberid': parent['MemberId']})
    checks = {'api_result': result}
    if result.get('Status') != 1:
        checks['passed'] = False
        print(json.dumps(checks, ensure_ascii=False, indent=2, default=str))
        return 1
    sim_child = sim._agent_account_find(int(result.get('Data') or 0))
    sim_parent = sim._agent_account_find(parent['MemberId'])

    accounts = psql_rows(args.db, """
      SELECT COALESCE(json_agg(row_to_json(t) ORDER BY t.member_id), '[]'::json) FROM (
        SELECT member_id,account,parent_id,parent_level,member_level,money_type,balance,credit,custom_account
        FROM accounts WHERE account IN ('migagent', '%s') ORDER BY member_id
      ) t
    """ % account)
    rows = {x['account']: x for x in accounts}
    go_child = rows.get(account)
    go_parent = rows.get('migagent')
    logs = psql_rows(args.db, """
      SELECT COALESCE(json_agg(row_to_json(t) ORDER BY t.id), '[]'::json) FROM (
        SELECT id,member_id,change_type,amount,balance_after,ref_id FROM balance_logs
        WHERE member_id IN (SELECT member_id FROM accounts WHERE account IN ('migagent','%s')) ORDER BY id
      ) t
    """ % account)
    checks.update({
        'sim_child': {k: sim_child.get(k) for k in ('MemberId', 'GoMemberId', 'ParentId', 'Amount', 'Balance', 'Account')},
        'sim_parent_balance': str(sim_parent.get('Balance')),
        'go_child': go_child,
        'go_parent_balance': str(go_parent.get('balance')) if go_parent else None,
        'new_logs': [x for x in logs if x.get('ref_id') and str(x.get('ref_id')).startswith('account:')],
    })
    expected_parent = Decimal(str(before_parent.get('Balance'))) - Decimal('10')
    passed = bool(
        go_child and go_parent
        and int(go_child['parent_id']) == int(go_parent['member_id'])
        and Decimal(str(go_child['balance'])) == Decimal('10')
        and Decimal(str(go_child['credit'])) == Decimal('10')
        and Decimal(str(go_parent['balance'])) == expected_parent
        and Decimal(str(sim_parent.get('Balance'))) == expected_parent
        and int(sim_child.get('GoMemberId') or 0) == int(go_child['member_id'])
    )
    child_logs = [x for x in logs if int(x['member_id']) == int(go_child['member_id'])]
    parent_assign = [x for x in logs if int(x['member_id']) == int(go_parent['member_id']) and x['change_type'] == 'credit_assign']
    passed = passed and len(child_logs) == 1 and child_logs[0]['change_type'] == 'account_opening' \
        and Decimal(str(child_logs[0]['amount'])) == Decimal('10') \
        and len(parent_assign) == 1 and Decimal(str(parent_assign[-1]['amount'])) == Decimal('-10')
    checks['expected_parent_balance'] = str(expected_parent)
    checks['passed'] = bool(passed)
    rendered = json.dumps(checks, ensure_ascii=False, indent=2, default=str)
    print(rendered)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered + '\n', encoding='utf-8')
    return 0 if checks['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
