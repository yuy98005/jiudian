#!/usr/bin/env python3
"""真实站按账号/分端锁。RIZ-1574。

会员：real-site-<账号>.lock
代理：real-site-agent.lock
管理只读：real-site-admin.lock
敏感模块：real-site-module-<模块>.lock（跨账号互斥）
遗留全局 real-site.lock 仍被其他进程持有时，新锁一律放弃。
本进程自己持有的遗留全局锁不阻止它再取分锁。
"""
import os
import re
import time
import uuid
from pathlib import Path
from contextlib import contextmanager

LOCK_ROOT = Path('/opt/ops/devin-dispatcher')
NAME_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$')
LEGACY_NAME = 'real-site.lock'


class RealSiteLockBusy(RuntimeError):
    pass


def _name(value, label):
    value = str(value or '').strip().lower()
    if not NAME_RE.fullmatch(value):
        raise ValueError('invalid real-site %s lock name' % label)
    return value


def _clear_dead_gate(gate):
    # 固定旧目录 inode。并发清理者只有成功 unlink 旧 owner 的一方能 rmdir，
    # 落后的清理者不会删掉刚被另一进程重新创建的门。
    try:
        fd = os.open(gate, os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            with os.fdopen(os.open('owner', os.O_RDONLY, dir_fd=fd)) as owner:
                pid = int(owner.read().strip().split(':')[0])
            if pid <= 0:
                return False
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                os.unlink('owner', dir_fd=fd)
                gate.rmdir()
                return True
        finally:
            os.close(fd)
    except (OSError, ValueError, OverflowError):
        pass  # 无法确认死亡（含尚未写入 owner）时保守地报忙。
    return False


@contextmanager
def _gate(root):
    # 原子 mkdir 是两条路径唯一的入口。检查对方和创建己方都在门内，
    # 全局扫描为空与分锁检查全局不存在不能交错后各自成功。
    gate = root / 'real-site.gate'
    while True:
        try:
            gate.mkdir()
            break
        except FileExistsError:
            if not _clear_dead_gate(gate):
                yield False
                return
    try:
        (gate / 'owner').write_text(str(os.getpid()), encoding='utf-8')
        yield True
    finally:
        (gate / 'owner').unlink(missing_ok=True)
        gate.rmdir()


def _owned_here(path):
    try:
        owner = (path / 'owner').read_text(encoding='utf-8').strip()
    except OSError:
        return False
    return owner.split(':', 1)[0] == str(os.getpid())


class RealSiteLock:
    def __init__(self, issue, account=None, end=None, sensitive_module=None, root=None):
        if bool(account) == bool(end):
            raise ValueError('choose exactly one account lock or endpoint lock')
        if end and end not in ('agent', 'admin'):
            raise ValueError('endpoint lock must be agent or admin')
        self.issue = str(issue)
        self.account = _name(account, 'account') if account else None
        self.end = end
        self.sensitive_module = _name(sensitive_module, 'module') if sensitive_module else None
        self.root = Path(root or LOCK_ROOT)
        scope = self.account or self.end
        self.lock_path = self.root / ('real-site-%s.lock' % scope)
        self.module_path = (
            self.root / ('real-site-module-%s.lock' % self.sensitive_module)
            if self.sensitive_module else None
        )
        self.owner_token = '%s:%s' % (os.getpid(), uuid.uuid4().hex)
        self.busy_path = None
        self._held = []

    def _legacy_blocks(self):
        legacy = self.root / LEGACY_NAME
        if not legacy.exists():
            return False
        if _owned_here(legacy):
            return False
        self.busy_path = legacy
        return True

    def _acquire_path(self, path, scope):
        try:
            path.mkdir()
        except FileExistsError:
            self.busy_path = path
            return False
        try:
            (path / 'issue').write_text(self.issue + '\n', encoding='utf-8')
            (path / 'owner').write_text(self.owner_token + '\n', encoding='utf-8')
            (path / 'scope').write_text(scope + '\n', encoding='utf-8')
            (path / 'created_at').write_text(time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()) + '\n', encoding='utf-8')
        except Exception:
            self._remove_path(path, check_owner=False)
            raise
        self._held.append(path)
        return True

    def acquire(self):
        if self._held:
            raise RuntimeError('real-site lock already acquired by this lease')
        self.busy_path = None
        return _acquire_group([self], reuse=False)

    def _remove_path(self, path, check_owner=True):
        if check_owner:
            owner = (path / 'owner').read_text(encoding='utf-8').strip()
            if owner != self.owner_token:
                raise RuntimeError('real-site lock owner changed: %s' % path.name)
        for name in ('issue', 'owner', 'scope', 'created_at'):
            (path / name).unlink(missing_ok=True)
        path.rmdir()

    def release(self):
        errors = []
        while self._held:
            path = self._held.pop()
            try:
                self._remove_path(path)
            except Exception as exc:
                errors.append(exc)
        if errors:
            raise RuntimeError('; '.join(str(exc) for exc in errors))

    def __enter__(self):
        if not self.acquire():
            raise RealSiteLockBusy('real-site lock busy: %s' % self.busy_path)
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.release()
        return False


def _acquire_group(leases, reuse):
    first = leases[0]
    with _gate(first.root) as entered:
        if not entered:
            first.busy_path = first.root / 'real-site.gate'
            return False
        if first._legacy_blocks():
            return False
        # 整组使用同一 owner token，由 first 记录本次新建的全部路径。
        paths = {}
        for lease in leases:
            paths[lease.lock_path] = lease.account or lease.end
            if lease.module_path:
                paths[lease.module_path] = 'module:' + lease.sensitive_module
        success = False
        try:
            for path, scope in paths.items():
                # 仅旧入口可借用外层锁。借用路径不加入 _held。
                if reuse and _owned_here(path):
                    continue
                if not first._acquire_path(path, scope):
                    return False
            success = True
            return True
        finally:
            if not success:
                first.release()


@contextmanager
def legacy_scopes(issue, scopes, root=None):
    leases = [RealSiteLock(issue, root=root, **scope) for scope in scopes]
    if not leases:
        raise ValueError('missing real-site scopes')
    if not _acquire_group(leases, reuse=True):
        raise RealSiteLockBusy('real-site lock busy')
    try:
        yield
    finally:
        leases[0].release()


def _write_meta(path, issue, scope, owner):
    (path / 'issue').write_text(str(issue) + '\n', encoding='utf-8')
    (path / 'owner').write_text(owner + '\n', encoding='utf-8')
    (path / 'scope').write_text(scope + '\n', encoding='utf-8')
    (path / 'created_at').write_text(time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()) + '\n', encoding='utf-8')


def acquire_legacy_global(issue, root=None):
    """占遗留全局锁。已有分锁时放弃，避免新旧协议并行。"""
    root = Path(root or LOCK_ROOT)
    with _gate(root) as entered:
        if not entered:
            return False, root / 'real-site.gate'
        return _legacy_inside_gate(issue, root)


def _legacy_inside_gate(issue, root):
    others = sorted(p for p in root.glob('real-site-*.lock') if p.is_dir())
    if others:
        return False, others[0]
    path = root / LEGACY_NAME
    try:
        path.mkdir()
    except FileExistsError:
        return False, path
    try:
        _write_meta(path, issue, 'legacy-global', str(os.getpid()))
    except Exception:
        for name in ('issue', 'owner', 'scope', 'created_at'):
            (path / name).unlink(missing_ok=True)
        path.rmdir()
        raise
    return True, path


def release_legacy_global(issue, root=None):
    root = Path(root or LOCK_ROOT)
    path = root / LEGACY_NAME
    if not path.exists():
        return
    owner = (path / 'owner').read_text(encoding='utf-8').strip()
    held_issue = (path / 'issue').read_text(encoding='utf-8').strip()
    if owner != str(os.getpid()) or held_issue != str(issue):
        raise RuntimeError('legacy real-site lock owner changed')
    for name in ('issue', 'owner', 'scope', 'created_at'):
        (path / name).unlink(missing_ok=True)
    path.rmdir()
