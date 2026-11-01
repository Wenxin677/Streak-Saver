# Inbox (TikTok)

Built 2026-10-30. Code: `inbox/`.

## Connecting

TikTok has no public API for messages, so the app acts as a signed-in browser ([ADR-0001](../../decisions/ADR-0001-tiktok-via-browser.md)).

The Settings page (`inbox:connection`, "Settings" in the nav) shows a **Connected account** card: status chip (Not connected, Connected, Needs reconnect), "connected N ago", a masked hint (`sessionid ending …a1b2`, last four characters only), "last check N ago", the last error, and the buttons Test connection, Replace, Disconnect. Why a cookie: TikTok's official login cannot read messages or streaks ([ADR-0004](../../decisions/ADR-0004-paste-cookie-connect.md)).

Two ways to connect, both ending in `services.connect()`, which validates with `session_is_valid()` (a Playwright state with a TikTok `sessionid`), encrypts with Fernet and stores in `TikTokAccount.session`:

1. **Paste (first choice).** The owner signs in at tiktok.com, copies the `sessionid` cookie value (or the whole `Cookie` header) from the browser developer tools and pastes it in a password-type box. `inbox/cookies.py::parse_paste()` (pure) accepts the bare value, a header string with or without `Cookie:`, or the session JSON; sessionid must be 20 to 200 characters of `[A-Za-z0-9%._-]`, the paste at most 8 KB, no newline inside a value, cookie names must match `^[A-Za-z0-9_.-]{1,64}$` (others are ignored). It builds the storage state (domain `.tiktok.com`, `secure`, far-future `expires`, `httpOnly` for the login cookies). The value is never echoed, logged or put in a message (`render_value=False`, `sensitive_post_parameters`).
2. **Fallback (Advanced).** `manage.py tiktok_login` on the owner's computer opens a real Chromium window; the owner signs in; `tiktok-session.json` is written with mode 600 and uploaded on the same page.

"Disconnect" deletes the stored session.

**Test connection** (`inbox/checks.py`): the POST starts a background thread (like Send now) that runs `services.check`, so Chromium never starts in a request. It takes the same per-account lock as a send, so the two never overlap (a busy lock shows "already running"). The page polls every 2 s with htmx while a cache marker is set. The outcome is read from the account itself: no new table. Success shows "Connected: found N chats, M with a streak"; a failure shows `TikTokError.user_message`, and a "signed you out" message makes the chip say Needs reconnect.

**Unverified:** that TikTok accepts a session rebuilt from `sessionid` alone. If it ties a session to more cookies or the browser fingerprint, checks and sends fail; use the fallback.

One `TikTokAccount` per user (`OneToOneField`).

## Checking the inbox

`services.check(account)`: take a per-account lock (`core/limits.one_at_a_time`), ask the connector for `inbox()`, upsert one `Conversation` per chat (`handle` is the @name, else the display name), set `streak_days`, record `checked_at` or `last_error`.

Connectors (`inbox/adapters/`):

| Module | Use |
|---|---|
| `browser.py` | Real: headless Chromium, saved session. Reads the Messages page (scrolling the list until it stops growing, at most `MAX_CHATS`), opens a chat, sends, and confirms the send by counting `MESSAGE_ITEM` elements (a sticker it cannot confirm raises, so the emoji fallback runs). The Messages page is reused between sends while it still shows the chat list. `probe()` is the dry run. |
| `fake.py` | In memory, for tests and trying the app (`TIKTOK_ADAPTER=fake`). |
| `selectors.py` | The only file that depends on TikTok's page layout. |

A chat's `handle` is the username from its profile link (`@user`), else the @name text, else the display name; repeated rows are dropped. After a non-empty check, chats with a streak that the check did not list are set to 0 days (an empty check changes nothing). `send_paused` is owner state and survives checks.

The Inbox page has **Check inbox now** (the same background check as Test connection, polled with htmx). **Test connection** also runs a dry run: it opens the first chat, waits for the message box and looks for the sticker button, and sends nothing; it holds the per-account send lock (`streak-run:<pk>`).

## Streak detection

**Superseded for sending (2026-11-01):** the owner reported that tiktok.com's web inbox shows no streak, so the daily send goes to chats the owner ticks (`Conversation.keep_alive`, off by default, kept across checks). The badge reader below still runs and fills `streak_days` if TikTok ever shows one, but nothing depends on it. See [changes/2026/2026-11-01-keep-alive-chats.md](../../changes/2026/2026-11-01-keep-alive-chats.md).

`browser.py` runs one page script over every chat row. The streak badge is a small element of its own holding only a flame and a number. The script **skips the name, @name and last-message elements** and returns the first remaining element whose text (or image alt) is exactly flame plus number. `streak.parse_badge()` turns that text into days; text with anything around the flame and number is not a badge (a contact typing "🔥 99" cannot create a streak). Both are tested, the script in a real Chromium on a page shaped like the inbox (`inbox/tests/test_browser_page.py`).

## Not verified against the real TikTok

No TikTok account was available when this was built. The selectors in `selectors.py` are best guesses. If a check says "the TikTok inbox didn't load", run `manage.py tiktok_snapshot --user <name>`, read `snapshot.html`/`snapshot.png`, and fix `selectors.py`. Treat the first real run as a test.
