"""Moving between the main tabs (assets/js/nav.js), checked in a real Chromium
against the live test server: Back and Forward, scroll, quick clicks, the
skeleton and the slide direction.

Skipped when no browser is installed. Database work is done before the browser
starts: Playwright runs an event loop in this thread, and Django refuses ORM
calls from a thread with a running loop.
"""

import threading
import unittest

from django.conf import settings
from django.contrib.staticfiles.handlers import StaticFilesHandler
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.urls import reverse

from inbox.tests.helpers import chat, make_account, seed
from inbox.tests.test_preload_tabs import _launch

_one_at_a_time = threading.Lock()


class _OneRequestAtATime(StaticFilesHandler):
    """The live test server shares one in-memory SQLite connection between its
    request threads, and SQLite fails ("bad parameter or other API misuse")
    when quick clicks make requests overlap. Production has a connection per
    thread, so these tests answer one request at a time and check the page's
    own logic, not SQLite's thread safety."""

    def __call__(self, environ, start_response):
        with _one_at_a_time:
            body = super().__call__(environ, start_response)
            try:
                return list(body)
            finally:
                if hasattr(body, "close"):
                    body.close()


class PageTransitionTests(StaticLiveServerTestCase):
    static_handler = _OneRequestAtATime

    def setUp(self):
        account = make_account("ana")
        self.account_owner = account.owner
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
                # These tests drive pages that have not been preloaded; the
                # background preload of every tab on open has its own test.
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
                page.on(
                    "console",
                    lambda m: (
                        print("   ", m.text) if m.text.startswith("nav:") else None
                    ),
                )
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

    def _pill_on(self, page, section, label=""):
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
        self.fail(f"the tab pill did not settle on {section} after {label}: {box}")

    def test_a_new_tab_opens_on_the_dashboard_and_a_refresh_stays(self):
        def check(page):
            page.evaluate("sessionStorage.clear()")
            page.goto(self.urls["inbox"])
            self._at(page, "home")
            page.goto(self.urls["inbox"])  # same tab, later visit: stays
            self._at(page, "inbox")
            page.reload()
            self._at(page, "inbox")

        self._run(check)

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

    def test_the_profile_card_is_filled_in_before_the_chip_is_clicked(self):
        def check(page):
            # No click yet: the card loads by itself shortly after the page.
            page.wait_for_selector("#profile-body .profile-card", state="attached")
            page.locator("[data-profile-open]").click()
            page.wait_for_selector("dialog#profile[open]")
            # Filled in the moment it opens, not a "Loading" line.
            self.assertNotIn("Loading", page.locator("#profile-body").inner_text())
            self.assertEqual(page.locator("#profile-body .profile-card").count(), 1)

        self._run(check)

    def test_a_switch_reopens_the_new_accounts_card_without_a_second_fetch(self):
        from inbox import services

        second = services.add_account(self.account_owner, "Second")

        def check(page):
            page.wait_for_selector("#profile-body .profile-card", state="attached")
            fetched = []
            page.on(
                "request",
                lambda r: fetched.append(r.url) if "/inbox/profile/" in r.url else None,
            )
            page.locator("[data-profile-open]").click()
            page.wait_for_selector("dialog#profile[open]")
            page.locator("[data-card-switch] button").click()
            # The page reloads and the card opens on the new account, already filled.
            page.wait_for_selector(
                f"dialog#profile[open] .profile-card[data-card-account='{second.pk}']"
            )
            self.assertNotIn("Loading", page.locator("#profile-body").inner_text())
            self.assertEqual(fetched, [])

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
        def state(page):
            return page.evaluate(
                """() => {
                    const main = document.getElementById('main');
                    const tab = document.querySelector('.tabs a[aria-current]');
                    return {url: location.href,
                            section: main && main.dataset.section,
                            current: tab && tab.dataset.section,
                            mains: document.querySelectorAll('main#main').length};
                }"""
            )

        by_url = {v: k for k, v in self.urls.items()}

        def settle(page, label, expected=None):
            # Wait (up to 6 s) until the page reaches where the last click or
            # history step leads (for history steps: the entry the browser ends
            # on, which can differ from the arithmetic when it merges quick
            # steps) and stays there, then check strictly that the address, the
            # page and the active tab agree and the pill is on it.
            steady = 0
            for _ in range(60):
                page.wait_for_timeout(100)
                found = state(page)
                want = expected or by_url.get(
                    page.evaluate("navigation.currentEntry.url")
                )
                if by_url.get(found["url"]) == want and found["section"] == want:
                    steady += 1
                    if steady >= 3:
                        break
                else:
                    steady = 0
            found = state(page)
            want = expected or by_url.get(page.evaluate("navigation.currentEntry.url"))
            self.assertEqual(by_url.get(found["url"]), want, f"{label}: {found}")
            self.assertEqual(found["section"], want, f"{label}: {found}")
            self.assertEqual(found["current"], want, f"{label}: {found}")
            self.assertEqual(found["mains"], 1, f"{label}: {found}")
            self._pill_on(page, want, label)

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
                settle(page, f"clicks {order}", order[-1])
            # Back and Forward in quick bursts. Each step is kept inside the
            # history (a step past the first entry would leave the page).
            walk = """async (steps) => {
                let i = navigation.currentEntry.index;
                const n = navigation.entries().length;
                for (const d of steps) {
                    if (i + d >= 0 && i + d < n) { i += d; history.go(d); }
                    await new Promise((r) => setTimeout(r, 15));
                }
            }"""
            for steps in (
                [-1, -1, 1, 1],
                [-1, 1],
                [-2, 1, -1, 2],
                [1, -1, -1, -1, 2],
                [-1, -1, -1, 1, 1, 1],
            ):
                page.evaluate(walk, steps)
                settle(page, f"history steps {steps}")
            self.assertTrue(page.evaluate("window.__notReloaded"))

        self._run(check)

    def test_a_slow_page_shows_a_progress_bar_and_a_quick_one_does_not(self):
        def check(page):
            page.evaluate(
                """() => {
                    window.__bar = false;
                    new MutationObserver(() => {
                        if (document.documentElement.classList.contains(
                                'is-navigating'))
                            window.__bar = true;
                    }).observe(document.documentElement, {
                        attributes: true, attributeFilter: ['class']});
                }"""
            )
            # A quick page (already preloaded by the hover): no bar.
            self._tab(page, "inbox").hover()
            page.wait_for_timeout(500)
            self._tab(page, "inbox").click()
            self._at(page, "inbox")
            page.wait_for_timeout(300)
            self.assertFalse(page.evaluate("window.__bar"))

            # A slow one: the bar runs, then goes when the page lands.
            def slow(route):
                page.wait_for_timeout(700)
                route.continue_()

            page.route(self.urls["connection"], slow)
            self._tab(page, "connection").click()
            page.wait_for_selector("html.is-navigating")
            page.wait_for_selector("#main[aria-busy]")
            self._at(page, "connection")
            self.assertEqual(page.locator("html.is-navigating").count(), 0)
            self.assertEqual(page.locator("#main[aria-busy]").count(), 0)

        self._run(check)

    def test_an_answer_that_is_not_a_page_of_the_app_is_never_swapped_in(self):
        def check(page):
            def maintenance(route):
                # A proxy or maintenance page: a 200 with no #main in it.
                if route.request.resource_type == "fetch":
                    route.fulfill(
                        status=200, body="<html><body>Back soon</body></html>"
                    )
                else:
                    route.continue_()

            page.route(self.urls["connection"], maintenance)
            self._tab(page, "connection").click()
            # nav.js loads the real page plainly; the fake one never shows.
            page.wait_for_url(self.urls["connection"])
            page.wait_for_selector('#main[data-section="connection"]')
            self.assertNotIn("Back soon", page.content())
            self.assertEqual(page.locator("main#main").count(), 1)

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
