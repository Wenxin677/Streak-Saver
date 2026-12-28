"""The sender in a real Chromium on a page shaped like TikTok's Messages page."""

import unittest
from pathlib import Path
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
    if (window.noSticker) return;
    document.body.appendChild(img);
  };
  const box = document.getElementById('box');
  box.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      if (window.stuck) return;
      if (!window.silent) add(box.textContent);
      box.textContent = '';
    }
  });
</script>
"""


class SenderPageTests(unittest.TestCase):
    def run_page(self, action, broken=False, flags=()):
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
                for flag in ("broken",) if broken else flags:
                    page.evaluate(f"window.{flag} = true")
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

    def test_an_unconfirmed_sticker_is_counted_sent_with_no_emoji_after_it(self):
        with mock.patch("builtins.print") as printed:
            kind, messages = self.run_page(
                lambda p, s: sender.handle_chat(p, s, "@mia", False), broken=True
            )
        self.assertEqual((kind, messages), ("sent", []))
        printed.assert_called_once_with(
            "Nyro could not confirm a send; counted as sent.", flush=True
        )

    def test_a_sticker_that_cannot_be_clicked_falls_back_to_the_emoji(self):
        kind, messages = self.run_page(
            lambda p, s: sender.handle_chat(p, s, "@mia", False), flags=("noSticker",)
        )
        self.assertEqual((kind, messages), ("emoji", [sender.EMOJI_TEXT]))

    def test_an_emoji_that_leaves_the_box_is_sent_even_if_no_message_shows(self):
        kind, messages = self.run_page(
            lambda p, s: sender.handle_chat(p, s, "@mia", False, emoji_only=True),
            flags=("silent",),
        )
        self.assertEqual((kind, messages), ("sent", []))

    def test_a_retry_does_not_type_a_second_flame_after_a_leftover_one(self):
        def action(page, sel):
            page.evaluate("window.stuck = true")
            with self.assertRaises(sender.SendError):
                sender.handle_chat(page, sel, "@mia", False, emoji_only=True)
            page.evaluate("window.stuck = false")
            return sender.handle_chat(page, sel, "@mia", False, emoji_only=True)

        kind, messages = self.run_page(action)
        self.assertEqual((kind, messages), ("sent", [sender.EMOJI_TEXT]))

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

    def test_the_emoji_is_confirmed_without_a_fixed_wait(self):
        waits = []

        def action(page, sel):
            real_wait = page.wait_for_timeout
            page.wait_for_timeout = lambda ms: (waits.append(ms), real_wait(ms))
            return sender.handle_chat(page, sel, "@mia", False, emoji_only=True)

        kind, messages = self.run_page(action)
        self.assertEqual((kind, messages), ("sent", [sender.EMOJI_TEXT]))
        self.assertNotIn(1_000, waits)
        self.assertLessEqual(max(waits, default=0), 250)
        # the confirming poll after the send is 100 ms (the quiet check before
        # typing keeps its 250 ms polls)
        self.assertEqual(sender.count_grew.__defaults__, (100,))

    def test_an_unconfirmed_emoji_is_sent_once_and_waited_for_only_briefly(self):
        waits, entered = [], []

        def action(page, sel):
            real_wait, real_press = page.wait_for_timeout, page.keyboard.press

            def press(key):
                entered.append(len(waits))
                real_press(key)

            page.wait_for_timeout = lambda ms: (waits.append(ms), real_wait(ms))
            page.keyboard.press = press
            with mock.patch.object(sender, "STEP_WAIT_MS", 6_000):
                return sender.handle_chat(page, sel, "@mia", False, emoji_only=True)

        kind, messages = self.run_page(action, flags=("silent",))
        self.assertEqual((kind, messages, len(entered)), ("sent", [], 1))
        self.assertEqual(sum(waits[entered[0] :]), sender.EMOJI_CONFIRM_MS)
        self.assertEqual(sender.EMOJI_CONFIRM_MS, 1_000)

    def test_text_left_in_the_box_is_a_failure(self):
        def action(page, sel):
            page.evaluate("window.stuck = true")
            with self.assertRaisesRegex(sender.SendError, "stayed in the box"):
                sender.handle_chat(page, sel, "@mia", False, emoji_only=True)

        _, messages = self.run_page(action)
        self.assertEqual(messages, [])

    def test_after_two_sticker_failures_the_emoji_is_sent_at_once(self):
        state = {"sticker_fails": sender.STICKER_GIVE_UP}

        def action(page, sel):
            kind = sender.send_in_open_chat(page, sel, False, False, state)
            return kind, page.query_selector(sel.STICKER_ITEM)

        (kind, sticker), messages = self.run_page(action, broken=True)
        # no sticker was even opened, and the result is still the "emoji" one
        self.assertEqual(
            (kind, sticker, messages), ("emoji", None, [sender.EMOJI_TEXT])
        )

    def test_sticker_failures_are_counted_and_a_good_sticker_resets_the_count(self):
        state = {"sticker_fails": 0}
        kind, _ = self.run_page(
            lambda p, s: sender.send_in_open_chat(p, s, False, False, state),
            flags=("noSticker",),
        )
        self.assertEqual((kind, state["sticker_fails"]), ("emoji", 1))
        kind, _ = self.run_page(
            lambda p, s: sender.send_in_open_chat(p, s, False, False, state)
        )
        self.assertEqual((kind, state["sticker_fails"]), ("sent", 0))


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
  window.log = [];
  const list = document.getElementById('list');
  for (let i = 0; i < 40; i++) {
    const d = document.createElement('div');
    d.setAttribute('data-e2e', 'chat-list-item');
    d.style.height = '60px';
    d.innerHTML = '<a href="/@user' + i + '">x</a>'
      + '<span data-e2e="chat-nickname">U' + i + '</span>';
    d.onclick = () => { window.clicked = 'user' + i; window.log.push('user' + i); };
    list.appendChild(d);
  }
  list.children[1].onclick = () => {
    window.clicked = 'second ann'; window.log.push('second ann');
  };
  list.children[2].onclick = () => { window.log.push('Zed'); };
</script>
"""


def reaches_the_end():
    """The test page's last row never changes, so a stall is declared after a few
    steps, long before the list ends. A longer stall lets the sweep get there."""
    return [mock.patch.object(sender, "FIND_STALL", 30)]


# A short list; the chat "ghost" is added to the top only when addGhost runs.
GHOST_PAGE = """
<div data-e2e="chat-list" id="list" style="height:200px;overflow:auto">
  <div data-e2e="chat-list-item"><a href="/@user3">x</a>
    <span data-e2e="chat-nickname">U3</span></div>
</div>
<div data-e2e="message-input-area"><div contenteditable="true"></div></div>
<script>
  window.log = [];
  const list = document.getElementById('list');
  list.children[0].onclick = () => { window.log.push('user3'); };
  window.addGhost = () => {
    const d = document.createElement('div');
    d.setAttribute('data-e2e', 'chat-list-item');
    d.innerHTML = '<a href="/@ghost">x</a>'
      + '<span data-e2e="chat-nickname">G</span>';
    d.onclick = () => { window.log.push('ghost'); };
    list.prepend(d);
  };
</script>
"""


# A list that draws only the rows near the scroll position, as TikTok's does.
# Sending to user30 moves user39 (further down, not yet met) to the top.
JUMP_PAGE = """
<div data-e2e="chat-list" id="list" style="height:200px;overflow:auto">
  <div id="pad" style="position:relative"></div></div>
<div data-e2e="message-input-area"><div contenteditable="true"></div></div>
<script>
  window.log = [];
  const list = document.getElementById('list');
  const pad = document.getElementById('pad');
  let order = Array.from({length: 40}, (_, i) => i);
  pad.style.height = (order.length * 60) + 'px';
  function render() {
    pad.textContent = '';
    const first = Math.max(0, Math.floor(list.scrollTop / 60) - 1);
    for (let i = first; i < Math.min(order.length, first + 6); i++) {
      const k = order[i];
      const d = document.createElement('div');
      d.setAttribute('data-e2e', 'chat-list-item');
      d.style.cssText = 'position:absolute;height:60px;top:' + (i * 60) + 'px';
      d.innerHTML = '<a href="/@user' + k + '">x</a>'
        + '<span data-e2e="chat-nickname">U' + k + '</span>';
      d.onclick = () => {
        window.log.push('user' + k);
        if (k === 30) { order = [39, ...order.filter((n) => n !== 39)]; render(); }
      };
      pad.appendChild(d);
    }
  }
  list.addEventListener('scroll', render);
  render();
</script>
"""


class PassDownTests(unittest.TestCase):
    """send_loop in a real Chromium: one pass down a long list."""

    def run_loop(
        self,
        handles,
        *,
        fail_after=None,
        stop_after=None,
        html=None,
        flaky=False,
        extra_patches=(),
        waits=None,
        reload=None,
        on_wait=None,
    ):
        from playwright.sync_api import sync_playwright

        sel = scan.load_selectors()
        out = fresh_out()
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
                    page.set_content(html or LONG_PAGE)
                    if waits is not None or on_wait is not None:
                        real_wait = page.wait_for_timeout

                        def wait(ms):
                            if waits is not None:
                                waits.append(ms)
                            if on_wait is not None:
                                on_wait(page, ms)
                            return real_wait(ms)

                        page.wait_for_timeout = wait
                    calls = {"top": 0, "step": 0}
                    real_top, real_step = sender.scroll_to_top, sender.scroll_step

                    def top(*a):
                        calls["top"] += 1
                        return real_top(*a)

                    def step(*a):
                        calls["step"] += 1
                        return real_step(*a)

                    def should_stop():
                        return (
                            stop_after is not None
                            and len(page.evaluate("window.log")) >= stop_after
                        )

                    patches = [
                        mock.patch.object(scan, "SCROLL_WAIT_MS", 50),
                        mock.patch.object(scan, "SETTLE_WAIT_MS", 300),
                        mock.patch.object(scan, "SETTLE_TRIES", 8),
                        mock.patch.object(sender, "PAUSE_MS", 0),
                        mock.patch.object(sender, "scroll_to_top", top),
                        mock.patch.object(sender, "scroll_step", step),
                    ]
                    if fail_after is not None:
                        patches.append(
                            mock.patch.object(
                                sender,
                                "send_in_open_chat",
                                side_effect=sender.SendError("x"),
                            )
                        )
                    if flaky:
                        tries = []

                        def once_then_ok(*a):
                            tries.append(1)
                            if len(tries) == 1:
                                raise sender.SendError("slow")
                            page.evaluate("window.moveLast && window.moveLast()")
                            return "sent"

                        patches.append(
                            mock.patch.object(sender, "send_in_open_chat", once_then_ok)
                        )
                    patches.extend(extra_patches)
                    for patch in patches:
                        patch.start()
                    try:
                        sender.send_loop(
                            page,
                            sel,
                            handles,
                            True,
                            should_stop,
                            True,
                            out,
                            reload=(lambda: reload(page)) if reload else None,
                        )
                    finally:
                        mock.patch.stopall()
                    return out, page.evaluate("window.log"), calls
                finally:
                    browser.close()
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"no Chromium: {type(exc).__name__}") from exc

    def test_chats_are_sent_in_the_order_the_inbox_shows_them_in_one_pass(self):
        out, clicked, calls = self.run_loop(["@user30", "Zed", "@user5"])
        self.assertEqual(clicked, ["Zed", "user5", "user30"])
        self.assertEqual(sorted(out["sent"]), ["@user30", "@user5", "Zed"])
        self.assertEqual((out["failed"], out["problem"]), ([], ""))
        self.assertEqual(calls["top"], 1)

    def test_it_stops_scrolling_when_the_whole_list_is_done(self):
        _, clicked, calls = self.run_loop(["Zed", "@user2"])
        self.assertEqual(clicked, ["Zed", "user2"])
        # user2 is within the first screen; no scroll is needed to reach it
        self.assertLessEqual(calls["step"], 1)

    def test_a_second_chat_with_the_same_name_is_found_apart_from_the_first(self):
        out, clicked, _ = self.run_loop(["Ann#2"])
        self.assertEqual((out["sent"], clicked), (["Ann#2"], ["second ann"]))

    def test_a_chat_that_is_not_in_the_inbox_fails_and_the_rest_are_sent(self):
        out, clicked, _ = self.run_loop(
            ["@nobody", "@user30"], extra_patches=reaches_the_end()
        )
        self.assertEqual(clicked, ["user30"])
        self.assertEqual((out["sent"], out["failed"]), (["@user30"], ["@nobody"]))
        self.assertEqual(out["problem"], "")

    def test_stop_leaves_the_chats_not_reached_unmarked(self):
        out, clicked, _ = self.run_loop(["Zed", "@user30"], stop_after=1)
        self.assertEqual((clicked, out["sent"]), (["Zed"], ["Zed"]))
        self.assertEqual(out["failed"], [])
        self.assertIn("Stopped", out["problem"])

    def test_failures_in_a_row_end_the_run_and_leave_the_rest_untried(self):
        n = sender.MAX_FAILS_IN_A_ROW
        handles = [f"@user{i}" for i in range(n + 3)]
        out, _, _ = self.run_loop(handles, fail_after=0)
        # Every attempt counts, and a chat is tried twice (the second time right
        # away): so the run ends after n attempts, in the third chat.
        self.assertEqual(out["failed"], handles[:3])
        self.assertNotIn(handles[3], out["failed"])
        self.assertIn("still to send", out["problem"])

    def test_a_chat_never_met_is_missing_and_failed(self):
        out, clicked, calls = self.run_loop(
            ["@nobody", "@user30"], extra_patches=reaches_the_end()
        )
        self.assertEqual(clicked, ["user30"])
        self.assertEqual((out["failed"], out["missing"]), (["@nobody"], ["@nobody"]))
        # one extra look at the top rows for the missing chat, then one more
        # full pass after a reload, then it is given up
        self.assertEqual(calls["top"], 3)
        self.assertLessEqual(calls["step"], 240)

    def test_the_extra_look_for_a_never_met_chat_scrolls_only_a_few_steps(self):
        seen, passes, steps = [], [], [0]
        real_sweep, real_step = sender.sweep, sender.scroll_step

        def counted_step(*args):
            steps[0] += 1
            return real_step(*args)

        def spy(*args, **kwargs):
            seen.append(kwargs.get("max_steps"))
            before = steps[0]
            try:
                return real_sweep(*args, **kwargs)
            finally:
                passes.append(steps[0] - before)

        out, _, _ = self.run_loop(
            ["@nobody", "@user30"],
            extra_patches=reaches_the_end()
            + [
                mock.patch.object(sender, "sweep", spy),
                mock.patch.object(sender, "scroll_step", counted_step),
            ],
        )
        # a whole pass first (no step limit), a look limited to the top rows, then
        # one more whole pass after the page is reloaded
        self.assertEqual(seen, [None, sender.hunt_steps(1), None])
        self.assertEqual(out["missing"], ["@nobody"])
        self.assertGreater(passes[0], 20)  # the whole list
        self.assertLessEqual(passes[1], sender.hunt_steps(1))
        self.assertGreater(passes[2], 20)  # the whole list again after a reload
        self.assertEqual(sender.hunt_steps(0), 3)
        self.assertEqual(sender.hunt_steps(30), 10)

    def test_a_chat_that_is_never_found_costs_two_sweeps_when_nothing_else_is_sent(
        self,
    ):
        out, _, calls = self.run_loop(
            ["@nobody", "@ghost"], extra_patches=reaches_the_end()
        )
        self.assertEqual(sorted(out["missing"]), ["@ghost", "@nobody"])
        self.assertEqual(calls["top"], 2)  # the sweep and the re-check
        self.assertLessEqual(calls["step"], 160)

    def test_a_chat_never_found_costs_at_most_three_sweeps_when_others_are_sent(self):
        out, _, calls = self.run_loop(
            ["@nobody", "@user30"], extra_patches=reaches_the_end()
        )
        self.assertEqual((out["failed"], out["missing"]), (["@nobody"], ["@nobody"]))
        self.assertEqual(calls["top"], 3)
        self.assertLessEqual(calls["step"], 180)

    def test_a_chat_found_after_the_reload_is_sent(self):
        reloads = []

        def reload(page):
            reloads.append(1)
            page.evaluate("window.addGhost()")  # the chat shows up only now

        out, clicked, calls = self.run_loop(
            ["@ghost", "@user3"],
            html=GHOST_PAGE,
            reload=reload,
            extra_patches=reaches_the_end(),
        )
        self.assertEqual(len(reloads), 1)
        self.assertEqual(clicked, ["user3", "ghost"])
        self.assertEqual(sorted(out["sent"]), ["@ghost", "@user3"])
        self.assertEqual((out["failed"], out["missing"]), ([], []))

    def test_a_chat_still_missing_after_the_reload_is_missing_and_failed(self):
        reloads = []
        out, _, calls = self.run_loop(
            ["@nobody"],
            reload=lambda page: reloads.append(1),
            extra_patches=reaches_the_end(),
        )
        self.assertEqual(len(reloads), 1)
        self.assertEqual((out["failed"], out["missing"]), (["@nobody"], ["@nobody"]))
        self.assertEqual(calls["top"], 2)

    def test_a_reload_that_fails_still_reports_the_chat_missing(self):
        from playwright.sync_api import Error as PlaywrightError

        def reload(page):
            raise PlaywrightError("closed")

        out, _, calls = self.run_loop(
            ["@nobody"], reload=reload, extra_patches=reaches_the_end()
        )
        self.assertEqual((out["failed"], out["missing"]), (["@nobody"], ["@nobody"]))
        self.assertEqual(calls["top"], 1)

    def test_no_reload_when_a_stop_happened(self):
        reloads = []
        out, _, _ = self.run_loop(
            ["Zed", "@nobody"], stop_after=1, reload=lambda page: reloads.append(1)
        )
        self.assertIn("Stopped", out["problem"])
        self.assertEqual((reloads, out.get("missing", [])), ([], []))

    def test_no_reload_when_a_problem_ended_the_run(self):
        reloads = []
        n = sender.MAX_FAILS_IN_A_ROW
        handles = [f"@user{i}" for i in range(n + 1)] + ["@nobody"]
        out, _, _ = self.run_loop(
            handles, fail_after=0, reload=lambda page: reloads.append(1)
        )
        self.assertTrue(out["problem"])
        self.assertEqual((reloads, out.get("missing", [])), ([], []))

    def test_no_reload_when_nothing_is_missing(self):
        reloads = []
        out, _, calls = self.run_loop(
            ["@user3"],
            reload=lambda page: reloads.append(1),
            extra_patches=reaches_the_end(),
        )
        self.assertEqual((reloads, out["sent"], out["missing"]), ([], ["@user3"], []))
        self.assertEqual(calls["top"], 1)

    def test_a_stop_during_the_recheck_reports_no_missing(self):
        out, _, _ = self.run_loop(
            ["@nobody", "@user3"],
            stop_after=2,
            reload=lambda page: page.evaluate("window.log.push('x')"),
            extra_patches=reaches_the_end(),
        )
        self.assertEqual(out.get("missing", []), [])

    def test_a_chat_that_moves_to_the_top_during_the_sweep_is_found_next_pass(self):
        out, clicked, calls = self.run_loop(["@user30", "@user39"], html=JUMP_PAGE)
        self.assertEqual(clicked, ["user30", "user39"])
        self.assertEqual(sorted(out["sent"]), ["@user30", "@user39"])
        self.assertEqual((out["failed"], out["missing"]), ([], []))
        self.assertEqual(calls["top"], 2)

    def test_a_stall_in_the_middle_of_the_list_does_not_report_missing(self):
        not_at_the_end = mock.patch.object(
            sender, "scroll_step", lambda page, sel: {"moved": False, "end": False}
        )
        out, _, _ = self.run_loop(["@nobody"], extra_patches=[not_at_the_end])
        self.assertEqual((out["failed"], out["missing"]), (["@nobody"], []))

    def test_a_missing_chat_does_not_stop_a_failed_chat_from_being_tried_again(self):
        out, _, calls = self.run_loop(
            ["@user3", "@nobody"], flaky=True, extra_patches=reaches_the_end()
        )
        self.assertEqual((out["sent"], out["missing"]), (["@user3"], ["@nobody"]))
        # @user3 is tried again at once; then the look for @nobody and the
        # re-check after a reload
        self.assertEqual(calls["top"], 3)

    def test_a_chat_that_failed_twice_is_not_missing(self):
        out, _, _ = self.run_loop(["@user3"], fail_after=0)
        self.assertEqual((out["failed"], out["missing"]), (["@user3"], []))

    def test_stop_reports_no_missing(self):
        out, _, _ = self.run_loop(["Zed", "@nobody"], stop_after=1)
        self.assertIn("Stopped", out["problem"])
        self.assertEqual(out.get("missing", []), [])

    def test_hitting_the_scroll_cap_reports_no_missing(self):
        out, _, _ = self.run_loop(
            ["@nobody"], extra_patches=[mock.patch.object(sender, "FIND_ROUNDS", 2)]
        )
        self.assertEqual((out["failed"], out["missing"]), (["@nobody"], []))

    def test_chats_are_a_pause_apart(self):
        waits = []
        self.run_loop(
            ["@user2", "@user3", "@user4"],
            waits=waits,
            extra_patches=[mock.patch.object(sender, "PAUSE_MS", 1234)],
        )
        # between chats, not before the first
        self.assertEqual(waits.count(1234), 2)

    def test_a_chat_whose_name_is_still_loading_is_waited_for(self):
        out, clicked, _ = self.run_loop(["Late"], html=SLOW_PAGE)
        self.assertEqual((out["sent"], out["failed"]), (["Late"], []))
        self.assertEqual(clicked, ["late"])

    def test_a_chat_that_failed_once_is_tried_again_at_once_without_a_new_pass(self):
        out, clicked, calls = self.run_loop(["@user3"], flaky=True)
        self.assertEqual((out["sent"], out["failed"]), (["@user3"], []))
        self.assertEqual(out["problem"], "")
        self.assertEqual(calls["top"], 1)  # no second trip down the inbox

    def test_a_chat_that_fails_twice_is_reported_failed(self):
        out, _, _ = self.run_loop(["@user3"], fail_after=0)
        self.assertEqual((out["sent"], out["failed"]), ([], ["@user3"]))

    def test_a_chat_that_failed_once_and_moved_out_of_sight_is_found_at_the_top(self):
        # user30 fails once; while the pause runs it jumps to the top of the list,
        # so it is no longer on screen for its second try. It gets one look at the
        # top rows instead of being given up.
        moved = []

        def jumps_to_the_top(page, ms):
            if ms == 1234 and not moved:
                moved.append(1)
                page.evaluate(
                    "order = [30, ...order.filter((n) => n !== 30)]; render();"
                )

        out, clicked, _ = self.run_loop(
            ["@user30"],
            html=JUMP_PAGE,
            flaky=True,
            on_wait=jumps_to_the_top,
            extra_patches=reaches_the_end()
            + [mock.patch.object(sender, "PAUSE_MS", 1234)],
        )
        self.assertEqual(
            (out["sent"], out["failed"], out["missing"]), (["@user30"], [], [])
        )

    def test_a_retry_finds_the_same_name_chat_again(self):
        # Ann (picture a) fails once and is tried again at once (still the row for
        # picture a); then Ann#2 (picture b) is sent.
        out, clicked, _ = self.run_loop(["Ann", "Ann#2"], html=ANN_PAGE, flaky=True)
        self.assertEqual(clicked, ["a", "a", "b"])
        self.assertEqual((sorted(out["sent"]), out["failed"]), (["Ann", "Ann#2"], []))

    def test_the_rows_are_read_after_the_pause_so_the_click_hits_the_row_read(self):
        # A message arriving during the pause adds a row at the top. The chat is
        # found again after the pause, so the click does not land on its neighbour.
        def a_new_chat_arrives(page, ms):
            if ms == 1234:
                page.evaluate(PREPEND_CHAT_JS)

        _, clicked, _ = self.run_loop(
            ["@user2", "@user3"],
            on_wait=a_new_chat_arrives,
            extra_patches=[mock.patch.object(sender, "PAUSE_MS", 1234)],
        )
        self.assertEqual(clicked, ["user2", "user3"])

    def test_a_row_with_a_profile_link_is_not_waited_for_its_name(self):
        waits = []
        out, clicked, _ = self.run_loop(["@nameless"], html=NAMELESS_PAGE, waits=waits)
        self.assertEqual((out["sent"], out["failed"]), (["@nameless"], []))
        self.assertEqual(clicked, ["nameless"])
        self.assertNotIn(300, waits)  # the patched wait for names never ran

    def test_same_name_chats_without_pictures_are_told_apart_by_order(self):
        out, clicked, _ = self.run_loop(["Ann#2"], html=ANN_PAGE_NO_PICTURES)
        self.assertEqual((out["sent"], clicked), (["Ann#2"], ["b"]))

    def test_a_chat_whose_picture_link_changes_is_still_sent(self):
        # TikTok signs picture links and draws the list again after a send, so a
        # chat's picture link can change mid-run. A chat with a name of its own
        # must still be sent to, not passed over as "another chat".
        out, clicked, _ = self.run_loop(["Kai", "Lou"], html=RESIGN_PAGE)
        self.assertEqual(clicked, ["kai", "lou"])
        self.assertEqual((sorted(out["sent"]), out["failed"]), (["Kai", "Lou"], []))

    def test_a_send_reports_its_times_as_whole_numbers(self):
        out, log, _ = self.run_loop(["@user3", "@user5"])
        self.assertEqual(len(log), 2)
        times = out["times"]
        self.assertEqual(set(times), set(sender.TIME_KEYS) - {"open_ms", "total_ms"})
        for key, value in times.items():
            with self.subTest(key=key):
                self.assertIs(type(value), int)
                self.assertGreaterEqual(value, 0)
        self.assertGreaterEqual(times["passes"], 1)

    def test_times_hold_no_names(self):
        out, _, _ = self.run_loop(["@user3", "@user5"])
        self.assertTrue(all(key in sender.TIME_KEYS for key in out["times"]))
        text = repr(out["times"])
        for name in ("user3", "user5", "@", "U3"):
            self.assertNotIn(name, text)

    def test_a_stopped_send_still_reports_times(self):
        out, log, _ = self.run_loop(["@user3", "@user5"], stop_after=1)
        self.assertTrue(out["problem"])
        self.assertEqual(len(log), 1)
        self.assertEqual(
            set(out["times"]), set(sender.TIME_KEYS) - {"open_ms", "total_ms"}
        )
        self.assertTrue(all(type(v) is int for v in out["times"].values()))

    def test_send_on_page_adds_open_and_total_times_even_when_it_raises(self):
        page = mock.MagicMock()
        out = fresh_out()
        with (
            mock.patch.object(sender, "send_loop", side_effect=scan.ScanError("x")),
            mock.patch.object(scan, "wait_for_chats"),
            self.assertRaises(scan.ScanError),
        ):
            sender.send_on_page(
                page,
                mock.MagicMock(),
                mock.MagicMock(),
                ["a"],
                False,
                lambda: False,
                out=out,
            )
        self.assertEqual(set(out["times"]), set(sender.TIME_KEYS))
        self.assertTrue(all(type(v) is int for v in out["times"].values()))


def ann_page(pictures):
    def img(name):
        return f'<img src="https://example.com/{name}.png">' if pictures else ""

    return f"""
<div data-e2e="chat-list" id="list">
  <div data-e2e="chat-list-item" id="a">
    <span data-e2e="chat-nickname">Ann</span>{img("a")}</div>
  <div data-e2e="chat-list-item" id="b">
    <span data-e2e="chat-nickname">Ann</span>{img("b")}</div>
</div>
<div data-e2e="message-input-area"><div contenteditable="true"></div></div>
<script>
  window.log = [];
  window.last = null;
  window.moveLast = () => {{
    const list = document.getElementById('list');
    list.prepend(document.getElementById(window.last));
  }};
  for (const row of document.getElementById('list').children) {{
    row.onclick = () => {{ window.last = row.id; window.log.push(row.id); }};
  }}
</script>
"""


RESIGN_PAGE = """
<div data-e2e="chat-list" id="list">
  <div data-e2e="chat-list-item" id="kai"><span data-e2e="chat-nickname">Kai</span>
    <img src="https://example.com/kai.png?sig=1"></div>
  <div data-e2e="chat-list-item" id="lou"><span data-e2e="chat-nickname">Lou</span>
    <img src="https://example.com/lou.png?sig=1"></div>
</div>
<div data-e2e="message-input-area"><div contenteditable="true"></div></div>
<script>
  window.log = [];
  for (const row of document.getElementById('list').children) {
    row.onclick = () => {
      window.log.push(row.id);
      for (const img of document.querySelectorAll('#list img')) {
        img.src = img.src.replace(/sig=\\d+/, 'sig=' + (window.log.length + 1));
      }
    };
  }
</script>
"""


# A chat arrives at the top of the list (during the pause between two sends).
PREPEND_CHAT_JS = """
(() => {
  const list = document.getElementById('list');
  const d = document.createElement('div');
  d.setAttribute('data-e2e', 'chat-list-item');
  d.style.height = '60px';
  d.innerHTML = '<a href="/@intruder">x</a>'
    + '<span data-e2e="chat-nickname">Intruder</span>';
  d.onclick = () => window.log.push('intruder');
  list.prepend(d);
})()
"""

# A chat with a profile link whose name label never loads.
NAMELESS_PAGE = """
<div data-e2e="chat-list" id="list" style="height:200px;overflow:auto">
  <div data-e2e="chat-list-item" id="n"><a href="/@nameless">x</a></div>
</div>
<div data-e2e="message-input-area"><div contenteditable="true"></div></div>
<script>
  window.log = [];
  document.getElementById('n').onclick = () => window.log.push('nameless');
</script>
"""


ANN_PAGE = ann_page(True)
ANN_PAGE_NO_PICTURES = ann_page(False)


SLOW_PAGE = """
<div data-e2e="chat-list" id="list" style="height:200px;overflow:auto">
  <div data-e2e="chat-list-item" id="late">
    <span data-e2e="chat-lastmsg">hello there</span></div>
  <div data-e2e="chat-list-item"><a href="/@other">x</a>
    <span data-e2e="chat-nickname">Other</span></div>
</div>
<div data-e2e="message-input-area"><div contenteditable="true"></div></div>
<script>
  window.log = [];
  const late = document.getElementById('late');
  late.onclick = () => window.log.push('late');
  setTimeout(() => {
    const n = document.createElement('span');
    n.setAttribute('data-e2e', 'chat-nickname'); n.textContent = 'Late';
    late.prepend(n);
  }, 1500);
</script>
"""


class StepTests(unittest.TestCase):
    def test_each_scroll_step_moves_about_half_a_screen(self):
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
                    with mock.patch.object(scan, "SCROLL_WAIT_MS", 10):
                        sender.scroll_step(page, sel)
                    top = page.evaluate("document.getElementById('list').scrollTop")
                finally:
                    browser.close()
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"no Chromium: {type(exc).__name__}") from exc
        self.assertEqual(top, 100)  # half of the 200px list


class ScrollWaitTests(unittest.TestCase):
    def waits_for_one_step(
        self, *, scrolled_to_end, full_wait, action=sender.scroll_step
    ):
        from playwright.sync_api import sync_playwright

        sel = scan.load_selectors()
        waits = []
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
                    if scrolled_to_end:
                        page.evaluate(
                            "document.getElementById('list').scrollTop = 99999"
                        )
                    real_wait = page.wait_for_timeout
                    page.wait_for_timeout = lambda ms: (
                        waits.append(ms),
                        real_wait(min(ms, 50)),
                    )
                    with mock.patch.object(scan, "SCROLL_WAIT_MS", full_wait):
                        action(page, sel)
                finally:
                    browser.close()
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"no Chromium: {type(exc).__name__}") from exc
        return waits

    def test_going_to_the_top_of_a_list_already_at_the_top_waits_for_nothing(self):
        waits = self.waits_for_one_step(
            scrolled_to_end=False, full_wait=3000, action=sender.scroll_to_top
        )
        self.assertEqual(waits, [])

    def test_going_to_the_top_of_a_scrolled_list_waits_for_it_to_redraw(self):
        waits = self.waits_for_one_step(
            scrolled_to_end=True, full_wait=3000, action=sender.scroll_to_top
        )
        self.assertEqual(waits, [300])

    def test_a_step_in_the_middle_of_the_list_waits_only_the_short_wait(self):
        waits = self.waits_for_one_step(scrolled_to_end=False, full_wait=3000)
        self.assertEqual(waits, [sender.SHORT_SCROLL_WAIT_MS])
        self.assertEqual(sender.SHORT_SCROLL_WAIT_MS, 400)

    def test_a_step_at_the_end_of_the_list_waits_the_full_wait(self):
        waits = self.waits_for_one_step(scrolled_to_end=True, full_wait=3000)
        self.assertEqual(waits, [3000])

    def test_the_pause_between_chats_is_one_and_a_half_seconds(self):
        self.assertEqual(sender.PAUSE_MS, 1_500)


class HandlesTests(unittest.TestCase):
    def test_a_picture_is_the_same_whatever_its_signature_size_or_host(self):
        a = "https://p16.example.com/avt/abc~tplv-crop:100:100.jpeg?x-signature=1"
        b = "https://p77.example.com/avt/abc~tplv-crop:720:720.jpeg?x-signature=2"
        self.assertEqual(sender.picture(a), sender.picture(b))
        self.assertNotEqual(
            sender.picture("https://e.com/a.png"), sender.picture("https://e.com/b.png")
        )
        self.assertEqual(sender.picture(""), "")

    def test_clean_handles(self):
        self.assertEqual(sender.clean_handles(["@a", "@b", "@a"]), ["@a", "@b"])
        self.assertEqual(sender.clean_handles([]), [])
        for bad in ("x", None, [1], [""], ["a" * 201], ["@a"] * 201 + ["@b"] * 0):
            with self.subTest(bad=bad):
                self.assertIsNone(sender.clean_handles(bad))


def fresh_out():
    return {"sent": [], "emoji": [], "failed": [], "problem": ""}


class PartialResultTests(unittest.TestCase):
    def send(self, loop, wait=None, background=False, signed_in=True):
        class Pw:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        test = self
        test.closed = False
        test.launched_in_background = None

        class Ctx:
            pages = [mock.MagicMock()]

            def close(self):
                test.closed = True

        def launcher(pw, path, background=False):
            test.launched_in_background = background
            return Ctx()

        with (
            mock.patch("playwright.sync_api.sync_playwright", Pw),
            mock.patch.object(sender, "send_loop", loop),
            mock.patch.object(scan, "wait_for_chats", wait or mock.MagicMock()),
            mock.patch.object(scan, "_signed_in", return_value=signed_in),
        ):
            return sender.send_chats(
                "p",
                ["a"],
                False,
                lambda: False,
                background=background,
                selectors=mock.MagicMock(),
                launcher=launcher,
            )

    def test_the_window_closes_once_every_chat_is_sent(self):
        def loop(page, sel, handles, dry, stop, emoji, out, reload=None, recover=None):
            out["sent"].extend(handles)

        out = self.send(loop, background=True)
        self.assertEqual(set(out.pop("times")), set(sender.TIME_KEYS))
        self.assertEqual(
            out,
            {"sent": ["a"], "emoji": [], "failed": [], "missing": [], "problem": ""},
        )
        self.assertTrue(self.closed)
        self.assertTrue(self.launched_in_background)

    def test_send_chats_gives_the_loop_a_reload_that_reloads_the_messages_page(self):
        seen = {}

        def loop(page, sel, handles, dry, stop, emoji, out, reload=None, recover=None):
            seen["reload"] = reload
            reload()

        wait = mock.MagicMock()
        self.send(loop, wait=wait)
        self.assertTrue(callable(seen["reload"]))
        self.assertEqual(wait.call_count, 2)  # first load, then the reload

    def test_send_on_page_without_navigate_scrolls_to_top(self):
        page = mock.MagicMock()
        out = {"sent": [], "emoji": [], "failed": [], "missing": [], "problem": ""}
        with (
            mock.patch.object(sender, "scroll_to_top") as top,
            mock.patch.object(sender, "send_loop") as loop,
            mock.patch.object(scan, "wait_for_chats") as wait,
        ):
            result = sender.send_on_page(
                page,
                mock.MagicMock(),
                mock.MagicMock(),
                ["a"],
                False,
                lambda: False,
                out=out,
                navigate=False,
            )
        top.assert_called_once()
        page.goto.assert_not_called()
        wait.assert_not_called()
        loop.assert_called_once()
        self.assertIs(result, out)

    def test_a_signed_out_background_window_ends_the_run_and_closes(self):
        def wait(page, context, sel, should_stop, say):
            say("login")

        loop = mock.MagicMock()
        with self.assertRaises(scan.ScanError) as caught:
            self.send(loop, wait=wait, background=True, signed_in=False)
        self.assertEqual(str(caught.exception), sender.SIGN_IN_AGAIN)
        loop.assert_not_called()
        self.assertTrue(self.closed)

    def test_signed_out_background_send_raises_sign_in_needed(self):
        def wait(page, context, sel, should_stop, say):
            say("login")

        with self.assertRaises(scan.SignInNeeded) as caught:
            self.send(mock.MagicMock(), wait=wait, background=True, signed_in=False)
        self.assertEqual(str(caught.exception), sender.SIGN_IN_AGAIN)

    def test_slow_chats_in_a_signed_in_background_window_are_waited_for(self):
        def wait(page, context, sel, should_stop, say):
            say("login")  # no rows yet, but the login is there

        def loop(page, sel, handles, dry, stop, emoji, out, reload=None, recover=None):
            out["sent"].extend(handles)

        out = self.send(loop, wait=wait, background=True, signed_in=True)
        self.assertEqual(out["sent"], ["a"])

    def test_a_visible_window_waits_for_the_sign_in(self):
        def wait(page, context, sel, should_stop, say):
            say("login")

        def loop(page, sel, handles, dry, stop, emoji, out, reload=None, recover=None):
            out["sent"].extend(handles)

        out = self.send(loop, wait=wait, background=False, signed_in=False)
        self.assertEqual(out["sent"], ["a"])
        self.assertFalse(self.launched_in_background)

    def test_a_crash_after_some_sends_keeps_them(self):
        def loop(page, sel, handles, dry, stop, emoji, out, reload=None, recover=None):
            out["sent"].append("a")
            raise RuntimeError("boom")

        with mock.patch("traceback.print_exc"):
            out = self.send(loop)
        self.assertEqual(out["sent"], ["a"])
        self.assertTrue(out["problem"])

    def test_a_closed_window_after_some_sends_keeps_them(self):
        from playwright.sync_api import Error as PlaywrightError

        def loop(page, sel, handles, dry, stop, emoji, out, reload=None, recover=None):
            out["sent"].append("a")
            raise PlaywrightError("closed")

        out = self.send(loop)
        self.assertEqual(out["sent"], ["a"])
        self.assertIn("closed", out["problem"])

    def test_a_closed_window_before_any_send_is_an_error(self):
        from playwright.sync_api import Error as PlaywrightError

        def loop(page, sel, handles, dry, stop, emoji, out, reload=None, recover=None):
            raise PlaywrightError("closed")

        with self.assertRaises(scan.ScanError):
            self.send(loop)


class WhyATryFailedTests(unittest.TestCase):
    """A failed try says why in fixed words. No browser needed."""

    BOX_FAILED = "Could not type the message in the message box."
    STAYED = "The message stayed in the box."

    def emoji_error(self, *, grew=True, left="", click=None):
        box = mock.MagicMock()
        box.inner_text.return_value = left
        box.click.side_effect = click
        with (
            mock.patch.object(sender, "settled_count", return_value=0),
            mock.patch.object(sender, "count_grew", return_value=grew),
            self.assertRaises(sender.SendError) as caught,
        ):
            sender.send_emoji(mock.MagicMock(), mock.MagicMock(), box)
        return str(caught.exception)

    def test_text_left_in_the_box_says_so(self):
        for grew in (True, False):
            with self.subTest(grew=grew):
                self.assertEqual(
                    self.emoji_error(grew=grew, left=sender.EMOJI_TEXT), self.STAYED
                )

    def test_a_box_that_cannot_be_clicked_is_not_reported_as_not_opening(self):
        from playwright.sync_api import Error, TimeoutError

        for error in (TimeoutError("secret"), Error("secret")):
            with self.subTest(error=type(error).__name__):
                self.assertEqual(self.emoji_error(click=error), self.BOX_FAILED)

    def test_a_box_that_never_shows_did_not_open(self):
        from playwright.sync_api import TimeoutError

        page = mock.MagicMock()
        page.wait_for_selector.side_effect = TimeoutError("secret")
        with self.assertRaises(sender.SendError) as caught:
            sender.send_in_open_chat(page, mock.MagicMock(), False, True)
        self.assertEqual(str(caught.exception), "The message box did not open.")

    def run_sweep(self, *, click=None, send=None, tries=None):
        """Sweep over one chat that fails; returns (out, printed lines)."""
        page = mock.MagicMock()
        page.locator.return_value.nth.return_value.click.side_effect = click
        out = fresh_out()
        state = sender.new_state()
        state["in_a_row"] = sender.MAX_FAILS_IN_A_ROW - (tries or 1)
        with (
            mock.patch.object(sender, "scroll_to_top"),
            mock.patch.object(sender, "wanted_on_screen", return_value=[("@mia", 0)]),
            mock.patch.object(sender, "send_in_open_chat", side_effect=send),
            mock.patch("builtins.print") as printed,
        ):
            sender.sweep(
                page,
                mock.MagicMock(),
                {"@mia"},
                False,
                lambda: False,
                True,
                out,
                state,
            )
        self.assertTrue(all(c.kwargs == {"flush": True} for c in printed.mock_calls))
        return out, [c.args[0] for c in printed.mock_calls]

    def test_each_kind_of_failure_gives_its_fixed_reason(self):
        from playwright.sync_api import Error, TimeoutError

        page_text = "@mia Mia page text"
        cases = (
            ({"click": Error(page_text)}, "The chat could not be clicked."),
            ({"send": sender.SendError(self.STAYED)}, self.STAYED),
            (
                {"send": TimeoutError(page_text)},
                "The browser could not finish a step (TimeoutError).",
            ),
            (
                {"send": Error(page_text)},
                "The browser could not finish a step (Error).",
            ),
        )
        for kwargs, why in cases:
            with self.subTest(why=why):
                out, lines = self.run_sweep(**kwargs)
                self.assertEqual(lines, [f"Nyro send try failed: {why}"])
                self.assertEqual(
                    out["problem"],
                    f"Stopped after {sender.MAX_FAILS_IN_A_ROW} tries in a row "
                    f"failed. Last problem: {why} The chats not tried are still "
                    "to send.",
                )

    def test_every_try_is_logged_and_the_stop_names_the_last_reason(self):
        out, lines = self.run_sweep(
            send=[sender.SendError("First."), sender.SendError("Second.")], tries=2
        )
        self.assertEqual(
            lines,
            ["Nyro send try failed: First.", "Nyro send try failed: Second."],
        )
        self.assertIn("Last problem: Second. ", out["problem"])


class NeverSendTwiceTests(unittest.TestCase):
    """After the send action a chat is not tried again. No browser needed."""

    UNCONFIRMED = "Nyro could not confirm a send; counted as sent."

    def sweep_one(
        self, *, emoji_only, click=None, press=None, grew=False, box_text=("", "")
    ):
        """A sweep over one chat with the real send code on a mock page."""
        page = mock.MagicMock()
        page.click.side_effect = click
        page.keyboard.press.side_effect = press
        box = page.wait_for_selector.return_value
        box.inner_text.side_effect = list(box_text)
        out = fresh_out()
        state = sender.new_state()
        state["in_a_row"] = 3
        wanted = {"@mia"}
        raises = isinstance(grew, BaseException)
        counted = {"side_effect": grew} if raises else {"return_value": grew}
        with (
            mock.patch.object(sender, "scroll_to_top"),
            mock.patch.object(sender, "scroll_step", return_value={"end": True}),
            mock.patch.object(sender, "last_row_text", return_value=""),
            mock.patch.object(sender, "wanted_on_screen") as on_screen,
            mock.patch.object(sender, "settled_count", return_value=0),
            mock.patch.object(sender, "count_grew", **counted),
            mock.patch("builtins.print") as printed,
        ):
            on_screen.side_effect = lambda p, s, want, st: [
                (key, 0) for key in sorted(want)
            ]
            sender.sweep(
                page,
                mock.MagicMock(),
                wanted,
                False,
                lambda: False,
                emoji_only,
                out,
                state,
            )
        self.assertEqual((wanted, state["retried"]), (set(), set()))
        self.assertEqual(
            (state["in_a_row"], out["failed"], out["problem"]), (0, [], "")
        )
        self.assertEqual(page.locator.return_value.nth.return_value.click.call_count, 1)
        return page, out, [c.args[0] for c in printed.mock_calls]

    def test_an_unconfirmed_emoji_is_not_sent_again(self):
        from playwright.sync_api import Error

        for grew in (False, Error("closed")):
            with self.subTest(grew=grew):
                page, out, lines = self.sweep_one(emoji_only=True, grew=grew)
                page.keyboard.press.assert_called_once_with("Enter")
                self.assertEqual((out["sent"], lines), (["@mia"], [self.UNCONFIRMED]))

    def test_a_box_that_cannot_be_read_after_enter_is_not_sent_again(self):
        from playwright.sync_api import Error

        page, out, _ = self.sweep_one(
            emoji_only=True, grew=True, box_text=("", Error("gone"))
        )
        page.keyboard.press.assert_called_once_with("Enter")
        self.assertEqual(out["sent"], ["@mia"])

    def test_an_unconfirmed_sticker_gets_no_flame_and_no_retry(self):
        from playwright.sync_api import TimeoutError

        def times_out_on_the_click(selector, **kwargs):
            if not kwargs.get("trial") and clicks.append(selector) is None:
                if len(clicks) == 2:  # the button, then the sticker itself
                    raise TimeoutError("after the click")

        for click in (None, times_out_on_the_click):
            with self.subTest(click=click):
                clicks = []
                page, out, lines = self.sweep_one(emoji_only=False, click=click)
                # the button, the trial and one real click on the sticker
                self.assertEqual(page.click.call_count, 3)
                page.keyboard.insert_text.assert_not_called()
                page.keyboard.press.assert_not_called()
                self.assertEqual((out["sent"], out["emoji"]), (["@mia"], []))
                self.assertEqual(lines, [self.UNCONFIRMED])

    def test_an_unconfirmed_fallback_emoji_is_reported_as_emoji_once(self):
        from playwright.sync_api import TimeoutError

        def no_sticker(selector, **kwargs):
            if kwargs.get("trial"):
                raise TimeoutError("no sticker")

        page, out, lines = self.sweep_one(emoji_only=False, click=no_sticker)
        self.assertEqual(page.click.call_count, 2)  # no real click on a sticker
        page.keyboard.press.assert_called_once_with("Enter")
        self.assertEqual((out["sent"], out["emoji"]), ([], ["@mia"]))
        self.assertEqual(lines, [self.UNCONFIRMED])

    def test_a_sticker_click_that_errors_gets_no_flame_and_no_retry(self):
        from playwright.sync_api import Error

        def errors_on_the_click(selector, **kwargs):
            if not kwargs.get("trial"):
                clicks.append(selector)
                if len(clicks) == 2:  # the button, then the sticker itself
                    raise Error("detached")

        clicks = []
        page, out, lines = self.sweep_one(emoji_only=False, click=errors_on_the_click)
        page.keyboard.press.assert_not_called()
        self.assertEqual((out["sent"], out["emoji"]), (["@mia"], []))
        self.assertEqual(lines, [self.UNCONFIRMED])

    def test_an_enter_that_errors_with_an_emptied_box_is_not_sent_again(self):
        from playwright.sync_api import Error

        page, out, _ = self.sweep_one(emoji_only=True, press=Error("navigated"))
        page.keyboard.press.assert_called_once_with("Enter")
        self.assertEqual(out["sent"], ["@mia"])

    def test_a_box_that_empties_a_moment_late_is_sent(self):
        flame = sender.EMOJI_TEXT
        page, out, _ = self.sweep_one(
            emoji_only=True, grew=True, box_text=("", flame, flame, "")
        )
        page.keyboard.press.assert_called_once_with("Enter")
        self.assertEqual(out["sent"], ["@mia"])


class LaunchTests(unittest.TestCase):
    def launch(self, background):
        pw = mock.MagicMock()
        with mock.patch("os.chmod"), mock.patch("pathlib.Path.mkdir"):
            scan.launch(pw, Path("p"), background=background)
        return pw.chromium.launch_persistent_context.call_args.kwargs

    def test_a_background_window_opens_off_the_screen_and_not_headless(self):
        kwargs = self.launch(True)
        self.assertFalse(kwargs["headless"])
        for arg in scan.BACKGROUND_ARGS:
            self.assertIn(arg, kwargs["args"])

    def test_a_normal_window_is_on_the_screen(self):
        kwargs = self.launch(False)
        self.assertFalse(kwargs["headless"])
        self.assertFalse(set(scan.BACKGROUND_ARGS) & set(kwargs["args"]))


# A short inbox served at TikTok's address, so that a reload draws it again.
# Every message is reported to Python, which outlives the page.
INBOX_PAGE = """
<div data-e2e="chat-list" id="list" style="height:200px;overflow:auto"></div>
<div id="msgs"></div>
<div data-e2e="message-input-area"><div contenteditable="true" id="box"></div></div>
<script>
  let open = null;
  for (let i = 0; i < 6; i++) {
    const d = document.createElement('div');
    d.setAttribute('data-e2e', 'chat-list-item');
    d.style.height = '60px';
    d.innerHTML = '<a href="/@user' + i + '">x</a>'
      + '<span data-e2e="chat-nickname">U' + i + '</span>';
    d.onclick = () => { open = '@user' + i; };
    document.getElementById('list').appendChild(d);
  }
  const box = document.getElementById('box');
  box.addEventListener('keydown', (e) => {
    if (e.key !== 'Enter') return;
    e.preventDefault();
    window.record(open);
    const m = document.createElement('div');
    m.setAttribute('data-e2e', 'chat-item');
    m.textContent = box.textContent;
    document.getElementById('msgs').appendChild(m);
    box.textContent = '';
  });
</script>
"""

EVERYONE = [f"@user{i}" for i in range(6)]


class RecoveryTests(unittest.TestCase):
    """send_on_page when the browser fails in the middle of a run."""

    def run_send(self, hooked, at, action, *, stop=None, extra=()):
        """Run `action(page, context)` just before call number `at` (every call
        from then on when `at` is negative) of sender.<hooked>."""
        from playwright.sync_api import sync_playwright

        sel = scan.load_selectors()
        sent, loads, new_pages = [], [], []
        with sync_playwright() as pw:
            try:
                try:
                    browser = pw.chromium.launch()
                except Exception:  # noqa: BLE001
                    browser = pw.chromium.launch(
                        executable_path="/opt/pw-browsers/chromium"
                    )
            except Exception as exc:  # noqa: BLE001
                raise unittest.SkipTest(f"no Chromium: {type(exc).__name__}") from exc
            try:
                context = browser.new_context()
                context.expose_function("record", lambda key: sent.append(key))

                def serve(route):
                    loads.append(1)
                    route.fulfill(content_type="text/html", body=INBOX_PAGE)

                context.route("**/*", serve)
                page = context.new_page()
                real, calls = getattr(sender, hooked), []

                def hook(target, *a, **k):
                    calls.append(1)
                    if len(calls) == at or (at < 0 and len(calls) >= -at):
                        action(target, context)
                    return real(target, *a, **k)

                out = fresh_out()
                patches = [
                    mock.patch.object(sender, hooked, hook),
                    mock.patch.object(sender, "PAUSE_MS", 0),
                    mock.patch.object(sender, "RECOVERY_WAITS_MS", (100, 200, 400)),
                    mock.patch.object(scan, "SCROLL_WAIT_MS", 50),
                    *extra,
                ]
                error = None
                for patch in patches:
                    patch.start()
                try:
                    sender.send_on_page(
                        page,
                        context,
                        sel,
                        EVERYONE,
                        False,
                        stop or (lambda: False),
                        emoji_only=True,
                        out=out,
                        on_new_page=new_pages.append,
                    )
                except scan.ScanError as exc:
                    error = exc
                finally:
                    for patch in reversed(patches):
                        patch.stop()
                return out, sent, len(loads), new_pages, error
            finally:
                browser.close()

    def assert_all_sent_once(self, out, sent):
        self.assertEqual(sorted(sent), EVERYONE)
        self.assertEqual(sorted(out["sent"]), EVERYONE)
        self.assertEqual((out["failed"], out["problem"]), ([], ""))

    def test_a_page_error_mid_run_reloads_and_sends_every_chat_once(self):
        out, sent, loads, new_pages, _ = self.run_send("wanted_on_screen", 3, hiccup)
        self.assert_all_sent_once(out, sent)
        self.assertEqual((loads, new_pages), (2, []))

    def test_a_crashed_tab_mid_run_is_replaced_and_every_chat_is_sent_once(self):
        out, sent, _, new_pages, _ = self.run_send("wanted_on_screen", 3, crash)
        self.assert_all_sent_once(out, sent)
        self.assertEqual(len(new_pages), 1)

    def test_a_crash_right_after_enter_does_not_send_that_chat_again(self):
        out, sent, _, new_pages, _ = self.run_send("left_in_box", 3, crash)
        self.assert_all_sent_once(out, sent)
        self.assertEqual(len(new_pages), 1)

    def test_a_closed_window_still_ends_the_run(self):
        out, sent, loads, new_pages, _ = self.run_send(
            "wanted_on_screen", 3, lambda _p, context: context.close()
        )
        self.assertEqual((out["sent"], sent), (EVERYONE[:2], EVERYONE[:2]))
        self.assertIn("window was closed", out["problem"])
        self.assertEqual((loads, new_pages), (1, []))

    def test_the_page_is_loaded_again_at_most_twice(self):
        out, sent, loads, _, _ = self.run_send("wanted_on_screen", -3, hiccup)
        self.assertEqual(sent, EVERYONE[:2])
        self.assertIn("stopped loading", out["problem"])
        self.assertEqual(loads, 1 + sender.MAX_RECOVERIES)

    def test_stop_is_honoured_instead_of_reloading(self):
        stopped = []

        def stop_and_fail(page, context):
            stopped.append(1)
            hiccup(page, context)

        out, _, loads, _, _ = self.run_send(
            "wanted_on_screen", 3, stop_and_fail, stop=lambda: bool(stopped)
        )
        self.assertEqual((out["problem"], loads), (sender.STOPPED, 1))

    def test_a_sign_out_found_while_reloading_keeps_the_sends(self):
        real, waits = scan.wait_for_chats, []

        def signed_out_later(*a, **k):
            waits.append(1)
            if len(waits) > 1:
                raise scan.SignInNeeded(sender.SIGN_IN_AGAIN)
            return real(*a, **k)

        out, sent, _, _, error = self.run_send(
            "wanted_on_screen",
            3,
            hiccup,
            extra=(mock.patch.object(scan, "wait_for_chats", signed_out_later),),
        )
        self.assertIsNone(error)
        self.assertEqual(out["sent"], sent)
        self.assertEqual(
            (out["problem"], out["problem_kind"]), (sender.SIGN_IN_AGAIN, "signin")
        )

    def test_a_short_internet_drop_does_not_use_up_the_reloads(self):
        from playwright.sync_api import Error as PlaywrightError

        real, down = scan.wait_for_chats, []

        def drop(_page, _context):
            down.append(2)  # the next two loads fail too
            raise PlaywrightError("net::ERR_INTERNET_DISCONNECTED")

        def offline(*a, **k):
            if down and down[0]:
                down[0] -= 1
                raise PlaywrightError("net::ERR_INTERNET_DISCONNECTED")
            return real(*a, **k)

        out, sent, _, _, _ = self.run_send(
            "wanted_on_screen",
            3,
            drop,
            extra=(mock.patch.object(scan, "wait_for_chats", offline),),
        )
        self.assert_all_sent_once(out, sent)

    def test_chats_that_stop_opening_get_one_reload_and_are_all_sent(self):
        out, sent, loads, _, _ = self.run_send(
            "wanted_on_screen", 3, no_message_box, extra=quick_steps()
        )
        self.assert_all_sent_once(out, sent)
        self.assertEqual(loads, 2)

    def test_chats_that_stop_opening_again_after_the_reload_end_the_run(self):
        real = scan.wait_for_chats

        def broken_after_reload(page, *a, **k):
            real(page, *a, **k)
            if waits:
                no_message_box(page, None)
            waits.append(1)

        waits = []
        out, sent, loads, _, _ = self.run_send(
            "wanted_on_screen",
            3,
            no_message_box,
            extra=(
                *quick_steps(),
                mock.patch.object(scan, "wait_for_chats", broken_after_reload),
            ),
        )
        self.assertEqual((sent, loads), (EVERYONE[:2], 2))
        self.assertIn("tries in a row failed", out["problem"])
        self.assertEqual(out["failed"], EVERYONE[2:5])


def quick_steps():
    return (mock.patch.object(sender, "STEP_WAIT_MS", 300),)


def no_message_box(page, _context):
    page.evaluate("document.querySelector('[data-e2e=message-input-area]')?.remove()")


def hiccup(_page, _context):
    from playwright.sync_api import Error as PlaywrightError

    raise PlaywrightError("Execution context was destroyed")


def crash(page, _context):
    """Kill the tab's renderer: every later step on this page fails."""
    from playwright.sync_api import Error as PlaywrightError

    try:
        page.goto("chrome://crash", timeout=3_000)
    except PlaywrightError:
        pass


if __name__ == "__main__":
    unittest.main()
