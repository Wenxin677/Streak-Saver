"""Read the TikTok chat list in a browser window on this laptop.

The Settings page's Connect button asks the helper to run this. It opens a real
browser window on TikTok's Messages page. The first time, you sign in in that
window; the window keeps its own login in a folder on this laptop, so later
scans need no sign-in. It scrolls the chat list to the end, reads every chat's
name, @name, last message and profile picture link, closes the window and hands
the list to the page.

Nothing here sends a message, and no password or cookie ever leaves the laptop:
the page only gets the chat list.

TikTok's web page does not show streak flames, so this does not look for them;
the site asks you which chats have one.
"""

import importlib.util
import os
import re
import time
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
MAX_CHATS = 1000
# Quick read: how many stored chats and streak handles the site sends, how many
# unchanged chats in a row end the read, and how far past the stored top it looks.
QUICK_TOP = 50
QUICK_STREAKS = 200
QUICK_RUN = 10
QUICK_MAX_AHEAD = 40
# The list loads more chats as it is scrolled. Stop once nothing new has been
# found for STALL_ROUNDS * SCROLL_WAIT_MS of real time (about 12 s), or after
# MAX_ROUNDS rounds in all. It is time, not a count of rounds, because a round
# can end early on a change that is not a new chat. Rounds that find nothing also
# nudge the list (see SCROLL_ROWS).
STALL_ROUNDS = 5
MAX_ROUNDS = 600
# The end can be called sooner (after FAST_END_ROUNDS quiet rounds and FAST_END_S
# seconds) when the page itself shows it: the list is scrolled to its bottom, its
# height did not change since the last round, and TikTok has no data request in
# flight. Anything less certain (no scrollable list, a request still pending)
# keeps the slower rule above.
FAST_END_ROUNDS = 2
FAST_END_S = 4.0
# The most a scroll step waits for the list to change; it moves on the moment the
# rows change, checking every POLL_MS.
SCROLL_WAIT_MS = 2500
POLL_MS = 50
# Rows draw their last message before their name and picture. Before rows are
# kept, wait until every row on screen has its name, up to SETTLE_TRIES waits
# (8 s in all), checking every SETTLE_WAIT_MS.
SETTLE_WAIT_MS = 100
SETTLE_TRIES = 80
# How long to wait for the owner to sign in, and for the page to load.
LOGIN_WAIT = 300
PAGE_WAIT_MS = 45_000
# Chrome from the laptop is tried first, so nothing has to be downloaded.
BROWSERS = ("chrome", "msedge", None)  # None is Playwright's own Chromium
NO_BROWSER = (
    "No browser could be opened. Install Google Chrome, or run: "
    "uv run playwright install chromium"
)


class ScanError(Exception):
    """A scan failed; the text is safe to show on the page."""


def load_selectors():
    """TikTok's page names, from the one file that holds them.

    The installed helper has it next to this file; a project folder has it under
    inbox/adapters.
    """
    for path in (
        HERE / "tiktok_selectors.py",
        HERE.parent / "inbox" / "adapters" / "selectors.py",
    ):
        if path.is_file():
            spec = importlib.util.spec_from_file_location("tiktok_selectors", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module
    raise ScanError("Nyro is missing a file. Run the setup again.")


def chat_key(link, at, name):
    """The key of a chat: its profile link, else its @name, else its name."""
    return (f"@{link}" if link else at or name)[:200]


def _avatar(value):
    """The picture link as read, only if it is an https link (the site checks the
    host again); anything else becomes ""."""
    ok = isinstance(value, str) and value.startswith("https://") and len(value) <= 1000
    return value if ok else ""


# TikTok's permanent number for a contact. The Messages page loads its data as
# JSON; wherever an object there holds both an @name and a number, the pair is
# kept. These key names are a best guess, not checked against the live page: run
# a scan with NYRO_SHAPE_FILE set to see the shape of what the page really loads.
NAME_KEYS = ("unique_id", "uniqueId")
UID_KEYS = ("uid", "user_id", "userId")
UID = re.compile(r"[0-9]{5,25}")
MAX_DEPTH = 12
MAX_JSON = 3_000_000


def ids_from_payload(obj, found=None, depth=0):
    """{@name in lower case, without the @: number} for every object in a JSON
    value that holds both. The first number seen for a name wins."""
    found = {} if found is None else found
    if depth > MAX_DEPTH:
        return found
    if isinstance(obj, dict):
        name = next(
            (obj[k] for k in NAME_KEYS if isinstance(obj.get(k), str) and obj[k]), ""
        )
        uid = next(
            (
                str(obj[k])
                for k in UID_KEYS
                if isinstance(obj.get(k), str | int)
                and not isinstance(obj.get(k), bool)
                and UID.fullmatch(str(obj[k]))
            ),
            "",
        )
        if name and uid:
            found.setdefault(name.lstrip("@").lower(), uid)
        children = obj.values()
    elif isinstance(obj, list):
        children = obj
    else:
        return found
    for child in children:
        ids_from_payload(child, found, depth + 1)
    return found


def shape_lines(obj, path="", out=None, depth=0):
    """The key names and value kinds of a JSON value, never the values, so the
    result is safe to share: "data.users[].uid:digits"."""
    out = set() if out is None else out
    if depth > MAX_DEPTH:
        return out
    if isinstance(obj, dict):
        for key, value in obj.items():
            shape_lines(value, f"{path}.{key}" if path else str(key), out, depth + 1)
    elif isinstance(obj, list):
        for item in obj[:50]:
            shape_lines(item, f"{path}[]", out, depth + 1)
    else:
        if isinstance(obj, bool):
            kind = "bool"
        elif isinstance(obj, int | float):
            kind = "number"
        elif isinstance(obj, str):
            kind = "digits" if obj.isdigit() else "text" if obj else "empty"
        else:
            kind = "null"
        out.add(f"{path}:{kind}")
    return out


class IdCollector:
    """Listens to the page's JSON answers while a scan runs."""

    def __init__(self, shapes=False):
        self.ids = {}
        self.shapes = {} if shapes else None

    def on_response(self, response):
        try:
            headers = response.headers
            host = urlsplit(response.url).hostname or ""
            if "tiktok" not in host or "json" not in headers.get("content-type", ""):
                return
            if int(headers.get("content-length", "0") or 0) > MAX_JSON:
                return
            body = response.json()
        except Exception:  # noqa: BLE001 - a page answer we cannot read is skipped
            return
        ids_from_payload(body, self.ids)
        if self.shapes is not None:
            endpoint = re.sub(r"\d+", "N", urlsplit(response.url).path)
            self.shapes.setdefault(endpoint, set()).update(shape_lines(body))

    def write_shapes(self, path):
        """Save the shapes to `path` (owner-only), one endpoint at a time."""
        lines = []
        for endpoint in sorted(self.shapes or {}):
            lines.append(f"# {endpoint}")
            lines.extend(sorted(self.shapes[endpoint]))
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")


INVISIBLE = re.compile(r"[​-‏⁠﻿]")
ACTIVITY = re.compile(
    r"^(you\s+)?(sent|shared|replied|reacted|liked|forwarded)\b"
    r"|^\S+\s+(sent|shared|replied to|reacted to)\s+(a|an|you|your|the)\b",
    re.I,
)
# A lone placeholder for a media message. Only a row with no link or @name is
# dropped for it, so a contact really named "Video" who has a link is kept.
MEDIA_WORD = re.compile(r"^\[?(sticker|video|photo|image|gif|voice message)\]?$", re.I)


# TikTok's own placeholder for a message it cannot show. It is never a name; a
# chat whose only readable text is this has no name or @name to read.
SYSTEM_TEXT = re.compile(
    r"this message type isn.t supported|download tiktok app"
    r"|message request accepted|you can start chatting",
    re.I,
)
UNNAMED = "Unnamed chat"
# Key prefix of a chat named only by symbols; inbox/services.py keeps these.
SYMBOL_KEY = "~"


def unnamed(row):
    """A chat with no profile link or @name whose name could not be read: the name
    is TikTok's placeholder text, or blank on a row that has a picture."""
    if row.get("link") or row.get("handle"):
        return False
    name = " ".join(INVISIBLE.sub("", row.get("name") or "").split())
    return bool(SYSTEM_TEXT.search(name)) or (not name and bool(row.get("avatar")))


def symbol_name(row):
    """A chat named only by symbols ("^.^", a lone emoji) with no link or @name:
    its name was read from the row's own name label, so it is a real name."""
    if row.get("link") or row.get("handle") or not row.get("labeled"):
        return False
    name = " ".join(INVISIBLE.sub("", row.get("name") or "").split())
    return bool(name) and not any(c.isalnum() for c in name)


def guessed(row):
    """A row with no profile link, no @name and no name label of its own: its
    name was guessed from the row's text, so it may be the last message."""
    return not (row.get("link") or row.get("handle") or row.get("labeled"))


def drops_guessed(rows):
    """Whether guessed rows are left out of this pass: only when at least one row
    is trustworthy (link, @name or name label). When none is, the name label is
    probably wrong for the whole page, so every row is kept as before."""
    return any(not guessed(r) for r in rows)


def not_a_chat(row):
    """A row with no profile link or @name whose text is an activity line ("You
    shared a video") or has no letter or digit at all (a lone emoji: a message,
    not a name) is not a chat: it is a notification or a stray message."""
    if row.get("link") or row.get("handle") or unnamed(row) or symbol_name(row):
        return False
    name = " ".join(INVISIBLE.sub("", row.get("name") or "").split())
    return (
        bool(ACTIVITY.match(name))
        or bool(MEDIA_WORD.match(name))
        or not any(c.isalnum() for c in name)
    )


def display_name(row):
    """What to call a chat on the site. A name that is blank, only invisible
    characters, an activity line ("You sent a sticker") or a copy of the last
    message was read from the wrong place, so the @name or profile link is used
    instead."""
    if unnamed(row):
        return UNNAMED
    name = " ".join(INVISIBLE.sub("", row.get("name") or "").split())[:200]
    preview = " ".join((row.get("preview") or "").split())
    if (
        name
        and not SYSTEM_TEXT.search(name)
        and name != preview
        and not ACTIVITY.match(name)
    ):
        return name
    at = (row.get("handle") or "").strip()
    link = row.get("link") or ""
    if at:
        return at[:200]
    return f"@{link}"[:200] if link else "Unknown chat"


def row_uid(row, ids):
    """TikTok's number for the row's contact, from its profile link or @name."""
    if not ids:
        return ""
    for name in (row.get("link"), (row.get("handle") or "").lstrip("@")):
        if name and name.lower() in ids:
            return ids[name.lower()]
    return ""


def chats_from_rows(rows, ids=None):
    """Rows as read from the page -> [{handle, name, preview, avatar, uid}],
    repeats dropped. `ids` maps @names to TikTok numbers (see IdCollector)."""
    chats = []
    seen = set()
    for row in rows:
        if not_a_chat(row):
            continue
        handle = row.get("key") or _row_key(row)
        if not handle or handle in seen:
            continue
        seen.add(handle)
        chats.append(
            {
                "handle": handle,
                "name": display_name(row),
                "preview": (row.get("preview") or "")[:300],
                "avatar": _avatar(row.get("avatar")),
                "uid": row_uid(row, ids),
            }
        )
    return chats


# Scrolls the box that holds the chat rows to its end. The box is the nearest
# scrollable parent of the last row, so it works when TikTok renames its classes.
# With `nudge` it first goes a little back up and, a moment later, down again: a
# list already at its end gets no scroll event from scrolling to the end again,
# so it would never load more. The pause lets the page see the move up.
SCROLL_ROWS = """
async (rows, nudge) => {
  const last = rows[rows.length - 1];
  if (!last) return;
  for (let el = last.parentElement; el; el = el.parentElement) {
    if (el.scrollHeight > el.clientHeight + 4) {
      if (nudge) {
        el.scrollTop = Math.max(0, el.scrollHeight - el.clientHeight - 400);
        await new Promise((resolve) => setTimeout(resolve, 60));
      }
      last.scrollIntoView({ block: "end" });
      el.scrollTop = el.scrollHeight;
      return;
    }
  }
  last.scrollIntoView({ block: "end" });
}
"""

SCROLL_LIST = """
async (list, nudge) => {
  if (nudge) {
    list.scrollTop = Math.max(0, list.scrollHeight - list.clientHeight - 400);
    await new Promise((resolve) => setTimeout(resolve, 60));
  }
  list.scrollTop = list.scrollHeight;
}
"""

# How many rows there are and what the last one says: it changes when the list
# loads more, and also when a virtual list swaps its rows.
ROWS_SIGNATURE = """
(rows) => rows.length + "|" + (rows.length ? rows[rows.length - 1].innerText : "")
"""


def _signature(page, sel):
    try:
        return page.locator(sel.CHAT_ROW).evaluate_all(ROWS_SIGNATURE)
    except Exception:  # noqa: BLE001 - a page that is changing: read it next time
        return None


def _wait_for_change(page, sel, before, limit_ms):
    """Wait until the rows differ from `before`, at most `limit_ms`. Returns as
    soon as they change, so a fast page is not held up by a slow page's wait."""
    waited = 0
    while waited < limit_ms:
        step = min(POLL_MS, limit_ms - waited)
        page.wait_for_timeout(step)
        waited += step
        if _signature(page, sel) != before:
            return


# [height, at the bottom] of the scrollable box that holds the rows (the nearest
# scrollable parent of the last row, as SCROLL_ROWS finds it), or null when there
# is none, so the quick end is never called for a list that does not scroll.
END_STATE = """
(rows) => {
  const last = rows[rows.length - 1];
  if (!last) return null;
  for (let el = last.parentElement; el; el = el.parentElement) {
    if (el.scrollHeight > el.clientHeight + 4) {
      return [el.scrollHeight,
              el.scrollTop + el.clientHeight >= el.scrollHeight - 4];
    }
  }
  return null;
}
"""


def _end_state(page, sel):
    try:
        got = page.locator(sel.CHAT_ROW).evaluate_all(END_STATE)
    except Exception:  # noqa: BLE001 - a page that is changing: not the end
        return None
    return tuple(got) if got else None


class InFlight:
    """Counts the page's data requests (fetch and XHR) that have not finished. A
    page that cannot report requests counts as busy, so the slow rule applies."""

    KINDS = ("xhr", "fetch")

    def __init__(self, page):
        self.page = page
        self.pending = 0
        self.ok = hasattr(page, "on") and hasattr(page, "remove_listener")
        self.events = (
            ("request", self._start),
            ("requestfinished", self._end),
            ("requestfailed", self._end),
        )
        if self.ok:
            for name, handler in self.events:
                page.on(name, handler)

    def _start(self, request):
        if request.resource_type in self.KINDS:
            self.pending += 1

    def _end(self, request):
        if request.resource_type in self.KINDS and self.pending:
            self.pending -= 1

    def idle(self):
        return self.ok and self.pending == 0

    def close(self):
        if self.ok:
            for name, handler in self.events:
                try:
                    self.page.remove_listener(name, handler)
                except Exception:  # noqa: BLE001, S110 - the page is already gone
                    pass


def _scroll_once(page, sel, nudge=False):
    before = _signature(page, sel)
    rows = page.locator(sel.CHAT_ROW)
    if rows.count():
        rows.evaluate_all(SCROLL_ROWS, nudge)
    lists = page.locator(sel.CHAT_LIST)
    if lists.count():
        lists.first.evaluate(SCROLL_LIST, nudge)
    _wheel(page, sel)
    _wait_for_change(page, sel, before, SCROLL_WAIT_MS)


def _wheel(page, sel):
    """Scroll with the mouse wheel over the chat list, like a person does: some
    lists only load more on a real wheel event, not on a script's scrollTop."""
    try:
        box = page.locator(sel.CHAT_ROW).last.bounding_box()
        if box:
            page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
            page.mouse.wheel(0, 1500)
    except Exception:  # noqa: BLE001, S110 - the script scroll above still ran
        pass


def _read_rows(page, sel):
    return page.locator(sel.CHAT_ROW).evaluate_all(
        sel.READ_ROWS,
        [
            sel.CHAT_NAME,
            sel.CHAT_HANDLE,
            sel.CHAT_PREVIEW,
            MAX_CHATS,
            sel.CHAT_PROFILE_LINK,
            getattr(sel, "CHAT_AVATAR", 'img[src^="http"]'),
            False,  # the badge is never used here; skipping it saves a DOM walk
        ],
    )


def _read_settled(page, sel, patient=True, name_free=None):
    """Read the rows, first waiting for rows that have not finished loading.

    Returns (rows, settled). Rows that never get their name are returned anyway
    after SETTLE_TRIES waits, with settled False so the caller stops waiting for
    them again (a page whose name label this file does not know).

    `name_free(row)` is true for a row whose use does not depend on its name; such
    a row is not waited for."""

    def loaded(rows):
        return all(
            r.get("ready", True) or (name_free is not None and name_free(r))
            for r in rows
        )

    rows = _read_rows(page, sel)
    if not patient:
        return rows, False
    for _ in range(SETTLE_TRIES):
        if loaded(rows):
            return rows, True
        page.wait_for_timeout(SETTLE_WAIT_MS)
        rows = _read_rows(page, sel)
    return rows, loaded(rows)


def _row_key(row):
    name = UNNAMED if unnamed(row) else (row.get("name") or "")[:200]
    if symbol_name(row):
        name = SYMBOL_KEY + name[:199]  # keeps the server from dropping it
    return chat_key(row.get("link", ""), row.get("handle", ""), name)


def load_all_rows(page, sel):
    """Scroll the chat list until it stops growing (or MAX_CHATS rows)."""
    count = page.locator(sel.CHAT_ROW).count()
    still = 0
    for _ in range(MAX_ROUNDS):
        if count >= MAX_CHATS or still >= STALL_ROUNDS:
            break
        _scroll_once(page, sel, nudge=still > 0)
        grown = page.locator(sel.CHAT_ROW).count()
        still = 0 if grown > count else still + 1
        count = grown


# What the last read saw, for the page to show: rows seen, chats kept, chats that
# shared a name with another and were kept apart, nameless rows left out, rounds
# of scrolling and why it stopped ("end", "limit", "rounds" or "quick"), whether
# it was a quick or full read, whether it stopped early (partial) and why a quick
# read became a full one (fallback).
LAST_STATS = {}


def _snapshot_indexed(rows, skip_guessed=False):
    """Rows on screen -> [(key, row, index)]. Rows with no profile link are keyed by
    name, so two chats with the same name get "name", "name#2" in page order
    instead of being merged into one. `index` is the row's place among all rows.
    With `skip_guessed`, rows whose name was guessed are left out (see
    drops_guessed); the send leaves it off so it still finds a chat stored under
    a guessed name."""
    out, count = [], {}
    drop = skip_guessed and drops_guessed(rows)
    for index, row in enumerate(rows):
        key = _row_key(row)
        if not key or not_a_chat(row) or (drop and guessed(row)):
            continue
        count[key] = count.get(key, 0) + 1
        by_name = not (row.get("link") or row.get("handle"))
        if count[key] > 1 and by_name:
            key = f"{key[:190]}#{count[key]}"
        out.append((key, row, index))
    return out


def _snapshot(rows, skip_guessed=False):
    return [(key, row) for key, row, _ in _snapshot_indexed(rows, skip_guessed)]


def _fill_in(kept, row):
    """A chat first read before its picture or name label had loaded gets them
    from a later read of the same chat. Only empty things are filled, and only
    from a row with the same key, so nothing kept is ever replaced."""
    if not kept.get("avatar") and row.get("avatar"):
        kept["avatar"] = row["avatar"]
    if not kept.get("labeled") and row.get("labeled") and row.get("name"):
        kept["name"], kept["labeled"] = row["name"], True


def _clean_text(value, limit, least=0):
    if not isinstance(value, str) or not least <= len(value) <= limit:
        raise ValueError("known was not understood.")
    return value


def clean_known(value):
    """The stored chats a quick read compares with -> {"top": [...], "streaks":
    [...]}, or None for None. Raises ValueError when it is not the right shape."""
    if value is None:
        return None
    if not isinstance(value, dict):
        raise ValueError("known was not understood.")
    top_in, streaks_in = value.get("top"), value.get("streaks")
    if not isinstance(top_in, list) or not isinstance(streaks_in, list):
        raise ValueError("known was not understood.")
    if len(top_in) > QUICK_TOP or len(streaks_in) > QUICK_STREAKS:
        raise ValueError("known was not understood.")
    top, seen = [], set()
    for item in top_in:
        if not isinstance(item, dict):
            raise ValueError("known was not understood.")
        handle = _clean_text(item.get("handle"), 200, 1)
        name = _clean_text(item.get("name"), 200)
        preview = _clean_text(item.get("preview"), 300)
        if handle not in seen:
            seen.add(handle)
            top.append({"handle": handle, "name": name, "preview": preview})
    streaks = []
    for handle in streaks_in:
        handle = _clean_text(handle, 200, 1)
        if handle not in streaks:
            streaks.append(handle)
    return {"top": top, "streaks": streaks}


def _same_chat(chat, entry):
    """Whether a read chat equals a stored one after the import's own clean-up."""

    def tidy(item):
        handle = item["handle"]
        name = (item["name"] or "").strip()[:200] or handle
        return handle, name, (item["preview"] or "").strip()[:300]

    return tidy(chat) == tidy(entry)


def quick_verdict(chats, known):
    """Whether a quick read can stop. `chats` are the chats read so far, in read
    order; `known` is clean_known's result. Returns "go" (keep reading), "stop",
    or why the read must become a full one: "unreadable", "far_off" or
    "top_missing". A run is QUICK_RUN read chats in a row that match stored chats
    in a row; the read stops once there is a run and every streak chat was read."""
    for chat in chats:
        if "#" in chat["handle"] or chat["handle"] == UNNAMED:
            return "unreadable"
    top = known["top"]
    place = {entry["handle"]: i for i, entry in enumerate(top)}
    length, last = 0, None
    first = None
    for chat in chats:
        i = place.get(chat["handle"])
        if i is None or not _same_chat(chat, top[i]):
            length, last = 0, None
            continue
        length = length + 1 if last is not None and i == last + 1 else 1
        last = i
        if length >= QUICK_RUN:
            first = i - QUICK_RUN + 1
            break
    if first is None:
        if len(chats) >= QUICK_MAX_AHEAD + QUICK_RUN:
            return "far_off"
        return "go"
    read = {chat["handle"] for chat in chats}
    if any(entry["handle"] not in read for entry in top[:first]):
        return "top_missing"
    if all(handle in read for handle in known["streaks"]):
        return "stop"
    return "go"


def quick_stop_at(chats, known):
    """How many chats a quick read would have read before it stopped: the smallest
    n for which quick_verdict(chats[:n], known) is "stop". None when a shorter
    prefix gives an oddity first, or when no prefix stops. Pure."""
    for n in range(1, len(chats) + 1):
        verdict = quick_verdict(chats[:n], known)
        if verdict == "stop":
            return n
        if verdict != "go":
            return None
    return None


def read_chats(page, sel, ids=None, found=None, known=None, quick=False):
    """Every chat on an open Messages page.

    The rows on screen are read after every scroll step and kept by chat key, so
    chats are not lost if TikTok removes rows that have scrolled out of view.
    `found(n)`, if given, is called after every round with how many chats are
    kept so far (the page's progress bar). With `known` and `quick` the read may
    stop early (see quick_verdict); anything odd turns it into a full read.
    """
    asked = quick = bool(quick and known)
    fallback = ""
    seen = {}
    still = rounds = skipped = 0
    stop = "rounds"
    patient = True
    last_new = time.monotonic()
    names_total = scroll_total = 0.0  # seconds spent so far, for the times
    names_at_new = scroll_at_new = 0.0  # the totals when the last new chat came
    flight = InFlight(page)
    height = None
    fast_end = False
    while rounds < MAX_ROUNDS:
        rounds += 1
        before = len(seen)
        began = time.monotonic()
        rows, settled = _read_settled(page, sel, patient)
        names_total += time.monotonic() - began
        patient = patient and settled
        drop = drops_guessed(rows)
        skipped = max(
            skipped,
            sum(1 for r in rows if not _row_key(r) or (drop and guessed(r))),
        )
        for key, row in _snapshot(rows, skip_guessed=True):
            if key not in seen:
                seen[key] = {**row, "key": key}
            else:
                _fill_in(seen[key], row)
        if found:
            found(len(seen))
        if len(seen) >= MAX_CHATS:
            stop = "limit"
            break
        if quick:
            verdict = "unreadable" if skipped or not patient else "go"
            if verdict == "go":
                verdict = quick_verdict(chats_from_rows(list(seen.values())), known)
            if verdict == "stop":
                stop = "quick"
                break
            if verdict != "go":
                fallback, quick = verdict, False
        if len(seen) > before:
            still = 0
            last_new = time.monotonic()
            names_at_new, scroll_at_new = names_total, scroll_total
        else:
            still += 1
        quiet = time.monotonic() - last_new
        if still >= STALL_ROUNDS and quiet >= STALL_ROUNDS * SCROLL_WAIT_MS / 1000:
            stop = "end"
            break
        began = time.monotonic()
        state = _end_state(page, sel) if still >= 1 else None
        scroll_total += time.monotonic() - began
        if (
            still >= FAST_END_ROUNDS
            and state
            and state[1]
            and state[0] == height
            and quiet >= FAST_END_S
            and flight.idle()
        ):
            stop, fast_end = "end", True
            break
        height = state[0] if state else None
        began = time.monotonic()
        _scroll_once(page, sel, nudge=still > 0)
        scroll_total += time.monotonic() - began
    flight.close()
    end_s = time.monotonic() - last_new
    chats = chats_from_rows(list(seen.values())[:MAX_CHATS], ids)
    LAST_STATS.clear()
    LAST_STATS.update(
        rows=len(seen),
        chats=len(chats),
        same_name=sum(1 for k in seen if "#" in k),
        skipped=skipped,
        ids=sum(1 for c in chats if c["uid"]),
        rounds=rounds,
        stop=stop,
        mode="quick" if asked and not fallback else "full",
        partial=stop == "quick",
        fallback=fallback,
        fast_end=fast_end,
        times={
            "names_ms": round(names_at_new * 1000),
            "scroll_ms": round(scroll_at_new * 1000),
            "end_ms": round(end_s * 1000),
        },
    )
    if known is not None and stop != "quick":
        # where a quick read would have stopped (a count, for the compare check)
        unreadable = bool(skipped) or not patient
        LAST_STATS["quick_stop_at"] = (
            None if unreadable else quick_stop_at(chats, known)
        )
    return chats


# TikTok usernames: 2 to 24 letters, digits, "_" and ".".
USERNAME = re.compile(r"[A-Za-z0-9_.]{2,24}")


def read_me(page, sel):
    """The signed-in account's own TikTok username (no "@"), or "".

    Read from the page's own navigation link, never from a chat row. The value
    comes from the page, so it is checked again here. A selectors file without
    READ_ME, a page without the link, or any error gives "": the site then
    leaves the account's name alone."""
    script = getattr(sel, "READ_ME", None)
    if not script:
        return ""
    try:
        value = page.evaluate(
            script, [getattr(sel, "OWN_PROFILE_LINK", ""), sel.CHAT_ROW]
        )
    except Exception:  # noqa: BLE001 - the name is optional
        return ""
    return value if isinstance(value, str) and USERNAME.fullmatch(value) else ""


# A background window is a normal (not headless) browser window placed far off
# the screen, so nothing pops up while it works. It is not headless because
# TikTok refused the headless browser (ADR-0010). Chrome slows down pages it
# thinks nobody can see; these flags keep the off-screen page running at full
# speed.
BACKGROUND_ARGS = (
    "--window-position=-32000,-32000",
    "--window-size=1280,900",
    "--disable-backgrounding-occluded-windows",
    "--disable-renderer-backgrounding",
    "--disable-background-timer-throttling",
)


def launch(pw, profile, background=False):
    """A real browser with its own folder, so the sign-in is remembered.

    With `background` the window opens off the screen (see BACKGROUND_ARGS);
    otherwise it is visible, which the first sign-in needs."""
    profile.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(profile, 0o700)  # noqa: PTH101 - holds the TikTok login
    args = ["--disable-blink-features=AutomationControlled"]
    if background:
        args.extend(BACKGROUND_ARGS)
    for channel in BROWSERS:
        try:
            return pw.chromium.launch_persistent_context(
                str(profile),
                channel=channel,
                headless=False,
                locale="en-US",
                no_viewport=True,
                args=args,
                ignore_default_args=["--enable-automation"],
            )
        except Exception:  # noqa: BLE001, S112 - try the next browser
            continue
    raise ScanError(NO_BROWSER)


class ChatsNotShown(ScanError):
    """The chat list never showed."""


def _signed_in(context, sel):
    return any(c.get("name") == sel.SESSION_COOKIE for c in context.cookies())


def wait_for_chats(page, context, sel, should_stop, say, wait=LOGIN_WAIT):
    """Wait for the chat list, while the owner signs in if they have to."""
    start = time.monotonic()
    said = False
    while time.monotonic() - start < wait:
        if should_stop():
            raise ScanError("Stopped from the Settings page.")
        if page.locator(sel.CHAT_ROW).count():
            return
        elapsed = time.monotonic() - start
        if elapsed > 8 and not said:
            say("login")
            said = True
        # After signing in TikTok may land on the home page: go back to Messages.
        if not page.url.startswith("https://www.tiktok.com/messages") and (
            _signed_in(context, sel)
        ):
            page.goto(sel.MESSAGES_URL, wait_until="domcontentloaded")
        _wait_a_second_for_a_row(page, sel)
    raise ChatsNotShown("TikTok did not show your chats. Press Connect to try again.")


def _wait_a_second_for_a_row(page, sel):
    """Wait up to a second, but return as soon as a chat row is on the page."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeout  # noqa: PLC0415

    try:
        page.locator(sel.CHAT_ROW).first.wait_for(state="attached", timeout=1000)
    except PlaywrightTimeout:
        pass  # no row yet: the loop checks Stop, sign-in and the address again


class SignInNeeded(ScanError):
    """The off-screen window is signed out; only a visible window can sign in."""


def scan(
    profile,
    should_stop,
    say,
    *,
    background=False,
    reopen_to_sign_in=False,
    selectors=None,
    launcher=launch,
    found=None,
    known=None,
    quick=False,
):
    """Open TikTok in a browser window and return the chat list.

    `say("login")` is called when the owner has to sign in, `say("reading")`
    once the chats are on screen. With `background` the window opens off the
    screen. With `reopen_to_sign_in` as well, a signed-out background window is
    closed and a visible one opened for the sign-in (the Read chats button);
    without it the sign-in wait just reports "login" (the automatic read).
    Raises ScanError (text safe to show).
    """
    if background and reopen_to_sign_in:
        try:
            return _scan_once(
                profile,
                should_stop,
                say,
                background=True,
                abort_if_signed_out=True,
                selectors=selectors,
                launcher=launcher,
                found=found,
                known=known,
                quick=quick,
            )
        except SignInNeeded:
            say("login")
    return _scan_once(
        profile,
        should_stop,
        say,
        background=background and not reopen_to_sign_in,
        selectors=selectors,
        launcher=launcher,
        found=found,
        known=known,
        quick=quick,
    )


WINDOW_CLOSED = (
    "The browser window was closed or TikTok did not load. Press Connect to try again."
)


def read_page(
    page,
    context,
    sel,
    should_stop,
    say,
    *,
    ids=None,
    found=None,
    known=None,
    quick=False,
):
    """Read the chat list from a page that is already open on the Messages page.

    Raises ScanError / SignInNeeded like a whole scan. `ids` is the id map an
    IdCollector filled while the page loaded."""
    from playwright.sync_api import Error as PlaywrightError  # noqa: PLC0415

    try:
        began = time.monotonic()
        wait_for_chats(page, context, sel, should_stop, say)
        load_s = time.monotonic() - began
        say("reading")
        began = time.monotonic()
        try:
            page.locator(sel.CHAT_ROW).filter(
                has_text=re.compile(r"\S")
            ).first.wait_for(timeout=PAGE_WAIT_MS)
        except PlaywrightError:  # the read below reports an empty list
            pass
        text_s = time.monotonic() - began
        chats = read_chats(
            page, sel, ids if ids is not None else {}, found, known=known, quick=quick
        )
        LAST_STATS["me"] = read_me(page, sel)  # after: read_chats clears it
        times = LAST_STATS.setdefault("times", {})
        times["load_ms"] = round(load_s * 1000)
        times["names_ms"] = times.get("names_ms", 0) + round(text_s * 1000)
    except PlaywrightError as exc:
        raise ScanError(WINDOW_CLOSED) from exc
    if not chats:
        raise ScanError(
            "No chats were found on TikTok's Messages page. "
            "TikTok may have changed its page."
        )
    return chats


def _scan_once(
    profile,
    should_stop,
    say,
    *,
    background=False,
    abort_if_signed_out=False,
    selectors=None,
    launcher=launch,
    found=None,
    known=None,
    quick=False,
):
    from playwright.sync_api import Error as PlaywrightError  # noqa: PLC0415
    from playwright.sync_api import sync_playwright  # noqa: PLC0415

    sel = selectors or load_selectors()
    started = time.monotonic()
    with sync_playwright() as pw:
        began = time.monotonic()
        context = launcher(pw, Path(profile), background=background)
        launch_s = time.monotonic() - began

        def phase_say(phase):
            # Slow chats are not a sign-out; a missing login cookie is.
            if (
                abort_if_signed_out
                and phase == "login"
                and not _signed_in(context, sel)
            ):
                raise SignInNeeded("Sign in needed.")
            say(phase)

        try:
            page = context.pages[0] if context.pages else context.new_page()
            shape_file = os.environ.get("NYRO_SHAPE_FILE", "")
            collector = IdCollector(shapes=bool(shape_file))
            page.on("response", collector.on_response)
            began = time.monotonic()
            page.goto(
                sel.MESSAGES_URL, wait_until="domcontentloaded", timeout=PAGE_WAIT_MS
            )
            goto_s = time.monotonic() - began
            chats = read_page(
                page,
                context,
                sel,
                should_stop,
                phase_say,
                ids=collector.ids,
                found=found,
                known=known,
                quick=quick,
            )
            times = LAST_STATS.setdefault("times", {})
            times["launch_ms"] = round(launch_s * 1000)
            times["load_ms"] = times.get("load_ms", 0) + round(goto_s * 1000)
            if shape_file:
                collector.write_shapes(shape_file)
        except PlaywrightError as exc:
            raise ScanError(WINDOW_CLOSED) from exc
        finally:
            try:
                context.close()
            except Exception:  # noqa: BLE001, S110 - closing must never raise
                pass
    LAST_STATS.setdefault("times", {})["total_ms"] = round(
        (time.monotonic() - started) * 1000
    )
    return chats
