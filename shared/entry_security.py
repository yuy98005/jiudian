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


def issue_member_session(member_id, now=None):
    now = int(time.time() if now is None else now)
    expiry = now + _SESSION_TTL
    payload = '%s.%s' % (int(member_id), expiry)
    sig = hmac.new(_session_secret(), payload.encode(), hashlib.sha256).hexdigest()
    return payload + '.' + sig


def validate_member_session(value, now=None):
    try:
        mid, expiry, sig = str(value or '').split('.', 2)
        payload = '%s.%s' % (mid, expiry)
        good = hmac.new(_session_secret(), payload.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, good):
            return 0
        if int(expiry) <= int(time.time() if now is None else now):
            return 0
        return int(mid)
    except Exception:
        return 0
