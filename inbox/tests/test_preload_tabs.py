"""The main tabs preload their page on intent (assets/js/preload.js), checked in
a real Chromium against the live test server.

Skipped when no browser is installed. Database work is done before the browser
starts: Playwright runs an event loop in this thread, and Django refuses ORM
calls from a thread with a running loop.
"""

import unittest

from django.conf import settings
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.urls import reverse

from inbox.tests.helpers import make_account


def _launch(pw):
    try:
        return pw.chromium.launch()
    except Exception:  # noqa: BLE001 - no bundled browser; try the system one
        return pw.chromium.launch(executable_path="/opt/pw-browsers/chromium")


class PreloadTabsTests(StaticLiveServerTestCase):
    def setUp(self):
        account = make_account("ana")
        self.client.force_login(account.owner)
        self.session = self.client.cookies[settings.SESSION_COOKIE_NAME].value
        self.home = self.live_server_url + reverse("home")
        self.streaks = self.live_server_url + reverse("inbox:inbox")

    def _run(self, check, idle_preload=False):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise unittest.SkipTest("Playwright is not installed") from None
        with sync_playwright() as pw:
            # Only a browser that cannot start is a skip (CI installs none);
            # anything that goes wrong after that is a real failure.
            try:
                browser = _launch(pw)
            except Exception as exc:  # noqa: BLE001 - any launch failure
                raise unittest.SkipTest(f"no Chromium: {type(exc).__name__}") from exc
            try:
                self._check_in(browser, check, idle_preload)
            finally:
                browser.close()

    def _check_in(self, browser, check, idle_preload):
        context = browser.new_context()
        if not idle_preload:
            # The hover tests need a page that has not preloaded its tabs yet.
            context.add_init_script("window.requestIdleCallback = () => 0")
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
        # (kind, url) of every request for the Streaks page: "fetch" is the
        # preload, or the page asked for after a click when there was none.
        asked = []
        page.on(
            "request",
            lambda r: (
                asked.append((r.resource_type, r.url))
                if r.url == self.streaks
                else None
            ),
        )
        page.goto(self.home)
        page.wait_for_load_state("load")
        page.evaluate("window.__notReloaded = true")
        check(page, asked)
        self.assertEqual(errors, [])

    def _tab(self, page, section):
        return page.locator(f'.tabs[data-tabs] a[data-section="{section}"]')

    def _wait_for_streaks(self, page):
        # Selectors, not wait_for_function: the page's CSP forbids eval.
        page.wait_for_selector('#main[data-section="inbox"]')
        page.wait_for_selector('.tabs a[data-section="inbox"][aria-current="page"]')

    def test_hover_preloads_and_click_uses_the_preload(self):
        def check(page, asked):
            with page.expect_response(lambda r: r.url == self.streaks):
                self._tab(page, "inbox").hover()
            self.assertEqual(asked, [("fetch", self.streaks)])
            self._tab(page, "inbox").click()
            self._wait_for_streaks(page)
            self.assertEqual(asked, [("fetch", self.streaks)])  # nothing new sent
            self.assertEqual(page.url, self.streaks)
            self.assertTrue(page.evaluate("window.__notReloaded"))
            self.assertEqual(page.locator("main#main").count(), 1)
            swapped_title = page.title()
            page.reload()
            self.assertEqual(swapped_title, page.title())

        self._run(check)

    def test_back_after_a_preloaded_tab_returns_to_the_dashboard(self):
        def check(page, asked):
            with page.expect_response(lambda r: r.url == self.streaks):
                self._tab(page, "inbox").hover()
            self._tab(page, "inbox").click()
            self._wait_for_streaks(page)
            page.go_back()
            page.wait_for_selector('#main[data-section="home"]')
            self.assertEqual(page.url, self.home)

        self._run(check)

    def test_a_write_after_the_preload_makes_the_click_ask_the_server(self):
        def check(page, asked):
            with page.expect_response(lambda r: r.url == self.streaks):
                self._tab(page, "inbox").hover()
            # Any POST (here one the server rejects) counts as a write.
            page.evaluate("fetch('/inbox/import/', {method: 'POST'}).catch(() => null)")
            page.wait_for_load_state("networkidle")
            with page.expect_response(lambda r: r.url == self.streaks):
                self._tab(page, "inbox").click()
            self._wait_for_streaks(page)
            # The stale preload was dropped: the page was asked for again after
            # the write (by htmx, or by a new preload the click's focus began).
            self.assertEqual(len(asked), 2)
            self.assertTrue(page.evaluate("window.__notReloaded"))

        self._run(check)

    def test_a_failed_preload_falls_back_to_the_normal_tab_request(self):
        def check(page, asked):
            calls = []

            def route(r):
                # Only the preload (the first request) fails; the click's own
                # request goes through.
                calls.append(r.request.resource_type)
                if len(calls) == 1:
                    r.abort()
                else:
                    r.continue_()

            page.route(self.streaks, route)
            self._tab(page, "inbox").hover()
            page.wait_for_timeout(300)  # let the aborted preload settle
            with page.expect_response(lambda r: r.url == self.streaks):
                self._tab(page, "inbox").click()
            self._wait_for_streaks(page)
            self.assertEqual(page.url, self.streaks)
            self.assertEqual(len(asked), 2)  # the failed preload, then the click's
            self.assertTrue(page.evaluate("window.__notReloaded"))

        self._run(check)

    def test_the_current_tab_is_not_preloaded(self):
        def check(page, asked):
            home_requests = []
            page.on(
                "request",
                lambda r: (
                    home_requests.append(r.url)
                    if r.resource_type == "fetch" and r.url == self.home
                    else None
                ),
            )
            self._tab(page, "home").hover()
            page.wait_for_timeout(300)
            self.assertEqual(home_requests, [])

        self._run(check)

    def test_every_tab_is_preloaded_when_the_page_opens(self):
        def check(page, asked):
            # No hover: the Streaks page is fetched in the background alone.
            page.wait_for_selector("body")
            with page.expect_response(lambda r: r.url == self.streaks, timeout=8000):
                pass
            self.assertEqual(asked, [("fetch", self.streaks)])
            self._tab(page, "inbox").click()
            self._wait_for_streaks(page)
            self.assertEqual(asked, [("fetch", self.streaks)])  # the click sent nothing
            self.assertTrue(page.evaluate("window.__notReloaded"))

        self._run(check, idle_preload=True)
