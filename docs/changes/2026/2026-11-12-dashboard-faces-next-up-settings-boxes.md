# Dashboard column redesign (faces, Next up) and Settings in boxes
- Date: 2026-11-12
- Type: feat
- Related: [cards, dashboard column and Settings nav](2026-11-12-streak-cards-dashboard-column-settings-nav.md), [Night Watch look](2026-11-11-night-watch-look.md), [streaks](../../architecture/components/streaks.md)

## Problem
The owner found the Dashboard's right column still messy after a tidy-up, disliked the tally bars in Today and the "Needs you" list, and said Settings felt empty and asked for boxes around the options.

## Approach (and alternatives rejected)
- **Dashboard column:** Today is the only raised card. It keeps the big count and the "N left, M paused" line; the tally bars are replaced by a weekly tracker: seven circles, M T W T F S S for the current week (Monday to Sunday), with a flame in a day's circle when at least one streak chat got a good send that day (a failed send does not count). A solid ring is today or a day gone by, a dashed ring a day still to come, a thicker ring and a bold letter mark today; each day has a hidden line for screen readers ("Monday: sent to 2 chats"). The same week was shown as small bars at the bottom of the column; those are gone. Two earlier versions were drawn and dropped on the owner's word: a row of round faces with dashed and solid rings, then plain lists of names. "Needs you" (a list) is replaced by "Next up": one block for the chat most at risk (reply owed first, then the longest streak) with its days at stake, and "N more waiting" under it; nothing shows when no chat waits. Top streaks shows three rows; Nyro's level is one line with the last seven days. Removed from the column: the progress bar, the stats row, the five-rung strip, the shortcut links and "Best" (it is the first row of Top streaks). Rejected: a second Send now button in the column (it would repeat the id `send-all-handles`); a donut or bar chart.
- **Backend:** the `home` view builds `next_up` from the chats it already loads (no new query) and `week` from `services.week_tracker` (one query for the week; it replaces `week_sends`); `needs_more`, `chat_states`, `paused` and `other_chats` are gone; `top_chats` holds three.
- **Settings in boxes:** every group of options is a box (`.set-card`) and every option a tile (`.set-tile`). Nyro opens with a status box (ring and "Connected" / "Not connected", last read, helper version, Read chats and Check Nyro) and a "How it works" box of three steps (Done / Next / Later); accounts are one box each; What to send is one form box with aligned tiles; Help is a "Still stuck?" box and a box per question; Advanced is Run, Connection and a red-tinted Danger zone last. The chats-read wording under "Connected" is "Chats read X ago."; the live line says "Press Read chats to refresh them." Rejected: the card-less take the design notes favour (the owner asked for boxes).
- **Accessibility:** picking a Settings section moves focus to its heading; form help and errors are tied to their fields (`aria-describedby`, `aria-invalid`); the select arrow follows the theme; the tick box is 24 px with a larger hit area; account cards are named groups.

## Files touched
- `templates/streaks/dashboard.html`, `streaks/views.py`, `streaks/tests/test_views.py`, `assets/css/app.css`
- `templates/inbox/connection.html`, `assets/css/settings.css`, `assets/js/settings.js`, `streaks/forms.py`, `inbox/tests/test_views.py`, `inbox/tests/test_settings_a11y.py`
- `templates/base.html` (a tick icon), `docs/architecture/components/streaks.md`

## Verification (commands run + results)
- `DEBUG=1 uv run python manage.py test streaks inbox`: 254 tests pass; `ruff check` and `ruff format --check`: clean. Full suite run before the commit: see the commit.
- Rendered in headless Chromium on seeded test data (a throwaway database): Dashboard at 1440, 1180, 390 and 340 px in both themes, the cases not linked, no streaks, all sent, paused only, 12 chats and a very long name; Settings sections at 1440 and 390 px in both themes. No sideways scroll, no script errors; column height 619 to 886 px. Contrast measured from the tokens: text at least 4.5:1, rings and badges at least 3:1.
- Not checked: hover and focus on the day circles and Next up, real profile pictures, screen readers, Safari and Firefox, the Settings error row beyond its unit test.

## Follow-ups
- The tick-box and chevron rules use `:has()`; older browsers lose only those details.
