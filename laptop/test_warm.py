"""The warm window and its pool, with a fake window and a fake clock."""

import threading
import time
import types
import unittest
from unittest import mock

from laptop import scan, warm


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class FakeWindow:
    """Stands in for WarmWindow: no thread, no browser."""

    made = []

    def __init__(self, key, path):
        self.key = key
        self.path = path
        self.state = "off"
        self.problem = ""
        self.loaded_at = 1000.0
        self.beat_at = 0.0
        self.closed_for = []
        self.reloads = 0
        self.runs = []
        self.run_error = None
        FakeWindow.made.append(self)

    def start(self):
        self.state = "ready"

    def close(self, reason):
        self.closed_for.append(reason)
        if self.state != "busy":
            self.state = "closing"

    def reload(self):
        self.reloads += 1

    def join(self, timeout=None):
        if self.state == "closing":
            self.state = "off"

    def run(self, job, should_stop, timeout):
        if self.run_error:
            raise self.run_error
        self.runs.append(job)
        return job()


class Setup(unittest.TestCase):
    def setUp(self):
        FakeWindow.made = []
        self.clock = Clock()
        self.busy = False
        self.pool = warm.WarmPool(
            profile_dir=lambda key: f"/p/{key}",
            is_busy=lambda: self.busy,
            make_window=FakeWindow,
            clock=self.clock,
        )

    def last(self):
        return FakeWindow.made[-1]


class PoolTests(Setup):
    def test_a_beat_opens_one_window_when_nothing_runs(self):
        entries = self.pool.beat("a")
        self.pool.beat("a")
        self.assertEqual(len(FakeWindow.made), 1)
        self.assertEqual(FakeWindow.made[0].path, "/p/a")
        self.assertEqual(entries, [{"profile": "a", "state": "ready", "problem": ""}])

    def test_a_beat_while_a_run_is_going_opens_nothing(self):
        self.busy = True
        self.assertEqual(self.pool.beat("a"), [])
        self.assertEqual(FakeWindow.made, [])
        self.busy = False
        self.pool.beat("a")  # the next beat opens it
        self.assertEqual(len(FakeWindow.made), 1)

    def test_the_window_closes_after_ten_idle_minutes(self):
        self.pool.beat("a")
        self.clock.now += warm.IDLE_PLUGGED_S - 1
        self.pool.tick()
        self.assertEqual(self.last().closed_for, [])
        self.clock.now += 2
        self.pool.tick()
        self.assertEqual(self.last().closed_for, ["idle"])

    def test_an_idle_window_is_not_closed_during_a_job(self):
        self.pool.beat("a")
        window = self.last()
        window.state = "busy"
        self.clock.now += warm.IDLE_PLUGGED_S + 100
        self.pool.tick()
        self.assertEqual(window.closed_for, [])
        window.state = "ready"  # the job ended
        self.pool.tick()
        self.assertEqual(window.closed_for, ["idle"])

    def test_a_stale_window_reloads_between_jobs(self):
        self.pool.beat("a")
        window = self.last()
        self.clock.now += warm.STALE_S + 1
        window.beat_at = self.clock.now  # the owner is still here
        window.state = "busy"
        self.pool.tick()
        self.assertEqual(window.reloads, 0)  # never during a job
        window.state = "ready"
        self.pool.tick()
        self.assertEqual(window.reloads, 1)
        self.assertEqual(window.closed_for, [])

    def test_run_in_waits_for_a_closing_window_before_falling_back(self):
        self.pool.beat("a")
        window = self.last()
        window.state = "closing"
        with mock.patch.object(window, "join", wraps=window.join) as join:
            with self.assertRaises(warm.WarmUnavailable):
                self.pool.run_in("a", lambda: 1, lambda: False)
        join.assert_called_once()
        self.assertEqual(window.state, "off")

    def test_run_in_fails_when_a_closing_window_does_not_finish(self):
        self.pool.beat("a")
        window = self.last()
        window.state = "closing"
        window.join = lambda timeout=None: None
        with self.assertRaises(scan.ScanError) as caught:
            self.pool.run_in("a", lambda: 1, lambda: False)
        self.assertEqual(str(caught.exception), warm.CLOSING_TEXT)

    def test_a_beat_for_another_profile_closes_the_old_window_first(self):
        self.pool.beat("a")
        old = self.last()
        old.join = lambda timeout=None: None  # the close takes a while
        self.pool.beat("b")
        self.assertEqual(old.closed_for, ["asked"])
        self.assertEqual(len(FakeWindow.made), 1)  # nothing for b yet
        old.state = "off"
        self.pool.beat("b")
        self.assertEqual(len(FakeWindow.made), 2)
        self.assertEqual(self.last().key, "b")

    def test_a_signed_out_profile_is_not_reopened_until_cleared(self):
        self.pool.beat("a")
        window = self.last()
        window.problem = "signin"
        window.state = "off"
        entries = self.pool.beat("a")
        self.assertEqual(len(FakeWindow.made), 1)
        self.assertEqual(
            entries, [{"profile": "a", "state": "off", "problem": "signin"}]
        )
        self.pool.clear_problem("a")
        self.pool.beat("a")
        self.assertEqual(len(FakeWindow.made), 2)

    def test_a_beat_after_close_all_opens_nothing_until_resumed(self):
        self.pool.beat("a")
        self.pool.close_all(0)
        self.pool.state()
        self.assertEqual(self.pool.beat("a"), [])
        self.pool.tick()
        self.assertEqual(len(FakeWindow.made), 1)
        self.pool.resume()
        self.pool.beat("a")
        self.assertEqual(len(FakeWindow.made), 2)

    def test_only_the_last_eight_problems_are_remembered(self):
        for n in range(warm.MAX_PROBLEMS + 3):
            self.pool.beat(f"p{n}")
            window = self.last()
            window.problem = "check"
            window.state = "off"
            self.pool.tick()
        listed = [entry["profile"] for entry in self.pool.state()]
        self.assertEqual(len(listed), warm.MAX_PROBLEMS)
        self.assertNotIn("p0", listed)
        self.assertIn(f"p{warm.MAX_PROBLEMS + 2}", listed)

    def test_a_run_that_starts_after_the_busy_check_still_finds_the_window(self):
        """tick() holds the pool lock from its busy check to the new window, so
        a run that sets its flag right after the check meets that window."""
        calls = []

        def busy():
            if not calls:  # the run starts just after this answer
                runner = threading.Thread(
                    target=lambda: calls.append(self.pool.close("a"))
                )
                calls.append(runner)
                runner.start()
                runner.join(0.2)  # it must wait for the pool lock
                self.assertTrue(runner.is_alive())
            return False

        self.pool = warm.WarmPool(
            profile_dir=lambda key: f"/p/{key}",
            is_busy=busy,
            make_window=FakeWindow,
            clock=self.clock,
        )
        self.pool.beat("a")
        calls[0].join(5)
        self.assertEqual(calls[1], 1)  # it saw the window and asked it to close
        self.assertEqual(self.last().closed_for, ["asked"])


class FakePage:
    def __init__(self, ctx):
        self.ctx = ctx
        self.url = "https://www.tiktok.com/messages?lang=en"

    def on(self, *a):
        pass

    def goto(self, *a, **k):
        pass

    def is_closed(self):
        return False

    def locator(self, _css):
        return types.SimpleNamespace(count=lambda: 1)


class FakeContext:
    def __init__(self):
        self.signed_in = True
        self.closes = 0
        self.pages = [FakePage(self)]

    def cookies(self):
        return [{"name": "sid"}] if self.signed_in else []

    def close(self):
        self.closes += 1


class FakePlaywright:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class RealWindowTests(unittest.TestCase):
    """The owner thread, with a fake browser and no wait for real rows."""

    def setUp(self):
        self.ctx = FakeContext()
        self.sel = types.SimpleNamespace(
            SESSION_COOKIE="sid",
            CHAT_ROW="row",
            MESSAGES_URL="https://www.tiktok.com/messages?lang=en",
        )
        patches = [
            mock.patch("playwright.sync_api.sync_playwright", FakePlaywright),
            mock.patch.object(scan, "wait_for_chats"),
            mock.patch.object(warm, "_log"),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.windows = []

    def window(self):
        win = warm.WarmWindow(
            "a",
            "/p/a",
            launcher=lambda pw, path, background=False: self.ctx,
            selectors=self.sel,
        )
        self.windows.append(win)
        self.addCleanup(win.close, "quit")
        self.addCleanup(win.join, 5)
        win.start()
        return win

    def pool(self):
        pool = warm.WarmPool(
            profile_dir=lambda key: f"/p/{key}",
            is_busy=lambda: False,
            make_window=lambda key, path: self.window(),
        )
        return pool

    def test_a_close_asked_during_a_job_happens_after_it(self):
        win = self.window()
        started, release = threading.Event(), threading.Event()

        def job(page, context, sel, stop, ids, window):
            started.set()
            release.wait(5)
            return "done"

        result = []
        runner = threading.Thread(
            target=lambda: result.append(win.run(job, lambda: False, 5))
        )
        runner.start()
        self.assertTrue(started.wait(5))
        win.close("asked")
        self.assertEqual(win.state, "busy")
        self.assertEqual(self.ctx.closes, 0)
        release.set()
        runner.join(5)
        win.join(5)
        self.assertEqual(result, ["done"])
        self.assertEqual(win.state, "off")
        self.assertEqual(self.ctx.closes, 1)

    def test_run_in_falls_back_when_the_window_is_signed_out(self):
        pool = self.pool()
        pool.beat("a")
        win = self.windows[0]
        self.ctx.signed_in = False  # the login went away while it sat open
        with self.assertRaises(warm.WarmUnavailable):
            pool.run_in("a", lambda *a: "never", lambda: False)
        self.assertEqual(win.state, "off")
        self.assertEqual(win.problem, "signin")
        self.assertEqual(self.ctx.closes, 1)
        self.assertEqual(
            pool.state(), [{"profile": "a", "state": "off", "problem": "signin"}]
        )

    def test_a_close_while_opening_is_not_a_problem(self):
        gate = threading.Event()

        def slow(*a, **k):
            gate.wait(5)
            raise scan.ScanError("Stopped from the Settings page.")

        scan.wait_for_chats.side_effect = slow
        pool = self.pool()
        pool.beat("a")
        win = self.windows[0]
        self.assertEqual(win.state, "opening")
        pool.close("a")
        gate.set()
        win.join(5)
        self.assertEqual(win.state, "off")
        self.assertEqual(win.problem, "")
        self.assertEqual(pool.state(), [])

    def test_the_first_problem_is_kept(self):
        win = warm.WarmWindow("a", "/p/a")
        win._fail("signin")
        win._fail("check")
        self.assertEqual(win.problem, "signin")

    def test_a_signin_found_by_the_stale_reload_stays_a_signin(self):
        pool = self.pool()
        pool.beat("a")
        win = self.windows[0]
        for _ in range(100):
            if win.state == "ready":
                break
            time.sleep(0.02)
        win.loaded_at = time.monotonic() - warm.STALE_S - 1  # stale
        scan.wait_for_chats.side_effect = scan.SignInNeeded("Sign in needed.")
        with self.assertRaises(warm.WarmUnavailable):
            pool.run_in("a", lambda *a: "never", lambda: False)
        win.join(5)
        self.assertEqual(win.problem, "signin")

    def test_a_stale_window_reloads_before_the_job_in_the_owner_thread(self):
        pool = self.pool()
        pool.beat("a")
        win = self.windows[0]
        for _ in range(100):
            if win.state == "ready":
                break
            time.sleep(0.02)
        win.loaded_at = time.monotonic() - warm.STALE_S - 1  # stale
        gotos = []
        self.ctx.pages[0].goto = lambda *a, **k: gotos.append(1)
        seen = []
        result = pool.run_in(
            "a", lambda *a: seen.append(len(gotos)) or "ok", lambda: False
        )
        self.assertEqual(result, "ok")
        self.assertEqual(seen, [1])  # reloaded once, before the job ran
        self.assertGreater(win.loaded_at, 0.0)


if __name__ == "__main__":
    unittest.main()
