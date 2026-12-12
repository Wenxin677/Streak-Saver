"""The "Last read" timing line of assets/js/laptop.js, driven in a real Chromium
against a fake helper (fetch is replaced; nothing leaves the page)."""

import json
from pathlib import Path
from unittest import SkipTest

from django.test import SimpleTestCase

SCRIPT = Path(__file__).resolve().parents[2] / "assets/js/laptop.js"

PAGE = """
<div id="helper" data-url="http://127.0.0.1:18765" data-version="21"
     data-account="1" data-profile="" data-start="start" data-sends="/sends/"
     data-import="/inbox/import/" data-csrf="t" data-emoji="0">
  <input id="helper-token">
  <p id="helper-state"></p>
  <p data-helper-status></p>
  <p id="read-times" hidden></p>
  <button id="helper-check">Check</button>
  <button id="helper-run">Run</button>
  <button id="helper-test">Test</button>
  <button id="helper-stop">Stop</button>
  <button id="helper-quit">Quit</button>
  <button id="helper-forget">Forget</button>
  <button id="helper-connect">Connect</button>
</div>
"""

STATUS = {"version": 21, "can_scan": True, "can_send": True, "running": False}

FAKE_FETCH = """
(cfg) => {
  window.fetch = (url, opts) => {
    const path = url.replace("http://127.0.0.1:18765", "");
    let status = 200, data = {};
    if (path === "/status") data = cfg.status;
    else if (path === "/scan") data = cfg.scan;
    return Promise.resolve({
      status, ok: true,
      text: () => Promise.resolve(JSON.stringify(data)),
      json: () => Promise.resolve(data),
    });
  };
  localStorage.setItem("laptopHelperToken", "tok");
  for (const [k, v] of Object.entries(cfg.storage)) localStorage.setItem(k, v);
}
"""


def launch(pw):
    try:
        return pw.chromium.launch()
    except Exception:  # noqa: BLE001
        return pw.chromium.launch(executable_path="/opt/pw-browsers/chromium")


def line(scan, storage=None):
    """The timing line after the page checks the helper: (hidden, text, bold tags)."""
    from playwright.sync_api import sync_playwright

    cfg = {"status": STATUS, "scan": scan, "storage": storage or {}}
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
            page.evaluate(FAKE_FETCH, cfg)
            page.add_script_tag(path=str(SCRIPT))
            page.wait_for_function(
                "document.getElementById('helper-state').textContent"
                ".startsWith('Running')"
            )
            page.wait_for_timeout(200)
            return page.evaluate(
                """() => {
                  const el = document.getElementById("read-times");
                  return { hidden: el.hidden, text: el.textContent,
                           tags: el.querySelectorAll("*").length };
                }"""
            )
        finally:
            browser.close()


TIMES = {
    "launch_ms": 1200,
    "load_ms": 3400,
    "names_ms": 2000,
    "scroll_ms": 8100,
    "end_ms": 4000,
    "total_ms": 19300,
}


def scan_with(times):
    return {"running": False, "chats": [], "stats": {"times": times}}


class ReadTimesTests(SimpleTestCase):
    def test_settings_shows_the_last_read_times(self):
        got = line(scan_with(TIMES))
        self.assertFalse(got["hidden"])
        self.assertEqual(
            got["text"],
            "Last read: launch 1.2 s, page 3.4 s, names 2.0 s, scroll 8.1 s, "
            "end of list 4.0 s, total 19.3 s. This is the helper's latest read, "
            "whichever account it was for.",
        )

    def test_the_save_time_comes_from_this_browser(self):
        saved = json.dumps({"ms": 600, "at": 1700000000000})
        got = line(scan_with(TIMES), {"nyroReadSave": saved})
        self.assertIn("end of list 4.0 s, save 0.6 s, total 19.3 s.", got["text"])

    def test_a_broken_save_record_is_ignored(self):
        got = line(scan_with(TIMES), {"nyroReadSave": "{not json"})
        self.assertFalse(got["hidden"])
        self.assertNotIn("save", got["text"])

    def test_an_old_helper_without_times_shows_nothing(self):
        for scan in (
            {"running": False, "chats": [], "stats": {"rows": 3}},
            {"running": False, "chats": []},
            {"running": True, "phase": "reading"},
        ):
            with self.subTest(scan=scan):
                got = line(scan)
                self.assertTrue(got["hidden"])
                self.assertEqual(got["text"], "")

    def test_read_times_are_never_html(self):
        bad = {
            **TIMES,
            "launch_ms": "<b>1</b>",
            "load_ms": -5,
            "names_ms": 3600001,
            "total_ms": "<img src=x>",
        }
        got = line(scan_with(bad))
        self.assertFalse(got["hidden"])
        self.assertEqual(got["tags"], 0)
        self.assertNotIn("<", got["text"])
        self.assertEqual(
            got["text"],
            "Last read: scroll 8.1 s, end of list 4.0 s. "
            "This is the helper's latest read, whichever account it was for.",
        )
