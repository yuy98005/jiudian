"""入口 CSRF token 生命周期（本地仿真）。

原站使用 ASP.NET AntiForgeryToken；这里先复现其核心安全语义：
服务端签发、服务端校验、过期失效。token 在有效期内可重复提交，
不是一次性验证码。
"""
import hashlib
import hmac
import os
import secrets
import time
from urllib.parse import quote

_TOKENS = {}
_SPEED_TOKENS = {}
TTL_SECONDS = 600


def issue_csrf(now=None, cookie=None):
    now = time.time() if now is None else now
    expired = [k for k, row in _TOKENS.items() if row[0] <= now]
    for k in expired:
        _TOKENS.pop(k, None)
    token = secrets.token_urlsafe(96)
    _TOKENS[token] = (now + TTL_SECONDS, cookie or secrets.token_urlsafe(32))
    return token


def csrf_cookie(token):
    row = _TOKENS.get(token)
    return row[1] if row else ''


def validate_csrf(token, now=None, cookie=None, require_cookie=False):
    if not token:
        return False
    now = time.time() if now is None else now
    row = _TOKENS.get(token)
    if not row or row[0] <= now:
        return False
    if require_cookie and cookie != row[1]:
        return False
    return True


def issue_speed_token(now=None):
    now = time.time() if now is None else now
    for k, exp in list(_SPEED_TOKENS.items()):
        if exp <= now:
            _SPEED_TOKENS.pop(k, None)
    token = secrets.token_hex(48).upper()
    _SPEED_TOKENS[token] = now + TTL_SECONDS
    return token


def validate_speed_token(token, now=None, consume=True):
    if not token:
        return False
    now = time.time() if now is None else now
    exp = _SPEED_TOKENS.get(token)
    if not exp or exp <= now:
        return False
    if consume:
        _SPEED_TOKENS.pop(token, None)
    return True


_SESSION_SECRET_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'local_session_secret')
_SESSION_TTL = 12 * 3600


def _session_secret():
    val = os.environ.get('DAXIN_SESSION_BRIDGE_SECRET', '').strip()
    if val:
        return val.encode()
    if not os.path.exists(_SESSION_SECRET_FILE):
        with open(_SESSION_SECRET_FILE, 'w') as f:
            f.write(secrets.token_hex(32))
        os.chmod(_SESSION_SECRET_FILE, 0o600)
    return open(_SESSION_SECRET_FILE).read().strip().encode()


def issue_member_session(member_id, session_id='', now=None):
    """签发会话 cookie：memberid.expiry.sessionid.signature。
    sessionid 绑定服务端会话记录，登出/改密/重复登录可撤销。"""
    now = int(time.time() if now is None else now)
    expiry = now + _SESSION_TTL
    payload = '%s.%s.%s' % (int(member_id), expiry, str(session_id or ''))
    sig = hmac.new(_session_secret(), payload.encode(), hashlib.sha256).hexdigest()
    return payload + '.' + sig


def parse_member_session(value, now=None):
    """校验签名与过期，返回 (member_id, session_id)；无效返回 (0, '')。"""
    try:
        mid, expiry, sid, sig = str(value or '').split('.', 3)
        payload = '%s.%s.%s' % (mid, expiry, sid)
        good = hmac.new(_session_secret(), payload.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, good):
            return 0, ''
        if int(expiry) <= int(time.time() if now is None else now):
            return 0, ''
        return int(mid), sid
    except Exception:
        return 0, ''


def validate_member_session(value, now=None):
    return parse_member_session(value, now=now)[0]


BRIDGE_COOKIE = 'daxin_go_session'
CLEAR_BRIDGE_COOKIE = BRIDGE_COOKIE + '=; Path=/; Max-Age=0; SameSite=Lax; HttpOnly'


def issue_bridge_session(member_id, session_id, issuer, account=''):
    secret = os.environ.get('DAXIN_SESSION_BRIDGE_SECRET')
    if not secret or not session_id:
        return ''
    name = quote(str(account), safe='').replace('.', '%2E')
    payload = '%s.%s.%s.%s.%s' % (int(member_id), name, int(time.time()) + 12 * 3600, issuer, session_id)
    sig = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return payload + '.' + sig


def bridge_session_id(cookie_header, expected_issuer):
    secret = os.environ.get('DAXIN_SESSION_BRIDGE_SECRET')
    if not secret:
        return ''
    for part in cookie_header.split(';'):
        key, _, value = part.strip().partition('=')
        if key != BRIDGE_COOKIE:
            continue
        try:
            mid, name, expiry, issuer, sid, sig = value.split('.')
            if issuer != expected_issuer or int(expiry) <= int(time.time()):
                return ''
            if (expected_issuer == 'admin' and (mid != '0' or name)) or len(bytes.fromhex(sid)) != 16:
                return ''
            payload = value.rsplit('.', 1)[0]
            good = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
            return sid if hmac.compare_digest(sig, good) else ''
        except (ValueError, TypeError):
            return ''
    return ''


def _split_hosts(val):
    return [x.strip() for x in str(val or '').split(',') if x.strip()]


def line_urls(host):
    """测速页线路表由服务端按环境发行；JS 保持原站原字节。

    原站 `urls["0"]` 为会员线路、`urls["1"]` 为代理线路。本地/hq 不能沿用
    真实站域名，否则原版 TestSpeedAI.js 会把用户导航到真实站。
    显式配置：DAXIN_MEMBER_LINES / DAXIN_AGENT_LINES（逗号分隔 host[:port]）。
    未配置时按本地端口约定派生：会员 18084、代理 18083。
    """
    host = str(host or '127.0.0.1').strip()
    name, _, port = host.partition(':')
    member = _split_hosts(os.environ.get('DAXIN_MEMBER_LINES'))
    agent = _split_hosts(os.environ.get('DAXIN_AGENT_LINES'))
    if not member:
        member = ['%s:18084' % name] if port in ('18083', '18084') else [host]
    if not agent:
        agent = ['%s:18083' % name] if port in ('18083', '18084') else [host]
    return {'1': agent, '0': member}
