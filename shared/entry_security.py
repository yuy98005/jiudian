"""入口 CSRF token 生命周期（本地仿真）。

原站使用 ASP.NET AntiForgeryToken；这里先复现其核心安全语义：
服务端签发、服务端校验、过期失效。token 在有效期内可重复提交，
不是一次性验证码。
"""
import secrets
import time

_TOKENS = {}
_SPEED_TOKENS = {}
TTL_SECONDS = 600


def issue_csrf(now=None):
    now = time.time() if now is None else now
    expired = [k for k, exp in _TOKENS.items() if exp <= now]
    for k in expired:
        _TOKENS.pop(k, None)
    token = secrets.token_urlsafe(96)
    _TOKENS[token] = now + TTL_SECONDS
    return token


def validate_csrf(token, now=None):
    if not token:
        return False
    now = time.time() if now is None else now
    exp = _TOKENS.get(token)
    return bool(exp and exp > now)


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
