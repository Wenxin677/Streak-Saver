"""Send the daily sticker from the same browser window Connect uses.

No pictures and no mouse control: the helper opens TikTok's Messages page in the
signed-in window (laptop/scan.py), clicks each chat it was given, opens the
sticker panel and sends the first sticker, the way the server connector does.
A sticker that cannot be confirmed falls back to a flame emoji, so the streak is
not lost. A dry run opens each chat and looks for the message box and the
sticker button, and sends nothing.
"""

import re
from pathlib import Path

try:
    from laptop import scan
except ImportError:  # run as `python laptop/helper.py`
    import scan

EMOJI_TEXT = "\U0001f525"
STEP_WAIT_MS = 6_000
MAX_HANDLES = 200


class SendError(Exception):
    """One chat could not be sent to."""


def find_row(page, sel, handle):
    """The chat row whose @name, name or profile link equals `handle`."""
    for row in page.query_selector_all(sel.CHAT_ROW):
        name = row.query_selector(sel.CHAT_NAME)
        at = row.query_selector(sel.CHAT_HANDLE)
        link = row.query_selector(sel.CHAT_PROFILE_LINK)
        shown = {
            (at.inner_text() if at else "").strip(),
            (name.inner_text() if name else "").strip(),
        }
        found = re.search(
            r"@([A-Za-z0-9._-]+)", (link.get_attribute("href") if link else "") or ""
        )
        if found:
            shown.add("@" + found.group(1))
        if handle in shown:
            return row
    return None


def open_chat(page, sel, handle):
    row = find_row(page, sel, handle)
    if row is None:
        scan.load_all_rows(page, sel)
        row = find_row(page, sel, handle)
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
            page.goto(sel.MESSAGES_URL, wait_until="domcontentloaded", timeout=45_000)
            scan.wait_for_chats(page, context, sel, should_stop, lambda phase: None)
            for handle in handles:
                if should_stop():
                    out["problem"] = "Stopped from the Settings page."
                    break
                try:
                    kind = handle_chat(page, sel, handle, dry_run, emoji_only)
                except SendError, PlaywrightError:
                    out["failed"].append(handle)
                else:
                    out["sent" if kind == "sent" else "emoji"].append(handle)
        except PlaywrightError as exc:
            raise scan.ScanError(
                "The browser window was closed or TikTok did not load."
            ) from exc
        finally:
            try:
                context.close()
            except Exception:  # noqa: BLE001, S110 - closing must never raise
                pass
    return out
