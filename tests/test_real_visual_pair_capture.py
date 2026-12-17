import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import real_visual_pair_capture as v


class VisualPair(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.env = self.root / "fake.env"
        self.env.write_text("FAKE_CUSTOM_ACCOUNT=demo\nFAKE_CUSTOM_PASSWORD=FAKE_PW\n"
                            "DAXIN_ENTRY_CODE=FAKE_ENTRY\nFAKE_SAFE_CODE=FAKE_SAFE\n")
        self.out = self.root / "out"
        self.args = ["--secret-file", str(self.env), "--secret-prefix", "FAKE",
                     "--end", "member", "--platform", "pc", "--game", "2001",
                     "--scene", "draw", "--out", str(self.out)]
        self.store = v.SafeStore(self.out, v.read_env(self.env))
        self.stream = io.StringIO()

    def run_cli(self, *args):
        with redirect_stdout(self.stream), redirect_stderr(self.stream):
            return v.main(self.args + list(args), root=self.root)

    def test_write_boundaries(self):
        self.out.mkdir()
        payload = ("https://host/(S(FAKE_PATH))/p?Token=FAKE_Q&token=FAKE_T&Info=FAKE_I "
                   "sid=FAKE_S sessionid=FAKE_ID session=FAKE_SESSION "
                   "FAKE_HEADER.FAKE_PAYLOAD.FAKE_SIGNATURE FAKE_PW FAKE_ENTRY FAKE_SAFE\n"
                   "Authorization: Bearer FAKE_AUTH\nCookie: a=FAKE_COOKIE; b=FAKE_SECOND")
        obj = {k: "FAKE_VALUE" for k in ("pass-word", "passWd", "To_Ken", "Secret", "Session",
               "session.id", "Cookie", "Authorization", "otp", "OTP-Key", "safe_code", "Info")}
        response = Mock(url=payload, status=200)
        response.request.method = "GET"
        response.request.resource_type = "xhr"
        response.text.return_value = payload
        self.store.emit(message=payload, nested=[obj])
        self.store.save_json("map", dict(message=payload, nested=[obj]))
        self.store.save_page("page", payload, save_text=True)
        self.store.save_response(response, "xhr", save_text=True)
        self.assertEqual(len(list(self.out.iterdir())), 4)
        for path in self.out.iterdir():
            data = path.read_text()
            self.assertNotIn("FAKE_", data, path)
            self.assertIn("/(S(REDACTED))/", data)
            self.assertIn("[redacted]", data)
        for file in ("index.jsonl", "map.json"):
            self.assertEqual(set(json.loads((self.out/file).read_text().splitlines()[0])
                                 ["nested"][0].values()), {"[redacted]"})

    def test_default_omissions(self):
        self.out.mkdir()
        response = Mock(url="/test?Info=FAKE_INFO", status=200)
        response.request.method = "POST"
        response.request.resource_type = "fetch"
        self.store.save_page("x", "FAKE_HTML")
        self.store.save_response(response, "x")
        response.text.assert_not_called()
        response.body.assert_not_called()
        self.assertEqual(list(self.out.iterdir()), [self.out/"index.jsonl"])
        data = (self.out/"index.jsonl").read_text()
        self.assertNotIn("FAKE_", data)
        self.assertFalse(json.loads(data.splitlines()[1])["body_saved"])

    def test_lines(self):
        for end, tag, suffix in [("member", "f", "hy9635599andapple.com"),
                                 ("agent", "b", "zjs7769535andapple.com")]:
            for i in range(8):
                line = tag + str(i+1)
                host = line + "." + suffix
                self.assertEqual(v.resolve_line(end, line), (i, host))
                self.assertEqual(v.resolve_line(end, index=i, hostname=host), (i, host))
                with self.assertRaises(ValueError):
                    v.resolve_line(end, index=i+1, hostname=host)
        for end, line in [("member", "b1"), ("agent", "f1"), ("admin", "f2"), ("admin", None)]:
            with self.assertRaises(ValueError):
                v.resolve_line(end, line)
        self.assertEqual(v.resolve_line("admin", hostname="admin.invalid"), (None, "admin.invalid"))

    def test_credentials(self):
        env = dict(P_ACCOUNT="fallback", P_ORIGINAL_ACCOUNT="original", P_CUSTOM_ACCOUNT="custom",
                   P_CUSTOM_PASSWORD="FAKE_CUSTOM", P_PASSWORD="FAKE_DEFAULT")
        self.assertEqual(v.credentials(env, "P", "override"), ("override", "FAKE_CUSTOM"))
        for key in ("P_CUSTOM_ACCOUNT", "P_ORIGINAL_ACCOUNT", "P_ACCOUNT"):
            self.assertEqual(v.credentials(env, "P", None)[0], env.pop(key))
        del env["P_CUSTOM_PASSWORD"]
        self.assertEqual(v.credentials(env, "P", "override")[1], "FAKE_DEFAULT")

    def test_missing_or_invalid(self):
        self.assertNotEqual(self.run_cli(), 0)
        self.assertNotEqual(self.run_cli("--line", "f3", "--account", "bad/account"), 0)
        self.env.write_text("FAKE_PASSWORD=FAKE_PW\n")
        self.assertNotEqual(self.run_cli("--line", "f3"), 0)
        self.assertNotIn("FAKE_PW", self.stream.getvalue())
        self.assertFalse(self.out.exists())

    def test_lock_conflict(self):
        with patch.object(v, "capture") as capture:
            with v.RealSiteLock("test", account="override", root=self.root) as held:
                self.assertEqual(self.run_cli("--execute", "--line", "f3", "--account", "override"), 3)
                self.assertTrue(held.lock_path.exists())
            with patch.object(v.RealSiteLock, "acquire", side_effect=v.RealSiteLockBusy):
                self.assertEqual(self.run_cli("--execute", "--line", "f3"), 3)
            capture.assert_not_called()
            self.assertFalse(self.out.exists())

    def test_endpoint_lock(self):
        for end, args in [("agent", ["--line", "b1"]), ("admin", ["--hostname", "admin.invalid"])]:
            with v.RealSiteLock("test", end=end, root=self.root), patch.object(v, "capture") as capture:
                self.assertEqual(self.run_cli("--execute", "--end", end, *args), 3)
                capture.assert_not_called()
                self.assertFalse(self.out.exists())

    def test_plans(self):
        keys = set("account line_host end platform role_level game click_path viewport dpr "
                   "horizontal_scroll crop_rule handicap period market_status empty_state "
                   "captured_at result_status".split())
        count = 0
        for (end, platform, game), scenes in v.SCENES.items():
            for scene in scenes:
                count += 1
                line = {"member": ["--line", "f3"], "agent": ["--line", "b1"],
                        "admin": ["--hostname", "admin.example.invalid"]}[end]
                self.assertEqual(self.run_cli("--end", end, "--platform", platform, "--game", game,
                                              "--scene", scene, *line), 0)
                data = json.loads(self.stream.getvalue().splitlines()[-1])
                self.assertTrue(keys <= data.keys())
                self.assertEqual(data["viewport"], dict(width=430, height=900) if platform == "h5"
                                 else dict(width=1650, height=950))
                self.assertEqual(data["dpr"], 1)
                self.assertNotIn("redacted", data["line_host"])
                if platform == "h5":
                    self.assertEqual(data["layout"], "Layout_1")
        self.assertEqual(count, 10)
        self.assertNotIn("FAKE_", self.stream.getvalue())

    def test_game_only(self):
        ctx, store = Mock(), Mock()
        v.logout(ctx, None, store)
        ctx.request.post.assert_not_called()
        self.assertIn("game_only", store.emit.call_args.kwargs["reason"])

    def test_teardown(self):
        pw, rec, store = Mock(), Mock(), Mock()
        browser = pw.chromium.launch.return_value
        ctx = browser.new_context.return_value
        page = ctx.new_page.return_value
        page.url = "https://admin.invalid/App/Index"
        page.route.side_effect = lambda _, fn: fn(Mock())
        page.evaluate.return_value = ""
        rec.landing_state.return_value = "shell"
        events = []
        for fn, label in [(ctx.request.post, "logout"), (ctx.close, "context"),
                          (browser.close, "browser"), (pw.stop, "stop")]:
            fn.side_effect = lambda *args, name=label, **kw: events.append(name) or Mock()
        a = SimpleNamespace(platform="pc", hostname="admin.invalid", end="admin")
        with patch.dict(sys.modules, real_evidence_capture=rec), patch.object(v, "login_url"), \
                patch.object(v, "navigate", side_effect=RuntimeError("fake")):
            with self.assertRaisesRegex(RuntimeError, "fake"):
                v.capture(a, {}, "FAKE_PW", dict(viewport={}, dpr=1, account="demo"), store, lambda: pw)
        self.assertEqual(events, ["logout", "context", "browser", "stop"])
        self.assertEqual(ctx.request.post.call_args.args[0], "https://admin.invalid/Member/Logout")

    def test_screenshot_guard(self):
        page, frame, field = Mock(), Mock(), Mock()
        page.frames = [frame]
        frame.locator.return_value.all.return_value = [field]
        field.is_visible.return_value = True
        for logged in (False, True):
            with self.assertRaises(RuntimeError):
                self.store.shot(page, logged)
        page.screenshot.assert_not_called()
        field.is_visible.return_value = False
        frame.locator.return_value.inner_text.return_value = "clean"
        self.store.shot(page, True)
        self.assertFalse(page.screenshot.call_args.kwargs["full_page"])


if __name__ == "__main__":
    unittest.main()
