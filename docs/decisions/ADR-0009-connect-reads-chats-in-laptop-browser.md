# ADR-0009: Connect reads the chat list in a browser window on the laptop
- Status: accepted
- Date: 2026-11-04

## Context
Connect used to mean setting up the laptop bot and checking its pictures. TikTok's web page shows no streak flames, so the app cannot find streak chats by itself; the owner has to say which chats have one. The owner wants one button that gets every chat into the site, and then a page that asks which chats have a streak.

## Decision
- Connect asks the laptop helper to `POST /scan`. The helper opens a visible browser window on TikTok's Messages page (Playwright, the laptop's Chrome or Edge first, else Playwright's Chromium), with its own profile folder `<config dir>/streak-saver/tiktok-profile` (mode 700). The owner signs in once in that window; later scans reuse the saved login. The helper scrolls the list to the end, reads name, @name and last message of every chat with the same page script the server connector uses, closes the window, and returns the list on `GET /scan`.
- The page posts only that list to `POST /inbox/import/`. No cookie, password or session leaves the laptop. The site stores the chats with no streak (`connected_at` is set, so `TikTokAccount.linked` is true) and sends the owner to the picker.
- The picker (`inbox:edit`) ticks the chats with a streak. Days are optional (a tick with no number starts at 1). The ticks are the owner's data (`streak_manual`) and survive later scans.
- `playwright` joins the `laptop` dependency group (it was already a server dependency); the helper bundle now carries `scan.py` and the shared page names (`selectors.py`, shipped as `tiktok_selectors.py`).

## Alternatives considered
- OCR on screenshots of the owner's own browser: slower, less accurate, heavy install. Rejected.
- A browser extension: no sign-in step, but a bigger setup than the owner wants. Rejected.
- Reading the inbox on the server with an uploaded cookie: removed from the UI earlier (ADR-0004, now removed with the code by ADR-0010); the owner does not want to handle cookies.

## Consequences
- Good: one button, no pictures needed to connect, the same page script serves server and laptop.
- Bad: TikTok may treat an automated Chrome window differently from a human one (captcha, sign-out). Unverified against the real site. The profile folder holds a TikTok login; it stays on the laptop and is mode 700.
- Bad: sending still needs the pyautogui bot and its three pictures (ADR-0005); only Connect got simpler.
