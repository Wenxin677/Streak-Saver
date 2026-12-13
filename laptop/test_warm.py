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
        self.clock.now += warm.OPEN_GAP_S  # one open after another, with a gap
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
        self.clock.now += warm.OPEN_GAP_S  # the gap after the failed open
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
            self.clock.now += warm.OPEN_GAP_S  # each open waits for the gap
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
        self.pool._active = "b"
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


class OpeningWindow(FakeWindow):
    """Stays "opening" until a test says it is ready."""

    def start(self):
        self.state = "opening"


class SeveralTests(Setup):
    """Several linked accounts: which windows are wanted, and the steps taken."""

    ACCOUNTS = ["a", "b", "c", "d"]
    PLUGGED = (True, 0.9)
    BATTERY = (False, 0.5)

    def beat(self, active="a", accounts=None, power=PLUGGED, **kwargs):
        accounts = self.ACCOUNTS if accounts is None else accounts
        return self.pool.beat(active, power=power, accounts=accounts, **kwargs)

    def step(self, seconds=warm.OPEN_GAP_S):
        self.clock.now += seconds
        self.pool.tick()

    def settle(self, steps=6, **kwargs):
        """Let the pool take its steps: a beat, then enough gaps."""
        self.beat(**kwargs)
        for _ in range(steps):
            self.step()

    def keys(self):
        return [w.key for w in FakeWindow.made]

    def window(self, key):
        return next(w for w in FakeWindow.made if w.key == key)

    def test_plugged_in_warms_every_linked_account_up_to_the_cap(self):
        self.beat()
        self.assertEqual(self.keys(), ["a"])
        for _ in range(5):
            self.step()
        self.assertEqual(self.keys(), ["a", "b", "c"])
        self.assertEqual(warm.MAX_WARM_WINDOWS, 3)
        self.assertEqual(self.pool.wanted(), ["a", "b", "c"])

    def test_the_account_in_use_always_gets_a_slot(self):
        self.settle(active="d")
        self.assertEqual(self.keys(), ["d", "a", "b"])
        # the owner moves to c: c takes the slot of the last one
        self.beat(active="c")
        self.assertEqual(self.pool.wanted(), ["c", "a", "b"])
        self.assertEqual(self.window("d").closed_for, ["asked"])
        self.step()
        self.assertEqual(self.keys(), ["d", "a", "b"])  # d is still closing
        self.window("d").state = "off"
        self.step()
        self.assertEqual(self.keys(), ["d", "a", "b", "c"])

    def test_on_battery_only_the_account_in_use_is_warm(self):
        self.settle(power=self.BATTERY)
        self.assertEqual(self.keys(), ["a"])
        self.assertEqual(self.pool.wanted(), ["a"])

    def test_all_on_battery_warms_the_others_on_battery(self):
        self.settle(power=self.BATTERY, all_on_battery=True)
        self.assertEqual(self.keys(), ["a", "b", "c"])
        self.assertEqual(self.pool.policy.idle_s, warm.IDLE_BATTERY_S)
        self.assertFalse(self.pool.policy.full_power)
        # the choice is dropped by the next beat that does not repeat it
        self.beat(power=self.BATTERY)
        self.assertEqual(self.pool.wanted(), ["a"])

    def test_always_minimized_acts_as_battery_for_other_accounts(self):
        self.settle(power=self.PLUGGED, mode="min")
        self.assertEqual(self.keys(), ["a"])
        self.settle(power=self.PLUGGED, mode="min", all_on_battery=True)
        self.assertEqual(self.keys(), ["a", "b", "c"])

    def test_always_full_warms_every_account_on_battery(self):
        self.settle(power=self.BATTERY, mode="full")
        self.assertEqual(self.keys(), ["a", "b", "c"])

    def test_unreadable_battery_follows_the_mode(self):
        for mode, expected in (("auto", ["a", "b", "c"]), ("full", ["a", "b", "c"])):
            with self.subTest(mode=mode):
                FakeWindow.made = []
                self.setUp()
                self.settle(power=None, mode=mode)
                self.assertEqual(self.keys(), expected)
        FakeWindow.made = []
        self.setUp()
        self.settle(power=None, mode="min")
        self.assertEqual(self.keys(), ["a"])  # acts as battery
        self.settle(power=(None, 0.05), mode="min", all_on_battery=True)
        self.assertEqual(self.keys(), ["a", "b", "c"])

    def test_low_battery_warms_none_even_with_all_on_battery(self):
        for mode in warm.MODES:
            with self.subTest(mode=mode):
                self.settle(power=(False, 0.19), mode=mode, all_on_battery=True)
                self.assertEqual(self.pool.wanted(), [])
                self.assertEqual(FakeWindow.made, [])

    def test_low_battery_closes_every_idle_window(self):
        self.settle()
        self.beat(power=(False, 0.1), all_on_battery=True)
        self.assertEqual([self.window(k).closed_for for k in "abc"], [["power"]] * 3)

    def test_windows_open_one_at_a_time_with_a_gap(self):
        self.pool = warm.WarmPool(
            profile_dir=lambda key: f"/p/{key}",
            is_busy=lambda: self.busy,
            make_window=OpeningWindow,
            clock=self.clock,
        )
        self.beat()
        first = self.window("a")
        for _ in range(10):  # still opening: nothing else starts
            self.step()
        self.assertEqual(self.keys(), ["a"])
        first.state = "ready"
        self.pool.tick()  # the gap starts when it is ready
        self.step(warm.OPEN_GAP_S - 1)
        self.assertEqual(self.keys(), ["a"])
        self.step(1)
        self.assertEqual(self.keys(), ["a", "b"])
        self.step(100)  # b is still opening
        self.assertEqual(self.keys(), ["a", "b"])
        self.window("b").state = "off"  # it failed: that starts the gap too
        self.window("b").problem = "check"
        self.pool.tick()
        self.step(warm.OPEN_GAP_S - 1)
        self.assertEqual(self.keys(), ["a", "b"])
        self.step(1)
        self.assertEqual(self.keys(), ["a", "b", "c"])  # d took b's slot

    def test_after_a_failed_open_the_next_account_waits_for_the_gap(self):
        self.beat(accounts=["a", "b"])
        a = self.window("a")
        a.problem = "signin"
        a.state = "off"  # the open failed
        self.pool.tick()  # the gap starts
        self.step(warm.OPEN_GAP_S - 1)
        self.assertEqual(self.keys(), ["a"])
        self.step(1)
        self.assertEqual(self.keys(), ["a", "b"])

    def test_the_first_open_after_close_all_and_resume_is_immediate(self):
        self.beat(accounts=["a", "b"])
        self.pool.tick()  # a is ready: the gap runs
        self.pool.close_all(0)
        self.pool.resume()
        self.beat(active="b", accounts=["b"])
        self.assertEqual(self.keys(), ["a", "b"])

    def test_no_account_key_is_logged_by_several_windows(self):
        keys = ["zq9xk2", "ab12"]
        with mock.patch("builtins.print") as printed:
            self.beat(active="zq9xk2", accounts=keys, power=(True, 0.4321))
            self.step()  # the first window is seen ready: the gap starts
            self.step()  # the second window opens
            self.beat(active="zq9xk2", accounts=keys, power=(False, 0.4322))
            self.step(warm.CLOSE_GAP_S)  # the other window closes
            self.beat(active="ab12", accounts=keys, power=(False, 0.1234))
            self.step(warm.IDLE_PLUGGED_S + 1)
            self.pool.close_all(0)
        self.assertEqual(len(FakeWindow.made), 2)
        text = " ".join(str(a) for c in printed.call_args_list for a in c.args)
        for secret in ("zq9xk2", "ab12", "0.4321", "4321", "4322", "1234", "Bearer"):
            self.assertNotIn(secret, text)

    def test_windows_close_one_at_a_time(self):
        self.settle()
        self.beat(power=self.BATTERY)  # unplugged: b and c are not wanted
        closing = [k for k in "abc" if self.window(k).state == "closing"]
        self.assertEqual(len(closing), 1)
        self.step(warm.CLOSE_GAP_S - 1)
        self.assertEqual(len([w for w in FakeWindow.made if w.closed_for]), 1)
        self.step(1)
        self.assertEqual(self.window("a").closed_for, [])  # the active one stays
        self.assertEqual(
            [self.window(k).closed_for for k in "bc"], [["asked"], ["asked"]]
        )
        self.step(100)
        self.assertEqual(self.window("a").closed_for, [])

    def test_closes_come_before_opens(self):
        self.settle()
        self.beat(active="d", accounts=["d", "a", "b"])
        self.assertEqual(self.window("c").closed_for, ["asked"])
        self.step(warm.OPEN_GAP_S)
        self.assertEqual(self.keys(), ["a", "b", "c"])  # c still closing: cap full
        self.window("c").state = "off"
        self.step(warm.OPEN_GAP_S)
        self.assertEqual(self.keys(), ["a", "b", "c", "d"])

    def test_a_free_slot_is_not_used_until_the_closes_are_done(self):
        self.settle(accounts=["a", "b"])
        self.assertEqual(self.keys(), ["a", "b"])
        self.beat(active="c", accounts=["c", "a"])  # b goes, c comes
        self.assertEqual(self.window("b").closed_for, ["asked"])
        self.step(warm.OPEN_GAP_S)
        self.assertEqual(self.keys(), ["a", "b", "c"])
        self.assertEqual(self.window("c").state, "ready")

    def test_no_window_opens_while_a_run_is_going(self):
        self.busy = True
        self.beat()
        for _ in range(6):
            self.step()
        self.assertEqual(FakeWindow.made, [])
        self.busy = False
        self.step()
        self.assertEqual(self.keys(), ["a"])
        self.busy = True
        for _ in range(6):
            self.step()
        self.assertEqual(self.keys(), ["a"])  # b waits for the run to end
        self.busy = False
        self.step()
        self.assertEqual(self.keys(), ["a", "b"])

    def test_a_signed_out_account_is_closed_and_the_others_stay(self):
        self.settle()
        b = self.window("b")
        b.problem = "signin"
        b.state = "off"  # its owner thread closed it
        self.step()  # the freed slot goes to the next account
        self.assertEqual(
            self.pool.state(),
            [
                {"profile": "a", "state": "ready", "problem": ""},
                {"profile": "c", "state": "ready", "problem": ""},
                {"profile": "d", "state": "ready", "problem": ""},
                {"profile": "b", "state": "off", "problem": "signin"},
            ],
        )
        self.assertEqual(self.window("a").closed_for, [])
        self.assertEqual(self.window("c").closed_for, [])
        self.assertEqual(self.pool.wanted(), ["a", "c", "d"])
        for _ in range(5):
            self.step()
        self.assertEqual(self.keys(), ["a", "b", "c", "d"])  # b is not reopened

    def test_a_check_problem_stays_with_its_account_until_cleared(self):
        self.settle(accounts=["a", "b", "c"])
        b = self.window("b")
        b.problem = "check"
        b.state = "off"
        for _ in range(5):
            self.beat(accounts=["a", "b", "c"])
            self.step()
        self.assertEqual(self.keys(), ["a", "b", "c"])
        self.assertEqual(self.pool.state()[-1]["problem"], "check")
        self.pool.clear_problem("b")
        self.step()
        self.assertEqual(self.keys(), ["a", "b", "c", "b"])
        self.assertEqual(self.pool.state()[-1]["problem"], "")

    def test_an_unwanted_busy_window_closes_after_its_job(self):
        self.settle(accounts=["a", "b"])
        b = self.window("b")
        b.state = "busy"
        self.beat(power=self.BATTERY, accounts=["a", "b"])
        for _ in range(5):
            self.step()
        self.assertEqual(b.closed_for, [])  # never during the job
        b.state = "ready"  # the job ended
        self.step(warm.CLOSE_GAP_S)
        self.assertEqual(b.closed_for, ["asked"])

    def test_an_unwanted_window_with_a_queued_job_is_kept_until_it_is_done(self):
        self.settle(accounts=["a", "b"])
        b = self.window("b")
        b.pending = 1
        self.beat(power=self.BATTERY, accounts=["a", "b"])
        self.step(warm.OPEN_GAP_S)
        self.assertEqual(b.closed_for, [])
        b.pending = 0
        self.step(warm.CLOSE_GAP_S)
        self.assertEqual(b.closed_for, ["asked"])

    def test_a_removed_account_loses_its_window_at_a_tick(self):
        self.settle(accounts=["a", "b", "c"])
        self.beat(accounts=["a", "c"])
        self.assertEqual(self.window("b").closed_for, ["asked"])
        self.assertEqual(self.window("c").closed_for, [])

    def test_a_beat_without_accounts_keeps_only_the_account_in_use(self):
        self.pool.beat("a", power=self.PLUGGED)
        for _ in range(5):
            self.step()
        self.assertEqual(self.keys(), ["a"])
        self.pool.beat("b")
        self.assertEqual(self.window("a").closed_for, ["asked"])
        self.assertEqual(self.pool.wanted(), ["b"])

    def test_repeats_in_accounts_are_dropped_and_the_active_one_is_first(self):
        self.beat(active="c", accounts=["a", "b", "a", "c"])
        self.assertEqual(self.pool.wanted(), ["c", "a", "b"])

    def test_closing_a_profile_keeps_it_closed_until_the_next_beat(self):
        self.settle(accounts=["a", "b", "c"])
        self.pool.close("b")
        self.window("b").state = "off"
        for _ in range(5):
            self.step()
        self.assertEqual(self.keys(), ["a", "b", "c"])
        self.assertEqual(self.window("a").closed_for, [])
        self.beat(accounts=["a", "b", "c"])
        self.step()
        self.assertEqual(self.keys(), ["a", "b", "c", "b"])

    def test_closing_the_account_in_use_does_not_close_the_others(self):
        self.settle(accounts=["a", "b", "c"])
        self.pool.close("a")
        self.window("a").state = "off"
        for _ in range(5):
            self.step()
        self.assertEqual(self.keys(), ["a", "b", "c"])
        self.assertEqual(self.window("b").closed_for, [])

    def test_close_with_no_profile_closes_every_window(self):
        self.settle(accounts=["a", "b", "c"])
        self.assertEqual(self.pool.close(), 3)
        self.assertEqual(self.pool.wanted(), [])
        for w in FakeWindow.made:
            w.state = "off"
        for _ in range(5):
            self.step()
        self.assertEqual(self.keys(), ["a", "b", "c"])

    def test_a_job_runs_in_the_window_of_its_own_account(self):
        self.settle()
        self.pool.run_in("b", lambda: "sent", lambda: False)
        self.assertEqual(len(self.window("b").runs), 1)
        self.assertEqual(self.window("a").runs, [])
        with self.assertRaises(warm.WarmUnavailable):
            self.pool.run_in("d", lambda: "x", lambda: False)  # no window: cold

    def test_windows_share_the_idle_clock(self):
        self.settle()
        self.step(warm.IDLE_PLUGGED_S + 1)
        self.assertEqual([self.window(k).closed_for for k in "abc"], [["idle"]] * 3)

    def test_no_window_opens_after_close_all_until_resumed(self):
        self.settle()
        self.pool.close_all(0)
        for _ in range(5):
            self.step()
        self.assertEqual(self.keys(), ["a", "b", "c"])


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
