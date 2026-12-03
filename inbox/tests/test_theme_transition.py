"""The light / dark switch (assets/js/theme.js): the new theme grows as a circle
from the pressed toggle, in both directions, and the browser bar colour follows.
Checked in a real Chromium against the live test server; skipped when no browser
is installed. Database work is done before the browser starts (see
test_page_transitions)."""

import unittest

from django.conf import settings
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.urls import reverse

from inbox.tests.helpers import chat, make_account, seed
from inbox.tests.test_page_transitions import _OneRequestAtATime
from inbox.tests.test_preload_tabs import _launch

# Counts the view transitions the page starts and notes if a reveal clip ran.
SPY = """
window.__vt = 0;
const start = Document.prototype.startViewTransition;
if (start) {
  Document.prototype.startViewTransition = function (cb) {
    window.__vt += 1;
    return start.call(this, cb);
  };
}
"""

STATE = """() => ({
  theme: document.documentElement.dataset.theme || null,
  stored: localStorage.getItem('theme'),
  bar: document.querySelector('meta[name=theme-color]').content,
  bg: getComputedStyle(document.documentElement).getPropertyValue('--bg').trim(),
  vt: window.__vt,
  busy: document.documentElement.classList.contains('vt-theme'),
  names: [...document.querySelectorAll('.theme-toggle-active')].length,
})"""


class ThemeTransitionTests(StaticLiveServerTestCase):
    static_handler = _OneRequestAtATime

    def setUp(self):
        account = make_account("ana")
        seed(account, [chat(f"@u{i}", streak=i % 9) for i in range(5)])
        self.client.force_login(account.owner)
        self.session = self.client.cookies[settings.SESSION_COOKIE_NAME].value
        self.home = self.live_server_url + reverse("home")
        self.login = self.live_server_url + reverse("login")

    def _run(self, check, signed_in=True, **context_options):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise unittest.SkipTest("Playwright is not installed") from None
        with sync_playwright() as pw:
            try:
                browser = _launch(pw)
            except Exception as exc:  # noqa: BLE001 - any launch failure
                raise unittest.SkipTest(f"no Chromium: {type(exc).__name__}") from exc
            try:
                context = browser.new_context(**context_options)
                context.add_init_script("window.requestIdleCallback = () => 0")
                context.add_init_script(SPY)
                if signed_in:
                    context.add_cookies(
                        [
                            {
                                "name": settings.SESSION_COOKIE_NAME,
                                "value": self.session,
                                "url": self.live_server_url,
                            }
                        ]
                    )
                page = context.new_page()
                errors = []
                page.on("pageerror", lambda exc: errors.append(str(exc)))
                page.goto(self.home if signed_in else self.login)
                page.wait_for_load_state("load")
                check(page)
                self.assertEqual(errors, [])
            finally:
                browser.close()

    def _settled(self, page):
        page.wait_for_function(
            "() => !document.documentElement.classList.contains('vt-theme')"
        )

    def test_both_directions_reveal_and_the_browser_bar_follows(self):
        def check(page):
            page.evaluate("localStorage.clear()")
            page.reload()
            start = page.evaluate(STATE)
            toggle = page.locator("header .theme-toggle")
            go = "dark" if start["bg"] == "#eef2f8" else "light"
            for want in (go, "light" if go == "dark" else "dark"):
                toggle.click()
                self._settled(page)
                now = page.evaluate(STATE)
                self.assertEqual(now["theme"], want)
                self.assertEqual(now["stored"], want)
                self.assertEqual(now["bar"], now["bg"])
                self.assertFalse(now["busy"])
                self.assertEqual(now["names"], 0)
                self.assertEqual(
                    toggle.get_attribute("aria-label"),
                    f"Switch to {'light' if want == 'dark' else 'dark'} mode",
                )
            self.assertEqual(page.evaluate(STATE)["vt"], 2)

        self._run(check, color_scheme="light")

    def test_the_saved_choice_sets_the_bar_before_any_press(self):
        def check(page):
            page.evaluate("localStorage.setItem('theme', 'dark')")
            page.reload()
            now = page.evaluate(STATE)
            self.assertEqual(now["theme"], "dark")
            self.assertEqual(now["bar"], now["bg"])
            self.assertEqual(now["bar"], "#0f1623")
            self.assertEqual(now["vt"], 0)  # opening in dark plays nothing

        self._run(check, color_scheme="light")

    def test_reduced_motion_changes_the_theme_without_a_transition(self):
        def check(page):
            page.evaluate("localStorage.clear()")
            page.reload()
            page.locator("header .theme-toggle").click()
            now = page.evaluate(STATE)
            self.assertEqual(now["theme"], "dark")
            self.assertEqual(now["bar"], now["bg"])
            self.assertEqual(now["vt"], 0)

        self._run(check, color_scheme="light", reduced_motion="reduce")

    def test_the_profile_dialog_and_sign_in_page_toggles_work(self):
        def check(page):
            page.evaluate("localStorage.clear()")
            page.reload()
            page.locator("#profile-open, .profile-chip").first.click()
            page.wait_for_selector("dialog.profile[open]")
            button = page.locator(".profile-foot [data-theme-toggle]")
            button.click()
            self._settled(page)
            self.assertEqual(page.evaluate(STATE)["theme"], "dark")
            self.assertIn("Light mode", button.inner_text())
            button.click()
            self._settled(page)
            self.assertEqual(page.evaluate(STATE)["theme"], "light")

        self._run(check, color_scheme="light")

    def test_the_sign_in_page_toggle_works(self):
        def check(page):
            page.evaluate("localStorage.clear()")
            page.reload()
            page.locator("[data-theme-toggle]").click()
            self._settled(page)
            now = page.evaluate(STATE)
            self.assertEqual(now["theme"], "dark")
            self.assertEqual(now["bar"], now["bg"])

        self._run(check, signed_in=False, color_scheme="light")
