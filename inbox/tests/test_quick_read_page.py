"""When assets/js/autoread.js asks for a quick read on site open, and what it
saves afterwards, driven in a real Chromium against a fake helper and a fake
read-plan answer (see test_autoread_progress)."""

import json
import time

from django.test import SimpleTestCase

from inbox.tests.test_autoread_progress import IDLE, calls, done, reading, run, tick

NEW_HELPER = {**IDLE, "version": 30}
WARM_READY = {
    **IDLE,
    "version": 35,
    "warm": [{"profile": "", "state": "ready", "seq": 0}],
}
PLAN = {"plan": {"top": [{"handle": "a", "name": "A", "preview": "hi"}], "streaks": []}}
HOUR = 3600 * 1000


def now_ms():
    return int(time.time() * 1000)


def after_full_read(**more):
    """Storage of a browser that fully read account 1 a moment ago."""
    return {"nyroFullReadAt1": str(now_ms()), "nyroReadAccount": "1", **more}


def scan_posts(page):
    return [
        json.loads(c["body"])
        for c in calls(page)
        if c["method"] == "POST" and c["url"].endswith("/scan")
    ]


def plan_calls(page):
    return [c["url"] for c in calls(page) if "/read-plan/" in c["url"]]


def imports(page):
    return [json.loads(c["body"]) for c in calls(page) if c["url"] == "/inbox/import/"]


def start_body(storage, *, status=NEW_HELPER, plan=PLAN, plan_status=200):
    def check(page):
        page.wait_for_timeout(200)
        return scan_posts(page), plan_calls(page)

    return run(
        [reading(1)],
        status=status,
        storage=storage,
        plan=plan,
        plan_status=plan_status,
        then=check,
    )


class QuickReadScheduleTests(SimpleTestCase):
    def test_the_first_read_is_full(self):
        posts, plans = start_body({})
        self.assertEqual(len(posts), 1)
        self.assertNotIn("quick", posts[0])
        self.assertEqual(posts[0]["known"], PLAN["plan"])  # a full read is compared too
        self.assertEqual(plans, ["/inbox/read-plan/?account=1"])

    def test_a_full_read_earlier_today_makes_the_open_read_quick(self):
        posts, plans = start_body(after_full_read())
        self.assertEqual(plans, ["/inbox/read-plan/?account=1"])
        self.assertEqual(len(posts), 1)
        self.assertIs(posts[0]["quick"], True)
        self.assertEqual(posts[0]["known"], PLAN["plan"])
        self.assertIs(posts[0]["background"], True)

    def test_a_full_read_yesterday_makes_it_full(self):
        for ago in (25 * HOUR, 4 * 24 * HOUR):
            with self.subTest(ago=ago):
                storage = after_full_read(nyroFullReadAt1=str(now_ms() - ago))
                posts, plans = start_body(storage)
                self.assertNotIn("quick", posts[0])
                self.assertEqual(posts[0]["known"], PLAN["plan"])
                self.assertEqual(len(plans), 1)

    def test_another_account_last_makes_it_full(self):
        for value in ("2", ""):
            with self.subTest(account=value):
                posts, plans = start_body(after_full_read(nyroReadAccount=value))
                self.assertNotIn("quick", posts[0])
                self.assertEqual(posts[0]["known"], PLAN["plan"])
                self.assertEqual(len(plans), 1)

    def test_an_old_helper_gets_a_full_read(self):
        posts, plans = start_body(after_full_read(), status={**IDLE, "version": 29})
        self.assertEqual(len(posts), 1)
        self.assertNotIn("known", posts[0])
        self.assertNotIn("quick", posts[0])
        self.assertEqual(plans, [])

    def test_read_now_is_always_full(self):
        def check(page):
            page.wait_for_timeout(100)
            started = page.evaluate("window.nyroReadNow()")
            return started, scan_posts(page), plan_calls(page)

        storage = after_full_read(autoReadAt1="9999999999999")  # no read by the clock
        started, posts, plans = run(
            [reading(1)], status=NEW_HELPER, storage=storage, plan=PLAN, then=check
        )
        self.assertTrue(started)
        self.assertEqual(len(posts), 1)
        self.assertNotIn("quick", posts[0])
        self.assertEqual(posts[0]["known"], PLAN["plan"])  # sent, but never as quick
        self.assertEqual(len(plans), 1)

    def test_read_now_is_quick_when_the_warm_window_is_ready(self):
        def check(page):
            page.wait_for_timeout(100)
            started = page.evaluate("window.nyroReadNow()")
            return started, scan_posts(page), plan_calls(page)

        storage = after_full_read(autoReadAt1="9999999999999")  # no read by the clock
        started, posts, plans = run(
            [reading(1)], status=WARM_READY, storage=storage, plan=PLAN, then=check
        )
        self.assertTrue(started)
        self.assertEqual(len(posts), 1)
        self.assertIs(posts[0]["quick"], True)
        self.assertEqual(posts[0]["known"], PLAN["plan"])
        self.assertEqual(len(plans), 1)

    def test_read_now_stays_full_without_a_ready_window(self):
        other = [{"profile": "other", "state": "ready", "seq": 0}]
        cases = {
            "no list": {**WARM_READY, "warm": []},
            "still opening": {
                **WARM_READY,
                "warm": [{"profile": "", "state": "opening", "seq": 0}],
            },
            "another account": {**WARM_READY, "warm": other},
        }

        def check(page):
            page.wait_for_timeout(100)
            return page.evaluate("window.nyroReadNow()"), scan_posts(page)

        storage = after_full_read(autoReadAt1="9999999999999")
        for name, status in cases.items():
            with self.subTest(case=name):
                started, posts = run(
                    [reading(1)], status=status, storage=storage, plan=PLAN, then=check
                )
                self.assertTrue(started)
                self.assertEqual(len(posts), 1)
                self.assertNotIn("quick", posts[0])

    def test_read_now_stays_full_on_an_older_helper(self):
        def check(page):
            page.wait_for_timeout(100)
            return page.evaluate("window.nyroReadNow()"), scan_posts(page)

        storage = after_full_read(autoReadAt1="9999999999999")
        started, posts = run(
            [reading(1)],
            status={**WARM_READY, "version": 34},
            storage=storage,
            plan=PLAN,
            then=check,
        )
        self.assertTrue(started)
        self.assertEqual(len(posts), 1)
        self.assertNotIn("quick", posts[0])

    def test_a_quiet_read_never_starts_a_full_read(self):
        def check(page):
            page.wait_for_timeout(100)
            started = page.evaluate("window.nyroReadNow({quiet: true})")
            return started, scan_posts(page)

        today = after_full_read(autoReadAt1="9999999999999")
        stale = {"nyroReadAccount": "1", "autoReadAt1": "9999999999999"}
        cases = {
            "no ready window": (WARM_READY | {"warm": []}, today),
            "older helper": (WARM_READY | {"version": 34}, today),
            "no full read today": (WARM_READY, stale),
        }
        for name, (status, storage) in cases.items():
            with self.subTest(case=name):
                started, posts = run(
                    [reading(1)], status=status, storage=storage, plan=PLAN, then=check
                )
                self.assertFalse(started)
                self.assertEqual(posts, [])

        big = {
            "plan": {
                "top": [
                    {"handle": f"h{i}", "name": "N", "preview": "p" * 3000}
                    for i in range(50)
                ],
                "streaks": [],
            }
        }
        plans = {
            "plan fetch fails": {"plan": PLAN, "plan_status": 500},
            "plan too large": {"plan": big},
        }
        for name, extra in plans.items():
            with self.subTest(case=name):
                started, posts = run(
                    [reading(1)], status=WARM_READY, storage=today, then=check, **extra
                )
                self.assertFalse(started)
                self.assertEqual(posts, [])

    def test_a_quiet_read_with_nothing_new_shows_no_toast(self):
        def quiet_read(reply):
            def check(page):
                page.wait_for_timeout(100)
                started = page.evaluate("window.nyroReadNow({quiet: true})")
                tick(page)
                page.wait_for_timeout(100)
                return (
                    started,
                    scan_posts(page),
                    imports(page),
                    page.locator(".toast-text").all_inner_texts(),
                )

            # Read 10 minutes ago: not due by the clock, and older than this read.
            storage = after_full_read(autoReadAt1=str(now_ms() - 10 * 60 * 1000))
            last = {**done(), "stats": {"partial": True}}
            return run(
                [last],
                status=WARM_READY,
                storage=storage,
                plan=PLAN,
                import_reply=reply,
                then=check,
            )

        started, posts, sent, toasts = quiet_read(
            {"new": 0, "renames": 0, "changed": []}
        )
        self.assertTrue(started)
        self.assertIs(posts[0]["quick"], True)
        self.assertEqual(len(sent), 1)
        self.assertIs(sent[0]["partial"], True)
        self.assertEqual(toasts, [])

        _, _, _, toasts = quiet_read({"new": 2, "renames": 0, "changed": []})
        self.assertEqual(len(toasts), 1)
        self.assertIn("2 new TikTok chats found", toasts[0])

        _, _, _, toasts = quiet_read({"new": 0, "renames": 1, "changed": []})
        self.assertEqual(len(toasts), 2)  # the refreshed line, then the rename

    def test_a_failed_or_too_large_plan_gives_a_full_read(self):
        big = {
            "plan": {
                "top": [
                    {"handle": f"h{i}", "name": "N", "preview": "p" * 3000}
                    for i in range(50)
                ],
                "streaks": [],
            }
        }
        cases = {
            "server error": {"plan_status": 500},
            "no plan": {"plan": {"plan": None}},
            "too large": {"plan": big},
        }
        for name, extra in cases.items():
            with self.subTest(case=name):
                posts, plans = start_body(after_full_read(), **extra)
                self.assertEqual(len(plans), 1)
                self.assertEqual(len(posts), 1)
                self.assertNotIn("quick", posts[0])
                self.assertNotIn("known", posts[0])


def import_after_read(last, storage):
    """Run one read that ends with `last`; return the import body, the storage
    and the toasts."""

    def check(page):
        tick(page)
        page.wait_for_timeout(100)
        return (
            imports(page),
            page.evaluate(
                """() => ({
                  full: localStorage.getItem("nyroFullReadAt1"),
                  account: localStorage.getItem("nyroReadAccount"),
                })"""
            ),
            page.locator(".toast-text").all_inner_texts(),
        )

    return run([last], status=NEW_HELPER, storage=storage, then=check)


class QuickReadImportTests(SimpleTestCase):
    def test_partial_is_posted_only_when_the_helper_says_so(self):
        cases = [
            ({"partial": True}, True),
            ({"partial": False}, False),
            ({"partial": "true"}, False),
            ({"partial": 1}, False),
            ({}, False),
            (None, False),
        ]
        for stats, expected in cases:
            with self.subTest(stats=stats):
                last = {**done(), "stats": stats}
                sent, _, toasts = import_after_read(last, {})
                self.assertEqual(len(sent), 1)
                self.assertIs(sent[0]["partial"], expected)
                quick = "Your TikTok chats were refreshed (quick read)."
                self.assertEqual(quick in toasts, expected)

    def test_only_a_full_import_moves_the_full_read_clock(self):
        before = {"nyroFullReadAt1": "5"}
        partial = {**done(), "stats": {"partial": True}}
        _, stored, _ = import_after_read(partial, before)
        self.assertEqual(stored["full"], "5")  # a quick read leaves the clock alone
        self.assertEqual(stored["account"], "1")

        _, stored, _ = import_after_read(done(), before)
        self.assertGreater(int(stored["full"]), now_ms() - 60 * 1000)
        self.assertEqual(stored["account"], "1")


def compare_run(last, storage):
    """One read that ends with `last` (given the plan); return the scan body, the
    import body and the quick-check record the page left in storage."""

    def check(page):
        tick(page)
        page.wait_for_timeout(100)
        return (
            scan_posts(page),
            imports(page),
            page.evaluate('() => localStorage.getItem("nyroQuickCheck1")'),
        )

    return run(
        [last],
        status=NEW_HELPER,
        storage=storage,
        plan=PLAN,
        import_reply={"new": 0, "renames": 0, "changed": [], "quick_miss": 2},
        then=check,
    )


class QuickCheckTests(SimpleTestCase):
    def test_a_full_read_sends_known_and_compare_at(self):
        last = {**done(), "stats": {"partial": False, "quick_stop_at": 7}}
        posts, sent, stored = compare_run(last, {})
        self.assertEqual(posts[0]["known"], PLAN["plan"])
        self.assertNotIn("quick", posts[0])
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0]["compare_at"], 7)
        self.assertIs(sent[0]["partial"], False)
        record = json.loads(stored)
        self.assertEqual(record["missed"], 2)
        self.assertGreater(record["at"], now_ms() - 60 * 1000)

        # A quick read would not have stopped: nothing to compare, the record says so.
        last = {**done(), "stats": {"partial": False, "quick_stop_at": None}}
        _, sent, stored = compare_run(last, {})
        self.assertNotIn("compare_at", sent[0])
        self.assertIsNone(json.loads(stored)["missed"])

        # An older helper says nothing about it: no compare, no record.
        last = {**done(), "stats": {"partial": False}}
        _, sent, stored = compare_run(last, {})
        self.assertNotIn("compare_at", sent[0])
        self.assertIsNone(stored)

    def test_a_quick_read_leaves_the_quick_check_alone(self):
        before = json.dumps({"missed": 4, "at": 5})
        last = {**done(), "stats": {"partial": True, "quick_stop_at": 3}}
        _, sent, stored = compare_run(last, {"nyroQuickCheck1": before})
        self.assertEqual(len(sent), 1)
        self.assertIs(sent[0]["partial"], True)
        self.assertNotIn("compare_at", sent[0])
        self.assertEqual(stored, before)
