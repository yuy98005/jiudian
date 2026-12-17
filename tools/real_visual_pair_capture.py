#!/usr/bin/env python3
"""Single-scene visual evidence. Offline plan unless --execute is explicit."""
import argparse
import json
import math
import re
import sys
from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, quote, quote_plus, urlsplit

if __package__:
    from .real_site_lock import NAME_RE, RealSiteLock, RealSiteLockBusy
else:
    from real_site_lock import NAME_RE, RealSiteLock, RealSiteLockBusy

LINES = {
    "member": [f"f{i}.hy9635599andapple.com" for i in range(1, 9)],
    "agent": [f"b{i}.zjs7769535andapple.com" for i in range(1, 9)],
}
SCENES = {
    ("member", "pc", "2001"): ("draw",),
    ("member", "h5", "2001"): ("draw",),
    ("agent", "pc", "2001"): ("draw", "monitor"),
    ("agent", "pc", "2300"): ("monitor",),
    ("admin", "pc", "2001"): ("draw", "date"),
    ("admin", "pc", "2300"): ("monitor", "detail", "return"),
}
PATHS = {
    "draw": ["开奖结果"],
    "date": ["开奖结果", "开奖日期"],
    "monitor": ["即时注单"],
    "detail": ["即时注单", "注单详情"],
    "return": ["即时注单", "注单详情", "关闭"],
}


def resolve_line(end, line=None, index=None, hostname=None):
    if end == "admin":
        if line is not None or index is not None or not hostname or hostname.lower() in sum(LINES.values(), []):
            raise ValueError("admin hostname required")
        if not re.fullmatch(
                r"(?=.{1,253}$)(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63}", hostname):
            raise ValueError("admin hostname required")
        return None, hostname.lower()
    matches = [(i, host) for i, host in enumerate(LINES[end])
               if line in (None, host.split(".")[0]) and index in (None, i)
               and hostname in (None, host)]
    if len(matches) != 1:
        raise ValueError("missing or inconsistent line")
    return matches[0]


def read_env(path):
    env = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        key, sep, value = raw.strip().partition("=")
        if sep and not key.startswith("#"):
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            env[key.strip()] = value
    return env


def credentials(env, prefix, override):
    def first(*suffixes):
        return next((env[prefix+"_"+s] for s in suffixes if env.get(prefix+"_"+s)), "")
    account = override if override is not None else first("CUSTOM_ACCOUNT", "ORIGINAL_ACCOUNT", "ACCOUNT")
    password = first("CUSTOM_PASSWORD", "PASSWORD")
    if not account.strip() or not password:
        raise ValueError("credentials required")
    return account, password


def metadata(a, account):
    if a.scene not in SCENES.get((a.end, a.platform, a.game), ()):
        raise ValueError("unsupported scene")
    size = a.viewport or ("430x900" if a.platform == "h5" else "1650x950")
    if not re.fullmatch(r"[1-9]\d{0,4}[x×][1-9]\d{0,4}", size) or not math.isfinite(a.dpr) or a.dpr <= 0:
        raise ValueError("invalid viewport or DPR")
    w, h = map(int, re.split("[x×]", size))
    meta = dict(account=account, line_host=a.hostname, line_index=a.index, end=a.end,
                platform=a.platform, role_level="unknown", game=a.game, scene=a.scene,
                click_path=[a.game, *PATHS[a.scene]], viewport=dict(width=w, height=h),
                dpr=a.dpr, horizontal_scroll="unknown", crop_rule="viewport",
                handicap="unknown", period="unknown", market_status="unknown",
                empty_state="unknown", captured_at="unknown", result_status="planned")
    if a.platform == "h5":
        meta["layout"] = "Layout_1"
    return meta


KEYS = ("password", "passwd", "pwd", "token", "secret", "session", "sid", "sessionid",
        "cookie", "authorization", "otp", "otpkey", "safecode", "info", "entrycode", "jwt")
PARAM = re.compile(r"""(?i)(\b(?:[\w-]*?(?:password|passwd|secret|token)|pwd|session[-_]?id|session|sid|otp[-_]?key|otp|safe[-_]?code|info|entry[-_]?code|jwt)["']?\s*[:=]\s*)(?:"(?:\\.|[^"\\])*"|'[^']*'|[^&\s"'<>;,]+)""")
HEADER = re.compile(r"""(?i)(\b(?:authorization|cookie)["']?\s*[:=]\s*)[^\r\n]+""")
JWT = re.compile(r"(?<![\w-])[\w-]+\.[\w-]+\.[\w-]+(?![\w-])", re.ASCII)


class SafeStore:
    def __init__(self, root, env):
        self.root = root
        self.secrets = set()
        self.hosts = set(sum(LINES.values(), []))
        for key, value in env.items():
            if re.search("password|passwd|pwd|code|token|secret|otp|cookie|authorization|session", key, re.I):
                self.register(value)

    def register(self, value):
        if value:
            self.secrets.update((value, quote(value, safe=""), quote_plus(value)))

    def text(self, value):
        value = re.sub(r"/\(S\([^)]*\)\)/", "/(S(REDACTED))/", value, flags=re.I)
        for secret in sorted(self.secrets, key=len, reverse=True):
            value = value.replace(secret, "[redacted]")
        value = HEADER.sub(r"\1[redacted]", value)
        value = PARAM.sub(r"\1[redacted]", value)
        # Three opaque segments are ambiguous with DNS. Retain validated hosts.
        value = JWT.sub(lambda m: m[0] if m[0] in self.hosts else "[redacted]", value)
        return value

    def scrub(self, value, key=""):
        norm = re.sub("[^a-z0-9]", "", key.lower())
        if norm in KEYS or norm.endswith(("password", "passwd", "secret", "token", "otpkey")):
            return value if value in (None, "") else "[redacted]"
        if isinstance(value, dict):
            return {self.text(str(k)): self.scrub(v, str(k)) for k, v in value.items()}
        if isinstance(value, (list, tuple)):
            return [self.scrub(v) for v in value]
        return self.text(value) if isinstance(value, str) else value

    def dump(self, obj):
        return json.dumps(self.scrub(obj), ensure_ascii=False)

    def emit(self, **row):
        line = self.dump(row)
        with (self.root / "index.jsonl").open("a", encoding="utf-8") as fp:
            fp.write(line + "\n")

    def save_json(self, name, obj):
        if not NAME_RE.fullmatch(name):
            raise ValueError("unsafe filename")
        (self.root / (self.text(name) + ".json")).write_text(self.dump(obj), encoding="utf-8")

    def save_page(self, name, html, *, save_text=False):
        if save_text:
            (self.root / "page.txt").write_text(self.text(html), encoding="utf-8")
        self.emit(kind="page", name=name, html_saved=save_text)

    def save_response(self, response, phase, *, save_text=False):
        if save_text:
            body = response.text()
            try:
                clean = self.dump(json.loads(body))
            except json.JSONDecodeError:
                clean = self.text(body)
            (self.root / "body.txt").write_text(clean, encoding="utf-8")
        self.emit(kind="response", phase=phase, url=response.url, status=response.status,
                  method=response.request.method, resource_type=response.request.resource_type,
                  body_saved=save_text)

    def shot(self, page, logged_in):
        if not logged_in:
            raise RuntimeError("login required")
        masks = []
        for frame in page.frames:
            fields = frame.locator('input[type=password i], input[name=password i], input[name=SafeCode i]')
            if any(field.is_visible() for field in fields.all()):
                raise RuntimeError("credential field visible")
            masks.append(fields)
            visible = frame.locator("body").inner_text()
            if any(s in visible for s in self.secrets):
                raise RuntimeError("sensitive text visible")
        page.screenshot(path=str(self.root / "viewport.png"), full_page=False, mask=masks)


def login_url(browser, a, env, store, rec):
    if a.end == "admin":
        url = env["DAXIN_ADMIN_LOGIN_URL"]
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.netloc != a.hostname or not parts.path.endswith("/Member/Login"):
            raise ValueError("admin login URL mismatch")
        for key, values in parse_qs(parts.query).items():
            if key.lower() == "token":
                for value in values:
                    store.register(value)
        return url
    entry = browser.new_context(user_agent=rec.UA_MOBILE)
    try:
        page = entry.new_page()
        page.goto(rec.ENTRY, wait_until="domcontentloaded")
        page.locator('input[name="SafeCode"]').fill(env["DAXIN_ENTRY_CODE"])
        page.evaluate("document.querySelector('form').target='_self'")
        page.wait_for_timeout(1600)
        with page.expect_navigation(wait_until="domcontentloaded"):
            page.locator('input[type="submit"]').click()
        page.wait_for_timeout(2200)
        data = page.evaluate("() => ({token: window.token, urls: window.urls})")
        token = data["token"]
        group = "0" if a.end == "member" else "1"
        if not token or data["urls"][group][a.index] != a.hostname:
            raise RuntimeError("missing token or line changed")
        store.register(token)
        mobile = a.platform == "h5"
        path = "/H5/Member/Login" if mobile else "/Member/Login"
        return f"https://{a.hostname}{path}?Token={quote(token, safe='')}&device={int(mobile)}"
    finally:
        entry.close()


def navigate(page, a):
    if a.platform == "h5":
        page.wait_for_function("() => window.Vue?.instance?.games?.length")
        page.evaluate("""id => {const v=Vue.instance;
            v.change_game(v.games.find(g=>String(g.GameId)===id))}""", a.game)
        page.locator("#app.Layout_1").wait_for()
    else:
        page.locator(f'.item[domain*="GameId={a.game}"]:visible').first.click()
        page.wait_for_timeout(1500)
        page.locator('#nav a:visible').filter(has_text=PATHS[a.scene][0]).first.click()
    page.locator('iframe[name="ifr_main"]').wait_for()
    frame = page.frame(name="ifr_main")
    frame.wait_for_function("id => String(window.Global?.GameId)===id", arg=a.game)
    if a.platform == "h5":
        frame.evaluate("() => {Vue.instance.$router.push('/result')}")
        frame.wait_for_function("() => Vue.instance.$route.path==='/result'")
    elif a.scene in ("draw", "date"):
        frame.locator("#result").wait_for()
        if a.scene == "date":
            frame.locator('#result input[name="Date"]').click()
            frame.locator(".date_selector:visible").first.wait_for()
    else:
        frame.locator("#monitor").wait_for()
        if a.scene in ("detail", "return"):
            frame.locator(".fn-view-detail:visible").first.click()
            dialog = frame.locator(".layui-layer:visible").filter(has_text="注单列表").first
            dialog.wait_for()
            if a.scene == "return":
                dialog.locator(".layui-layer-close").click()
                dialog.wait_for(state="hidden")
    page.wait_for_timeout(2000)
    return frame.evaluate("""() => ({
        horizontal_scroll:window.scrollX,
        handicap:document.querySelector('select[name=handicapId] option:checked')?.textContent || 'unknown',
        period:document.querySelector('#PeriodId')?.innerText || 'unknown',
        empty_state:/暂无数据|没有记录|查无资料/.test(document.body.innerText) ? true : 'unknown'
    })""")


def logout(ctx, shell, store):
    if not shell:
        store.emit(kind="logout", reason="unknown_shell_base_or_game_only", skipped=True)
        return
    try:
        response = ctx.request.post(shell + "/Member/Logout", timeout=12000, max_redirects=0)
        store.emit(kind="logout", status=response.status)
    except Exception:
        store.emit(kind="logout", result="request_failed")


def capture(a, env, password, meta, store, start=None):
    if start is None:
        from playwright.sync_api import sync_playwright
        start = lambda: sync_playwright().start()
    if __package__:
        from . import real_evidence_capture as rec
    else:
        import real_evidence_capture as rec
    with ExitStack() as stack:
        pw = start()
        stack.callback(pw.stop)
        browser = pw.chromium.launch(headless=True)
        stack.callback(browser.close)
        url = login_url(browser, a, env, store, rec)
        mobile = a.platform == "h5"
        ctx = browser.new_context(user_agent=rec.UA_MOBILE if mobile else rec.UA_PC,
                                  viewport=meta["viewport"], device_scale_factor=meta["dpr"],
                                  is_mobile=mobile, has_touch=mobile)
        stack.callback(ctx.close)
        shell = None
        stack.callback(lambda: logout(ctx, shell, store))
        page = ctx.new_page()
        submitted = False

        def once(route):
            nonlocal submitted
            if submitted:
                return route.abort()
            submitted = True
            route.continue_()

        page.route("**/*DoLogin*", once)
        page.goto(url, wait_until="domcontentloaded")
        if urlsplit(page.url).netloc != a.hostname or urlsplit(page.url).scheme != "https":
            raise RuntimeError("unexpected login origin")
        page.locator('input[name="account"]').fill(meta["account"])
        page.locator('input[name="password"]').fill(password)
        page.wait_for_timeout(1600)
        page.locator("#btn_submit").click()
        state = rec.landing_state(page)
        parts = urlsplit(page.url)
        match = re.fullmatch(r"(/\(S\([^/()]+\)\))?/(?:H5/)?App/Index/?", parts.path, re.I)
        if not submitted or state != "shell" or parts.netloc != a.hostname or not match or parts.scheme != "https":
            raise RuntimeError("shell unconfirmed")
        shell = "https://" + a.hostname
        prefix = match[1] or page.evaluate("() => String(window.SID || '')")
        if prefix and re.fullmatch(r"/?\(S\([^/()]+\)\)", prefix):
            shell += "/" + prefix.lstrip("/")
            store.register(prefix.lstrip("/")[3:-2])
        page.on("response", lambda r: store.save_response(r, a.scene)
                if r.request.resource_type in ("xhr", "fetch") else None)
        meta.update(navigate(page, a))
        store.shot(page, logged_in=state == "shell")
        meta.update(captured_at=datetime.now(timezone.utc).isoformat(), result_status="captured")


def main(argv=None, *, root=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--end", required=True, choices=["member", "agent", "admin"])
    parser.add_argument("--platform", required=True, choices=["pc", "h5"])
    parser.add_argument("--secret-prefix", required=True)
    parser.add_argument("--secret-file", "--env-file", type=Path, default=Path("/opt/ops/secrets/daxin.env"))
    parser.add_argument("--account")
    parser.add_argument("--line")
    parser.add_argument("--index", "--line-index", type=int)
    parser.add_argument("--hostname", "--line-host")
    parser.add_argument("--viewport")
    parser.add_argument("--dpr", type=float, default=1)
    parser.add_argument("--game", required=True)
    parser.add_argument("--scene", required=True, choices=PATHS)
    parser.add_argument("--sensitive-module")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--execute", action="store_true")
    a = parser.parse_args(argv)
    try:
        a.index, a.hostname = resolve_line(a.end, a.line, a.index, a.hostname)
        if not re.fullmatch("[A-Za-z_][A-Za-z0-9_]*", a.secret_prefix):
            raise ValueError("invalid prefix")
        env = read_env(a.secret_file)
        account, password = credentials(env, a.secret_prefix, a.account)
        if a.end == "member" and not NAME_RE.fullmatch(account):
            raise ValueError("invalid member lock")
        meta = metadata(a, account)
        store = SafeStore(a.out, env)
        store.hosts.add(a.hostname)
        if not a.execute:
            print(store.dump(meta))
            return 0
        if not a.out:
            raise ValueError("output required")
        scope = {"account": account} if a.end == "member" else {"end": a.end}
        lock = RealSiteLock("RIZ-1307", root=root, sensitive_module=a.sensitive_module, **scope)
        if not lock.acquire():
            raise RealSiteLockBusy()
        try:
            a.out.mkdir(parents=True, exist_ok=False)
            meta["result_status"] = "failed"
            try:
                capture(a, env, password, meta, store)
            finally:
                store.save_json("metadata", meta)
        finally:
            lock.release()
        return 0
    except RealSiteLockBusy:
        print("Real site lock busy", file=sys.stderr)
        return 3
    except Exception:
        print("Invalid configuration or capture failed. No retry.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
