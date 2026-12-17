import io
import os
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
import real_site_lock as locks
import real_evidence_capture as evidence
import real_qa_finish_accounts as finish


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


class LockProtocol(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.gate = self.root / "real-site.gate"
        self.legacy = self.root / "real-site.lock"
        self.split = locks.RealSiteLock("test", account="demo", root=self.root)
        self.args = ["--end", "member", "--entry", "http://127.0.0.1",
                     "--account", "demo", "--out", str(self.root / "out")]

    def foreign(self, name):
        path = self.root / ("real-site-%s.lock" % name)
        path.mkdir()
        (path / "owner").write_text(str(os.getpid() + 1) + ":other")
        return path

    def test_interleaved_creation(self):
        mkdir = Path.mkdir
        for global_first in (True, False):
            target = self.legacy if global_first else self.split.lock_path
            results = []

            def interleave(path, *args, **kwargs):
                if path == target:
                    # 在检查已通过、尚未 mkdir 时同步插入另一方。
                    self.assertTrue(self.gate.exists())
                    results.append(self.split.acquire() if global_first else
                                   locks.acquire_legacy_global("test", self.root)[0])
                return mkdir(path, *args, **kwargs)

            with patch.object(Path, "mkdir", interleave):
                won = (locks.acquire_legacy_global("test", self.root)[0]
                       if global_first else self.split.acquire())
            self.assertTrue(won)
            self.assertEqual(results, [False])
            self.assertEqual(list(self.root.iterdir()), [target])
            if global_first:
                locks.release_legacy_global("test", self.root)
            else:
                self.split.release()

    def test_live_and_dead_gate(self):
        self.gate.mkdir()
        owner = self.gate / "owner"
        owner.write_text(str(os.getpid()))
        self.assertFalse(self.split.acquire())
        self.assertEqual(locks.acquire_legacy_global("test", self.root), (False, self.gate))
        self.assertEqual(list(self.root.iterdir()), [self.gate])
        owner.write_text("12345")
        with patch.object(os, "kill", side_effect=ProcessLookupError) as probe:
            with self.split:
                probe.assert_called_once_with(12345, 0)
                self.assertFalse(self.gate.exists())
                self.assertFalse(locks.acquire_legacy_global("test", self.root)[0])

    def test_unknown_gate_owner(self):
        self.gate.mkdir()
        self.assertFalse(self.split.acquire())
        self.assertTrue(self.gate.exists())

    def test_evidence_busy(self):
        self.foreign("demo")
        with patch.object(evidence, "sync_playwright") as start:
            self.assertEqual(evidence.main(self.args, root=self.root), 3)
            start.assert_not_called()

    def test_evidence_module_rollback(self):
        busy = self.foreign("module-second")
        with patch.object(evidence, "sync_playwright") as start:
            self.assertEqual(evidence.main(self.args + ["--only-modules", "first,second"],
                                           root=self.root), 3)
            start.assert_not_called()
        self.assertEqual(list(self.root.iterdir()), [busy])

    def check_evidence(self, args, expected):
        def inspect():
            self.assertFalse(self.gate.exists())
            for name in expected:
                self.assertTrue((self.root / ("real-site-%s.lock" % name)).is_dir())
            raise StopIteration

        with patch.object(evidence, "sync_playwright", side_effect=inspect), \
             patch.object(evidence, "daxin_heartbeat"), patch.object(evidence, "EvidenceStore"):
            with self.assertRaises(StopIteration):
                evidence.main(args, root=self.root)

    def test_evidence_before_browser(self):
        self.check_evidence(self.args + ["--start-module", "first", "--only-modules", "a,b"],
                            ["demo", "module-first", "module-a", "module-b"])
        self.check_evidence(["--end", "agent", "--out", str(self.root / "out"),
                             "--only-modules", "x"], ["agent", "module-x"])
        with patch.object(evidence, "DEFAULT_MEMBER_ACCOUNT", "fake"):
            self.check_evidence(["--end", "member", "--out", str(self.root / "out")], ["fake"])
        self.assertEqual(list(self.root.iterdir()), [])

    def test_borrow_outer_scope(self):
        with self.split:
            self.check_evidence(self.args + ["--start-module", "x"], ["demo", "module-x"])
            self.assertEqual(list(self.root.iterdir()), [self.split.lock_path])
            self.assertEqual((self.split.lock_path / "owner").read_text().strip(),
                             self.split.owner_token)

    def run_finish(self, run, browser):
        fake = {"DAXIN_TEST_MEMBER3_ORIGINAL_ACCOUNT": "old3",
                "DAXIN_TEST_MEMBER4_ORIGINAL_ACCOUNT": "old4",
                "DAXIN_TEST_MEMBER3_CUSTOM_ACCOUNT_PENDING": "custom3"}
        with patch.object(finish.h, "secret", side_effect=fake.get), \
             patch.object(finish.h, "accountgen", return_value="new4"), \
             patch.object(finish.h, "customgen", return_value="custom4"), \
             patch.object(finish.subprocess, "run", run), \
             patch.object(finish, "sync_playwright", browser), redirect_stdout(io.StringIO()):
            return finish.main(root=self.root)

    def test_finish_busy(self):
        busy = self.foreign("old4")
        run, browser = Mock(), Mock()
        self.assertEqual(self.run_finish(run, browser), 3)
        run.assert_not_called()
        browser.assert_not_called()
        self.assertEqual(list(self.root.iterdir()), [busy])

    def test_finish_before_subprocess(self):
        def inspect(*args, env, **kwargs):
            self.assertEqual(env["QA_LOCKED_ORIGINAL"], "old3")
            self.assertEqual(env["QA_LOCKED_CUSTOM"], "custom3")
            for name in ("agent", "old3", "old4", "new4", "custom3", "custom4"):
                self.assertTrue((self.root / ("real-site-%s.lock" % name)).is_dir())
            raise StopIteration

        with self.assertRaises(StopIteration):
            self.run_finish(inspect, Mock())
        self.assertEqual(list(self.root.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
