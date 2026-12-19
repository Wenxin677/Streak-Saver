"""The dashboard "Stop background activity" box (assets/js/bg-stop.js) together with
assets/js/warm.js, driven in a real Chromium against a fake helper (fetch is
replaced; nothing leaves the page)."""

import json
from pathlib import Path
from unittest import SkipTest

from django.test import SimpleTestCase

JS = Path(__file__).resolve().parents[2] / "assets/js"

PAGE = """
<div id="autoread" hidden data-linked="1" data-account="1" data-profile="acct1"
     data-url="http://127.0.0.1:18765"></div>
<section data-bg-box hidden>
  <div class="bg-row">
    <span role="status" aria-live="polite">
      <i class="bg-dot"></i><span data-bg-text></span>
    </span>
    <button type="button" data-bg-toggle>Stop background activity</button>
  </div>
</section>
"""

SETUP = """
(cfg) => {
  window.calls = [];
  window.toasts = [];
  window.showToast = (text) => window.toasts.push(text);
  window.fetch = (url, opts) => {
    opts = opts || {};
    const path = url.replace("http://127.0.0.1:18765", "");
    window.calls.push({ method: opts.method || "GET", path, body: opts.body || null });
    const data = path === "/status" ? { version: 22, can_warm: true } : { warm: [] };
    return Promise.resolve({
      status: 200, ok: true,
      text: () => Promise.resolve(JSON.stringify(data)),
      json: () => Promise.resolve(data),
    });
  };
  navigator.getBattery = undefined;
  if (cfg.token) localStorage.setItem("laptopHelperToken", "tok");
  for (const [k, v] of Object.entries(cfg.storage)) localStorage.setItem(k, v);
}
"""


def launch(pw):
    try:
        return pw.chromium.launch()
    except Exception:  # noqa: BLE001
        return pw.chromium.launch(executable_path="/opt/pw-browsers/chromium")


def run(*, token=True, storage=None, then):
    from playwright.sync_api import sync_playwright

    cfg = {"token": token, "storage": storage or {}}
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
            page.evaluate(SETUP, cfg)
            page.add_script_tag(path=str(JS / "warm.js"))
            page.add_script_tag(path=str(JS / "bg-stop.js"))
            page.wait_for_timeout(100)
            return then(page)
        finally:
            browser.close()


def calls(page, path):
    return [c for c in page.evaluate("window.calls") if c["path"] == path]


def label(page):
    return page.inner_text("[data-bg-toggle]")


class BgStopTests(SimpleTestCase):
    def test_box_stays_hidden_without_a_token(self):
        def check(page):
            return page.evaluate("document.querySelector('[data-bg-box]').hidden")

        self.assertTrue(run(token=False, then=check))

    def test_box_shows_with_a_token_in_the_on_state(self):
        def check(page):
            hidden = page.evaluate("document.querySelector('[data-bg-box]').hidden")
            off = page.evaluate(
                "document.querySelector('.bg-row').classList.contains('off')"
            )
            return hidden, label(page), page.inner_text("[data-bg-text]"), off

        hidden, text_label, text, off = run(then=check)
        self.assertFalse(off)
        self.assertFalse(hidden)
        self.assertEqual(text_label, "Stop background activity")
        self.assertEqual(text, "Hidden TikTok window ready")

    def test_stop_closes_once_and_flips_the_button(self):
        def check(page):
            page.click("[data-bg-toggle]")
            page.wait_for_timeout(100)
            return (
                page.evaluate("localStorage.getItem('nyroWarm')"),
                calls(page, "/warm/close"),
                label(page),
                page.evaluate("window.toasts"),
            )

        stored, closes, text_label, toasts = run(then=check)
        self.assertEqual(stored, "off")
        self.assertEqual(len(closes), 1)
        self.assertEqual(closes[0]["method"], "POST")
        self.assertEqual(json.loads(closes[0]["body"]), {})
        self.assertEqual(text_label, "Start background activity")
        self.assertEqual(len(toasts), 1)

    def test_start_sets_on_and_sends_a_beat(self):
        def check(page):
            before = len(calls(page, "/warm"))
            page.click("[data-bg-toggle]")
            page.wait_for_timeout(100)
            return (
                page.evaluate("localStorage.getItem('nyroWarm')"),
                before,
                len(calls(page, "/warm")),
                label(page),
            )

        stored, before, after, text_label = run(storage={"nyroWarm": "off"}, then=check)
        self.assertEqual(stored, "on")
        self.assertEqual(before, 0)
        self.assertEqual(after, 1)
        self.assertEqual(text_label, "Stop background activity")

    def test_state_is_read_from_storage_on_load(self):
        def check(page):
            return (
                label(page),
                page.inner_text("[data-bg-text]"),
                page.evaluate(
                    "document.querySelector('.bg-row').classList.contains('off')"
                ),
            )

        text_label, text, off = run(storage={"nyroWarm": "off"}, then=check)
        self.assertTrue(off)
        self.assertEqual(text_label, "Start background activity")
        self.assertEqual(text, "Background activity stopped")
