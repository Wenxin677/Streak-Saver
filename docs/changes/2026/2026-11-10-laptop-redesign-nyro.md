# Laptop layout for every page; the 3D model is named Nyro
- Date: 2026-11-10
- Type: feat
- Related: [streaks](../../architecture/components/streaks.md), [the model's first version](2026-11-10-ember-look-and-streak-pet.md)

## Problem
The site was laid out as one narrow centred column under a top bar, so a laptop window was mostly empty and every page needed scrolling: the 3D model sat in a 340 px box, the Streaks page stacked a title, a note, an alert, the tabs and Send now above the list, and Settings carried its own colours. The model was called Ember while the helper it stands for is called Nyro.

## Approach (and alternatives rejected)
- **Shell.** A fixed sidebar (brand, the three tabs with icons, a Nyro card that opens Settings, profile, theme switch, log out) and the page beside it, up to 1440 px wide. The sliding tab pill now moves in both directions (`ui.js`). Rejected: keeping the top bar, which spends height, the scarce side of a laptop screen. Below 900 px the sidebar folds into a strip on top so nothing breaks; no other phone work was done, and the phone tab bar is gone.
- **Dashboard.** Nyro's stage fills the window's height and stays in place while the right column scrolls: mood and warmth chips on top, the model in the middle, the headline, today's line and Send now on a glass panel below. The right column holds Today (count, bar, one dot per chat, four figures), Top streaks (with pictures) and Shortcuts. The model itself is untouched: `streak-pet.js` changed only in its first comment. Its canvas now fills the stage, so the model is about 80% larger at 1440 x 900.
- **Streaks.** Title and the three filters on one line; the list or the picker on the left; Send now, the new-chat and rename questions and the notes in a panel on the right that stays in view. A paused chat keeps its column in a list with tick boxes.
- **Settings.** The same tokens as the rest of the site (`settings.css` no longer defines its own colours); numbered step badges; the section list is a card beside the panel. The section follows the address when only the `#hash` changes.
- **Sign-in, sign-up.** The form beside Nyro at full heat. **Error pages, profile card, toasts, popover**: same look. Toasts moved to the bottom right, and toasts from one script stack in one box.
- **Name.** Ember is Nyro in every heading, label and description. Nyro was already the helper's name; the model is now its face.
- **Tokens.** One accent (`--accent`), neutral surfaces, light and dark. `app.css` was rewritten: the sections copied from the project this one started from (posts, schedule, inventory, insights, mascot) were unused and are gone (1374 lines to about 570). No new dependency, no inline styles, CSP unchanged. Warmth and today's progress use `<progress>`, so no number needs a style attribute.

## Files touched
- `assets/css/app.css`, `assets/css/settings.css` (rewritten)
- `templates/base.html`, `templates/layouts/auth.html`, `templates/streaks/dashboard.html`, `templates/inbox/inbox.html`, `templates/inbox/edit.html`, `templates/inbox/connection.html`
- `assets/js/ui.js` (pill in two directions), `assets/js/app.js` (one toast box), `assets/js/settings.js` (`hashchange`), `assets/js/streak-pet.js` (comment)
- `config/pwa.py` (manifest colours follow `--bg` and `--ink`), `streaks/tests/test_views.py` (the headline says Nyro)
- No view, model, URL or helper code changed.

## Verification (commands run + results)
- `uv run python manage.py test`: 477 tests pass. Two failed on the first run and were fixed in the templates, not the tests: Streaks must name the account in bold when there are several, and the dashboard must not say "What to send" (the shortcut is called "Change the message").
- `uv run ruff check .`, `uv run ruff format --check .`, `makemigrations --check --dry-run`: clean.
- Run locally with 14 sample streak chats and 8 others, in headless Chromium (software WebGL), at 1280 x 720, 1366 x 768, 1440 x 900 and 1920 x 1080, light and dark: dashboard in all four moods and not connected, Streaks (three filters), the picker, Settings (five sections), sign-in, the offline page. No page scrolls sideways.
- A scripted pass of 30 checks, no console or CSP errors: the model renders on sign-in and dashboard, hops on a click, turns on a drag and comes back after a tab swap; tab pill; tick two chats ("Send to 2 selected"); Send now with no helper (error toast); edit streak days; remove and undo; picker search, Lit filter, count and Save; profile card; theme switch; each Settings section; Check Nyro with no helper (setup box); save send settings; add an account; log out.
- Not checked: a real GPU, Safari and Firefox, a real helper (Send now, Read chats and Update ending well), profile pictures from TikTok, and phones (out of scope).

## Follow-ups
- The sidebar's Nyro card is a link; it could show whether the helper is running.
- `autoread.js` still builds its own toast box (it stacks above the shared one).
