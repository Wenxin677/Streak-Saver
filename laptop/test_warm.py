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
        self.pending = 0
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

    def close_if_idle(self, reason):
        if self.pending > 0 or self.state in ("closing", "off"):
            return
        self.close(reason)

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


class PowerTests(Setup):
    def beat(self, charging, level, mode="auto"):
        return self.pool.beat("a", power=(charging, level), mode=mode)

    def idle(self, seconds):
        self.clock.now += seconds
        self.pool.tick()

    def test_unreadable_battery_acts_as_plugged_in(self):
        self.assertEqual(self.pool.policy, warm.policy_for("auto", None, None))
        for mode in ("auto", "full"):
            for power in (None, (None, None), (None, 0.05)):
                with self.subTest(mode=mode, power=power):
                    self.pool.beat("a", power=power, mode=mode)
                    policy = self.pool.policy
                    self.assertTrue(policy.keep_warm and policy.full_power)
                    self.assertEqual(policy.idle_s, warm.IDLE_PLUGGED_S)
                    self.assertTrue(policy.top_refresh)

    def test_always_minimized_acts_as_battery_when_the_battery_is_unreadable(self):
        for power in (None, (None, None), (None, 0.05)):
            with self.subTest(power=power):
                self.pool.beat("a", power=power, mode="min")
                self.assertEqual(
                    self.pool.policy,
                    warm.Policy(True, False, warm.IDLE_BATTERY_S, False),
                )
        self.idle(warm.IDLE_BATTERY_S + 1)
        self.assertEqual(self.last().closed_for, ["idle"])

    def test_plugged_in_keeps_warm_ten_minutes_with_top_refresh(self):
        self.beat(True, 0.9)
        self.assertEqual(
            self.pool.policy, warm.Policy(True, True, warm.IDLE_PLUGGED_S, True)
        )
        self.idle(warm.IDLE_PLUGGED_S - 1)
        self.assertEqual(self.last().closed_for, [])
        self.idle(2)
        self.assertEqual(self.last().closed_for, ["idle"])

    def test_on_battery_closes_after_three_minutes_without_top_refresh(self):
        self.beat(False, 0.5)
        self.assertEqual(
            self.pool.policy, warm.Policy(True, False, warm.IDLE_BATTERY_S, False)
        )
        self.idle(warm.IDLE_BATTERY_S - 1)
        self.assertEqual(self.last().closed_for, [])
        self.idle(2)
        self.assertEqual(self.last().closed_for, ["idle"])

    def test_below_twenty_percent_keeps_no_window(self):
        self.assertEqual(self.beat(False, 0.19), [])
        self.pool.tick()
        self.assertEqual(FakeWindow.made, [])
        self.assertFalse(self.pool.policy.keep_warm)
        self.assertFalse(self.pool.policy.top_refresh)
        self.beat(False, 0.5)  # charged back up: a window opens
        self.assertEqual(len(FakeWindow.made), 1)

    def test_below_twenty_percent_applies_in_always_full(self):
        self.beat(False, 0.05, "full")
        self.assertFalse(self.pool.policy.keep_warm)
        self.assertEqual(FakeWindow.made, [])

    def test_charging_at_low_level_is_plugged_in(self):
        for mode in ("auto", "full"):
            self.beat(True, 0.05, mode)
            self.assertEqual(self.pool.policy.idle_s, warm.IDLE_PLUGGED_S)
            self.assertTrue(self.pool.policy.keep_warm)
        self.assertEqual(len(FakeWindow.made), 1)

    def test_always_minimized_acts_as_battery_when_plugged_in(self):
        self.beat(True, 0.9, "min")
        self.assertEqual(
            self.pool.policy, warm.Policy(True, False, warm.IDLE_BATTERY_S, False)
        )
        self.idle(warm.IDLE_BATTERY_S + 1)
        self.assertEqual(self.last().closed_for, ["idle"])

    def test_always_full_acts_as_plugged_in_on_battery(self):
        self.beat(False, 0.5, "full")
        self.assertEqual(
            self.pool.policy, warm.Policy(True, True, warm.IDLE_PLUGGED_S, True)
        )
        self.idle(warm.IDLE_BATTERY_S + 1)
        self.assertEqual(self.last().closed_for, [])

    def test_exactly_twenty_percent_is_not_low(self):
        self.beat(False, 0.20)
        self.assertTrue(self.pool.policy.keep_warm)
        self.assertEqual(len(FakeWindow.made), 1)
        self.beat(False, 0.19)
        self.assertFalse(self.pool.policy.keep_warm)

    def test_a_low_battery_beat_closes_an_idle_window_at_the_next_tick(self):
        self.beat(True, 0.9)
        window = self.last()
        self.assertEqual(window.closed_for, [])
        self.beat(False, 0.1)  # beat() ticks
        self.assertEqual(window.closed_for, ["power"])
        window.state = "off"
        self.pool.tick()
        self.assertEqual(len(FakeWindow.made), 1)
        opening = FakeWindow("b", "/p/b")
        opening.state = "opening"
        opening.beat_at = self.clock.now
        self.pool._windows["b"] = opening
        self.pool._wanted = "b"
        self.pool.tick()
        self.assertEqual(opening.closed_for, ["power"])

    def test_a_low_battery_beat_never_closes_a_busy_window(self):
        self.beat(True, 0.9)
        window = self.last()
        window.state = "busy"
        window.pending = 1
        self.beat(False, 0.1)
        self.idle(warm.IDLE_PLUGGED_S + 100)
        self.assertEqual(window.closed_for, [])
        window.state = "ready"  # the job ended
        window.pending = 0
        self.pool.tick()
        self.assertEqual(window.closed_for, ["power"])

    def test_a_low_battery_beat_keeps_an_opening_window_that_a_read_waits_on(self):
        self.beat(True, 0.9)
        window = self.last()
        window.state = "opening"
        window.pending = 1  # a read waits on it
        self.beat(False, 0.1)
        self.idle(warm.TICK_S)
        self.assertEqual(window.closed_for, [])
        window.state = "ready"
        window.pending = 0  # the job ended
        self.pool.tick()
        self.assertEqual(window.closed_for, ["power"])

    def test_a_low_battery_beat_keeps_a_window_with_a_queued_job(self):
        self.beat(True, 0.9)
        window = self.last()
        window.pending = 1
        self.beat(False, 0.1)
        self.assertEqual(window.closed_for, [])

    def test_beat_with_policy_returns_the_policy_it_computed(self):
        entries, policy = self.pool.beat_with_policy(
            "a", power=(False, 0.5), mode="auto"
        )
        self.assertEqual(entries, self.pool.state())
        self.assertEqual(policy, warm.policy_for("auto", False, 0.5))

    def test_only_policy_changes_are_logged_and_never_the_level(self):
        with mock.patch.object(warm, "_log") as log:
            self.beat(True, 0.4321)
            self.beat(True, 0.4322)
            self.beat(False, 0.4323)
            self.beat(False, 0.4324, "min")
            self.beat(False, 0.1234)
            self.beat(True, 0.9)
        self.assertEqual(
            [c.args[0] for c in log.call_args_list],
            [
                "Nyro power: battery",
                "Nyro power: low battery",
                "Nyro power: plugged",
            ],
        )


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

    def test_pending_counts_queued_and_running_jobs_and_drops_to_zero(self):
        win = self.window()
        started, release = threading.Event(), threading.Event()

        def job(page, context, sel, stop, ids, window):
            started.set()
            release.wait(5)

        runner = threading.Thread(target=lambda: win.run(job, lambda: False, 5))
        self.assertEqual(win.pending, 0)
        runner.start()
        self.assertTrue(started.wait(5))
        self.assertEqual(win.pending, 1)
        release.set()
        runner.join(5)
        self.assertEqual(win.pending, 0)
        win.close("asked")
        win.join(5)
        with self.assertRaises(warm.WarmUnavailable):
            win.run(job, lambda: False, 1)
        self.assertEqual(win.pending, 0)

    def test_pending_returns_to_zero_after_a_start_timeout(self):
        gate = threading.Event()
        scan.wait_for_chats.side_effect = lambda *a, **k: gate.wait(5)
        self.addCleanup(gate.set)
        win = self.window()
        with self.assertRaises(warm.WarmUnavailable):
            win.run(lambda *a: "never", lambda: False, 0.05)  # still opening
        self.assertEqual(win.pending, 0)

    def test_pending_returns_to_zero_after_a_drain_on_close(self):
        gate = threading.Event()

        def slow(*a, **k):
            gate.wait(5)
            raise scan.ScanError("Stopped from the Settings page.")

        scan.wait_for_chats.side_effect = slow
        self.addCleanup(gate.set)
        win = self.window()
        errors = []

        def runner():
            try:
                win.run(lambda *a: "never", lambda: False, 5)
            except warm.WarmUnavailable as exc:
                errors.append(exc)

        thread = threading.Thread(target=runner)
        thread.start()
        for _ in range(100):
            if win.pending:
                break
            time.sleep(0.02)
        self.assertEqual(win.pending, 1)
        win.close_if_idle("power")  # a job waits: nothing happens
        self.assertEqual(win.state, "opening")
        win.close("asked")
        gate.set()
        thread.join(5)
        win.join(5)
        self.assertEqual(len(errors), 1)
        self.assertEqual(win.pending, 0)

    def test_close_if_idle_closes_a_window_with_no_job(self):
        gate = threading.Event()
        scan.wait_for_chats.side_effect = lambda *a, **k: gate.wait(5)
        self.addCleanup(gate.set)
        win = self.window()
        win.close_if_idle("power")
        self.assertEqual(win.state, "closing")
        gate.set()
        win.join(5)
        self.assertEqual(win.state, "off")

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
