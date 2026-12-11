#!/usr/bin/env python3
"""RIZ-1313 Go 发布启动配置门禁。

用待发布二进制在隔离端口做启动矩阵：prod 缺密钥/弱密钥、开发空密码、
错误开奖模式必须快速拒绝启动；合法 prod 配置必须能起健康服务。证据只记录
键名、错误摘要和密钥长度/哈希前缀，不记录任何秘密值。
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = Path('/opt/workspaces/other-project')
OUTDIR = ROOT / 'capture-evidence/local-verification/release-startup-gate'
RESULT = OUTDIR / 'result.json'
SECRET_FILES = [
    Path('/opt/ops/secrets/daxin.env'),
    Path('/opt/ops/secrets/daxin-go-runtime.env'),
]
SECRET_KEYS = (
    'DAXIN_ADMIN_TOKEN', 'DAXIN_SESSION_BRIDGE_SECRET', 'DAXIN_JWT_SECRET',
    'DAXIN_DB_PASSWORD', 'DAXIN_AUTH_ALLOW_EMPTY_PASSWORD',
    'DAXIN_ENV', 'DAXIN_DRAW_SOURCE', 'DAXIN_DRAW_OFFICIAL_PROXY',
)


def load_env_file(fp):
    rows = {}
    try:
        for line in Path(fp).read_text().splitlines():
            if '=' in line and not line.lstrip().startswith('#'):
                key, value = line.split('=', 1)
                rows[key.strip()] = value.strip()
    except Exception:
        pass
    return rows


def runtime_env():
    env = {
        'PATH': os.environ.get('PATH', '/usr/local/bin:/usr/bin:/bin'),
        'HOME': os.environ.get('HOME', '/root'),
    }
    # 顺序与 /opt/ops/daxin-go-start.sh 一致：后者覆盖前者。
    merged = {}
    for fp in SECRET_FILES:
        merged.update(load_env_file(fp))
    for key, value in merged.items():
        if key.startswith('DAXIN_'):
            env[key] = value
    return env, merged


def redact(text, merged):
    out = text or ''
    for key, value in merged.items():
        sensitive = any(part in key for part in ('PASSWORD', 'SECRET', 'TOKEN'))
        if sensitive and len(value) >= 8:
            out = out.replace(value, '<redacted:%s>' % key)
    return out


def port_open(port):
    try:
        sock = socket.create_connection(('127.0.0.1', port), timeout=0.3)
        sock.close()
        return True
    except OSError:
        return False


def http_json(path, timeout=3):
    try:
        with urllib.request.urlopen(path, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode('utf-8'))
        except Exception:
            return e.code, {}
    except Exception:
        return 0, {}


def terminate_tree(proc):
    if proc.poll() is not None:
        return
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except Exception:
        try:
            proc.terminate()
        except Exception:
            pass
    try:
        proc.wait(timeout=3)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
        proc.wait(timeout=3)


def run_case(name, binary, base_env, case_dir, merged, expect_start=False, mutate=None, drop=(), must_contain='', timeout=7):
    env = dict(base_env)
    for key in drop:
        env.pop(key, None)
    for key, value in (mutate or {}).items():
        if value is None:
            env.pop(key, None)
        else:
            env[key] = value
    started = time.time()
    proc = subprocess.Popen(
        [str(binary)],
        cwd=str(ROOT / 'daxin-server'),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    health = {'http': 0}
    ready = {'http': 0}
    timed_out = False
    if expect_start:
        deadline = time.time() + timeout
        while time.time() < deadline and proc.poll() is None:
            code, payload = http_json('http://127.0.0.1:%s/healthz' % env['DAXIN_PORT'], timeout=1)
            if code == 200:
                health = {'http': code, 'payload': payload}
                rcode, rpayload = http_json('http://127.0.0.1:%s/readyz' % env['DAXIN_PORT'], timeout=2)
                ready = {'http': rcode, 'payload': rpayload}
                break
            time.sleep(0.25)
        terminate_tree(proc)
    else:
        deadline = time.time() + 2.8
        while time.time() < deadline and proc.poll() is None:
            time.sleep(0.08)
        if proc.poll() is None:
            timed_out = True
            terminate_tree(proc)
    try:
        stdout, stderr = proc.communicate(timeout=2)
    except subprocess.TimeoutExpired:
        terminate_tree(proc)
        stdout, stderr = proc.communicate(timeout=2)
    duration = round(time.time() - started, 3)
    stdout_tail = redact('\n'.join((stdout or '').splitlines()[-20:]), merged)
    stderr_tail = redact('\n'.join((stderr or '').splitlines()[-20:]), merged)
    (case_dir / (name + '.stdout.txt')).write_text(stdout_tail, encoding='utf-8')
    (case_dir / (name + '.stderr.txt')).write_text(stderr_tail, encoding='utf-8')
    combined = stdout_tail + '\n' + stderr_tail
    row = {
        'case': name,
        'expect_start': expect_start,
        'returncode': proc.returncode,
        'duration_seconds': duration,
        'timed_out_still_running': timed_out,
        'must_contain': must_contain,
        'contains_expected_error': (not must_contain) or (must_contain in combined),
        'stdout_file': str(case_dir / (name + '.stdout.txt')),
        'stderr_file': str(case_dir / (name + '.stderr.txt')),
        'stderr_tail': stderr_tail[-500:],
    }
    if expect_start:
        row['health'] = health
        row['ready'] = ready
        row['passed'] = (
            health.get('http') == 200
            and (health.get('payload') or {}).get('status') == 'ok'
            and ready.get('http') == 200
            and (ready.get('payload') or {}).get('postgres') is True
            and (ready.get('payload') or {}).get('redis') is True
        )
    else:
        row['passed'] = (
            proc.returncode not in (None, 0)
            and not timed_out
            and row['contains_expected_error']
        )
    return row


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--binary', default='/opt/ops/bin/daxin-srv')
    parser.add_argument('--port', type=int, default=19131)
    args = parser.parse_args()
    binary = Path(args.binary)
    OUTDIR.mkdir(parents=True, exist_ok=True)
    case_dir = OUTDIR / 'case-logs'
    case_dir.mkdir(parents=True, exist_ok=True)
    started = time.strftime('%Y-%m-%d %H:%M:%S')
    checks = {}
    details = {
        'boundary': '仅在隔离本机端口启动待测 Go 二进制；不改 nginx、不触真实站、不写 Go 业务数据',
        'binary': str(binary),
    }
    if not binary.exists():
        payload = {'passed': False, 'checks': {'binary_exists': False}, 'details': details}
        RESULT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 1

    base_env, merged = runtime_env()
    base_env['DAXIN_PORT'] = str(args.port)
    # 合法基线强制为发布口径。若 secrets 中旧值不安全，这里先验证目标口径；
    # 实际部署是否一致由 running process/deploy 复核单独检查。
    base_env['DAXIN_ENV'] = 'prod'
    base_env['DAXIN_DRAW_SOURCE'] = 'official'
    base_env['DAXIN_AUTH_ALLOW_EMPTY_PASSWORD'] = 'false'
    base_env.pop('DAXIN_DATABASE_URL', None)

    details['binary_sha256_12'] = hashlib.sha256(binary.read_bytes()).hexdigest()[:12]
    details['binary_size'] = binary.stat().st_size
    details['secret_key_presence'] = {k: bool(merged.get(k)) for k in SECRET_KEYS if k in merged or k.endswith('TOKEN')}
    checks['secret_keys_available_for_valid_baseline'] = all(
        bool(base_env.get(k)) for k in ('DAXIN_DB_PASSWORD', 'DAXIN_JWT_SECRET', 'DAXIN_ADMIN_TOKEN', 'DAXIN_SESSION_BRIDGE_SECRET')
    )
    checks['test_port_free_before'] = not port_open(args.port)

    rows = []
    if checks['secret_keys_available_for_valid_baseline'] and checks['test_port_free_before']:
        valid = run_case('valid_prod_baseline', binary, base_env, case_dir, merged, expect_start=True, timeout=8)
        rows.append(valid)
        reject_cases = [
            ('missing_db_password', {'drop': ('DAXIN_DB_PASSWORD', 'DAXIN_DATABASE_URL')}, 'DAXIN_DATABASE_URL or DAXIN_DB_PASSWORD missing'),
            ('missing_jwt_secret', {'drop': ('DAXIN_JWT_SECRET',)}, 'DAXIN_JWT_SECRET missing'),
            ('missing_admin_token', {'drop': ('DAXIN_ADMIN_TOKEN',)}, 'DAXIN_ADMIN_TOKEN missing'),
            ('missing_bridge_secret', {'drop': ('DAXIN_SESSION_BRIDGE_SECRET',)}, 'DAXIN_SESSION_BRIDGE_SECRET missing'),
            ('short_admin_token', {'mutate': {'DAXIN_ADMIN_TOKEN': 'short'}}, 'DAXIN_ADMIN_TOKEN too short'),
            ('default_jwt_secret', {'mutate': {'DAXIN_JWT_SECRET': 'dev-secret-change-in-prod'}}, 'DAXIN_JWT_SECRET uses development default'),
            ('empty_password_enabled', {'mutate': {'DAXIN_AUTH_ALLOW_EMPTY_PASSWORD': 'true'}}, 'DAXIN_AUTH_ALLOW_EMPTY_PASSWORD must be explicitly false in prod'),
            ('empty_password_missing', {'drop': ('DAXIN_AUTH_ALLOW_EMPTY_PASSWORD',)}, 'DAXIN_AUTH_ALLOW_EMPTY_PASSWORD must be explicitly false in prod'),
            ('env_typo', {'mutate': {'DAXIN_ENV': 'production'}}, 'DAXIN_ENV invalid'),
            ('draw_source_auto', {'mutate': {'DAXIN_DRAW_SOURCE': 'auto'}}, 'DAXIN_DRAW_SOURCE must be official in prod'),
            ('draw_source_local', {'mutate': {'DAXIN_DRAW_SOURCE': 'local'}}, 'DAXIN_DRAW_SOURCE must be official in prod'),
            ('draw_source_typo', {'mutate': {'DAXIN_DRAW_SOURCE': 'offical'}}, 'DAXIN_DRAW_SOURCE invalid'),
        ]
        for name, spec, needle in reject_cases:
            rows.append(run_case(
                name, binary, base_env, case_dir, merged,
                expect_start=False,
                mutate=spec.get('mutate'), drop=spec.get('drop', ()),
                must_contain=needle,
            ))
    else:
        details['skip_reason'] = 'baseline secret keys missing or test port occupied'

    details['cases'] = rows
    checks['valid_prod_baseline_starts'] = any(x['case'] == 'valid_prod_baseline' and x['passed'] for x in rows)
    checks['all_unsafe_configs_rejected'] = bool(rows) and all(x['passed'] for x in rows if x['case'] != 'valid_prod_baseline')
    checks['test_port_free_after'] = not port_open(args.port)

    # 输出文件整体做一次秘密值替换，防止第三方库 panic 带配置细节。
    for fp in case_dir.glob('*.txt'):
        fp.write_text(redact(fp.read_text(encoding='utf-8', errors='ignore'), merged), encoding='utf-8')

    passed = all(checks.values())
    payload = {
        'passed': passed,
        'started': started,
        'checks': checks,
        'details': details,
        'redaction': '秘密值不写入；case 日志已按键值替换',
    }
    RESULT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    # 最后再扫 result（理论上已无秘密）。
    text = RESULT.read_text(encoding='utf-8')
    RESULT.write_text(redact(text, merged), encoding='utf-8')
    print(json.dumps({'passed': passed, 'checks': checks, 'result': str(RESULT)}, ensure_ascii=False, indent=2))
    return 0 if passed else 1


if __name__ == '__main__':
    sys.exit(main())
