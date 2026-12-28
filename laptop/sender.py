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

import contextlib
import time
import traceback
from pathlib import Path
from urllib.parse import urlsplit

try:
    from laptop import scan
except ImportError:  # run as `python laptop/helper.py`
    import scan

EMOJI_TEXT = "\U0001f525"
STEP_WAIT_MS = 6_000
# After the flame left the box it counts as sent, so the new message is only
# waited for this long.
EMOJI_CONFIRM_MS = 1_000
# Times per run the Messages page is loaded again after a browser error.
MAX_RECOVERIES = 2
# Within one of those, waits between tries to load the page, so a short internet
# drop does not use the tries up at once.
RECOVERY_WAITS_MS = (5_000, 15_000, 30_000)
STOPPED = "Stopped from the Settings page."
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
# A chat never met in a pass that read the whole list can only have jumped to the
# top (a chat sent to moves there). So the extra pass for it looks at the top rows
# only: one row for every chat tried so far, plus HUNT_ROWS_MARGIN for chats that
# got a new message. A step moves about half a screen; HUNT_ROWS_PER_STEP is a
# low guess at the rows that is, so the budget errs on the long side.
HUNT_ROWS_PER_STEP = 4
HUNT_ROWS_MARGIN = 10
# After this many sticker failures in a row the rest of the run sends the flame
# emoji at once (the fallback it would reach anyway), not a sticker first.
STICKER_GIVE_UP = 2
# No single browser step may wait longer than this, so a stuck page fails the
# chat instead of hanging the run.
STEP_TIMEOUT_MS = 15_000


TIME_KEYS = ("open_ms", "pause_ms", "scroll_ms", "chat_ms", "total_ms", "passes")


def now_ms():
    return int(time.monotonic() * 1000)


def times_of(out):
    """out["times"]: whole milliseconds and counts only, no names."""
    return out.setdefault("times", {})


def add_ms(out, key, since):
    """Add the time since `since` (a now_ms() reading) to times[key]."""
    times = times_of(out)
    times[key] = times.get(key, 0) + max(0, now_ms() - since)


def hunt_steps(tried):
    """Scroll steps the extra pass for a never-met chat may take."""
    return -(-(tried + HUNT_ROWS_MARGIN) // HUNT_ROWS_PER_STEP)


# Back to the first row. The nearest scrollable parent of a row is the list.
# Returns false when the list was already at the top (nothing had to move).
TOP_JS = """
(row) => {
  let was = 0;
  let list = null;
  for (let el = row.parentElement; el; el = el.parentElement) {
    if (el.scrollHeight > el.clientHeight + 4) {
      list = el;
      was = el.scrollTop;
      break;
    }
  }
  row.scrollIntoView({ block: "start" });
  if (list) list.scrollTop = 0;
  return was > 0;
}
"""


class SendError(Exception):
    """One chat could not be sent to."""


class PageStuck(Exception):
    """MAX_FAILS_IN_A_ROW tries in a row failed: load the page again."""

    def __init__(self, problem):
        super().__init__(problem)
        self.problem = problem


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
    """Back to the first row. The list gets 300 ms to redraw only when it moved
    (a fresh page is already at the top)."""
    moved = False
    rows = page.locator(sel.CHAT_ROW)
    if rows.count():
        moved = rows.first.evaluate(TOP_JS) is not False
    lists = page.locator(sel.CHAT_LIST)
    if lists.count():
        was = lists.first.evaluate(
            "(list) => { const was = list.scrollTop; list.scrollTop = 0;"
            " return was > 0; }"
        )
        moved = moved or was is not False
    if moved:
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


def count_grew(page, sel, before, poll_ms=100, *, wait_ms=None):
    limit = STEP_WAIT_MS if wait_ms is None else wait_ms
    waited = 0
    while True:
        if page.locator(sel.MESSAGE_ITEM).count() > before:
            return True
        if waited >= limit:
            return False
        page.wait_for_timeout(poll_ms)
        waited += poll_ms


def confirmed(page, sel, before, wait_ms=None):
    """True when a new message showed; False when not, or it could not be read."""
    from playwright.sync_api import Error as PlaywrightError  # noqa: PLC0415

    try:
        return count_grew(page, sel, before, wait_ms=wait_ms)
    except PlaywrightError:
        return False


def say_unconfirmed():
    # No names: stdout goes to helper.log.
    print("Nyro could not confirm a send; counted as sent.", flush=True)


def send_sticker(page, sel, box):
    """Once the sticker may have been clicked this returns, so that it is never
    sent twice. Anything it raises means nothing was sent."""
    from playwright.sync_api import Error as PlaywrightError  # noqa: PLC0415

    before = settled_count(page, sel)
    page.click(sel.STICKER_BUTTON, timeout=STEP_WAIT_MS)
    # Every check a click makes, without clicking: a failure here sent nothing.
    page.click(sel.STICKER_ITEM, timeout=STEP_WAIT_MS, trial=True)
    try:
        page.click(sel.STICKER_ITEM, timeout=STEP_WAIT_MS)
    except PlaywrightError:
        pass  # it can fail after the click landed
    if not confirmed(page, sel, before):
        say_unconfirmed()


def left_in_box(page, box, poll_ms=100, max_ms=1_500):
    """The text still in the box, given a moment to empty. "" when the box cannot
    be read: after Enter that must never lead to sending twice."""
    from playwright.sync_api import Error as PlaywrightError  # noqa: PLC0415

    waited = 0
    try:
        while True:
            left = box.inner_text().strip()
            if not left or waited >= max_ms:
                return left
            page.wait_for_timeout(poll_ms)
            waited += poll_ms
    except PlaywrightError:
        return ""


def send_emoji(page, sel, box):
    """Raises SendError only when the message was not sent: it could not be typed,
    or it is still in the box. After Enter with an empty box it counts as sent."""
    from playwright.sync_api import Error as PlaywrightError  # noqa: PLC0415

    before = settled_count(page, sel)
    try:
        box.click()
        # A flame left by an earlier try is sent as it is, not typed again.
        if EMOJI_TEXT not in box.inner_text():
            page.keyboard.insert_text(EMOJI_TEXT)
    except PlaywrightError as exc:
        raise SendError("Could not type the message in the message box.") from exc
    try:
        page.keyboard.press("Enter")
    except PlaywrightError:
        pass  # it may have gone through: the box check below decides
    # A slow box gets the full step wait: calling it unsent too early could
    # send a second flame on the retry.
    if left_in_box(page, box, max_ms=STEP_WAIT_MS + 1_500):
        raise SendError("The message stayed in the box.")
    if not confirmed(page, sel, before, EMOJI_CONFIRM_MS):
        say_unconfirmed()


def send_in_open_chat(page, sel, dry_run, emoji_only, state=None):
    """Returns "sent", "emoji" (the fallback was used) or raises SendError.

    With `emoji_only` the flame emoji is typed as the message and no sticker is
    tried; that is "sent", because it is what was asked for. `state` (the run's
    state, optional) counts sticker failures in a row: after STICKER_GIVE_UP of
    them the emoji is sent at once, still reported as "emoji"."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout  # noqa: PLC0415

    try:
        box = page.wait_for_selector(sel.MESSAGE_INPUT, timeout=STEP_WAIT_MS)
    except PlaywrightTimeout as exc:
        raise SendError("The message box did not open.") from exc
    if dry_run:
        if emoji_only:
            return "sent"  # the message box is there; nothing else is needed
        if page.query_selector(sel.STICKER_BUTTON) is None:
            raise SendError("The sticker button was not found.")
        return "sent"
    if emoji_only:
        send_emoji(page, sel, box)
        return "sent"
    if state is not None and state.get("sticker_fails", 0) >= STICKER_GIVE_UP:
        send_emoji(page, sel, box)
        return "emoji"
    try:
        send_sticker(page, sel, box)
    except PlaywrightTimeout:
        if state is not None:
            state["sticker_fails"] = state.get("sticker_fails", 0) + 1
        send_emoji(page, sel, box)
        return "emoji"
    if state is not None:
        state["sticker_fails"] = 0
    return "sent"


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
    # A row with a profile link or @name is keyed by that, not by its name, so it
    # is not waited for; only name-keyed rows are (see name_only).
    rows, settled = scan._read_settled(
        page, sel, state["patient"], name_free=lambda row: not name_only(row)
    )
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


def sweep(
    page, sel, wanted, dry_run, should_stop, emoji_only, out, state, max_steps=None
):
    """One pass from the top of the inbox to the bottom.

    Reads the rows on screen; a row whose key is in `wanted` is sent to and taken
    out of `wanted`, anything else is scrolled past. Ends when `wanted` is empty,
    at the end of the list, after `max_steps` scroll steps (when given), on Stop,
    or when `out["problem"]` is set. After MAX_FAILS_IN_A_ROW failures in a row
    it raises PageStuck when `state["can_reload"]`, else sets that problem.
    `state` is {"in_a_row": failures in a row, "streak": the chats they were,
    "tried": chats tried, "patient": wait for names, "who": picture of each
    name-only chat, "retried": chats that failed once, "pause": wait before the
    next read}.

    The pause between chats comes before the rows are read, so the row that is
    clicked is the row that was read (a message arriving during a pause could
    move the rows). A chat that fails once is put back into `wanted` and tried
    again after the next pause, while its row is still on screen."""
    from playwright.sync_api import Error as PlaywrightError  # noqa: PLC0415

    times = times_of(out)
    times["passes"] = times.get("passes", 0) + 1
    times.setdefault("pause_ms", 0)
    times.setdefault("scroll_ms", 0)
    scroll_to_top(page, sel)
    state["ended"] = False
    limit = FIND_ROUNDS if max_steps is None else min(FIND_ROUNDS, max_steps)
    last, same, scrolls = None, 0, 0
    while wanted and not out["problem"]:
        if state["pause"]:
            began = now_ms()
            page.wait_for_timeout(PAUSE_MS)
            add_ms(out, "pause_ms", began)
            state["pause"] = False
        if should_stop():
            out["problem"] = STOPPED
            return
        hits = wanted_on_screen(page, sel, wanted, state)
        if hits:
            key, index = hits[0]
            wanted.discard(key)
            state["met"].add(key)
            state["tried"] += 1
            state["pause"] = True
            began = now_ms()
            # Why the try failed, in fixed words only: never a chat's name, page
            # text or the exception's message.
            why, clicked = "", False
            try:
                page.locator(sel.CHAT_ROW).nth(index).click()
                clicked = True
                kind = send_in_open_chat(page, sel, dry_run, emoji_only, state)
            except SendError as exc:
                why = str(exc)
            except PlaywrightError as exc:
                why = (
                    f"The browser could not finish a step ({type(exc).__name__})."
                    if clicked
                    else "The chat could not be clicked."
                )
            if why:
                print(f"Nyro send try failed: {why}", flush=True)
                if key in state["retried"]:
                    out["failed"].append(key)
                else:  # a slow page can fail once: try again after the pause
                    state["retried"].add(key)
                    wanted.add(key)
                state["in_a_row"] += 1
                state["streak"].add(key)
                if state["in_a_row"] >= MAX_FAILS_IN_A_ROW:
                    problem = (
                        f"Stopped after {state['in_a_row']} tries in a row failed. "
                        f"Last problem: {why} "
                        "The chats not tried are still to send."
                    )
                    if state["can_reload"]:
                        raise PageStuck(problem)
                    out["problem"] = problem
            else:
                state["chat_ms"].append(max(0, now_ms() - began))
                state["in_a_row"] = 0
                state["streak"].clear()
                out["sent" if kind == "sent" else "emoji"].append(key)
            last, same = None, 0
            continue  # read again from here: a sent chat may have moved up
        if scrolls >= limit:
            return
        began = now_ms()
        step = scroll_step(page, sel)
        add_ms(out, "scroll_ms", began)
        at_end = not isinstance(step, dict) or bool(step.get("end", True))
        scrolls += 1
        shown = last_row_text(page, sel)
        same = same + 1 if shown == last else 0
        last = shown
        if same >= FIND_STALL:
            # Only a stall at the list's real end counts as having read it all.
            state["ended"] = at_end
            return


def new_state(chats=None):
    """`chats` (optional) is the list that collects each sent chat's time in ms."""
    return {
        "chat_ms": [] if chats is None else chats,
        "in_a_row": 0,
        "streak": set(),
        "can_reload": False,
        "tried": 0,
        "patient": True,
        "who": {},
        "retried": set(),
        "pause": False,
        "shared": set(),
        "met": set(),
        "ended": False,
        "hunted": set(),
        "sticker_fails": 0,
    }


def send_loop(
    page,
    sel,
    handles,
    dry_run,
    should_stop,
    emoji_only,
    out,
    *,
    reload=None,
    recover=None,
):
    """Send to every handle (see `pass_down`) and record out["times"]["chat_ms"],
    the median time from a chat's click to its send being confirmed (0 if none),
    also when the run stops early or ends with a problem."""
    chats = []
    try:
        pass_down(
            page,
            sel,
            handles,
            dry_run,
            should_stop,
            emoji_only,
            out,
            chats,
            reload,
            recover,
        )
    finally:
        ordered = sorted(chats)
        mid = len(ordered) // 2
        median = 0
        if ordered:
            median = (
                ordered[mid]
                if len(ordered) % 2
                else (ordered[mid - 1] + ordered[mid]) // 2
            )
        times_of(out)["chat_ms"] = int(median)


def pass_down(
    page, sel, handles, dry_run, should_stop, emoji_only, out, chats, reload, recover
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
    to. A stop or problem during that sweep reports no chat as missing.

    When a sweep hits a browser error, `recover()` (when given) returns a freshly
    loaded Messages page, or None to let the error end the run. The sweep then
    starts again from the top with the same `wanted` and state, so a chat that
    was sent to (or may have been) is not sent to again. The first time
    MAX_FAILS_IN_A_ROW tries in a row fail, `recover()` loads the page the same
    way and the chats of those tries (nothing was sent to them) are tried
    again; the second time the run ends."""
    from playwright.sync_api import Error as PlaywrightError  # noqa: PLC0415

    wanted = set(handles)
    state = new_state(chats)
    state["can_reload"] = recover is not None
    reloaded = False  # a page is loaded for failures in a row once per run
    lost = set()  # not met in sweeps that reached the real end of the list

    def swept(looking, state, max_steps=None):
        nonlocal page, reloaded
        while True:
            try:
                sweep(
                    page,
                    sel,
                    looking,
                    dry_run,
                    should_stop,
                    emoji_only,
                    out,
                    state,
                    max_steps=max_steps,
                )
                return
            except (PlaywrightError, PageStuck) as exc:
                stuck = isinstance(exc, PageStuck)
                fresh = None if recover is None or should_stop() else recover()
                if fresh is None:
                    if should_stop():
                        out["problem"] = STOPPED
                    elif stuck:
                        out["problem"] = exc.problem
                    else:
                        raise
                    return
                page = fresh
                if stuck:
                    reloaded = True
                    state["can_reload"] = False
                    again_to_try = state["streak"]
                    out["failed"][:] = [
                        h for h in out["failed"] if h not in again_to_try
                    ]
                    looking |= again_to_try
                    state["retried"] -= again_to_try
                    again_to_try.clear()
                    state["in_a_row"] = 0
                print("Nyro reloaded TikTok after a browser problem.", flush=True)

    for _ in range(MAX_PASSES):
        tried = state["tried"]
        # Only never-met chats left: they can only be at the top, so look there.
        hunting = bool(wanted) and wanted <= state["hunted"]
        swept(wanted, state, hunt_steps(tried) if hunting else None)
        if out["problem"]:
            # failed once, and the run ended before they could be tried again
            out["failed"].extend(
                h for h in handles if h in lost or (h in wanted and h in state["met"])
            )
            return
        if hunting:
            # Looked at the top rows; whatever is still wanted is lost (it is
            # "missing" only if it was never met, see below).
            lost |= wanted
            wanted = set()
        elif state["ended"]:
            # The whole list was read and these chats are not in it. A chat may
            # have jumped to the top while the sweep was sending lower down, so a
            # never-met chat, or one that failed once and then moved out of sight,
            # gets one more look at the top rows, and only if this pass tried
            # something. After that it is lost (missing if never met).
            sent_now = state["tried"] != tried
            keep = set()
            for h in wanted:
                unseen = h not in state["met"] or h in state["retried"]
                if sent_now and unseen and h not in state["hunted"]:
                    state["hunted"].add(h)
                    keep.add(h)
                else:
                    lost.add(h)
            wanted = keep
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
            again = new_state(chats)
            again["can_reload"] = recover is not None and not reloaded
            looking = set(gone)
            swept(looking, again)
            state["met"] |= again["met"]
            wanted -= again["met"]
            lost -= again["met"]
            # found, but its send failed once and the sweep ended before a retry
            wanted |= looking & again["met"]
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


def pause_unless(should_stop, wait_ms, step_ms=500):
    """Wait `wait_ms`, ending early on Stop. Not through the page: it may be dead."""
    for _ in range(0, wait_ms, step_ms):
        if should_stop():
            return
        time.sleep(step_ms / 1000)


def send_on_page(
    page,
    context,
    sel,
    handles,
    dry_run,
    should_stop,
    *,
    emoji_only=False,
    background=False,
    out,
    navigate=True,
    on_new_page=None,
):
    """Send to `handles` on a page that is open in a signed-in window.

    Fills and returns `out`. With `navigate` false the page is already on the
    Messages page: it is scrolled to the top instead of loaded again. The caller
    owns the window and closes it. A crashed tab is replaced by a new one in the
    same window, and `on_new_page(page)` (when given) is told. Raises
    scan.ScanError (text safe to show)."""
    from playwright.sync_api import Error as PlaywrightError  # noqa: PLC0415

    started = now_ms()

    def say(phase):
        # Chats slow to show is not a sign-out; only a missing login is.
        if background and phase == "login" and not scan._signed_in(context, sel):
            raise scan.SignInNeeded(SIGN_IN_AGAIN)

    def load():
        page.goto(sel.MESSAGES_URL, wait_until="domcontentloaded", timeout=45_000)
        scan.wait_for_chats(page, context, sel, should_stop, say)

    recoveries = 0

    def recover():
        """The Messages page loaded again, or None when the run has to end."""
        nonlocal page, recoveries
        # A closed tab or window is the owner's doing: it is never reopened.
        if recoveries >= MAX_RECOVERIES:
            return None
        recoveries += 1
        for wait_ms in (0, *RECOVERY_WAITS_MS):
            pause_unless(should_stop, wait_ms)
            if page.is_closed() or should_stop():
                break
            try:
                try:
                    load()
                except PlaywrightError:
                    # A crashed tab cannot load again: take a new one.
                    fresh = context.new_page()  # raises when the window is gone
                    with contextlib.suppress(PlaywrightError):
                        page.close()
                    page = fresh
                    page.set_default_timeout(STEP_TIMEOUT_MS)
                    if on_new_page is not None:
                        on_new_page(page)
                    load()
                return page
            except scan.SignInNeeded:
                raise
            except PlaywrightError, scan.ScanError:
                pass  # try again after the next wait
        return None

    try:
        page.set_default_timeout(STEP_TIMEOUT_MS)
        opened = now_ms()
        if navigate:
            load()
        else:
            scroll_to_top(page, sel)
        add_ms(out, "open_ms", opened)
        send_loop(
            page,
            sel,
            handles,
            dry_run,
            should_stop,
            emoji_only,
            out,
            reload=load,
            recover=recover,
        )
    except PlaywrightError as exc:
        if not (out["sent"] or out["emoji"] or out["failed"]):
            raise scan.ScanError(
                "The browser window was closed or TikTok did not load."
            ) from exc
        # Keep what already went out, so the site can record it.
        out["problem"] = "The browser window was closed or TikTok stopped loading."
    except scan.SignInNeeded as exc:
        if not (out["sent"] or out["emoji"] or out["failed"]):
            raise
        out["problem"], out["problem_kind"] = str(exc), "signin"
    except scan.ScanError:
        raise
    except Exception:  # noqa: BLE001 - a crash must not lose the sends so far
        traceback.print_exc()
        if not (out["sent"] or out["emoji"] or out["failed"]):
            raise
        out["problem"] = "The send stopped on an unexpected error."
    finally:
        times = times_of(out)
        times["total_ms"] = max(0, now_ms() - started)
        for key in TIME_KEYS:
            times.setdefault(key, 0)
    return out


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

        try:
            page = context.pages[0] if context.pages else context.new_page()
            send_on_page(
                page,
                context,
                sel,
                handles,
                dry_run,
                should_stop,
                emoji_only=emoji_only,
                background=background,
                out=out,
            )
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
