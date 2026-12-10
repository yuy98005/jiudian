#!/usr/bin/env python3
"""RIZ-1306 QA 账号交接收敛复核。

只使用 secrets 文件内部校验， stdout/evidence 不输出密码。覆盖：
本地 5 账号登录与归属、真实 2+3 账号键位、secrets 权限、既有真实登录证据、
目标密码唯一性、当前明文秘密泄露扫描。
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path('/opt/workspaces/other-project')
OUTDIR = ROOT / 'capture-evidence' / 'local-verification' / 'qa-account-handoff'
RESULT = OUTDIR / 'result.json'
LOGIN_OUT = OUTDIR / 'login-check.txt'
SECRET_FILES = [
    '/opt/ops/secrets/daxin.env',
    '/opt/ops/secrets/daxin-sim-test-accounts.env',
    '/opt/ops/secrets/daxin-go-runtime.env',
]
REAL_PREFIXES = (
    'DAXIN_TEST_AGENT3', 'DAXIN_TEST_AGENT4',
    'DAXIN_TEST_MEMBER2', 'DAXIN_TEST_MEMBER3', 'DAXIN_TEST_MEMBER4',
)
LOCAL_ACCOUNTS = ('dxqa01', 'dxqa02', 'hyqa01', 'hyqa02', 'hyqa03')


def read_env(path):
    out = {}
    fp = Path(path)
    if not fp.exists():
        return out
    for line in fp.read_text().splitlines():
        if '=' in line and not line.startswith('#'):
            k, v = line.split('=', 1)
            out[k.strip()] = v.strip()
    return out


def run_login_check():
    OUTDIR.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [sys.executable, 'tools/verify_qa_accounts_login.py'], cwd=str(ROOT),
        capture_output=True, text=True, timeout=90,
    )
    LOGIN_OUT.write_text(proc.stdout + proc.stderr)
    rows = []
    for line in proc.stdout.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 3:
            rows.append({'account': parts[0], 'end': parts[1], 'status': parts[2], 'raw': line})
    return proc, rows


def local_account_rows():
    st = json.loads(Path('/opt/ops/qa-env/baseline/state.json').read_text())
    rows = st.get('agent_accounts') or []
    byid = {int(r.get('MemberId') or 0): r for r in rows}
    collisions = [x.get('Account') for x in (st.get('operators') or []) if x.get('Account') in LOCAL_ACCOUNTS]
    out = {}
    for name in LOCAL_ACCOUNTS:
        row = next((x for x in rows if x.get('Account') == name), None)
        if not row:
            out[name] = {'present': False}
            continue
        parent = byid.get(int(row.get('ParentId') or 0), {})
        out[name] = {
            'present': True,
            'member_level': row.get('MemberLevel'),
            'parent_account': parent.get('Account'),
            'disabled': bool(row.get('IsDisabled')),
            'locked': bool(row.get('IsLocked')),
            'init_done': all([row.get('CustomDone'), row.get('ReturnWaterDone'), row.get('OtpDone'), row.get('AgreementDone')]),
        }
    return out, collisions


def go_account_rows():
    proc = subprocess.run(
        ['sudo', '-u', 'postgres', 'psql', '-d', 'daxin', '-tA', '-c',
         "select a.account,a.member_level,coalesce(p.account,'-') from accounts a "
         "left join accounts p on p.member_id=a.parent_id "
         "where a.account in ('zzk688','dxqa01','dxqa02','hyqa01','hyqa02','hyqa03') order by a.account;"],
        capture_output=True, text=True, timeout=15,
    )
    rows = []
    for line in proc.stdout.splitlines():
        parts = line.split('|')
        if len(parts) >= 3:
            rows.append({'account': parts[0], 'member_level': int(parts[1]), 'parent_account': None if parts[2] == '-' else parts[2]})
    return rows, proc.returncode


def scan_plaintext_secrets(secret_values):
    text_ext = {'.txt', '.json', '.jsonl', '.md', '.py', '.js', '.html', '.htm', '.css', '.log', '.sql', '.xml', '.har', '.yml', '.yaml', '.env', '.sh'}
    hits = []
    scanned = 0
    for root, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in {'.git', 'node_modules', '__pycache__', '.venv', 'venv'}]
        for name in files:
            fp = Path(root) / name
            if fp.suffix.lower() and fp.suffix.lower() not in text_ext:
                continue
            try:
                data = fp.read_bytes()
            except OSError:
                continue
            if b'\0' in data[:4096] or len(data) > 20 * 1024 * 1024:
                continue
            scanned += 1
            for key, value, source in secret_values:
                if value.encode() in data:
                    hits.append({'key': key, 'path': str(fp.relative_to(ROOT)), 'source': source})
    return {'scanned_text_files': scanned, 'checked_secret_values': len({v for _, v, _ in secret_values}), 'hits': hits}


def real_evidence_rows():
    mapping = {
        'agent3': 'capture-evidence/agent3-login-verify-20261211/verify-result.json',
        'agent4': 'capture-evidence/agent4-login-verify-20261211/verify-result.json',
        'member2': 'capture-evidence/member11-verify-20261209/member11-verify-result.json',
        'member3': 'capture-evidence/member13-verify-20261211/member13-verify-result.json',
        'member4': 'capture-evidence/member14-verify-20261211/member14-verify-result.json',
    }
    out = {}
    for label, rel in mapping.items():
        fp = ROOT / rel
        row = {'path': rel, 'exists': fp.exists(), 'passed': False}
        if fp.exists():
            try:
                row['passed'] = bool(json.loads(fp.read_text()).get('passed'))
            except Exception:
                pass
        out[label] = row
    return out


def main():
    started = time.strftime('%Y-%m-%d %H:%M:%S')
    OUTDIR.mkdir(parents=True, exist_ok=True)
    envs = {fp: read_env(fp) for fp in SECRET_FILES}
    merged = {}
    for env in envs.values():
        merged.update(env)

    required = []
    for prefix in REAL_PREFIXES:
        for suffix in ('ORIGINAL_ACCOUNT', 'PASSWORD', 'MEMBER_ID', 'CUSTOM_ACCOUNT', 'CUSTOM_PASSWORD'):
            required.append(prefix + '_' + suffix)
    missing = [k for k in required if k not in merged]
    empty = [k for k in required if k in merged and not merged[k]]

    target_keys = [p + '_CUSTOM_PASSWORD' for p in REAL_PREFIXES]
    target_keys += ['DAXIN_TEST_%s_PASSWORD' % x.upper() for x in LOCAL_ACCOUNTS]
    seen = {}
    duplicate_pairs = []
    for key in target_keys:
        value = merged.get(key, '')
        if value in seen:
            duplicate_pairs.append([seen[value], key])
        else:
            seen[value] = key

    login_proc, login_rows = run_login_check()
    local_rows, operator_collisions = local_account_rows()
    go_rows, go_rc = go_account_rows()
    secret_meta = {}
    for fp in SECRET_FILES:
        p = Path(fp)
        if p.exists():
            secret_meta[fp] = {'mode': oct(p.stat().st_mode & 0o777), 'owner_uid': p.stat().st_uid}

    secret_values = []
    for source, env in envs.items():
        for key, value in env.items():
            if len(value) >= 8 and any(x in key for x in ('PASSWORD', 'SECRET', 'TOKEN')):
                secret_values.append((key, value, source))
    scan = scan_plaintext_secrets(secret_values)
    real_evidence = real_evidence_rows()

    checks = {
        'real_key_slots_complete': not missing and not empty,
        'local_accounts_present_and_initialized': all(x.get('present') and x.get('init_done') and not x.get('disabled') and not x.get('locked') for x in local_rows.values()),
        'local_roles_minimal_correct': (
            all(local_rows.get(x, {}).get('member_level') == 3 for x in ('dxqa01', 'dxqa02'))
            and all(local_rows.get(x, {}).get('member_level') == 11 for x in ('hyqa01', 'hyqa02', 'hyqa03'))
            and not operator_collisions
        ),
        'local_agent_member_hierarchy_correct': (
            local_rows.get('dxqa01', {}).get('parent_account') == 'zzk688'
            and local_rows.get('dxqa02', {}).get('parent_account') == 'zzk688'
            and local_rows.get('hyqa01', {}).get('parent_account') == 'dxqa01'
            and local_rows.get('hyqa02', {}).get('parent_account') == 'dxqa02'
            and local_rows.get('hyqa03', {}).get('parent_account') == 'zzk688'
        ),
        'go_rows_present': go_rc == 0 and len(go_rows) >= 6,
        'local_logins_all_status_1': login_proc.returncode == 0 and len(login_rows) >= 5 and all(x['status'] == '1' for x in login_rows[:5]),
        'secret_files_mode_600': all(x.get('mode') == '0o600' for x in secret_meta.values()),
        'target_password_values_unique': not duplicate_pairs,
        'no_current_plaintext_secret_hits': not scan['hits'],
        'real_login_evidence_passed': all(x.get('exists') and x.get('passed') for x in real_evidence.values()),
    }
    payload = {
        'started': started,
        'script': 'tools/verify_qa_account_handoff.py',
        'checks': checks,
        'passed': all(checks.values()),
        'real_required_keys': {'count': len(required), 'missing': missing, 'empty': empty},
        'local_accounts': local_rows,
        'operator_collisions': operator_collisions,
        'go_account_rows': go_rows,
        'login_rows': login_rows,
        'login_evidence': 'capture-evidence/local-verification/qa-account-handoff/login-check.txt',
        'secret_file_meta': secret_meta,
        'password_duplicate_key_pairs': duplicate_pairs,
        'plaintext_scan': scan,
        'real_evidence': real_evidence,
    }
    RESULT.write_text(json.dumps(payload, ensure_ascii=False, indent=2))
    print(json.dumps({'passed': payload['passed'], 'checks': checks, 'result': str(RESULT)}, ensure_ascii=False, indent=2))
    return 0 if payload['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
