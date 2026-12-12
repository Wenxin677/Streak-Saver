"""Connect / Read chats on Settings when a quick read is already running on the
helper (assets/js/laptop.js), and the open-time read when storage is unusable,
in a real Chromium against a fake helper (fetch is replaced)."""

import json
from unittest import SkipTest

from django.test import SimpleTestCase

from inbox.tests.test_autoread_progress import (
    FAKE_FETCH as AUTOREAD_FETCH,
)
from inbox.tests.test_autoread_progress import (
    IDLE,
    launch,
    reading,
)
from inbox.tests.test_autoread_progress import (
    PAGE as AUTOREAD_PAGE,
)
from inbox.tests.test_autoread_progress import (
    SCRIPT as AUTOREAD_SCRIPT,
)
from inbox.tests.test_read_times import PAGE, SCRIPT

STATUS = {"version": 30, "can_scan": True, "can_send": True, "running": False}

FAKE_FETCH = """
(cfg) => {
  window.scans = cfg.scans;
  window.fetch = (url, opts) => {
    const path = url.replace("http://127.0.0.1:18765", "");
    let status = 200, data = {};
    if (path === "/status") data = cfg.status;
    else if (path === "/scan" && opts && opts.method === "POST") {
      status = 409; data = { error: "busy" };
    } else if (path === "/scan") {
      data = window.scans.length > 1 ? window.scans.shift() : window.scans[0];
    } else {
      const n = Number(sessionStorage.getItem("imports") || 0);
      sessionStorage.setItem("imports", String(n + 1));
      data = { count: 2, new: 0, next: "/inbox/pick/" };
    }
    return Promise.resolve({
      status, ok: status < 400,
      text: () => Promise.resolve(JSON.stringify(data)),
      json: () => Promise.resolve(data),
    });
  };
  localStorage.setItem("laptopHelperToken", "tok");
}
"""


def connect_after(last_scan):
    """Press Connect while the helper is already reading; return what happened."""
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
            page.evaluate(
                FAKE_FETCH,
                {"status": STATUS, "scans": [{"running": True}, last_scan]},
            )
            page.add_script_tag(path=str(SCRIPT))
            page.click("#helper-connect")
            for _ in range(2):
                page.wait_for_timeout(50)
                page.clock.run_for(2100)
                page.wait_for_timeout(50)
            page.wait_for_load_state("load")
            return {
                "imports": page.evaluate("Number(sessionStorage.getItem('imports'))"),
                "text": page.locator("[data-helper-status]").inner_text(),
                "full": page.evaluate("localStorage.getItem('nyroFullReadAt1')"),
                "account": page.evaluate("localStorage.getItem('nyroReadAccount')"),
            }
        finally:
            browser.close()


def chats(n, **stats):
    return {
        "running": False,
        "phase": "done",
        "chats": [{"handle": f"c{i}", "name": f"C{i}"} for i in range(n)],
        "problem": "",
        "stats": stats,
        "me": "",
    }


class TakeoverTests(SimpleTestCase):
    def test_a_partial_read_taken_over_on_settings_is_not_imported(self):
        got = connect_after(chats(2, partial=True, rows=2))
        self.assertEqual(got["imports"], 0)
        self.assertIsNone(got["full"])
        self.assertIsNone(got["account"])
        self.assertIn("quick refresh", got["text"])
        self.assertIn("full read", got["text"])

    def test_a_full_read_on_settings_still_imports(self):
        got = connect_after(chats(2, partial=False, rows=2))
        self.assertEqual(got["imports"], 1)

    def test_a_full_read_without_stats_still_imports_and_notes_the_time(self):
        got = connect_after(chats(2))
        self.assertEqual(got["imports"], 1)
        self.assertIsNotNone(got["full"])
        self.assertEqual(got["account"], "1")


class UnusableStorageTests(SimpleTestCase):
    def test_the_open_read_falls_back_to_a_full_body_when_storage_throws(self):
        from playwright.sync_api import sync_playwright

        html = "<!doctype html><html><body>" + AUTOREAD_PAGE.format(known=5)
        html += "</body></html>"
        cfg = {
            "scans": [reading(1)],
            "status": {**IDLE, "version": 30},
            "storage": {},
            "importReply": {"new": 0, "renames": 0, "changed": []},
            "plan": {"plan": {"top": [], "streaks": []}},
        }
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
                page.evaluate(AUTOREAD_FETCH, cfg)
                page.evaluate(
                    """() => {
                      const get = Storage.prototype.getItem;
                      Storage.prototype.getItem = function (k) {
                        if (k === "laptopHelperToken") return get.call(this, k);
                        throw new Error("blocked");
                      };
                      Storage.prototype.setItem = () => { throw new Error("no"); };
                    }"""
                )
                page.add_script_tag(path=str(AUTOREAD_SCRIPT))
                page.wait_for_timeout(300)
                posts = [
                    json.loads(c["body"])
                    for c in page.evaluate("window.calls")
                    if c["method"] == "POST" and c["url"].endswith("/scan")
                ]
            finally:
                browser.close()
        self.assertEqual(len(posts), 1)
        self.assertNotIn("quick", posts[0])
        # A full read still carries the stored chats (for the compare check).
        self.assertEqual(posts[0].get("known"), {"top": [], "streaks": []})
