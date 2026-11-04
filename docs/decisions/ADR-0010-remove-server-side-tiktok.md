# ADR-0010: Remove the server-side TikTok connection; keep only the browser login on the laptop
- Status: accepted
- Date: 2026-11-04

## Context
The site had two ways to reach TikTok. The first stored a TikTok login (the pasted `sessionid` cookie or an uploaded session file) and drove a headless browser on the server for Test connection, Check inbox now, server-side Send now, the schedule, the worker and the cron endpoint. TikTok kept signing that datacenter browser out, the cookie form had already been taken off Settings (change 2026-11-04), and the owner does not want to handle cookies. The second way, the laptop helper (ADR-0005 to ADR-0009), opens a browser window on the owner's laptop where the owner signs in to TikTok; the login stays in that window's profile folder on the laptop.

## Decision
- Remove everything that needs a stored TikTok login: `inbox/cookies.py`, the paste and upload forms, `tiktok_login` and `tiktok_snapshot`, the headless connector (`inbox/adapters/browser.py`, `fake.py`, the `Connector` classes), `inbox/checks.py` (Test connection, Check inbox now), `streaks/runs.py` (server Send now), `streaks/cron.py` and its GitHub Actions timer, the `streak_run` worker, `core/crypto.py`, the settings `FIELD_ENCRYPTION_KEY`, `TIKTOK_ADAPTER`, `SCHEDULE_ENABLED`, `CRON_SECRET`, and the Telegram alert for an account error.
- Drop the column `TikTokAccount.session` (migration `inbox/0005`), so no cookie can be stored and any saved one is deleted. `TikTokAccount.linked` now means only "the laptop read the chats once" (`connected_at` is set).
- Keep: Connect (laptop scan) and `POST /inbox/import/`, the streak picker, Send now from the laptop and `POST /inbox/sends/`, pause, the send settings, Telegram alerts for a lost streak and a chat failing 3 times, `inbox/adapters/selectors.py` (shipped to the laptop as `tiktok_selectors.py`).
- Supersedes ADR-0004 and ADR-0002; ADR-0001 and ADR-0003 now describe history. ADR-0009 stays.

## Alternatives considered
- Hide the cookie UI but leave the server code in place: rejected by the owner; dead code that handles a login is a liability.
- Fix the server session so TikTok stops signing it out: not possible from a datacenter address (ADR-0001's known risk).

## Consequences
- Good: the site holds no TikTok secret at all; the encryption key, the worker, the cron secret and the server's Chromium are no longer needed; far less code and surface.
- Bad: nothing sends while the laptop is off or asleep, and there is no schedule (the `Schedule` row now only holds the send settings; its `enabled`, `send_time`, `last_done_day` columns and the `SendRun` table are unused leftovers, see the backlog).
- Bad: Playwright and cryptography are still in `pyproject.toml` / `uv.lock` and the Dockerfile still uses the Playwright image (changing them means a lock update; see the backlog).
