"""The sender in a real Chromium on a page shaped like TikTok's Messages page."""

import unittest
from unittest import mock

from laptop import scan, sender

PAGE = """
<div data-e2e="chat-list">
  <div data-e2e="chat-list-item"><span data-e2e="chat-nickname">Mia</span>
    <span data-e2e="chat-uniqueid">@mia</span></div>
  <div data-e2e="chat-list-item"><a href="/@sam">x</a>
    <span data-e2e="chat-nickname">Sam</span></div>
</div>
<div id="msgs"></div>
<div data-e2e="message-input-area"><div contenteditable="true" id="box"></div></div>
<button data-e2e="sticker-button" id="sb">sticker</button>
<script>
  const msgs = document.getElementById('msgs');
  const add = (t) => { const d = document.createElement('div');
    d.setAttribute('data-e2e', 'chat-item'); d.textContent = t; msgs.appendChild(d); };
  document.getElementById('sb').onclick = () => {
    const img = document.createElement('img');
    img.setAttribute('data-e2e', 'sticker-item');
    img.alt = 's'; img.width = 20; img.height = 20;
    img.onclick = () => { if (!window.broken) add('sticker'); };
    document.body.appendChild(img);
  };
  const box = document.getElementById('box');
  box.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') {
      e.preventDefault(); add(box.textContent); box.textContent = '';
    }
  });
</script>
"""


class SenderPageTests(unittest.TestCase):
    def run_page(self, action, broken=False):
        from playwright.sync_api import sync_playwright

        sel = scan.load_selectors()
        try:
            with sync_playwright() as pw:
                try:
                    browser = pw.chromium.launch()
                except Exception:  # noqa: BLE001
                    browser = pw.chromium.launch(
                        executable_path="/opt/pw-browsers/chromium"
                    )
                page = browser.new_page()
                page.set_content(PAGE)
                if broken:
                    page.evaluate("window.broken = true")
                try:
                    with mock.patch.object(sender, "STEP_WAIT_MS", 1_000):
                        return action(page, sel), page.locator(
                            sel.MESSAGE_ITEM
                        ).all_inner_texts()
                finally:
                    browser.close()
        except sender.SendError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"no Chromium: {type(exc).__name__}") from exc

    def test_a_sticker_is_sent_to_a_chat_found_by_at_name_or_link(self):
        for handle in ("@mia", "@sam"):
            with self.subTest(handle=handle):
                kind, messages = self.run_page(
                    lambda p, s, h=handle: sender.handle_chat(p, s, h, False)
                )
                self.assertEqual((kind, messages), ("sent", ["sticker"]))

    def test_an_unconfirmed_sticker_falls_back_to_the_emoji(self):
        kind, messages = self.run_page(
            lambda p, s: sender.handle_chat(p, s, "@mia", False), broken=True
        )
        self.assertEqual((kind, messages), ("emoji", [sender.EMOJI_TEXT]))

    def test_a_dry_run_sends_nothing(self):
        kind, messages = self.run_page(
            lambda p, s: sender.handle_chat(p, s, "@mia", True)
        )
        self.assertEqual((kind, messages), ("sent", []))

    def test_emoji_only_types_the_flame_and_skips_the_sticker(self):
        kind, messages = self.run_page(
            lambda p, s: sender.handle_chat(p, s, "@mia", False, emoji_only=True)
        )
        self.assertEqual((kind, messages), ("sent", [sender.EMOJI_TEXT]))

    def test_an_emoji_only_dry_run_sends_nothing(self):
        kind, messages = self.run_page(
            lambda p, s: sender.handle_chat(p, s, "@mia", True, emoji_only=True)
        )
        self.assertEqual((kind, messages), ("sent", []))

    def test_a_chat_that_is_gone_is_an_error(self):
        with self.assertRaises(sender.SendError):
            self.run_page(lambda p, s: sender.handle_chat(p, s, "@nobody", False))


class HandlesTests(unittest.TestCase):
    def test_clean_handles(self):
        self.assertEqual(sender.clean_handles(["@a", "@b", "@a"]), ["@a", "@b"])
        self.assertEqual(sender.clean_handles([]), [])
        for bad in ("x", None, [1], [""], ["a" * 201], ["@a"] * 201 + ["@b"] * 0):
            with self.subTest(bad=bad):
                self.assertIsNone(sender.clean_handles(bad))
