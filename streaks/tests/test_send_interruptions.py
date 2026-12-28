"""What can go wrong on the way while the page follows a send (send-all.js) or a
list of accounts (run-all.js): a slow run, a sleeping laptop, a helper or a site
that does not answer for a while. Real Chromium, fake helper and site, fake clock."""

from django.test import SimpleTestCase

from streaks.tests import test_run_all_browser as lists
from streaks.tests import test_send_resume as one

LOST = "Lost contact with Nyro. Is the laptop awake and Nyro still running?"
SLOW = "No chat has finished for 10 minutes. Stopping."


def running(done):
    return {"running": True, "progress": {"done": done, "total": 3}}


def start(page):
    page.click("[data-send-all]")
    page.wait_for_timeout(100)


def say(page, status):
    page.evaluate("(s) => { window.statuses = [s]; }", status)


def stops(page):
    return len([c for c in page.evaluate("window.calls") if c["url"].endswith("/stop")])


def toasts(page):
    return page.evaluate("window.toasts")


def minutes(page, count):
    """`count` minutes with the page awake: it keeps asking."""
    for _ in range(count * 2):
        page.clock.run_for(30_000)
        page.wait_for_timeout(20)


def follow(then):
    return one.browse([{}, running(0)], lambda page: (start(page), then(page))[1])


class SlowRunTests(SimpleTestCase):
    def test_a_long_run_that_keeps_finishing_chats_is_not_stopped(self):
        def go(page):
            for done in (1, 2):
                minutes(page, 8)
                say(page, running(done))
            minutes(page, 8)
            return stops(page), toasts(page)

        count, said = follow(go)
        self.assertEqual(count, 0)
        self.assertNotIn(SLOW, said)

    def test_no_chat_finished_for_ten_minutes_stops_the_run(self):
        def go(page):
            minutes(page, 9)
            before = stops(page)
            minutes(page, 2)
            return before, stops(page), toasts(page)

        before, after, said = follow(go)
        self.assertEqual((before, after), (0, 1))
        self.assertIn(SLOW, said)

    def test_time_the_laptop_slept_is_not_counted(self):
        def go(page):
            one.tick(page, 2)
            page.clock.fast_forward("01:00:00")
            one.tick(page, 3)
            return stops(page), one.state(page)["disabled"]

        self.assertEqual(follow(go), (0, True))


class UnreachableTests(SimpleTestCase):
    def fail_status(self, page, times):
        page.evaluate(
            """(times) => { const real = window.fetch; window.missed = 0;
              window.fetch = (url, opts) =>
                url.endsWith('/status') && window.missed < times && ++window.missed
                  ? Promise.reject(new TypeError('offline')) : real(url, opts); }""",
            times,
        )

    def test_a_helper_that_answers_again_within_a_minute_is_followed_on(self):
        def go(page):
            self.fail_status(page, 29)
            say(page, {"running": False, "last": one.LAST})
            one.tick(page, 32)
            return toasts(page), len(one.sends(page))

        said, posted = follow(go)
        self.assertNotIn(LOST, said)
        self.assertEqual(posted, 1)

    def test_a_helper_that_stays_silent_is_given_up(self):
        def go(page):
            self.fail_status(page, 99)
            one.tick(page, 32)
            return toasts(page), one.state(page)["disabled"]

        said, disabled = follow(go)
        self.assertIn(LOST, said)
        self.assertFalse(disabled)


class SendLogHangTests(SimpleTestCase):
    def test_a_log_request_with_no_answer_is_tried_again(self):
        def go(page):
            page.evaluate(
                """() => { const real = window.fetch; window.posts = 0;
                  window.fetch = (url, opts) => {
                    if (url !== '/inbox/sends/' || ++window.posts > 1)
                      return real(url, opts);
                    return new Promise((_, fail) =>
                      opts.signal.addEventListener('abort', () => fail(new Error())));
                  }; }"""
            )
            start(page)
            one.tick(page, 2)
            minutes(page, 2)
            return page.evaluate("window.posts"), one.state(page)["disabled"]

        answer = [{"running": False, "last": one.LAST}]
        self.assertEqual(one.browse([{}, *answer], go), (2, False))


class TogetherTests(SimpleTestCase):
    def test_a_stuck_account_sent_together_is_stopped_after_ten_minutes(self):
        def go(page):
            page.evaluate(
                """() => { const real = window.fetch;
                  window.fetch = (url, opts) => {
                    if (!url.endsWith('/run')) return real(url, opts);
                    return Promise.resolve({ status: 202,
                      text: () => Promise.resolve('{"run": 7}') });
                  };
                  window.nyroSendFor({ account: 1, handles: ['a', 'b', 'c'],
                                       together: true }); }"""
            )
            say(page, {"runs": [{"id": 7, "state": "running"}]})
            minutes(page, 9)
            before = stops(page)
            minutes(page, 2)
            return before, stops(page)

        self.assertEqual(one.browse([{}], go), (0, 1))


class ChatListTests(SimpleTestCase):
    def send_all(self, answer):
        """Send all, with the second account's chat list answered by `answer`
        (a JavaScript expression) the first time."""

        def go(page):
            page.evaluate(
                """(answer) => { const real = window.fetch; window.asked = 0;
                  window.fetch = (url, opts) =>
                    url.includes('send-list/2/') && !window.asked++
                      ? eval(answer)(opts) : real(url, opts); }""",
                answer,
            )
            page.click("[data-send-all-accounts]")
            lists.settle(page)
            for _ in range(20):
                lists.tick(page, 5000)
            return (
                lists.sends(page),
                page.inner_text("[data-run-all-status]"),
                page.evaluate("window.asked"),
            )

        return lists.drive(go)

    def assert_went_on(self, answer):
        self.assertEqual(self.send_all(answer), ([1, 2, 3], "All done", 2))

    def test_a_dropped_request_is_tried_again(self):
        self.assert_went_on("() => Promise.reject(new TypeError('offline'))")

    def test_a_server_error_is_tried_again(self):
        self.assert_went_on("() => Promise.resolve({ status: 502, ok: false })")

    def test_a_request_with_no_answer_is_tried_again(self):
        self.assert_went_on(
            "(opts) => new Promise((_, fail) =>"
            " opts.signal.addEventListener('abort', () => fail(new Error())))"
        )

    def test_a_refusal_pauses_at_once(self):
        order, text, asked = self.send_all(
            "() => Promise.resolve({ status: 404, ok: false })"
        )
        self.assertEqual((order, asked), ([1], 1))
        self.assertIn("Paused", text)
