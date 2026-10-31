"""_messages_page() reuses the open Messages page instead of reloading it.

Runs a real Chromium with TikTok's URLs answered by local routes; skipped when
no browser is installed.
"""

import unittest
from unittest import mock

from django.test import SimpleTestCase

from inbox.adapters import browser
from inbox.adapters.base import TikTokError
from inbox.adapters.browser import BrowserConnector

_CHROMIUM = "/opt/pw-browsers/chromium"
WITH_ROW = '<div data-e2e="chat-list-item">Mia</div>'
NO_ROW = "<p>loading</p>"


def _html(body):
    return {"status": 200, "content_type": "text/html", "body": body}


class ReuseMessagesPageTests(SimpleTestCase):
    def setUp(self):
        from playwright.sync_api import sync_playwright

        self.connector = BrowserConnector({"cookies": [], "origins": []})
        pw = sync_playwright().start()
        try:
            try:
                browser = pw.chromium.launch()
            except Exception:  # noqa: BLE001 - no browser on the default path
                browser = pw.chromium.launch(executable_path=_CHROMIUM)
        except Exception as exc:  # noqa: BLE001 - no browser installed
            pw.stop()
            raise unittest.SkipTest(f"no browser available: {exc}") from exc
        # Inject the page so close() tears everything down.
        self.connector._pw, self.connector._browser = pw, browser
        self.page = self.connector._page = browser.new_page()
        self.calls = 0

    def tearDown(self):
        self.connector.close()

    def _route_messages(self, body):
        def handler(route):
            self.calls += 1
            route.fulfill(**_html(body))

        self.page.route("https://www.tiktok.com/messages*", handler)

    def test_second_call_does_not_navigate(self):
        self._route_messages(WITH_ROW)
        first = self.connector._messages_page()
        second = self.connector._messages_page()
        self.assertIs(first, second)
        self.assertEqual(self.calls, 1)

    def test_navigates_again_after_leaving_messages(self):
        self._route_messages(WITH_ROW)
        self.page.route(
            "https://www.tiktok.com/foo",
            lambda route: route.fulfill(**_html("<p>other</p>")),
        )
        self.connector._messages_page()
        self.page.goto("https://www.tiktok.com/foo")
        self.connector._messages_page()
        self.assertEqual(self.calls, 2)

    def test_messages_page_without_chat_rows_is_reloaded(self):
        self._route_messages(NO_ROW)
        with mock.patch.object(browser, "PAGE_WAIT_MS", 300):
            for _ in range(2):
                with self.assertRaises(TikTokError):
                    self.connector._messages_page()
        self.assertEqual(self.calls, 2)
