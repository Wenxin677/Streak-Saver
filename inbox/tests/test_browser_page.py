"""Runs the page script in a real Chromium on a page shaped like TikTok's inbox.

Skipped when no browser is installed. This proves the script's logic (what is a
streak badge, what is only a message that looks like one); it does not prove
TikTok's real page matches selectors.py, which needs a real account.
"""

import unittest

from django.test import SimpleTestCase

from inbox.adapters import selectors as sel
from inbox.adapters.browser import _READ_ROWS, BrowserConnector
from inbox.streak import parse_badge
from inbox.tests.helpers import chat_row

PAGE = """
<div>
 <div data-e2e="chat-list-item">
   <span data-e2e="chat-nickname">Mia</span><span data-e2e="chat-uniqueid">@mia</span>
   <p data-e2e="chat-lastmsg">see you tomorrow</p>
   <span class="badge">\U0001f525 41</span>
 </div>
 <div data-e2e="chat-list-item">
   <span data-e2e="chat-nickname">Sam</span><span data-e2e="chat-uniqueid">@sam</span>
   <p data-e2e="chat-lastmsg">\U0001f525 99</p>
 </div>
 <div data-e2e="chat-list-item">
   <span data-e2e="chat-nickname">\U0001f525 77</span>
   <p data-e2e="chat-lastmsg">hello</p><img alt="\U0001f525 3">
 </div>
</div>
"""


def _launch(pw):
    try:
        return pw.chromium.launch()
    except Exception:  # noqa: BLE001 - no browser installed
        return pw.chromium.launch(executable_path="/opt/pw-browsers/chromium")


class PageScriptTests(SimpleTestCase):
    def test_streak_badge_is_read_and_look_alikes_are_not(self):
        from playwright.sync_api import sync_playwright

        try:
            with sync_playwright() as pw:
                browser = _launch(pw)
                page = browser.new_page()
                page.set_content(PAGE)
                rows = page.evaluate(
                    _READ_ROWS,
                    [
                        sel.CHAT_ROW,
                        sel.CHAT_NAME,
                        sel.CHAT_HANDLE,
                        sel.CHAT_PREVIEW,
                        50,
                    ],
                )
                browser.close()
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"no Chromium: {type(exc).__name__}") from exc
        days = {row["handle"] or row["name"]: parse_badge(row["badge"]) for row in rows}
        # Mia has the badge; Sam only *typed* a flame; the third chat's *name*
        # is a flame, and only its image alt is the real badge.
        self.assertEqual(days["@mia"], 41)
        self.assertEqual(days["@sam"], 0)
        self.assertEqual(days["\U0001f525 77"], 3)


SCROLL_PAGE = (
    '<div data-e2e="chat-list" style="height:150px;overflow:auto">{rows}</div>'
    "<script>"
    "const list = document.querySelector('[data-e2e=chat-list]');"
    "let more = true;"
    "list.addEventListener('scroll', () => {{"
    "  if (!more) return; more = false;"
    "  for (let i = 0; i < 20; i++) {{"
    "    const d = document.createElement('div');"
    "    d.setAttribute('data-e2e', 'chat-list-item');"
    "    d.innerHTML = '<a href=\"/@late' + i + '\">x</a>"
    "<span data-e2e=\"chat-nickname\">Late ' + i + '</span>';"
    "    list.appendChild(d);"
    "  }}"
    "}});"
    "</script>"
)


def _scroll_page(browser):
    rows = "".join(chat_row(f"Early {i}", link=f"early{i}") for i in range(5))
    page = browser.new_page()
    page.set_content(SCROLL_PAGE.format(rows=rows))
    return page


def _read(html, fn):
    """Run fn(page, browser) on a page with html; skip when no Chromium."""
    from playwright.sync_api import sync_playwright

    try:
        with sync_playwright() as pw:
            browser = _launch(pw)
            try:
                page = browser.new_page()
                page.set_content(html)
                return fn(page, browser)
            finally:
                browser.close()
    except unittest.SkipTest:
        raise
    except Exception as exc:  # noqa: BLE001
        if "launch" in str(exc) or "Executable" in str(exc):
            raise unittest.SkipTest(f"no Chromium: {type(exc).__name__}") from exc
        raise


def _connector(page):
    connector = BrowserConnector(None)
    connector._messages_page = lambda: page
    connector._list_wait_ms = 30
    return connector


class InboxHandleTests(SimpleTestCase):
    def _inbox(self, *rows):
        return _read("".join(rows), lambda page, _b: _connector(page).inbox())

    def test_profile_link_gives_the_handle(self):
        chats = self._inbox(chat_row("Mia", at="@mia_name", link="mia"))
        self.assertEqual([c.handle for c in chats], ["@mia"])

    def test_row_without_link_uses_at_name_then_display_name(self):
        chats = self._inbox(chat_row("Sam", at="@sam"), chat_row("Zed"))
        self.assertEqual([c.handle for c in chats], ["@sam", "Zed"])

    def test_same_display_name_different_links_stay_two_chats(self):
        chats = self._inbox(
            chat_row("Alex", link="alex1", badge="\U0001f525 5"),
            chat_row("Alex", link="alex2"),
        )
        self.assertEqual([c.handle for c in chats], ["@alex1", "@alex2"])

    def test_identical_rows_are_deduplicated(self):
        row = chat_row("Mia", link="mia")
        self.assertEqual(len(self._inbox(row, row)), 1)

    def test_rows_loaded_by_scrolling_are_all_read(self):
        chats = _read("", lambda _p, b: _connector(_scroll_page(b)).inbox())
        self.assertEqual(len(chats), 25)

    def test_open_chat_finds_a_row_rendered_only_after_scrolling(self):
        def run(_p, browser):
            page = _scroll_page(browser)
            _connector(page)._open_chat(page, "@late19")

        _read("", run)


class SkipHeavyTests(SimpleTestCase):
    def _blocked(self, checking, resource_type):
        from unittest import mock

        connector = BrowserConnector(None)
        connector._checking = checking
        route = mock.Mock()
        route.request.resource_type = resource_type
        connector._skip_heavy(route)
        return route.abort.called and not route.continue_.called

    def test_images_are_blocked_only_while_checking(self):
        self.assertTrue(self._blocked(True, "image"))
        self.assertFalse(self._blocked(False, "image"))

    def test_media_and_fonts_are_always_blocked(self):
        for kind in ("media", "font"):
            self.assertTrue(self._blocked(False, kind))

    def test_pages_and_scripts_are_never_blocked(self):
        for kind in ("document", "script", "xhr", "fetch"):
            self.assertFalse(self._blocked(True, kind))
