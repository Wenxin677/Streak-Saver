# Streak cards, a tidier dashboard column, a flame nav icon and a new Settings nav
- Date: 2026-11-12
- Type: feat
- Related: [Night Watch look](2026-11-11-night-watch-look.md), [streaks](../../architecture/components/streaks.md)

## Problem
The owner found three things hard to use: the right column on the Dashboard was messy (four equal panels, one repeating the top bar); the Streaks and No streak tabs were rows while All chats was a grid of cards; the Streaks / No streak / All chats bar sat far to the right, hard to reach; and the Settings section list felt plain. The Streaks tab in the top bar also used the tally icon instead of a flame.

## Approach (and alternatives rejected)
- **Dashboard column:** four panels became three. Today now holds the count, the tally, a "Last 7 days" chart (moved from the growth panel, where it did not belong) and one quiet line for waiting, paused and no streak. Nyro's growth keeps the level only. Top streaks carries three small links; the Shortcuts panel is gone because it repeated the top bar and the stage buttons. "Best" is dropped from Today: it is the first row of Top streaks. Rejected: keeping all four panels and only changing spacing.
- **Streaks and No streak as cards:** the same grid look as All chats, in a separate `.chat-card` so the picker's script is untouched. Each card has the send-only tick box, the picture, the name (two lines at most), the days and today's state, and Edit / Not a streak (Has a streak) / Remove. Rejected: reusing `.pick-tile`, whose script and checkbox mean "has a streak".
- **Filter bar:** moved under the title, left-aligned and 40 px high, with counts.
- **Streaks side column:** separate panels: Send with Nyro, Needs your attention (only when there is something), Tips, and the scan details folded away. The aside comes first in the page order and is placed beside the cards on wide screens, so keyboard order matches what is seen on a phone.
- **Icons:** the Streaks tab uses the flame (outline). Four icons added to the sprite for Settings: people, chat bubble, help, terminal.
- **Settings section list:** one card with an icon tile, a label and a one-line hint per section; the picked one is filled. On narrow screens it is a row of chips that scrolls the picked one into view.
- **Accessibility fixes from the audit:** control names contain their visible words ("Edit Fay", "Not a streak: Fay"), a 26 px tick-box target, long names wrap, the Tips block is a section, and the scroll strips have room for the focus ring.

## Files touched
- `templates/inbox/inbox.html`, `templates/streaks/dashboard.html`, `templates/inbox/connection.html` (the section list only), `templates/base.html` (sprite, nav icon)
- `assets/css/app.css`, `assets/css/settings.css`, `assets/js/remove-chat.js` (also finds `.chat-card`), `assets/js/settings.js` (scrolls the picked section into view)
- `inbox/tests/test_views.py` (card and panel markup), `inbox/tests/test_remove_new.py` (new control names)

## Verification (commands run + results)
- `DEBUG=1 uv run python manage.py test`: 490 tests pass. `ruff check` and `ruff format --check`: clean.
- Rendered in headless Chromium on seeded test data (a throwaway database): Dashboard, Streaks, No streak and Settings at 1440 and 390 px, no sideways scroll, no script errors. Text contrast computed from the tokens: every pair at least 4.5:1.
- Not checked by hand: the Edit popover and the Remove undo tile in a browser, other browsers than Chromium, and a screen reader.

## Follow-ups
- Settings: a larger redesign was asked for the same day; three takes were drawn and are waiting for the owner's pick.
