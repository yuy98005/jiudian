#!/usr/bin/env python3
"""大信后台前端 mock 服务器（纯 stdlib，无依赖）
- 静态资源按原始路径服务：/Scripts /Styles /Images /Htmls，游戏端 /g/...，入口端 /e/...
- 页面路由：入口安全码 -> 测速 -> 登录 -> 后台 shell -> 游戏 iframe
- API mock：优先 mock/data/<路径>.json，没有则返回通用空成功结构
"""
import html
import json
import os
import posixpath
import re
import time
import sys as _sys
_sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), 'shared'))
try:
    import entry_security
    import sim
except Exception:
    sim = None
import urllib.parse
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'webroot')
MOCK = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'mock')
PORT = int(os.environ.get('PORT', '18082'))

# 页面路由（精确路径 -> 页面文件）
PAGE_ROUTES = {
    '/': '_pages/entry.html',
    '/App/TestSpeed': '_pages/testspeed.html',
    '/Member/Login': '_pages/login.html',
    '/App/Index': '_pages/index.html',
    '/g/App/Index': '_pages/game_index.html',
    '/g/App/Status': '_pages/game_status.html',
    '/App/Rule': '_pages/rule.html',
}

# API 前缀（这些路径一律走 mock JSON，而不是静态文件）
API_PREFIXES = (
    '/Member/', '/Notice/', '/Operator/', '/Report/', '/Games/', '/FollowBet/',
    '/SubCompany/', '/SystemLog/', '/ProfitReport/', '/TradingBackendReport/',
    '/Monitor/', '/Stat/', '/Setting', '/OddsLog/', '/DrawResult/', '/Result/',
    '/Account/', '/Info/', '/SecurityInfo/', '/OddsChange/', '/Period/', '/App/Get', '/App/GetPackageBets', '/App/GetStatus', '/App/Rule',
)
# 但页面路径除外
PAGE_PATHS = set(PAGE_ROUTES) | {'/App/TestSpeed', '/Member/Login', '/App/Index', '/g/App/Index', '/g/App/Status'}

# 管理端登录操作员身份：桥接会话 id -> 登录账号。真实站由服务端会话渲染外壳与个人资讯，
# 本地静态外壳/静态 mock 都没有会话身份，登录后按此表回填，未登录仍保留抓取快照。
ADMIN_OPERATOR_SESSIONS = {}
PERSONAL_SETTING_PATHS = ('/Member/GetPersonalSettingInfo',)
SHELL_PAGES = ('_pages/index.html', '_pages/game_index.html')


def admin_operator_account(cookie_header):
    if not sim or not entry_security:
        return ''
    try:
        sid = entry_security.bridge_session_id(cookie_header, 'admin')
        if not sid or not sim.session_active(sid, 0):
            return ''
    except Exception:
        return ''
    return ADMIN_OPERATOR_SESSIONS.get(sid, '')


# Global.Privileges 快照键按会话有效权限回填；权限目录 id → #nav 菜单选择器
# （目录 CategoryName 即菜单名：47 调赔记录=快照中改名的操盘记录，53/54/55/60 为个人中心子项）。
_FLAG_TO_CATALOG = {
    'AccountView': 44, 'AccountUpdate': 44, 'AccountLog': 44,
    'MonitoringView': 45, 'MonitoringUpdate': 45, 'MonitoringQuickOdds': 45, 'MonitoringSell': 45,
    'ProfitView': 46,
    'ReportAward': 48, 'ReportAwardDetail': 48,
    'DrawNumView': 49, 'DrawNumUpdate': 49,
    'SystemSettingView': 50, 'SystemSettingUpdate': 50,
    'OperatorView': 51, 'OperatorUpdate': 51, 'OperatorLog': 51,
    'OperatorGroupView': 52, 'OperatorGroupUpdate': 52,
    'FollowBetView': 56, 'FollowBetUpdate': 56,
}
_CATALOG_MENU = [
    (44, 'span[name="账户管理"]'), (45, 'span[name="即时注单"]'),
    (46, 'span[name="盈亏统计"]'), (47, 'span[name="操盘记录"]'),
    (48, 'span[name="报表"]'), (49, 'span[name="开奖结果"]'),
    (50, 'span[name="系统设置"]'), (51, 'span[name="管理员"]'),
    (52, 'span[name="管理员组"]'), (56, 'span[name="跟投"]'),
    (53, 'a[name="info"]'), (54, 'a[name="rule"]'),
    (55, 'a[href="#!password"]'), (60, 'a[name="securityInfo"]'),
]


def _shell_privilege_ids(account):
    """会话有效权限目录 id：覆盖夹具按位映回目录；操作员会话取所属组集合；
    无受限上下文返回 None（不裁剪）。须在 _OPERATOR_END=admin 上下文内调用。"""
    st = sim._state()
    override = st.get(sim._operator_state_key('operator_current_privileges')) or {}
    if isinstance(override, dict) and override:
        return set(pid for k, pid in _FLAG_TO_CATALOG.items() if override.get(k))
    row = sim._operator_account_by_login(account) if account else None
    if row:
        return sim._operator_group_privilege_id_set(
            sim._operator_group_find(row.get('GroupId') or 0) or {})
    return None


def _patch_shell_privileges(page, account):
    """受限会话外壳：Global.Privileges 回填有效权限位，RESTRICTED_MENUS 交给
    header 菜单渲染层在每次重排后压制。send_html 在 API 派发外运行，
    _OPERATOR_END 默认 agent，须显式置 admin 让 sim 读 company_* 键。"""
    if not sim:
        return page
    token = sim._OPERATOR_END.set('admin')
    try:
        row = sim._operator_account_by_login(account) if account else None
        mid = int(row.get('MemberId') or 0) if row else 0
        query = {'_local_memberid': [str(mid)]} if mid else {}
        cur = sim._operator_privileges_current(query)

        def merge(m):
            orig = {k: v == 'true' for k, v in
                    re.findall(r'(\w+):\s*(true|false)', m.group(0))}
            merged = {k: bool(cur.get(k, True)) for k in orig}
            if merged == orig:
                return m.group(0)
            return 'Privileges: ' + json.dumps(merged, ensure_ascii=True)

        page = re.sub(r'(?<![A-Za-z_])Privileges: \{[^{}]*\}', merge, page, count=1)
        ids = _shell_privilege_ids(account)
        if ids is None:
            return page
        hidden = [sel for pid, sel in _CATALOG_MENU if pid not in ids]
        if not ({53, 54, 55, 60} & ids):
            hidden.append('span[name="个人中心"]')
        return page.replace(
            'Global.TOKEN = "";',
            'Global.RESTRICTED_MENUS = %s;\n    Global.TOKEN = "";'
            % json.dumps(hidden, ensure_ascii=True), 1)
    finally:
        sim._OPERATOR_END.reset(token)


GENERIC_OK = {'Status': 1, 'Data': {
    'Details': [], 'Data': [], 'MemberList': [], 'OddsData': [], 'Datas': [],
    'TotalStatData': [], 'ProxyList': [], 'DoubleDragon': [], 'DoubleDragonData': [],
    'HandicapIds': [], 'SellCompanyNames': [], 'CompanyList': [],
    'DataTime': '', 'IsPaused': False, 'PeriodId': 0, 'TotalSumMoney': 0,
    'SumMoney': 0, 'TotalCount': 0, 'PageCount': 0,
}}


def is_api(path):
    if path in PAGE_PATHS:
        return False
    p = path[2:] if path.startswith('/g/') else path
    if not p.startswith('/'):
        p = '/' + p
    pl = p.lower()
    return any(pl.startswith(x.lower()) for x in API_PREFIXES)


class Handler(SimpleHTTPRequestHandler):
    # 禁死一切外发：连接/图片/iframe 仅限同源，内联脚本与 eval 放行（前端框架需要）
    CSP = "default-src 'self' 'unsafe-inline' 'unsafe-eval' data: blob:; script-src 'self' 'unsafe-inline' 'unsafe-eval' https://ajax.aspnetcdn.com https://www.hinet.net https://www.baidu.com; connect-src 'self' data: blob:; img-src 'self' data: blob: https://www.baidu.com https://www.hinet.net; frame-src 'self'; child-src 'self'; frame-ancestors 'self'"

    def end_headers(self):
        self.send_header('Content-Security-Policy', self.CSP)
        super().end_headers()

    def __init__(self, *a, **kw):
        super().__init__(*a, directory=ROOT, **kw)

    def log_message(self, fmt, *args):
        pass

    # ---------- helpers ----------
    def send_error(self, code, message=None, explain=None):
        if code == 404:
            with open('/opt/ops/tmp/mock-404.log', 'a') as f:
                f.write('%s\n' % self.path)
        super().send_error(code, message, explain)

    def send_html(self, rel):
        fp = os.path.join(ROOT, rel)
        if not os.path.exists(fp):
            self.send_error(404); return
        data = open(fp, 'rb').read()
        account = admin_operator_account(self.headers.get('Cookie', '')) if rel in SHELL_PAGES else ''
        if account:
            page = data.decode('utf-8')
            js_account = json.dumps(account, ensure_ascii=True).replace('<', '\\u003c')
            page = re.sub(r'(?<![A-Za-z_])Account: "[^"]*"',
                          lambda m: 'Account: %s' % js_account,
                          page, count=1)
            # 顶栏可见身份与 Global.Account 同源：快照把登录名硬编码在 info 区。
            page = page.replace('cat6666&nbsp;<span>公司</span>',
                                '%s&nbsp;<span>公司</span>' % html.escape(account), 1)
            if rel == '_pages/index.html':
                page = _patch_shell_privileges(page, account)
            data = page.encode('utf-8')
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(data)

    def login_account(self, parsed, query=None):
        # 真实登录是 GET /Member/DoLogin?Info=...：Info 与 sim 口径一致，body 优先再取 query。
        info = sim._case_value(parsed, 'Info', 'info') or sim._case_value(query or {}, 'Info', 'info')
        try:
            plain = sim.decrypt_info(info)
            return urllib.parse.unquote(plain.split(',')[0])
        except Exception:
            return ''

    def admin_identity(self, path, obj):
        """抓取快照不带会话身份；登录后按会话回填个人资讯账号，未登录保留原快照。"""
        if path.rstrip('/').endswith(PERSONAL_SETTING_PATHS) and isinstance(obj.get('Data'), dict):
            account = admin_operator_account(self.headers.get('Cookie', ''))
            if account:
                obj['Data']['Account'] = account
        return obj

    def send_json(self, obj, bridge='', clear_bridge=False):
        data = json.dumps(obj, ensure_ascii=False).encode('utf-8')
        self.send_response(200)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        if clear_bridge:
            self.send_header('Set-Cookie', entry_security.CLEAR_BRIDGE_COOKIE)
        elif bridge:
            self.send_header('Set-Cookie', 'daxin_go_session=%s; Path=/; SameSite=Lax; HttpOnly' % bridge)
        self.end_headers()
        self.wfile.write(data)

    def mock_api(self, path, query, body):
        if sim:
            try:
                import urllib.parse as _up
                raw = body.decode('utf-8', 'ignore') if isinstance(body, bytes) else (body or '')
                parsed = _up.parse_qs(raw) if raw else {}
                if path.rstrip('/') in ('/Member/Logout', '/g/Member/Logout'):
                    sid = entry_security.bridge_session_id(self.headers.get('Cookie', ''), 'admin')
                    if sid:
                        ADMIN_OPERATOR_SESSIONS.pop(sid, None)
                        sim.session_revoke(sid)
                    self.send_json({'Status': 1, 'Data': ''}, clear_bridge=True)
                    return
                ref_path = urllib.parse.urlsplit(self.headers.get('Referer', '')).path
                # The iframe's loader does not put GameId on every API request.
                gid = self.request_game_id(query) if ref_path in ('/g/App/Index', '/g/App/Status') else None
                r = sim.handle(path, query, parsed, raw, game_id=gid, end='admin')
                if r is not None:
                    # 管理端登录成功 → 签发公司/总控身份的 Go 会话桥（id=0），并记住登录操作员
                    login_ok = path.rstrip('/').endswith('/Member/DoLogin') and isinstance(r, dict) and r.get('Status') == 1
                    bridge = ''
                    is_operator = r.pop('_local_operator', False) if isinstance(r, dict) else False
                    if login_ok and is_operator and os.environ.get('DAXIN_SESSION_BRIDGE_SECRET'):
                        # 桥接 cookie 仍是公司 id 0、空账号名。操作员只记在会话上，用来撤销自己的旧桥接。
                        sid = sim.session_create(0, 'admin', self.login_account(parsed, query))
                        bridge = entry_security.issue_bridge_session(0, sid, 'admin')
                        account = ''
                        if sid:
                            account = str((sim.state_snapshot().get('member_sessions') or {}).get(sid, {}).get('OperatorAccount') or '')
                        if bridge and account:
                            ADMIN_OPERATOR_SESSIONS[sid] = account
                    self.send_json(r, bridge=bridge)
                    return
            except Exception:
                pass
        if path.rstrip('/').lower().removeprefix('/g/').lstrip('/') in ('member/getmembersetting', 'member/updatemembersetting'):
            self.send_json({'Status': 2, 'Data': '账户设置处理失败'})
            return
        # 游戏端 /g/ 前缀去掉后按同一套 mock 数据查找（找不到再试带前缀）
        rel = path.strip('/')
        cands = [os.path.join(MOCK, 'data', rel + '.json')]
        if rel.startswith('g/'):
            cands.append(os.path.join(MOCK, 'data', rel[2:] + '.json'))
        # 去掉尾部参数段 如 /Member/DeleteMember/123 -> /Member/DeleteMember
        parts = rel.split('/')
        if len(parts) > 2:
            base = '/'.join(parts[:2]) if not rel.startswith('g/') else '/'.join(parts[1:3])
            cands.append(os.path.join(MOCK, 'data', base + '.json'))
        # 大小写兜底（如 systemLog vs SystemLog）
        if not any(os.path.exists(fp) for fp in cands):
            parts2 = rel.split('/')
            if len(parts2) >= 2:
                top = parts2[0] if not rel.startswith('g/') else parts2[1]
                leaf = parts2[1] if not rel.startswith('g/') else parts2[2]
                topdir = os.path.join(MOCK, 'data')
                if os.path.isdir(topdir):
                    for d in os.listdir(topdir):
                        if d.lower() == top.lower():
                            fp2 = os.path.join(topdir, d, leaf + '.json')
                            if os.path.exists(fp2):
                                cands.append(fp2)
        for fp in cands:
            if os.path.exists(fp):
                try:
                    self.send_json(self.admin_identity(path, json.load(open(fp, encoding='utf-8'))))
                    return
                except Exception as e:
                    self.send_json({'Status': 500, 'Data': 'mock data error: %s' % e})
                    return
        if self.command == 'POST':
            self.send_json({'Status': 2, 'Data': '不支持此操作'})
            return
        self.send_json(GENERIC_OK)


    def is_upstream_404_placeholder(self, fp):
        """识别早期抓取误存的标准 404 HTML，不能再按 200 静态资源提供。"""
        try:
            data = open(fp, 'rb').read()
        except Exception:
            return False
        import hashlib
        return len(data) == 934 and hashlib.sha256(data).hexdigest() == '80336972220ab12c30531bf3c2141dd7f03c4a39d3a342136cd735a6a0e19da1'

    # ---------- routing ----------
    def request_game_id(self, query):
        """API/静态资源通常不带 GameId；本地用游戏 iframe 的 Referer 恢复游戏上下文。"""
        for key in ('GameId', 'gameid', 'gameId'):
            v = query.get(key)
            if isinstance(v, list) and v:
                v = v[0]
            try:
                gid = int(v)
                if sim and gid in sim.GAME_CONFIGS:
                    return gid
                if gid in (2001, 2002, 2003, 2102, 2103, 2202, 2203, 2300, 2301):
                    return gid
            except Exception:
                pass
        ref = self.headers.get('Referer', '')
        try:
            rq = urllib.parse.parse_qs(urllib.parse.urlsplit(ref).query)
            v = (rq.get('GameId') or rq.get('gameid') or [None])[0]
            gid = int(v)
            if gid in (2001, 2002, 2003, 2102, 2103, 2202, 2203, 2300, 2301):
                return gid
        except Exception:
            pass
        try:
            cookies = self.headers.get('Cookie', '')
            for part in cookies.split(';'):
                k, _, v = part.strip().partition('=')
                if k == 'daxin_game_id':
                    gid = int(v)
                    if gid in (2001, 2002, 2003, 2102, 2103, 2202, 2203, 2300, 2301):
                        return gid
        except Exception:
            pass
        return 2001


    def route(self, method):
        path = urllib.parse.urlsplit(self.path).path
        path = posixpath.normpath(path)
        if not path.startswith('/'):
            path = '/' + path
        # cookieless session 段 /(S(xxx))/ 剥掉
        path = re.sub(r'^/\(S\([^)]*\)\)', '', path) or '/'
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)

        # 测速 ping（原站探活接口，本地假应答）
        if path.startswith('/static-captcha'):
            try:
                payload = open(os.path.join(ROOT, 'captcha.png'), 'rb').read()
                self.send_response(200)
                self.send_header('Content-Type', 'image/png')
                self.send_header('Content-Length', str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
            except Exception:
                self.send_error(404)
            return

        if path.rstrip('/') == '/Url/GetUrlList':
            host = self.headers.get('Host', '127.0.0.1')
            self.send_json({'Status': 1, 'Data': {'Urls': [host]}})
            return

        if path.rstrip('/') == '/Url/NetTestGet':
            import time as _time
            client = self.client_address[0] if self.client_address else ''
            payload = json.dumps({'Status': 1, 'Data': {'ClientIp': client, 'ServerTime': _time.strftime('%Y-%m-%d %H:%M:%S')}}, ensure_ascii=False).encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'text/plain; charset=utf-8')
            self.send_header('Content-Length', str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return

        if path.startswith('/NetTest'):
            cb = (query.get('jsonp') or query.get('callback') or [None])[0]
            if cb and re.match(r'^[A-Za-z0-9_]+$', cb):
                payload = (cb + '(1);').encode()
                ctype = 'application/javascript'
            else:
                payload = b'ok'
                ctype = 'text/plain'
            self.send_response(200)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return

        # 游戏跳转（normpath 会去掉尾斜杠，两种都匹配）
        if path.rstrip('/') == '/Company/RedirectToGame':
            gid = query.get('GameId', ['2001'])[0]
            self.send_response(302)
            self.send_header('Location', '/g/App/Index?GameId=%s' % gid)
            self.end_headers()
            return

        if path in ('/App/GetRules', '/App/Rule') and method == 'GET':
            gid = self.request_game_id(query)
            rel = '_pages/rules/game%d.html' % gid
            if os.path.exists(os.path.join(ROOT, rel)):
                self.send_html(rel)
            else:
                self.send_html('_pages/rule.html')
            return

        if path in PAGE_ROUTES and method == 'GET':
            self.send_html(PAGE_ROUTES[path])
            return

        if path == '/App/TestSpeed' and method == 'POST':
            self.send_html(PAGE_ROUTES['/App/TestSpeed'])
            return

        if is_api(path):
            body = b''
            n = int(self.headers.get('Content-Length', '0') or 0)
            if n:
                body = self.rfile.read(n)
            self.mock_api(path, query, body)
            return

        # 静态文件：游戏 iframe（Referer 带 /g/）的根路径资源请求改去 /g/ 下查找
        if method == 'GET':
            ref = self.headers.get('Referer', '')
            if (path in ('/Htmls/DrawResult/result.html', '/g/Htmls/DrawResult/result.html')
                    and urllib.parse.urlsplit(ref).path == '/g/App/Index'):
                gid = self.request_game_id(query)
                if gid in (2102, 2103, 2202, 2203, 2300, 2301):
                    self.send_html('g/Htmls/DrawResult/family.html')
                    return
            if '/g/' in ref and re.match(r'^/(Scripts|Htmls|Styles|Images)/', path):
                gpath = '/g' + path
                if os.path.exists(os.path.join(ROOT, gpath.lstrip('/'))):
                    self.path = gpath + ('?' + urllib.parse.urlsplit(self.path).query if urllib.parse.urlsplit(self.path).query else '')
            serve_rel = path
            if '/g/' in ref and re.match(r'^/(Scripts|Htmls|Styles|Images)/', path) and os.path.exists(os.path.join(ROOT, ('/g' + path).lstrip('/'))):
                serve_rel = '/g' + path
            serve_fp = os.path.join(ROOT, serve_rel.lstrip('/'))
            if os.path.exists(serve_fp) and self.is_upstream_404_placeholder(serve_fp):
                self.send_error(404)
                return
            super().do_GET()
            return
        self.send_error(404)

    def do_GET(self):
        self.route('GET')

    def do_POST(self):
        self.route('POST')


if __name__ == '__main__':
    print('mock server on http://0.0.0.0:%d  root=%s' % (PORT, ROOT))
    ThreadingHTTPServer(('0.0.0.0', PORT), Handler).serve_forever()
