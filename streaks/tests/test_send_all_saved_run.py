"""A send run saved in session storage (assets/js/send-all.js) is only resumed when
it names the helper address this page names and a path on this site; otherwise it
is dropped and the helper token goes nowhere else. Driven in a real Chromium with a
fake fetch (nothing leaves the page)."""

from pathlib import Path
from unittest import SkipTest

from django.test import SimpleTestCase

from streaks.tests.test_missing_popup import launch

SCRIPT = Path(__file__).resolve().parents[2] / "assets/js/send-all.js"
HELPER = "http://127.0.0.1:18765"

PAGE = f"""
<div id="autoread" hidden data-account="1" data-url="{HELPER}"
     data-sends="/inbox/sends/"></div>
<button type="button" data-send-all data-helper="{HELPER}" data-sends="/inbox/sends/"
        data-csrf="t" data-account="1" data-profile="">Send now</button>
<script id="send-all-handles" type="application/json">["@a"]</script>
"""

FAKE = """
(saved) => {
  window.calls = [];
  window.showToast = () => {};
  localStorage.setItem("laptopHelperToken", "tok");
  sessionStorage.setItem("sendRun", JSON.stringify(saved));
  window.fetch = (url, opts) => {
    opts = opts || {};
    const auth = (opts.headers || {}).Authorization || "";
    window.calls.push({ url: String(url), auth });
    const data = { running: false, last: null };
    return Promise.resolve({
      status: 200, ok: true,
      text: () => Promise.resolve(JSON.stringify(data)),
      json: () => Promise.resolve(data),
    });
  };
}
"""


def drive(saved, wait=300):
    from playwright.sync_api import sync_playwright

    html = "<!doctype html><html><body>" + PAGE + "</body></html>"
    with sync_playwright() as pw:
        try:
            browser = launch(pw)
        except Exception as exc:  # noqa: BLE001
            raise SkipTest(f"no Chromium: {type(exc).__name__}") from exc
        try:
            page = browser.new_page()
            page.route(
                "http://site.test/**",
                lambda route: route.fulfill(content_type="text/html", body=html),
            )
            page.goto("http://site.test/", wait_until="load")
            page.evaluate(FAKE, saved)
            page.add_script_tag(path=str(SCRIPT))
            page.wait_for_timeout(wait)
            return page.evaluate(
                """() => ({
                  calls: window.calls,
                  saved: sessionStorage.getItem('sendRun'),
                  label: document.querySelector('[data-send-all]').textContent,
                })"""
            )
        finally:
            browser.close()


def box(**over):
    saved = {"base": HELPER, "sends": "/inbox/sends/", "csrf": "t"}
    return {**saved, "account": 1, "count": 1, **over}


class SavedRunTests(SimpleTestCase):
    def test_a_valid_saved_run_resumes(self):
        got = drive(box(), wait=2600)  # the resumed run polls after 2 s
        self.assertTrue(got["calls"])
        self.assertTrue(all(c["url"].startswith(HELPER) for c in got["calls"]))
        self.assertEqual(got["calls"][0]["auth"], "Bearer tok")

    def assert_dropped(self, saved):
        got = drive(saved)
        for c in got["calls"]:
            self.assertTrue(c["url"].startswith(HELPER), c)
        self.assertFalse([c for c in got["calls"] if "evil" in c["url"]])
        self.assertIsNone(got["saved"])
        self.assertEqual(got["label"], "Send now")

    def test_a_foreign_helper_address_is_dropped(self):
        self.assert_dropped(box(base="http://evil.test:18765"))

    def test_a_protocol_relative_sends_is_dropped(self):
        self.assert_dropped(box(sends="//evil.test/inbox/sends/"))

    def test_an_absolute_sends_is_dropped(self):
        self.assert_dropped(box(sends="http://evil.test/inbox/sends/"))

    def test_a_path_with_a_tab_or_newline_is_dropped(self):
        # URL parsing drops tabs and newlines, so "/\t/evil.test/x" means //evil.test/x
        self.assert_dropped(box(sends="/\t/evil.test/inbox/sends/"))
        self.assert_dropped(box(sends="/\n/evil.test/inbox/sends/"))

    def test_another_path_on_this_site_is_dropped(self):
        self.assert_dropped(box(sends="/inbox/remove/1/"))
