#!/usr/bin/env python3
"""为三端验收批量创建本地测试账号（sim state + Go 库同步）。

幂等：按账号名已存在则跳过，不重置已有密码。
密码只写入受控 secrets 文件，标准输出不含密码明文。
"""
import json
import os
import secrets
import string
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / 'shared/state.json'
CRED_FILE = Path('/opt/ops/secrets/daxin-sim-test-accounts.env')
PARENT_ACCOUNT = 'zzk688'

# (账号, 昵称, 级别, 上级账号)
PLAN = [
    ('dxqa01', 'QA代理-前端', 3, PARENT_ACCOUNT),
    ('dxqa02', 'QA代理-测试', 3, PARENT_ACCOUNT),
    ('hyqa01', 'QA会员-PC前端', 11, 'dxqa01'),
    ('hyqa02', 'QA会员-H5前端', 11, 'dxqa02'),
    ('hyqa03', 'QA会员-测试复测', 11, PARENT_ACCOUNT),
]


def hash_local(pw):
    import hashlib
    return hashlib.sha256(('daxin-local:' + str(pw or '')).encode('utf-8')).hexdigest()


def gen_password():
    alphabet = string.ascii_letters + string.digits
    return ''.join(secrets.choice(alphabet) for _ in range(10))


def psql(sql, first=False):
    out = subprocess.run(
        ['sudo', '-u', 'postgres', 'psql', '-d', 'daxin', '-v', 'ON_ERROR_STOP=1', '-tA', '-c', sql],
        capture_output=True, text=True,
    )
    if out.returncode != 0:
        raise SystemExit('psql failed: ' + out.stderr.strip())
    text = out.stdout.strip()
    if first:
        return text.splitlines()[0] if text else ''
    return text


def main():
    state = json.loads(STATE.read_text())
    rows = state.setdefault('agent_accounts', [])
    by_account = {str(r.get('Account') or ''): r for r in rows}
    if PARENT_ACCOUNT not in by_account:
        raise SystemExit('缺少上级账号 %s' % PARENT_ACCOUNT)

    created, skipped = [], []
    creds = {}
    if CRED_FILE.exists():
        for line in CRED_FILE.read_text().splitlines():
            if '=' in line and not line.startswith('#'):
                k, v = line.split('=', 1)
                creds[k.strip()] = v.strip()

    now_ts = __import__('time').strftime('%Y-%m-%d %H:%M:%S')
    next_id = max([int(r.get('MemberId') or 0) for r in rows] + [4329962]) + 1

    for account, nickname, level, parent_account in PLAN:
        if account in by_account:
            skipped.append(account)
            continue
        parent = by_account.get(parent_account)
        if not parent:
            raise SystemExit('缺少上级账号 %s（%s 依赖）' % (parent_account, account))
        pw = gen_password()
        creds['DAXIN_TEST_%s_PASSWORD' % account.upper()] = pw
        row = {
            'MemberId': next_id,
            'ParentId': int(parent.get('MemberId') or 0),
            'ParentLevel': int(parent.get('MemberLevel') or 0),
            'MoneyType': 1,
            'Account': account,
            'CustomAccount': account,
            'IsCustomAccount': True,
            'Nickname': nickname,
            'AccountMemo': 'QA 验收账号（seed_test_accounts.py）',
            'MemberLevel': level,
            'Amount': 100000,
            'Balance': 100000.0,
            'TotalHoldRate': 0,
            'IsDisabled': False,
            'IsPaused': False,
            'IsLocked': False,
            'IsOnline': False,
            'IsBindingIp': False,
            'IsBindingOtp': False,
            'IsSafeCode': False,
            'IsCanDelete': False,
            'IsCanSaveDraw': False,
            'ReturnWaterDone': True,
            'OtpDone': True,
            'CustomDone': True,
            'AgreementDone': True,
            'PasswordHash': hash_local(pw),
            'CreatedTime': now_ts,
            'UpdatedTime': now_ts,
        }
        rows.append(row)
        by_account[account] = row
        next_id += 1
        created.append((account, level, parent_account, int(row['MemberId'])))

    if created:
        backup = STATE.with_suffix('.json.bak-seed')
        backup.write_text(json.dumps(state, ensure_ascii=False))
        STATE.write_text(json.dumps(state, ensure_ascii=False))
        CRED_FILE.parent.mkdir(parents=True, exist_ok=True)
        CRED_FILE.write_text('# 本地仿真 QA 账号密码（600，勿入库/勿贴聊天）\n' +
                             ''.join('%s=%s\n' % (k, v) for k, v in sorted(creds.items())))
        os.chmod(CRED_FILE, 0o600)

    # 同步 Go 库：按账号名映射上级，保证桥接 cookie 按名字能解析到同一身份
    go_ids = {}
    existing = psql("select member_id||'|'||account from accounts;")
    for line in existing.splitlines():
        if '|' in line:
            mid, acc = line.split('|', 1)
            go_ids[acc] = int(mid)
    for account, nickname, level, parent_account in PLAN:
        if account in go_ids:
            continue
        parent_go = go_ids.get(parent_account)
        if parent_go is None:
            raise SystemExit('Go 库缺少上级账号 %s' % parent_account)
        parent_level = psql("select member_level from accounts where member_id=%d;" % parent_go, first=True)
        new_id = psql(
            "insert into accounts (account,nickname,parent_id,parent_level,member_level,balance,credit,handicap_id,memo) "
            "values ('%s','%s',%d,%s,%d,100000,100000,1,'QA 验收账号') returning member_id;"
            % (account, nickname, parent_go, parent_level, level), first=True)
        go_ids[account] = int(new_id)

    print('created:', ', '.join('%s(L%s,上级%s,sim=%d,go=%d)' % (a, l, p, s, go_ids.get(a, 0))
                                for a, l, p, s in created) or '(none)')
    print('skipped:', ', '.join(skipped) or '(none)')
    print('go ids:', ', '.join('%s=%d' % (a, go_ids[a]) for a, _, _, _ in PLAN if a in go_ids))
    print('credentials file:', CRED_FILE)


if __name__ == '__main__':
    sys.exit(main())
