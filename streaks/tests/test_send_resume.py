"""Send now progress that outlives its page, and the busy button, for
assets/js/send-all.js in a real Chromium against a fake helper and site (fetch is
replaced; nothing leaves the page). Time is a fake clock."""

import json
from pathlib import Path
from unittest import SkipTest

from django.test import SimpleTestCase

SCRIPT = Path(__file__).resolve().parents[2] / "assets/js/send-all.js"

PAGE = """
<button type="button" data-send-all data-helper="http://127.0.0.1:18765"
        data-sends="/inbox/sends/" data-csrf="t" data-account="1" data-profile=""
        data-emoji="1">Send now</button>
<div data-send-progress hidden>
  <span data-send-progress-text></span><b data-send-progress-pct></b>
  <progress max="100" data-send-progress-bar></progress>
</div>
<script id="send-all-handles" type="application/json">["a", "b", "c"]</script>
"""

# cfg.statuses: GET /status answers in order (the last repeats); the sends POST
# waits for window.releaseSends() when cfg.hold is set; /pair waits for ever.
FAKE = """
(cfg) => {
  window.calls = [];
  window.toasts = [];
  window.showToast = (text) => window.toasts.push(text);
  window.statuses = cfg.statuses;
  window.releaseSends = () => {};
  window.fetch = (url, opts) => {
    opts = opts || {};
    const method = opts.method || "GET";
    window.calls.push({ method, url, body: opts.body || null });
    let status = 200, data = {};
    const reply = () => Promise.resolve({
      status, ok: status < 400,
      text: () => Promise.resolve(JSON.stringify(data)),
      json: () => Promise.resolve(data),
    });
    if (url.startsWith("http://127.0.0.1")) {
      const path = url.replace("http://127.0.0.1:18765", "");
      if (path === "/run") status = 202;
      else if (path === "/pair") return new Promise(() => {});
      else if (path === "/status") {
        const list = window.statuses;
        data = list.length > 1 ? list.shift() : list[0];
      }
    } else {
      data = { count: 1, failed_names: [], missing: [] };
      if (cfg.hold) {
        return new Promise((go) => { window.releaseSends = () => go(reply()); });
      }
    }
    return reply();
  };
  if (cfg.token) localStorage.setItem("laptopHelperToken", "tok");
  else localStorage.removeItem("laptopHelperToken");
}
"""

LAST = {
    "sent_handles": ["a", "b", "c"],
    "emoji_handles": [],
    "failed_handles": [],
    "missing_handles": [],
    "problem": "",
}


def launch(pw):
    try:
        return pw.chromium.launch()
    except Exception:  # noqa: BLE001
        return pw.chromium.launch(executable_path="/opt/pw-browsers/chromium")


def browse(statuses, then, *, hold=False, token=True, box=None):
    """Open the page with a helper that answers `statuses`, start the script (with
    `box` already in sessionStorage, if given), and return `then(page)`."""
    from playwright.sync_api import sync_playwright

    cfg = {"statuses": statuses, "hold": hold, "token": token}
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
            page.evaluate(FAKE, cfg)
            if box:
                page.evaluate(
                    "(b) => sessionStorage.setItem('sendRun', JSON.stringify(b))", box
                )
            page.add_script_tag(path=str(SCRIPT))
            page.wait_for_timeout(100)
            return then(page)
        finally:
            browser.close()


def tick(page, times=1):
    for _ in range(times):
        page.wait_for_timeout(50)
        page.clock.run_for(2100)
        page.wait_for_timeout(50)


def state(page):
    return page.evaluate(
        """() => {
          const p = document.querySelector("[data-send-progress]");
          const b = document.querySelector("[data-send-all]");
          return {
            hidden: p.hidden,
            text: p.querySelector("[data-send-progress-text]").textContent,
            disabled: b.disabled,
            label: b.textContent,
            box: sessionStorage.getItem("sendRun"),
          };
        }"""
    )


def sends(page):
    return [c for c in page.evaluate("window.calls") if c["url"] == "/inbox/sends/"]


BOX = {
    "base": "http://127.0.0.1:18765",
    "sends": "/inbox/sends/",
    "csrf": "t",
    "account": 1,
    "count": 3,
}


class SendResumeTests(SimpleTestCase):
    def test_progress_shows_after_a_reload_when_the_helper_reports_a_run(self):
        running = {"running": True, "progress": {"done": 1, "total": 3}}

        def check(page):
            got = state(page)
            return got, sends(page)

        got, posted = browse([running], check)  # no run box in this tab
        self.assertFalse(got["hidden"])
        self.assertEqual(got["text"], "Sent 1 of 3 chats")
        self.assertTrue(got["disabled"])
        self.assertEqual(posted, [])

    def test_a_run_without_progress_shows_a_moving_bar(self):
        got = browse([{"running": True}], state)
        self.assertFalse(got["hidden"])
        self.assertEqual(got["text"], "Sending…")

    def test_nothing_shows_when_the_helper_is_idle(self):
        got = browse([{"running": False, "last": LAST}], state)
        self.assertTrue(got["hidden"])
        self.assertFalse(got["disabled"])

    def test_a_watching_tab_never_posts_the_sends(self):
        def check(page):
            tick(page, 3)
            return state(page), sends(page)

        got, posted = browse(
            [{"running": True}, {"running": False, "last": LAST}], check
        )
        self.assertEqual(posted, [])
        self.assertTrue(got["hidden"])
        self.assertFalse(got["disabled"])

    def test_the_tab_with_the_run_box_posts_once(self):
        def check(page):
            tick(page, 3)
            return sends(page)

        posted = browse([{"running": False, "last": LAST}], check, box=BOX)
        self.assertEqual(len(posted), 1)

    def test_the_button_stays_busy_until_the_sends_are_recorded(self):
        def check(page):
            page.click("[data-send-all]")
            tick(page, 2)  # the helper has finished; the site has not answered
            during = state(page)
            during_posts = len(sends(page))
            page.evaluate("window.releaseSends()")
            page.wait_for_timeout(100)
            tick(page)
            return during, during_posts, state(page), len(sends(page))

        during, during_posts, after, total = browse(
            [{"running": True}, {"running": False, "last": LAST}], check, hold=True
        )
        self.assertEqual(during_posts, 1)
        self.assertTrue(during["disabled"])
        self.assertFalse(during["hidden"])
        self.assertIsNone(during["box"])  # cleared first: a reload cannot record twice
        self.assertEqual(total, 1)
        self.assertFalse(after["disabled"])
        self.assertTrue(after["hidden"])
        self.assertEqual(after["label"], "Send now")

    def test_the_run_box_is_saved_before_the_allow_prompt(self):
        def check(page):
            page.click("[data-send-all]")
            page.wait_for_timeout(100)
            return state(page)

        got = browse([{"running": False}], check, token=False)
        self.assertTrue(got["disabled"])
        self.assertTrue(json.loads(got["box"])["pending"])

    def test_the_run_box_is_cleared_when_the_start_fails(self):
        def check(page):
            page.evaluate("localStorage.setItem('laptopHelperToken', 'tok')")
            page.evaluate(
                "() => { const f = window.fetch; window.fetch = (u, o) =>"
                " u.endsWith('/run') ? Promise.reject(new Error('x')) : f(u, o); }"
            )
            page.click("[data-send-all]")
            page.wait_for_timeout(100)
            return state(page)

        got = browse([{"running": False}], check)
        self.assertIsNone(got["box"])
        self.assertFalse(got["disabled"])

    def test_three_failed_status_calls_in_a_row_are_tolerated(self):
        def check(page):
            page.click("[data-send-all]")
            page.wait_for_timeout(100)
            page.evaluate(
                "() => { const f = window.fetch; window.n = 0;"
                " window.fetch = (u, o) => (u.endsWith('/status') && window.n++ < 2)"
                " ? Promise.reject(new Error('x')) : f(u, o); }"
            )
            tick(page, 4)
            return state(page), sends(page)

        got, posted = browse([{"running": False, "last": LAST}], check)
        self.assertEqual(len(posted), 1)  # two failures did not end the run
        self.assertFalse(got["disabled"])
