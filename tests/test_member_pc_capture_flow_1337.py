"""Exercise the whole driver with a fixed member sim and temporary test data."""

import argparse
import importlib.util
import json
import os
import re
import shutil
import sys
from collections import Counter
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import parse_qs, urlsplit

from cryptography.hazmat.primitives.asymmetric import rsa
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from member_pc_capture_flow_1337 import Capture, save, split


SID = "(S(fixturePrivate1337))"
MARKER = "privateCaptureFixture1337"
FORBIDDEN = {"/Member/AcceptAgreement", "/Bet/DoBet", "/Games/SetMemberGameSort", "/g/Member/Logout"}


def exercise(root, temp, out):
    state, bets = (temp / f"{name}.json" for name in ("state", "bets"))
    for file in (state, bets):
        shutil.copyfile(root / "shared" / f"{file.stem}.seed.json", file)
    os.environ.update(DAXIN_STATE_FILE=str(state), DAXIN_BETS_FILE=str(bets), DAXIN_ENTRY_SAFE_CODE="x")
    spec = importlib.util.spec_from_file_location("member_sim", root / "daxin-member/server.py")
    member = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(member)
    assert member.sim
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    member.sim._RSA_PRIV = key
    modulus = format(key.public_key().public_numbers().n, "x")
    app = (Path(member.ROOT) / "Scripts/app.js").read_text()
    app, count = re.subn(r"(?i)[0-9a-f]{512}", modulus, app)
    assert count == 1
    module = (Path(member.ROOT) / "Scripts/module.js").read_text()
    assert 'SESSIONID+"/Member/GetAgreement"' in module
    seen = Counter()
    world = {"case": ""}

    class Fixture(member.Handler):
        @property
        def CSP(self):
            # Allow just the second loopback origin to model the real iframe split.
            return re.sub(r"(frame-src|child-src|frame-ancestors) 'self'",
                          rf"\1 'self' {base} {game_origin}", member.Handler.CSP)

        def log_message(self, *_):
            pass

        def reply(self, data, content_type):
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.end_headers()
            self.wfile.write(data.encode())

        def redirect(self, target):
            self.send_response(302)
            self.send_header("Location", target)
            self.end_headers()

        def render_entry_dynamic_html(self, rel, data):
            rendered = super().render_entry_dynamic_html(rel, data)
            if rel in ("_pages/login.html", "_pages/index.html"):
                rendered = re.sub(rb"\(S\([A-Za-z0-9_-]+\)\)", SID.encode(), rendered)
            if rel == "_pages/login.html" and world["case"] == "captcha":
                rendered = rendered.replace(b"captchaContent hide", b"captchaContent")
            if rel == "_pages/index.html":
                rendered += b"""<script>
                  fetch('/Member/AcceptAgreement').catch(() => {});
                  fetch('/Bet/DoBet',{method:'POST'}).catch(() => {});
                  fetch('/Games/SetMemberGameSort').catch(() => {});
                  fetch('/g/Member/Logout',{method:'POST'}).catch(() => {});
                </script>"""
            return rendered

        def route(self, method):
            _, prefix, path = split("http://127.0.0.1" + self.path)
            seen[method, path.rstrip("/") or "/"] += 1
            if method == "GET" and path == "/Member/Login" and not prefix:
                return self.redirect(f"/{SID}{self.path}")
            if method == "GET" and path == "/Member/GetLoginNonce":
                return self.reply(json.dumps({"Status": 1, "Data": MARKER}), "application/json")
            if method == "GET" and path == "/Scripts/app.js" and not prefix:
                return self.reply(app, "text/javascript")
            if method == "GET" and path == "/Scripts/module.js" and world["case"] != "agreement":
                # Model the already-initialized shell landing absent from the stock sim.
                return self.reply(module.replace('SESSIONID+"/Member/GetAgreement"',
                                                 'SESSIONID+"/App/Index"'), "text/javascript")
            if method == "GET" and path.rstrip("/") == "/Company/RedirectToGame":
                gid = parse_qs(urlsplit(self.path).query).get("GameId", [""])[0]
                if gid == "2102" and world["case"] == "bad-redirect":
                    return self.redirect(f"/{SID}/Member/AcceptAgreement?Token={MARKER}")
                if gid == "2102":
                    return self.redirect(f"{game_origin}/App/Index?GameId=2102&Token={MARKER}")
                return self.redirect(f"/(S(mock))/g/App/Index?GameId={gid}")
            if self.server is game_server and method == "GET" and path == "/App/Index":
                if not prefix:
                    return self.redirect(f"/(S(mock))/g/App/Index?GameId=2102&Token={MARKER}")
            if method == "POST" and path == "/Member/Logout":
                sid, mid = self.current_session_id(), self.current_auth_member()
                super().route(method)
                world["revoked"] = bool(sid and mid and not member.sim.session_active(sid, mid))
                return
            return super().route(method)

    servers = [ThreadingHTTPServer(("127.0.0.1", 0), Fixture) for _ in range(2)]
    shell_server, game_server = servers
    base, game_origin = (f"http://127.0.0.1:{srv.server_port}" for srv in servers)
    threads = [Thread(target=srv.serve_forever, daemon=True) for srv in servers]
    for thread in threads:
        thread.start()
    evidence = {"scope": "disposable loopback member sim", "cases": {}}
    try:
        with sync_playwright() as p, p.chromium.launch() as browser:
            evidence["chromium"] = browser.version
            for case, expected in (
                ("complete", "captured"),
                ("bad-redirect", "redirect-rejected"),
                ("agreement", "agreement-stop"),
                ("captcha", "captcha-stop"),
            ):
                world["case"] = case
                world["revoked"] = False
                seen.clear()
                flow = Capture(browser, base + "/", base, [base, game_origin], timeout=6500, pause_ms=0)
                result = flow.run("x", "huiyuan1111", "x")
                result["server_counts"] = {
                    "entry": seen["POST", "/App/TestSpeed"],
                    "nonce": seen["GET", "/Member/GetLoginNonce"],
                    "login": seen["GET", "/Member/DoLogin"],
                    "logout": seen["POST", "/Member/Logout"],
                    "forbidden": sum(n for (_, path), n in seen.items() if path in FORBIDDEN),
                }
                result["session_revoked"] = world["revoked"]
                evidence["cases"][case] = result
                print(case, json.dumps(result, sort_keys=True), flush=True)
                assert result["outcome"] == expected
                assert result["server_counts"] == dict(entry=1, nonce=int(case != "captcha"),
                                                       login=int(case != "captcha"),
                                                       logout=int(case != "captcha"), forbidden=0)
                assert result["shell_logout"] == ("not-authenticated" if case == "captcha" else "confirmed")
                assert result["session_revoked"] == (case != "captcha")
                if case == "complete":
                    assert [(r["default"]["active_game"], r["switched"]["active_game"],
                             r["reloaded"]["active_game"], r["reloaded"]["top_navigation"])
                            for r in result["checks"]] == [(2001, 2002, 2001, "reload"), (2001, 2102, 2001, "reload")]
                    assert result["requests"]["game-index-validated-redirect"] == 1
                if case == "bad-redirect":
                    assert "switched" not in result["checks"][-1]
                serialized = json.dumps(result)
                assert all(value not in serialized for value in (SID, MARKER, base, game_origin, "huiyuan1111"))
    finally:
        for srv, thread in zip(servers, threads):
            srv.shutdown()
            thread.join()
            srv.server_close()
    if out:
        save(evidence, out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sim_export", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="riz1337-flow-") as directory:
        exercise(args.sim_export.resolve(), Path(directory), args.output)
