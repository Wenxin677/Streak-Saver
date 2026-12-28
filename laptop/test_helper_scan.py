import json
import threading
import types
from unittest import mock

from laptop import helper, scan, sender, warm
from laptop.test_helper import (
    CoreCase,
    FakeBot,
    good_headers,
    make_images,
    post_headers,
)
from laptop.test_warm import FakeWindow

CHATS = [{"handle": "@mia", "name": "Mia", "preview": "hi"}]


class FakeScan:
    def __init__(self, chats=None, error=None, hold=False, found=None):
        self.chats = CHATS if chats is None else chats
        self.found_n = found
        self.error = error
        self.known = None
        self.quick = False
        self.started = threading.Event()
        self.release = threading.Event()
        if not hold:
            self.release.set()

    def __call__(
        self,
        should_stop,
        say,
        profile="",
        background=False,
        reopen_to_sign_in=False,
        found=None,
        known=None,
        quick=False,
    ):
        self.known = known
        self.quick = quick
        self.should_stop = should_stop
        self.profile = profile
        self.background = background
        self.reopen = reopen_to_sign_in
        say("login")
        if found and self.found_n is not None:
            found(self.found_n)
        self.started.set()
        self.release.wait(5)
        if self.error:
            raise self.error
        return self.chats


class ScanTests(CoreCase):
    def make_scan(self, fake=None, installed=True):
        scan.LAST_STATS.clear()  # another test file's read may have left it set
        self.fake = fake or FakeScan()
        self.make(bot=FakeBot(hold=True))
        self.core.scan_chats = self.fake
        self.core.scan_installed = lambda: installed
        return self.core

    def test_needs_the_token(self):
        self.make_scan()
        headers = good_headers(authorization=None)
        self.assertEqual(self.call("POST", "/scan", headers).status, 403)
        self.assertEqual(self.call("GET", "/scan", headers).status, 403)

    def test_scan_returns_the_chats_when_done(self):
        self.make_scan()
        self.assertEqual(self.call("POST", "/scan").status, 202)
        self.core.wait(5)
        state = self.call("GET", "/scan").body
        self.assertEqual(
            state,
            {
                "running": False,
                "phase": "done",
                "chats": CHATS,
                "problem": "",
                "problem_kind": "",
                "found": 1,
                "me": "",
            },
        )

    def test_scan_state_has_found_while_running_and_after(self):
        self.make_scan(FakeScan(hold=True, found=7))
        self.call("POST", "/scan")
        self.fake.started.wait(5)
        state = self.call("GET", "/scan").body
        self.assertEqual((state["running"], state["found"]), (True, 7))
        self.assertIsInstance(state["found"], int)
        self.fake.release.set()
        self.core.wait(5)
        self.assertEqual(self.call("GET", "/scan").body["found"], len(CHATS))

    def test_scan_state_has_me_after_done_and_it_is_not_in_stats(self):
        self.make_scan()
        stats = {"rows": 1, "chats": 1, "me": "mia_x"}
        with mock.patch.dict(scan.LAST_STATS, stats, clear=True):
            self.call("POST", "/scan")
            self.core.wait(5)
        state = self.call("GET", "/scan").body
        self.assertEqual(state["me"], "mia_x")
        self.assertNotIn("me", state["stats"])

    def test_a_bad_me_from_the_reader_is_dropped(self):
        for bad in ("<script>", "a", "x" * 25, 5, None):
            with self.subTest(bad=bad):
                self.make_scan()
                with mock.patch.dict(
                    scan.LAST_STATS, {"rows": 1, "me": bad}, clear=True
                ):
                    self.call("POST", "/scan")
                    self.core.wait(5)
                self.assertEqual(self.call("GET", "/scan").body["me"], "")

    def test_a_failed_read_has_no_me(self):
        self.make_scan(FakeScan(error=scan.ScanError("no")))
        with mock.patch.dict(scan.LAST_STATS, {"me": "stale_x"}, clear=True):
            self.call("POST", "/scan")
            self.core.wait(5)
        self.assertEqual(self.call("GET", "/scan").body["me"], "")

    def test_before_any_scan_the_old_keys_are_returned(self):
        self.make_scan()
        self.assertEqual(
            self.call("GET", "/scan").body,
            {
                "running": False,
                "phase": "",
                "chats": None,
                "problem": "",
                "problem_kind": "",
            },
        )

    def test_a_deeply_nested_scan_body_is_refused_with_400(self):
        self.make_scan()
        body = b"[" * 50000 + b"]" * 50000
        response = self.call("POST", "/scan", post_headers(body), body)
        self.assertEqual(response.status, 400)
        self.assertEqual(response.body["error"], "Send a JSON body.")
        self.assertFalse(self.fake.started.is_set())

    def test_status_version_is_40(self):
        self.make_scan()
        self.assertEqual(self.call("GET", "/status").body["version"], 40)

    def read_with_stats(self, stats):
        self.make_scan()
        with mock.patch.dict(scan.LAST_STATS, stats, clear=True):
            self.call("POST", "/scan")
            self.core.wait(5)
        return self.call("GET", "/scan").body["stats"]

    def test_scan_state_has_the_read_times(self):
        times = {
            "launch_ms": 1200,
            "load_ms": 3400,
            "names_ms": 2000,
            "scroll_ms": 8100,
            "end_ms": 4000,
            "total_ms": 19300,
        }
        stats = self.read_with_stats({"rows": 1, "times": times})
        self.assertEqual(stats["times"], times)

    def test_bad_read_times_are_dropped(self):
        bad = {
            "launch_ms": "5",
            "load_ms": -1,
            "names_ms": True,
            "scroll_ms": 3_600_001,
            "end_ms": 1.5,
            "other_ms": 7,
            "total_ms": 3_600_000,
        }
        stats = self.read_with_stats({"rows": 1, "times": bad})
        self.assertEqual(stats["times"], {"total_ms": 3_600_000})
        for nothing in ({k: v for k, v in bad.items() if k != "total_ms"}, [1], "x"):
            with self.subTest(nothing=nothing):
                stats = self.read_with_stats({"rows": 1, "times": nothing})
                self.assertNotIn("times", stats)

    def test_the_phase_is_visible_while_running(self):
        self.make_scan(FakeScan(hold=True))
        self.call("POST", "/scan")
        self.fake.started.wait(5)
        state = self.call("GET", "/scan").body
        self.assertEqual((state["running"], state["phase"]), (True, "login"))
        self.fake.release.set()
        self.core.wait(5)

    def test_one_at_a_time_and_not_during_a_bot_run(self):
        self.make_scan(FakeScan(hold=True))
        self.call("POST", "/scan")
        self.fake.started.wait(5)
        self.assertEqual(self.call("POST", "/scan").status, 409)
        self.assertEqual(self.run_it().status, 409)
        self.fake.release.set()
        self.core.wait(5)

    def test_a_scan_is_refused_during_a_bot_run(self):
        self.make_scan()
        self.run_it()
        self.bot.started.wait(5)
        self.assertEqual(self.call("POST", "/scan").status, 409)
        self.bot.release.set()
        self.core.wait(5)

    def test_stop_ends_a_scan(self):
        self.make_scan(FakeScan(hold=True))
        self.call("POST", "/scan")
        self.fake.started.wait(5)
        self.assertEqual(self.call("POST", "/stop").status, 202)
        self.assertTrue(self.fake.should_stop())
        self.fake.release.set()
        self.core.wait(5)

    def test_a_scan_error_shows_its_safe_text(self):
        self.make_scan(FakeScan(error=scan.ScanError("Sign in please.")))
        self.call("POST", "/scan")
        self.core.wait(5)
        state = self.call("GET", "/scan").body
        self.assertEqual(
            (state["phase"], state["chats"], state["problem"]),
            ("error", None, "Sign in please."),
        )

    def test_an_unexpected_error_never_leaks_its_text(self):
        self.make_scan(FakeScan(error=RuntimeError("secret path /home/me/x")))
        self.call("POST", "/scan")
        self.core.wait(5)
        self.assertNotIn("secret", self.call("GET", "/scan").body["problem"])

    def test_missing_packages_is_a_422(self):
        self.make_scan(installed=False)
        self.assertEqual(self.call("POST", "/scan").status, 422)

    def test_status_says_whether_scanning_is_possible(self):
        self.make_scan()
        self.assertTrue(self.call("GET", "/status").body["can_scan"])
        self.core.scan_installed = lambda: False
        self.assertFalse(self.call("GET", "/status").body["can_scan"])

    def test_wrong_method_is_405(self):
        self.make_scan()
        self.assertEqual(self.call("PUT", "/scan").status, 405)

    def scan_with(self, payload):
        body = json.dumps(payload).encode()
        return self.call("POST", "/scan", post_headers(body), body)

    def test_a_scan_uses_the_first_folder_by_default(self):
        self.make_scan()
        self.call("POST", "/scan")
        self.core.wait(5)
        self.assertEqual(self.fake.profile, "")

    def test_a_scan_can_name_another_accounts_folder(self):
        self.make_scan()
        self.assertEqual(self.scan_with({"profile": "a1b2c3d4"}).status, 202)
        self.core.wait(5)
        self.assertEqual(self.fake.profile, "a1b2c3d4")

    def test_a_scan_shows_the_window_unless_asked_for_the_background(self):
        self.make_scan()
        self.call("POST", "/scan")
        self.core.wait(5)
        self.assertFalse(self.fake.background)

    def test_a_scan_can_run_off_the_screen(self):
        self.make_scan()
        self.assertEqual(self.scan_with({"background": True}).status, 202)
        self.core.wait(5)
        self.assertTrue(self.fake.background)
        self.assertEqual(self.fake.profile, "")

    def test_a_scan_can_reopen_visibly_when_a_sign_in_is_needed(self):
        self.make_scan()
        body = {"background": True, "reopen_to_sign_in": True}
        self.assertEqual(self.scan_with(body).status, 202)
        self.core.wait(5)
        self.assertTrue(self.fake.background)
        self.assertTrue(self.fake.reopen)

    def test_a_bad_reopen_flag_never_starts_a_scan(self):
        self.make_scan()
        for bad in ("yes", 1, None):
            with self.subTest(bad=bad):
                body = {"background": True, "reopen_to_sign_in": bad}
                self.assertEqual(self.scan_with(body).status, 400)
        self.assertFalse(hasattr(self.fake, "reopen"))

    def test_a_bad_background_flag_never_starts_a_scan(self):
        self.make_scan()
        for bad in ("yes", 1, None, ["x"]):
            with self.subTest(bad=bad):
                self.assertEqual(self.scan_with({"background": bad}).status, 400)
        self.assertFalse(hasattr(self.fake, "background"))

    def test_a_bad_profile_never_starts_a_scan(self):
        self.make_scan()
        for bad in ("../x", "A", "a" * 17, "a b", 5, ["a"]):
            with self.subTest(bad=bad):
                self.assertEqual(self.scan_with({"profile": bad}).status, 400)
        self.assertFalse(hasattr(self.fake, "profile"))

    def test_a_scan_body_that_is_not_an_object_is_refused(self):
        self.make_scan()
        self.assertEqual(self.scan_with([1]).status, 400)

    KNOWN = {
        "top": [{"handle": "@mia", "name": "Mia", "preview": "hi"}],
        "streaks": ["@mia"],
    }

    def test_a_quick_scan_passes_the_known_chats(self):
        self.make_scan()
        body = {"known": self.KNOWN, "quick": True, "other": 1}
        self.assertEqual(self.scan_with(body).status, 202)
        self.core.wait(5)
        self.assertEqual(self.fake.known, self.KNOWN)
        self.assertTrue(self.fake.quick)

    def test_a_scan_without_known_passes_nothing(self):
        self.make_scan()
        self.assertEqual(self.scan_with({"background": True}).status, 202)
        self.core.wait(5)
        self.assertIsNone(self.fake.known)
        self.assertFalse(self.fake.quick)

    def test_quick_without_known_is_refused(self):
        self.make_scan()
        for body in ({"quick": True}, {"quick": True, "known": None}):
            with self.subTest(body=body):
                response = self.scan_with(body)
                self.assertEqual(response.status, 400)
                self.assertEqual(response.body["error"], "quick needs the known chats.")
        self.assertEqual(
            self.scan_with({"known": self.KNOWN, "quick": "yes"}).body["error"],
            "quick must be true or false.",
        )
        self.assertIsNone(self.fake.known)

    def test_bad_known_never_starts_a_scan(self):
        self.make_scan()
        top = self.KNOWN["top"]
        bad_values = (
            "x",
            [],
            {},
            {"top": "x", "streaks": []},
            {"top": [], "streaks": "x"},
            {"top": [{"handle": "", "name": "", "preview": ""}], "streaks": []},
            {"top": [{"handle": "@a", "name": 1, "preview": ""}], "streaks": []},
            {"top": top * 51, "streaks": []},
            {"top": top, "streaks": ["@a"] * 201},
            {"top": top, "streaks": [5]},
        )
        for bad in bad_values:
            with self.subTest(bad=bad):
                response = self.scan_with({"known": bad, "quick": True})
                self.assertEqual(response.status, 400)
                self.assertEqual(response.body["error"], "known was not understood.")
        self.assertFalse(self.core._scan["running"])
        self.assertIsNone(self.fake.known)

    def test_a_scan_body_up_to_128_kb_is_accepted_and_larger_refused(self):
        self.make_scan()
        edge = 128 * 1024
        head = b'{"pad": "'
        for size, status in ((edge, 202), (edge + 1, 400)):
            with self.subTest(size=size):
                body = head + b"x" * (size - len(head) - 2) + b'"}'
                response = self.call("POST", "/scan", post_headers(body), body)
                self.assertEqual(response.status, status)
                if status == 400:
                    self.assertEqual(response.body["error"], "Send a small JSON body.")
                self.core.wait(5)

    def test_a_run_body_is_still_capped_at_32_kb(self):
        self.make_scan()
        body = b'{"dry_run": true, "pad": "' + b"x" * (32 * 1024) + b'"}'
        response = self.call("POST", "/run", post_headers(body), body)
        self.assertEqual(response.status, 413)

    def test_scan_stats_have_mode_partial_and_fallback(self):
        stats = self.read_with_stats(
            {"rows": 1, "mode": "quick", "partial": True, "fallback": ""}
        )
        self.assertEqual(stats["mode"], "quick")
        self.assertIs(stats["partial"], True)
        self.assertEqual(stats["fallback"], "")
        stats = self.read_with_stats(
            {"rows": 1, "mode": "full", "partial": False, "fallback": "far_off"}
        )
        self.assertEqual(
            (stats["mode"], stats["partial"], stats["fallback"]),
            ("full", False, "far_off"),
        )

    def test_scan_stats_pass_the_stop_point(self):
        for value in (0, 10, scan.MAX_CHATS, None):
            with self.subTest(value=value):
                stats = self.read_with_stats({"rows": 1, "quick_stop_at": value})
                self.assertIn("quick_stop_at", stats)
                self.assertEqual(stats["quick_stop_at"], value)
        self.assertNotIn("quick_stop_at", self.read_with_stats({"rows": 1}))

    def test_a_bad_stop_point_is_dropped(self):
        for value in (-1, scan.MAX_CHATS + 1, True, 1.5, "10", [10], {"n": 1}):
            with self.subTest(value=value):
                stats = self.read_with_stats({"rows": 1, "quick_stop_at": value})
                self.assertNotIn("quick_stop_at", stats)

    def test_bad_mode_partial_and_fallback_are_dropped(self):
        stats = self.read_with_stats(
            {"rows": 1, "mode": "<b>", "partial": "yes", "fallback": "@mia"}
        )
        for key in ("mode", "partial", "fallback"):
            self.assertNotIn(key, stats)


class FakeSend:
    def __init__(self, out=None, error=None):
        self.out = out or {
            "sent": ["@mia"],
            "emoji": ["@sam"],
            "failed": ["@zed"],
            "missing": ["@zed"],
            "problem": "",
        }
        self.error = error
        self.calls = []

    def __call__(
        self, dry_run, should_stop, handles, emoji_only=False, profile="", out=None
    ):
        self.calls.append((dry_run, handles))
        self.live = out
        self.emoji_only = emoji_only
        self.profile = profile
        if self.error:
            raise self.error
        return self.out


class SendByHandlesTests(CoreCase):
    def make_send(self, fake=None):
        self.fake = fake or FakeSend()
        self.make(gui=False, images=make_images(names=()))  # no pictures, no pyautogui
        self.core.send_chats = self.fake
        self.core.scan_installed = lambda: True
        return self.core

    def run_handles(self, handles, dry_run=False):
        body = json.dumps({"dry_run": dry_run, "handles": handles}).encode()
        return self.call("POST", "/run", post_headers(body), body)

    def test_runs_without_pictures_and_reports_handles(self):
        self.make_send()
        self.assertEqual(self.run_handles(["@mia", "@sam", "@zed"]).status, 202)
        self.core.wait(5)
        last = self.call("GET", "/result").body
        self.assertEqual((last["sent"], last["skipped"], last["ok"]), (2, 1, False))
        self.assertEqual(last["sent_handles"], ["@mia"])
        self.assertEqual(last["emoji_handles"], ["@sam"])
        self.assertEqual(last["failed_handles"], ["@zed"])
        self.assertEqual(last["missing_handles"], ["@zed"])
        self.assertEqual(self.fake.calls, [(False, ["@mia", "@sam", "@zed"])])

    def test_result_has_missing_handles(self):
        self.make_send(FakeSend({"sent": [], "emoji": [], "failed": [], "problem": ""}))
        self.run_handles(["@mia"])
        self.core.wait(5)
        self.assertEqual(self.call("GET", "/result").body["missing_handles"], [])

    def test_the_send_line_has_counts_and_no_names(self):
        self.make_send()
        with mock.patch("builtins.print") as printed:
            self.run_handles(["@mia", "@sam", "@zed"])
            self.core.wait(5)
        line = printed.call_args.args[0]
        self.assertRegex(line, r"^Nyro sent 2 of 3 chats in \d+ s$")

    def test_status_reports_how_far_a_send_is_while_it_runs(self):
        release = threading.Event()
        filled = threading.Event()

        class Slow(FakeSend):
            def __call__(inner, dry_run, should_stop, handles, **kw):
                kw["out"]["sent"].append("@mia")
                kw["out"]["failed"].append("@zed")
                filled.set()
                release.wait(5)
                return kw["out"]

        self.make_send(Slow())
        self.run_handles(["@mia", "@sam", "@zed", "@kit"])
        self.assertTrue(filled.wait(5))
        status = self.call("GET", "/status").body
        self.assertTrue(status["running"])
        self.assertEqual(status["progress"], {"done": 2, "total": 4})
        release.set()
        self.core.wait(5)
        self.assertIsNone(self.call("GET", "/status").body["progress"])

    def test_bad_handles_are_refused(self):
        self.make_send()
        for bad in ("x", [1], ["a" * 201], [""], ["@a"] * 0 + [None], ["@a"] * 0):
            with self.subTest(bad=bad):
                status = self.run_handles(bad).status
                self.assertIn(status, (400, 422))
        self.assertEqual(self.fake.calls, [])

    def test_an_empty_list_has_nothing_to_send(self):
        self.make_send()
        self.assertEqual(self.run_handles([]).status, 422)

    def test_repeated_handles_are_sent_once(self):
        self.make_send()
        self.run_handles(["@mia", "@mia"])
        self.core.wait(5)
        self.assertEqual(self.fake.calls[0][1], ["@mia"])

    def test_a_scan_error_shows_its_safe_text(self):
        self.make_send(FakeSend(error=scan.ScanError("Window closed.")))
        self.run_handles(["@mia"])
        self.core.wait(5)
        self.assertEqual(self.call("GET", "/result").body["problem"], "Window closed.")

    def test_an_unexpected_error_never_leaks_its_text(self):
        self.make_send(FakeSend(error=RuntimeError("secret path /home/me/x")))
        self.run_handles(["@mia"])
        self.core.wait(5)
        self.assertNotIn("secret", self.call("GET", "/result").body["problem"])

    def run_emoji(self, handles, emoji):
        body = json.dumps(
            {"dry_run": False, "handles": handles, "emoji": emoji}
        ).encode()
        return self.call("POST", "/run", post_headers(body), body)

    def test_emoji_only_is_passed_to_the_sender(self):
        self.make_send()
        self.assertEqual(self.run_emoji(["@mia"], True).status, 202)
        self.core.wait(5)
        self.assertTrue(self.fake.emoji_only)

    def test_the_sticker_way_is_the_default(self):
        self.make_send()
        self.run_handles(["@mia"])
        self.core.wait(5)
        self.assertFalse(self.fake.emoji_only)

    def test_emoji_must_be_a_true_or_false_and_needs_handles(self):
        self.make_send()
        for bad in ("yes", 1, None):
            with self.subTest(bad=bad):
                self.assertEqual(self.run_emoji(["@mia"], bad).status, 400)
        body = json.dumps({"dry_run": False, "emoji": True}).encode()
        response = self.call("POST", "/run", post_headers(body), body)
        self.assertEqual(response.status, 400)
        self.assertEqual(self.fake.calls, [])

    def run_profile(self, profile):
        body = json.dumps(
            {"dry_run": False, "handles": ["@mia"], "profile": profile}
        ).encode()
        return self.call("POST", "/run", post_headers(body), body)

    def test_a_run_can_name_another_accounts_folder(self):
        self.make_send()
        self.assertEqual(self.run_profile("a1b2c3d4").status, 202)
        self.core.wait(5)
        self.assertEqual(self.fake.profile, "a1b2c3d4")

    def test_a_run_uses_the_first_folder_by_default(self):
        self.make_send()
        self.run_handles(["@mia"])
        self.core.wait(5)
        self.assertEqual(self.fake.profile, "")

    def test_a_bad_profile_never_starts_a_run(self):
        self.make_send()
        for bad in ("../x", "A", "a" * 17, 5):
            with self.subTest(bad=bad):
                self.assertEqual(self.run_profile(bad).status, 400)
        self.assertEqual(self.fake.calls, [])

    def test_the_old_picture_run_still_asks_for_pictures(self):
        self.make_send()
        body = json.dumps({"dry_run": True}).encode()
        response = self.call("POST", "/run", post_headers(body), body)
        self.assertEqual(response.status, 422)


class ProblemKindTests(CoreCase):
    """/status says who is busy; a stopped run or read says why."""

    make_send = SendByHandlesTests.make_send
    run_handles = SendByHandlesTests.run_handles

    def test_status_busy_names_the_running_profile(self):
        seen = {}

        def send(dry_run, should_stop, handles, emoji_only=False, profile="", out=None):
            seen["send"] = self.call("GET", "/status").body["busy"]
            return FakeSend().out

        self.make_send(send)
        self.assertIsNone(self.call("GET", "/status").body["busy"])
        self.run_handles(["@mia"], dry_run=True)
        self.core.wait(5)
        self.assertEqual(seen["send"], {"kind": "send", "profile": ""})
        self.assertIsNone(self.call("GET", "/status").body["busy"])

        body = json.dumps({"dry_run": True, "handles": ["@mia"], "profile": "b"})
        self.make_send(send)
        self.call("POST", "/run", post_headers(body.encode()), body.encode())
        self.core.wait(5)
        self.assertEqual(seen["send"], {"kind": "send", "profile": "b"})

        fake = FakeScan(hold=True)
        self.make_send()
        self.core.scan_chats = fake
        raw = json.dumps({"profile": "c"}).encode()
        self.call("POST", "/scan", post_headers(raw), raw)
        fake.started.wait(5)
        busy = self.call("GET", "/status").body["busy"]
        self.assertEqual(busy, {"kind": "read", "profile": "c"})
        busy["kind"] = "changed"  # a copy: the helper's own record is untouched
        self.assertEqual(self.call("GET", "/status").body["busy"]["kind"], "read")
        fake.release.set()
        self.core.wait(5)
        self.assertIsNone(self.call("GET", "/status").body["busy"])

    def test_a_background_send_signed_out_has_problem_kind_signin(self):
        error = scan.SignInNeeded(sender.SIGN_IN_AGAIN)
        self.make_send(FakeSend(error=error))
        self.run_handles(["@mia"])
        self.core.wait(5)
        last = self.call("GET", "/result").body
        self.assertEqual(
            (last["ok"], last["problem"], last["problem_kind"]),
            (False, sender.SIGN_IN_AGAIN, "signin"),
        )
        self.core.scan_chats = FakeScan(error=scan.SignInNeeded("Sign in needed."))
        self.call("POST", "/scan")
        self.core.wait(5)
        state = self.call("GET", "/scan").body
        self.assertEqual(
            (state["problem"], state["problem_kind"]), ("Sign in needed.", "signin")
        )

    def test_chats_not_shown_has_problem_kind_check(self):
        text = "TikTok did not show your chats. Press Connect to try again."
        self.make_send(FakeSend(error=scan.ChatsNotShown(text)))
        self.run_handles(["@mia"])
        self.core.wait(5)
        last = self.call("GET", "/result").body
        self.assertEqual((last["problem"], last["problem_kind"]), (text, "check"))
        self.core.scan_chats = FakeScan(error=scan.ChatsNotShown(text))
        self.call("POST", "/scan")
        self.core.wait(5)
        state = self.call("GET", "/scan").body
        self.assertEqual((state["problem"], state["problem_kind"]), (text, "check"))

    def test_other_problems_have_an_empty_kind(self):
        self.make_send(FakeSend(error=scan.ScanError("Window closed.")))
        self.run_handles(["@mia"])
        self.core.wait(5)
        self.assertEqual(self.call("GET", "/result").body["problem_kind"], "")
        self.make_send(FakeSend(error=RuntimeError("secret path")))
        self.run_handles(["@mia"])
        self.core.wait(5)
        last = self.call("GET", "/result").body
        self.assertEqual(last["problem_kind"], "")
        self.assertNotIn("secret", json.dumps(last))
        self.make_send()  # a finished send
        self.run_handles(["@mia"])
        self.core.wait(5)
        self.assertEqual(self.call("GET", "/result").body["problem_kind"], "")
        for error in (scan.ScanError("Sign in please."), RuntimeError("x"), None):
            with self.subTest(error=error):
                self.core.scan_chats = FakeScan(error=error)
                self.call("POST", "/scan")
                self.core.wait(5)
                self.assertEqual(self.call("GET", "/scan").body["problem_kind"], "")


class ClobberingGate:
    """A read gate that, as another read would right after, clears the shared
    stats when it is let go."""

    def __init__(self):
        self._lock = threading.Lock()

    def acquire(self, timeout=-1):
        return self._lock.acquire(timeout=timeout)

    def release(self):
        scan.LAST_STATS.clear()
        self._lock.release()


class FakePool:
    """Stands in for warm.WarmPool and records what the helper asks of it."""

    def __init__(self, result=None, unavailable=False, call_job=False):
        self.result = result
        self.unavailable = unavailable
        self.call_job = call_job
        self.calls = []
        self.beats = []  # (profile, power, mode) of each beat
        self.account_args = []  # (accounts, all_on_battery) of each beat
        self.policy = warm.policy_for("auto", None, None)
        self.busy = None
        self.entry_state = "opening"  # the state of the one window a beat lists
        self.page = "page"  # what a job gets as its page
        self.window = warm.WarmWindow("a1b2c3d4", "/p/a1b2c3d4")  # and as its window

    def beat(
        self, profile, *, power=None, mode="auto", accounts=None, all_on_battery=False
    ):
        return self.beat_with_policy(
            profile,
            power=power,
            mode=mode,
            accounts=accounts,
            all_on_battery=all_on_battery,
        )[0]

    def beat_with_policy(
        self, profile, *, power=None, mode="auto", accounts=None, all_on_battery=False
    ):
        self.calls.append(("beat", profile))
        self.beats.append((profile, power, mode))
        self.account_args.append((accounts, all_on_battery))
        self.policy = warm.policy_for(mode, *(power or (None, None)))
        entries = [{"profile": profile, "state": self.entry_state, "problem": ""}]
        return entries, self.policy

    def run_in(self, profile, job, should_stop):
        self.calls.append(("run_in", profile))
        if self.unavailable:
            raise warm.WarmUnavailable("none")
        if self.call_job:
            return job(
                self.page, "context", "sel", should_stop, {"1": "x"}, self.window
            )
        return self.result

    def close(self, profile=None):
        self.calls.append(("close", profile))
        return 1

    def wait_closed(self, profile=None, wait_s=0):
        self.calls.append(("wait_closed", profile))
        return True

    def close_all(self, wait_s):
        self.calls.append(("close_all", wait_s))

    def clear_problem(self, profile):
        self.calls.append(("clear_problem", profile))

    def resume(self):
        self.calls.append(("resume",))

    def state(self):
        return [{"profile": "a1b2c3d4", "state": "ready", "problem": ""}]

    def names(self):
        return [c[0] for c in self.calls]


class WarmTests(CoreCase):
    def make_warm(self, pool=None, installed=True, send=None):
        scan.LAST_STATS.clear()
        self.pool = pool or FakePool()
        self.fake = FakeScan()
        self.send = send or FakeSend()
        self.make(bot=FakeBot(hold=True))
        self.core.warm_pool = self.pool
        self.core.scan_chats = self.fake
        self.core.send_chats = self.send
        self.core.scan_installed = lambda: installed
        return self.core

    def post(self, path, payload=None, raw=None):
        body = raw if raw is not None else json.dumps(payload or {}).encode()
        return self.call("POST", path, post_headers(body), body)

    def read(self, payload):
        self.assertEqual(self.post("/scan", payload).status, 202)
        self.core.wait(5)

    def test_warm_needs_token_origin_and_host(self):
        self.make_warm()
        for path in ("/warm", "/warm/close"):
            for bad in (
                {"authorization": None},
                {"authorization": "Bearer nope"},
                {"origin": "https://evil.example"},
                {"origin": None},
                {"host": "evil.example"},
            ):
                with self.subTest(path=path, bad=bad):
                    headers = good_headers(**{"content-length": "2", **bad})
                    response = self.call("POST", path, headers, b"{}")
                    self.assertEqual(response.status, 403)
        self.assertEqual(self.pool.calls, [])
        self.assertEqual(self.call("GET", "/warm").status, 405)
        self.assertEqual(self.call("GET", "/warm/close").status, 405)
        self.assertEqual(self.post("/warm", {"profile": "ab12"}).status, 200)

    def test_warm_body_over_the_cap_is_413_and_not_read(self):
        self.make_warm()
        reads = []
        for path in ("/warm", "/warm/close"):
            headers = good_headers(**{"content-length": "1025"})
            response = self.core.handle(
                "POST", path, headers, lambda n: reads.append(n) or b"{}"
            )
            self.assertEqual((path, response.status), (path, 413))
            self.assertEqual(reads, [])
        body = b'{"profile": "ab12", "pad": "' + b"x" * (1024 - 30) + b'"}'
        self.assertEqual(len(body), 1024)
        self.assertEqual(self.post("/warm", raw=body).status, 200)
        self.assertEqual(self.pool.calls, [("beat", "ab12")])

    def test_warm_bad_profile_is_400(self):
        self.make_warm()
        for path in ("/warm", "/warm/close"):
            for bad in ("../x", "A", "a" * 17, "a b", 5, ["a"]):
                with self.subTest(path=path, bad=bad):
                    self.assertEqual(self.post(path, {"profile": bad}).status, 400)
            for raw in (b"[1]", b"null", b"nope", b'"x"'):
                with self.subTest(path=path, raw=raw):
                    self.assertEqual(self.post(path, raw=raw).status, 400)
            headers = good_headers(**{"content-length": "x1"})
            self.assertEqual(self.call("POST", path, headers).status, 400)
        self.assertEqual(self.pool.calls, [])

    def test_warm_unknown_keys_are_ignored(self):
        self.make_warm()
        response = self.post("/warm", {"profile": "ab12", "battery": 3, "x": [1]})
        self.assertEqual(response.status, 200)
        self.assertEqual(
            response.body,
            {
                "warm": [{"profile": "ab12", "state": "opening", "problem": ""}],
                "policy": {
                    "keep_warm": True,
                    "full_power": True,
                    "idle_s": warm.IDLE_PLUGGED_S,
                    "top_refresh": True,
                },
            },
        )
        self.assertEqual(
            self.post("/warm/close", {"profile": "ab12", "y": 1}).status, 202
        )
        self.assertEqual(self.pool.calls, [("beat", "ab12"), ("close", "ab12")])
        # no body: the first account's folder; close without a profile closes all
        self.pool.calls.clear()
        self.assertEqual(self.call("POST", "/warm").status, 200)
        self.assertEqual(self.call("POST", "/warm/close").body, {"closing": 1})
        self.assertEqual(self.pool.calls, [("beat", ""), ("close", None)])

    def test_warm_power_must_be_bools_and_a_level(self):
        self.make_warm()
        good = (
            None,
            {},
            {"charging": None, "level": None},
            {"charging": True, "level": 1},
            {"charging": False, "level": 0.5, "extra": 1},
        )
        for power in good:
            with self.subTest(power=power):
                body = {"profile": "ab12", "power": power}
                self.assertEqual(self.post("/warm", body).status, 200)
        self.assertEqual(self.post("/warm", {"profile": "ab12"}).status, 200)
        self.pool.calls.clear()
        bad = (
            "yes",
            5,
            [True],
            True,
            {"charging": "true"},
            {"charging": 1},
            {"charging": 0, "level": 0.5},
            {"level": True},
            {"level": "0.5"},
            {"level": [0.5]},
            {"level": {}},
        )
        for power in bad:
            with self.subTest(power=power):
                response = self.post("/warm", {"profile": "ab12", "power": power})
                self.assertEqual(response.status, 400)
                self.assertEqual(
                    response.body, {"error": "power must be charging and level."}
                )
        self.assertEqual(self.pool.calls, [])  # a bad beat is rejected whole

    def test_warm_level_out_of_range_is_400(self):
        self.make_warm()
        for level in (
            "-0.01",
            "1.01",
            "NaN",
            "Infinity",
            "-Infinity",
            "1e999",
            "1" + "0" * 400,
        ):
            with self.subTest(level=level):
                raw = ('{"profile": "ab12", "power": {"level": %s}}' % level).encode()
                response = self.post("/warm", raw=raw)
                self.assertEqual(response.status, 400)
                self.assertEqual(
                    response.body, {"error": "power must be charging and level."}
                )
        for level in ("0", "0.0", "1", "0.2"):
            raw = ('{"profile": "ab12", "power": {"level": %s}}' % level).encode()
            self.assertEqual(self.post("/warm", raw=raw).status, 200)
        self.assertEqual(len(self.pool.beats), 4)

    def test_warm_bad_mode_is_400(self):
        self.make_warm()
        for mode in ("Auto", "always", "", None, 1, True, ["auto"], {}):
            with self.subTest(mode=mode):
                response = self.post("/warm", {"profile": "ab12", "mode": mode})
                self.assertEqual(response.status, 400)
                self.assertEqual(
                    response.body, {"error": "mode must be auto, full or min."}
                )
        self.assertEqual(self.pool.calls, [])
        # /warm/close ignores power and mode
        body = {"profile": "ab12", "mode": "nope", "power": 5}
        self.assertEqual(self.post("/warm/close", body).status, 202)
        for mode in warm.MODES:
            self.assertEqual(
                self.post("/warm", {"profile": "ab12", "mode": mode}).status, 200
            )
        self.assertEqual([b[2] for b in self.pool.beats], list(warm.MODES))

    def test_warm_answer_carries_the_policy(self):
        self.make_warm()
        body = {
            "profile": "ab12",
            "power": {"charging": False, "level": 0.5},
            "mode": "auto",
        }
        response = self.post("/warm", body)
        self.assertEqual(response.status, 200)
        self.assertEqual(self.pool.beats, [("ab12", (False, 0.5), "auto")])
        self.assertEqual(
            response.body["policy"],
            {
                "keep_warm": True,
                "full_power": False,
                "idle_s": warm.IDLE_BATTERY_S,
                "top_refresh": False,
            },
        )
        body["power"]["level"] = 0.1
        policy = self.post("/warm", body).body["policy"]
        self.assertFalse(policy["keep_warm"])
        # no power, no mode: unreadable and auto
        self.assertEqual(self.post("/warm", {"profile": "ab12"}).status, 200)
        self.assertEqual(self.pool.beats[-1], ("ab12", None, "auto"))

    def test_warm_power_level_is_never_logged(self):
        self.make_warm()
        with mock.patch("builtins.print") as printed:
            body = {
                "profile": "zq9xk2",
                "power": {"charging": False, "level": 0.4321},
                "mode": "min",
            }
            self.post("/warm", body)
            self.post("/warm", {**body, "power": {"charging": False, "level": 0.4322}})
            self.post("/warm", {**body, "power": {"level": "0.4323"}})
        text = " ".join(str(a) for c in printed.call_args_list for a in c.args)
        for secret in ("0.432", "4321", "zq9xk2"):
            self.assertNotIn(secret, text)

    def test_warm_accounts_must_be_a_short_list_of_keys(self):
        self.make_warm()
        too_many = ["a1", "b2", "c3", "d4", "e5", "f6"]
        for bad in (
            too_many,
            ["../x"],
            ["A"],
            ["a" * 17],
            [5],
            [None],
            [["a1"]],
            "a1",
            5,
            {"a1": 1},
            None,
        ):
            with self.subTest(bad=bad):
                response = self.post("/warm", {"profile": "ab12", "accounts": bad})
                self.assertEqual(response.status, 400)
                self.assertEqual(
                    response.body,
                    {"error": "accounts must be a short list of profile keys."},
                )
        self.assertEqual(self.pool.calls, [])  # nothing changed
        for good in ([], ["ab12"], ["", "a1"], too_many[:5], ["a1", "a1"]):
            with self.subTest(good=good):
                body = {"profile": "ab12", "accounts": good}
                self.assertEqual(self.post("/warm", body).status, 200)

    def test_warm_accounts_put_the_active_profile_first(self):
        self.make_warm()
        self.post("/warm", {"profile": "b2", "accounts": ["a1", "b2", "c3", "a1"]})
        self.post("/warm", {"profile": "b2", "accounts": []})
        self.post("/warm", {"accounts": ["a1"]})  # the first account is ""
        self.post("/warm", {"profile": "b2"})  # an older site: no list at all
        self.assertEqual(
            [a[0] for a in self.pool.account_args],
            [["b2", "a1", "c3"], ["b2"], ["", "a1"], None],
        )

    def test_warm_all_on_battery_must_be_a_bool(self):
        self.make_warm()
        for bad in (1, 0, "true", None, [], {}, 1.0):
            with self.subTest(bad=bad):
                response = self.post(
                    "/warm", {"profile": "ab12", "all_on_battery": bad}
                )
                self.assertEqual(response.status, 400)
                self.assertEqual(
                    response.body, {"error": "all_on_battery must be true or false."}
                )
        self.assertEqual(self.pool.calls, [])
        for good in (True, False):
            self.post("/warm", {"profile": "ab12", "all_on_battery": good})
        self.post("/warm", {"profile": "ab12"})
        self.assertEqual([a[1] for a in self.pool.account_args], [True, False, False])

    def test_send_for_one_account_uses_its_own_window(self):
        out = {
            "sent": ["@mia"],
            "emoji": [],
            "failed": [],
            "missing": [],
            "problem": "",
        }
        self.make_warm(FakePool(result=out))
        self.post("/warm", {"profile": "aa11", "accounts": ["aa11", "bb22"]})
        self.pool.calls.clear()
        body = json.dumps(
            {"dry_run": False, "handles": ["@mia"], "profile": "bb22"}
        ).encode()
        self.call("POST", "/run", post_headers(body), body)
        self.core.wait(5)
        self.assertEqual(self.pool.calls, [("run_in", "bb22")])  # never aa11's

    def test_the_warm_count_is_logged_when_it_changes_and_nothing_else(self):
        self.make_warm()
        self.pool.entry_state = "ready"
        with mock.patch("builtins.print") as printed:
            body = {
                "profile": "zq9xk2",
                "accounts": ["zq9xk2", "mm77nn"],
                "all_on_battery": True,
                "power": {"charging": False, "level": 0.4321},
            }
            self.post("/warm", body)
            self.post("/warm", body)
            self.pool.entry_state = "opening"
            self.post("/warm", body)
        lines = [" ".join(str(a) for a in c.args) for c in printed.call_args_list]
        self.assertEqual(
            lines, ["Nyro warm windows: 1 open", "Nyro warm windows: 0 open"]
        )
        text = " ".join(lines)
        for secret in ("zq9xk2", "mm77nn", "0.432", "4321", "Bearer"):
            self.assertNotIn(secret, text)

    def test_warm_during_update_is_409(self):
        self.make_warm()
        self.core._updating = True
        for path in ("/warm", "/warm/close"):
            self.assertEqual(self.post(path, {}).status, 409)
        self.assertEqual(self.pool.calls, [])

    def test_warm_is_404_without_a_pool_or_playwright(self):
        self.make_warm(installed=False)
        self.assertEqual(self.post("/warm", {}).status, 404)
        self.assertEqual(self.post("/warm", {}).body, {"error": "Not available."})
        self.core.scan_installed = lambda: True
        self.core.warm_pool = None
        self.assertEqual(self.post("/warm/close", {}).status, 404)
        status = self.call("GET", "/status").body
        self.assertEqual((status["can_warm"], status["warm"]), (False, []))

    def test_status_reports_can_warm_and_windows(self):
        self.make_warm()
        status = self.call("GET", "/status").body
        self.assertTrue(status["can_warm"])
        self.assertEqual(
            status["warm"], [{"profile": "a1b2c3d4", "state": "ready", "problem": ""}]
        )
        self.core.scan_installed = lambda: False
        self.assertFalse(self.call("GET", "/status").body["can_warm"])

    def test_busy_while_a_read_a_send_or_an_update_runs(self):
        self.make_warm()
        self.assertFalse(self.core.busy())
        self.core._updating = True
        self.assertTrue(self.core.busy())
        self.core._updating = False
        self.core._scan["running"] = True
        self.assertTrue(self.core.busy())
        self.core._scan["running"] = False
        self.core._runs[""] = helper.Run(1, "", "send", False)
        self.assertTrue(self.core.busy())

    def test_background_read_uses_the_warm_window(self):
        self.make_warm(FakePool(call_job=True))
        with (
            mock.patch.object(scan, "read_page", return_value=CHATS) as read,
            mock.patch.object(sender, "scroll_to_top") as top,
        ):
            self.read({"background": True, "profile": "a1b2c3d4"})
        self.assertEqual(self.call("GET", "/scan").body["chats"], CHATS)
        self.assertFalse(hasattr(self.fake, "profile"))  # the cold read did not run
        self.assertEqual(self.pool.calls[0], ("run_in", "a1b2c3d4"))
        # to the top before the read, and back to the top after it
        self.assertEqual(top.call_args_list, [mock.call("page", "sel")] * 2)
        self.assertEqual(read.call_args.kwargs["ids"], {"1": "x"})
        self.assertEqual(
            self.call("GET", "/scan").body["stats"]["times"]["launch_ms"], 0
        )
        self.assertNotIn("clear_problem", self.pool.names())

    def test_a_quick_read_passes_known_to_the_warm_window(self):
        self.make_warm(FakePool(call_job=True))
        with (
            mock.patch.object(scan, "read_page", return_value=CHATS) as read,
            mock.patch.object(sender, "scroll_to_top"),
        ):
            self.read({"background": True, "known": ScanTests.KNOWN, "quick": True})
        self.assertEqual(read.call_args.kwargs["known"], ScanTests.KNOWN)
        self.assertTrue(read.call_args.kwargs["quick"])

    QUICK_STATS = {
        "rows": 9,
        "chats": 9,
        "same_name": 0,
        "skipped": 0,
        "rounds": 2,
        "ids": 9,
        "stop": "quick",
        "mode": "quick",
        "partial": True,
        "fallback": "",
        "quick_stop_at": 3,
        "me": "mia_x",
    }

    def reading(self, stats):
        """A read_page stand-in that leaves `stats` in the global, as a read does."""

        def read_page(*args, **kwargs):
            scan.LAST_STATS.clear()
            scan.LAST_STATS.update(stats)
            return CHATS

        return read_page

    def test_a_warm_quick_read_answers_with_t03_stats(self):
        self.make_warm(FakePool(call_job=True))
        with (
            mock.patch.object(
                scan, "read_page", side_effect=self.reading(self.QUICK_STATS)
            ),
            mock.patch.object(sender, "scroll_to_top"),
        ):
            self.read({"background": True, "known": ScanTests.KNOWN, "quick": True})
        state = self.call("GET", "/scan").body
        self.assertEqual(state["chats"], CHATS)
        self.assertEqual(state["me"], "mia_x")
        stats = state["stats"]
        self.assertEqual(
            {k: stats[k] for k in ("mode", "partial", "stop", "fallback")},
            {"mode": "quick", "partial": True, "stop": "quick", "fallback": ""},
        )
        self.assertEqual(stats["quick_stop_at"], 3)
        self.assertEqual(stats["rows"], 9)
        self.assertEqual(stats["times"]["launch_ms"], 0)
        # a quick read that stopped early is not the kept list
        self.assertIsNone(self.pool.window.kept)

    def test_a_kept_answer_carries_the_kept_stats(self):
        pool = FakePool(call_job=True)
        window = pool.window
        window.kept = CHATS
        window.kept_at = window.clock()
        window.kept_count = 0
        window.kept_stats = {
            "rows": 7,
            "chats": 1,
            "stop": "end",
            "mode": "full",
            "partial": False,
            "fallback": "",
            "me": "mia_x",
            "times": {"names_ms": 5},
        }
        pool.page = types.SimpleNamespace(evaluate=lambda script: 0)  # no change
        self.make_warm(pool)
        with (
            mock.patch.object(scan, "read_page") as read,
            mock.patch.object(sender, "scroll_to_top") as top,
        ):
            self.read({"background": True})
        read.assert_not_called()  # answered from memory
        top.assert_not_called()
        state = self.call("GET", "/scan").body
        self.assertEqual(state["chats"], CHATS)
        self.assertEqual(state["me"], "mia_x")
        self.assertEqual(state["stats"]["rows"], 7)
        self.assertEqual(state["stats"]["partial"], False)
        self.assertEqual(state["stats"]["times"], {"names_ms": 5, "launch_ms": 0})
        self.assertEqual(window.kept_stats["times"], {"names_ms": 5})  # untouched

    def test_the_warm_path_takes_its_stats_from_a_copy_not_the_global(self):
        self.make_warm(FakePool(call_job=True))
        with (
            mock.patch.object(
                scan, "read_page", side_effect=self.reading(self.QUICK_STATS)
            ),
            mock.patch.object(sender, "scroll_to_top"),
            mock.patch.object(warm, "READ_GATE", ClobberingGate()),
        ):
            self.read({"background": True, "known": ScanTests.KNOWN, "quick": True})
        self.assertEqual(scan.LAST_STATS, {})  # another read cleared it after
        state = self.call("GET", "/scan").body
        self.assertEqual(state["me"], "mia_x")
        self.assertEqual(state["stats"]["rows"], 9)

    def test_the_cold_path_takes_its_stats_from_a_copy_taken_under_the_gate(self):
        self.make_warm(FakePool(unavailable=True))
        stats = {"rows": 4, "chats": 1, "me": "mia_x", "mode": "full"}

        def cold(should_stop, say, **kwargs):
            scan.LAST_STATS.clear()
            scan.LAST_STATS.update(stats)
            return CHATS

        self.core.scan_chats = cold
        with mock.patch.object(warm, "READ_GATE", ClobberingGate()):
            self.read({"background": True})
        self.assertEqual(scan.LAST_STATS, {})
        state = self.call("GET", "/scan").body
        self.assertEqual((state["me"], state["stats"]["rows"]), ("mia_x", 4))

    def test_warm_entries_carry_seq(self):
        pool = warm.WarmPool(
            profile_dir=lambda key: f"/p/{key}",
            is_busy=lambda: False,
            make_window=FakeWindow,
        )
        self.make_warm(pool)
        entries = self.post("/warm", {"profile": "a1b2c3d4"}).body["warm"]
        self.assertEqual(
            entries,
            [{"profile": "a1b2c3d4", "state": "ready", "problem": "", "seq": 0}],
        )
        pool._windows["a1b2c3d4"].seq = 3
        status = self.call("GET", "/status").body
        self.assertEqual([e["seq"] for e in status["warm"]], [3])
        self.assertIs(type(status["warm"][0]["seq"]), int)

    def test_a_closed_window_while_scrolling_to_the_top_is_a_safe_error(self):
        from playwright.sync_api import Error as PlaywrightError

        self.make_warm(FakePool(call_job=True))
        with (
            mock.patch.object(scan, "read_page", return_value=CHATS) as read,
            mock.patch.object(
                sender, "scroll_to_top", side_effect=PlaywrightError("gone /x/y")
            ),
        ):
            self.read({"background": True})
        read.assert_not_called()
        state = self.call("GET", "/scan").body
        self.assertEqual(state["problem"], scan.WINDOW_CLOSED)
        self.assertFalse(hasattr(self.fake, "profile"))

    def test_read_falls_back_to_a_cold_launch_when_warm_is_unavailable(self):
        self.make_warm(FakePool(unavailable=True))
        self.read({"background": True, "profile": "a1b2c3d4"})
        self.assertEqual(self.fake.profile, "a1b2c3d4")
        self.assertTrue(self.fake.background)
        self.assertEqual(self.call("GET", "/scan").body["chats"], CHATS)
        self.assertEqual(
            self.pool.calls,
            [("run_in", "a1b2c3d4"), ("clear_problem", "a1b2c3d4")],
        )

    def test_a_warm_read_error_shows_its_safe_text(self):
        pool = FakePool()
        pool.run_in = mock.Mock(side_effect=scan.ScanError(warm.CLOSING_TEXT))
        self.make_warm(pool)
        self.read({"background": True})
        state = self.call("GET", "/scan").body
        self.assertEqual(state["problem"], warm.CLOSING_TEXT)
        self.assertFalse(hasattr(self.fake, "profile"))

    def test_connect_closes_the_warm_window_before_launching(self):
        self.make_warm()
        self.read({"profile": "a1b2c3d4"})
        self.assertEqual(
            self.pool.calls,
            [
                ("close", "a1b2c3d4"),
                ("wait_closed", "a1b2c3d4"),
                ("clear_problem", "a1b2c3d4"),
            ],
        )
        self.assertEqual(self.fake.profile, "a1b2c3d4")
        self.assertFalse(self.fake.background)

    def test_connect_does_not_launch_while_the_window_will_not_close(self):
        self.make_warm()
        self.pool.wait_closed = lambda profile=None, wait_s=0: False
        self.read({})
        self.assertEqual(self.call("GET", "/scan").body["problem"], warm.CLOSING_TEXT)
        self.assertFalse(hasattr(self.fake, "profile"))

    def test_send_uses_the_warm_window(self):
        out = {
            "sent": ["@mia"],
            "emoji": [],
            "failed": [],
            "missing": [],
            "problem": "",
        }
        self.make_warm(FakePool(result=out))
        body = json.dumps(
            {"dry_run": False, "handles": ["@mia"], "profile": "a1b2c3d4"}
        ).encode()
        self.assertEqual(
            self.call("POST", "/run", post_headers(body), body).status, 202
        )
        self.core.wait(5)
        self.assertEqual(self.send.calls, [])  # no cold launch
        self.assertEqual(self.pool.calls, [("run_in", "a1b2c3d4")])
        last = self.call("GET", "/result").body
        self.assertEqual((last["sent"], last["ok"]), (1, True))

    def test_a_sign_out_found_mid_send_is_reported_with_the_sends(self):
        out = {
            "sent": ["@mia"],
            "emoji": [],
            "failed": [],
            "missing": [],
            "problem": sender.SIGN_IN_AGAIN,
            "problem_kind": "signin",
        }
        self.make_warm(FakePool(result=out))
        body = json.dumps({"dry_run": False, "handles": ["@mia", "@sam"]}).encode()
        self.call("POST", "/run", post_headers(body), body)
        self.core.wait(5)
        last = self.call("GET", "/result").body
        self.assertEqual((last["sent"], last["problem_kind"]), (1, "signin"))

    def test_the_send_job_works_on_the_open_page_without_loading_it(self):
        self.make_warm(FakePool(call_job=True))
        body = json.dumps({"dry_run": True, "handles": ["@mia"]}).encode()
        with mock.patch.object(sender, "send_on_page", return_value={}) as send:
            self.call("POST", "/run", post_headers(body), body)
            self.core.wait(5)
        kwargs = send.call_args.kwargs
        self.assertIs(kwargs["navigate"], False)
        self.assertTrue(kwargs["background"])
        self.assertEqual(send.call_args.args[3:5], (["@mia"], True))

    def test_a_send_falls_back_to_a_cold_launch_when_warm_is_unavailable(self):
        self.make_warm(FakePool(unavailable=True))
        body = json.dumps({"dry_run": False, "handles": ["@mia"]}).encode()
        self.call("POST", "/run", post_headers(body), body)
        self.core.wait(5)
        self.assertEqual(self.send.calls, [(False, ["@mia"])])
        self.assertEqual(self.pool.calls, [("run_in", ""), ("clear_problem", "")])

    def test_quit_closes_warm_windows(self):
        self.make_warm()
        self.core.on_quit = lambda: self.pool.calls.append(("on_quit",))
        self.assertEqual(self.call("POST", "/quit").status, 202)
        self.assertEqual(
            self.pool.calls, [("close_all", warm.CLOSE_WAIT_S), ("on_quit",)]
        )

    def test_an_update_closes_warm_windows_first(self):
        self.make_warm()
        order = self.pool.calls
        self.core.apply_update = lambda site, version: (
            order.append(("apply",)) or {"updated": False}
        )
        self.core.on_restart = lambda: None
        self.assertEqual(self.call("POST", "/update").status, 200)
        # nothing was swapped in, so windows may open again
        self.assertEqual(
            order, [("close_all", warm.CLOSE_WAIT_S), ("apply",), ("resume",)]
        )

    def test_nothing_secret_is_logged_by_the_warm_window(self):
        self.make_warm(FakePool(call_job=True))
        with (
            mock.patch("builtins.print") as printed,
            mock.patch.object(scan, "read_page", return_value=CHATS),
            mock.patch.object(sender, "scroll_to_top"),
            mock.patch.object(sender, "send_on_page", return_value={}),
        ):
            self.post("/warm", {"profile": "zq9xk2"})
            self.read({"background": True, "profile": "zq9xk2"})
            body = json.dumps(
                {"dry_run": False, "handles": ["@secretname"], "profile": "zq9xk2"}
            ).encode()
            self.call("POST", "/run", post_headers(body), body)
            self.core.wait(5)
            self.post("/warm/close", {"profile": "zq9xk2"})
        text = " ".join(str(a) for c in printed.call_args_list for a in c.args)
        for secret in ("zq9xk2", "secretname", "Mia", "tiktok.com", "Bearer"):
            self.assertNotIn(secret, text)


class ProfileFolderTests(CoreCase):
    def test_the_first_account_keeps_the_original_folder(self):
        from laptop import helper

        self.assertEqual(helper.profile_dir().name, "tiktok-profile")
        self.assertEqual(helper.profile_dir("ab12").name, "tiktok-profile-ab12")

    def test_only_short_lowercase_keys_are_accepted(self):
        from laptop import helper

        self.assertEqual(helper.clean_profile(None), "")
        self.assertEqual(helper.clean_profile(""), "")
        self.assertEqual(helper.clean_profile("ab12cd34"), "ab12cd34")
        for bad in ("..", "a/b", "AB", "a" * 17, 3):
            self.assertIsNone(helper.clean_profile(bad))


class HeldSend:
    """A send_chats that waits for its release, per profile, and records stops."""

    def __init__(self, times=None):
        self.started = {}
        self.release = {}
        self.stops = {}
        self.fail = set()
        self.times = times
        self.lock = threading.Lock()

    def event(self, table, profile):
        with self.lock:
            return table.setdefault(profile, threading.Event())

    def __call__(
        self, dry_run, should_stop, handles, emoji_only=False, profile="", out=None
    ):
        self.stops[profile] = should_stop
        self.event(self.started, profile).set()
        self.event(self.release, profile).wait(5)
        if profile in self.fail:
            raise RuntimeError("boom " + profile)
        out["sent"].extend(handles)
        out["problem"] = ""
        if self.times is not None:
            out["times"] = self.times
        return out

    def wait_started(self, profile):
        return self.event(self.started, profile).wait(5)

    def let_go(self, profile):
        self.event(self.release, profile).set()


A, B, C = "a1b2c3d4", "b1b2c3d4", "c1b2c3d4"


class TogetherTests(CoreCase):
    def setUp(self):
        self.held = HeldSend()
        self.make(gui=False, images=make_images(names=()))
        self.core.send_chats = self.held
        self.core.scan_installed = lambda: True

    def tearDown(self):
        for profile in (A, B, C, ""):
            self.held.let_go(profile)
        self.core.wait(5)

    def start(self, profile, together=True, handles=("@mia",), **extra):
        payload = {"dry_run": False, "handles": list(handles), **extra}
        if profile is not None:
            payload["profile"] = profile
        if together is not None:
            payload["together"] = together
        body = json.dumps(payload).encode()
        return self.call("POST", "/run", post_headers(body), body)

    def stop(self, payload=None):
        body = b"" if payload is None else json.dumps(payload).encode()
        headers = post_headers(body) if body else good_headers()
        return self.call("POST", "/stop", headers, body)

    def status(self):
        return self.call("GET", "/status").body

    def finish(self, *profiles):
        """Let these sends end and wait until /status lists them as done."""
        for profile in profiles:
            self.held.let_go(profile)
        for _ in range(250):
            done = {r["profile"] for r in self.status()["runs"] if r["state"] == "done"}
            if done.issuperset(profiles):
                return
            threading.Event().wait(0.02)
        self.fail("the sends did not finish")

    def test_two_together_sends_for_two_profiles_run_at_once(self):
        first, second = self.start(A), self.start(B)
        self.assertEqual((first.status, second.status), (202, 202))
        self.assertEqual((first.body["run"], second.body["run"]), (1, 2))
        self.assertTrue(self.held.wait_started(A) and self.held.wait_started(B))
        status = self.status()
        self.assertTrue(status["running"])
        self.assertEqual([r["profile"] for r in status["runs"]], [A, B])
        self.assertEqual({r["state"] for r in status["runs"]}, {"running"})
        self.assertTrue(self.core.busy())

    def test_a_together_send_for_the_same_profile_is_409(self):
        self.assertEqual(self.start(A).status, 202)
        self.assertEqual(self.start(A).status, 409)

    def test_a_third_together_send_is_409(self):
        self.assertEqual(self.start(A).status, 202)
        self.assertEqual(self.start(B).status, 202)
        self.assertEqual(self.start(C).status, 409)

    def test_a_send_without_together_is_409_while_any_send_runs(self):
        self.assertEqual(self.start(A).status, 202)
        self.assertEqual(self.start(B, together=False).status, 409)
        self.assertEqual(self.start(B, together=None).status, 409)

    def test_a_together_send_is_409_while_an_exclusive_run_goes(self):
        self.assertEqual(self.start(A, together=False).status, 202)
        self.assertEqual(self.start(B).status, 409)

    def test_a_read_and_an_update_are_409_while_together_sends_run(self):
        self.core.scan_chats = FakeScan()
        self.core.apply_update = lambda site, version: {"updated": False}
        self.core.on_restart = lambda: None
        self.assertEqual(self.start(A).status, 202)
        self.assertEqual(self.start(B).status, 202)
        self.assertEqual(self.call("POST", "/scan").status, 409)
        self.assertEqual(self.call("POST", "/update").status, 409)

    def test_a_together_send_is_409_while_a_read_runs(self):
        self.core._scan["running"] = True
        self.assertEqual(self.start(A).status, 409)
        self.core._scan["running"] = False

    def test_together_must_be_a_bool_and_needs_handles(self):
        for bad in ("yes", 1, None, [True]):
            with self.subTest(bad=bad):
                body = json.dumps(
                    {"dry_run": False, "handles": ["@mia"], "together": bad}
                ).encode()
                response = self.call("POST", "/run", post_headers(body), body)
                self.assertEqual(response.status, 400)
        body = json.dumps({"dry_run": True, "together": True}).encode()
        response = self.call("POST", "/run", post_headers(body), body)
        self.assertEqual(response.status, 400)
        self.assertEqual(response.body, {"error": "together needs a list of chats."})
        body = json.dumps(
            {"dry_run": False, "handles": ["@mia"], "together": 1}
        ).encode()
        response = self.call("POST", "/run", post_headers(body), body)
        self.assertEqual(response.body, {"error": "together must be true or false."})
        self.assertEqual(self.held.started, {})

    def test_stop_with_a_profile_stops_only_that_run(self):
        self.start(A)
        self.start(B)
        self.held.wait_started(A)
        self.held.wait_started(B)
        response = self.stop({"profile": A})
        self.assertEqual((response.status, response.body), (202, {"stopping": True}))
        self.assertTrue(self.held.stops[A]())
        self.assertFalse(self.held.stops[B]())

    def test_stop_with_the_default_profile_stops_only_that_run(self):
        self.start("")
        self.start(B)
        self.held.wait_started("")
        self.held.wait_started(B)
        response = self.stop({"profile": ""})
        self.assertEqual((response.status, response.body), (202, {"stopping": True}))
        self.assertTrue(self.held.stops[""]())
        self.assertFalse(self.held.stops[B]())

    def test_stop_for_a_profile_with_no_run_is_harmless(self):
        self.start(A)
        response = self.stop({"profile": B})
        self.assertEqual((response.status, response.body), (200, {"stopping": False}))
        self.held.wait_started(A)
        self.assertFalse(self.held.stops[A]())

    def test_stop_without_a_body_stops_every_run(self):
        self.start(A)
        self.start(B)
        self.held.wait_started(A)
        self.held.wait_started(B)
        self.assertEqual(self.stop().status, 202)
        self.assertTrue(self.held.stops[A]() and self.held.stops[B]())

    def test_stop_with_a_bad_profile_is_400(self):
        self.start(A)
        for bad in ("../x", "A", "a" * 17, 5):
            with self.subTest(bad=bad):
                self.assertEqual(self.stop({"profile": bad}).status, 400)
        self.assertEqual(self.stop(["x"]).status, 400)
        self.held.wait_started(A)
        self.assertFalse(self.held.stops[A]())

    def test_stop_body_is_capped(self):
        body = b"x" * (helper.WARM_MAX_BODY + 1)
        response = self.call("POST", "/stop", post_headers(body), body)
        self.assertEqual(response.status, 413)

    def test_each_result_lands_in_runs_under_its_own_id_and_profile(self):
        self.start(A, handles=["@mia"])
        self.start(B, handles=["@sam", "@kit"])
        self.held.wait_started(B)
        self.finish(A)
        runs = {r["profile"]: r for r in self.status()["runs"]}
        self.assertEqual(runs[A]["state"], "done")
        self.assertEqual(runs[A]["id"], 1)
        self.assertEqual(runs[A]["last"]["sent_handles"], ["@mia"])
        self.assertEqual(runs[B]["state"], "running")
        self.finish(B)
        runs = {r["profile"]: r for r in self.status()["runs"]}
        self.assertEqual(runs[B]["id"], 2)
        self.assertEqual(runs[B]["last"]["sent_handles"], ["@sam", "@kit"])
        self.assertEqual(
            self.call("GET", "/result").body["sent_handles"], ["@sam", "@kit"]
        )
        self.assertEqual(self.status()["last"]["sent_handles"], ["@sam", "@kit"])

    def test_one_exclusive_run_keeps_the_old_status_shape(self):
        self.start(A, together=None, handles=["@mia", "@sam"])
        self.held.wait_started(A)
        status = self.status()
        self.assertTrue(status["running"])
        self.assertEqual(status["busy"], {"kind": "send", "profile": A})
        self.assertIsNone(status["progress"] and None)
        self.assertEqual(status["progress"], {"done": 0, "total": 2})
        self.assertIsNone(status["last"])
        self.assertTrue(status["can_send_together"])
        self.assertEqual(status["max_together"], 2)
        self.finish(A)
        status = self.status()
        self.assertFalse(status["running"])
        self.assertIsNone(status["busy"])
        self.assertIsNone(status["progress"])
        self.assertEqual(status["last"]["sent"], 2)

    def test_a_new_run_replaces_its_profiles_done_entry_and_done_entries_are_capped(
        self,
    ):
        self.held.let_go("")
        for n in range(helper.MAX_DONE + 2):
            profile = f"p{n}"
            self.held.let_go(profile)
            self.assertEqual(self.start(profile, together=None).status, 202)
            self.core.wait(5)
        runs = self.status()["runs"]
        self.assertEqual(len(runs), helper.MAX_DONE)
        self.assertEqual(runs[-1]["profile"], f"p{helper.MAX_DONE + 1}")
        self.assertNotIn("p0", [r["profile"] for r in runs])
        self.assertEqual(self.start("p6", together=None).status, 202)
        self.core.wait(5)
        runs = self.status()["runs"]
        self.assertEqual([r["profile"] for r in runs].count("p6"), 1)
        self.assertEqual(runs[-1]["id"], helper.MAX_DONE + 3)

    def test_a_crash_in_one_run_leaves_the_other_running(self):
        self.held.fail.add(A)
        self.start(A)
        self.start(B)
        self.held.wait_started(B)
        self.finish(A)
        runs = {r["profile"]: r for r in self.status()["runs"]}
        self.assertEqual(runs[A]["state"], "done")
        self.assertFalse(runs[A]["last"]["ok"])
        self.assertNotIn("boom", json.dumps(runs[A]["last"]))
        self.assertEqual(runs[B]["state"], "running")
        self.assertTrue(self.status()["running"])

    def test_together_sends_each_use_their_own_warm_window(self):
        inside = {}
        both = threading.Barrier(2, timeout=5)

        class Pool(FakePool):
            def run_in(pool, profile, job, should_stop):
                inside[profile] = threading.current_thread().name
                both.wait()  # only passes when both profiles are in run_in at once
                return {
                    "sent": ["@mia"],
                    "emoji": [],
                    "failed": [],
                    "problem": "",
                }

        self.core.warm_pool = Pool()
        self.assertEqual(self.start(A).status, 202)
        self.assertEqual(self.start(B).status, 202)
        self.core.wait(5)
        self.assertEqual(set(inside), {A, B})
        self.assertNotEqual(inside[A], inside[B])
        self.assertEqual(self.held.started, {})  # no cold launch

    def test_no_warm_window_opens_while_together_sends_run(self):
        seen = []
        self.core.warm_pool = FakePool()
        self.core.warm_pool.busy = None
        self.start(A)
        self.start(B)
        seen.append(self.core.busy())
        self.assertEqual(seen, [True])

    def test_no_profile_key_or_handle_is_logged_by_together_runs(self):
        with mock.patch("builtins.print") as printed:
            self.start(A, handles=["@mia"])
            self.start(B, handles=["@sam"])
            self.finish(A, B)
        text = " ".join(str(a) for c in printed.call_args_list for a in c.args)
        for secret in (A, B, "@mia", "@sam"):
            self.assertNotIn(secret, text)

    def test_status_version_is_40(self):
        self.assertEqual(self.status()["version"], 40)


class SendTimesTests(CoreCase):
    TIMES = {
        "open_ms": 1200,
        "pause_ms": 30000,
        "scroll_ms": 500,
        "chat_ms": 2000,
        "total_ms": 60000,
        "passes": 2,
    }

    def run_with(self, times, **missing):
        held = HeldSend(times)
        held.let_go("")
        self.make(gui=False, images=make_images(names=()))
        self.core.send_chats = held
        self.core.scan_installed = lambda: True
        body = json.dumps({"dry_run": False, "handles": ["@mia"]}).encode()
        with mock.patch("builtins.print") as printed:
            self.call("POST", "/run", post_headers(body), body)
            self.core.wait(5)
        return self.call("GET", "/result").body, printed

    def test_send_times_pass_through_and_bad_values_are_dropped(self):
        bad = {
            **self.TIMES,
            "open_ms": True,
            "pause_ms": -1,
            "scroll_ms": 1.5,
            "chat_ms": "9",
            "total_ms": helper.MAX_TIME_MS + 1,
            "passes": True,
            "extra": 7,
        }
        self.assertEqual(helper.clean_send_times(self.TIMES), self.TIMES)
        self.assertEqual(helper.clean_send_times(bad), {})
        self.assertEqual(helper.clean_send_times({"passes": 3, "x": 1}), {"passes": 3})
        for value in (None, "x", [1], 5):
            self.assertEqual(helper.clean_send_times(value), {})

    def test_times_reach_the_result_and_the_log_as_numbers(self):
        last, printed = self.run_with(self.TIMES)
        self.assertEqual(last["stats"], {"times": self.TIMES})
        lines = [c.args[0] for c in printed.call_args_list]
        self.assertRegex(lines[-1], r"^Nyro sent 1 of 1 chats in \d+ s$")
        self.assertRegex(lines[0], r"^Nyro send times \(ms\): (\w+ \d+(, )?)+$")

    def test_a_send_without_times_has_no_stats(self):
        last, printed = self.run_with(None)
        self.assertNotIn("stats", last)
        self.assertEqual(len(printed.call_args_list), 1)
