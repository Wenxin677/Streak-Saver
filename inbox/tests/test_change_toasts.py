"""The dashboard's change notices are pop-ups that close by themselves
(assets/js/change-toasts.js), checked in a real Chromium against the live test
server. Closing one saves its dismissal, so it stays gone after a reload.

Skipped when no browser is installed. Database work is done before the browser
starts: Playwright runs an event loop in this thread, and Django refuses ORM
calls from a thread with a running loop.
"""

import unittest

from django.conf import settings
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.urls import reverse

from inbox import services
from inbox.adapters.base import Chat
from inbox.tests.helpers import make_account

PIC = "https://p16-sign.tiktokcdn.com/tos-avt/abc123~tplv-100x100.jpeg?x-expires=1"
PIC_NEW = "https://p16-sign.tiktokcdn.com/tos-avt/zzz999~tplv-100x100.jpeg"


def _launch(pw):
    try:
        return pw.chromium.launch()
    except Exception:  # noqa: BLE001 - no bundled browser; try the system one
        return pw.chromium.launch(executable_path="/opt/pw-browsers/chromium")


class ChangeToastTests(StaticLiveServerTestCase):
    def setUp(self):
        self.account = make_account("ana")
        services._store(self.account, [Chat("@mia", "Mia", "hi", uid="1", avatar=PIC)])
        services._store(
            self.account, [Chat("@mia", "Mia", "hi", uid="1", avatar=PIC_NEW)]
        )
        self.client.force_login(self.account.owner)
        self.session = self.client.cookies[settings.SESSION_COOKIE_NAME].value
        self.home = self.live_server_url + reverse("home")

    def _open(self, browser, reduced_motion=False, life=600000, init_script=""):
        context = browser.new_context(
            reduced_motion="reduce" if reduced_motion else "no-preference"
        )
        context.add_cookies(
            [
                {
                    "name": settings.SESSION_COOKIE_NAME,
                    "value": self.session,
                    "url": self.live_server_url,
                }
            ]
        )
        # How long a pop-up stays (ms), read by change-toasts.js. A test that
        # acts on a pop-up holds it open so a slow runner cannot outlast it.
        context.add_init_script(
            "document.addEventListener('DOMContentLoaded', () => {"
            f" document.body.dataset.changeLife = '{life}'; }});"
        )
        if init_script:
            context.add_init_script(init_script)
        page = context.new_page()
        self.errors = []
        page.on("pageerror", lambda exc: self.errors.append(str(exc)))
        self.dismissals = []
        page.on(
            "response",
            lambda r: self.dismissals.append(r) if "/dismiss/" in r.url else None,
        )
        # Back as soon as the page script has run: the pop-up's 4 s timer starts
        # then, and a slow runner waiting for the full load would outlast it.
        page.goto(self.home, wait_until="domcontentloaded")
        return page

    def _wait_for_dismissal(self, page):
        # A pop-up that leaves does not wait for its Dismiss request, so wait for
        # the answer before the browser closes and the database is read.
        for _ in range(150):
            if self.dismissals:
                return
            page.wait_for_timeout(100)
        self.fail("The pop-up's Dismiss request was never answered")

    def _run(self, check):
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
                check(browser)
            finally:
                browser.close()

    def _changed_left(self):
        return self.account.conversations.filter(renamed_at__isnull=False).count()

    def test_a_change_pops_up_and_leaves_by_itself(self):
        def check(browser):
            page = self._open(browser, life=1500)
            toast = page.locator(".change-toast")
            toast.wait_for(state="attached")
            toast.wait_for(state="detached", timeout=15000)
            self._wait_for_dismissal(page)
            self.assertEqual(self.errors, [])

        self._run(check)
        self.assertEqual(self._changed_left(), 0)

    def test_the_close_button_dismisses_it_for_good(self):
        def check(browser):
            page = self._open(browser)
            with page.expect_response(lambda r: "/dismiss/" in r.url):
                page.locator(".change-toast .toast-close").click()
            page.locator(".change-toast").wait_for(state="detached", timeout=3000)

        self._run(check)
        self.assertEqual(self._changed_left(), 0)

    def test_a_hovered_pop_up_stays_until_the_pointer_leaves(self):
        # The pointer is "over" it from the moment it appears (dispatched in the
        # page, so a slow runner cannot be late), the way a real hover pauses it.
        enter = (
            "new MutationObserver(() => document.querySelectorAll('.change-toast')"
            ".forEach((t) => { if (!t._over) { t._over = 1;"
            " t.dispatchEvent(new PointerEvent('pointerenter')); } }))"
            ".observe(document, { childList: true, subtree: true });"
        )

        def check(browser):
            page = self._open(browser, life=1500, init_script=enter)
            toast = page.locator(".change-toast")
            toast.wait_for(state="attached")
            self.assertIn("changed their picture", toast.inner_text())
            self.assertEqual(page.locator("main .rename-ask").count(), 0)
            page.wait_for_timeout(4000)  # well past its 1.5 s
            self.assertTrue(toast.is_visible())
            self.assertFalse(toast.evaluate("t => t.classList.contains('leaving')"))
            toast.evaluate("t => t.dispatchEvent(new PointerEvent('pointerleave'))")
            toast.wait_for(state="detached", timeout=15000)
            self._wait_for_dismissal(page)

        self._run(check)
        self.assertEqual(self._changed_left(), 0)

    def test_it_still_leaves_with_reduced_motion(self):
        def check(browser):
            page = self._open(browser, reduced_motion=True, life=6000)
            toast = page.locator(".change-toast")
            toast.wait_for(state="attached")
            # The site-wide reduced-motion rule shortens CSS animations to
            # nothing; the pop-up must still stay long enough to read.
            page.wait_for_timeout(2000)
            self.assertTrue(toast.is_visible())
            toast.wait_for(state="detached", timeout=15000)
            self._wait_for_dismissal(page)

        self._run(check)
        self.assertEqual(self._changed_left(), 0)

    def test_a_tab_round_trip_does_not_pop_the_same_notice_twice(self):
        def check(browser):
            page = self._open(browser)
            page.locator(".change-toast").wait_for(state="attached")
            # Keyboard focus pauses its timer, so a slow round trip cannot
            # outlast it (a click on the tab bar does not take the focus away).
            page.focus(".change-toast .toast-close")
            # Leave and return while the pop-up is still counting down.
            page.click('nav a[data-section="inbox"]')
            page.wait_for_url("**/inbox/**")
            page.click('nav a[data-section="home"]')
            page.wait_for_url(self.home)
            page.wait_for_timeout(800)
            self.assertEqual(page.locator(".change-toast").count(), 1)

        self._run(check)
