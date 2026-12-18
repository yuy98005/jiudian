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
import sys as _sys
_sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), 'shared'))
import entry_security
try:
    import sim
except Exception:
    sim = None
import urllib.parse
import os as _os
import time as _time
import time
import secrets
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'webroot')
MOCK = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'mock')
PORT = int(os.environ.get('PORT', '18082'))
AGENT_LEVEL_NAMES = ('总控', '公司', *(name + '级代理' for name in '一二三四五六七八九'))

# 页面路由（精确路径 -> 页面文件）
PAGE_ROUTES = {
    '/': '_pages/entry.html',
    '/App/TestSpeed': '_pages/testspeed.html',
    '/Member/Login': '_pages/login.html',
    '/Member/ChangeCustomAccount': '_pages/change_custom_account.html',
    '/Member/BindOtp': '_pages/bind_otp.html',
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


    def render_entry_dynamic_html(self, rel, data):
        """入口三页服务端动态上下文。

        原始 capture 证明这些值每次由服务端输出：CSRF/SID/测速 token/clientIP/server time。
        本地不能用 mock 常量冒充；完整 CSRF 校验和线路发行策略在后续后端化时继续收紧。
        """
        try:
            html = data.decode('utf-8')
        except Exception:
            return data
        client_ip = self.headers.get('X-Real-IP') or (self.client_address[0] if self.client_address else '') or '0.0.0.0'
        now = time.strftime('%Y-%m-%d %H:%M:%S')
        now_date, now_time = now.split(' ')
        if rel in ('_pages/entry.html', '_pages/login.html'):
            csrf_cookie_in = re.search(r"(?:^|;\s*)__RequestVerificationToken=([^;]+)", self.headers.get("Cookie", ""))
            csrf = entry_security.issue_csrf(cookie=(csrf_cookie_in.group(1) if csrf_cookie_in else None))
            html = html.replace('value="mocktoken"', 'value="%s"' % csrf)
        if rel == '_pages/login.html':
            member_id = self.current_member_cookie() if hasattr(self, 'current_member_cookie') else 0
            if sim:
                html = html.replace('(S(mock))', sim.h5_session_id(member_id, 0))
        if rel == '_pages/testspeed.html':
            speed_token = entry_security.issue_speed_token()
            lines = json.dumps(entry_security.line_urls(self.headers.get('Host')), ensure_ascii=False, indent=2)
            html = re.sub(r'var urls = \{.*?\n\};', lambda m: 'var urls = %s;' % lines, html, count=1, flags=re.S)
            html = re.sub(r'var token = "[^"]*";', 'var token = "%s";' % speed_token, html, count=1)
            html = re.sub(r'var clientIP = "[^"]*";', 'var clientIP = "%s";' % client_ip, html, count=1)
            html = re.sub(r'var SERVER_TIME = "[^"]*";', 'var SERVER_TIME = "%s";' % now, html, count=1)
            html = re.sub(r'(<div class="col-1 tr"><span>)[0-9.]+(</span></div>\s*<div class="col-2 tc"><span> \| </span>)', r'\g<1>%s\g<2>' % client_ip, html, count=1)
            html = re.sub(r'(<div class="col-1 tr"><span>)\d{4}-\d{2}-\d{2}(</span></div>)', r'\g<1>%s\g<2>' % now_date, html, count=1)
            html = re.sub(r'(<div class="col-3 tl"><span>)\d{2}:\d{2}:\d{2}(</span></div>)', r'\g<1>%s\g<2>' % now_time, html, count=1)
        return html.encode('utf-8')

    def render_agent_bootstrap(self, data, game=False):
        if not sim:
            return data
        member_id = self.current_auth_member()
        row = sim.session_account_row(member_id, 'agent') or {}
        page = data.decode('utf-8')

        # Operator accounts keep their existing shell persona and group permissions.
        if row.get('MemberLevel') is not None:
            level = int(row['MemberLevel'])
            page = re.sub(r'^(\s*Level: )\d+(,)$', rf'\g<1>{level}\2', page, count=1, flags=re.M)
            if game:
                page = re.sub(r'^(\s*IsAllowAutoReduceOdds: )[01](,)$',
                              rf'\g<1>{int(level == 2)}\2', page, count=1, flags=re.M)
            else:
                account = str(row.get('Account') or '')
                js_account = json.dumps(account).replace('<', r'\u003c')
                page = re.sub(r'^(\s*(?:Main)?Account: )"zzk688",',
                              lambda match: match[1] + js_account + ',', page, flags=re.M)
                level_name = AGENT_LEVEL_NAMES[level] if 0 <= level < len(AGENT_LEVEL_NAMES) else ''
                page = page.replace('zzk688&nbsp;<span>一级代理</span>',
                                    f'{html.escape(account)}&nbsp;<span>{level_name}</span>', 1)
                if level > 2:
                    page = re.sub(r'<span class="item" name="(?:调赔记录|系统设置)">[^<]*<a\b[^>]*>[^<]*</a>\s*</span>',
                                  '', page)

        if not game:
            for key, val in sim.operator_privileges_for_member(member_id).items():
                if not val:
                    page = page.replace('%s: true' % key, '%s: false' % key)
            if sim.agent_notice_write_enabled() and 'NotifyUpdate' not in page:
                page = page.replace('ReportAwardDetail: true', 'ReportAwardDetail: true,\n  NotifyUpdate: true', 1)
        return page.encode('utf-8')

    def send_html(self, rel):
        fp = os.path.join(ROOT, rel)
        if not os.path.exists(fp):
            self.send_error(404); return
        data = open(fp, 'rb').read()
        data = self.render_entry_dynamic_html(rel, data)
        if rel == '_pages/index.html':
            data = self.render_agent_bootstrap(data)
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        if rel in ('_pages/entry.html', '_pages/login.html'):
            try:
                text = data.decode('utf-8', 'ignore')
                m = re.search(r'name="__RequestVerificationToken" type="hidden" value="([^"]+)"', text)
                cookie_val = entry_security.csrf_cookie(m.group(1)) if m else ''
                if cookie_val:
                    self.send_header('Set-Cookie', '__RequestVerificationToken=%s; Path=/; HttpOnly; SameSite=Lax' % cookie_val)
            except Exception:
                pass
        self.end_headers()
        self.wfile.write(data)

    def send_game_html(self, rel, game_id):
        """按 GameId 输出对应游戏的原始控盘骨架；不同类型不共用赛车模板。"""
        if rel == '_pages/game_index.html':
            rel2 = '_pages/games/game%d_index.html' % game_id
            if os.path.exists(os.path.join(ROOT, rel2)):
                rel = rel2
        fp = os.path.join(ROOT, rel)
        if not os.path.exists(fp):
            self.send_error(404); return
        data = open(fp, 'rb').read()
        data = self.render_agent_bootstrap(data, game=True)
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Set-Cookie', 'daxin_game_id=%s; Path=/; SameSite=Lax' % game_id)
        self.end_headers()
        self.wfile.write(data)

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

    def game_asset_path(self, path):
        """按游戏类型分发 /g 核心包、模板、图片；缺文件才回退共享 /g。"""
        if not path.startswith('/g/'):
            return None
        gid = self.request_game_id({})
        if sim:
            cfg = sim.game_config(gid)
            typ = cfg['GameType']
        else:
            typ = {2001: 1, 2002: 1, 2003: 1, 2102: 2, 2103: 2, 2202: 3, 2203: 3, 2300: 4, 2301: 4}.get(gid, 1)
        typed = os.path.join(ROOT, 'game-assets', 'type%s' % typ, path[len('/g/'):])
        if os.path.exists(typed):
            return typed
        return None

    def send_file_bytes(self, fp, *, limit_water=False):
        ext = os.path.splitext(fp)[1].lower()
        ctype = {
            '.js': 'application/javascript; charset=utf-8',
            '.css': 'text/css; charset=utf-8',
            '.html': 'text/html; charset=utf-8',
            '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
            '.gif': 'image/gif', '.svg': 'image/svg+xml',
        }.get(ext, 'application/octet-stream')
        data = open(fp, 'rb').read()
        if limit_water:
            member = self.current_auth_member()
            if member and sim.session_account_row(member, 'agent') is not None:
                data = sim.render_limit_water_view(data)
        if len(data) == 934:
            import hashlib
            if hashlib.sha256(data).hexdigest() == '80336972220ab12c30531bf3c2141dd7f03c4a39d3a342136cd735a6a0e19da1':
                self.send_response(404)
                self.send_header('Content-Type', 'text/html')
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
        self.send_response(200)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(data)

    def send_json(self, obj, member_cookie=None, clear_session=False):
        data = json.dumps(obj, ensure_ascii=False).encode('utf-8')
        self.send_response(200)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        if clear_session:
            self.send_header('Set-Cookie', 'daxin_agent_memberid=; Path=/; Expires=Thu, 01 Jan 1970 00:00:00 GMT; HttpOnly')
            self.send_header('Set-Cookie', entry_security.CLEAR_BRIDGE_COOKIE)
        elif member_cookie:
            sid = sim.session_create(member_cookie, 'agent')
            signed_member = entry_security.issue_member_session(member_cookie, sid)
            self.send_header('Set-Cookie', 'daxin_agent_memberid=%s; Path=/; SameSite=Lax; HttpOnly' % signed_member)
            row = sim.session_account_row(member_cookie, 'agent', snapshot=sim.state_snapshot())
            bridge = entry_security.issue_bridge_session(member_cookie, sid, 'agent', row.get('Account') or '') if row else ''
            if bridge:
                self.send_header('Set-Cookie', 'daxin_go_session=%s; Path=/; SameSite=Lax; HttpOnly' % bridge)
        self.end_headers()
        self.wfile.write(data)

    def current_member_cookie(self):
        try:
            cookies = self.headers.get('Cookie', '')
            for part in cookies.split(';'):
                k, _, v = part.strip().partition('=')
                if k == 'daxin_agent_memberid':
                    mid = entry_security.validate_member_session(v)
                    if mid:
                        return mid
        except Exception:
            pass
        return 0

    def current_auth_member(self, snapshot=None):
        """已认证会员 id：有效 cookie 会话优先，否则活动 URL SID（cookieless 语义）。"""
        mid = self.current_member_cookie()
        if mid and sim and sim.session_active(self.current_session_id(), mid, snapshot=snapshot):
            return mid
        if sim and getattr(self, '_url_sid', ''):
            return sim.session_member_by_url_sid(self._url_sid, snapshot=snapshot)
        return 0

    def current_session_id(self):
        try:
            cookies = self.headers.get('Cookie', '')
            for part in cookies.split(';'):
                k, _, v = part.strip().partition('=')
                if k == 'daxin_agent_memberid':
                    return entry_security.parse_member_session(v)[1]
        except Exception:
            pass
        return ''


    def mock_api(self, path, query, body, auth_member=None):
        # 先恢复游戏上下文；动态引擎和静态 typeN mock 都必须使用同一个 GameId。
        rel = path.strip('/')
        gid = self.request_game_id(query)
        typ = {2001: 1, 2002: 1, 2003: 1, 2102: 2, 2103: 2, 2202: 3, 2203: 3, 2300: 4, 2301: 4}.get(gid, 1)
        if sim:
            try:
                import urllib.parse as _up
                raw = body.decode('utf-8', 'ignore') if isinstance(body, bytes) else (body or '')
                parsed = _up.parse_qs(raw) if raw else {}
                sim_query = dict(query)
                try:
                    sim_query['_client_ip'] = [self.client_address[0]]
                except Exception:
                    pass
                mid_cookie = self.current_auth_member() if auth_member is None else auth_member
                if mid_cookie:
                    sim_query['_local_memberid'] = [str(mid_cookie)]
                sid_cookie = self.current_session_id()
                if path.rstrip('/') in ('/Member/Logout', '/g/Member/Logout'):
                    bridge_sid = entry_security.bridge_session_id(self.headers.get('Cookie', ''), 'agent')
                    if bridge_sid and bridge_sid != sid_cookie:
                        sim.session_revoke(bridge_sid)
                if sid_cookie:
                    sim_query['_local_sessionid'] = [sid_cookie]
                if self.headers.get('X-Forwarded-For') or self.headers.get('X-Real-IP'):
                    sim_query['_proxied'] = ['1']
                r = sim.handle(path, sim_query, parsed, raw, game_id=gid, end='agent')
                if r is not None:
                    member_cookie = None
                    if isinstance(r, dict):
                        r.pop('_local_operator', None)
                    if isinstance(r, dict) and '_local_memberid' in r:
                        member_cookie = str(r.pop('_local_memberid') or '')
                    is_logout = path.rstrip('/').lower().endswith('/member/logout')
                    self.send_json(r, member_cookie=member_cookie, clear_session=is_logout)
                    return
            except Exception:
                pass
        if path.rstrip('/').lower().removeprefix('/g/').lstrip('/') in ('member/getmembersetting', 'member/updatemembersetting'):
            self.send_json({'Status': 2, 'Data': '账户设置处理失败'})
            return
        if path in ('/Monitor/UpdateStatus', '/g/Monitor/UpdateStatus'):
            self.send_json({'Status': 2, 'Data': '玩法停押处理失败'})
            return
        # 游戏端 /g/ 前缀去掉后按同一套 mock 数据查找（找不到再试带前缀）
        rel_no_g = rel[2:] if rel.startswith('g/') else rel
        cands = [os.path.join(MOCK, 'data', 'game%d' % gid, rel_no_g + '.json'),
                 os.path.join(MOCK, 'data', 'type%d' % typ, rel_no_g + '.json'),
                 os.path.join(MOCK, 'data', rel + '.json')]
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
                    self.send_json(json.load(open(fp, encoding='utf-8')))
                    return
                except Exception as e:
                    self.send_json({'Status': 500, 'Data': 'mock data error: %s' % e})
                    return
            # 某些真实接口本身就是 404；证据安装器写入 .status，本地不能再用通用 200 掩盖。
            status_fp = fp[:-5] + '.status' if fp.endswith('.json') else fp + '.status'
            if os.path.exists(status_fp):
                try:
                    code = int(open(status_fp, encoding='utf-8').read().strip())
                except Exception:
                    code = 404
                self.send_error(code)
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

    def send_upstream_404(self, fp):
        """真实站 404：状态码与上游 934 字节 body 都必须一致，不能用 Python 默认 404。"""
        data = open(fp, 'rb').read()
        self.send_response(404)
        self.send_header('Content-Type', 'text/html')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    # ---------- routing ----------
    def route(self, method):
        path = urllib.parse.urlsplit(self.path).path
        path = posixpath.normpath(path)
        if not path.startswith('/'):
            path = '/' + path
        # cookieless session 段 /(S(xxx))/ 剥掉
        self._url_sid = ''
        _m_sid = re.match(r'^/\(S\(([^)]*)\)\)', path)
        if _m_sid:
            self._url_sid = _m_sid.group(1)
        path = re.sub(r'^/\(S\([^)]*\)\)', '', path) or '/'
        # 登录守卫：无有效会话访问受保护页面跳登录页，API 跳回入口页
        auth_member = None
        if sim and not sim.is_public_request(path):
            snapshot = sim.state_snapshot() if path in ('/Monitor/UpdateStatus', '/g/Monitor/UpdateStatus') else None
            auth_member = self.current_auth_member(snapshot=snapshot)
            if sim.session_account_row(auth_member, 'agent', snapshot=snapshot) is None:
                self.send_response(302)
                if path in PAGE_PATHS and method == 'GET':
                    self.send_header('Location', '/Member/Login')
                else:
                    self.send_header('Location', '/')
                self.end_headers()
                return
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

        if path == '/App/Index' and method == 'GET' and sim:
            try:
                target = sim.agent_initial_redirect(self.current_member_cookie())
            except Exception:
                target = None
            if target:
                self.send_response(302)
                self.send_header('Location', target)
                self.end_headers()
                return

        if path in PAGE_ROUTES and method == 'GET':
            if path == '/g/App/Index':
                self.send_game_html(PAGE_ROUTES[path], self.request_game_id(query))
            else:
                self.send_html(PAGE_ROUTES[path])
            return

        if path == '/App/TestSpeed' and method == 'POST':
            n = int(self.headers.get('Content-Length', '0') or 0)
            body = self.rfile.read(n) if n else b''
            form = urllib.parse.parse_qs(body.decode('utf-8', 'ignore'), keep_blank_values=True)
            csrf = (form.get('__RequestVerificationToken') or [''])[0]
            safe_code = (form.get('SafeCode') or [''])[0]
            cookies = urllib.parse.parse_qs(self.headers.get('Cookie','').replace('; ','&'))
            csrf_cookie = (cookies.get('__RequestVerificationToken') or [''])[0]
            if not entry_security.validate_csrf(csrf, cookie=csrf_cookie, require_cookie=True):
                self.send_error(403)
                return
            expected_safe = os.environ.get('DAXIN_ENTRY_SAFE_CODE', 'x')
            if safe_code != expected_safe:
                # 未取得真实错误页取证前，不编造错误文案；安全语义是绝不要进入测速页。
                self.send_html(PAGE_ROUTES['/'])
                return
            self.send_html(PAGE_ROUTES['/App/TestSpeed'])
            return

        # 调赔跑马灯接口在真实站所有游戏均为 404/934；不能落通用 200 JSON。
        if path.rstrip('/') in ('/SystemLog/GetOddsChangeMarquee', '/g/SystemLog/GetOddsChangeMarquee'):
            self.send_upstream_404(os.path.join(ROOT, 'Htmls', 'Account', 'add.html'))
            return

        if is_api(path):
            body = b''
            n = int(self.headers.get('Content-Length', '0') or 0)
            if n:
                body = self.rfile.read(n)
            self.mock_api(path, query, body, auth_member)
            return

        # 静态文件：游戏 iframe 的根路径资源按游戏类型分发；缺文件再回退共享 /g。
        if method == 'GET':
            ref = self.headers.get('Referer', '')
            effective = path
            if '/g/' in ref and re.match(r'^/(Scripts|Htmls|Styles|Images)/', path):
                effective = '/g' + path
            if effective.startswith('/g/'):
                typed = self.game_asset_path(effective)
                if sim and effective == sim.LIMIT_WATER_VIEW:
                    self.send_file_bytes(typed or os.path.join(ROOT, effective.lstrip('/')), limit_water=True)
                    return
                if typed:
                    self.send_file_bytes(typed)
                    return
                if os.path.exists(os.path.join(ROOT, effective.lstrip('/'))):
                    self.path = effective + ('?' + urllib.parse.urlsplit(self.path).query if urllib.parse.urlsplit(self.path).query else '')
            if effective.startswith('/g/') and os.path.exists(os.path.join(ROOT, effective.lstrip('/'))):
                serve_rel = effective
            else:
                serve_rel = path
            serve_fp = os.path.join(ROOT, serve_rel.lstrip('/'))
            if os.path.exists(serve_fp) and self.is_upstream_404_placeholder(serve_fp):
                self.send_upstream_404(serve_fp)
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
