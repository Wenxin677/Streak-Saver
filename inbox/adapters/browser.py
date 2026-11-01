"""The real TikTok connector: a headless Chromium signed in with a saved session.

Playwright's sync API is used, so this runs in the runner and management
commands, never inside a web request. Selectors live in selectors.py.
"""

import json
import logging
import os
from datetime import UTC, datetime

from inbox.adapters import selectors as sel
from inbox.adapters.base import EMOJI, STICKER, Chat, Connector, TikTokError

log = logging.getLogger(__name__)

# Long enough for a free Render instance (a fraction of a CPU) to render
# TikTok's heavy Messages page; 20 s was not always enough.
PAGE_WAIT_MS = 45_000
STEP_WAIT_MS = 6_000
MAX_CHATS = 200

# Runs in the page on the rows Playwright found (its lookup reaches into shadow
# DOM, where document.querySelectorAll does not). For each chat row it returns
# the name, @name, last message and the text of the streak badge. The badge is
# a small element of its own that holds only a flame and a number; the name and
# the last message are excluded,
# so a contact typing "🔥 99" cannot fake a streak (inbox/streak.py).
_READ_ROWS = """
(found, [nameSel, handleSel, previewSel, limit, linkSel = 'a[href*="/@"]']) => {
  const text = (el) => (el ? el.textContent.trim() : "");
  const flame = /^\\s*(\\u{1F525}\\s*\\d{1,4}|\\d{1,4}\\s*\\u{1F525})\\s*$/u;
  return found.slice(0, limit).map((row) => {
    const skip = new Set(row.querySelectorAll(
      `${nameSel}, ${handleSel}, ${previewSel}`));
    let badge = "";
    for (const el of row.querySelectorAll("*")) {
      if (el.children.length) continue;
      let inside = false;
      for (const s of skip) if (s.contains(el)) { inside = true; break; }
      if (inside) continue;
      const own = el.tagName === "IMG" ? (el.alt || "") : text(el);
      if (flame.test(own)) { badge = own.trim(); break; }
    }
    // TikTok's name label changes; fall back to the row's first line of text
    // that is not the last message, the time, or the badge.
    let name = text(row.querySelector(nameSel));
    if (!name) {
      const prev = new Set(row.querySelectorAll(previewSel));
      for (const el of row.querySelectorAll("*")) {
        if (el.children.length) continue;
        let inPrev = false;
        for (const p of prev) if (p.contains(el)) { inPrev = true; break; }
        const own = text(el);
        if (inPrev || !own || flame.test(own) || /^\d/.test(own)) continue;
        name = own;
        break;
      }
    }
    const a = row.querySelector(linkSel);
    const m = /@([A-Za-z0-9._-]+)/.exec(a ? a.getAttribute("href") || "" : "");
    return {
      name,
      link: m ? m[1] : "",
      handle: text(row.querySelector(handleSel)),
      preview: text(row.querySelector(previewSel)),
      unread: !!row.querySelector('[class*="nread"], [data-e2e*="unread"]'),
      badge,
    };
  });
}
"""


# Runs in the page when the chat list never appeared. It reports only page
# structure (title, data-e2e names, whether a captcha shows), never chat text,
# so the log says what TikTok served instead without leaking messages.
_PAGE_REPORT = """
(captchaSel) => {
  const names = new Set();
  const walk = (root) => {
    for (const el of root.querySelectorAll("*")) {
      if (names.size >= 80) return;
      const v = el.getAttribute("data-e2e");
      if (v) names.add(v.slice(0, 60));
      if (el.shadowRoot) walk(el.shadowRoot);
    }
  };
  walk(document);
  return {
    title: (document.title || "").slice(0, 80),
    e2e: [...names].sort(),
    captcha: !!document.querySelector(captchaSel),
  };
}
"""


def session_is_valid(raw):
    """Parse an uploaded or stored session; return the dict, or raise ValueError.

    Accepts only what Playwright's storage_state holds and requires a TikTok
    `sessionid` cookie, so a wrong file is refused at upload, not at 3 a.m.
    """
    try:
        state = json.loads(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError("That file isn't a saved session.") from exc
    cookies = state.get("cookies") if isinstance(state, dict) else None
    if not isinstance(cookies, list):
        raise ValueError("That file isn't a saved session.")
    signed_in = any(
        isinstance(c, dict)
        and c.get("name") == sel.SESSION_COOKIE
        and str(c.get("domain", "")).lstrip(".").endswith("tiktok.com")
        for c in cookies
    )
    if not signed_in:
        raise ValueError("That session isn't signed in to TikTok.")
    return {"cookies": cookies, "origins": state.get("origins") or []}


# Well-known safe Chromium flags for small hosts (Docker's /dev/shm is tiny;
# there is no GPU). Not tested on Render.
LOW_MEMORY_ARGS = ["--disable-dev-shm-usage", "--disable-gpu"]


def user_agent(version):
    """A normal Chrome user agent for this Chromium build.

    Headless Chromium announces itself as "HeadlessChrome", which a site can
    refuse a signed-in session for. This is the same browser, named plainly.
    """
    return (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
        f"Chrome/{version} Safari/537.36"
    )


class BrowserConnector(Connector):
    def __init__(self, state, headless=True):
        self._state = state
        self._headless = headless
        self._pw = self._browser = self._page = None

    # ---- browser ---------------------------------------------------------

    def _open(self):
        if self._page is not None:
            return self._page
        from playwright.sync_api import sync_playwright

        self._pw = sync_playwright().start()
        try:
            self._browser = self._pw.chromium.launch(
                headless=self._headless, args=LOW_MEMORY_ARGS
            )
            context = self._browser.new_context(
                storage_state=self._state,
                user_agent=user_agent(self._browser.version),
                locale="en-US",
                viewport={"width": 1280, "height": 900},
            )
            self._page = context.new_page()
        except Exception as exc:
            self.close()
            log.warning("Browser start failed: %s", type(exc).__name__)
            raise TikTokError("The browser couldn't start.") from exc
        return self._page

    def close(self):
        try:
            if self._browser is not None:
                self._browser.close()
        except Exception:  # noqa: BLE001, S110 - closing must never raise
            pass
        try:
            if self._pw is not None:
                self._pw.stop()
        except Exception:  # noqa: BLE001, S110
            pass
        self._pw = self._browser = self._page = None

    def _messages_page(self):
        from playwright.sync_api import TimeoutError as PlaywrightTimeout

        page = self._open()
        if (
            page.url.startswith("https://www.tiktok.com/messages")
            and page.query_selector(sel.CHAT_ROW) is not None
        ):
            return page
        try:
            page.goto(
                sel.MESSAGES_URL, wait_until="domcontentloaded", timeout=PAGE_WAIT_MS
            )
            page.wait_for_selector(sel.CHAT_ROW, timeout=PAGE_WAIT_MS)
        except PlaywrightTimeout as exc:
            if "login" in page.url:
                # Path only: the query can carry tokens.
                log.warning("Messages page redirected to %s", page.url.split("?")[0])
                raise TikTokError(
                    "TikTok signed you out. Connect your account again."
                ) from exc
            report = self._page_report(page)
            if report.get("captcha"):
                raise TikTokError(
                    "TikTok showed a captcha instead of your inbox. Open TikTok "
                    "in your own browser, then connect your account again."
                ) from exc
            raise TikTokError(
                "The TikTok inbox didn't load. TikTok may have changed its page."
            ) from exc
        return page

    @staticmethod
    def _page_report(page, why="Inbox didn't load"):
        """Log what the Messages page held (structure only, no chat text)."""
        try:
            report = page.evaluate(_PAGE_REPORT, sel.CAPTCHA)
        except Exception as exc:  # noqa: BLE001 - a report must never raise
            log.warning("%s; page report failed: %s", why, type(exc).__name__)
            return {}
        log.warning(
            "%s: path=%s title=%r captcha=%s data-e2e=%s",
            why,
            page.url.split("?")[0],
            report.get("title"),
            report.get("captcha"),
            ",".join(report.get("e2e") or []) or "(none)",
        )
        return report

    # ---- the two calls ---------------------------------------------------

    def inbox(self):
        page = self._messages_page()
        self._wait_for_text(page)
        self._load_all_rows(page)
        rows = page.locator(sel.CHAT_ROW).evaluate_all(
            _READ_ROWS,
            [
                sel.CHAT_NAME,
                sel.CHAT_HANDLE,
                sel.CHAT_PREVIEW,
                MAX_CHATS,
                sel.CHAT_PROFILE_LINK,
            ],
        )
        now = datetime.now(UTC)
        chats = []
        seen = set()
        dropped = 0
        for row in rows:
            name = row["name"][:200]
            handle = self._chat_key(row.get("link", ""), row["handle"], name)
            if not handle:
                continue
            if handle in seen:
                dropped += 1
                continue
            seen.add(handle)
            chats.append(
                Chat(
                    handle,
                    name or handle,
                    row["preview"][:300],
                    now,
                    row["unread"],
                    row["badge"],
                )
            )
        if dropped:
            log.info("Dropped %d chat rows that repeat an earlier chat.", dropped)
        log.info("Inbox read: %d rows, %d chats.", len(rows), len(chats))
        if not chats:
            raise TikTokError(self._empty_message(page, len(rows)))
        return chats

    def _empty_message(self, page, count):
        """An on-screen note of what the page held when no chat could be read.

        Structure only (title, data-e2e names, classes), never chat text, so it
        can be shown on the card and pasted to whoever fixes the selectors.
        """
        if count:
            labels = self._row_report(page, count)
        else:
            labels = self._page_report(page, "Inbox read no rows").get("e2e") or []
        build = os.environ.get("RENDER_GIT_COMMIT", "")[:7] or "local"
        title = (page.title() or "")[:40]
        return (
            f"Found 0 chats ({count} rows, build {build}, page {title!r}). "
            f"Labels: {', '.join(labels) or 'none'}"
        )[:300]

    @staticmethod
    def _wait_for_text(page):
        """Rows can show as empty placeholders first; wait until one has text."""
        import re

        from playwright.sync_api import Error as PlaywrightError

        try:
            page.locator(sel.CHAT_ROW).filter(
                has_text=re.compile(r"\S")
            ).first.wait_for(timeout=PAGE_WAIT_MS)
        except PlaywrightError:  # a timeout is one too; inbox() reports it
            pass

    @staticmethod
    def _row_report(page, count):
        """Log the structure (no text) of a chat row that could not be read."""
        try:
            names = page.locator(sel.CHAT_ROW).first.evaluate(
                """(row) => {
                  const out = new Set([row.tagName + "." + (row.className || "")
                    .toString().slice(0, 60)]);
                  for (const el of row.querySelectorAll("[data-e2e], [class]")) {
                    out.add(el.getAttribute("data-e2e") ||
                      ("." + el.className.toString().slice(0, 60)));
                    if (out.size >= 40) break;
                  }
                  return [...out];
                }""",
                timeout=STEP_WAIT_MS,
            )
        except Exception as exc:  # noqa: BLE001 - a report must never raise
            log.warning("Chat rows unreadable; report failed: %s", type(exc).__name__)
            return []
        log.warning(
            "Found %d chat rows but read no chat: row=%s", count, ",".join(names)
        )
        return names

    @staticmethod
    def _chat_key(link, at, name):
        """The key of a chat: its profile link, else its @name, else its name."""
        return (f"@{link}" if link else at or name)[:200]

    def _pause(self, page):
        page.wait_for_timeout(800)

    def _load_all_rows(self, page):
        """Scroll the chat list until it stops growing (or MAX_CHATS rows)."""
        count = page.locator(sel.CHAT_ROW).count()
        still = 0
        for _ in range(30):
            if count >= MAX_CHATS or still >= 2:
                break
            rows = page.locator(sel.CHAT_ROW)
            if count:
                rows.last.evaluate("(row) => row.scrollIntoView()")
            lists = page.locator(sel.CHAT_LIST)
            if lists.count():
                lists.first.evaluate(
                    "(list) => { list.scrollTop = list.scrollHeight; }"
                )
            self._pause(page)
            grown = page.locator(sel.CHAT_ROW).count()
            still = 0 if grown > count else still + 1
            count = grown

    def _find_row(self, page, handle):
        import re

        for row in page.query_selector_all(sel.CHAT_ROW):
            name = row.query_selector(sel.CHAT_NAME)
            at = row.query_selector(sel.CHAT_HANDLE)
            a = row.query_selector(sel.CHAT_PROFILE_LINK)
            shown = {
                (at.inner_text() if at else "").strip(),
                (name.inner_text() if name else "").strip(),
            }
            found = re.search(
                r"@([A-Za-z0-9._-]+)", (a.get_attribute("href") if a else "") or ""
            )
            if found:
                shown.add("@" + found.group(1))
            if handle in shown:
                return row
        return None

    def _open_chat(self, page, handle):
        row = self._find_row(page, handle)
        if row is None:
            self._load_all_rows(page)
            row = self._find_row(page, handle)
        if row is not None:
            row.click()
            return
        raise TikTokError("That chat isn't in your TikTok inbox any more.")

    def send(self, handle, kind, text):
        from playwright.sync_api import TimeoutError as PlaywrightTimeout

        page = self._messages_page()
        self._open_chat(page, handle)
        try:
            box = page.wait_for_selector(sel.MESSAGE_INPUT, timeout=STEP_WAIT_MS)
            if kind not in (STICKER, EMOJI):
                raise TikTokError("Unknown message kind.")
            before = self._settled_count(page)
            if kind == STICKER:
                page.click(sel.STICKER_BUTTON, timeout=STEP_WAIT_MS)
                page.click(sel.STICKER_ITEM, timeout=STEP_WAIT_MS)
                if not self._count_grew(page, before):
                    if before == 0:
                        raise TikTokError("Couldn't confirm the sticker was sent.")
                    raise TikTokError("TikTok didn't send the sticker.")
                return
            box.click()
            page.keyboard.insert_text(text)
            page.keyboard.press("Enter")
            page.wait_for_timeout(1_000)
            if box.inner_text().strip():
                raise TikTokError("TikTok didn't send the message.")
            if not self._count_grew(page, before):
                if before:
                    raise TikTokError("TikTok didn't send the message.")
                log.warning("Message selector matched nothing; send not verified")
        except PlaywrightTimeout as exc:
            what = "sticker panel" if kind == STICKER else "message box"
            raise TikTokError(f"The {what} didn't open.") from exc

    def _settled_count(self, page, poll_ms=250, quiet_ms=1_000, max_ms=3_000):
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

    def _count_grew(self, page, before, poll_ms=250):
        """True if the chat shows more messages than `before` within a step."""
        waited = 0
        while True:
            if page.locator(sel.MESSAGE_ITEM).count() > before:
                return True
            if waited >= STEP_WAIT_MS:
                return False
            page.wait_for_timeout(poll_ms)
            waited += poll_ms

    # ---- for tiktok_snapshot --------------------------------------------

    def snapshot(self):
        """(html, png bytes) of the Messages page, for fixing selectors."""
        page = self._open()
        page.goto(sel.MESSAGES_URL, wait_until="domcontentloaded", timeout=PAGE_WAIT_MS)
        page.wait_for_timeout(5_000)
        return page.content(), page.screenshot(full_page=True)

    def probe(self):
        """Dry run: open the first chat, look for the box and the sticker button.

        Sends nothing: no click on the button, no typing, no Enter.
        """
        from playwright.sync_api import Error as PlaywrightError

        page = self._messages_page()
        opened = box = button = False
        rows = page.query_selector_all(sel.CHAT_ROW)
        if rows:
            try:
                rows[0].click()
                opened = True
                page.wait_for_selector(sel.MESSAGE_INPUT, timeout=STEP_WAIT_MS)
                box = True
            except PlaywrightError:  # a timeout is one too
                pass
        if box:
            button = page.query_selector(sel.STICKER_BUTTON) is not None
        return [
            ("Opened a chat", opened),
            ("Found the message box", box),
            ("Found the sticker button", button),
        ]
