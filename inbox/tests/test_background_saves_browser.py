"""The Streaks page's buttons and the other forms in a real Chromium: something
changes at once, the save happens behind it, and a failed save is undone.

Skipped when no browser is installed. Requests are held here, so the tests do not
depend on timing.
"""

import json
import unittest

from django.conf import settings
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.urls import reverse
from django.utils import timezone

from inbox.tests.helpers import chat, make_account, seed
from inbox.tests.test_change_toasts import _launch

try:
    from playwright.sync_api import expect, sync_playwright
except ImportError:  # pragma: no cover
    sync_playwright = None


@unittest.skipUnless(sync_playwright, "Playwright is not installed")
class BackgroundSaveBrowserTests(StaticLiveServerTestCase):
    def setUp(self):
        self.account = make_account("ana")
        seed(self.account, [chat("@old", 3), chat("@mia", 5), chat("@sam", 2)])
        names = ("renamed", "mia", "sam", "plain", "other")
        seed(self.account, [chat(f"@{name}") for name in names])
        chats = self.account.conversations
        chats.filter(handle__in=["@old", "@mia", "@sam"]).update(streak_days=3)
        chats.filter(handle="@renamed").update(rename_of=chats.get(handle="@old"))
        chats.update(is_new=False)
        chats.filter(handle="@sam").update(not_found_at=timezone.now())
        self.client.force_login(self.account.owner)
        session = self.client.cookies[settings.SESSION_COOKIE_NAME].value
        self.playwright = sync_playwright().start()
        try:
            self.browser = _launch(self.playwright)
        except Exception:  # noqa: BLE001
            self.playwright.stop()
            self.skipTest("no browser")
        context = self.browser.new_context(service_workers="block")
        context.add_cookies(
            [
                {
                    "name": settings.SESSION_COOKIE_NAME,
                    "value": session,
                    "url": self.live_server_url,
                }
            ]
        )
        # No pages fetched ahead of time: the test server's in-memory database is
        # one connection shared by its threads.
        context.add_init_script(
            "Object.defineProperty(navigator, 'connection',"
            " {get: () => ({saveData: true})});"
            "sessionStorage.setItem('nav-opened', '1')"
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

    def _open(self, path):
        self.page.goto(self.live_server_url + path)
        self.page.wait_for_load_state("networkidle")
        self.page.evaluate("window.notReloaded = true")

    def _streaks(self, query=""):
        self._open(reverse("inbox:inbox") + query)

    def _hold(self, pattern):
        self.held.clear()
        self.page.route(pattern, lambda route: self.held.append(route))

    def _wait_held(self):
        for _ in range(100):
            if self.held:
                return self.held[0]
            self.page.wait_for_timeout(50)
        self.fail("no request was sent")

    def _release(self, pattern):
        route = self._wait_held()
        with self.page.expect_response(route.request.url):
            route.continue_()
        self.page.unroute(pattern)
        self.page.wait_for_load_state("networkidle")

    def _cards(self):
        return self.page.locator("#chat-list .chat-card:visible")

    def _send_list(self):
        return json.loads(self.page.locator("#send-all-handles").text_content())

    def _filter(self, name):
        return self.page.locator("[data-filter] a", has_text=name)

    def test_not_a_streak_takes_the_card_and_the_send_at_once(self):
        self._streaks()
        pattern = "**/inbox/streak/*/"
        self._hold(pattern)
        expect(self._cards()).to_have_count(3)
        self.page.get_by_label("Send only to Mia").check()
        self.page.get_by_role("button", name="Not a streak: Mia").click()
        expect(self._cards()).to_have_count(2)
        self.assertNotIn("@mia", self._send_list())
        expect(self.page.locator("[data-send-all]").first).to_have_text("Send now")
        self._release(pattern)
        expect(self._filter("No streak")).to_contain_text("3")
        expect(self.page.locator("#chat-list .chat-card")).to_have_count(2)
        self.assertNotIn("@mia", self._send_list())
        self.assertTrue(self.page.evaluate("window.notReloaded"))
        self.assertEqual(self.errors, [])

    def test_a_chat_marked_again_elsewhere_comes_back(self):
        self._streaks()
        pattern = "**/inbox/streak/*/"
        self._hold(pattern)
        self.page.get_by_role("button", name="Not a streak: Mia").click()
        self._release(pattern)
        self._filter("All chats").click()
        self.page.wait_for_load_state("networkidle")
        box = self.page.get_by_label("Mia has a streak")
        expect(box).not_to_be_checked()
        self.page.locator('[data-pick-tile][data-name="mia"] .pick-name').click()
        expect(box).to_be_checked()
        with self.page.expect_response("**/inbox/edit/"):
            self.page.get_by_role("button", name="Save").click()
        self.page.wait_for_load_state("networkidle")
        self._filter("Streaks").click()
        expect(self._cards()).to_have_count(3)
        self.assertIn("@mia", self._send_list())
        self.assertEqual(self.errors, [])

    def test_a_failed_streak_save_brings_the_card_and_the_send_back(self):
        self._streaks()
        pattern = "**/inbox/streak/*/"
        self._hold(pattern)
        before = sorted(self._send_list())
        self.page.get_by_role("button", name="Not a streak: Mia").click()
        expect(self._cards()).to_have_count(2)
        self._wait_held().fulfill(status=500)
        expect(self._cards()).to_have_count(3)
        expect(self.page.get_by_role("alert")).to_contain_text("Mia")
        self.assertEqual(sorted(self._send_list()), before)

    def test_a_merge_takes_the_notice_at_once_and_redraws_the_list(self):
        self._streaks()
        pattern = "**/inbox/rename/*/merge/"
        self._hold(pattern)
        self.page.get_by_role("button", name="Yes, keep the streak").click()
        expect(self.page.locator(".attention")).to_be_hidden()
        self._release(pattern)
        expect(self.page.get_by_text("kept the streak and history")).to_be_visible()
        expect(self.page.locator("#chat-list")).to_contain_text("Renamed")
        expect(self.page.locator(".attention")).to_have_count(0)
        self.assertEqual(self.errors, [])

    def test_a_filter_lights_up_and_shows_progress_before_the_answer(self):
        self._streaks()
        pattern = "**/inbox/?tab=other"
        self._hold(pattern)
        self._filter("No streak").click()
        expect(self._filter("No streak")).to_have_attribute("aria-current", "page")
        expect(self.page.locator("#main")).to_have_attribute("aria-busy", "true")
        self._release(pattern)
        expect(self.page.locator("#chat-list")).to_contain_text("Plain")
        self._filter("All chats").click()
        search = self.page.locator("[data-pick-search]")
        search.fill("plain")  # the picker's script runs on a swapped-in page too
        expect(self.page.locator("[data-pick-tile]:visible")).to_have_count(1)
        self.page.go_back()
        expect(self.page.locator("#chat-list")).to_contain_text("Plain")
        self.assertTrue(self.page.evaluate("window.notReloaded"))
        self.assertEqual(self.errors, [])

    def test_save_says_saving_then_saved(self):
        self._streaks("?tab=all")
        pattern = "**/inbox/edit/"
        self._hold(pattern)
        self.page.get_by_label("Plain has a streak").check(force=True)
        self.page.get_by_role("button", name="Save").click()
        expect(self.page.get_by_role("button", name="Saving…")).to_be_visible()
        self.assertEqual(self.page.locator(".toast").count(), 0)
        self._release(pattern)
        expect(self.page.get_by_text("Streaks saved.")).to_be_visible()
        expect(self._filter("Streaks")).to_contain_text("4")
        expect(self.page.get_by_role("button", name="Save")).to_be_visible()
        self.assertTrue(self.page.evaluate("window.notReloaded"))
        self.assertEqual(self.errors, [])

    def test_a_refused_save_keeps_the_ticks_and_says_why(self):
        self._streaks("?tab=all")
        pattern = "**/inbox/edit/"
        for status, body, message in (
            (400, '{"error": "Too many days."}', "Too many days."),
            (500, "", "Could not save your streaks."),
        ):
            with self.subTest(status):
                self._hold(pattern)
                box = self.page.get_by_label("Plain has a streak")
                box.check(force=True)
                self.page.get_by_role("button", name="Save").click()
                self._wait_held().fulfill(status=status, body=body)
                expect(self.page.get_by_text(message)).to_be_visible()
                expect(self.page.get_by_role("button", name="Save")).to_be_enabled()
                expect(box).to_be_checked()
                self.page.unroute(pattern)

    def test_dismissing_not_found_is_instant_and_undone_on_failure(self):
        self._open(reverse("home"))
        pattern = "**/inbox/notfound/*/dismiss/"
        self._hold(pattern)
        button = self.page.get_by_role("button", name="Dismiss: Sam not found")
        button.click()
        expect(button).to_be_hidden()
        self._wait_held().fulfill(status=500)
        expect(button).to_be_visible()
        expect(self.page.get_by_role("alert")).to_contain_text("Sam")
        self.page.unroute(pattern)
        self._hold(pattern)
        button.click()
        self._release(pattern)
        expect(self.page.get_by_text("Chat not found")).to_be_hidden()
        self.assertEqual(self.errors, [])

    def test_a_settings_form_says_it_is_working(self):
        self._open(reverse("inbox:connection") + "#sending")
        # Stop the post after the page's own scripts saw it, to look at the button.
        self.page.evaluate(
            "window.addEventListener('submit', event => event.preventDefault())"
        )
        form = self.page.locator('form[action$="/send-settings/"]')
        form.get_by_role("button").evaluate("button => button.click()")
        expect(form.get_by_role("button")).to_have_text("Saving…")
