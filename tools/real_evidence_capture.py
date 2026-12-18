#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""大信真实站取证器：登录后按真实前端路由逐模块导航，保存全部网络响应。

原则：
- 凭据只从 /opt/ops/secrets/daxin.env 读取，不打印、不写入产物。
- 不点保存/删除/下注/提交类按钮；只执行登录、导航、hash 路由和退出。
- 登录只提交一次；失败即停，不重复点击、不自动接受协议。
- 任何退出路径都尝试登出，登出结果按 HTTP 状态如实记录。
- 落盘前脱敏：测速令牌、会话前缀、敏感查询参数和完整 URL 不进入产物。
- 截图不是文本脱敏的例外：落盘前先在页面内就地遮罩命中的文本/属性，复核仍命中则跳过截图；
  finalize() 只保留带 clean 扫描凭据的截图。
- 每个响应 body 按 sha256 去重保存；index.jsonl 记录 path/status/hash 与白名单查询参数。
- 产物是后续页面映射/样式修复的事实源，不用猜测。
"""
import argparse, hashlib, json, os, re, time, urllib.parse
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path('/opt/workspaces/other-project')
SECRET_FILE = Path('/opt/ops/secrets/daxin.env')
UA_PC = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/150.0.0.0 Safari/537.36'
UA_MOBILE = 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1'
ENTRY = 'https://hhg5589.net'
REDACTED = '<redacted>'
LOOPBACK_HOSTS = frozenset({'127.0.0.1', 'localhost', '::1'})
# 只有这些查询参数允许保留取值；其余一律写 <redacted>。
QUERY_VALUE_ALLOWLIST = frozenset({
    'markettypeids', 'markettypeid', 'startdate', 'enddate', 'start', 'end', 'pageindex',
    'pagesize', 'page', 'gametype', 'gameid', 'reporttype', 'reportid', 'period', 'id', 'ids',
    'handicapid', 'statenum', 'statmoney', 'sort', 'order', 'type', 'status', 'date', 'days',
    'limit', 'offset', 'keyword', 'account', 'memberid', 'agentid', 'currency', 'language',
    'lang', 'game', 'market', 'playtype', 'method', 'starttime', 'endtime', '_', 'r',
    'recordcount', 'tab', 'name', 'value',
})
SENSITIVE_QUERY_KEYS = frozenset({
    'token', 'safecode', 'password', 'pwd', 'info', 'sessionid', 'sid', 'auth',
    'authorization', 'secret', 'sign', 'signature', 'key', 'apikey', 'nonce', 'cookie',
    'session',
})
SENSITIVE_KEY_RE = re.compile(
    r'^(?:token|safecode|password|pwd|info|sessionid|sid|auth|authorization|secret|sign|'
    r'signature|key|apikey|nonce|cookie|session)$', re.I)
SID_RE = re.compile(r'/\(S\([^)]*\)\)')
SID_MASK = '/(S(redacted))'
SID_LEAK_RE = re.compile(r'/\(S\((?!(?:redacted)\))[^)]*\)')
CRED_LEAK_RE = re.compile(
    r'(?i)\b(?:token|safecode|sessionid|password|pwd|info|sign|nonce)=(?!<redacted>)'
    r'([^&\s"\'<>]+)')
JSON_CRED_LEAK_RE = re.compile(
    r'(?i)["\'](?:token|safecode|sessionid|password|pwd|info|sign|nonce)["\']\s*:\s*["\']'
    r'(?!<redacted>)([^"\']+)["\']')
# 这些端点的正文可能携带测速令牌或会话号；正文一律不落盘，只留状态与契约。
SENSITIVE_PATH_RE = re.compile(
    r'(?i)(?:^/$|/testspeed$|/member/login$|/member/dologin$|/h5/member/login$|'
    r'/h5/member/dologin$|/member/getagreement$|/member/acceptagreement$|'
    r'/member/logout$|/app/index$)')


def load_secrets(path=None):
    out = {}
    for line in Path(path or SECRET_FILE).read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        k, v = line.split('=', 1)
        v = v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in ('"', "'"):
            v = v[1:-1]
        out[k.strip()] = v
    return out


def safe_name(s, maxlen=120):
    s = re.sub(r'[^A-Za-z0-9_.-]+', '_', s)
    return s[:maxlen] or 'root'


def entry_scheme(entry):
    parts = urllib.parse.urlsplit(entry or '')
    if parts.scheme not in ('http', 'https') or not parts.hostname:
        raise ValueError('invalid entry url')
    if parts.username or parts.password:
        raise ValueError('entry url must not embed credentials')
    if parts.scheme == 'http' and parts.hostname not in LOOPBACK_HOSTS:
        raise ValueError('http entry is loopback-only')
    return parts.scheme


# 截图安全判定：整页像素无法事后用正则复核，所以只在每个框架的可见文本、属性与实时表单值
# 都可扫描且已遮罩、页面也没有画布等不可扫描画面元素、也没有 shadow root 时才落盘；
# 其余一律跳过。
SCAN_NODE_LIMIT = 20000
SCAN_ATTRS = ('value', 'placeholder', 'title', 'alt', 'href')
OPAQUE_TAGS = ('canvas', 'video', 'object', 'embed')
SCAN_JS = """(limit) => {
  const body = document.body || document.documentElement;
  const texts = [];
  if (body) {
    const walker = document.createTreeWalker(body, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
      const v = (walker.currentNode.nodeValue || '').trim();
      if (v) { if (texts.length >= limit) return {truncated: true}; texts.push(v); }
    }
  }
  const attrs = [];
  document.querySelectorAll('[value],[placeholder],[title],[alt],[href]').forEach(el => {
    for (const a of %s) {
      const v = el.getAttribute(a);
      if (v) attrs.push(v);
    }
  });
  // 实时表单值不是属性，getAttribute 读不到；不单独取就会把录入内容连画面一起落盘。
  const values = [];
  document.querySelectorAll('input,textarea,select').forEach(el => {
    const v = String(el.value == null ? '' : el.value).trim();
    if (v) values.push(v);
  });
  // CSS 生成内容不在文本节点里，也无法就地遮罩；命中敏感值只能整张跳过。
  // html/body 自身的 ::before/::after 一样会渲染进画面，必须连根元素一起扫。
  const els = [];
  if (document.documentElement) els.push(document.documentElement);
  if (document.body) els.push(document.body);
  document.querySelectorAll('body *').forEach(el => els.push(el));
  if (els.length > limit) return {truncated: true};
  const pseudo = [];
  els.forEach(el => {
    for (const which of ['::before', '::after']) {
      let c = '';
      try { c = getComputedStyle(el, which).content || ''; } catch (e) { c = ''; }
      if (!c || c === 'none' || c === 'normal') continue;
      pseudo.push(c.replace(/^["']|["']$/g, ''));
    }
  });
  const opaque = [];
  document.querySelectorAll('%s').forEach(el => opaque.push(el.tagName.toLowerCase()));
  return {truncated: false, texts, attrs, values, pseudo,
          opaque: Array.from(new Set(opaque)),
          innerText: body ? (body.innerText || '') : ''};
}""" % (json.dumps(list(SCAN_ATTRS)), ','.join(OPAQUE_TAGS))
MASK_JS = """(targets) => {
  const body = document.body || document.documentElement;
  const stars = (v) => '*'.repeat(Math.min(Math.max(v.length, 3), 120));
  const attrs = %s;
  let masked = 0;
  if (body && targets.texts.length) {
    const want = new Set(targets.texts);
    const walker = document.createTreeWalker(body, NodeFilter.SHOW_TEXT);
    let i = 0;
    while (walker.nextNode()) {
      const node = walker.currentNode;
      const v = (node.nodeValue || '').trim();
      if (!v) continue;
      if (want.has(i)) { node.nodeValue = stars(v); masked += 1; }
      i += 1;
    }
  }
  if (targets.attrs.length) {
    const want = new Set(targets.attrs);
    let i = 0;
    document.querySelectorAll('[value],[placeholder],[title],[alt],[href]').forEach(el => {
      for (const a of attrs) {
        const v = el.getAttribute(a);
        if (!v) continue;
        if (want.has(i)) { el.setAttribute(a, stars(v)); masked += 1; }
        i += 1;
      }
    });
  }
  if (targets.values.length) {
    const want = new Set(targets.values);
    document.querySelectorAll('input,textarea,select').forEach(el => {
      const v = String(el.value == null ? '' : el.value).trim();
      if (v && want.has(v)) { el.value = stars(v); masked += 1; }
    });
  }
  return masked;
}""" % json.dumps(list(SCAN_ATTRS))


class Redactor:
    """Keep only whitelisted evidence fields; never persist credentials or full URLs."""

    def __init__(self):
        self._secrets = set()

    def register_secret(self, value, min_len=6):
        text = str(value or '').strip()
        if len(text) >= min_len:
            self._secrets.add(text)

    def text(self, value):
        if not isinstance(value, str) or not value:
            return value
        out = value
        for secret in sorted(self._secrets, key=len, reverse=True):
            out = out.replace(secret, REDACTED)
        out = SID_RE.sub(SID_MASK, out)
        out = re.sub(
            r'(?i)\b(token|safecode|sessionid|password|pwd|info|sign|nonce)=([^&\s"\'<>]+)',
            lambda m: m.group(1) + '=' + REDACTED, out)
        out = re.sub(
            r'(?i)(["\'](?:token|safecode|sessionid|password|pwd|info|sign|nonce)["\']\s*:\s*["\'])'
            r'([^"\']+)(["\'])',
            lambda m: m.group(1) + REDACTED + m.group(3), out)
        return out

    def query(self, query):
        kept = []
        for key, value in urllib.parse.parse_qsl(query or '', keep_blank_values=True):
            low = key.lower()
            if low in SENSITIVE_QUERY_KEYS or low.endswith(
                    ('token', 'password', 'secret', 'nonce', 'sessionid')):
                kept.append((key, REDACTED))
            elif low in QUERY_VALUE_ALLOWLIST:
                kept.append((key, self.text(value)))
            else:
                kept.append((key, REDACTED))
        return urllib.parse.urlencode(
            kept, quote_via=urllib.parse.quote, safe='<>')

    def url(self, value):
        if not isinstance(value, str) or not value:
            return value
        parts = urllib.parse.urlsplit(value)
        path = SID_RE.sub(SID_MASK, parts.path or '/')
        return urllib.parse.urlunsplit(
            ('', '', path, self.query(parts.query), self.text(parts.fragment)))

    def obj(self, value):
        if isinstance(value, dict):
            return {
                k: (REDACTED if SENSITIVE_KEY_RE.match(str(k)) else self.obj(v))
                for k, v in value.items()
            }
        if isinstance(value, (list, tuple)):
            return [self.obj(v) for v in value]
        if isinstance(value, str):
            if re.match(r'^https?://', value) and not re.search(r'\s', value):
                return self.url(value)
            return self.text(value)
        return value

    def find(self, value):
        if not isinstance(value, str) or not value:
            return []
        hits = []
        if any(secret in value for secret in self._secrets):
            hits.append('secret')
        if CRED_LEAK_RE.search(value):
            hits.append('query-credential')
        if JSON_CRED_LEAK_RE.search(value):
            hits.append('json-credential')
        if SID_LEAK_RE.search(value):
            hits.append('session-id')
        return sorted(set(hits))


class EvidenceStore:
    def __init__(self, outdir, redactor=None):
        self.outdir = Path(outdir)
        self.outdir.mkdir(parents=True, exist_ok=True)
        (self.outdir/'bodies').mkdir(exist_ok=True)
        (self.outdir/'pages').mkdir(exist_ok=True)
        (self.outdir/'maps').mkdir(exist_ok=True)
        (self.outdir/'shots').mkdir(exist_ok=True)
        self.index_fp = open(self.outdir/'index.jsonl', 'a', encoding='utf-8')
        self.count = 0
        self.redactor = redactor or Redactor()
        self.session = {'state': 'new', 'shell_entered': False, 'logged_out': False,
                        'submitted': False, 'prefix': ''}
        # G4：同名截图/页面不能互相覆盖（第一轮 pc-nav-_.png 被 14 个空导航名复写）。
        # 同一 outdir 内按子目录记录已用文件名，冲突时追加 -2/-3 序号，保证逐份证据可回溯。
        self._used_names = {}

    def unique_path(self, subdir, name, ext):
        used = self._used_names.setdefault(subdir, set())
        base = safe_name(name)
        candidate = base
        idx = 1
        while candidate in used or (self.outdir/subdir/(candidate+ext)).exists():
            idx += 1
            candidate = '%s-%d' % (base, idx)
        used.add(candidate)
        return self.outdir/subdir/(candidate+ext), candidate

    def emit(self, **kw):
        safe = self.redactor.obj(kw)
        safe['ts'] = round(time.time(), 3)
        self.index_fp.write(json.dumps(safe, ensure_ascii=False)+'\n')
        self.index_fp.flush()

    @staticmethod
    def _textual(ctype):
        ctype = (ctype or '').lower()
        return any(t in ctype for t in ('text', 'json', 'xml', 'html', 'css',
                                        'javascript', 'x-www-form-urlencoded'))

    @staticmethod
    def _sanitizable(ctype):
        ctype = (ctype or '').lower()
        return any(t in ctype for t in ('text', 'json', 'xml', 'html',
                                        'x-www-form-urlencoded'))

    def save_response(self, response, phase):
        try:
            req = response.request
            url = response.url
            parts = urllib.parse.urlsplit(url)
            ctype = response.headers.get('content-type', '')
            rec = {'kind': 'response', 'phase': phase, 'url': self.redactor.url(url),
                   'path': SID_RE.sub(SID_MASK, parts.path or '/'),
                   'query_keys': sorted({k for k, _ in urllib.parse.parse_qsl(
                       parts.query, keep_blank_values=True)}),
                   'status': response.status, 'method': req.method,
                   'resource_type': req.resource_type, 'content_type': ctype}
            try:
                body = response.body()
                written = body
                if SENSITIVE_PATH_RE.search(parts.path or ''):
                    written = None
                    rec['body_withheld'] = True
                elif self._textual(ctype):
                    raw_text = body.decode('utf-8', 'replace')
                    if self._sanitizable(ctype):
                        safe_text = self.redactor.text(raw_text)
                        if self.redactor.find(safe_text):
                            written = None
                            rec['body_withheld'] = True
                        elif safe_text != raw_text:
                            written = safe_text.encode('utf-8')
                            rec['body_sanitized'] = True
                    elif self.redactor.find(raw_text):
                        written = None
                        rec['body_withheld'] = True
                if written is not None:
                    h = hashlib.sha256(written).hexdigest()
                    rec.update({'bytes': len(written), 'sha256': h, 'body_file': 'bodies/'+h})
                    fp = self.outdir/'bodies'/h
                    if not fp.exists():
                        fp.write_bytes(written)
            except Exception as e:
                rec['body_error'] = self.redactor.text(repr(e)[:160])
            self.emit(**rec)
            self.count += 1
        except Exception:
            pass

    def save_page(self, name, html):
        safe = self.redactor.text(html or '')
        if self.redactor.find(safe):
            self.emit(kind='page_withheld', name=name)
            return
        fp, final_name = self.unique_path('pages', name, '.html')
        fp.write_text(safe, encoding='utf-8', errors='replace')
        self.emit(kind='page', name=name, file=str(fp.relative_to(self.outdir)), bytes=fp.stat().st_size,
                  sanitized=(safe != (html or '')), deduped=(final_name != safe_name(name)))

    def save_json(self, name, obj):
        fp = self.outdir/'maps'/(safe_name(name)+'.json')
        safe = self.redactor.obj(obj)
        fp.write_text(json.dumps(safe, ensure_ascii=False, indent=2), encoding='utf-8')
        self.emit(kind='map', name=name, file=str(fp.relative_to(self.outdir)))

    def _scan_surface(self, page):
        """逐框架扫描整页画面来源；返回 (frames, error)。

        截图写入的是整页像素，包含子框架正文与实时表单值，所以每个框架都要单独扫描。
        任一框架无法评估或节点超限即整体视为不可确认安全。`residue` 表示只在拼接后的
        innerText 命中、无法按节点遮罩的残留；`pseudo_leak` 表示 CSS 生成内容命中，
        无法就地遮罩；`opaque` 列出画布等像素不可扫描的画面元素。
        """
        try:
            page_frames = list(page.frames)
        except Exception as e:
            return None, repr(e)[:120]
        frames = []
        for index, frame in enumerate(page_frames):
            try:
                scan = frame.evaluate(SCAN_JS, SCAN_NODE_LIMIT) or {}
            except Exception as e:
                return None, 'frame%d:%s' % (index, repr(e)[:100])
            if scan.get('truncated'):
                return None, 'node_limit'
            texts = [str(v) for v in (scan.get('texts') or [])]
            attrs = [str(v) for v in (scan.get('attrs') or [])]
            values = [str(v) for v in (scan.get('values') or [])]
            targets = {'texts': [i for i, v in enumerate(texts) if self.redactor.find(v)],
                       'attrs': [i for i, v in enumerate(attrs) if self.redactor.find(v)],
                       'values': [v for v in values if self.redactor.find(v)]}
            inner = str(scan.get('innerText') or '')
            targets['residue'] = bool(self.redactor.find(inner)
                                      and not (targets['texts'] or targets['attrs']
                                               or targets['values']))
            frames.append({
                'index': index, 'frame': frame, 'targets': targets,
                'pseudo_leak': any(self.redactor.find(str(v))
                                   for v in (scan.get('pseudo') or [])),
                'opaque': [str(t) for t in (scan.get('opaque') or [])],
            })
        return frames, None

    def _mask_frames(self, frames):
        masked = 0
        for entry in frames:
            if not any(entry['targets'].get(k) for k in ('texts', 'attrs', 'values')):
                continue
            masked += int(entry['frame'].evaluate(MASK_JS, entry['targets']) or 0)
        return masked

    @staticmethod
    def _count_shadow_roots(root):
        count = 0
        stack = [root]
        while stack:
            node = stack.pop()
            if not isinstance(node, dict):
                continue
            # 表单控件等的 user-agent shadow 是浏览器自带内部实现，不是页面自建内容，
            # 其可见文本（如输入值）已按实时值遮罩；只拒页面自己的 open/closed shadow。
            roots = [r for r in (node.get('shadowRoots') or [])
                     if r.get('shadowRootType') != 'user-agent']
            count += len(roots)
            stack.extend(node.get('children') or [])
            stack.extend(roots)
            document = node.get('contentDocument')
            if isinstance(document, dict):
                stack.append(document)
        return count

    def _shadow_roots(self, page):
        """统计整页 shadow root 数量（含 closed），无法判定时返回 (None, error)。

        shadow 内容不进文档文本节点，扫描和遮罩都到不了；closed shadow root 在页面
        JS 里完全不可见，只能靠 Chromium CDP 的 DOM.getDocument 穿透查询。查不到
        就不能假定没有，按不可扫描处理。

        跨站子框架是独立渲染进程，顶层 page 会话的 pierce 遍历进不去它的文档，
        必须逐 frame 各建 CDP 会话补查；同进程子框架没有独立会话，其内容已由父文档
        的 contentDocument 遍历覆盖。任一框架查询失败都按不可扫描处理。
        """
        count = 0
        for index, frame in enumerate(page.frames):
            if frame.is_detached():
                continue
            try:
                session = page.context.new_cdp_session(frame)
            except Exception as e:
                if frame.is_detached():
                    continue
                if 'separate CDP session' in str(e):
                    # 同进程子框架，随父文档的 pierce 遍历一起查过。
                    continue
                return None, 'frame%d:%s' % (index, repr(e)[:100])
            try:
                root = session.send('DOM.getDocument', {'depth': -1, 'pierce': True})['root']
            except Exception as e:
                return None, 'frame%d:%s' % (index, repr(e)[:100])
            finally:
                try:
                    session.detach()
                except Exception:
                    pass
            count += self._count_shadow_roots(root)
        return count, None

    @staticmethod
    def _surface_leaks(frames):
        return any(entry['targets']['texts'] or entry['targets']['attrs']
                   or entry['targets']['values'] or entry['targets']['residue']
                   for entry in frames)

    def shot(self, page, name):
        # 截图不能绕过文本脱敏：先逐框架遮罩命中节点，复核仍命中、命中不可遮罩内容
        # （跨节点拼接、CSS 生成内容）或存在画布等像素不可扫描元素时一律跳过，
        # 宁缺证据也不落未确认安全的画面；零文本泄漏计数不能当作图像已安全。
        frames, error = self._scan_surface(page)
        if frames is None:
            self.emit(kind='screenshot_skipped', name=name, reason='scan_unavailable',
                      error=error)
            return
        # shadow root 里的正文既不进文档文本节点也无法就地遮罩，与画布同理整张跳过。
        shadow_roots, shadow_error = self._shadow_roots(page)
        if shadow_roots is None:
            self.emit(kind='screenshot_skipped', name=name, reason='scan_unavailable',
                      error='shadow:' + shadow_error)
            return
        if shadow_roots:
            self.emit(kind='screenshot_skipped', name=name, reason='unscannable_surface',
                      opaque=['shadow-root'], shadow_roots=shadow_roots)
            return
        masked = 0
        if any(entry['targets']['texts'] or entry['targets']['attrs']
               or entry['targets']['values'] for entry in frames):
            try:
                masked = self._mask_frames(frames)
            except Exception as e:
                self.emit(kind='screenshot_skipped', name=name, reason='mask_failed',
                          error=repr(e)[:120])
                return
            frames, error = self._scan_surface(page)
            if frames is None:
                self.emit(kind='screenshot_skipped', name=name, reason='scan_unavailable',
                          masked=masked, error=error)
                return
        if self._surface_leaks(frames):
            self.emit(kind='screenshot_skipped', name=name, reason='sensitive_visible',
                      masked=masked, error=error)
            return
        if any(entry['pseudo_leak'] for entry in frames):
            self.emit(kind='screenshot_skipped', name=name, reason='sensitive_visible',
                      masked=masked, source='generated_content')
            return
        opaque = sorted({tag for entry in frames for tag in entry['opaque']})
        if opaque:
            self.emit(kind='screenshot_skipped', name=name, reason='unscannable_surface',
                      masked=masked, opaque=opaque)
            return
        try:
            fp, final_name = self.unique_path('shots', name, '.png')
            page.screenshot(path=str(fp), full_page=True)
            self.emit(kind='screenshot', name=name, file=str(fp.relative_to(self.outdir)),
                      scan='clean', surface='verified', frames=len(frames), masked=masked,
                      deduped=(final_name != safe_name(name)))
        except Exception as e:
            self.emit(kind='screenshot_error', name=name, error=repr(e)[:160])

    def finalize(self):
        """Re-apply redaction to everything already written and drop leaking bodies."""
        stats = {'leaks': 0, 'bodies_withheld': 0, 'pages_withheld': 0,
                 'screenshots_withheld': 0}
        withheld = set()
        for fp in sorted((self.outdir/'bodies').glob('*')):
            try:
                text = fp.read_bytes().decode('utf-8')
            except (UnicodeDecodeError, OSError):
                continue
            if self.redactor.find(text):
                withheld.add(fp.name)
        for name in withheld:
            try:
                (self.outdir/'bodies'/name).unlink()
            except OSError:
                pass
        stats['bodies_withheld'] = len(withheld)
        index = self.outdir/'index.jsonl'
        rows = []
        attested = set()
        if index.exists():
            for line in index.read_text(encoding='utf-8', errors='replace').splitlines():
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                safe = self.redactor.obj(row)
                body_file = str(safe.get('body_file') or '')
                if body_file.startswith('bodies/') and body_file.split('/', 1)[1] in withheld:
                    safe.pop('body_file', None)
                    safe.pop('sha256', None)
                    safe.pop('bytes', None)
                    safe['body_withheld'] = True
                if self.redactor.find(json.dumps(safe, ensure_ascii=False)):
                    stats['leaks'] += 1
                    continue
                # 只有通过整面（全部框架文本/属性/实时值 + 无不可扫描画面元素）判定的
                # 截图才保留；旧的 clean 记录没有 surface 凭据也一并回收。
                if (safe.get('kind') == 'screenshot' and safe.get('scan') == 'clean'
                        and safe.get('surface') == 'verified'):
                    attested.add(str(safe.get('file') or ''))
                rows.append(json.dumps(safe, ensure_ascii=False))
            index.write_text(('\n'.join(rows)+'\n') if rows else '', encoding='utf-8')
        for fp in sorted((self.outdir/'maps').glob('*.json')):
            try:
                obj = json.loads(fp.read_text(encoding='utf-8'))
            except (ValueError, OSError):
                continue
            safe = self.redactor.obj(obj)
            if self.redactor.find(json.dumps(safe, ensure_ascii=False)):
                fp.unlink()
                stats['leaks'] += 1
                continue
            fp.write_text(json.dumps(safe, ensure_ascii=False, indent=2), encoding='utf-8')
        for fp in sorted((self.outdir/'pages').glob('*.html')):
            try:
                text = fp.read_text(encoding='utf-8', errors='replace')
            except OSError:
                continue
            safe = self.redactor.text(text)
            if self.redactor.find(safe):
                fp.unlink()
                stats['pages_withheld'] += 1
                continue
            fp.write_text(safe, encoding='utf-8')
        for fp in sorted((self.outdir/'shots').glob('*.png')):
            rel = str(fp.relative_to(self.outdir))
            if rel in attested:
                continue
            try:
                fp.unlink()
            except OSError:
                continue
            stats['screenshots_withheld'] += 1
        return stats


class EntryIpLocked(Exception):
    pass


class EntrySubmitFailed(Exception):
    state = 'entry_submit_failed'


class LoginAborted(Exception):
    def __init__(self, state):
        super().__init__(state)
        self.state = state


def detect_entry_block(html):
    """识别入口页风控阻断；返回 None 表示未阻断。"""
    text = html or ''
    if '您的IP已被锁定' in text:
        m = re.search(r'您的IP已被锁定\([^\s<)]*\)', text)
        if not m:
            m = re.search(r'您的IP已被锁定[^<\s]*', text)
        return {'type': 'ip_locked', 'text': m.group(0) if m else '您的IP已被锁定'}
    return None


def wait_game_frame(page, gid, timeout_ms=20000):
    import time
    deadline=time.time()+timeout_ms/1000.0
    while time.time()<deadline:
        fr=find_game_frame(page,gid)
        if fr:
            return fr
        page.wait_for_timeout(400)
    return None

def flatten_gmap():
    return '''() => {
      const out = {};
      if (typeof G === 'undefined' || !G.map) return out;
      const walk = (obj, prefix) => {
        for (const k in obj) {
          const v = obj[k];
          if (Array.isArray(v)) out[prefix + k] = {html: v[0] || null, json: v[1] || null, param: v[3] || null};
          else if (v && typeof v === 'object') walk(v, prefix + k + '.');
        }
      };
      walk(G.map, '');
      return out;
    }'''


def teardown_session(browser, *contexts):
    for ctx in contexts:
        try:
            if ctx is not None:
                ctx.close()
        except Exception:
            pass
    try:
        if browser is not None:
            browser.close()
    except Exception:
        pass


def landing_state(page, timeout_ms=12000):
    deadline = time.time() + timeout_ms/1000.0
    while time.time() < deadline:
        url = page.url or ''
        if '/GetAgreement' in url:
            return 'agreement'
        if '/App/Index' in url:
            return 'shell'
        page.wait_for_timeout(400)
    return 'unknown'


def register_session(page, store):
    try:
        sid = page.evaluate('() => (typeof SID !== "undefined" && SID) ? String(SID) : ""')
    except Exception:
        sid = ''
    parts = urllib.parse.urlsplit(page.url or '')
    match = SID_RE.search(parts.path or '')
    prefix = match.group(0) if match else ''
    if not prefix and sid:
        prefix = sid if sid.startswith('/') else '/' + sid
    if sid:
        store.redactor.register_secret(sid)
    inner = re.fullmatch(r'/\(S\(([^)]*)\)\)', prefix)
    if inner:
        store.redactor.register_secret(inner.group(1))
    store.session['prefix'] = prefix
    if parts.scheme and parts.netloc:
        store.session['base'] = '%s://%s' % (parts.scheme, parts.netloc)
    return prefix


def abort_login(store, page, state, browser, *contexts):
    store.session['state'] = state
    register_session(page, store)
    logout(page, store)
    teardown_session(browser, *contexts)
    raise LoginAborted(state)


DEFAULT_MEMBER_ACCOUNT = 'huiyuan1111'


def login_flow(p, store, end, platform, account_override=None, password_override=None,
               entry=None, secret_file=None):
    sec = load_secrets(secret_file)
    safe = sec['DAXIN_ENTRY_CODE']
    store.redactor.register_secret(safe)
    if end == 'member':
        account = account_override or DEFAULT_MEMBER_ACCOUNT
        pw = password_override or sec['DAXIN_MEMBER_PASSWORD']
        url_group = '0'
    elif end == 'agent':
        account = account_override or 'zzkk688888'
        pw = password_override or sec['DAXIN_AGENT_PASSWORD']
        url_group = '1'
    else:
        raise ValueError(end)
    store.redactor.register_secret(account)
    store.redactor.register_secret(pw)

    entry = entry or ENTRY
    scheme = entry_scheme(entry)
    host_index = int(os.environ.get('DAXIN_LINE_INDEX', '1'))
    browser = p.chromium.launch(headless=True, args=['--no-sandbox','--disable-blink-features=AutomationControlled'])
    # 入口/测速使用手机 UA，与真实抓取路径一致。
    ctx0 = browser.new_context(user_agent=UA_MOBILE, ignore_https_errors=True)
    pg = ctx0.new_page()
    pg.on('response', lambda r: store.save_response(r, 'entry'))
    store.emit(kind='step', step='open_entry', end=end, platform=platform)
    try:
        pg.goto(entry, wait_until='domcontentloaded', timeout=35000)
        pg.wait_for_timeout(1800)
        entry_html = pg.content()
        store.save_page('entry-rendered', entry_html)
        block = detect_entry_block(entry_html)
        if block:
            store.emit(kind='risk_block', block_type=block['type'], text=block['text'], url=pg.url)
            store.shot(pg, 'entry-ip-locked')
            teardown_session(browser, ctx0)
            raise EntryIpLocked(block['text'])
        pg.locator('input[name="SafeCode"]').fill(safe)
        pg.evaluate('() => { const f=document.querySelector("form"); if (f) f.target="_self"; }')
        pg.wait_for_timeout(1600)
        navigated = False
        try:
            with pg.expect_navigation(wait_until='domcontentloaded', timeout=35000):
                pg.locator('input[type="submit"]').click()
            navigated = True
        except Exception as e:
            store.emit(kind='entry_submit_unconfirmed', error=repr(e)[:160])
        if not navigated:
            store.emit(kind='entry_abort', reason='submit_not_confirmed')
            teardown_session(browser, ctx0)
            raise EntrySubmitFailed('entry submit not confirmed; single submit, no retry')
        pg.wait_for_timeout(2200)
        data = pg.evaluate('() => ({token: window.token, urls: window.urls})')
        token = str(data.get('token') or '')
        urls = data.get('urls') or {}
        hosts = urls.get(url_group) or urls.get('0') or []
        store.redactor.register_secret(token)
        store.redactor.register_secret(urllib.parse.quote(token, safe=''))
        store.save_page('testspeed-rendered', pg.content())
        store.save_json('testspeed-data', {
            'token_present': bool(token),
            'token_sha256_12': hashlib.sha256(token.encode()).hexdigest()[:12] if token else None,
            'token_length': len(token),
            'host_group': url_group,
            'host_count': len(hosts),
            'selected_host_index': host_index,
        })
        if not token or not hosts:
            store.emit(kind='entry_abort', reason='testspeed_token_or_host_missing',
                       token_present=bool(token), host_count=len(hosts))
            teardown_session(browser, ctx0)
            raise EntrySubmitFailed('testspeed token or host list missing; no retry')
        host = hosts[host_index] if len(hosts) > host_index else hosts[-1]
        if platform == 'h5':
            login_path = '/H5/Member/Login'
            device = '1'
            ua = UA_MOBILE
            viewport = {'width':430,'height':900}
        else:
            login_path = '/Member/Login'
            device = '0'
            ua = UA_PC
            viewport = {'width':1500,'height':950}
        login_url = '%s://%s%s?Token=%s&device=%s' % (
            scheme, host, login_path, urllib.parse.quote(token, safe=''), device)
        store.emit(kind='step', step='login_url_ready', platform=platform,
                   host_count=len(hosts), selected_host_index=host_index)
        pg.close()
        ctx0.close()
        time.sleep(2.5)

        ctx = browser.new_context(user_agent=ua, viewport=viewport, ignore_https_errors=True)
        page = ctx.new_page()
        store.session.update({'ctx': ctx, 'base': '%s://%s' % (scheme, host),
                              'prefix': '', 'submitted': False,
                              'shell_entered': False, 'logged_out': False})
        page.on('response', lambda r: store.save_response(r, platform+'-main'))
        submit_hits = {'n': 0}

        def dologin_guard(route):
            # 单次提交在传输层兜底：第二个 DoLogin 请求直接中止，不依赖点击代码。
            if submit_hits['n'] >= 1:
                store.emit(kind='duplicate_submit_blocked', phase='login')
                try:
                    route.abort()
                except Exception:
                    pass
                return
            submit_hits['n'] += 1
            store.session['submitted'] = True
            if platform != 'h5':
                try:
                    route.continue_()
                except Exception:
                    pass
                return
            # DoLogin 成功后前端立刻跳转，普通 response 事件经常取不到 body。
            # 用 route.fetch+原样 fulfill 只做被动镜像，不改写请求/响应。
            try:
                resp = route.fetch()
                try:
                    body_bytes = resp.body()
                    text = body_bytes.decode('utf-8', errors='replace')
                except Exception as e:
                    body_bytes = b''
                    text = ''
                    store.emit(kind='login_route_body_error', error=repr(e)[:160])
                try:
                    body_json = json.loads(text) if text else None
                except Exception:
                    body_json = None
                store.save_json(platform + '-dologin-route-response', {
                    'status': resp.status, 'response_json': body_json,
                })
                route.fulfill(response=resp, body=body_bytes)
            except Exception as e:
                store.emit(kind='login_route_capture_error', error=repr(e)[:200])
                try:
                    route.continue_()
                except Exception:
                    pass
        page.route('**/*DoLogin*', dologin_guard)
        page.goto(login_url, wait_until='domcontentloaded', timeout=35000)
        page.wait_for_timeout(2200)
        store.save_page(platform+'-login-rendered', page.content())
        page.locator('input[name="account"]').fill(account)
        page.locator('input[name="password"]').fill(pw)
        page.wait_for_timeout(1600)
        do_login_suffix = '/H5/Member/DoLogin' if platform == 'h5' else '/Member/DoLogin'
        login_resp = None
        try:
            with page.expect_response(lambda r: do_login_suffix in r.url, timeout=20000) as login_ri:
                page.locator('#btn_submit').click()
            login_resp = login_ri.value
        except Exception as e:
            store.emit(kind='login_submit_unconfirmed', error=repr(e)[:200])
        if login_resp is not None:
            # 只保留白名单契约字段，不保存登录响应正文。
            payload = {'status': login_resp.status}
            try:
                text = login_resp.body().decode('utf-8', errors='replace')
                try:
                    js = json.loads(text) if text else None
                except Exception:
                    js = None
                if isinstance(js, dict):
                    payload.update({
                        'response_keys': sorted(str(k) for k in js.keys()),
                        'response_status': js.get('Status') if type(js.get('Status')) is int else None,
                        'response_data_type': type(js.get('Data')).__name__,
                    })
            except Exception as e:
                payload['body_error'] = repr(e)[:120]
            store.save_json(platform + '-dologin-response', payload)
        # 单次提交：无论响应是否捕获到，都不再点击第二次。
        state = landing_state(page, timeout_ms=12000)
        store.emit(kind='step', step='after_login', state=state, url=page.url)
        if state == 'agreement':
            store.session['shell_entered'] = True
            store.save_page(platform+'-agreement', page.content())
            store.emit(kind='agreement_required', auto_accept=False)
            abort_login(store, page, 'agreement_required', browser, ctx)
        if state != 'shell':
            store.session['shell_entered'] = bool(store.session['submitted'])
            abort_login(store, page, 'login_failed', browser, ctx)
        register_session(page, store)
        store.session['shell_entered'] = True
        store.session['state'] = 'shell'
        store.emit(kind='step', step='main_ready', url=page.url)
        # 登录成功后前端可能继续跳转/初始化 iframe；此时 content() 会偶发
        # "page is navigating"。主流程不应因取证快照失败而误判登录失败。
        try:
            store.save_page(platform+'-main-initial', page.content())
        except Exception as e:
            store.emit(kind='main_initial_capture_error', error=repr(e)[:180])
        return browser, ctx, page
    except (EntryIpLocked, EntrySubmitFailed, LoginAborted):
        raise
    except Exception as e:
        store.emit(kind='login_flow_error', error=repr(e)[:240])
        teardown_session(browser, ctx0)
        raise


def frame_dump(page, store, label):
    frames=[]
    for idx,fr in enumerate(page.frames):
        item={'idx':idx,'name':fr.name,'url':fr.url}
        try:
            item['gmap']=fr.evaluate(flatten_gmap())
        except Exception as e:
            item['gmap_error']=repr(e)[:120]
        try:
            item['title']=fr.title()
        except Exception: pass
        frames.append(item)
        try:
            store.save_page('%s-frame%d-%s'%(label,idx,fr.name or 'main'), fr.content())
        except Exception: pass
    store.save_json(label+'-frames', frames)
    return frames


def find_game_frame(page, gid):
    """按 frame 内真实 Global.GameId 找游戏 iframe；不用 URL/name 猜。"""
    for f in page.frames:
        try:
            v=f.evaluate('() => (window.Global && Global.GameId) || 0')
            if str(v)==str(gid):
                return f
        except Exception:
            pass
    return None


def navigate_hash_in_frame(fr, store, page, gid, key):
    try:
        fr.evaluate('h => { if (window.G && G.util && G.util.setHash) G.util.setHash(h); else location.hash=h }', '#!'+key)
    except Exception as e:
        store.emit(kind='nav_error', game=gid, hash=key, error=repr(e)[:160])
        return
    # 原站模块加载有模板+XHR，低速等待。
    time.sleep(1.2)
    try:
        store.save_page('game%s-hash-%s'%(gid,key), fr.content())
    except Exception:
        pass
    store.emit(kind='nav', game=gid, hash=key, frame_url=fr.url)


def capture_member_pc(page, store, skip_shell_nav=False, start_game=None):
    page.wait_for_timeout(4000)
    frame_dump(page, store, 'pc-open')
    store.shot(page, 'pc-open')

    # shell 顶部导航逐项点击（只导航，不点保存/退出）。
    if skip_shell_nav:
        navs=[]
        store.emit(kind='step', step='skip_shell_nav')
    else:
        try:
            navs=page.eval_on_selector_all('#nav a', "as => as.map(a=>({text:(a.innerText||'').trim(),href:a.getAttribute('href')||'',name:a.getAttribute('name')||'',cls:a.className||''}))")
        except Exception:
            navs=[]
        store.save_json('pc-shell-nav', navs)
        for i,n in enumerate(navs):
            label=n.get('text') or n.get('name') or ('nav%d'%i)
            if '退出' in label or '客服' in label or (n.get('href') or '').startswith('http'):
                continue
            try:
                page.eval_on_selector_all('#nav a', '(as,idx)=>{const e=as[idx];if(window.jQuery)window.jQuery(e).click();else e.click()}', i)
            except Exception as e:
                store.emit(kind='shell_nav_error', label=label, error=repr(e)[:160])
                continue
            page.wait_for_timeout(2600)
            store.emit(kind='shell_nav', label=label, href=n.get('href'), name=n.get('name'), url=page.url)
            store.save_page('pc-nav-'+label, page.content())
            frame_dump(page, store, 'pc-nav-'+label)
            store.shot(page, 'pc-nav-'+label)

    # 回首页，避免 hash 串扰。
    try:
        page.eval_on_selector('#nav a[name=index]', 'e=>window.jQuery?window.jQuery(e).click():e.click()')
        page.wait_for_timeout(1800)
    except Exception:
        pass

    # 游戏清单从 shell DOM 实取；更多游戏里可能有 2301。
    try:
        games=page.eval_on_selector_all('#lottery_list .item[domain]', "as => as.map(a=>({id:(a.id||a.getAttribute('gameid')||''),text:(a.innerText||'').trim(),domain:a.getAttribute('domain')||''}))")
    except Exception:
        games=[]
    try:
        more=page.eval_on_selector_all('#lottery_list .more .item[domain]', "as => as.map(a=>({id:(a.id||a.getAttribute('gameid')||''),text:(a.innerText||'').trim(),domain:a.getAttribute('domain')||''}))")
        games += [x for x in more if x not in games]
    except Exception:
        pass
    games=sorted({g['id']:g for g in games if g.get('id')}.values(), key=lambda x:int(x['id']))
    if start_game:
        games=[g for g in games if int(g['id'])>=int(start_game)]
    store.save_json('pc-games-continuation' if skip_shell_nav else 'pc-games', games)

    for g in games:
        gid=g['id']
        _write_line('开始游戏', gid)
        try:
            page.eval_on_selector('#lottery_list .item[domain][id="%s"],#lottery_list .item[domain][gameid="%s"]'%(gid,gid), 'e=>window.jQuery?window.jQuery(e).click():e.click()')
        except Exception as e:
            store.emit(kind='game_click_error', game=gid, error=repr(e)[:160])
            continue
        page.wait_for_timeout(3000)
        fr=find_game_frame(page,gid)
        store.emit(kind='game_open', game=gid, frame_url=fr.url if fr else None)
        if not fr:
            _write_line('游戏未找到 iframe', gid)
            continue
        frame_dump(page, store, 'pc-game%s-open'%gid)
        store.shot(page, 'pc-game%s-open'%gid)
        try:
            gm=fr.evaluate(flatten_gmap())
        except Exception:
            gm={}
        store.save_json('pc-game%s-gmap'%gid, gm)
        for pos,key in enumerate(sorted(gm.keys()),1):
            _write_line('游戏', gid, '模块', pos, '/', len(gm), key)
            fr=find_game_frame(page,gid)
            if not fr:
                # 有些代理模块会让 iframe 替换/脱离；重新点击游戏菜单重建，而不是沿用旧引用。
                try:
                    page.eval_on_selector('#lottery_list .item[domain][id="%s"],#lottery_list .item[domain][gameid="%s"]'%(gid,gid), 'e=>window.jQuery?window.jQuery(e).click():e.click()')
                    page.wait_for_timeout(2500)
                except Exception:
                    pass
                fr=find_game_frame(page,gid)
            if not fr:
                store.emit(kind='nav_error', game=gid, hash=key, error='game frame lost')
                continue
            navigate_hash_in_frame(fr, store, page, gid, key)
        _write_line('完成游戏', gid)

def capture_member_h5(page, store):
    # H5 深扫：外层 Vue 负责游戏切换；内层游戏也是 Vue，逐 route 导航。
    page.wait_for_timeout(5000)
    frame_dump(page, store, 'h5-open')
    store.shot(page, 'h5-open')
    try:
        games=page.evaluate('() => (window.Vue && Vue.instance && Vue.instance.games) || []')
    except Exception as e:
        games=[]
        store.emit(kind='h5_error', where='read_outer_games', error=repr(e)[:160])
    store.save_json('h5-outer-games', games)
    _write_line('H5 游戏数', len(games))

    wanted=['/bet','/info','/waybet','/quickselect','/weekstat','/doubledragons','/unsettle','/settle','/result','/rule']

    for g in games:
        gid=str(g.get('GameId'))
        _write_line('H5 开始游戏', gid, g.get('GameName'))
        try:
            page.evaluate('g => window.Vue.instance.change_game(g)', g)
        except Exception as e:
            store.emit(kind='h5_error', where='change_game', game=gid, error=repr(e)[:160])
            continue
        page.wait_for_timeout(4500)
        fr=next((f for f in page.frames if f.name=='ifr_main'), None)
        store.emit(kind='h5_game_open', game=gid, frame_url=fr.url if fr else None)
        if not fr:
            _write_line('H5 游戏 iframe 未找到', gid)
            continue
        frame_dump(page, store, 'h5-game%s-open'%gid)
        store.shot(page, 'h5-game%s-open'%gid)
        try:
            routes=fr.evaluate("() => (window.Vue && Vue.instance && Vue.instance.$router) ? Vue.instance.$router.options.routes.map(r => ({path:r.path,name:r.name})) : []")
        except Exception as e:
            routes=[]
            store.emit(kind='h5_error', where='read_routes', game=gid, error=repr(e)[:160])
        store.save_json('h5-game%s-routes'%gid, routes)
        _write_line('H5', gid, '路由数', len(routes))

        try:
            fr.evaluate("() => window.Vue.instance.$router.push({path:'/bet'}).catch(()=>{})")
            fr.wait_for_timeout(1200)
            playtypes=fr.eval_on_selector_all('.playtype .item', "els => els.map((e,idx)=>({idx,text:(e.innerText||'').trim(),cls:e.className||''}))")
        except Exception:
            playtypes=[]
        store.save_json('h5-game%s-playtypes'%gid, playtypes)
        for pt in playtypes:
            label=pt.get('text') or str(pt.get('idx'))
            _write_line('H5', gid, '玩法', label)
            try:
                fr.eval_on_selector_all('.playtype .item', '(els,idx)=>{const e=els[idx];if(e)e.click()}', pt['idx'])
                fr.wait_for_timeout(1300)
                store.save_page('h5-game%s-playtype-%s'%(gid,safe_name(label)), fr.content())
                store.emit(kind='h5_playtype', game=gid, playtype=label, frame_url=fr.url)
            except Exception as e:
                store.emit(kind='h5_error', where='playtype', game=gid, playtype=label, error=repr(e)[:160])

        for path in wanted:
            _write_line('H5', gid, '路由', path)
            try:
                fr.evaluate('p => window.Vue.instance.$router.push({path:p}).catch(()=>{})', path)
                fr.wait_for_timeout(1600)
                store.save_page('h5-game%s-route-%s'%(gid,safe_name(path.strip('/'))), fr.content())
                store.emit(kind='h5_route', game=gid, path=path, frame_url=fr.url)
            except Exception as e:
                store.emit(kind='h5_error', where='route', game=gid, path=path, error=repr(e)[:160])
        _write_line('H5 完成游戏', gid)


def capture_agent_pc(page, store, skip_shell_nav=False, start_game=None, only_game=None, structure_only=False, human_scan=False, start_module=None, only_modules=None):
    # 代理 PC：顶部菜单真实点击；游戏切换真实执行；模块按 G.map 直接读取模板/API，避免 iframe 被整页替换。
    page.wait_for_timeout(4000)
    frame_dump(page, store, 'agent-open')
    store.shot(page, 'agent-open')
    try:
        navs=page.eval_on_selector_all('#nav a', "as => as.map(a=>({text:(a.innerText||'').trim(),href:a.getAttribute('href')||'',name:a.getAttribute('name')||'',cls:a.className||''}))")
    except Exception:
        navs=[]
    store.save_json('agent-shell-nav', navs)
    for i,n in enumerate([] if skip_shell_nav else navs):
        label=n.get('text') or n.get('name') or ('nav%d'%i)
        if '退出' in label or '客服' in label or (n.get('href') or '').startswith('http'):
            continue
        _write_line('代理顶部菜单', label)
        try:
            page.eval_on_selector_all('#nav a', '(as,idx)=>{const e=as[idx];if(window.jQuery)window.jQuery(e).click();else e.click()}', i)
            page.wait_for_timeout(2400)
            store.emit(kind='shell_nav', label=label, href=n.get('href'), name=n.get('name'), url=page.url)
            store.save_page('agent-nav-'+label, page.content())
            frame_dump(page, store, 'agent-nav-'+label)
        except Exception as e:
            store.emit(kind='shell_nav_error', label=label, error=repr(e)[:160])

    try:
        games=page.eval_on_selector_all('#lottery_list .item[domain]', "as => as.map(a=>({id:(a.id||a.getAttribute('gameid')||''),text:(a.innerText||'').trim(),domain:a.getAttribute('domain')||''}))")
    except Exception:
        games=[]
    try:
        more=page.eval_on_selector_all('#lottery_list .more .item[domain]', "as => as.map(a=>({id:(a.id||a.getAttribute('gameid')||''),text:(a.innerText||'').trim(),domain:a.getAttribute('domain')||''}))")
        games += [x for x in more if x not in games]
    except Exception:
        pass
    games=sorted({g['id']:g for g in games if g.get('id')}.values(), key=lambda x:int(x['id']))
    if only_game:
        games=[g for g in games if str(g['id'])==str(only_game)]
    elif start_game:
        games=[g for g in games if int(g['id'])>=int(start_game)]
    store.save_json('agent-games', games)
    _write_line('代理游戏数', len(games))

    fetcher = r"""async (items) => {
      const out=[];
      function clean(p){return (p||'').replace(/^\/\(S\([^)]*\)\)/,'')}
      function sid(){let s=(window.SID||'').toString(); if(s && !s.startsWith('/')) s='/'+s; return s;}
      function urlfor(p,param){
        p=clean(p); if(!p) return null;
        let u=p;
        if(!p.startsWith('/Htmls')) u=sid()+p;
        const q=new URLSearchParams();
        if(param && typeof param==='object') for(const k in param) q.set(k,String(param[k]));
        const qs=q.toString(); if(qs) u += (u.includes('?')?'&':'?')+qs;
        return u;
      }
      for(const it of items){
        const row={key:it.key,template_status:null,api_status:null};
        for(const kind of ['html','json']){
          const p=it[kind]; if(!p) continue;
          const u=urlfor(p,it.param); if(!u) continue;
          try{
            const r=await fetch(u,{credentials:'same-origin',headers:{'X-Requested-With':'XMLHttpRequest'}});
            if(kind==='html') row.template_status=r.status; else row.api_status=r.status;
            await r.arrayBuffer();
          }catch(e){ if(kind==='html') row.template_status='ERR'; else row.api_status='ERR'; }
          await new Promise(r=>setTimeout(r,700));
        }
        out.push(row);
      }
      return out;
    }"""

    for g in games:
        gid=g['id']
        _write_line('代理开始游戏', gid)
        try:
            page.eval_on_selector('#lottery_list .item[domain][id="%s"],#lottery_list .item[domain][gameid="%s"]'%(gid,gid), 'e=>window.jQuery?window.jQuery(e).click():e.click()')
        except Exception as e:
            store.emit(kind='game_click_error', game=gid, error=repr(e)[:160])
            continue
        fr=wait_game_frame(page,gid,timeout_ms=22000)
        store.emit(kind='game_open', game=gid, frame_url=fr.url if fr else None)
        if not fr:
            _write_line('代理游戏 frame 未找到', gid)
            continue
        frame_dump(page, store, 'agent-game%s-open'%gid)
        store.shot(page, 'agent-game%s-open'%gid)
        try:
            gm=fr.evaluate(flatten_gmap())
        except Exception as e:
            gm={}
            store.emit(kind='game_error', game=gid, where='read_gmap', error=repr(e)[:160])
        store.save_json('agent-game%s-gmap'%gid, gm)
        items=[]
        for key in sorted(gm.keys()):
            v=gm[key] or {}
            items.append({'key':key,'html':v.get('html'),'json':v.get('json'),'param':v.get('param')})
        _write_line('代理游戏', gid, '模块数', len(items))
        if structure_only: items=[]
        if only_modules:
            wanted=set(str(only_modules).split(','))
            items=[x for x in items if x.get('key') in wanted]
        results=[]
        if human_scan:
            import random
            if start_module:
                keys=[x["key"] for x in items]
                items=items[keys.index(start_module):] if start_module in keys else items
            for it in items:
                key=it['key']
                if key=='setting.blank':
                    _write_line('代理游戏', gid, '跳过容器页', key)
                    continue
                _write_line('代理游戏', gid, '逐页打开', key)
                try:
                    fr=wait_game_frame(page,gid,timeout_ms=8000) or fr
                    fr.evaluate('k => window.G && G.util && G.util.setHash("#!"+k)', key)
                    page.wait_for_timeout(random.randint(3500,5500))
                    content=None
                    last_err=None
                    for attempt in range(4):
                        try:
                            fr=wait_game_frame(page,gid,timeout_ms=6000) or fr
                            content=fr.content()
                            break
                        except Exception as ce:
                            last_err=ce
                            page.wait_for_timeout(1800)
                    if content is not None:
                        store.save_page('agent-game%s-human-%s'%(gid,safe_name(key)), content)
                        store.emit(kind='agent_human_module', game=gid, module=key, frame_url=fr.url)
                    else:
                        raise last_err or RuntimeError('content unavailable')
                except Exception as e:
                    store.emit(kind='game_error', game=gid, where='human_scan', module=key, error=repr(e)[:160])
                    page.wait_for_timeout(2500)
                    continue
            store.save_json('agent-game%s-module-fetch'%gid, results)
            _write_line('代理完成游戏', gid)
            continue
        for pos in range(0,len(items),6):
            batch=items[pos:pos+6]
            _write_line('代理游戏', gid, '读取模块', pos+1, '-', pos+len(batch))
            try:
                fr=wait_game_frame(page,gid,timeout_ms=6000) or fr
                part=fr.evaluate(fetcher, batch)
                results.extend(part)
                store.emit(kind='agent_module_batch', game=gid, start=pos+1, count=len(batch), result=part)
            except Exception as e:
                store.emit(kind='game_error', game=gid, where='fetch_batch', start=pos+1, error=repr(e)[:160])
            page.wait_for_timeout(800)
        store.save_json('agent-game%s-module-fetch'%gid, results)
        _write_line('代理完成游戏', gid)


def logout(page, store, timeout_ms=12000):
    # 实测游戏子域没有 /Member/Logout（返回 404），游戏会话只能自然过期。
    # 这里只登出 shell，避免额外 404 请求增加风控噪声。
    session = getattr(store, 'session', None)
    if session is None:
        session = {}
        store.session = session
    if session.get('logged_out'):
        return 'already'
    base = session.get('base')
    prefix = session.get('prefix') or ''
    ctx = session.get('ctx') or (page.context if page is not None else None)
    if page is not None:
        try:
            parts = urllib.parse.urlsplit(page.url or '')
        except ValueError:
            parts = None
        if parts and parts.scheme and parts.netloc:
            base = base or '%s://%s' % (parts.scheme, parts.netloc)
        match = SID_RE.search((parts.path if parts else '') or '')
        if match and not prefix:
            prefix = match.group(0)
    session['logged_out'] = True
    if not base or ctx is None:
        store.emit(kind='step', step='logout', result='not_possible')
        return 'not_possible'
    status = None
    try:
        resp = ctx.request.post(base + prefix + '/Member/Logout',
                                timeout=timeout_ms, max_redirects=0)
        status = resp.status
        result = 'http_ok' if resp.ok else 'http_failed'
    except Exception as e:
        result = 'request_failed'
        store.emit(kind='logout_error', error=repr(e)[:120])
    store.emit(kind='step', step='logout', result=result, status=status)
    return result

def daxin_heartbeat():
    """Compatibility hook for visual-pair lock tests. No writer or thread."""


class _OutputFailure(RuntimeError):
    """A failed stdout operation must never become a business abort record."""


def _write_line(*parts):
    line = ' '.join(map(str, parts)) + '\n'
    try:
        if sys.stdout.write(line) == len(line):
            sys.stdout.flush()
            return
    except KeyboardInterrupt:
        raise
    except BaseException:
        # Even SystemExit(0) from a writer is a failed output operation.
        pass
    # Outside the handler: never chain an exception containing output data.
    raise _OutputFailure('capture stdout failed') from None


class _CaptureScope:
    """Keep an escaping capture error primary even when teardown also fails."""

    def __init__(self, manager, stage):
        self.manager = manager
        self.stage = stage

    def __enter__(self):
        return self.manager.__enter__()

    def __exit__(self, kind, primary, tb):
        if primary is None:
            return self.manager.__exit__(kind, primary, tb)
        try:
            self.manager.__exit__(kind, primary, tb)
        except BaseException as secondary:
            category = ('stdout' if isinstance(secondary, _OutputFailure) else
                        'io' if isinstance(secondary, OSError) else
                        'interrupt' if isinstance(secondary, KeyboardInterrupt) else 'other')
            try:
                os.write(2, f'capture secondary {self.stage} {category}\n'.encode('ascii'))
            except BaseException:
                pass  # A broken diagnostic sink cannot decide the exit status.
        else:
            return False
        if isinstance(primary, SystemExit) and primary.code in (None, 0):
            raise RuntimeError('capture teardown failed') from None
        return False  # Let the with statement re-raise the original traceback.


def _logout_if_needed(page, store):
    if store.session.get('shell_entered') and page is not None \
            and not store.session.get('logged_out'):
        logout(page, store)


class _Cleanup:
    """One action per scope so the next exit sees the first failure."""

    def __init__(self, *, best_effort=False):
        self.action = None
        self.best_effort = best_effort

    def __enter__(self):
        return self

    def __exit__(self, kind, primary, tb):
        if self.action is None:
            return
        try:
            self.action()
        except _OutputFailure:
            raise
        except Exception:
            # Preserve ordinary close tolerance only on a clean exit.
            if primary is not None or not self.best_effort:
                raise


def validate_overrides(entry, secret_file, account):
    """Offline fixtures may point the harness at loopback; real targets cannot be overridden.

    `entry` must be the raw --entry value (None when the flag is absent), so that an
    entry-only override is judged on its own and never inherits the production default.
    """
    if not any((entry, secret_file, account)):
        return
    host = urllib.parse.urlsplit(entry or '').hostname if entry else None
    if host not in LOOPBACK_HOSTS:
        raise ValueError('--secret-file/--account/--entry are loopback-only')


def main(argv=None, *, root=None):
    if __package__:
        from .real_site_lock import RealSiteLockBusy, legacy_scopes
    else:
        from real_site_lock import RealSiteLockBusy, legacy_scopes

    ap=argparse.ArgumentParser()
    ap.add_argument('--end',choices=['member','agent'],required=True)
    ap.add_argument('--platform',choices=['pc','h5'],default='pc')
    ap.add_argument('--out',required=True)
    ap.add_argument('--append',action='store_true')
    ap.add_argument('--skip-shell-nav',action='store_true')
    ap.add_argument('--start-game')
    ap.add_argument('--only-game')
    ap.add_argument('--structure-only',action='store_true')
    ap.add_argument('--human-scan',action='store_true')
    ap.add_argument('--start-module')
    ap.add_argument('--only-modules')
    ap.add_argument('--entry',help='loopback-only override for offline guard verification')
    ap.add_argument('--secret-file',help='loopback-only override for offline guard verification')
    ap.add_argument('--account',help='loopback-only account override for offline guard verification')
    args=ap.parse_args(argv)
    entry=args.entry or ENTRY
    try:
        entry_scheme(entry)
        # 用原始 --entry 判定：只给入口覆盖也必须回环，且在读取凭据/启动浏览器前拒绝。
        validate_overrides(args.entry, args.secret_file, args.account)
    except ValueError as e:
        ap.error(str(e))
    scope = dict(account=args.account or DEFAULT_MEMBER_ACCOUNT) if args.end == 'member' else dict(end='agent')
    modules = args.only_modules.split(',') if args.only_modules else []
    if args.start_module:
        modules.append(args.start_module)
    scopes = [dict(scope, sensitive_module=m) for m in modules] or [scope]
    capture_pending = False
    try:
        with _CaptureScope(legacy_scopes('real-evidence', scopes, root), 'lock'):
            capture_pending = True
            result = _run_capture(args, entry)
            # Only normal return confirms the final JSON line was flushed.
            capture_pending = False
            return result
    except SystemExit as exc:
        if capture_pending and exc.code in (None, 0):
            raise RuntimeError('capture exited before summary') from None
        raise
    except RealSiteLockBusy:
        return 3


def _run_capture(args, entry):
    outdir=Path(args.out)
    if outdir.exists() and not args.append:
        import shutil; shutil.rmtree(outdir)
    store=EvidenceStore(outdir)
    with _CaptureScope(sync_playwright(), 'runner') as p, \
            _CaptureScope(_Cleanup(best_effort=True), 'browser') as close_browser, \
            _CaptureScope(_Cleanup(best_effort=True), 'context') as close_context, \
            _CaptureScope(_Cleanup(), 'session') as end_session:
        try:
            browser,ctx,page=login_flow(
                p,store,args.end,args.platform,account_override=args.account,
                entry=entry,
                secret_file=Path(args.secret_file) if args.secret_file else None)
            close_browser.action = lambda: browser.close() if browser else None
            close_context.action = lambda: ctx.close() if ctx else None
            end_session.action = lambda: _logout_if_needed(page, store)
            store.emit(kind='login_state', logged_in=True, url=page.url)
            if args.platform=='pc':
                (capture_agent_pc(page,store,skip_shell_nav=args.skip_shell_nav,start_game=args.start_game,only_game=args.only_game,structure_only=args.structure_only,human_scan=args.human_scan,start_module=args.start_module,only_modules=args.only_modules) if args.end=='agent' else capture_member_pc(page,store,skip_shell_nav=args.skip_shell_nav,start_game=args.start_game))
            else:
                capture_member_h5(page,store)
        except _OutputFailure:
            raise
        except EntryIpLocked as e:
            store.emit(kind='fatal_abort', reason='ip_locked', error=str(e))
            _write_line('入口 IP 已锁定，已终止，不重试')
        except (EntrySubmitFailed, LoginAborted) as e:
            state=getattr(e,'state','login_aborted')
            store.emit(kind='fatal_abort', reason=state, error=str(e))
            _write_line('登录中止：%s，已登出，不重试' % state)
        except Exception as e:
            store.emit(kind='fatal_abort', reason='exception', error=repr(e)[:240])
    store.emit(kind='done',responses=store.count)
    store.index_fp.close()
    stats=store.finalize()
    _write_line(json.dumps({'out':str(outdir),'responses':store.count,
                      'redaction':stats,'state':store.session.get('state')},
                     ensure_ascii=False))

if __name__=='__main__':
    raise SystemExit(main())
