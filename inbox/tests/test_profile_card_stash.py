"""The profile card handed to the reloaded page after an account switch
(assets/js/profile-card.js): a stashed card that is not the expected markup is
dropped and never inserted. Driven in a real Chromium with a fake htmx."""

import time
from pathlib import Path
from unittest import SkipTest

from django.test import SimpleTestCase

from streaks.tests.test_missing_popup import launch

SCRIPT = Path(__file__).resolve().parents[2] / "assets/js/profile-card.js"

PAGE = """
<div id="autoread" hidden data-account="7"></div>
<button type="button" data-profile-open>Me</button>
<div id="profile-body">Loading</div>
"""

CARD = (
    '<div class="profile-card" data-card-account="7"><p>ok</p>'
    '<script id="profile-send-handles" type="application/json">["@a"]</script>'
    '<svg viewBox="0 0 24 24"><use href="#i"/></svg></div>'
)

SETUP = """
(cfg) => {
  window.__pwned = 0;
  window.htmx = { process: () => { window.__processed = true; }, trigger: () => {} };
  sessionStorage.setItem("profileCardReopen", "1");
  sessionStorage.setItem("profileCardHtml", JSON.stringify(cfg));
}
"""


def load(html, *, account="7", age=0):
    from playwright.sync_api import sync_playwright

    stash = {"account": account, "html": html, "at": int(time.time() * 1000) - age}
    page_html = "<!doctype html><html><body>" + PAGE + "</body></html>"
    with sync_playwright() as pw:
        try:
            browser = launch(pw)
        except Exception as exc:  # noqa: BLE001
            raise SkipTest(f"no Chromium: {type(exc).__name__}") from exc
        try:
            page = browser.new_page()
            page.route(
                "http://site.test/**",
                lambda route: route.fulfill(content_type="text/html", body=page_html),
            )
            page.goto("http://site.test/", wait_until="load")
            page.evaluate(SETUP, stash)
            page.set_content(page_html)  # keeps the session storage of this origin
            page.evaluate(
                "document.documentElement.removeAttribute('data-card-reopen')"
            )
            page.add_script_tag(path=str(SCRIPT))
            page.evaluate("window.dispatchEvent(new Event('DOMContentLoaded'))")
            page.wait_for_timeout(100)
            return page.evaluate(
                """() => ({
                  card: document.querySelectorAll('#profile-body .profile-card').length,
                  body: document.getElementById('profile-body').innerHTML,
                  pwned: window.__pwned,
                  processed: !!window.__processed,
                  left: sessionStorage.getItem('profileCardHtml'),
                })"""
            )
        finally:
            browser.close()


class ProfileCardStashTests(SimpleTestCase):
    def test_a_valid_card_still_renders(self):
        got = load(CARD)
        self.assertEqual(got["card"], 1)
        self.assertTrue(got["processed"])
        self.assertIsNone(got["left"])

    def assert_dropped(self, html, **kw):
        got = load(html, **kw)
        self.assertEqual(got["card"], 0)
        self.assertFalse(got["processed"])
        self.assertEqual(got["pwned"], 0)
        self.assertNotIn("onerror", got["body"])
        self.assertNotIn("<script", got["body"])

    def test_a_script_is_dropped(self):
        self.assert_dropped(
            CARD.replace("<p>ok</p>", "<script>window.__pwned=1</script>")
        )

    def test_a_script_inside_svg_is_dropped(self):
        self.assert_dropped(
            CARD.replace("<p>ok</p>", "<svg><script>window.__pwned=1</script></svg>")
        )

    def test_an_image_with_a_handler_is_dropped(self):
        bad = CARD.replace("<p>ok</p>", '<img src="x" onerror="window.__pwned=1">')
        self.assert_dropped(bad)

    def test_an_unexpected_root_is_dropped(self):
        self.assert_dropped('<img src="x" onerror="window.__pwned=1">')
        self.assert_dropped('<div class="other" data-card-account="7"></div>')

    def test_two_roots_are_dropped(self):
        self.assert_dropped(CARD + '<img src="x" onerror="window.__pwned=1">')

    def test_a_card_for_another_account_is_dropped(self):
        self.assert_dropped(CARD, account="8")

    def test_an_old_card_is_dropped(self):
        self.assert_dropped(CARD, age=60000)
