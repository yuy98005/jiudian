#!/usr/bin/env python3
"""大信后台前端 mock 服务器（纯 stdlib，无依赖）
- 静态资源按原始路径服务：/Scripts /Styles /Images /Htmls，游戏端 /g/...，入口端 /e/...
- 页面路由：入口安全码 -> 测速 -> 登录 -> 后台 shell -> 游戏 iframe
- API mock：优先 mock/data/<路径>.json，没有则返回通用空成功结构
"""
import html as html_lib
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
import threading
import time
import secrets
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'webroot')
MOCK = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'mock')
PORT = int(os.environ.get('PORT', '18082'))

# 页面路由（精确路径 -> 页面文件）
PAGE_ROUTES = {
    '/': '_pages/entry.html',
    '/App/TestSpeed': '_pages/testspeed.html',
    '/Member/Login': '_pages/login.html',
    '/Member/GetAgreement': '_pages/agreement.html',
    '/Member/ChangeCustomAccount': '_pages/change_custom_account.html',
    '/Member/BindOtp': '_pages/bind_otp.html',
    '/App/Index': '_pages/index.html',
    '/g/App/Index': '_pages/game_index.html',
    '/g/App/Status': '_pages/game_status.html',
    '/App/GetLatestDrawResult': '_pages/game_status.html',
    '/g/App/GetLatestDrawResult': '_pages/game_status.html',
    '/App/Rule': '_pages/rule.html',
    '/H5/Member/Login': '_pages/h5/login.html',
    '/H5/Member/GetAgreement': '_pages/h5/agreement.html',
    '/H5/App/Index': '_pages/h5/index.html',
}

# API 前缀（这些路径一律走 mock JSON，而不是静态文件）
API_PREFIXES = (
    '/Member/', '/Notice/', '/Operator/', '/Report/', '/Games/', '/FollowBet/',
    '/SubCompany/', '/SystemLog/', '/ProfitReport/', '/TradingBackendReport/',
    '/Monitor/', '/Stat/', '/Setting', '/OddsLog/', '/DrawResult/', '/Result/',
    '/Account/', '/Info/', '/SecurityInfo/', '/OddsChange/', '/Period/', '/App/GetPackageBets', '/App/GetStatus', '/App/Rule',
    '/Bet/', '/WayBet/', '/App/Get', '/App/GetHistory', '/App/GetPersonalInfo', '/App/GetLatest',
    '/H5/Member/', '/H5/App/', '/Company/',
)
# 但页面路径除外
PAGE_PATHS = set(PAGE_ROUTES) | {'/App/TestSpeed', '/Member/Login', '/App/Index', '/g/App/Index', '/g/App/Status', '/H5/Member/Login', '/H5/Member/GetAgreement', '/H5/App/Index'}



GENERIC_OK = {'Status': 1, 'Data': {
    'Details': [], 'Data': [], 'MemberList': [], 'OddsData': [], 'Datas': [],
    'TotalStatData': [], 'ProxyList': [], 'DoubleDragon': [], 'DoubleDragonData': [],
    'HandicapIds': [], 'SellCompanyNames': [], 'CompanyList': [],
    'DataTime': '', 'IsPaused': False, 'PeriodId': 0, 'TotalSumMoney': 0,
    'SumMoney': 0, 'TotalCount': 0, 'PageCount': 0,
}}

PC_GAME_SORT_PATHS = frozenset(('/Games/SetMemberGameSort', '/Games/UnMemberGameSort'))

def is_api(path):
    if path in PAGE_PATHS:
        return False
    p = path[2:] if path.startswith('/g/') else path
    if not p.startswith('/'):
        p = '/' + p
    pl = p.lower()
    return any(pl.startswith(x.lower()) for x in API_PREFIXES)


def render_pc_game_sort(html, preferences):
    match = re.search(r'Global\.ENABLE_GAMES\s*=\s*(\[[^\n]*\]);', html)
    if not match:
        return html
    catalog = {row['GameId']: row for row in json.loads(match.group(1))}
    games = [dict(catalog.pop(row['GameId']), **row) for row in preferences if row['GameId'] in catalog]
    games.extend(catalog.values())
    visible = [row for row in games if row['IsDisplay']]
    if not visible:
        return html
    active = visible[0]['GameId']

    def link(row, overflow=False):
        gid = row['GameId']
        name = html_lib.escape(row['GameName'])
        active_class = ' active' if gid == active else ''
        attrs = ' name="%s"' % name if overflow else ''
        return (f'<a href="javascript:///" class="item{active_class}" id="{gid}"{attrs}'
                f' domain="/(S(mock))/Company/RedirectToGame/?GameId={gid}">{name}</a>')

    links = '\n'.join(link(row) for row in visible[:8])
    if len(visible) > 8:
        overflow = '\n'.join(link(row, overflow=True) for row in visible[8:])
        links += ('\n<div class="item link-more"><span id="more_game_name">更多游戏</span> ▼'
                  f'<div class="more"><div class="wrap">{overflow}</div></div></div>')
    html = html[:match.start(1)] + json.dumps(games, ensure_ascii=False) + html[match.end(1):]
    html = re.sub(r'(<div class="bd" id="lottery_list">).*?(?=<span class="fn-game-sort)',
                  lambda m: m[1] + '\n' + links + '\n', html, count=1, flags=re.S)
    return html.replace('src="/Company/RedirectToGame/?GameId=2001&p=2"',
                        f'src="/Company/RedirectToGame/?GameId={active}&p=2"', 1)


def render_member_shell_account(html, account):
    """Replace captured demo shell account with the authenticated original Account."""
    account = str(account or '').strip()
    if not account:
        return html
    escaped = html_lib.escape(account, quote=True)
    html = html.replace(
        '账户：<span class="bold">huiyuan111</span>',
        '账户：<span class="bold">%s</span>' % escaped,
        1,
    )
    html = html.replace(
        'huiyuan111 <span id="member_sts"',
        '%s <span id="member_sts"' % escaped,
        1,
    )
    return html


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

    def send_html(self, rel):
        fp = os.path.join(ROOT, rel)
        if not os.path.exists(fp):
            self.send_error(404); return
        data = open(fp, 'rb').read()
        data = self.render_entry_dynamic_html(rel, data)
        if rel == '_pages/index.html' and sim:
            preferences = sim.member_game_sort(self.current_auth_member())
            if preferences:
                data = render_pc_game_sort(data.decode('utf-8'), preferences).encode('utf-8')
        if rel in ('_pages/agreement.html', '_pages/h5/agreement.html') and sim:
            try:
                html = data.decode('utf-8')
                rows = sim.notice_rows(3, 'member')
                replacement = 'var latestNotices = %s;' % json.dumps(rows, ensure_ascii=False, indent=2)
                html2 = re.sub(r'var\s+latestNotices\s*=\s*\[.*?\n\s*\];', replacement, html, count=1, flags=re.S)
                data = html2.encode('utf-8')
            except Exception:
                pass
        if rel in ('_pages/h5/login.html', '_pages/h5/agreement.html', '_pages/h5/index.html') and sim:
            try:
                html = data.decode('utf-8')
                mid = self.current_member_cookie()
                sid = sim.h5_session_id(mid, 0)
                html = re.sub(r'\(S\([A-Za-z0-9]+\)\)', sid, html)
                if rel == '_pages/h5/index.html':
                    enabled_games = sim.h5_enabled_games()
                    host_gid = self.host_game_id()
                    if host_gid:
                        enabled_games = sorted(enabled_games, key=lambda row: 0 if int(row.get('GameId') or 0) == host_gid else 1)
                    games_json = json.dumps(enabled_games, ensure_ascii=False, separators=(',', ':'))
                    html = re.sub(r'Global\.ENABLE_GAMES\s*=\s*\[.*?\];',
                                  'Global.ENABLE_GAMES = %s;' % games_json, html, count=1, flags=re.S)
                    html = re.sub(r'Global\.TOKEN\s*=\s*"[^"]*"',
                                  'Global.TOKEN = "%s"' % sim.h5_session_token(mid), html, count=1)
                data = html.encode('utf-8')
            except Exception:
                pass
        if rel in ('_pages/index.html', '_pages/h5/index.html') and sim:
            try:
                html = data.decode('utf-8')
                mid = self.current_auth_member()
                row = sim.session_account_row(mid, 'member') if mid else None
                account = ''
                if row:
                    account = str(row.get('Account') or row.get('CustomAccount') or '').strip()
                data = render_member_shell_account(html, account).encode('utf-8')
            except Exception:
                pass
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

    @staticmethod
    def with_submit_key(data):
        return re.sub(br'(<script\b[^>]*src="[^"]*/jquery\.js[^"]*"></script>)',
                      br'\1<script src="/Scripts/submit-key.js"></script><script src="/Scripts/quote-retry.js"></script>', data, count=1)

    @staticmethod
    def with_market_slots(data, gid):
        if not sim:
            return data
        bp = sim.game_blueprint(gid, 'GetBetData') or {}
        slots = {int(r['BetNo']): int(r['MarketTypeId'])
                 for r in bp.get('Data', {}).get('OddsDatas', [])}
        members = sim._catalog_market_by_betno(int(gid))
        if not slots:
            return data
        targets = {}
        for number, slot in slots.items():
            if number in members:
                markets = targets.setdefault(slot, [])
                if members[number] not in markets:
                    markets.append(members[number])
        # The maps contain integers only. Keep the stock bundles and their
        # layout-specific order, and scope the projection to this game iframe.
        tag = ('<script src="/Scripts/member-markets.js" '
               "data-game='%s' data-slots='%s' data-targets='%s' data-members='%s'></script>" %
               (int(gid), json.dumps(slots), json.dumps(targets), json.dumps(members))).encode()
        anchor = b'<script src="/Scripts/submit-key.js"></script>'
        return data.replace(anchor, anchor + tag, 1)

    def send_h5_game(self, game_id):
        try:
            gid = int(game_id)
        except Exception:
            gid = 2001
        if sim:
            target = sim.h5_initial_redirect(self.current_member_cookie())
            if target:
                self.send_response(302)
                self.send_header('Location', target)
                self.end_headers()
                return
        fp = os.path.join(ROOT, '_pages', 'h5', 'game%d.html' % gid)
        if not os.path.exists(fp):
            self.send_error(404); return
        data = open(fp, 'rb').read()
        if sim:
            try:
                html = data.decode('utf-8')
                html = re.sub(r'\(S\([A-Za-z0-9]+\)\)', sim.h5_session_id(self.current_member_cookie(), gid), html)
                data = html.encode('utf-8')
            except Exception:
                pass
        data = self.with_market_slots(self.with_submit_key(data), gid)
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Set-Cookie', 'daxin_game_id=%s; Path=/; SameSite=Lax' % gid)
        self.end_headers()
        self.wfile.write(data)

    def send_game_html(self, rel, game_id):
        """按 GameId 输出对应游戏的原始骨架；不同类型不共用赛车模板。"""
        if rel == '_pages/game_index.html':
            rel2 = '_pages/games/game%d_index.html' % game_id
            if os.path.exists(os.path.join(ROOT, rel2)):
                rel = rel2
        if rel == '_pages/game_status.html':
            rel2 = '_pages/status/game%d.html' % game_id
            if os.path.exists(os.path.join(ROOT, rel2)):
                rel = rel2
        fp = os.path.join(ROOT, rel)
        if not os.path.exists(fp):
            self.send_error(404); return
        html = open(fp, encoding='utf-8', errors='replace').read()
        if rel == '_pages/game_status.html':
            cfg = sim.game_config(game_id) if sim else {'GameId': 2001, 'GameType': 1}
            html = re.sub(r'GameId:\s*2001', 'GameId: %s' % cfg['GameId'], html, count=1)
            html = re.sub(r'GameType:\s*1', 'GameType: %s' % cfg['GameType'], html, count=1)
        data = html.encode('utf-8')
        if rel == '_pages/game_index.html' or rel.startswith('_pages/games/'):
            data = self.with_market_slots(self.with_submit_key(data), game_id)
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Set-Cookie', 'daxin_game_id=%s; Path=/; SameSite=Lax' % game_id)
        self.end_headers()
        self.wfile.write(data)

    def host_game_id(self):
        """hq 数字游戏子域（如 2103.hq888888.cc）自带游戏语境，优先级高于旧 cookie。"""
        try:
            first = (self.headers.get('Host', '').split(':')[0] or '').split('.')[0]
            gid = int(first)
            if sim and gid in sim.GAME_CONFIGS:
                return gid
        except Exception:
            pass
        return 0

    def request_game_id(self, query):
        """API 通常不带 GameId；本地用游戏 iframe 的 Referer/Host 恢复游戏上下文。"""
        for key in ('GameId', 'gameid', 'gameId'):
            v = query.get(key)
            if isinstance(v, list) and v:
                v = v[0]
            try:
                gid = int(v)
                if sim and gid in sim.GAME_CONFIGS:
                    return gid
            except Exception:
                pass
        host_gid = self.host_game_id()
        if host_gid:
            return host_gid
        ref = self.headers.get('Referer', '')
        try:
            rq = urllib.parse.parse_qs(urllib.parse.urlsplit(ref).query)
            v = (rq.get('GameId') or rq.get('gameid') or [None])[0]
            gid = int(v)
            if sim and gid in sim.GAME_CONFIGS:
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
        cfg = sim.game_config(gid) if sim else {'GameType': 1}
        typed = os.path.join(ROOT, 'game-assets', 'type%s' % cfg['GameType'], path[len('/g/'):])
        if os.path.exists(typed):
            return typed
        return None

    def send_file_bytes(self, fp):
        ext = os.path.splitext(fp)[1].lower()
        ctype = {
            '.js': 'application/javascript; charset=utf-8',
            '.css': 'text/css; charset=utf-8',
            '.html': 'text/html; charset=utf-8',
            '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
            '.gif': 'image/gif', '.svg': 'image/svg+xml',
        }.get(ext, 'application/octet-stream')
        data = open(fp, 'rb').read()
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

    def send_json(self, obj, member_cookie=None, clear_session=False, *, status=200):
        data = json.dumps(obj, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        if clear_session:
            self.send_header('Set-Cookie', 'daxin_agent_memberid=; Path=/; Expires=Thu, 01 Jan 1970 00:00:00 GMT; HttpOnly')
            self.send_header('Set-Cookie', entry_security.CLEAR_BRIDGE_COOKIE)
        elif member_cookie:
            sid = sim.session_create(member_cookie, 'member')
            signed_member = entry_security.issue_member_session(member_cookie, sid)
            self.send_header('Set-Cookie', 'daxin_agent_memberid=%s; Path=/; SameSite=Lax; HttpOnly' % signed_member)
            row = sim.session_account_row(member_cookie, 'member', snapshot=sim.state_snapshot())
            bridge = entry_security.issue_bridge_session(member_cookie, sid, 'member', row.get('Account') or '') if row else ''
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

    def current_auth_member(self):
        """已认证会员 id：有效 cookie 会话优先，否则活动 URL SID（cookieless 语义）。"""
        mid = self.current_member_cookie()
        if mid and sim and sim.session_active(self.current_session_id(), mid):
            return mid
        if sim and getattr(self, '_url_sid', ''):
            return sim.session_member_by_url_sid(self._url_sid)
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


    def mock_api(self, path, query, body):
        p0 = path.rstrip('/')
        if sim:
            try:
                import urllib.parse as _up
                raw = body.decode('utf-8', 'ignore') if isinstance(body, bytes) else (body or '')
                parsed = _up.parse_qs(raw) if raw else {}
                sim_query = dict(query)
                # Only the authenticated session may supply the member identity.
                sim_query.pop('_local_memberid', None)
                sim_query.pop('_local_sessionid', None)
                sim_query.pop('_serial_bridge', None)
                mid_cookie = self.current_auth_member()
                if mid_cookie:
                    sim_query['_local_memberid'] = [str(mid_cookie)]
                sid_cookie = self.current_session_id()
                if p0 in ('/Member/Logout', '/g/Member/Logout', '/H5/Member/Logout'):
                    bridge_sid = entry_security.bridge_session_id(self.headers.get('Cookie', ''), 'member')
                    if bridge_sid and bridge_sid != sid_cookie:
                        sim.session_revoke(bridge_sid)
                if sid_cookie:
                    sim_query['_local_sessionid'] = [sid_cookie]
                serial_path = p0.removeprefix('/g')
                if serial_path in ('/App/GetBetChildList', '/App/GetBetDetails', '/Member/GetBetDateDetail'):
                    if mid_cookie and not sim.session_active(sid_cookie, mid_cookie):
                        # A valid cookieless session may read sim, but cannot authorize Go.
                        sim_query['_local_sessionid'] = [self._url_sid]
                        sid_cookie = ''
                quote_bridge = None
                if serial_path in ('/App/GetBetChildList', '/Bet/GetBetData') and sid_cookie and mid_cookie:
                    cookies = self.headers.get('Cookie', '')
                    bridges = [v.strip().partition('=')[2] for v in cookies.split(';')
                               if v.strip().partition('=')[0] == 'daxin_go_session']
                    if (len(bridges) == 1
                            and entry_security.bridge_session_id(cookies, 'member') == sid_cookie):
                        if serial_path == '/App/GetBetChildList':
                            sim_query['_serial_bridge'] = bridges
                        elif sim.session_active(sid_cookie, mid_cookie):
                            quote_bridge = bridges[0]
                sim_query['_client_ip'] = [self.client_address[0]]
                if self.headers.get('X-Forwarded-For') or self.headers.get('X-Real-IP'):
                    sim_query['_proxied'] = ['1']
                r = sim.handle(path, sim_query, parsed, raw, game_id=self.request_game_id(query), end='member',
                               quote_bridge=quote_bridge)
                if r is not None:
                    member_cookie = None
                    if isinstance(r, dict):
                        r.pop('_local_operator', None)
                    if isinstance(r, dict) and '_local_memberid' in r:
                        member_cookie = str(r.pop('_local_memberid') or '')
                    is_logout = path.rstrip('/').lower().endswith('/member/logout')
                    self.send_json(r, member_cookie=member_cookie, clear_session=is_logout)
                    return
            except sim.MemberLedgerUnavailable:
                self.send_json({'Status': 2, 'Data': '会员账本暂不可用'}, status=503)
                return
            except Exception:
                pass
        if p0.removeprefix('/g') in ('/App/GetBetChildList', '/App/GetBetDetails', '/Member/GetBetDateDetail'):
            self.send_json({'Status': 2, 'Data': '请刷新列表'})
            return
        if p0.removeprefix('/g') in PC_GAME_SORT_PATHS:
            self.send_json({'Status': 2, 'Data': '操作失败'})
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
                    self.send_json(json.load(open(fp, encoding='utf-8')))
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
        # cookieless session 段：提取 URL SID 作为会话凭证（ASP.NET cookieless 语义），再剥掉
        self._url_sid = ''
        _m_sid = re.match(r'^/\(S\(([^)]*)\)\)', path)
        if _m_sid:
            self._url_sid = _m_sid.group(1)
        path = re.sub(r'^(?:/\(S\([^)]*\)\))+', '', path) or '/'
        child = path.rstrip('/').removeprefix('/g') == '/App/GetBetChildList'
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query, keep_blank_values=child)

        # 登录守卫：无有效会话访问受保护页面跳登录页，API 跳回入口页
        # （真实站无会话请求 API 时返回入口安全码页 HTML，302 到 / 为其近似语义）。
        if sim and not sim.is_public_request(path) and sim.session_account_row(self.current_auth_member(), 'member') is None:
            self.send_response(302)
            is_h5 = path.startswith('/H5/') or (query.get('device') or [''])[0] == '1'
            if is_h5:
                self.send_header('Location', '/H5/Member/Login')
            elif path in PAGE_PATHS and method == 'GET':
                self.send_header('Location', '/Member/Login')
            else:
                self.send_header('Location', '/')
            self.end_headers()
            return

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
            ref = self.headers.get('Referer', '')
            if '/H5/' in ref or (query.get('device') or [''])[0] == '1':
                if sim:
                    target = sim.h5_initial_redirect(self.current_member_cookie())
                    if target:
                        self.send_response(302)
                        self.send_header('Location', target)
                        self.end_headers()
                        return
                self.send_h5_game(gid)
                return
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
                self.send_html('_pages/game_rules.html')
            return

        if path == '/H5/Member/GetAgreement' and method == 'GET' and sim:
            target = sim.h5_initial_redirect(self.current_member_cookie())
            if target in ('/H5/Member/Login', '/Member/BindOtp'):
                self.send_response(302)
                self.send_header('Location', target)
                self.end_headers()
                return

        if path == '/H5/App/Index' and method == 'GET' and sim:
            target = sim.h5_initial_redirect(self.current_member_cookie())
            if target:
                self.send_response(302)
                self.send_header('Location', target)
                self.end_headers()
                return

        if path == '/Member/GetAgreement' and method == 'GET' and sim:
            try:
                target = sim.member_initial_redirect(self.current_member_cookie())
            except Exception:
                target = '/Member/GetAgreement'
            # 会员登录成功后固定进入协议页。初始化未完成时转到 OTP/自定义账号；
            # 协议已接受且没有后续强制页时进入大厅，避免已完成账号停在协议页。
            if target != '/Member/GetAgreement':
                self.send_response(302)
                self.send_header('Location', target or '/App/Index')
                self.end_headers()
                return

        if path == '/App/Index' and method == 'GET' and sim:
            try:
                target = sim.member_initial_redirect(self.current_member_cookie())
            except Exception:
                target = None
            if target:
                self.send_response(302)
                self.send_header('Location', target)
                self.end_headers()
                return

        if path in PAGE_ROUTES and method == 'GET':
            gid = self.request_game_id(query)
            if path == '/g/App/Index':
                self.send_game_html(PAGE_ROUTES[path], gid)
                return
            if path in ('/g/App/Status', '/g/App/GetLatestDrawResult', '/App/GetLatestDrawResult'):
                # Result/view 每 5 秒用 Ajax=1 拉 JSON；非 Ajax 才是 iframe HTML。
                if (query.get('Ajax') or query.get('ajax') or [''])[0] == '1':
                    self.mock_api(path, query, b'')
                    return
                self.send_game_html(PAGE_ROUTES[path], gid)
                return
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

        if path.removeprefix('/g') in PC_GAME_SORT_PATHS and method != 'POST':
            self.send_error(405)
            return

        if is_api(path):
            body = b''
            n = int(self.headers.get('Content-Length', '0') or 0)
            if n:
                body = self.rfile.read(n)
            self.mock_api(path, query, body)
            return

        # 静态文件：游戏 iframe 的根路径资源按游戏类型分发；缺文件再回退共享 /g。
        if method == 'GET':
            ref = self.headers.get('Referer', '')
            effective = path
            if '/g/' in ref and re.match(r'^/(Scripts|Htmls|Styles|Images)/', path):
                effective = '/g' + path
            if effective.startswith('/g/'):
                typed = self.game_asset_path(effective)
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


def _waybet_scheduler_loop():
    """本地方式投后台调度器。

    真实前端明确“会员登出后方式投会继续运行”，因此不能只依赖投注页轮询。
    仿真服务器用低频线程代替服务端后台服务；每次 tick 先结算到期注单，再评估
    所有启用方案。幂等键在 sim.run_waybet_engine 内按方案/游戏/期号控制。
    """
    while True:
        try:
            if sim and hasattr(sim, 'run_waybet_engine'):
                with sim._lock:
                    sim.settle_due_bets()
                    sim.run_waybet_engine(None)
        except Exception as e:
            try:
                print('waybet scheduler error: %r' % e)
            except Exception:
                pass
        time.sleep(2.0)


if __name__ == '__main__':
    print('mock server on http://0.0.0.0:%d  root=%s' % (PORT, ROOT))
    if sim and hasattr(sim, 'run_waybet_engine'):
        t = threading.Thread(target=_waybet_scheduler_loop, name='waybet-scheduler', daemon=True)
        t.start()
    ThreadingHTTPServer(('0.0.0.0', PORT), Handler).serve_forever()
