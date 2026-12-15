"""One-shot PC login probe for RIZ-1337, starting on a loaded login page.

The caller supplies a fresh, dedicated context with service workers blocked
and with tracing, HAR, video and debug logging disabled.
This is the login-phase boundary, not an entry, logout or game capture runner.
"""

import json
import re
from urllib.parse import urlsplit

from playwright.sync_api import Error


ROUTES = {
    "/Member/GetLoginNonce": "nonce",
    "/Member/DoLogin": "login",
    "/Member/GetAgreement": "agreement",
    "/App/Index": "shell",
    "/Member/AcceptAgreement": "agreement-write",
    "/Bet/DoBet": "bet-write",
    "/Games/SetMemberGameSort": "settings-write",
    "/H5/Member/DoLogin": "h5-login",
}
PREFIX = r"/\(S\([a-zA-Z0-9_-]+\)\)"


def address(url):
    try:
        parts = urlsplit(url)
        if (parts.username is not None or not parts.hostname or
                (parts.scheme != "https" and not
                 (parts.scheme == "http" and parts.hostname == "127.0.0.1"))):
            return None, ""
        return (parts.scheme, parts.netloc), parts.path
    except ValueError:
        return None, ""


class LoginProbe:
    def __init__(self, page, *, install_route=True):
        self.page = page
        self.origin, path = address(page.url)
        match = re.fullmatch(f"({PREFIX})/Member/Login", path)
        if not self.origin or not match:
            raise ValueError("expected an already loaded PC login page with a session prefix")
        self.prefix = match[1]
        self.stage = "idle"
        self._rows = []
        self._landing = None
        self._result = "incomplete"
        self.authenticated = False
        if install_route:
            page.context.route("**/*", self._intercept)

    def _label(self, path):
        return ROUTES.get(re.sub(f"^{PREFIX}", "", path), "other")

    def _intercept(self, route):
        request = route.request
        origin, path = address(request.url)
        label = self._label(path)
        row = {
            "stage": self.stage,
            "route": label,
            "method": request.method if request.method in ("GET", "POST", "HEAD") else "other",
            "resource": request.resource_type if request.resource_type in ("xhr", "fetch", "document") else "other",
        }
        self._rows.append(row)
        suffix = path[len(self.prefix):] if path.startswith(self.prefix + "/") else ""
        if origin != self.origin:
            reason = "other-origin"
        elif not suffix:
            reason = "wrong-prefix"
        elif request.method != "GET":
            reason = "wrong-method"
        else:
            try:
                main_frame = request.frame == self.page.main_frame
            except Error:
                main_frame = False
            if not main_frame:
                reason = "other-frame"
            elif self.stage == "nonce" and label == "nonce" and request.resource_type == "xhr":
                return self._exchange(route, row, "submit")
            elif self.stage == "submit" and label == "login" and request.resource_type == "xhr":
                return self._exchange(route, row, "next-hop")
            elif (self.stage == "next-hop" and label in ("agreement", "shell") and
                  request.is_navigation_request()):
                return self._exchange(route, row, "landed")
            else:
                reason = "not-allowlisted"
        row["decision"] = reason
        route.abort()

    def _exchange(self, route, row, next_stage):
        # Fetch only this admitted request; redirect follow-up must never escape the guard.
        self.stage = "sealed"
        response = None
        try:
            response = route.fetch(max_redirects=0, timeout=5000)
            row["status"] = response.status
            if not response.ok:
                row["decision"] = "redirect-blocked" if 300 <= response.status < 400 else "http-rejected"
                route.abort()
                return
            if next_stage != "landed":
                payload = response.json()
                accepted = isinstance(payload, dict) and type(payload.get("Status")) is int and payload["Status"] == 1
                if next_stage == "submit":
                    accepted = accepted and isinstance(payload.get("Data"), str) and bool(payload["Data"])
                if not accepted:
                    row["decision"] = "application-rejected"
                    route.abort()
                    return
                if next_stage == "next-hop":
                    self.authenticated = True
            route.fulfill(response=response)
            row["decision"] = "allowed"
            self.stage = next_stage
            if next_stage == "landed":
                self._landing = row["route"]
        except (Error, ValueError):
            row["decision"] = "exchange-failed"
            route.abort()
        finally:
            if response is not None:
                response.dispose()

    def submit_once(self, timeout=12000):
        if self.stage != "idle":
            raise ValueError("probe already used")
        try:
            if self.page.locator(".captchaContent:visible").first.is_visible():
                self._result = "captcha-stop"
                return self._result
            self.stage = "nonce"
            self.page.locator("#btn_submit").click(timeout=timeout)
            self.page.wait_for_url(
                lambda url: address(url)[0] == self.origin and address(url)[1] in (
                    self.prefix + "/Member/GetAgreement", self.prefix + "/App/Index"),
                wait_until="domcontentloaded",
                timeout=timeout,
            )
            if self.stage == "landed" and self._landing == self._label(address(self.page.url)[1]):
                self._result = {"agreement": "agreement-stop", "shell": "shell-document"}[self._landing]
        except Error:
            # Playwright errors can include credentials, URLs and locator logs.
            pass
        finally:
            self.stage = "sealed"
        return self._result

    def save(self, path):
        """Persist only fixed classifications and numeric HTTP statuses."""
        with path.open("x", encoding="utf-8") as output:
            json.dump({"result": self._result, "requests": self._rows}, output, indent=2)
            output.write("\n")
