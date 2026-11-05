"""Send the daily sticker from the same browser window Connect uses.

No pictures and no mouse control: the helper opens TikTok's Messages page in the
signed-in window (laptop/scan.py), clicks each chat it was given, opens the
sticker panel and sends the first sticker, the way the server connector does.
A sticker that cannot be confirmed falls back to a flame emoji, so the streak is
not lost. A dry run opens each chat and looks for the message box and the
sticker button, and sends nothing.
"""

import time
import traceback
from pathlib import Path

try:
    from laptop import scan
except ImportError:  # run as `python laptop/helper.py`
    import scan

EMOJI_TEXT = "\U0001f525"
STEP_WAIT_MS = 6_000
MAX_HANDLES = 200
# A pause between chats, so a long list is not sent as one burst.
PAUSE_MS = 2_500
# The run ends early after this many chats in a row fail: the window is gone,
# TikTok is refusing sends, or the list cannot be read. The chats not tried are
# not marked failed, so the next Send now still offers them.
MAX_FAILS_IN_A_ROW = 5
# Looking for a chat: scroll from the top, give up after this many scrolls, or
# after FIND_STALL scrolls that show the same last row.
FIND_ROUNDS = 200
FIND_STALL = 4
# No single browser step may wait longer than this, so a stuck page fails the
# chat instead of hanging the run. Looking for one chat gets FIND_SECONDS.
STEP_TIMEOUT_MS = 15_000
FIND_SECONDS = 45

# Back to the first row. The nearest scrollable parent of a row is the list.
TOP_JS = """
(row) => {
  row.scrollIntoView({ block: "start" });
  for (let el = row.parentElement; el; el = el.parentElement) {
    if (el.scrollHeight > el.clientHeight + 4) {
      el.scrollTop = 0;
      break;
    }
  }
}
"""


class SendError(Exception):
    """One chat could not be sent to."""


def find_row(page, sel, handle):
    """The chat row for `handle`, or None.

    `handle` is the key Connect stored, so it is worked out the same way Connect
    worked it out (profile link, else @name, else the name as read, with a #2 for a
    second chat of the same name). Matching on the visible name alone missed chats
    whose name Connect read from somewhere else."""
    rows = scan._read_rows(page, sel)
    for key, _row, index in scan._snapshot_indexed(rows):
        if key == handle:
            return page.locator(sel.CHAT_ROW).nth(index)
    return None


def scroll_to_top(page, sel):
    rows = page.locator(sel.CHAT_ROW)
    if rows.count():
        rows.first.evaluate(TOP_JS)
    lists = page.locator(sel.CHAT_LIST)
    if lists.count():
        lists.first.evaluate("(list) => { list.scrollTop = 0; }")
    page.wait_for_timeout(300)


# One step down: about four fifths of the visible list, so no row is jumped over
# (jumping to the end skips rows in a list that drops rows out of view).
STEP_JS = """
(row) => {
  for (let el = row.parentElement; el; el = el.parentElement) {
    if (el.scrollHeight > el.clientHeight + 4) {
      el.scrollTop += Math.max(200, Math.floor(el.clientHeight * 0.8));
      return;
    }
  }
}
"""


def scroll_step(page, sel):
    rows = page.locator(sel.CHAT_ROW)
    if rows.count():
        rows.first.evaluate(STEP_JS)
    page.wait_for_timeout(scan.SCROLL_WAIT_MS)


def last_row_text(page, sel):
    rows = page.locator(sel.CHAT_ROW)
    return rows.last.inner_text() if rows.count() else ""


def find_in_list(page, sel, handle):
    """Look from the top of the list, then scroll down a step at a time.

    TikTok can drop rows that have scrolled out of view, so a chat found earlier
    may not be on the page now; always start from the top."""
    scroll_to_top(page, sel)
    row = find_row(page, sel, handle)
    last, same = None, 0
    deadline = time.monotonic() + FIND_SECONDS
    for _ in range(FIND_ROUNDS):
        if row is not None or time.monotonic() >= deadline:
            return row
        scroll_step(page, sel)
        row = find_row(page, sel, handle)
        shown = last_row_text(page, sel)
        same = same + 1 if shown == last else 0
        last = shown
        if same >= FIND_STALL:
            break
    return row


def open_chat(page, sel, handle):
    row = find_in_list(page, sel, handle)
    if row is None:
        raise SendError("That chat is not in your TikTok inbox any more.")
    row.click()


def settled_count(page, sel, poll_ms=250, quiet_ms=1_000, max_ms=3_000):
    """Messages in the open chat, once the count has stopped changing."""
    count = page.locator(sel.MESSAGE_ITEM).count()
    quiet = waited = 0
    while quiet < quiet_ms and waited < max_ms:
        page.wait_for_timeout(poll_ms)
        waited += poll_ms
        now = page.locator(sel.MESSAGE_ITEM).count()
        quiet = quiet + poll_ms if now == count else 0
        count = now
    return count


def count_grew(page, sel, before, poll_ms=250):
    waited = 0
    while True:
        if page.locator(sel.MESSAGE_ITEM).count() > before:
            return True
        if waited >= STEP_WAIT_MS:
            return False
        page.wait_for_timeout(poll_ms)
        waited += poll_ms


def send_sticker(page, sel, box):
    before = settled_count(page, sel)
    page.click(sel.STICKER_BUTTON, timeout=STEP_WAIT_MS)
    page.click(sel.STICKER_ITEM, timeout=STEP_WAIT_MS)
    if not count_grew(page, sel, before):
        raise SendError("TikTok did not send the sticker.")


def send_emoji(page, sel, box):
    before = settled_count(page, sel)
    box.click()
    page.keyboard.insert_text(EMOJI_TEXT)
    page.keyboard.press("Enter")
    page.wait_for_timeout(1_000)
    if box.inner_text().strip() or not count_grew(page, sel, before):
        raise SendError("TikTok did not send the message.")


def handle_chat(page, sel, handle, dry_run, emoji_only=False):
    """Returns "sent", "emoji" (the fallback was used) or raises SendError.

    With `emoji_only` the flame emoji is typed as the message and no sticker is
    tried; that is "sent", because it is what was asked for."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout  # noqa: PLC0415

    open_chat(page, sel, handle)
    try:
        box = page.wait_for_selector(sel.MESSAGE_INPUT, timeout=STEP_WAIT_MS)
        if dry_run:
            if emoji_only:
                return "sent"  # the message box is there; nothing else is needed
            if page.query_selector(sel.STICKER_BUTTON) is None:
                raise SendError("The sticker button was not found.")
            return "sent"
        if emoji_only:
            send_emoji(page, sel, box)
            return "sent"
        try:
            send_sticker(page, sel, box)
            return "sent"
        except SendError, PlaywrightTimeout:
            send_emoji(page, sel, box)
            return "emoji"
    except PlaywrightTimeout as exc:
        raise SendError("The message box did not open.") from exc


def clean_handles(handles):
    """The list the page sent, or None when it is not a list of short strings."""
    if (
        not isinstance(handles, list)
        or len(handles) > MAX_HANDLES
        or not all(isinstance(h, str) and 0 < len(h) <= 200 for h in handles)
    ):
        return None
    return list(dict.fromkeys(handles))


def send_loop(page, sel, handles, dry_run, should_stop, emoji_only, out):
    """Send to each handle in turn, filling `out`. Ends early on Stop or after
    MAX_FAILS_IN_A_ROW failures in a row."""
    from playwright.sync_api import Error as PlaywrightError  # noqa: PLC0415

    in_a_row = 0
    for number, handle in enumerate(handles):
        if should_stop():
            out["problem"] = "Stopped from the Settings page."
            break
        if number:
            page.wait_for_timeout(PAUSE_MS)
        try:
            kind = handle_chat(page, sel, handle, dry_run, emoji_only)
        except SendError, PlaywrightError:
            out["failed"].append(handle)
            in_a_row += 1
            if in_a_row >= MAX_FAILS_IN_A_ROW:
                out["problem"] = (
                    f"Stopped after {in_a_row} chats in a row could not be sent. "
                    "The chats not tried are still to send."
                )
                break
        else:
            in_a_row = 0
            out["sent" if kind == "sent" else "emoji"].append(handle)


def send_chats(
    profile,
    handles,
    dry_run,
    should_stop,
    *,
    emoji_only=False,
    selectors=None,
    launcher=scan.launch,
):
    """Go through `handles`. Returns {sent, emoji, failed: [handle], problem}.

    Raises scan.ScanError (text safe to show) when the window cannot be used.
    """
    from playwright.sync_api import Error as PlaywrightError  # noqa: PLC0415
    from playwright.sync_api import sync_playwright  # noqa: PLC0415

    sel = selectors or scan.load_selectors()
    out = {"sent": [], "emoji": [], "failed": [], "problem": ""}
    with sync_playwright() as pw:
        context = launcher(pw, Path(profile))
        try:
            page = context.pages[0] if context.pages else context.new_page()
            page.set_default_timeout(STEP_TIMEOUT_MS)
            page.goto(sel.MESSAGES_URL, wait_until="domcontentloaded", timeout=45_000)
            scan.wait_for_chats(page, context, sel, should_stop, lambda phase: None)
            send_loop(page, sel, handles, dry_run, should_stop, emoji_only, out)
        except PlaywrightError as exc:
            if not (out["sent"] or out["emoji"] or out["failed"]):
                raise scan.ScanError(
                    "The browser window was closed or TikTok did not load."
                ) from exc
            # Keep what already went out, so the site can record it.
            out["problem"] = "The browser window was closed or TikTok stopped loading."
        except scan.ScanError:
            raise
        except Exception:  # noqa: BLE001 - a crash must not lose the sends so far
            traceback.print_exc()
            if not (out["sent"] or out["emoji"] or out["failed"]):
                raise
            out["problem"] = "The send stopped on an unexpected error."
        finally:
            try:
                context.close()
            except Exception:  # noqa: BLE001, S110 - closing must never raise
                pass
    return out
