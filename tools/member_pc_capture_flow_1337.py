"""One-session, read-only PC refresh observer. No standalone live entrypoint."""

import json
import re
from collections import Counter
from time import monotonic
from urllib.parse import parse_qs, urldefrag, urlencode, urljoin, urlsplit

from playwright.sync_api import Error

from member_pc_capture_guard_1337 import PREFIX, LoginProbe, address


TARGETS = (2002, 2102)
GAMES = {"2001", "2002", "2003", "2102", "2103", "2202", "2203", "2300", "2301"}
FRAGMENTS = {"!", "!bet", "!liangm", "!1to10", "!zhengh", "!1to5"}
CAPTCHA = ".captchaContent:visible, #captcha:visible, iframe[src*='captcha']:visible"
REDIRECT = "/Company/RedirectToGame"
INDEXES = {"/App/Index", "/g/App/Index"}
RESULTS = {"/App/GetLatestDrawResult", "/g/App/GetLatestDrawResult", "/App/Status", "/g/App/Status"}
SHELL_READS = {"/Notice/GetLatestNotices", "/Notice/GetUpdateData"}
GAME_READS = RESULTS | {"/Bet/GetBetData", "/Member/MemberInfo"}
ASSET = re.compile(
    r"/(?:(?:e|g)/)?(?:Scripts|Styles|Images|Htmls)/"
    r"(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_.-]+\.(?:js|css|gif|png|svg|jpg|jpeg|woff2?|ttf|html)"
)


def split(url):
    origin, path = address(url)
    match = re.match(f"^{PREFIX}(?=/)", path)
    return origin, match[0] if match else "", path[match.end():] if match else path


def game_query(url):
    values = parse_qs(urlsplit(url).query, keep_blank_values=True).get("GameId", [])
    return int(values[0]) if len(values) == 1 and values[0] in GAMES else None


def url_state(url):
    _, _, path = split(url)
    frag = urlsplit(url).fragment.partition("?")[0]
    return {
        "route": path if path in INDEXES else "other",
        "query_game": game_query(url),
        "fragment": frag if frag in FRAGMENTS else ("other" if frag else None),
    }


class Stop(Exception):
    """Fixed internal outcome; never wrap a browser exception."""


class Capture:
    def __init__(self, browser, entry, member_origin, game_origins, *, timeout=8000, pause_ms=1500):
        self.entry = entry
        self.entry_origin, entry_path = address(entry)
        self.member = self._origin(member_origin)
        self.games = {self._origin(item) for item in game_origins}
        if not self.entry_origin or entry_path != "/" or not self.games:
            raise ValueError("invalid capture endpoints")
        self.timeout = timeout
        self.pause_ms = pause_ms
        self.phase = "entry"
        self.once = set()
        self.counts = Counter()
        self.probe = None
        self.game_url = None
        self.game_session = None
        self.expected = 2001
        self.stop_reason = None
        self.logout = "not-authenticated"
        self.context = browser.new_context(viewport={"width": 1450, "height": 930},
                                           service_workers="block", accept_downloads=False)
        self.page = self.context.new_page()
        self.page.set_default_timeout(timeout)
        self.context.route("**/*", self._route)
        self.context.route_web_socket("**/*", lambda socket: socket.close())

    @staticmethod
    def _origin(value):
        origin, path = address(value)
        if not origin or path or urlsplit(value).query or urlsplit(value).fragment:
            raise ValueError("expected an exact origin")
        return origin

    def _route(self, route):
        req = route.request
        origin, prefix, path = split(req.url)
        try:
            frame = req.frame
            main = frame == self.page.main_frame
            child = frame.parent_frame == self.page.main_frame and frame.name in ("ifr_main", "ifr_result")
            parent = frame.parent_frame
            game = child or (parent is not None and parent.name == "ifr_main" and
                             parent.parent_frame == self.page.main_frame)
        except Error:
            main = child = game = False
        doc = req.is_navigation_request() and req.resource_type == "document"
        get = req.method == "GET"
        session = self.probe.prefix if self.probe else None
        landed = self.probe and self.probe._landing == "shell"

        if main and doc and origin == self.entry_origin and not prefix:
            if self.phase == "entry" and get and path == "/":
                return self._single(route, "entry")
            if self.phase == "speed" and req.method == "POST" and path == "/App/TestSpeed":
                return self._single(route, "entry-submit")
        if self.phase == "bootstrap" and main and doc and get and origin == self.member and path == "/Member/Login":
            return self._single(route, "login-page-sid" if prefix else "login-page",
                                redirect=None if prefix else self._login_redirect)
        if self.phase == "logout" and main and req.method == "POST" and req.resource_type == "fetch":
            if origin == self.member and prefix == session and path == "/Member/Logout":
                return self._single(route, "shell-logout")
        if self.phase == "login" and self.probe and origin == self.member and prefix == session:
            if path in ("/Member/GetLoginNonce", "/Member/DoLogin", "/Member/GetAgreement", "/App/Index"):
                return self.probe._intercept(route)

        if landed and not self.stop_reason and self.phase in ("login", "observe", "reload"):
            if main and doc and get and origin == self.member and prefix == session and path == "/App/Index":
                if self.phase == "reload":
                    return self._single(route, "shell-reload")
            if main and doc and path == "/Member/Login":
                self.stop_reason = "session-unavailable"
            if game and doc and get:
                if child and frame.name == "ifr_main":
                    if origin == self.member and prefix in ("", session) and path.rstrip("/") == REDIRECT:
                        gid = game_query(req.url)
                        if gid and (self.expected is None or gid == self.expected) and self.game_url is None:
                            return self._single(route, "game-dispatch", redirect=self._game_redirect)
                    if urldefrag(req.url).url == self.game_url and origin in self.games and path in INDEXES:
                        if prefix or path == "/g/App/Index":
                            self.game_session = (origin, prefix)
                        return self._single(route, "game-index-sid" if prefix else "game-index",
                                            redirect=None if prefix or path == "/g/App/Index" else self._game_redirect)
                if self.game_session == (origin, prefix) and path in RESULTS:
                    return self._exchange(route, "game-result-document")
            if get and req.resource_type == "xhr":
                if main and (origin, prefix) == (self.member, session) and path in SHELL_READS:
                    return self._exchange(route, "shell-read")
                if game and self.game_session == (origin, prefix) and path.removeprefix("/g") in GAME_READS:
                    return self._exchange(route, "game-read")
        if (get and not prefix and ASSET.fullmatch(path) and
                req.resource_type in ("script", "stylesheet", "image", "font", "xhr") and
                ((main and origin in {self.entry_origin, self.member}) or
                 (game and self.game_session and origin == self.game_session[0])) and
                self.phase not in ("logout", "closed")):
            return self._exchange(route, "asset")
        self.counts["blocked"] += 1
        if doc and path in INDEXES:
            self.counts["blocked-index-" + ("main" if main else "game" if game else "other-frame")] += 1
        route.abort()

    def _single(self, route, label, redirect=None):
        if label in self.once:
            self.counts["blocked"] += 1
            route.abort()
            return
        self.once.add(label)
        return self._exchange(route, label, redirect)

    def _login_redirect(self, source, target):
        return (split(target)[0] == self.member and bool(split(target)[1]) and
                split(target)[2] == "/Member/Login")

    def _game_redirect(self, source, target):
        origin, prefix, path = split(target)
        if origin not in self.games or path not in INDEXES:
            return False
        if split(source)[2].rstrip("/") != REDIRECT:
            if origin != split(source)[0] or not prefix:
                return False
        elif path == "/g/App/Index" and game_query(target) != game_query(source):
            return False
        self.game_url = urldefrag(target).url
        return True

    def _exchange(self, route, label, redirect=None):
        self.counts[label + "-sent"] += 1
        response = None
        try:
            response = route.fetch(max_redirects=0, timeout=self.timeout)
            if response.ok:
                if label == "shell-logout":
                    data = response.json()
                    self.logout = ("confirmed" if isinstance(data, dict) and
                                   type(data.get("Status")) is int and data["Status"] == 1 else "unconfirmed")
                route.fulfill(response=response)
                return
            if response.status in (301, 302, 303, 307, 308):
                source = route.request.url
                location = response.headers.get("location")
                target = urljoin(source, location) if location else ""
                if target and redirect and redirect(source, target):
                    self.counts[label + "-validated-redirect"] += 1
                    # A browser-followed 3xx bypasses Playwright routing on subsequent hops.
                    # Replace the transitional document so each hop re-enters the guard.
                    literal = json.dumps(target).replace("<", "\\u003c")
                    route.fulfill(content_type="text/html",
                                  body=f"<!doctype html><script>location.replace({literal})</script>")
                    return
                if label in ("shell-read", "game-read", "shell-reload", "game-index", "game-index-sid",
                             "game-dispatch", "game-result-document"):
                    self.stop_reason = ("session-unavailable" if split(target)[2] in ("/", "/Member/Login")
                                        else "redirect-rejected")
            if response.status in (401, 403) and label != "asset":
                self.stop_reason = "session-unavailable"
        except (Error, ValueError):
            pass
        finally:
            if response is not None:
                response.dispose()
        self.counts[label + "-rejected"] += 1
        route.abort()

    def _step(self, expected, *, reload=False):
        self.expected = expected
        self.game_url = self.game_session = None
        self.once.difference_update(("game-dispatch", "game-index", "game-index-sid", "shell-reload"))
        self.phase = "reload" if reload else "observe"

    def _snapshot(self, expected=None):
        active = self.page.locator("#lottery_list .item.active[domain]")
        active.first.wait_for(state="attached")
        ids = active.evaluate_all("(items) => items.map(item => item.id)")
        if len(ids) != 1 or ids[0] not in GAMES or (expected is not None and int(ids[0]) != expected):
            raise Stop("active-game-mismatch")
        gid = int(ids[0])
        # The main game can be on a different origin; inspect through its own frame.
        end = monotonic() + self.timeout / 1000
        while monotonic() < end:
            if self.stop_reason:
                raise Stop(self.stop_reason)
            iframe = self.page.frame(name="ifr_main")
            if iframe and self.game_session and urldefrag(iframe.url).url == self.game_url:
                try:
                    if iframe.evaluate("""gid => Number(window.Global?.GameId) === gid &&
                        Array.from(document.querySelectorAll('#bet .item'))
                            .some(item => item.getClientRects().length > 0)""", gid):
                        frame_url = url_state(iframe.url)
                        break
                except Error:
                    pass  # The frame can replace its execution context during navigation.
            self.page.wait_for_timeout(100)
        else:
            raise Stop("game-frame-incomplete")
        shell_url = url_state(self.page.url)
        nav = self.page.evaluate("performance.getEntriesByType('navigation')[0]?.type")
        if (frame_url["route"] not in INDEXES or
                frame_url["query_game"] not in (None, gid) or shell_url["route"] != "/App/Index" or
                nav not in ("navigate", "reload")):
            raise Stop("invalid-observation")
        return {"active_game": gid, "iframe_game": gid, "shell_url": shell_url,
                "iframe_url": frame_url, "top_navigation": nav}

    def _switch(self, gid):
        self._pause()
        self._step(gid)
        self.page.locator(f'#lottery_list .item[domain][id="{gid}"]').click()
        return self._snapshot(gid)

    def _login(self, safe_code, account, password):
        self.page.goto(self.entry, wait_until="domcontentloaded")
        if self.page.locator(CAPTCHA).first.is_visible():
            raise Stop("captcha-stop")
        form = self.page.locator('form[action="/App/TestSpeed"]')
        form.locator('[name="SafeCode"]').fill(safe_code)
        form.evaluate("form => { form.target = '_self'; }")
        self.phase = "speed"
        form.locator('[type="submit"]').click()
        self.page.wait_for_url(lambda url: address(url) == (self.entry_origin, "/App/TestSpeed"))
        if self.page.locator(CAPTCHA).first.is_visible():
            raise Stop("captcha-stop")
        member_line = self.page.evaluate("host => Array.isArray(window.urls?.['0']) && "
                                         "window.urls['0'].includes(host) ? window.token : null", self.member[1])
        if not isinstance(member_line, str) or not member_line:
            raise Stop("member-line-unavailable")
        self.phase = "bootstrap"
        self.page.goto(f"{self.member[0]}://{self.member[1]}/Member/Login?" +
                       urlencode({"Token": member_line, "device": 0}), wait_until="domcontentloaded")
        self.page.wait_for_url(lambda url: split(url)[0] == self.member and bool(split(url)[1]) and
                               split(url)[2] == "/Member/Login")
        self.probe = LoginProbe(self.page, install_route=False)
        if self.page.locator(CAPTCHA).first.is_visible():
            raise Stop("captcha-stop")
        self.page.locator('input[name="account"]').fill(account)
        self.page.locator('input[name="password"]').fill(password)
        self._pause()
        self.phase = "login"
        result = self.probe.submit_once(self.timeout)
        if result != "shell-document":
            raise Stop("captcha-stop" if self.page.locator(CAPTCHA).first.is_visible() else result)
        self.phase = "observe"

    def _pause(self):
        if self.pause_ms:
            self.page.wait_for_timeout(self.pause_ms)
        if self.stop_reason:
            raise Stop(self.stop_reason)

    def _cleanup(self):
        if not self.probe or not self.probe.authenticated:
            return
        self.logout = "unconfirmed"
        if self.page.is_closed() or address(self.page.url)[0] != self.member:
            return
        self.phase = "logout"
        try:
            self.page.evaluate("path => fetch(path, {method:'POST'}).then(() => null)",
                               self.probe.prefix + "/Member/Logout")
        except Error:
            pass

    def run(self, safe_code, account, password):
        result = {"outcome": "incomplete", "checks": []}
        try:
            self._login(safe_code, account, password)
            start = self._snapshot(2001)
            for gid in TARGETS:
                if start["active_game"] != 2001:
                    start = self._switch(2001)
                row = {"target_game": gid, "default": start}
                result["checks"].append(row)
                row["switched"] = self._switch(gid)
                self._pause()
                self._step(None, reload=True)
                response = self.page.reload(wait_until="domcontentloaded")
                if not response or not response.ok:
                    raise Stop("reload-failed")
                start = row["reloaded"] = self._snapshot()
                if start["top_navigation"] != "reload":
                    raise Stop("not-top-level-reload")
            result["outcome"] = "captured"
        except Stop as exc:
            result["outcome"] = str(exc)
        except Error:
            result["outcome"] = self.stop_reason or "browser-step-incomplete"
        finally:
            try:
                self._cleanup()
            finally:
                self.phase = "closed"
                self.context.close()
        result["shell_logout"] = self.logout
        if result["outcome"] == "captured" and self.logout != "confirmed":
            result["outcome"] = "logout-unconfirmed"
        result["requests"] = dict(sorted(self.counts.items()))
        return result


def save(result, path):
    with path.open("x", encoding="utf-8") as output:
        json.dump(result, output, indent=2)
        output.write("\n")
