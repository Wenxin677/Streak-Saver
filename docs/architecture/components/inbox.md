# Inbox (TikTok)

Built 2026-10-30. Code: `inbox/`.

## Connecting

TikTok has no public API for messages, so the app acts as a signed-in browser ([ADR-0001](../../decisions/ADR-0001-tiktok-via-browser.md)).

1. On the owner's computer: `manage.py tiktok_login` opens a real Chromium window; the owner signs in; `tiktok-session.json` (Playwright storage state) is written with mode 600.
2. The owner uploads it on the TikTok page. `services.connect()` checks it is a Playwright session with a TikTok `sessionid` cookie, encrypts it with Fernet and stores it in `TikTokAccount.session`.
3. "Disconnect" deletes the stored session.

One `TikTokAccount` per user (`OneToOneField`).

## Checking the inbox

`services.check(account)`: take a per-account lock (`core/limits.one_at_a_time`), ask the connector for `inbox()`, upsert one `Conversation` per chat (`handle` is the @name, else the display name), set `streak_days`, record `checked_at` or `last_error`.

Connectors (`inbox/adapters/`):

| Module | Use |
|---|---|
| `browser.py` | Real: headless Chromium, saved session. Reads the Messages page, opens a chat, sends. |
| `fake.py` | In memory, for tests and trying the app (`TIKTOK_ADAPTER=fake`). |
| `selectors.py` | The only file that depends on TikTok's page layout. |

## Streak detection

`browser.py` runs one page script over every chat row. The streak badge is a small element of its own holding only a flame and a number. The script **skips the name, @name and last-message elements** and returns the first remaining element whose text (or image alt) is exactly flame plus number. `streak.parse_badge()` turns that text into days; text with anything around the flame and number is not a badge (a contact typing "🔥 99" cannot create a streak). Both are tested, the script in a real Chromium on a page shaped like the inbox (`inbox/tests/test_browser_page.py`).

## Not verified against the real TikTok

No TikTok account was available when this was built. The selectors in `selectors.py` are best guesses. If a check says "the TikTok inbox didn't load", run `manage.py tiktok_snapshot --user <name>`, read `snapshot.html`/`snapshot.png`, and fix `selectors.py`. Treat the first real run as a test.
