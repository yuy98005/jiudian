#!/usr/bin/env python3
"""Local Devin role dispatcher web UI.

Binds to localhost by default. Requires a token stored outside the repository.
The dispatcher resumes existing local Devin CLI sessions by ID and sends a short
continuation prompt. It intentionally skips sessions whose Devin lock is held.
"""
import argparse
import base64
import fcntl
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import subprocess
import threading
import time
from collections import deque
from datetime import datetime
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path('/opt/workspaces/other-project')
DEVIN_BIN = Path(os.environ.get(
    'DEVIN_BIN',
    '/root/.devin-server/bin/fd34b432f577cc995a45a16b9f07301b287dc589/extensions/windsurf/devin/bin/devin'))
CLI_HOME = Path(os.environ.get('DEVIN_CLI_HOME', '/root/.local/share/devin/cli'))
SESSIONS_DB = CLI_HOME / 'sessions.db'
LOCK_DIR = CLI_HOME / 'session_locks'
STATE_DIR = Path(os.environ.get('DEVIN_DISPATCHER_HOME', '/opt/ops/devin-dispatcher'))
LOG_DIR = STATE_DIR / 'logs'
CONFIG_PATH = Path(os.environ.get('DEVIN_DISPATCHER_CONFIG', str(STATE_DIR / 'roles.json')))
TOKEN_PATH = Path(os.environ.get('DEVIN_DISPATCHER_TOKEN_FILE', '/opt/ops/secrets/devin-dispatcher.token'))
CONTINUE_TEXT = os.environ.get('DEVIN_DISPATCHER_PROMPT', '继续')

DEFAULT_CONFIG = {
    'version': 1,
    'allow_all': False,
    'pilot_role': 'tester-3',
    'max_concurrent': 2,
    'roles': {
        'backend': {'label': '后端员', 'session_id': 'amplified-cake', 'enabled': True},
        'frontend-1': {'label': '前端技术1', 'session_id': 'skillful-reaper', 'enabled': True},
        'frontend-2': {'label': '前端技术2', 'session_id': 'brave-megaraptor', 'enabled': True},
        'frontend-3': {'label': '前端技术3', 'session_id': 'wood-office', 'enabled': True},
        'tester-1': {'label': '测试员1', 'session_id': 'troubled-bobble', 'enabled': True},
        'tester-2': {'label': '测试员2', 'session_id': 'olive-principle', 'enabled': True},
        'tester-3': {'label': '测试员3', 'session_id': 'carefree-trick', 'enabled': True},
        'ops': {'label': '运维', 'session_id': 'aloud-duck', 'enabled': True},
    },
}

ROLE_ORDER = ['backend', 'frontend-1', 'frontend-2', 'frontend-3', 'tester-1', 'tester-2', 'tester-3', 'ops']

INDEX_HTML = r'''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>大信角色调度台</title>
<style>
:root{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;color:#17202a;background:#f5f7fa}
body{margin:0}.wrap{max-width:1180px;margin:0 auto;padding:24px}h1{font-size:24px;margin:0 0 6px}.sub{color:#5d6d7e;margin-bottom:20px}
.card{background:white;border:1px solid #d5dbdb;border-radius:10px;padding:16px;margin-bottom:16px;box-shadow:0 1px 2px rgba(0,0,0,.04)}
button{border:1px solid #2471a3;background:#2e86c1;color:white;border-radius:6px;padding:8px 13px;cursor:pointer}button:hover{background:#21618c}button:disabled{background:#aab7b8;border-color:#aab7b8;cursor:not-allowed}
button.small{padding:5px 9px;font-size:12px}table{border-collapse:collapse;width:100%;font-size:14px}th,td{border-bottom:1px solid #e5e8e8;padding:9px;text-align:left;vertical-align:top}th{background:#f8f9f9;color:#566573;font-weight:600}.status{font-weight:600}.busy{color:#b9770e}.free{color:#1e8449}.missing{color:#c0392b}.queued{color:#7d3c98}.running{color:#21618c}.error{color:#c0392b}.done{color:#1e8449}.muted{color:#707b7c;font-size:12px}.mono{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:12px}#login input{padding:9px;width:min(520px,80vw);margin-right:8px}.bar{display:flex;gap:10px;align-items:center;flex-wrap:wrap}.pill{display:inline-block;border-radius:12px;padding:2px 8px;background:#eef2f3;color:#566573;font-size:12px}pre{white-space:pre-wrap;word-break:break-word;background:#17202a;color:#eaf2f8;border-radius:8px;padding:12px;max-height:320px;overflow:auto;font-size:12px}.hidden{display:none}.flash{margin:8px 0;color:#7d6608}
</style>
</head>
<body><div class="wrap">
<h1>大信角色调度台</h1>
<div class="sub">本机调度 · 跳过已占用会话 · 所有动作写日志</div>
<div id="login" class="card hidden"><h2>输入调度台令牌</h2><input id="token" type="password" autocomplete="current-password" placeholder="从 /opt/ops/secrets/devin-dispatcher.token 读取"><button onclick="login()">登录</button><div id="loginMsg" class="flash"></div></div>
<div id="app" class="hidden">
<div class="card bar"><button id="allBtn" onclick="continueAll()">全部继续</button><button onclick="pilot()">测试员3试点</button><button onclick="refresh()">刷新</button><span id="allState" class="pill"></span><span id="flash" class="flash"></span></div>
<div class="card"><table><thead><tr><th>角色</th><th>会话</th><th>占用</th><th>调度状态</th><th>最近活动</th><th>操作</th></tr></thead><tbody id="rows"></tbody></table></div>
<div class="card"><h2 id="logTitle">输出</h2><pre id="output">点击某一行的「日志」查看输出。</pre></div>
</div>
</div>
<script>
let csrf='';
function esc(s){return String(s||'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]))}
async function api(path,opts={}){opts.headers=Object.assign({'Content-Type':'application/json'},opts.headers||{});if(csrf)opts.headers['X-CSRF-Token']=csrf;let r=await fetch(path,opts);if(r.status===401){showLogin();throw new Error('unauthorized')}let data=await r.json();if(!r.ok)throw new Error(data.error||r.statusText);return data}
function showLogin(){document.getElementById('login').classList.remove('hidden');document.getElementById('app').classList.add('hidden')}
function showApp(){document.getElementById('login').classList.add('hidden');document.getElementById('app').classList.remove('hidden')}
async function login(){let token=document.getElementById('token').value;try{let d=await api('/api/login',{method:'POST',body:JSON.stringify({token})});csrf=d.csrf;showApp();refresh()}catch(e){document.getElementById('loginMsg').textContent='登录失败：'+e.message}}
async function refresh(){try{let d=await api('/api/status');csrf=d.csrf;render(d)}catch(e){document.getElementById('flash').textContent=e.message}}
function render(d){document.getElementById('allState').textContent=d.allow_all?'全部继续已启用':'全部继续待试点后启用';document.getElementById('allBtn').disabled=!d.allow_all;let rows=d.roles.map(r=>{let lock=r.lock_held?'<span class="status busy">占用中</span>':'<span class="status free">空闲</span>';if(!r.exists)lock='<span class="status missing">会话不存在</span>';let job=r.job_status||'idle';let cls=job==='running'?'running':job==='queued'?'queued':job==='failed'?'error':job==='finished'?'done':'muted';let can=r.exists&&!r.lock_held&&r.enabled&&!['running','queued'].includes(job);let sid=esc(r.session_id);let label=esc(r.label);let last=esc(r.last_activity||'-');let note=esc(r.last_result||r.note||'');return `<tr><td><b>${label}</b><div class="muted">${esc(r.key)}${r.enabled?'':' · 未启用'}</div></td><td class="mono">${sid}<div class="muted">${esc(r.title||'')}</div></td><td>${lock}</td><td><span class="${cls}">${esc(job)}</span><div class="muted">${note}</div></td><td>${last}</td><td><button class="small" ${can?'':'disabled'} onclick="cont('${esc(r.key)}')">继续</button> <button class="small" onclick="logs('${esc(r.key)}')">日志</button></td></tr>`}).join('');document.getElementById('rows').innerHTML=rows}
async function cont(role){try{let d=await api('/api/continue',{method:'POST',body:JSON.stringify({role})});document.getElementById('flash').textContent=d.message;setTimeout(refresh,500)}catch(e){document.getElementById('flash').textContent=e.message}}
async function pilot(){cont('tester-3')}
async function continueAll(){try{let d=await api('/api/continue',{method:'POST',body:JSON.stringify({all:true})});document.getElementById('flash').textContent=d.message;setTimeout(refresh,500)}catch(e){document.getElementById('flash').textContent=e.message}}
async function logs(role){try{let d=await api('/api/output?role='+encodeURIComponent(role));document.getElementById('logTitle').textContent='输出：'+role;document.getElementById('output').textContent=d.output||'（暂无输出）'}catch(e){document.getElementById('output').textContent=e.message}}
(async()=>{try{let d=await api('/api/status');csrf=d.csrf;showApp();render(d);setInterval(refresh,5000)}catch(e){showLogin()}})();
</script>
</body></html>'''


def now_text():
    return datetime.now().astimezone().strftime('%Y-%m-%d %H:%M:%S')


def utc_stamp():
    return datetime.utcnow().strftime('%Y%m%dT%H%M%S')


def load_json_file(path, default):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except Exception:
        return default


def ensure_config():
    STATE_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    LOG_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        os.chmod(STATE_DIR, 0o700)
        os.chmod(LOG_DIR, 0o700)
    except OSError:
        pass
    if not CONFIG_PATH.exists():
        CONFIG_PATH.write_text(json.dumps(DEFAULT_CONFIG, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    cfg = load_json_file(CONFIG_PATH, {})
    merged = json.loads(json.dumps(DEFAULT_CONFIG))
    if isinstance(cfg, dict):
        for key in ('allow_all', 'pilot_role', 'max_concurrent'):
            if key in cfg:
                merged[key] = cfg[key]
        if isinstance(cfg.get('roles'), dict):
            for key, value in cfg['roles'].items():
                if key in merged['roles'] and isinstance(value, dict):
                    merged['roles'][key].update(value)
    return merged


def ensure_token():
    TOKEN_PATH.parent.mkdir(parents=True, exist_ok=True)
    if TOKEN_PATH.exists():
        value = TOKEN_PATH.read_text(encoding='utf-8').strip()
        if value:
            return value
    value = secrets.token_urlsafe(36)
    fd = os.open(str(TOKEN_PATH), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        f.write(value + '\n')
    return value


def session_lock_held(session_id):
    path = LOCK_DIR / (session_id + '.lock')
    try:
        with path.open('rb') as f:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return True
        return False
    except FileNotFoundError:
        return False
    except OSError:
        return False


def read_session_rows(session_ids):
    result = {}
    if not SESSIONS_DB.exists():
        return result
    try:
        conn = sqlite3.connect('file:%s?mode=ro' % SESSIONS_DB, uri=True, timeout=2)
        try:
            marks = ','.join('?' for _ in session_ids)
            rows = conn.execute(
                'select id,title,working_directory,workspace_dirs,last_activity_at from sessions where id in (%s)' % marks,
                tuple(session_ids)).fetchall()
            for sid, title, wd, wdirs, last in rows:
                result[sid] = {
                    'title': title or '',
                    'working_directory': wd or '',
                    'workspace_dirs': wdirs or '',
                    'last_activity_at': last or 0,
                }
        finally:
            conn.close()
    except sqlite3.Error:
        pass
    return result


def tail_file(path, limit=16000):
    try:
        size = path.stat().st_size
        with path.open('rb') as f:
            if size > limit:
                f.seek(-limit, os.SEEK_END)
            data = f.read()
        return data.decode('utf-8', 'replace')
    except Exception as exc:
        return '读取日志失败：%s' % exc


class Dispatcher:
    def __init__(self, config):
        self.config = config
        self.config_mtime = self._config_mtime()
        self.cond = threading.Condition()
        self.queued = deque()
        self.active = {}
        self.history = {}
        self.stopping = False
        self.worker = threading.Thread(target=self._worker, name='devin-dispatch-worker', daemon=True)
        self.worker.start()

    def _config_mtime(self):
        try:
            return CONFIG_PATH.stat().st_mtime
        except OSError:
            return 0

    def reload_config_if_changed(self):
        mtime = self._config_mtime()
        if mtime and mtime != self.config_mtime:
            self.config = ensure_config()
            self.config_mtime = mtime

    def roles_config(self):
        return self.config.get('roles') or {}

    def max_concurrent(self):
        try:
            return max(1, min(4, int(self.config.get('max_concurrent') or 2)))
        except Exception:
            return 2

    def _job_public(self, role):
        if role in self.active:
            job = self.active[role]
            return {'status': job['status'], 'message': job.get('message', ''), 'started': job.get('started_text', '')}
        for job in self.queued:
            if job['role'] == role:
                return {'status': 'queued', 'message': '等待并发槽位', 'started': job.get('started_text', '')}
        hist = self.history.get(role)
        if hist:
            return {'status': hist['status'], 'message': hist.get('message', ''), 'started': hist.get('started_text', '')}
        return {'status': 'idle', 'message': '', 'started': ''}

    def status(self):
        self.reload_config_if_changed()
        roles_cfg = self.roles_config()
        ids = [v.get('session_id', '') for v in roles_cfg.values() if v.get('session_id')]
        rows = read_session_rows(ids)
        out = []
        with self.cond:
            for key in ROLE_ORDER:
                cfg = dict(roles_cfg.get(key) or {})
                sid = cfg.get('session_id', '')
                row = rows.get(sid)
                job = self._job_public(key)
                last = ''
                if row and row.get('last_activity_at'):
                    last = datetime.fromtimestamp(row['last_activity_at']).astimezone().strftime('%m-%d %H:%M:%S')
                out.append({
                    'key': key,
                    'label': cfg.get('label', key),
                    'session_id': sid,
                    'enabled': bool(cfg.get('enabled', True)),
                    'exists': row is not None,
                    'title': row.get('title', '') if row else '',
                    'working_directory': row.get('working_directory', '') if row else '',
                    'last_activity': last,
                    'lock_held': session_lock_held(sid) if sid else False,
                    'job_status': job['status'],
                    'last_result': (job['message'] + (' · ' + job['started'] if job.get('started') else '')).strip(' ·'),
                })
        return {
            'roles': out,
            'allow_all': bool(self.config.get('allow_all')),
            'max_concurrent': self.max_concurrent(),
            'queue_size': len(self.queued),
            'active_count': len(self.active),
        }

    def request_continue(self, role=None, all_roles=False):
        self.reload_config_if_changed()
        if all_roles and not self.config.get('allow_all'):
            return False, '全部继续还未启用：先完成测试员3试点'
        keys = list(ROLE_ORDER) if all_roles else [role]
        started, skipped, failed = [], [], []
        for key in keys:
            cfg = self.roles_config().get(key)
            if not cfg:
                failed.append('%s：未知角色' % key)
                continue
            ok, msg = self._enqueue(key, cfg)
            if ok:
                started.append(cfg.get('label', key))
            elif msg.startswith('busy'):
                skipped.append('%s：会话占用中' % cfg.get('label', key))
            else:
                failed.append('%s：%s' % (cfg.get('label', key), msg))
        parts = []
        if started:
            parts.append('已排队：' + '、'.join(started))
        if skipped:
            parts.append('跳过：' + '、'.join(skipped))
        if failed:
            parts.append('失败：' + '、'.join(failed))
        return bool(started), '；'.join(parts) or '没有可执行的会话'

    def _enqueue(self, key, cfg):
        if not cfg.get('enabled', True):
            return False, '未启用'
        sid = cfg.get('session_id') or ''
        if not sid:
            return False, '缺少会话 ID'
        with self.cond:
            if key in self.active or any(j['role'] == key for j in self.queued):
                return False, '已在队列或运行中'
        if session_lock_held(sid):
            return False, 'busy'
        job = {
            'role': key,
            'label': cfg.get('label', key),
            'session_id': sid,
            'status': 'queued',
            'message': '等待并发槽位',
            'started_text': now_text(),
            'queued_at': time.time(),
        }
        with self.cond:
            self.queued.append(job)
            self.cond.notify_all()
        return True, 'queued'

    def _worker(self):
        while not self.stopping:
            job = None
            with self.cond:
                while not self.stopping and (not self.queued or len(self.active) >= self.max_concurrent()):
                    self.cond.wait(timeout=1)
                if self.stopping:
                    return
                if self.queued and len(self.active) < self.max_concurrent():
                    job = self.queued.popleft()
                    self.active[job['role']] = job
            if job:
                self._run_job(job)

    def _run_job(self, job):
        role = job['role']
        sid = job['session_id']
        if session_lock_held(sid):
            job.update(status='skipped', message='会话被占用，未发送继续')
            self._finish(job)
            return
        stamp = utc_stamp()
        log_path = LOG_DIR / ('%s-%s.log' % (role, stamp))
        cmd = [
            str(DEVIN_BIN),
            '--process-model', 'in-process',
            '--respect-workspace-trust', 'false',
            '--permission-mode', os.environ.get('DEVIN_DISPATCHER_PERMISSION_MODE', 'smart'),
            '--print', '--resume', sid, '--', CONTINUE_TEXT,
        ]
        job.update(status='running', message='已发送继续', log=str(log_path), started_text=now_text())
        try:
            fd = os.open(str(log_path), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            logf = os.fdopen(fd, 'ab')
            logf.write(('[%s] role=%s session=%s cmd=%s\n' % (now_text(), role, sid, ' '.join(cmd[:-1] + ['<prompt>']))).encode())
            logf.flush()
            proc = subprocess.Popen(cmd, cwd=str(ROOT), stdin=subprocess.DEVNULL, stdout=logf,
                                    stderr=subprocess.STDOUT, start_new_session=True)
        except Exception as exc:
            try:
                logf.close()
            except Exception:
                pass
            job.update(status='failed', message='启动失败：%s' % exc)
            self._finish(job)
            return
        threading.Thread(target=self._watch, args=(job, proc, logf), daemon=True).start()

    def _watch(self, job, proc, logf):
        rc = proc.wait()
        try:
            logf.write(('\n[%s] process exited rc=%s\n' % (now_text(), rc)).encode())
        except Exception:
            pass
        try:
            logf.close()
        except Exception:
            pass
        if rc == 0:
            job.update(status='finished', message='本轮返回，锁已释放后可再次调度')
        else:
            job.update(status='failed', message='退出码 %s' % rc)
        self._finish(job)

    def _finish(self, job):
        with self.cond:
            self.active.pop(job['role'], None)
            self.history[job['role']] = dict(job)
            self.cond.notify_all()

    def output(self, role):
        job = self.active.get(role) or self.history.get(role)
        if not job or not job.get('log'):
            matches = sorted(LOG_DIR.glob(role + '-*.log'), key=lambda p: p.stat().st_mtime if p.exists() else 0, reverse=True)
            if not matches:
                return ''
            return tail_file(matches[0])
        return tail_file(Path(job['log']))


class AuthStore:
    def __init__(self, token):
        self.token = token
        self.lock = threading.Lock()
        self.sessions = {}

    def login(self, candidate):
        if not hmac.compare_digest(candidate or '', self.token):
            return None
        sid = secrets.token_urlsafe(32)
        csrf = secrets.token_urlsafe(32)
        with self.lock:
            self.sessions[sid] = {'csrf': csrf, 'created': time.time()}
        return sid, csrf

    def validate(self, sid):
        if not sid:
            return None
        with self.lock:
            row = self.sessions.get(sid)
            if not row:
                return None
            if time.time() - row['created'] > 12 * 3600:
                self.sessions.pop(sid, None)
                return None
            return row

    def logout(self, sid):
        with self.lock:
            self.sessions.pop(sid, None)


DISPATCHER = None
AUTH = None


class Handler(BaseHTTPRequestHandler):
    server_version = 'DaxinDevinDispatcher/0.1'

    def log_message(self, fmt, *args):
        line = '%s - %s\n' % (now_text(), fmt % args)
        try:
            with (STATE_DIR / 'access.log').open('a', encoding='utf-8') as f:
                f.write(line)
        except Exception:
            pass

    def _basic_auth_session(self):
        header = self.headers.get('Authorization') or ''
        if not header.lower().startswith('basic '):
            return None, None
        try:
            decoded = base64.b64decode(header.split(None, 1)[1]).decode('utf-8')
            _user, password = decoded.split(':', 1)
        except Exception:
            return None, None
        if not hmac.compare_digest(password, AUTH.token):
            return None, None
        csrf = hashlib.sha256(('daxin-dispatcher-basic-csrf:' + AUTH.token).encode('utf-8')).hexdigest()
        return 'basic', {'csrf': csrf, 'created': time.time()}

    def _cookie_session(self):
        raw = self.headers.get('Cookie') or ''
        jar = cookies.SimpleCookie()
        try:
            jar.load(raw)
        except cookies.CookieError:
            jar = cookies.SimpleCookie()
        morsel = jar.get('daxin_dispatch_session')
        if morsel:
            sid = morsel.value
            row = AUTH.validate(sid)
            if row:
                return sid, row
        return self._basic_auth_session()

    def _send(self, status, body, content_type='application/json; charset=utf-8', extra=None):
        if isinstance(body, str):
            data = body.encode('utf-8')
        else:
            data = json.dumps(body, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        if extra:
            for key, value in extra.items():
                self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)

    def _read_json(self):
        try:
            length = int(self.headers.get('Content-Length') or 0)
        except ValueError:
            length = 0
        if length <= 0 or length > 10000:
            return {}
        try:
            return json.loads(self.rfile.read(length).decode('utf-8'))
        except Exception:
            return {}

    def _require_auth(self, mutate=False):
        sid, row = self._cookie_session()
        if not row:
            self._send(401, {'error': 'not logged in'})
            return None
        if mutate:
            supplied = self.headers.get('X-CSRF-Token') or ''
            if not hmac.compare_digest(supplied, row.get('csrf') or ''):
                self._send(403, {'error': 'bad csrf token'})
                return None
        return row

    def do_GET(self):
        path = urlparse(self.path).path
        if path == '/':
            self._send(200, INDEX_HTML, 'text/html; charset=utf-8')
            return
        if path == '/api/status':
            row = self._require_auth()
            if not row:
                return
            data = DISPATCHER.status()
            data['csrf'] = row['csrf']
            self._send(200, data)
            return
        if path == '/api/output':
            row = self._require_auth()
            if not row:
                return
            args = parse_qs(urlparse(self.path).query)
            role = (args.get('role') or [''])[0]
            if role not in ROLE_ORDER:
                self._send(400, {'error': 'unknown role'})
                return
            self._send(200, {'output': DISPATCHER.output(role)})
            return
        self._send(404, {'error': 'not found'})

    def do_POST(self):
        path = urlparse(self.path).path
        if path == '/api/login':
            body = self._read_json()
            result = AUTH.login(str(body.get('token') or ''))
            if not result:
                self._send(401, {'error': 'invalid token'})
                return
            sid, csrf = result
            secure = '; Secure' if self.headers.get('X-Dispatcher-Public') == '1' else ''
            cookie = 'daxin_dispatch_session=%s; Path=/; HttpOnly; SameSite=Strict; Max-Age=43200%s' % (sid, secure)
            self._send(200, {'ok': True, 'csrf': csrf}, extra={'Set-Cookie': cookie})
            return
        if path == '/api/logout':
            sid, row = self._cookie_session()
            if sid:
                AUTH.logout(sid)
            self._send(200, {'ok': True}, extra={'Set-Cookie': 'daxin_dispatch_session=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict'})
            return
        if path == '/api/continue':
            row = self._require_auth(mutate=True)
            if not row:
                return
            body = self._read_json()
            all_roles = bool(body.get('all'))
            role = str(body.get('role') or '')
            if not all_roles and role not in ROLE_ORDER:
                self._send(400, {'error': 'unknown role'})
                return
            ok, message = DISPATCHER.request_continue(role=role, all_roles=all_roles)
            self._send(200 if ok else 409, {'ok': ok, 'message': message})
            return
        self._send(404, {'error': 'not found'})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host', default=os.environ.get('DEVIN_DISPATCHER_HOST', '127.0.0.1'))
    parser.add_argument('--port', type=int, default=int(os.environ.get('DEVIN_DISPATCHER_PORT', '18765')))
    parser.add_argument('--print-config', action='store_true')
    args = parser.parse_args()
    config = ensure_config()
    if args.print_config:
        print(json.dumps(config, ensure_ascii=False, indent=2))
        return 0
    if not DEVIN_BIN.exists():
        raise SystemExit('Devin binary not found: %s' % DEVIN_BIN)
    token = ensure_token()
    global DISPATCHER, AUTH
    DISPATCHER = Dispatcher(config)
    AUTH = AuthStore(token)
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print('Devin dispatcher listening on http://%s:%d' % (args.host, args.port))
    print('Token file: %s' % TOKEN_PATH)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
