#!/usr/bin/env python3
"""验证本地 QA 测试账号可登录：代理端、会员 PC、会员 H5，并核对 Go 桥接身份。"""
import json
import os
import sys
import urllib.parse
import urllib.request
import urllib.error
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import padding

ROOT = Path('/opt/workspaces/other-project')
sys.path.insert(0, str(ROOT / 'shared'))
import sim  # noqa: E402

CRED = Path('/opt/ops/secrets/daxin-sim-test-accounts.env')
# 域名对外走 Cloudflare（非浏览器 UA 会被 1010 拦截），本地验证固定走本机 nginx + Host 头
LOCAL = 'http://127.0.0.1'
AGENT_BASE = LOCAL
AGENT_HOST = 'agent.hq888888.cc'
MEMBER_BASE = LOCAL
MEMBER_HOST = 'hq888888.cc'
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/150.0 Safari/537.36'


def enc(text):
    pem = open(os.path.join(sim.BASE, 'local_rsa_private.pem'), 'rb').read()
    key = serialization.load_pem_private_key(pem, password=None).public_key()
    return key.encrypt(text.encode(), padding.PKCS1v15()).hex().upper()


def load_creds():
    out = {}
    for line in CRED.read_text().splitlines():
        if '=' in line and not line.startswith('#'):
            k, v = line.split('=', 1)
            out[k.strip()] = v.strip()
    return out


def post(base, path, info, host):
    # 仿真端按 ASP.NET 表单读取（parse_qs），不能用 JSON body
    body = urllib.parse.urlencode({'Info': info}).encode()
    req = urllib.request.Request(base + path, data=body,
                                 headers={'Content-Type': 'application/x-www-form-urlencoded',
                                          'Host': host, 'User-Agent': UA})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.loads(r.read().decode() or '{}'), r.headers.get_all('Set-Cookie') or []
    except urllib.error.HTTPError as e:
        return {'Status': -e.code, 'Data': e.read().decode()[:120]}, []
    except Exception as e:  # noqa: BLE001
        return {'Status': -1, 'Data': str(e)[:120]}, []


def get_with_cookie(url, cookie, host):
    req = urllib.request.Request(url, headers={'Cookie': cookie, 'Host': host, 'User-Agent': UA})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, r.read().decode()[:160]
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:160]
    except Exception as e:  # noqa: BLE001
        return -1, str(e)[:160]


def main():
    creds = load_creds()
    rows = []
    for account, end in (('dxqa01', 'agent'), ('dxqa02', 'agent'),
                         ('hyqa01', 'member'), ('hyqa02', 'member'), ('hyqa03', 'member')):
        pw = creds.get('DAXIN_TEST_%s_PASSWORD' % account.upper())
        if not pw:
            rows.append((account, end, 'NO_CRED', '', ''))
            continue
        base = AGENT_BASE if end == 'agent' else MEMBER_BASE
        host = AGENT_HOST if end == 'agent' else MEMBER_HOST
        res, cookies = post(base, '/Member/DoLogin', enc(account + ',' + pw), host)
        cookie = '; '.join(c.split(';')[0] for c in cookies)
        go = ''
        if end == 'agent' and res.get('Status') == 1 and cookie:
            code, text = get_with_cookie(base + '/Report/GetReportLimitDays', cookie, host)
            try:
                go = '%s/ParentLevel=%s' % (code, json.loads(text).get('Data', {}).get('ParentLevel'))
            except Exception:  # noqa: BLE001
                go = '%s/%s' % (code, text[:40])
        if end == 'member' and res.get('Status') == 1 and cookie:
            code, text = get_with_cookie(base + '/App/GetPersonalInfo', cookie, host)
            go = 'personal=%s' % code
        rows.append((account, end, res.get('Status'), (res.get('Data') or '')[:40], go))

    print('%-8s %-7s %-6s %-40s %s' % ('账号', '端', '登录', '业务返回', '附加核对'))
    for r in rows:
        print('%-8s %-7s %-6s %-40s %s' % r)
    return 0 if all(str(r[2]) == '1' for r in rows) else 1


if __name__ == '__main__':
    sys.exit(main())
