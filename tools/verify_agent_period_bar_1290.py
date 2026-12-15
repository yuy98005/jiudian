#!/usr/bin/env python3
"""Check the real sim period iframe with synthetic agent roles on a private loopback."""
import argparse
import importlib.util
import json
import os
import secrets
import sys
import tempfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import Error, TimeoutError, expect, sync_playwright

ROLES = (
    ("primary-agent", 900001, 2, True),
    ("secondary-agent", 900002, 3, True),
    ("restricted-operator", 900003, 2, False),
)
STATES = (("open", False), ("fast-closed", True), ("reopened", False))


def error_kind(exc):
    if isinstance(exc, TimeoutError):
        return "timeout"
    if isinstance(exc, Error):
        message = str(exc).lower()
        for text, kind in (
            ("execution context was destroyed", "navigation-interrupted"),
            ("frame was detached", "frame-detached"),
            ("cannot find context", "context-unavailable"),
            ("target page, context or browser has been closed", "target-closed"),
        ):
            if text in message:
                return kind
        return "playwright-error"
    if isinstance(exc, AssertionError):
        return "assertion"
    return "unexpected-error"


def fixture(source, work):
    state, bets = work / "state.json", work / "bets.json"
    state.write_text("{}")
    bets.write_text("[]")
    os.environ.update(
        DAXIN_STATE_FILE=str(state), DAXIN_BETS_FILE=str(bets),
        DAXIN_STATE_ISOLATION_DIR=str(work), DAXIN_ISOLATE_STATE="1",
        DAXIN_SESSION_BRIDGE_SECRET=secrets.token_hex(32),
        DAXIN_GO_CONTROL_SYNC="0", DAXIN_GO_ODDS_SYNC="0",
        DAXIN_GO_MARKET_CONTROL_SYNC="0",
    )
    sys.path.insert(0, str(source / "shared"))
    import entry_security
    import sim

    start = sim.period_info(ts=1797415200, game_id=2001)["period_start"] + 5
    sim._save_json(str(state), {
        "open": True,
        "agent_accounts": [
            {"MemberId": 900001, "Account": "period-qa-primary", "MemberLevel": 2},
            {"MemberId": 900002, "Account": "period-qa-secondary", "MemberLevel": 3,
             "ParentId": 900001, "ReturnWaterDone": True, "OtpDone": True, "CustomDone": True},
            # Sim uses this sentinel ID to determine whether to append built-in account seed rows.
            {"MemberId": 4327489, "Account": "period-qa-sentinel", "MemberLevel": 11},
        ],
        "operators": [{"MemberId": 900003, "Account": "period-qa-operator",
                       "MemberLevel": 2, "GroupId": 900001}],
        "operator_seed_version": sim._OPERATOR_SEED_VERSION,
        "operator_groups": [{"GroupId": 900001, "PrivilegeId": [44]}],
        "operator_group_seed_version": sim._OPERATOR_GROUP_SEED_VERSION,
        "time_freeze_by_game": {"2001": start},
        "fast_closed": {"2001": False},
    })
    tokens = {role: entry_security.issue_member_session(mid, sim.session_create(mid, "agent"))
              for role, mid, _, _ in ROLES}
    return sim, state, bets, tokens


def server(source):
    spec = importlib.util.spec_from_file_location("agent_sim", source / "daxin-agent/server.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    class QuietReadOnlyHandler(module.Handler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            self.server.post_count += 1
            self.send_error(405)

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), QuietReadOnlyHandler)
    httpd.post_count = 0
    return httpd


def check_role(browser, base, token, sim, state, role, level, monitoring, out, result):
    data = result["roles"][role] = {
        "stage": "shell", "states": [], "non_read_requests_attempted": 0,
    }
    with browser.new_context(viewport={"width": 1440, "height": 900},
                             service_workers="block") as context:
        context.add_cookies([{"name": "daxin_agent_memberid", "value": token,
                              "url": base, "httpOnly": True}])

        def guard(route):
            req = route.request
            if req.method not in ("GET", "HEAD"):
                data["non_read_requests_attempted"] += 1
                route.abort()
            elif req.url.startswith(base + "/"):
                route.continue_()
            else:
                route.abort()

        context.route("**/*", guard)
        page = context.new_page()
        page.set_default_timeout(10000)
        page.clock.install()

        def from_period_frame(response):
            request = response.request
            if request.method != "GET" or not urlsplit(response.url).path.endswith("/App/GetStatus"):
                return False
            bar = request.frame
            url = urlsplit(bar.url)
            return (bar.name == "ifr_period_status" and url.path == "/g/App/Status"
                    and parse_qs(url.query).get("GameId") == ["2001"])

        def set_fast_closed(closed):
            seed = json.loads(state.read_text())
            seed["fast_closed"]["2001"] = closed
            sim._save_json(str(state), seed)

        # The shell mounts the game-specific bar itself; a second reload can interrupt DOM checks.
        set_fast_closed(False)
        with page.expect_response(from_period_frame, timeout=10000) as pending:
            page.goto(base + "/App/Index")
        initial = pending.value
        page.wait_for_function("""() => {
            const g = document.querySelector('#lottery_list .item.active[gameid="2001"][SessionID]');
            return !!g && document.querySelector('#ifr_main').contentWindow.location.pathname === '/g/App/Index';
        }""")
        actual = page.evaluate("() => [Global.Level, Global.Privileges.MonitoringUpdate]")
        data["shell"] = {"level": actual[0], "monitoring_update": actual[1]}
        assert actual == [level, monitoring], "unexpected shell role/privilege"
        data["stage"] = "period-frame"
        frame = initial.request.frame
        assert frame == page.frame(name="ifr_period_status"), "wrong iframe"
        expect(frame.locator("#period_status[use='PeriodStatus/view']")).to_be_visible()

        for index, (name, closed) in enumerate(STATES):
            data.update(state=name, stage="poll")
            if index == 0:
                response = initial
            else:
                set_fast_closed(closed)
                with page.expect_response(from_period_frame, timeout=10000) as pending:
                    page.clock.fast_forward(61000)
                response = pending.value
            assert response.request.frame == frame, "period iframe changed"
            readback = response.json()
            period = sim.period_info(game_id=2001)
            row = {"state": name, "http": response.status, "status": readback["Status"],
                   "fast_closed": readback["Data"]["IsGameFastClosed"],
                   "period": period["period_no"], "natural_close": period["is_closed"]}
            data["states"].append(row)
            assert response.status == 200 and row["status"] == 1 and row["fast_closed"] is closed
            assert not row["natural_close"] and row["period"] == result["frozen_period"]
            data["stage"] = "member-count"
            expect(frame.locator("#member-online-count")).to_have_text(
                str(readback["Data"]["MemberCount"]))
            data["stage"] = "controls"
            row["controls"] = {
                button: {"nodes": frame.locator("#" + button).count(),
                         "visible": frame.locator("#" + button).is_visible()}
                for button in ("quickopen", "quickclose")
            }
            data["stage"] = "screenshot"
            screenshot = f"{role}-{name}.png"
            page.locator("#ifr_period_status").screenshot(path=str(out / screenshot))
            row["screenshot"] = screenshot
            assert all(not c["nodes"] and not c["visible"] for c in row["controls"].values())
        data["stage"] = "read-only"
        assert not data["non_read_requests_attempted"], "browser attempted a non-read request"
        data.pop("state")
        data["stage"] = "passed"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path, help="exported committed source")
    parser.add_argument("--out", required=True, type=Path, help="existing private evidence directory")
    args = parser.parse_args()
    source, out = args.source.resolve(), args.out.resolve()
    result = {"game": 2001, "read_only": True, "roles": {}}
    with tempfile.TemporaryDirectory(prefix="agent-period-1290-") as directory:
        work = Path(directory)
        sim, state, bets, tokens = fixture(source, work)
        result["frozen_period"] = sim.period_info(game_id=2001)["period_no"]
        with server(source) as httpd:
            worker = threading.Thread(target=httpd.serve_forever)
            worker.start()
            try:
                base = f"http://127.0.0.1:{httpd.server_port}"
                with sync_playwright() as pw, pw.chromium.launch(args=["--no-sandbox"]) as browser:
                    for role, _, level, monitoring in ROLES:
                        try:
                            check_role(browser, base, tokens[role], sim, state, role,
                                       level, monitoring, out, result)
                        except Exception as exc:
                            result["roles"][role]["error"] = error_kind(exc)
            finally:
                httpd.shutdown()
                worker.join()
        result["server_post_requests"] = httpd.post_count
        result["bets_file_unchanged"] = bets.read_text() == "[]"
    result["fixture_removed"] = not work.exists()
    result["passed"] = (all(result["roles"].get(role, {}).get("stage") == "passed"
                            for role, *_ in ROLES) and not result["server_post_requests"]
                        and result["bets_file_unchanged"] and result["fixture_removed"])
    summary = json.dumps(result, indent=2) + "\n"
    (out / "result.json").write_text(summary)
    print(summary)
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
