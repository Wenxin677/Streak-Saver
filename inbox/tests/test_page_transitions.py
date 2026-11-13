"""Moving between the main tabs (assets/js/nav.js), checked in a real Chromium
against the live test server: Back and Forward, scroll, quick clicks, the
skeleton and the slide direction.

Skipped when no browser is installed. Database work is done before the browser
starts: Playwright runs an event loop in this thread, and Django refuses ORM
calls from a thread with a running loop.
"""

import unittest

from django.conf import settings
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.urls import reverse

from inbox.tests.helpers import chat, make_account, seed
from inbox.tests.test_preload_tabs import _launch


class PageTransitionTests(StaticLiveServerTestCase):
    def setUp(self):
        account = make_account("ana")
        seed(account, [chat(f"@u{i}", streak=i % 9) for i in range(80)])
        self.client.force_login(account.owner)
        self.session = self.client.cookies[settings.SESSION_COOKIE_NAME].value
        base = self.live_server_url
        self.urls = {
            "home": base + reverse("home"),
            "inbox": base + reverse("inbox:inbox"),
            "connection": base + reverse("inbox:connection"),
        }

    def _run(self, check, **context_options):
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
                page.goto(self.urls["home"])
                page.wait_for_load_state("load")
                page.evaluate("window.__notReloaded = true")
                check(page)
                self.assertEqual(errors, [])
            finally:
                browser.close()

    def _tab(self, page, section):
        return page.locator(f'.tabs[data-tabs] a[data-section="{section}"]')

    def _at(self, page, section):
        page.wait_for_selector(f'#main[data-section="{section}"]')
        page.wait_for_selector(
            f'.tabs a[data-section="{section}"][aria-current="page"]'
        )
        self.assertEqual(page.url, self.urls[section])

    def _pill_on(self, page, section):
        """The pill is shown and ends exactly on the current tab (it slides for
        a moment first, so this waits for it instead of sleeping)."""
        measure = """(section) => {
            const pill = document.querySelector('.tab-ind');
            const tab = document.querySelector(
                `.tabs a[data-section="${section}"]`);
            const p = pill.getBoundingClientRect();
            const t = tab.getBoundingClientRect();
            return {on: pill.classList.contains('on'),
                    off: Math.max(Math.abs(p.x - t.x), Math.abs(p.width - t.width),
                                  Math.abs(p.y - t.y))};
        }"""
        box = None
        for _ in range(30):
            box = page.evaluate(measure, section)
            if box["on"] and box["off"] < 1.5:
                return
            page.wait_for_timeout(100)
        self.fail(f"the tab pill did not settle on {section}: {box}")

    def test_back_and_forward_swap_only_the_page_and_keep_the_header_working(self):
        def check(page):
            self._tab(page, "inbox").click()
            self._at(page, "inbox")
            self._tab(page, "connection").click()
            self._at(page, "connection")
            for section, step in (
                ("inbox", page.go_back),
                ("home", page.go_back),
                ("inbox", page.go_forward),
            ):
                step()
                self._at(page, section)
                self._pill_on(page, section)
                self.assertEqual(page.locator("main#main").count(), 1)
                self.assertTrue(page.evaluate("window.__notReloaded"))
            # The header was not rebuilt: the profile card still opens.
            page.locator("[data-profile-open]").click()
            page.wait_for_selector("dialog#profile[open]")

        self._run(check)

    def test_back_returns_to_where_the_page_was_scrolled(self):
        def check(page):
            self._tab(page, "inbox").click()
            self._at(page, "inbox")
            page.evaluate("window.scrollTo(0, 500)")
            page.wait_for_timeout(300)  # the position is saved after a pause
            before = page.evaluate("window.scrollY")
            self.assertGreater(before, 100)
            self._tab(page, "connection").click()
            self._at(page, "connection")
            self.assertEqual(page.evaluate("window.scrollY"), 0)
            page.go_back()
            self._at(page, "inbox")
            page.wait_for_timeout(100)
            self.assertAlmostEqual(page.evaluate("window.scrollY"), before, delta=2)

        self._run(check)

    def test_quick_clicks_and_history_bursts_end_consistent(self):
        def settle(page):
            page.wait_for_timeout(700)
            state = page.evaluate(
                """() => ({url: location.href,
                           section: document.getElementById('main').dataset.section,
                           current: document.querySelector(
                               '.tabs a[aria-current]').dataset.section,
                           mains: document.querySelectorAll('main#main').length})"""
            )
            wanted = {v: k for k, v in self.urls.items()}[state["url"]]
            self.assertEqual(state["section"], wanted)
            self.assertEqual(state["current"], wanted)
            self.assertEqual(state["mains"], 1)
            self._pill_on(page, wanted)

        def check(page):
            clicks = (
                ("inbox", "connection", "home"),
                ("connection", "inbox", "connection"),
                ("inbox", "home", "inbox"),
            )
            for order in clicks:
                page.evaluate(
                    """(order) => order.forEach((section, i) => setTimeout(() =>
                        document.querySelector(
                            `.tabs a[data-section="${section}"]`).click(),
                        i * 20))""",
                    list(order),
                )
                settle(page)
            # Back and Forward in quick bursts that stay inside the history
            # (the clicks above left several entries behind this one).
            for burst in (
                "history.back(); history.back(); history.forward(); history.forward()",
                "history.back(); setTimeout(() => history.forward(), 30)",
                "history.back(); history.back(); setTimeout(() => history.go(2), 20)",
            ):
                page.evaluate(f"() => {{ {burst} }}")
                settle(page)
            self.assertTrue(page.evaluate("window.__notReloaded"))

        self._run(check)

    def test_a_slow_page_shows_a_skeleton_and_a_quick_one_does_not(self):
        def check(page):
            page.evaluate(
                """() => {
                    window.__skeleton = false;
                    new MutationObserver(() => {
                        const main = document.getElementById('main');
                        if (main.classList.contains('is-loading'))
                            window.__skeleton = true;
                    }).observe(document.body, {
                        attributes: true, subtree: true, attributeFilter: ['class']});
                }"""
            )
            # A quick page (already preloaded by the hover): no skeleton.
            self._tab(page, "inbox").hover()
            page.wait_for_timeout(500)
            self._tab(page, "inbox").click()
            self._at(page, "inbox")
            page.wait_for_timeout(300)
            self.assertFalse(page.evaluate("window.__skeleton"))

            # A slow one: the skeleton shows, then goes when the page lands.
            def slow(route):
                page.wait_for_timeout(700)
                route.continue_()

            page.route(self.urls["connection"], slow)
            self._tab(page, "connection").click()
            page.wait_for_selector("#main.is-loading")
            page.wait_for_selector("#main[aria-busy]")
            self._at(page, "connection")
            self.assertEqual(page.locator("#main.is-loading").count(), 0)
            self.assertEqual(page.locator("#main[aria-busy]").count(), 0)

        self._run(check)

    def test_the_slide_goes_the_way_the_tabs_run(self):
        def check(page):
            self._tab(page, "connection").click()
            self._at(page, "connection")
            self.assertEqual(
                page.evaluate("document.documentElement.dataset.dir"), "fwd"
            )
            page.go_back()
            self._at(page, "home")
            self.assertEqual(
                page.evaluate("document.documentElement.dataset.dir"), "back"
            )

        self._run(check)

    def test_a_tab_switch_does_not_shift_the_layout(self):
        def check(page):
            page.evaluate(
                """() => {
                    window.__shift = 0;
                    new PerformanceObserver((list) => {
                        for (const e of list.getEntries())
                            if (!e.hadRecentInput) window.__shift += e.value;
                    }).observe({type: 'layout-shift', buffered: true});
                }"""
            )
            for section in ("inbox", "connection", "home"):
                self._tab(page, section).click()
                self._at(page, section)
                page.wait_for_timeout(400)
            self.assertLess(page.evaluate("window.__shift"), 0.02)

        self._run(check)

    def test_navigation_works_when_the_device_asks_for_less_motion(self):
        def check(page):
            self._tab(page, "inbox").click()
            self._at(page, "inbox")
            page.go_back()
            self._at(page, "home")
            self._pill_on(page, "home")

        self._run(check, reduced_motion="reduce")
