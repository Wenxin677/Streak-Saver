"""Runs BrowserConnector.send() in a real Chromium on a small fake chat page.

Skipped when no browser is installed. Proves the "did a message appear?" check;
it does not prove TikTok's real page matches selectors.py.
"""

import unittest
from functools import partialmethod
from unittest import mock

from django.test import SimpleTestCase

from inbox.adapters import browser as browser_module
from inbox.adapters.base import EMOJI, STICKER, TikTokError
from inbox.adapters.browser import BrowserConnector

CHROMIUM_PATH = "/opt/pw-browsers/chromium"

# Sticker button appends a message when `data-works` is "1"; Enter clears the
# box and appends a message when `data-works` is "1".
PAGE = """
<div data-e2e="chat-list-item"><span data-e2e="chat-uniqueid">@mia</span></div>
<div id="log">%(old)s</div>
<div data-e2e="message-input-area">
  <div id="box" contenteditable="true" data-works="%(works)s"></div>
</div>
<button data-e2e="sticker-button">s</button>
<img data-e2e="sticker-item" alt="x" width="10" height="10">
<script>
const works = "%(works)s" === "1";
const log = document.getElementById("log");
const add = () => {
  const m = document.createElement("div");
  m.setAttribute("data-e2e", "%(attr)s");
  log.appendChild(m);
};
document.querySelector('[data-e2e="sticker-item"]').onclick = () => works && add();
const box = document.getElementById("box");
box.addEventListener("keydown", (e) => {
  if (e.key !== "Enter") return;
  e.preventDefault();
  box.textContent = "";
  if (works) add();
});
</script>
"""


class SendCheckTests(SimpleTestCase):
    def setUp(self):
        self.connector = BrowserConnector({"cookies": [], "origins": []})
        self.addCleanup(self.connector.close)
        patches = [
            mock.patch.object(browser_module, "STEP_WAIT_MS", 600),
            mock.patch.object(
                BrowserConnector,
                "_settled_count",
                partialmethod(
                    BrowserConnector._settled_count,
                    poll_ms=50,
                    quiet_ms=100,
                    max_ms=300,
                ),
            ),
            mock.patch.object(BrowserConnector, "_open_chat", lambda *a: None),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def _launch_page(self):
        from playwright.sync_api import sync_playwright

        c = self.connector
        c._pw = sync_playwright().start()
        try:
            c._browser = c._pw.chromium.launch()
        except Exception:  # noqa: BLE001 - fall back to the installed path
            c._browser = c._pw.chromium.launch(executable_path=CHROMIUM_PATH)
        c._page = c._browser.new_page()
        return c._page

    def _page(self, works, selector_matches=True):
        try:
            page = self._launch_page()
        except Exception as exc:  # noqa: BLE001 - no browser installed
            self.connector.close()
            raise unittest.SkipTest(f"no Chromium: {type(exc).__name__}") from exc
        old = '<div data-e2e="chat-item">old</div>' if selector_matches else ""
        attr = "chat-item" if selector_matches else "unknown-markup"
        page.set_content(
            PAGE % {"works": "1" if works else "0", "old": old, "attr": attr}
        )
        self.connector._messages_page = lambda: page

    def test_sticker_that_adds_a_message_is_sent(self):
        self._page(works=True)
        self.connector.send("@mia", STICKER, "")

    def test_sticker_that_adds_nothing_raises(self):
        self._page(works=False)
        with self.assertRaisesMessage(TikTokError, "TikTok didn't send the sticker."):
            self.connector.send("@mia", STICKER, "")

    def test_emoji_that_adds_a_message_is_sent(self):
        self._page(works=True)
        self.connector.send("@mia", EMOJI, "\U0001f525")

    def test_emoji_that_adds_nothing_raises(self):
        self._page(works=False)
        with self.assertRaisesMessage(TikTokError, "TikTok didn't send the message."):
            self.connector.send("@mia", EMOJI, "\U0001f525")

    def test_sticker_is_not_confirmed_when_selector_matches_nothing(self):
        self._page(works=True, selector_matches=False)
        with self.assertRaisesMessage(
            TikTokError, "Couldn't confirm the sticker was sent."
        ):
            self.connector.send("@mia", STICKER, "")

    def test_emoji_with_emptied_box_succeeds_when_selector_matches_nothing(self):
        self._page(works=True, selector_matches=False)
        with self.assertLogs("inbox.adapters.browser", "WARNING") as logs:
            self.connector.send("@mia", EMOJI, "\U0001f525")
        self.assertIn("send not verified", logs.output[0])
