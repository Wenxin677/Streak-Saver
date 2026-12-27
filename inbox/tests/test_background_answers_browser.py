"""The dashboard's answers in a real Chromium: the card goes at once, the save
happens behind it, and a failed save brings the card back.

Skipped when no browser is installed. Requests are held or answered here, so the
tests do not depend on timing. Database work is done outside the browser.
"""

import threading
import time
import unittest
from unittest import mock

from django.conf import settings
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.urls import reverse

from inbox import services
from inbox.tests.helpers import chat, make_account, seed
from inbox.tests.test_change_toasts import _launch

try:
    from playwright.sync_api import expect, sync_playwright
except ImportError:  # pragma: no cover
    sync_playwright = None

ANSWERS = ("**/inbox/streak/*/", "**/inbox/rename/*/*/")


@unittest.skipUnless(sync_playwright, "Playwright is not installed")
class BackgroundAnswerBrowserTests(StaticLiveServerTestCase):
    def setUp(self):
        self.account = make_account("ana")
        seed(self.account, [chat("@old", 3)])
        names = ["renamed"] + [f"chat{n}" for n in range(7)]
        seed(self.account, [chat(f"@{name}") for name in names])
        self.account.conversations.filter(handle="@old").update(streak_days=3)
        old = self.account.conversations.get(handle="@old")
        self.account.conversations.filter(handle="@renamed").update(rename_of=old)
        self.client.force_login(self.account.owner)
        self.session = self.client.cookies[settings.SESSION_COOKIE_NAME].value
        self.playwright = sync_playwright().start()
        try:
            self.browser = _launch(self.playwright)
        except Exception:  # noqa: BLE001
            self.playwright.stop()
            self.skipTest("no browser")
        context = self.browser.new_context()
        context.add_cookies(
            [
                {
                    "name": settings.SESSION_COOKIE_NAME,
                    "value": self.session,
                    "url": self.live_server_url,
                }
            ]
        )
        # No tabs fetched ahead of time: the test server's in-memory database is
        # one connection shared by its threads.
        context.add_init_script(
            "Object.defineProperty(navigator, 'connection',"
            " {get: () => ({saveData: true})})"
        )
        for unused in ("**/favicon.ico", "**/inbox/profile/"):
            context.route(unused, lambda route: route.abort())
        self.page = context.new_page()
        self.errors = []
        self.page.on("pageerror", lambda exc: self.errors.append(str(exc)))
        self.held = []

    def tearDown(self):
        self._close()

    def _close(self):
        if self.playwright:
            self.browser.close()
            self.playwright.stop()
            self.playwright = None

    def _open(self):
        self.page.goto(self.live_server_url + reverse("home"))
        # Let the page's own requests finish: they would collide with the test's on
        # the shared test database.
        self.page.wait_for_load_state("networkidle")
        self.page.evaluate("window.notReloaded = true")

    def _hold(self):
        for pattern in ANSWERS:
            self.page.route(pattern, lambda route: self.held.append(route))

    def _wait_held(self, count):
        for _ in range(100):
            if len(self.held) >= count:
                return
            self.page.wait_for_timeout(50)
        self.fail(f"{len(self.held)} of {count} requests were sent")

    def _rows(self):
        return self.page.locator("[data-answer-list] [data-answer]:visible")

    def test_cards_go_at_once_and_are_saved_without_a_reload(self):
        self._open()
        self._hold()
        expect(self._rows()).to_have_count(5)
        self.page.get_by_role("button", name="Yes, same person").click()
        expect(self.page.locator(".rename")).to_be_hidden()
        for _ in range(2):
            self._rows().first.get_by_role("button", name="Has a streak").click()
        self._rows().first.get_by_role("button", name="Not a streak").click()
        expect(self._rows()).to_have_count(2)
        self._wait_held(4)
        self.assertEqual(self.page.locator(".toast").count(), 0)
        # One at a time: the test server's in-memory database is one connection
        # shared by its threads, so parallel writes fail here (not on a real one).
        for route in self.held:
            with self.page.expect_response(route.request.url):
                route.continue_()
        expect(self.page.get_by_text("kept the streak and history")).to_be_visible()
        # The two chats behind "2 more new" come in, and today's count moves on.
        expect(self._rows()).to_have_count(4)
        expect(self.page.locator("[data-answer-list] .more")).to_have_count(0)
        expect(self.page.locator(".today-main")).to_contain_text("of 3 sent")
        expect(self.page.locator(".pet-copy")).to_contain_text("of 3")
        expect(self.page.locator(".pet-ask")).to_contain_text("3 chats")
        self.assertTrue(self.page.evaluate("window.notReloaded"))
        self.assertEqual(self.errors, [])
        self._close()
        chats = self.account.conversations
        self.assertEqual(chats.filter(streak_days__gt=0).count(), 3)
        self.assertEqual(chats.filter(is_new=True).count(), 4)

    def test_a_failed_save_brings_the_card_back_with_an_error(self):
        failures = {
            "server error": lambda r: r.fulfill(status=500),
            "stale": lambda r: r.fulfill(status=409),
            "signed out": lambda r: r.fulfill(
                status=302, headers={"Location": "/login/"}
            ),
            "offline": lambda r: r.abort(),
        }
        for name, answer in failures.items():
            with self.subTest(name):
                self._open()
                self._hold()
                self.held.clear()
                button = self.page.get_by_role("button", name="No", exact=True)
                button.click()
                expect(self.page.locator(".rename")).to_be_hidden()
                self._wait_held(1)
                answer(self.held[0])
                expect(self.page.locator(".rename")).to_be_visible()
                expect(self.page.get_by_role("alert")).to_contain_text("Renamed")
                expect(button).to_be_focused()
                for pattern in ANSWERS:
                    self.page.unroute(pattern)
        self.assertEqual(self.errors, [])

    def test_an_answered_card_stays_gone_after_moving_between_tabs(self):
        self._open()
        self._hold()
        self.page.get_by_role("button", name="No", exact=True).click()
        self._wait_held(1)
        self.page.locator('.tabs a[data-section="inbox"]').first.click()
        expect(self.page.locator(".dash")).to_have_count(0)
        self.page.locator('.tabs a[data-section="home"]').first.click()
        expect(self.page.locator(".dash")).to_have_count(1)
        expect(self.page.locator(".rename")).to_be_hidden()
        with self.page.expect_response(self.held[0].request.url) as answer:
            self.held[0].continue_()
        self.assertEqual(answer.value.status, 204)
        expect(self.page.locator(".rename")).to_be_hidden()
        self.assertEqual(self.errors, [])

    def test_the_save_finishes_after_leaving_the_page(self):
        real = services.mark_streak

        done = threading.Event()

        def slow(*args):
            time.sleep(1.5)
            chat = real(*args)
            done.set()
            return chat

        with mock.patch.object(services, "mark_streak", slow):
            self._open()
            with self.page.expect_request("**/inbox/streak/*/"):
                self._rows().first.get_by_role("button", name="Has a streak").click()
            self.page.goto("about:blank")
            # No database calls in here: Django refuses them inside Playwright.
            deadline = time.monotonic() + 10
            while not done.is_set() and time.monotonic() < deadline:
                self.page.wait_for_timeout(100)
        self._close()
        self.assertEqual(
            self.account.conversations.filter(streak_days__gt=0).count(), 2
        )
