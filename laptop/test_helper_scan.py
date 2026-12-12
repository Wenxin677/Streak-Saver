import json
import threading
from unittest import mock

from laptop import scan
from laptop.test_helper import (
    CoreCase,
    FakeBot,
    good_headers,
    make_images,
    post_headers,
)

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
            {"running": False, "phase": "", "chats": None, "problem": ""},
        )

    def test_a_deeply_nested_scan_body_is_refused_with_400(self):
        self.make_scan()
        body = b"[" * 50000 + b"]" * 50000
        response = self.call("POST", "/scan", post_headers(body), body)
        self.assertEqual(response.status, 400)
        self.assertEqual(response.body["error"], "Send a JSON body.")
        self.assertFalse(self.fake.started.is_set())

    def test_status_version_is_31(self):
        self.make_scan()
        self.assertEqual(self.call("GET", "/status").body["version"], 31)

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
