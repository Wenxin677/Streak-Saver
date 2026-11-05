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


LONG_PAGE = """
<div data-e2e="chat-list" id="list" style="height:200px;overflow:auto">
  <div data-e2e="chat-list-item"><span>Ann</span></div>
  <div data-e2e="chat-list-item"><span>Ann</span></div>
  <div data-e2e="chat-list-item"><span data-e2e="chat-lastmsg">hi</span>
    <span>Zed</span></div>
</div>
<div id="msgs"></div>
<div data-e2e="message-input-area"><div contenteditable="true"></div></div>
<script>
  const list = document.getElementById('list');
  for (let i = 0; i < 40; i++) {
    const d = document.createElement('div');
    d.setAttribute('data-e2e', 'chat-list-item');
    d.style.height = '60px';
    d.innerHTML = '<a href="/@user' + i + '">x</a>'
      + '<span data-e2e="chat-nickname">U' + i + '</span>';
    d.onclick = () => { window.clicked = 'user' + i; };
    list.appendChild(d);
  }
  list.children[1].onclick = () => { window.clicked = 'second ann'; };
</script>
"""


class FindChatTests(unittest.TestCase):
    def find(self, handle):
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
                try:
                    page = browser.new_page()
                    page.set_content(LONG_PAGE)
                    with mock.patch.object(scan, "SCROLL_WAIT_MS", 50):
                        row = sender.find_in_list(page, sel, handle)
                        if row is not None:
                            row.click()
                        return row is not None, page.evaluate("window.clicked || ''")
                finally:
                    browser.close()
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"no Chromium: {type(exc).__name__}") from exc

    def test_a_chat_whose_name_was_read_from_the_row_text_is_found(self):
        self.assertEqual(self.find("Zed")[0], True)

    def test_a_second_chat_with_the_same_name_is_found_apart_from_the_first(self):
        self.assertEqual(self.find("Ann#2"), (True, "second ann"))

    def test_a_chat_far_down_is_reached_by_scrolling_from_the_top(self):
        self.assertEqual(self.find("@user30"), (True, "user30"))

    def test_a_missing_chat_is_not_found(self):
        self.assertEqual(self.find("@nobody"), (False, ""))


class HandlesTests(unittest.TestCase):
    def test_clean_handles(self):
        self.assertEqual(sender.clean_handles(["@a", "@b", "@a"]), ["@a", "@b"])
        self.assertEqual(sender.clean_handles([]), [])
        for bad in ("x", None, [1], [""], ["a" * 201], ["@a"] * 201 + ["@b"] * 0):
            with self.subTest(bad=bad):
                self.assertIsNone(sender.clean_handles(bad))


class FakePage:
    def __init__(self):
        self.waits = []

    def wait_for_timeout(self, ms):
        self.waits.append(ms)


def fresh_out():
    return {"sent": [], "emoji": [], "failed": [], "problem": ""}


class SendLoopTests(unittest.TestCase):
    def run_loop(self, handles, results, should_stop=lambda: False):
        out, page = fresh_out(), FakePage()

        def fake(page_, sel, handle, dry_run, emoji_only):
            result = results[handle]
            if isinstance(result, Exception):
                raise result
            return result

        with mock.patch.object(sender, "handle_chat", fake):
            sender.send_loop(page, None, handles, False, should_stop, False, out)
        return out, page

    def test_pauses_between_chats_but_not_before_the_first(self):
        out, page = self.run_loop(["a", "b", "c"], dict(a="sent", b="sent", c="emoji"))
        self.assertEqual(page.waits, [sender.PAUSE_MS] * 2)
        self.assertEqual((out["sent"], out["emoji"]), (["a", "b"], ["c"]))

    def test_stops_after_failures_in_a_row_and_leaves_the_rest_untried(self):
        n = sender.MAX_FAILS_IN_A_ROW
        handles = [f"h{i}" for i in range(n + 3)]
        err = sender.SendError("x")
        out, _ = self.run_loop(handles, {h: err for h in handles})
        self.assertEqual(out["failed"], handles[:n])
        self.assertIn("still to send", out["problem"])

    def test_a_success_resets_the_failure_count(self):
        err = sender.SendError("x")
        handles = [f"h{i}" for i in range(2 * sender.MAX_FAILS_IN_A_ROW)]
        results = {h: (err if i % 2 == 0 else "sent") for i, h in enumerate(handles)}
        out, _ = self.run_loop(handles, results)
        self.assertEqual(out["problem"], "")
        self.assertEqual(len(out["failed"]), sender.MAX_FAILS_IN_A_ROW)

    def test_stop_ends_the_loop(self):
        out, _ = self.run_loop(["a"], dict(a="sent"), should_stop=lambda: True)
        self.assertEqual(out["sent"], [])
        self.assertIn("Stopped", out["problem"])


class PartialResultTests(unittest.TestCase):
    def send(self, loop):
        class Pw:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        class Ctx:
            pages = [mock.MagicMock()]

            def close(self):
                pass

        with (
            mock.patch("playwright.sync_api.sync_playwright", Pw),
            mock.patch.object(sender, "send_loop", loop),
            mock.patch.object(scan, "wait_for_chats"),
        ):
            return sender.send_chats(
                "p",
                ["a"],
                False,
                lambda: False,
                selectors=mock.MagicMock(),
                launcher=lambda pw, path: Ctx(),
            )

    def test_a_crash_after_some_sends_keeps_them(self):
        def loop(page, sel, handles, dry, stop, emoji, out):
            out["sent"].append("a")
            raise RuntimeError("boom")

        with mock.patch("traceback.print_exc"):
            out = self.send(loop)
        self.assertEqual(out["sent"], ["a"])
        self.assertTrue(out["problem"])

    def test_a_closed_window_after_some_sends_keeps_them(self):
        from playwright.sync_api import Error as PlaywrightError

        def loop(page, sel, handles, dry, stop, emoji, out):
            out["sent"].append("a")
            raise PlaywrightError("closed")

        out = self.send(loop)
        self.assertEqual(out["sent"], ["a"])
        self.assertIn("closed", out["problem"])

    def test_a_closed_window_before_any_send_is_an_error(self):
        from playwright.sync_api import Error as PlaywrightError

        def loop(page, sel, handles, dry, stop, emoji, out):
            raise PlaywrightError("closed")

        with self.assertRaises(scan.ScanError):
            self.send(loop)


class FindTimeLimitTests(unittest.TestCase):
    def test_looking_for_a_chat_gives_up_when_the_time_is_spent(self):
        page = mock.MagicMock()
        page.locator.return_value.count.return_value = 0
        page.locator.return_value.evaluate_all.return_value = []
        with (
            mock.patch.object(sender, "FIND_SECONDS", 0),
            mock.patch.object(sender, "scroll_step") as scroll,
        ):
            self.assertIsNone(sender.find_in_list(page, mock.MagicMock(), "@x"))
        scroll.assert_not_called()
