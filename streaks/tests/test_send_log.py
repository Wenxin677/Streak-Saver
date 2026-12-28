"""The send log assets/js/send-all.js posts after Send now: tried again when the
site is briefly away, and the owner is told when it could not be saved. Driven in
a real Chromium with a fake fetch and a fake clock."""

import json
from pathlib import Path
from unittest import SkipTest

from django.test import SimpleTestCase

from streaks.tests.test_missing_popup import launch

SCRIPT = Path(__file__).resolve().parents[2] / "assets/js/send-all.js"

PAGE = """
<button type="button" data-send-all data-helper="http://127.0.0.1:18765"
        data-sends="/inbox/sends/" data-csrf="t" data-account="1" data-profile="">
  Send now</button>
<script id="send-all-handles" type="application/json">["a"]</script>
"""

# `replies` are the site's answers to the send log, in order (0 is a network
# error); the last one repeats.
FAKE = """
(replies) => {
  window.posts = [];
  window.toasts = [];
  window.showToast = (text) => window.toasts.push(text);
  const last = { sent_handles: ["a"], emoji_handles: [], failed_handles: [] };
  window.fetch = (url, opts) => {
    let status = 200, data = {};
    if (url === "/inbox/sends/") {
      window.posts.push(opts.body);
      status = replies.length > 1 ? replies.shift() : replies[0];
      if (status === 0) return Promise.reject(new TypeError("offline"));
      data = { count: 1, failed_names: [], missing: [] };
    } else if (url.endsWith("/run")) status = 202;
    else data = { running: false, last };
    return Promise.resolve({
      status, ok: status < 400,
      text: () => Promise.resolve(JSON.stringify(data)),
      json: () => Promise.resolve(data),
    });
  };
  localStorage.setItem("laptopHelperToken", "tok");
}
"""

LOST = "could not save the send log"


def run(replies):
    from playwright.sync_api import sync_playwright

    html = "<!doctype html><html><body>" + PAGE + "</body></html>"
    with sync_playwright() as pw:
        try:
            browser = launch(pw)
        except Exception as exc:  # noqa: BLE001
            raise SkipTest(f"no Chromium: {type(exc).__name__}") from exc
        try:
            page = browser.new_page()
            page.clock.install()
            page.route(
                "http://site.test/**",
                lambda route: route.fulfill(content_type="text/html", body=html),
            )
            page.goto("http://site.test/", wait_until="load")
            page.evaluate(FAKE, replies)
            page.add_script_tag(path=str(SCRIPT))
            page.click("[data-send-all]")
            for _ in range(12):
                page.wait_for_timeout(30)
                page.clock.run_for(2100)
            page.wait_for_timeout(100)
            return (
                page.evaluate("window.posts"),
                page.evaluate("window.toasts"),
                page.locator("[data-send-all]").is_enabled(),
            )
        finally:
            browser.close()


class SendLogTests(SimpleTestCase):
    def test_a_503_or_a_lost_connection_is_tried_again_and_recorded(self):
        for first in (503, 0):
            with self.subTest(first=first):
                posts, toasts, enabled = run([first, 200])
                self.assertEqual(len(posts), 2)
                self.assertEqual(posts[0], posts[1])
                self.assertTrue(json.loads(posts[0])["run"])
                self.assertFalse([t for t in toasts if LOST in t])
                self.assertTrue(enabled)

    def test_a_site_that_stays_down_is_said_after_the_last_try(self):
        posts, toasts, enabled = run([503])
        self.assertEqual(len(posts), 4)
        self.assertEqual(len([t for t in toasts if LOST in t]), 1)
        self.assertTrue(enabled)

    def test_a_refused_log_is_said_without_another_try(self):
        posts, toasts, _ = run([403])
        self.assertEqual(len(posts), 1)
        self.assertTrue([t for t in toasts if LOST in t])
