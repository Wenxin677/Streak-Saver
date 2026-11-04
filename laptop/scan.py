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

HERE = Path(__file__).resolve().parent
MAX_CHATS = 200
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
    raise ScanError("The helper is missing a file. Run the setup again.")


def chat_key(link, at, name):
    """The key of a chat: its profile link, else its @name, else its name."""
    return (f"@{link}" if link else at or name)[:200]


def _avatar(value):
    """The picture link as read, only if it is an https link (the site checks the
    host again); anything else becomes ""."""
    ok = isinstance(value, str) and value.startswith("https://") and len(value) <= 1000
    return value if ok else ""


def chats_from_rows(rows):
    """Rows as read from the page -> [{handle, name, preview}], repeats dropped."""
    chats = []
    seen = set()
    for row in rows:
        name = (row.get("name") or "")[:200]
        handle = chat_key(row.get("link", ""), row.get("handle", ""), name)
        if not handle or handle in seen:
            continue
        seen.add(handle)
        chats.append(
            {
                "handle": handle,
                "name": name or handle,
                "preview": (row.get("preview") or "")[:300],
                "avatar": _avatar(row.get("avatar")),
            }
        )
    return chats


def load_all_rows(page, sel):
    """Scroll the chat list until it stops growing (or MAX_CHATS rows)."""
    count = page.locator(sel.CHAT_ROW).count()
    still = 0
    for _ in range(30):
        if count >= MAX_CHATS or still >= 2:
            break
        if count:
            page.locator(sel.CHAT_ROW).last.evaluate("(row) => row.scrollIntoView()")
        lists = page.locator(sel.CHAT_LIST)
        if lists.count():
            lists.first.evaluate("(list) => { list.scrollTop = list.scrollHeight; }")
        page.wait_for_timeout(800)
        grown = page.locator(sel.CHAT_ROW).count()
        still = 0 if grown > count else still + 1
        count = grown


def read_chats(page, sel):
    """Every chat on an open Messages page."""
    load_all_rows(page, sel)
    rows = page.locator(sel.CHAT_ROW).evaluate_all(
        sel.READ_ROWS,
        [
            sel.CHAT_NAME,
            sel.CHAT_HANDLE,
            sel.CHAT_PREVIEW,
            MAX_CHATS,
            sel.CHAT_PROFILE_LINK,
            getattr(sel, "CHAT_AVATAR", 'img[src^="http"]'),
        ],
    )
    return chats_from_rows(rows)


def launch(pw, profile):
    """A visible browser with its own folder, so the sign-in is remembered."""
    profile.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(profile, 0o700)  # noqa: PTH101 - holds the TikTok login
    for channel in BROWSERS:
        try:
            return pw.chromium.launch_persistent_context(
                str(profile),
                channel=channel,
                headless=False,
                locale="en-US",
                no_viewport=True,
                args=["--disable-blink-features=AutomationControlled"],
                ignore_default_args=["--enable-automation"],
            )
        except Exception:  # noqa: BLE001, S112 - try the next browser
            continue
    raise ScanError(NO_BROWSER)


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
        page.wait_for_timeout(1000)
    raise ScanError("TikTok did not show your chats. Press Connect to try again.")


def scan(profile, should_stop, say, *, selectors=None, launcher=launch):
    """Open TikTok in a browser window and return the chat list.

    `say("login")` is called when the owner has to sign in, `say("reading")`
    once the chats are on screen. Raises ScanError (text safe to show).
    """
    from playwright.sync_api import Error as PlaywrightError  # noqa: PLC0415
    from playwright.sync_api import sync_playwright  # noqa: PLC0415

    sel = selectors or load_selectors()
    with sync_playwright() as pw:
        context = launcher(pw, Path(profile))
        try:
            page = context.pages[0] if context.pages else context.new_page()
            page.goto(
                sel.MESSAGES_URL, wait_until="domcontentloaded", timeout=PAGE_WAIT_MS
            )
            wait_for_chats(page, context, sel, should_stop, say)
            say("reading")
            try:
                page.locator(sel.CHAT_ROW).filter(
                    has_text=re.compile(r"\S")
                ).first.wait_for(timeout=PAGE_WAIT_MS)
            except PlaywrightError:  # the read below reports an empty list
                pass
            chats = read_chats(page, sel)
        except PlaywrightError as exc:
            raise ScanError(
                "The browser window was closed or TikTok did not load. "
                "Press Connect to try again."
            ) from exc
        finally:
            try:
                context.close()
            except Exception:  # noqa: BLE001, S110 - closing must never raise
                pass
    if not chats:
        raise ScanError(
            "No chats were found on TikTok's Messages page. "
            "TikTok may have changed its page."
        )
    return chats
