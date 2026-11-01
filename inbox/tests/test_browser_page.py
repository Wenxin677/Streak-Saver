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
                rows = page.locator(sel.CHAT_ROW).evaluate_all(
                    _READ_ROWS,
                    [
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
    connector._pause = lambda page: page.wait_for_timeout(30)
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


class UnknownLabelTests(SimpleTestCase):
    """TikTok's row labels change; a row is still read from its text."""

    def _inbox(self, html):
        return _read(html, lambda page, _b: _connector(page).inbox())

    def test_name_falls_back_to_first_text_that_is_not_preview_or_badge(self):
        html = (
            '<div data-e2e="dm-new-conversation-item">'
            '<span class="x">\U0001f525 12</span><p class="Name">Mia</p>'
            '<p data-e2e="chat-lastmsg">hey</p><span>9:41</span></div>'
        )
        chats = self._inbox(html)
        self.assertEqual([(c.handle, c.preview) for c in chats], [("Mia", "hey")])
        self.assertEqual(chats[0].streak_badge, "\U0001f525 12")

    def test_waits_for_placeholder_rows_to_fill(self):
        html = (
            '<div data-e2e="dm-new-conversation-item" id="r"></div><script>'
            "setTimeout(() => { document.getElementById('r').innerHTML ="
            " '<p>Sam</p>'; }, 300);</script>"
        )
        self.assertEqual([c.handle for c in self._inbox(html)], ["Sam"])

    def test_unreadable_rows_log_their_structure_not_text(self):
        html = '<div data-e2e="dm-new-conversation-item"><i class="Ic"></i></div>'
        with self.assertLogs("inbox.adapters.browser", "WARNING") as logs:
            from unittest import mock

            from inbox.adapters import browser
            from inbox.adapters.base import TikTokError

            with (
                mock.patch.object(browser, "PAGE_WAIT_MS", 300),
                self.assertRaisesMessage(TikTokError, "Found 0 chats (1 rows") as err,
            ):
                self._inbox(html)
        self.assertIn("Found 1 chat rows but read no chat", "\n".join(logs.output))
        self.assertIn(".Ic", "\n".join(logs.output))
        self.assertIn(".Ic", err.exception.user_message)

    def test_page_with_no_rows_shows_its_labels_on_the_card(self):
        from unittest import mock

        from inbox.adapters import browser
        from inbox.adapters.base import TikTokError

        html = '<title>Messages</title><div data-e2e="dm-x">private</div>'
        with (
            mock.patch.object(browser, "PAGE_WAIT_MS", 300),
            self.assertLogs("inbox.adapters.browser", "WARNING"),
            self.assertRaises(TikTokError) as err,
        ):
            self._inbox(html)
        msg = err.exception.user_message
        self.assertIn("0 rows", msg)
        self.assertIn("dm-x", msg)
        self.assertNotIn("private", msg)


class ShadowDomTests(SimpleTestCase):
    """TikTok may render the chat list inside shadow DOM."""

    def test_rows_inside_shadow_dom_are_read(self):
        html = (
            '<div id="h"></div><script>'
            "document.getElementById('h').attachShadow({mode: 'open'}).innerHTML ="
            ' \'<div data-e2e="dm-new-conversation-item"><p>Mia</p>'
            "<span>\U0001f525 5</span></div>';</script>"
        )
        chats = _read(html, lambda page, _b: _connector(page).inbox())
        self.assertEqual(
            [(c.handle, c.streak_badge) for c in chats], [("Mia", "\U0001f525 5")]
        )
