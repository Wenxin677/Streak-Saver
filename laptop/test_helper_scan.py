import threading

from laptop import scan
from laptop.test_helper import CoreCase, FakeBot, good_headers

CHATS = [{"handle": "@mia", "name": "Mia", "preview": "hi"}]


class FakeScan:
    def __init__(self, chats=None, error=None, hold=False):
        self.chats = CHATS if chats is None else chats
        self.error = error
        self.started = threading.Event()
        self.release = threading.Event()
        if not hold:
            self.release.set()

    def __call__(self, should_stop, say):
        self.should_stop = should_stop
        say("login")
        self.started.set()
        self.release.wait(5)
        if self.error:
            raise self.error
        return self.chats


class ScanTests(CoreCase):
    def make_scan(self, fake=None, installed=True):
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
            {"running": False, "phase": "done", "chats": CHATS, "problem": ""},
        )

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
