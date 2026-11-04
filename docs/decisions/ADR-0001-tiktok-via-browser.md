# ADR-0001: Reach TikTok through a signed-in headless browser
- Status: accepted for the laptop helper only; the server-side headless browser was removed by [ADR-0010](ADR-0010-remove-server-side-tiktok.md)
- Date: 2026-10-30
## Context
The app must read a TikTok inbox, see streaks and send a sticker. TikTok's official APIs cover posting and public profile data, not direct messages or streaks. The Computer Science A project's Zernio route has no TikTok DMs.
## Decision
Drive TikTok's web Messages page with Playwright, using a session the owner saves once with a visible browser and uploads. The session is encrypted at rest.
## Alternatives considered
- Session cookies plus TikTok's private web endpoints: lighter, but undocumented, easier to detect and more likely to break.
- A scaffold with a fake adapter only: nothing real to use.
## Consequences
- Works on the owner's own account only, mimicking what they do by hand.
- TikTok's terms forbid automation: the account could be limited. Keep it to once a day.
- Breaks when TikTok redesigns the page; all page knowledge sits in `inbox/adapters/selectors.py`, with `tiktok_snapshot` to help fix it.
- Adds the `playwright` dependency and a Chromium in the image.
