"""The warm window and its pool, with a fake window and a fake clock."""

import threading
import time
import types
import unittest
from unittest import mock

from laptop import scan, sender, warm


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
        self.seq = 0
        self.warming = False
        self.top_allowed = False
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
        self.assertEqual(
            entries, [{"profile": "a", "state": "ready", "problem": "", "seq": 0}]
        )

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
            entries, [{"profile": "a", "state": "off", "problem": "signin", "seq": 0}]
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
                {"profile": "a", "state": "ready", "problem": "", "seq": 0},
                {"profile": "c", "state": "ready", "problem": "", "seq": 0},
                {"profile": "d", "state": "ready", "problem": "", "seq": 0},
                {"profile": "b", "state": "off", "problem": "signin", "seq": 0},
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

    top = 0  # what the page's change counter says
    installs = 0  # how often the watch script was installed

    def evaluate(self, script, arg=None):
        if script == warm.TOP_COUNT:
            return self.top
        if script == warm.TOP_WATCH:
            self.installs += 1
            return True
        return None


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


CHATS = [{"name": "Mia", "handle": "@mia"}, {"name": "Sam", "handle": "@sam"}]


def full_stats(**extra):
    return {
        "rows": 2,
        "chats": 2,
        "stop": "end",
        "mode": "full",
        "partial": False,
        "fallback": "",
        **extra,
    }


class ReplacedPageTests(unittest.TestCase):
    def test_a_replaced_tab_is_the_windows_page_from_then_on(self):
        window = warm.WarmWindow("", "unused")
        listened = []
        window._collector = types.SimpleNamespace(on_response=object())
        window.kept = [{"name": "Mia"}]
        page = types.SimpleNamespace(on=lambda *a: listened.append(a))
        window.use_page(page)
        self.assertIs(window._page, page)
        self.assertEqual(listened, [("response", window._collector.on_response)])
        self.assertIsNone(window.kept)


class WindowCase(unittest.TestCase):
    """A real owner thread with a fake browser: no wait for real rows, and
    scan.read_page and sender.scroll_to_top stand in for the page work."""

    def setUp(self):
        self.ctx = FakeContext()
        self.sel = types.SimpleNamespace(
            SESSION_COOKIE="sid",
            CHAT_ROW="row",
            CHAT_LIST="list",
            MESSAGES_URL="https://www.tiktok.com/messages?lang=en",
        )
        self.clock = Clock()
        self.reads = []  # (known, quick) of each read
        self.next_stats = full_stats()
        self.next_error = None
        self.read_gate = None  # an Event a read waits for, when a test sets it
        patches = [
            mock.patch("playwright.sync_api.sync_playwright", FakePlaywright),
            mock.patch.object(scan, "wait_for_chats"),
            mock.patch.object(scan, "read_page", side_effect=self.fake_read),
            mock.patch.object(sender, "scroll_to_top"),
            mock.patch.object(warm, "_log"),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.windows = []

    def fake_read(self, page, context, sel, should_stop, say, **kwargs):
        self.reads.append((kwargs.get("known"), kwargs.get("quick")))
        if self.read_gate is not None:
            self.read_gate.wait(5)
        if self.next_error is not None:
            raise self.next_error
        scan.LAST_STATS.clear()
        scan.LAST_STATS.update(self.next_stats)
        return [dict(c) for c in CHATS]

    def window(self):
        win = warm.WarmWindow(
            "a",
            "/p/a",
            launcher=lambda pw, path, background=False: self.ctx,
            selectors=self.sel,
        )
        win.clock = self.clock
        self.windows.append(win)
        self.addCleanup(win.join, 5)  # cleanups run last in, first out:
        self.addCleanup(win.close, "quit")  # close first, then wait
        win.start()
        return win

    def pool(self, clock=time.monotonic):
        return warm.WarmPool(
            profile_dir=lambda key: f"/p/{key}",
            is_busy=lambda: False,
            make_window=lambda key, path: self.window(),
            clock=clock,
        )

    def ready(self, win):
        for _ in range(250):
            if win.state == "ready" and not win.warming:
                return win
            time.sleep(0.02)
        self.fail(f"the window did not get ready: {win.state}")

    def until(self, condition):
        for _ in range(250):
            if condition():
                return
            time.sleep(0.02)
        self.fail("the condition was not met in time")

    def full(self, win):
        """A full request through the window; returns (chats, its stats)."""
        out = {}
        chats = win.run(warm.read_job(stats_out=out), lambda: False, 5)
        return chats, out["stats"]

    def quick(self, win, known):
        out = {}
        job = warm.read_job(known=known, quick=True, stats_out=out)
        return win.run(job, lambda: False, 5), out["stats"]


class RealWindowTests(WindowCase):
    """The owner thread, with a fake browser and no wait for real rows."""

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
            pool.state(),
            [{"profile": "a", "state": "off", "problem": "signin", "seq": 0}],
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


class KeptListTests(WindowCase):
    """The opening read, the kept list and the one read at a time."""

    def test_a_new_window_reads_the_whole_list_once_and_keeps_it(self):
        win = self.ready(self.window())
        self.assertEqual(self.reads, [(None, False)])
        self.assertEqual(win.kept, CHATS)
        self.assertEqual(win.kept_at, self.clock())
        self.assertFalse(win.kept_stats["partial"])
        self.assertEqual(self.ctx.pages[0].installs, 1)  # the watch is in the page
        self.assertEqual(win.seq, 0)

    def test_the_opening_read_is_not_closed_by_the_idle_clock(self):
        self.read_gate = threading.Event()
        pool = self.pool(self.clock)
        pool.beat("a")
        win = self.windows[0]
        self.until(lambda: self.reads)
        self.assertEqual((win.state, win.warming), ("busy", True))
        self.clock.now += warm.IDLE_PLUGGED_S + 100
        pool.tick()
        self.assertEqual((win.state, win._reason), ("busy", ""))
        self.read_gate.set()
        self.ready(win)
        pool.tick()
        self.assertEqual(win._reason, "idle")  # only once the read is over

    def test_the_opening_read_does_not_overlap_another_read(self):
        warm.READ_GATE.acquire()  # another read is going
        try:
            win = self.window()
            time.sleep(0.3)
            self.assertEqual(self.reads, [])
            self.assertEqual((win.state, win.warming), ("busy", True))
        finally:
            warm.READ_GATE.release()
        self.ready(win)
        self.assertEqual(self.reads, [(None, False)])

    def test_the_next_window_waits_until_the_opening_read_is_over(self):
        pool = self.pool(self.clock)
        warm.READ_GATE.acquire()
        try:
            pool.beat("a", accounts=["a", "b"])
            self.until(lambda: self.windows and self.windows[0].warming)
            for _ in range(3):  # the page is loaded long ago, the read is not over
                self.clock.now += warm.OPEN_GAP_S * 2
                pool.tick()
            self.assertEqual(len(self.windows), 1)
        finally:
            warm.READ_GATE.release()
        self.ready(self.windows[0])
        pool.tick()  # the gap starts when the opening read is over
        self.clock.now += warm.OPEN_GAP_S - 1
        pool.tick()
        self.assertEqual(len(self.windows), 1)
        self.clock.now += 1
        pool.tick()
        self.assertEqual(len(self.windows), 2)

    def test_a_job_queued_behind_the_opening_read_is_not_cancelled(self):
        self.read_gate = threading.Event()
        win = self.window()
        self.until(lambda: self.reads)
        result = []
        runner = threading.Thread(
            target=lambda: result.append(
                win.run(lambda *a: "late", lambda: False, 0.05)
            )
        )
        with mock.patch.object(warm, "OPENING_READ_WAIT_S", 5):
            runner.start()
            time.sleep(0.3)  # past the first wait
            self.read_gate.set()
            runner.join(5)
        self.assertEqual(result, ["late"])
        self.assertEqual(win._reason, "")

    def test_a_failed_opening_read_closes_the_window_like_a_failing_job(self):
        for error, problem in (
            (scan.ScanError("no chats"), "check"),
            (scan.SignInNeeded("Sign in needed."), "signin"),
        ):
            with self.subTest(problem=problem):
                self.next_error = error
                win = self.window()
                win.join(5)
                self.assertEqual((win.state, win.problem), ("off", problem))
                self.assertIsNone(win.kept)
                self.assertFalse(win.warming)

    def test_a_read_waiting_for_the_gate_gives_up_when_asked_to_stop(self):
        warm.READ_GATE.acquire()
        try:
            with self.assertRaises(scan.ScanError):
                with warm.read_gate(lambda: True):
                    self.fail("the gate was not free")
        finally:
            warm.READ_GATE.release()

    def test_a_quick_request_runs_t03_quick_read_in_the_open_page(self):
        win = self.ready(self.window())
        known = [{"name": "Mia", "handle": "@mia"}]
        self.next_stats = full_stats(partial=True, stop="quick", mode="quick")
        scrolls = sender.scroll_to_top.call_count
        chats, stats = self.quick(win, known)
        self.assertEqual(self.reads[-1], (known, True))
        self.assertEqual(chats, CHATS)
        self.assertEqual((stats["mode"], stats["partial"]), ("quick", True))
        self.assertEqual(sender.scroll_to_top.call_count - scrolls, 2)  # in, and out

    def test_a_full_request_within_two_minutes_and_no_change_uses_the_kept_list(self):
        win = self.ready(self.window())
        self.clock.now += warm.KEPT_FULL_S
        chats, stats = self.full(win)
        self.assertEqual(len(self.reads), 1)  # no second read
        self.assertEqual(chats, CHATS)
        self.assertEqual(stats, {**win.kept_stats, "times": {"launch_ms": 0}})
        self.assertNotIn("times", win.kept_stats)  # the kept copy is untouched
        chats[0]["name"] = "changed"  # a copy: the kept list is untouched
        self.assertEqual(win.kept, CHATS)

    def test_a_full_request_after_two_minutes_reads_again(self):
        win = self.ready(self.window())
        self.clock.now += warm.KEPT_FULL_S + 1
        self.full(win)
        self.assertEqual(len(self.reads), 2)
        self.assertEqual(win.kept_at, self.clock())

    def test_a_full_request_after_a_list_change_reads_again(self):
        win = self.ready(self.window())
        self.ctx.pages[0].top = 3  # the page counted changes in the top rows
        self.full(win)
        self.assertEqual(len(self.reads), 2)
        self.full(win)  # nothing changed since that read
        self.assertEqual(len(self.reads), 2)

    def test_a_full_request_after_a_send_reads_again(self):
        win = self.ready(self.window())
        self.assertEqual(win.run(lambda *a: "sent", lambda: False, 5), "sent")
        self.full(win)
        self.assertEqual(len(self.reads), 2)
        self.full(win)
        self.assertEqual(len(self.reads), 2)

    def test_a_quick_read_never_replaces_the_kept_list(self):
        win = self.ready(self.window())
        kept, stats, at = list(win.kept), dict(win.kept_stats), win.kept_at
        self.clock.now += 5
        self.next_stats = full_stats(partial=True, stop="quick", mode="quick")
        self.quick(win, [{"name": "Mia", "handle": "@mia"}])
        self.assertEqual((win.kept, win.kept_stats, win.kept_at), (kept, stats, at))
        self.assertEqual(win.jobs_since_kept, 1)
        self.next_stats = full_stats()
        _chats, got = self.full(win)  # the quick read made it stale
        self.assertEqual(len(self.reads), 3)
        self.assertFalse(got["partial"])

    def test_our_own_scrolling_after_a_job_never_raises_seq(self):
        win = self.ready(self.window())
        win._idle_check = lambda: None  # the test drives the idle checks
        win.top_allowed = True
        page = self.ctx.pages[0]

        def check():
            self.clock.now += warm.TICK_S
            win.check_top(self.clock())

        for _ in range(5):  # the settle after the opening read ends by itself
            if not win._settle:
                break
            check()
        self.assertFalse(win._settle)
        self.next_stats = full_stats(partial=True, stop="quick", mode="quick")
        self.quick(win, [{"name": "Mia", "handle": "@mia"}])
        self.assertTrue(win._settle)  # the job started a new settle
        page.top = 7  # the list redrew after our own scroll back to the top
        for _ in range(3):
            check()
        self.assertEqual(win.seq, 0)
        page.top = 8  # a real change, after two equal checks
        check()
        self.assertEqual(win.seq, 1)
        self.assertEqual(page.installs, 2)  # on load, and again after the job

    def test_an_unexpected_error_in_the_opening_read_fails_the_window(self):
        self.next_error = RuntimeError("boom")
        win = self.window()
        win.join(5)
        self.assertEqual((win.state, win.problem), ("off", "check"))
        self.assertFalse(win.warming)
        self.assertIsNone(win.kept)

    def test_a_quick_read_that_fell_back_to_a_full_read_refreshes_the_kept_list(self):
        win = self.ready(self.window())
        self.clock.now += 5
        self.next_stats = full_stats(fallback="top_missing")
        self.quick(win, [{"name": "Mia", "handle": "@mia"}])
        self.assertEqual(win.kept_at, self.clock())
        self.assertEqual(win.kept_stats["fallback"], "top_missing")
        self.assertEqual(win.jobs_since_kept, 0)

    def test_a_reload_drops_the_kept_list(self):
        win = self.ready(self.window())
        self.assertIsNotNone(win.kept)
        win.reload()
        self.until(lambda: self.ctx.pages[0].installs == 2)  # the watch is back
        self.assertIsNone(win.kept)
        self.assertIsNone(win.kept_stats)
        self.assertEqual(win.top_base, 0)

    def test_a_failed_read_drops_the_kept_list(self):
        win = self.ready(self.window())
        self.ctx.pages[0].top = 1  # a request has to read
        self.next_error = scan.ScanError("no chats")
        with self.assertRaises(scan.ScanError):
            self.full(win)
        self.assertIsNone(win.kept)
        self.assertIsNone(win.kept_stats)

    def test_the_kept_list_holds_at_most_max_chats(self):
        win = warm.WarmWindow("a", "/p/a")
        many = [{"name": str(n)} for n in range(scan.MAX_CHATS + 5)]
        win.keep(many, full_stats())
        self.assertEqual(len(win.kept), scan.MAX_CHATS)


class BareWindow(warm.WarmWindow):
    """No thread and no browser: only the owner thread's idle check."""

    def start(self):
        self.state = "ready"
        self.loaded_at = self.clock()
        self._start_settle()  # as after a page load
        self._page = FakePage(None)


class TopSignalTests(unittest.TestCase):
    PLUGGED = (True, 0.9)

    def setUp(self):
        self.clock = Clock()
        self.made = []
        self.pool = warm.WarmPool(
            profile_dir=lambda key: f"/p/{key}",
            is_busy=lambda: False,
            make_window=self.make,
            clock=self.clock,
        )
        patch = mock.patch.object(warm, "_log")
        patch.start()
        self.addCleanup(patch.stop)

    def make(self, key, path):
        win = BareWindow(key, path)
        win.clock = self.clock
        self.made.append(win)
        return win

    def check(self, *windows):
        """One idle check a tick later."""
        self.clock.now += warm.TICK_S
        for win in windows:
            win.check_top(self.clock())

    def started(self, power=PLUGGED):
        """A beat, a window, and its settling checks (two equal counts)."""
        self.pool.beat("a", power=power)
        win = self.made[0]
        self.check(win)
        self.check(win)
        return win

    def test_a_list_change_raises_seq_on_plugged_in_power(self):
        win = self.started()
        self.assertTrue(win.top_allowed)
        win._page.top = 2
        self.check(win)
        self.assertEqual(win.seq, 1)
        self.assertEqual(self.pool.state()[0]["seq"], 1)
        self.check(win)  # nothing new
        self.assertEqual(win.seq, 1)

    def test_no_seq_rise_on_battery_rules(self):
        win = self.started(power=(False, 0.5))
        self.assertFalse(win.top_allowed)
        win._page.top = 2
        self.check(win)
        self.assertEqual(win.seq, 0)

    def test_no_seq_rise_when_the_owner_left_the_site(self):
        win = self.started()
        self.clock.now += warm.ON_SITE_S + 1  # no beat for that long
        self.pool.tick()
        self.assertFalse(win.top_allowed)
        win._page.top = 2
        self.check(win)
        self.assertEqual(win.seq, 0)
        self.pool.beat("a", power=self.PLUGGED)  # back on the site
        self.assertTrue(win.top_allowed)

    def test_no_seq_rise_for_another_accounts_window(self):
        self.pool.beat("a", power=self.PLUGGED, accounts=["a", "b"])
        self.pool.tick()  # the gap starts
        self.clock.now += warm.OPEN_GAP_S
        self.pool.tick()
        mine, other = self.made
        self.assertEqual((mine.key, other.key), ("a", "b"))
        self.check(mine, other)
        self.check(mine, other)  # two equal counts end the settle
        mine._page.top = other._page.top = 2
        self.check(mine, other)
        self.assertEqual((mine.seq, other.seq), (1, 0))
        self.assertEqual([e["seq"] for e in self.pool.state()], [1, 0])

    def test_two_equal_checks_end_the_settle(self):
        win = self.started()
        win._start_settle()  # a job just ended
        for count in (1, 2, 2):  # a redraw, another one, then it holds
            win._page.top = count
            self.check(win)
            self.assertEqual(win.seq, 0)
        win._page.top = 3  # a real change, now that the list holds still
        self.check(win)
        self.assertEqual(win.seq, 1)

    def test_a_full_request_after_a_signalled_change_reads_again(self):
        win = self.started()
        reads = []

        def read_page(*args, **kwargs):
            reads.append(1)
            scan.LAST_STATS.clear()
            scan.LAST_STATS.update(full_stats())
            return [dict(c) for c in CHATS]

        sel = types.SimpleNamespace(CHAT_ROW="row")
        with (
            mock.patch.object(scan, "read_page", side_effect=read_page),
            mock.patch.object(sender, "scroll_to_top"),
        ):
            job = warm.read_job
            job()(win._page, None, sel, lambda: False, {}, win)  # keeps the list
            self.assertEqual(len(reads), 1)
            win._page.top = 2  # a change, signalled to the site
            self.check(win)
            self.assertEqual(win.seq, 1)
            self.clock.now += 60
            job()(win._page, None, sel, lambda: False, {}, win)
        self.assertEqual(len(reads), 2)  # not answered from the kept list

    def test_seq_rises_at_most_once_per_30_seconds(self):
        win = self.started()
        win._page.top = 1
        self.check(win)
        self.assertEqual(win.seq, 1)
        win._page.top = 2
        self.check(win)
        self.assertEqual(win.seq, 1)  # too soon
        self.clock.now += warm.TOP_SIGNAL_MIN_S
        self.check(win)
        self.assertEqual(win.seq, 2)  # the change was not lost

    def test_no_seq_rise_while_a_job_or_the_opening_read_runs(self):
        win = self.started()
        win._page.top = 4
        for state, warming in (("busy", False), ("busy", True)):
            win.state, win.warming = state, warming
            self.check(win)
        self.assertEqual(win.seq, 0)
        win.state, win.warming = "ready", False
        self.check(win)
        self.assertEqual(win.seq, 1)

    def test_the_check_runs_at_most_once_per_tick(self):
        win = self.started()
        win._page.top = 4
        win.check_top(self.clock() + 1)  # less than TICK_S after the last check
        self.assertEqual(win.seq, 0)


if __name__ == "__main__":
    unittest.main()
