"""Send the daily sticker from the same browser window Connect uses.

No pictures and no mouse control: the helper opens TikTok's Messages page in the
signed-in window (laptop/scan.py) and reads the chat list once, from the top to
the bottom. Every chat it meets that is in the list it was given gets the message
(a sticker, or the flame emoji); it stops as soon as the whole list is done, so it
never searches the inbox again for each chat.
A sticker that cannot be confirmed falls back to a flame emoji, so the streak is
not lost. A dry run opens each chat and looks for the message box and the
sticker button, and sends nothing.
"""

import traceback
from pathlib import Path
from urllib.parse import urlsplit

try:
    from laptop import scan
except ImportError:  # run as `python laptop/helper.py`
    import scan

EMOJI_TEXT = "\U0001f525"
STEP_WAIT_MS = 6_000
MAX_HANDLES = 200
# A pause between chats, so a long list is not sent as one burst.
PAUSE_MS = 1_500
# A scroll step that moved the list and is not at its end waits only this long
# (names are still waited for by scan._read_settled). At the end of the list the
# full scan.SCROLL_WAIT_MS stays, so lazy loading can add more chats.
SHORT_SCROLL_WAIT_MS = 400
# The run ends early after this many chats in a row fail: the window is gone,
# TikTok is refusing sends, or the list cannot be read. The chats not tried are
# not marked failed, so the next Send now still offers them.
MAX_FAILS_IN_A_ROW = 5
# One pass down the inbox: give up after this many scrolls, or after FIND_STALL
# scrolls in a row that show the same last row (the end of the list).
FIND_ROUNDS = 200
FIND_STALL = 4
# Sending moves a chat to the top of TikTok's list, so rows can shift. When chats
# are still missing after a pass that sent something, go down once more, at most
# this many passes in all. A chat that failed is tried once more on a later pass.
MAX_PASSES = 3
# No single browser step may wait longer than this, so a stuck page fails the
# chat instead of hanging the run.
STEP_TIMEOUT_MS = 15_000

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


# One step down: about half of the visible list, so every row is on screen for two
# reads and none is jumped over (jumping to the end skips rows in a list that drops
# rows out of view).
STEP_JS = """
(row) => {
  for (let el = row.parentElement; el; el = el.parentElement) {
    if (el.scrollHeight > el.clientHeight + 4) {
      const before = el.scrollTop;
      el.scrollTop += Math.max(100, Math.floor(el.clientHeight * 0.5));
      return {
        moved: el.scrollTop !== before,
        end: el.scrollTop + el.clientHeight >= el.scrollHeight - 4,
      };
    }
  }
  return { moved: false, end: true };
}
"""


def scroll_step(page, sel):
    """One step down. Returns {"moved": bool, "end": bool}: whether the list
    moved and whether it is now at its end (also true with nothing to scroll)."""
    rows = page.locator(sel.CHAT_ROW)
    result = rows.first.evaluate(STEP_JS) if rows.count() else None
    if not isinstance(result, dict):
        result = {"moved": False, "end": True}
    quick = result.get("moved") and not result.get("end")
    page.wait_for_timeout(SHORT_SCROLL_WAIT_MS if quick else scan.SCROLL_WAIT_MS)
    return result


def last_row_text(page, sel):
    rows = page.locator(sel.CHAT_ROW)
    return rows.last.inner_text() if rows.count() else ""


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
    if not count_grew(page, sel, before) or box.inner_text().strip():
        raise SendError("TikTok did not send the message.")


def send_in_open_chat(page, sel, dry_run, emoji_only):
    """Returns "sent", "emoji" (the fallback was used) or raises SendError.

    With `emoji_only` the flame emoji is typed as the message and no sticker is
    tried; that is "sent", because it is what was asked for."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout  # noqa: PLC0415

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


def handle_chat(page, sel, handle, dry_run, emoji_only=False):
    """Send to one chat that is on screen now (no scrolling)."""
    row = find_row(page, sel, handle)
    if row is None:
        raise SendError("That chat is not in your TikTok inbox any more.")
    row.click()
    return send_in_open_chat(page, sel, dry_run, emoji_only)


def clean_handles(handles):
    """The list the page sent, or None when it is not a list of short strings."""
    if (
        not isinstance(handles, list)
        or len(handles) > MAX_HANDLES
        or not all(isinstance(h, str) and 0 < len(h) <= 200 for h in handles)
    ):
        return None
    return list(dict.fromkeys(handles))


def name_only(row):
    """A chat Connect could only key by its name (no profile link or @name)."""
    return not (row.get("link") or row.get("handle"))


def picture(url):
    """A chat's picture, the same however TikTok links to it.

    TikTok signs picture links (the query changes), serves them from several
    hosts and in several sizes (the part after "~"), and draws the list again
    after a send, so one chat's link can change mid-run. The file path up to
    "~" stays the same."""
    if not url:
        return ""
    return urlsplit(url).path.split("~", 1)[0] or url


def same_name(key):
    """The name a key was made from: "Ann#2" -> "Ann"; other keys as they are."""
    base, sep, n = key.rpartition("#")
    return base if sep and base and n.isdigit() else key


def wanted_on_screen(page, sel, wanted, state):
    """[(key, row index)] for the rows on screen whose key is still to send.

    Rows draw their last message before their name, so the read waits for names
    (as Connect does) or a chat read too early would have the wrong key and be
    scrolled past. A page whose names never load is waited for only once.

    Chats with the same name and no link are keyed "name", "name#2" by their order
    on the page, but a chat that was sent to moves to the top and the numbers
    change under the rest. So the first time such a key is seen, the chat's
    picture is remembered, and from then on the chat is found by its picture. Two
    chats with the same picture (or none) are still told apart by order. Only
    names that more than one chat has are matched by picture: a chat with a name
    of its own is found by its name, even if its picture changed."""
    rows, settled = scan._read_settled(page, sel, state["patient"])
    state["patient"] = state["patient"] and settled
    snapshot = scan._snapshot_indexed(rows)
    who = state["who"]
    shared = state["shared"]
    for key, row, _ in snapshot:
        if not name_only(row):
            continue
        if same_name(key) != key:
            shared.add(same_name(key))
        avatar = picture(row.get("avatar"))
        if avatar and key not in who:
            who[key] = avatar
    counts = {}
    for avatar in who.values():
        counts[avatar] = counts.get(avatar, 0) + 1
    owner = {a: k for k, a in who.items() if counts[a] == 1}
    hits = []
    for key, row, index in snapshot:
        if name_only(row) and same_name(key) in shared:
            mine = owner.get(picture(row.get("avatar")))
            if mine and same_name(mine) == same_name(key):
                key = mine
            elif key in who and counts[who[key]] == 1:
                continue  # that key belongs to a chat with another picture
        if key in wanted:
            hits.append((key, index))
    return hits


def sweep(page, sel, wanted, dry_run, should_stop, emoji_only, out, state):
    """One pass from the top of the inbox to the bottom.

    Reads the rows on screen; a row whose key is in `wanted` is sent to and taken
    out of `wanted`, anything else is scrolled past. Ends when `wanted` is empty,
    at the end of the list, on Stop, or when `out["problem"]` is set. `state` is
    {"in_a_row": failures in a row, "tried": chats tried, "patient": wait for
    names, "who": picture of each name-only chat, "retried" / "later": chats
    that failed once / to try again}."""
    from playwright.sync_api import Error as PlaywrightError  # noqa: PLC0415

    scroll_to_top(page, sel)
    state["ended"] = False
    last, same, scrolls = None, 0, 0
    while wanted and not out["problem"]:
        if should_stop():
            out["problem"] = "Stopped from the Settings page."
            return
        hits = wanted_on_screen(page, sel, wanted, state)
        if hits:
            key, index = hits[0]
            wanted.discard(key)
            state["met"].add(key)
            if state["tried"]:
                page.wait_for_timeout(PAUSE_MS)
            state["tried"] += 1
            try:
                page.locator(sel.CHAT_ROW).nth(index).click()
                kind = send_in_open_chat(page, sel, dry_run, emoji_only)
            except SendError, PlaywrightError:
                if key in state["retried"]:
                    out["failed"].append(key)
                else:  # a slow page can fail once: try again on the next pass
                    state["retried"].add(key)
                    state["later"].add(key)
                state["in_a_row"] += 1
                if state["in_a_row"] >= MAX_FAILS_IN_A_ROW:
                    out["problem"] = (
                        f"Stopped after {state['in_a_row']} chats in a row could "
                        "not be sent. The chats not tried are still to send."
                    )
            else:
                state["in_a_row"] = 0
                out["sent" if kind == "sent" else "emoji"].append(key)
            last, same = None, 0
            continue  # read again from here: a sent chat may have moved up
        if scrolls >= FIND_ROUNDS:
            return
        step = scroll_step(page, sel)
        at_end = not isinstance(step, dict) or bool(step.get("end", True))
        scrolls += 1
        shown = last_row_text(page, sel)
        same = same + 1 if shown == last else 0
        last = shown
        if same >= FIND_STALL:
            # Only a stall at the list's real end counts as having read it all.
            state["ended"] = at_end
            return


def new_state():
    return {
        "in_a_row": 0,
        "tried": 0,
        "patient": True,
        "who": {},
        "retried": set(),
        "later": set(),
        "shared": set(),
        "met": set(),
        "ended": False,
        "hunted": set(),
    }


def send_loop(
    page, sel, handles, dry_run, should_stop, emoji_only, out, *, reload=None
):
    """Send to every handle in one pass down the inbox, filling `out`.

    The chats are not looked up one by one: the inbox is read from the top and a
    chat is sent to the moment it is met, so the cost is one trip down the list,
    not one per chat. Ends early on Stop, after MAX_FAILS_IN_A_ROW failures in a
    row, or when the list ends. Chats never met are reported as failed (they are
    not in the inbox) and, once a pass has read the list to its real end (two
    passes if something else was sent, as a chat can jump to the top), also in
    out["missing"] (a subset of "failed"); chats not tried because the run
    stopped are left out.

    Before chats are given up as missing, `reload()` (when given) reloads the
    Messages page and one more full sweep looks for them; those found are sent
    to. A stop or problem during that sweep reports no chat as missing."""
    from playwright.sync_api import Error as PlaywrightError  # noqa: PLC0415

    wanted = set(handles)
    state = new_state()
    lost = set()  # not met in sweeps that reached the real end of the list
    for _ in range(MAX_PASSES):
        tried = state["tried"]
        sweep(page, sel, wanted, dry_run, should_stop, emoji_only, out, state)
        retry, state["later"] = state["later"], set()
        if out["problem"]:
            # failed once, and the run ended before they could be tried again
            out["failed"].extend(h for h in handles if h in retry or h in lost)
            return
        if state["ended"]:
            # The whole list was read and these chats are not in it. A chat may
            # have jumped to the top while the sweep was sending lower down, so a
            # never-met chat gets exactly one more pass, and only if this pass
            # sent something. After that it is lost (missing).
            sent_now = state["tried"] != tried
            keep = set()
            for h in wanted:
                if sent_now and h not in state["met"] and h not in state["hunted"]:
                    state["hunted"].add(h)
                    keep.add(h)
                else:
                    lost.add(h)
            wanted = keep | retry
        else:
            wanted |= retry
        if not wanted or state["tried"] == tried:
            break
    gone = {h for h in lost if h not in state["met"]}
    if gone and not out["problem"] and not should_stop():
        ready = True
        if reload is not None:
            try:
                reload()
            except PlaywrightError, scan.ScanError:
                ready = False  # the page would not reload: keep what we know
        if ready:
            again = new_state()
            looking = set(gone)
            sweep(page, sel, looking, dry_run, should_stop, emoji_only, out, again)
            state["met"] |= again["met"]
            wanted -= again["met"]
            wanted |= again["later"]  # found, but the send failed
            lost -= again["met"]
            if looking and (out["problem"] or not again["ended"]):
                # not a full look: these are failed, but not known to be missing
                wanted |= looking
                lost -= looking
            if out["problem"]:
                out["failed"].extend(h for h in handles if h in wanted or h in lost)
                return
    out["failed"].extend(h for h in handles if h in wanted or h in lost)
    out.setdefault("missing", [])
    out["missing"].extend(h for h in handles if h in lost and h not in state["met"])


SIGN_IN_AGAIN = (
    "TikTok wants you to sign in again. Press Connect on the Settings page, "
    "sign in in the window that opens, then send again."
)


def send_chats(
    profile,
    handles,
    dry_run,
    should_stop,
    *,
    emoji_only=False,
    background=False,
    selectors=None,
    launcher=scan.launch,
    out=None,
):
    """Go through `handles`. Returns {sent, emoji, failed, missing: [handle], problem}.

    A caller that passes its own `out` (the same keys) can read it while the
    run goes on, to show how many chats are done.

    The window closes as soon as every chat in `handles` is done (or the run
    ends early). With `background` it opens off the screen; nobody can sign in
    there, so a signed-out window ends the run at once with SIGN_IN_AGAIN.
    Raises scan.ScanError (text safe to show) when the window cannot be used.
    """
    from playwright.sync_api import Error as PlaywrightError  # noqa: PLC0415
    from playwright.sync_api import sync_playwright  # noqa: PLC0415

    sel = selectors or scan.load_selectors()
    if out is None:
        out = {"sent": [], "emoji": [], "failed": [], "missing": [], "problem": ""}
    with sync_playwright() as pw:
        context = launcher(pw, Path(profile), background=background)

        def say(phase):
            # Chats slow to show is not a sign-out; only a missing login is.
            if background and phase == "login" and not scan._signed_in(context, sel):
                raise scan.ScanError(SIGN_IN_AGAIN)

        try:
            page = context.pages[0] if context.pages else context.new_page()
            page.set_default_timeout(STEP_TIMEOUT_MS)
            page.goto(sel.MESSAGES_URL, wait_until="domcontentloaded", timeout=45_000)
            scan.wait_for_chats(page, context, sel, should_stop, say)

            def reload():
                page.goto(
                    sel.MESSAGES_URL, wait_until="domcontentloaded", timeout=45_000
                )
                scan.wait_for_chats(page, context, sel, should_stop, say)

            send_loop(
                page, sel, handles, dry_run, should_stop, emoji_only, out, reload=reload
            )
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
