# Link more than one TikTok account
- Date: 2026-11-04
- Type: feat
- Related: none

## Problem
The site held exactly one TikTok account per user, and the laptop helper one browser login, so using a second account meant signing out and losing the chats on the site.

## Approach (and alternatives rejected)
`TikTokAccount.owner` becomes a `ForeignKey` (migration `0006`; existing rows become the first account, label "Main", empty `profile` so the old browser folder keeps its login). New fields: `label`, `profile`. Settings gets a **TikTok accounts** section (use this account, remove with a two-step confirm, add by name, at most five). The active account lives in the session; every page works on it. The laptop helper (version 4) takes an optional `profile` key on `/scan` and `/run` and uses its own browser folder. The page sends the account id with the chat import and the send log, so a switch in another tab cannot put one account's chats in another. A non-first account needs helper 4: the pages check the version first, because an older helper would silently use the first account's login. Rejected: replacing the account and clearing chats (the owner asked to keep them); reading the real @name from the page (not available, so the owner names accounts).

## Files touched
`inbox/models.py`, `inbox/migrations/0006_many_tiktok_accounts.py`, `inbox/services.py`, `inbox/views.py`, `inbox/urls.py`, `inbox/admin.py`, `streaks/views.py`, `accounts/context_processors.py`, `laptop/helper.py`, `assets/js/laptop.js`, `assets/js/send-all.js`, `assets/js/autoread.js`, `assets/js/settings.js`, `assets/css/settings.css`, templates (`base`, `connection`, `inbox`, `dashboard`, `_send_all`), tests (`inbox/tests/test_accounts.py`, `laptop/test_helper_scan.py`), docs.

## Verification (commands run + results)
- ruff check and format clean; `makemigrations --check` shows no drift.
- Full test suite: 303 OK (new: account add, switch, remove, limits, ownership, import and send-log targeting; helper profile key on scan and run, bad keys refused).
- Headless Chromium on the dev server: the TikTok accounts section opens from the nav, adding accounts lists them with the active one marked, no script errors.
- Not verified: a real second TikTok sign-in, the helper's second browser folder on a real laptop, and the Connect / Send now flow for a second account.

## Follow-ups
- Send now covers the active account only; "send to all accounts" is not built.
- Anyone who installed the helper before this needs Update helper once before using a second account.
