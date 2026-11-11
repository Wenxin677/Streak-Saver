# A new look: Night Watch
- Date: 2026-11-11
- Type: feat
- Related: [streaks](../../architecture/components/streaks.md), [the laptop layout](2026-11-10-laptop-redesign-nyro.md), [Nyro's flame and moves](2026-11-11-nyro-flame-moves-settings-tabs.md)

## Problem
The owner asked for the design to follow the Unslopies design skill (github.com/TerribleWalrus/Unslopies, read as guidance only). Checked against it, the site used emoji as icons, the stock dashboard look (a shadowed, bordered card for every group, a row of small stat cards), decorative gradients and glows, a grid floor behind Nyro, small uppercase labels over headings, pills for every status, and a warm grey and orange palette in which the orange model blended into its own page.

The owner's answers, 2026-11-11: a new look only (the layout and every part stay); only Nyro's 3D model must stay as it is; no screen is worse than the others; no sound. Of three looks offered (Night Watch, Plain Ink, Clearing) the owner picked Night Watch.

## Approach (and alternatives rejected)
- **Colour.** Ink-blue surfaces (pale blue-grey in the light theme), so Nyro is the only warm light on screen. Three colours with one meaning each: blue (`--accent`) for the app's own actions, flame orange (`--lit`) for a streak, green for done. Rejected: Plain Ink (neutral grey, the coldest) and Clearing (spruce green, where green for done sat too close to the ground).
- **Surfaces.** Every surface is a flat tone. Groups are separated by space and a step of tone; panel borders and shadows are gone, and so are the lines between Settings rows. A shadow remains only on what floats: the profile card, the edit-days popover, toasts and the picker's save bar. A line remains only as a field's outline.
- **Stage.** A flat dark tone with one flat floor band and a flat shadow; the gradient, glow and grid are gone and the model's own shader does the lighting. The chips above it are one line of text. The speech line shows while the pointer is on the stage.
- **Icons.** One drawn set (24 px grid, one stroke) in an SVG sprite in `base.html`: hearth, tally, sliders, log out, wave, spin, cheer, arrow, flame. The flame is the only one that fills, and only when lit: filled is sent, outline is a reply owed. The fire emoji stays only where it is the message that gets sent.
- **Type.** Figtree only, six sizes (13, 14.5, 16, 20, 32, 64). Today's count is 64 px.
- **Details that carry data.** Today's chats are tally marks struck in fives (tall and lit: sent; tall and dim: waiting; short: paused). Nyro's level is five rungs, Spark to Legend. The last seven days are stacks of up to four rungs. The sidebar's Nyro line shows the helper version and when chats were last read. Today's panel shows the date.
- **Status as words and shapes,** not pills: a tick and "Sent today", a ring and "Not sent today"; "Group" is a plain word; "New" is a dot and the word.
- **Motion.** Calm: a press, a change of colour, and what opens and closes. Nothing animates on load, the nav marker no longer slides, hover lifts and bounces are gone. Toasts are top right.
- Nyro's model, shaders and behaviour are untouched. No new dependency; CSP unchanged.

- **Navigation, changed the same day at the owner's request ("I kinda like the old nav bar better"):** the left sidebar is gone and the original bar across the top is back: logo on the left, the three tabs in the middle with the pill that slides between them, profile, theme switch and Log out on the right. It stays put while the page scrolls. The sidebar's Nyro link is removed; Settings shows the same facts.

- **Settings, changed the same day at the owner's request ("I do not like the setting one"; picked: too much on one screen, rows look plain):** Download Nyro shows one step at a time. A selector of four steps sits above the card (Check Nyro, Connect or Read chats, Pick chats, Send), each step has Back and Next, and it opens on step 2 once chats have been read, else on step 1. Without the script all four steps show. Every row on Settings is its own card again, with a hairline outline and a numbered circle for the steps. All ids the helper script uses are unchanged.

- **Settings rebuilt, same day (owner: "still dont like the setting, so messy"; build guided by Unslopies 1.7):** the tabs, the step selector, the glance column and the card around every row are gone. Settings is one page of five sections, each with its name and one line on the left and its controls on the right, told apart by space; a quiet "jump" line at the top links to each. Nyro comes first and says in plain words what is true now ("Your chats were read 39 minutes ago.") with the two things to press, Read chats (or Connect) and Check Nyro; the setup help opens under them on a tone of its own and is the only boxed thing on the page. Accounts, What to send and Help are plain lines; Advanced is one collapsed list. Skill rules applied: space before lines, one primary action per zone, status spelled out, settings as plain labelled terms, no pills or toggles. Not run: the interview, the three screenshot takes and the rival critique (the owner asked for a direct rebuild). Every id the helper script reads is unchanged, so Check, Connect, Update, Run, Test and the Help buttons work as before.

- **Settings made minimal, same day (owner: "make it minimal, clean UI, easy to follow"):** one narrow column that fits one screen. Nyro is at the top in plain words: what is true now, then Read chats (or Connect) and Check Nyro, and one quiet line saying what to do next. Below it are four rows, each a name, what is set now, and a chevron, that open in place: TikTok accounts, What to send, Help, Advanced. The two-column sections, the jump links and the yellow warning box are gone; the TikTok terms note is a small line at the foot, with the Nyro version. A link to `#accounts`, `#sending`, `#help` or `#advanced` (the redirects use the first two) opens that row.

- **Settings gets a second navigation bar, same day (owner: "integrate a second nav bar in the setting tab"; placed down the left, one section at a time):** a short list under the page title (Nyro, TikTok accounts, What to send, Help, Advanced) picks one section, which shows beside it; the address keeps the choice (`#sending`), so the redirects after saving still land on the right section. This replaces the four rows that open in place. Nyro is the section it opens on. The Help buttons that say "check" switch back to Nyro. Without the script every section shows.

## Files touched
- `assets/css/app.css`, `assets/css/settings.css` (rewritten)
- `templates/base.html` (sprite, icons), `templates/layouts/auth.html`, `templates/streaks/dashboard.html`, `templates/inbox/inbox.html`, `templates/inbox/edit.html`, `templates/inbox/_picker.html`, `templates/inbox/_profile.html`, `templates/inbox/connection.html`
- `streaks/services.py` (`pet_level` lists the five steps), `streaks/views.py` (passes today's date), `config/pwa.py` (manifest colours follow `--bg` and `--ink`)

## Verification (commands run + results)
- `uv run python manage.py test`: 483 tests pass. `ruff check`, `ruff format --check`: clean.
- Contrast measured in headless Chromium on Dashboard, the three Streaks filters and Settings, both themes: every text at least 4.5:1 (3:1 for 24 px and up). One miss was found and fixed (the level on the light stage, 4.41).
- The 30-check interaction pass: 29 pass; the one that does not is the check for the sliding nav marker, which this look removes on purpose. Nyro's moves (wave, cheer, spin, stroking, fling): no errors, GL context alive.
- Looked at 1280 x 720 and 1440 x 900, light and dark: dashboard, Streaks, picker, Settings (start and Help), sign-in.
- Not checked: a real GPU, Safari and Firefox, a real helper, phones. The skill's interview takes were described in words, not built as three screenshots. Its rival-critique rounds were not run as separate passes.

## Follow-ups
- The Signika font files and their licence file were deleted at the owner's request (nothing uses them any more); only Figtree is left.
- The tally wraps to a second row above about 40 streak chats and is hidden above 60, as before.
