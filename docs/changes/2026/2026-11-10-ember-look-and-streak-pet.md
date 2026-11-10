# Ember look and the streak pet
- Date: 2026-11-10
- Type: feat
- Related: [streaks](../../architecture/components/streaks.md)

## Problem
The owner asked for a cleaner design for the whole app and a 3D model of a streak on the dashboard. From four drafts the owner picked the one with a pet, and asked for a bigger flame when every streak is sent and for animations on the model.

## Approach (and alternatives rejected)
- **Look.** The palette tokens in `app.css` change value, so every page (dashboard, Streaks, Settings, sign-in, error pages) follows: warm paper background, one ember accent (`--views`) in place of blue, hairlines (`--shadow`) in place of drop shadows, Signika for headings. The top bar loses its floating card. Settings keeps its own tokens; only its neutrals are warmed to match. Rejected: rewriting each page's markup, which is far more change for the same result.
- **Dashboard.** The hero with the ring and the four stat cards is replaced by the pet's stage beside one headline, today's count, one dot per streak chat (sent, waiting, paused; hidden above 60 chats) and Send now. The same figures stay on the page as one line. Top streaks is a plain list with a state dot.
- **Pet (Ember).** `streak-pet.js` draws it in plain WebGL 2: one grid mesh shaped in the vertex shader into the body, feet and arms; the face is painted in the fragment shader. Rejected: three.js, a new dependency of about 600 KB for one model. No inline styles or scripts, so the CSP is unchanged.
- **Mood.** `services.pet_mood(replied, waiting)` gives the mood and a heat from 0 to 1: asleep (nothing sent), chilly (some left, heat 0.35 to 0.75), happy (all sent, 1.0), idle (no streak chat, or all paused). The view puts it in `data-heat`; the script only reads it.
- **All sent.** At heat above 0.75 two see-through flame shells burn behind the body (wisps torn by a moving pattern, fading at the tip), the sparks double, the stage glows, and the pet hops on its own every few seconds.
- **Animations.** Grows in on load; breathes (slow asleep, quick awake); blinks; looks at the pointer, eyes included; drag to turn, it eases back; tap for a hop with a full turn and an open-mouth smile; shivers when chilly; "z"s rise when asleep. With `prefers-reduced-motion` it is one still frame.
- Without WebGL 2 the stage shows a flame emoji. The GL context is freed when htmx swaps the dashboard out, and the loop stops while the pet is off screen or the tab is hidden.

## Files touched
- `assets/js/streak-pet.js` (new), `assets/css/app.css`, `assets/css/settings.css`, `assets/js/ui.js` (ring and stat-card code removed)
- `templates/streaks/dashboard.html`, `templates/base.html`
- `streaks/views.py`, `streaks/services.py` (`pet_mood`), `streaks/tests/test_views.py`
- `config/pwa.py` (manifest colours follow `--bg` and `--ink`)

## Verification (commands run + results)
- `uv run python manage.py test`: 477 tests pass (4 new: the pet's mood on the dashboard and `pet_mood`).
- `uv run ruff check .` and `uv run ruff format --check .`: clean.
- Run locally with 14 sample streak chats and looked at in headless Chromium (software WebGL): the dashboard asleep (phone, dark), chilly and happy (desktop, light and dark), a tap hop, a tab swap away and back, Streaks, Settings and the sign-in page. No console or CSP errors.
- Not checked: a real phone or a real GPU, Safari, and Send now ending on the dashboard with the laptop helper.

## Follow-ups
- "Ember" is a fixed name; let the owner rename the pet if wanted.
- `app.css` still carries sections from the project it was copied from (posts, schedule, inventory); they are unused here.
