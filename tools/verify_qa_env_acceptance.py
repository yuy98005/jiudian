#!/usr/bin/env python3
"""RIZ-1276 QA 隔离环境运维复核：状态、登录、隔离、重置、样本可追溯。

不登录在用 group1-3，避免单会话语义踢掉测试人员；另起一次性 group9
canary 验证登录/隔离/reset，结束后停止并清理。密码只从 secrets 文件读，
证据不写密码。
"""
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding

ROOT = Path('/opt/workspaces/other-project')
ENV_ROOT = Path('/opt/ops/qa-env')
BASELINE = ENV_ROOT / 'baseline'
OUTDIR = ROOT / 'capture-evidence' / 'local-verification' / 'qa-env-acceptance'
RESULT = OUTDIR / 'result.json'
CRED = Path('/opt/ops/secrets/daxin-sim-test-accounts.env')
CANARY_GROUP = 9
UA = 'qa-env-acceptance/1.0'
ENDS = ('admin', 'agent', 'member')


def ports_for(group):
    return {
        'admin': 18082 + group * 100,
        'agent': 18083 + group * 100,
        'member': 18084 + group * 100,
    }


def sha256(fp):
    return hashlib.sha256(Path(fp).read_bytes()).hexdigest()


def load_json(fp, default=None):
    try:
        return json.loads(Path(fp).read_text())
    except Exception:
        return default


def load_creds():
    out = {}
    if CRED.exists():
        for line in CRED.read_text().splitlines():
            if '=' in line and not line.startswith('#'):
                k, v = line.split('=', 1)
                out[k.strip()] = v.strip()
    return out


def encrypt_login(text):
    pem = (ROOT / 'shared' / 'local_rsa_private.pem').read_bytes()
    key = serialization.load_pem_private_key(pem, password=None).public_key()
    return key.encrypt(text.encode(), padding.PKCS1v15()).hex().upper()


def post_login(port, account, password):
    info = encrypt_login(account + ',' + password)
    body = urllib.parse.urlencode({'Info': info}).encode()
    req = urllib.request.Request(
        'http://127.0.0.1:%d/Member/DoLogin' % port,
        data=body,
        headers={'Content-Type': 'application/x-www-form-urlencoded', 'User-Agent': UA},
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            payload = json.loads(r.read().decode('utf-8') or '{}')
            cookies = r.headers.get_all('Set-Cookie') or []
            cookie = '; '.join(c.split(';')[0] for c in cookies)
            return {'http': r.status, 'status': payload.get('Status'), 'data': payload.get('Data'), 'cookie': cookie}
    except urllib.error.HTTPError as e:
        return {'http': e.code, 'status': None, 'data': e.read().decode('utf-8', 'ignore')[:100], 'cookie': ''}
    except Exception as e:  # noqa: BLE001
        return {'http': 0, 'status': None, 'data': type(e).__name__ + ': ' + str(e)[:100], 'cookie': ''}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


OPENER = urllib.request.build_opener(NoRedirect)


def get_no_redirect(url, cookie=''):
    headers = {'User-Agent': UA}
    if cookie:
        headers['Cookie'] = cookie
    req = urllib.request.Request(url, headers=headers)
    try:
        with OPENER.open(req, timeout=8) as r:
            body = r.read().decode('utf-8', 'ignore')
            return {'http': r.status, 'body': body[:240], 'json': parse_json_or_none(body)}
    except urllib.error.HTTPError as e:
        body = e.read().decode('utf-8', 'ignore')
        return {'http': e.code, 'body': body[:240], 'json': parse_json_or_none(body)}
    except Exception as e:  # noqa: BLE001
        return {'http': 0, 'body': type(e).__name__ + ': ' + str(e)[:120], 'json': None}


def parse_json_or_none(text):
    try:
        return json.loads(text)
    except Exception:
        return None


def probe_http(port, path='/'):
    return get_no_redirect('http://127.0.0.1:%d%s' % (port, path))['http']


def port_open(port):
    try:
        sock = socket.create_connection(('127.0.0.1', port), timeout=0.4)
        sock.close()
        return True
    except OSError:
        return False


def run_cmd(args, timeout=40):
    proc = subprocess.run(args, cwd=str(ROOT), capture_output=True, text=True, timeout=timeout)
    return {
        'argv': [str(x) for x in args],
        'returncode': proc.returncode,
        'stdout_tail': '\n'.join(proc.stdout.splitlines()[-12:]),
        'stderr_tail': '\n'.join(proc.stderr.splitlines()[-12:]),
    }


def wait_group_http(group, timeout=10):
    deadline = time.time() + timeout
    rows = {}
    for end, port in ports_for(group).items():
        code = probe_http(port)
        while code != 200 and time.time() < deadline:
            time.sleep(0.25)
            code = probe_http(port)
        rows[end] = {'port': port, 'http': code}
    return rows


def pid_env(group, end):
    fp = ENV_ROOT / ('group%d' % group) / ('%s.pid' % end)
    try:
        pid = int(fp.read_text().strip())
        raw = Path('/proc/%d/environ' % pid).read_bytes()
    except Exception:
        return {'pid': 0, 'running': False}
    vals = {}
    for item in raw.split(b'\0'):
        if b'=' not in item:
            continue
        k, v = item.split(b'=', 1)
        if k in (b'DAXIN_STATE_FILE', b'DAXIN_BETS_FILE', b'PORT'):
            vals[k.decode()] = v.decode()
    try:
        os.kill(pid, 0)
        running = True
    except OSError:
        running = False
    return {'pid': pid, 'running': running, 'env': vals}


def group_surface(group):
    rows = {}
    for end, port in ports_for(group).items():
        rows[end] = {'port': port, 'http': probe_http(port), **pid_env(group, end)}
    return rows


def summarize_baseline():
    manifest = load_json(BASELINE / 'manifest.json', {}) or {}
    state = load_json(BASELINE / 'state.json', {}) or {}
    bets = load_json(BASELINE / 'bets.json', []) or []
    accounts = state.get('agent_accounts') or []
    by_id = {int(x.get('MemberId') or 0): x for x in accounts}
    qa_names = manifest.get('qa_accounts') or []
    qa_rows = {}
    for name in qa_names:
        row = next((x for x in accounts if str(x.get('Account') or '') == name), None)
        if row:
            parent = by_id.get(int(row.get('ParentId') or 0)) or {}
            qa_rows[name] = {
                'present': True,
                'member_level': row.get('MemberLevel'),
                'parent_account': parent.get('Account') or row.get('ParentId'),
                'custom_done': bool(row.get('CustomDone')),
                'return_water_done': bool(row.get('ReturnWaterDone')),
                'otp_done': bool(row.get('OtpDone')),
            }
        else:
            qa_rows[name] = {'present': False}
    commit = str(manifest.get('git_commit') or '')
    commit_check = subprocess.run(
        ['git', 'cat-file', '-e', commit + '^{commit}'], cwd=str(ROOT),
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    ).returncode == 0 if commit else False
    samples = sorted({
        '%s:%s' % (r.get('GameId'), r.get('PeriodNo'))
        for r in bets if r.get('GameId') and r.get('PeriodNo')
    })
    return {
        'manifest': manifest,
        'manifest_present': bool(manifest),
        'git_commit': commit,
        'git_commit_exists': commit_check,
        'state_sha256': sha256(BASELINE / 'state.json') if (BASELINE / 'state.json').exists() else '',
        'bets_sha256': sha256(BASELINE / 'bets.json') if (BASELINE / 'bets.json').exists() else '',
        'qa_accounts': qa_rows,
        'bet_count': len(bets),
        'bet_games': sorted({int(r.get('GameId') or 0) for r in bets if r.get('GameId')}),
        'fixed_samples': samples,
    }


def main():
    started = time.strftime('%Y-%m-%d %H:%M:%S')
    OUTDIR.mkdir(parents=True, exist_ok=True)
    checks = {}
    details = {'started': started, 'script': 'tools/verify_qa_env_acceptance.py'}
    canary_dir = ENV_ROOT / ('group%d' % CANARY_GROUP)
    canary_dir_preexisting = canary_dir.exists()
    canary_processes = {end: pid_env(CANARY_GROUP, end) for end in ENDS}
    canary_active = any(port_open(p) for p in ports_for(CANARY_GROUP).values()) or any(x.get('running') for x in canary_processes.values())
    canary_created = False

    baseline = summarize_baseline()
    details['baseline'] = baseline
    checks['baseline_manifest_present'] = baseline['manifest_present']
    checks['baseline_git_commit_traceable'] = baseline['git_commit_exists']
    checks['baseline_qa_accounts_present'] = bool(baseline['qa_accounts']) and all(x.get('present') for x in baseline['qa_accounts'].values())
    checks['baseline_fixed_samples_present'] = baseline['bet_count'] > 0 and any(x.startswith('2001:') for x in baseline['fixed_samples'])

    surfaces = {str(g): group_surface(g) for g in (1, 2, 3)}
    details['production_group_surface'] = surfaces
    checks['groups_1_to_3_all_http_200'] = all(
        row['http'] == 200 for surface in surfaces.values() for row in surface.values()
    )
    env_ok = True
    for g in (1, 2, 3):
        expected = ports_for(g)
        for end in ENDS:
            row = surfaces[str(g)][end]
            env = row.get('env') or {}
            expected_state = str(ENV_ROOT / ('group%d' % g) / 'state.json')
            expected_bets = str(ENV_ROOT / ('group%d' % g) / 'bets.json')
            if not row.get('running') or env.get('DAXIN_STATE_FILE') != expected_state or env.get('DAXIN_BETS_FILE') != expected_bets or env.get('PORT') != str(expected[end]):
                env_ok = False
    checks['group_process_state_paths_isolated'] = env_ok

    before_main_hashes = {}
    for g in (1, 2, 3):
        before_main_hashes[str(g)] = {
            'state': sha256(ENV_ROOT / ('group%d' % g) / 'state.json'),
            'bets': sha256(ENV_ROOT / ('group%d' % g) / 'bets.json'),
        }
    details['main_group_hashes_before_canary'] = before_main_hashes

    creds = load_creds()
    details['canary'] = {
        'group': CANARY_GROUP,
        'dir_preexisting': canary_dir_preexisting,
        'active': canary_active,
        'processes_before': canary_processes,
    }
    checks['canary_slot_free'] = not canary_active

    if not canary_active:
        try:
            start_action = 'reset' if canary_dir_preexisting else 'start'
            start = run_cmd([sys.executable, 'tools/qa_env.py', start_action, str(CANARY_GROUP)], timeout=35)
            canary_created = start['returncode'] == 0
            details['canary']['start_action'] = start_action
            details['canary']['start'] = start
            surface = wait_group_http(CANARY_GROUP, timeout=12)
            details['canary']['surface_after_start'] = surface
            checks['canary_start_all_http_200'] = all(x['http'] == 200 for x in surface.values())

            login_plan = [
                ('admin', 'zzkk688888', 'x', '/App/Index', 'page'),
                ('agent', 'dxqa01', creds.get('DAXIN_TEST_DXQA01_PASSWORD', ''), '/App/GetStatus', 'api'),
                ('member', 'hyqa01', creds.get('DAXIN_TEST_HYQA01_PASSWORD', ''), '/App/GetPersonalInfo', 'api'),
            ]
            login_rows = []
            for end, account, password, access_path, access_kind in login_plan:
                port = ports_for(CANARY_GROUP)[end]
                login = post_login(port, account, password)
                access = get_no_redirect('http://127.0.0.1:%d%s' % (port, access_path), login.get('cookie') or '')
                payload = access.get('json') or {}
                access_ok = access['http'] == 200 and (access_kind == 'page' or payload.get('Status') == 1)
                login_rows.append({
                    'end': end,
                    'account': account,
                    'login_http': login['http'],
                    'login_status': login['status'],
                    'access_path': access_path,
                    'access_http': access['http'],
                    'access_status': payload.get('Status') if isinstance(payload, dict) else None,
                    'access_ok': access_ok,
                })
            details['canary']['login_access'] = login_rows
            checks['canary_three_end_logins_ok'] = all(x['login_status'] == 1 for x in login_rows)
            checks['canary_three_end_access_ok'] = all(x['access_ok'] for x in login_rows)

            canary_state = ENV_ROOT / ('group%d' % CANARY_GROUP) / 'state.json'
            canary_bets = ENV_ROOT / ('group%d' % CANARY_GROUP) / 'bets.json'
            dirty_state = sha256(canary_state)
            details['canary']['dirty_state_sha256'] = dirty_state
            details['canary']['baseline_state_sha256'] = baseline['state_sha256']
            checks['canary_login_mutated_only_canary_state'] = dirty_state != baseline['state_sha256']

            after_main_hashes = {}
            for g in (1, 2, 3):
                after_main_hashes[str(g)] = {
                    'state': sha256(ENV_ROOT / ('group%d' % g) / 'state.json'),
                    'bets': sha256(ENV_ROOT / ('group%d' % g) / 'bets.json'),
                }
            details['main_group_hashes_after_canary'] = after_main_hashes
            details['main_groups_byte_stable_during_canary'] = before_main_hashes == after_main_hashes

            reset = run_cmd([sys.executable, 'tools/qa_env.py', 'reset', str(CANARY_GROUP)], timeout=35)
            details['canary']['reset'] = reset
            surface_reset = wait_group_http(CANARY_GROUP, timeout=12)
            details['canary']['surface_after_reset'] = surface_reset
            post_state = sha256(canary_state)
            post_bets = sha256(canary_bets)
            details['canary']['post_reset_state_sha256'] = post_state
            details['canary']['post_reset_bets_sha256'] = post_bets
            checks['canary_reset_returns_http_200'] = reset['returncode'] == 0 and all(x['http'] == 200 for x in surface_reset.values())
            checks['canary_reset_restores_baseline_bytes'] = post_state == baseline['state_sha256'] and post_bets == baseline['bets_sha256']
        except Exception as e:  # noqa: BLE001
            details['canary']['fatal_error'] = type(e).__name__ + ': ' + str(e)
            checks['canary_no_fatal_error'] = False
        finally:
            stop = run_cmd([sys.executable, 'tools/qa_env.py', 'stop', str(CANARY_GROUP)], timeout=20)
            details['canary']['stop'] = stop
            time.sleep(0.5)
            if canary_created and canary_dir.exists():
                shutil.rmtree(canary_dir)
            details['canary']['cleanup'] = {
                'dir_exists': canary_dir.exists(),
                'ports_open': {end: port_open(port) for end, port in ports_for(CANARY_GROUP).items()},
            }
            checks['canary_cleanup_ok'] = (not canary_dir.exists()) and not any(details['canary']['cleanup']['ports_open'].values())

    details['checks'] = checks
    details['passed'] = all(checks.values())
    details['duration_seconds'] = round(time.time() - time.mktime(time.strptime(started, '%Y-%m-%d %H:%M:%S')), 3)
    RESULT.write_text(json.dumps(details, ensure_ascii=False, indent=2))
    print(json.dumps({'passed': details['passed'], 'checks': checks, 'result': str(RESULT)}, ensure_ascii=False, indent=2))
    return 0 if details['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
