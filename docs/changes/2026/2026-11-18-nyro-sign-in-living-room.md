# Nyro's living room on the sign-in page
- Date: 2026-11-18
- Type: feat
- Related: [the bed](2026-11-14-nyro-bed-and-bedding.md), [time of day](2026-11-14-nyro-time-of-day.md), [streaks](../../architecture/components/streaks.md)

## Problem
The sign-in page showed Nyro alone on a flat floor, while the dashboard shows it in a room. The first screen a visitor sees was the plainest one.

## Approach (and alternatives rejected)
- **Same renderer, a second room.** The pet's markup gets `data-room="login"`. `streakPet()` reads it (`login`), and `furnish(level, variant)` returns a different set of pieces from a new `lounge()` function: plank floor and rug (painted by the floor shader as before), back wall with the window, a desk with an open laptop, a mug and a chair, a sideboard with books and a plant, a floor lamp, a big corner plant and a pouf. The pieces are about 60 instances, inside the existing budget. A bare `data-room` and any unknown value still give the dashboard room, which is unchanged.
- **Sizes.** The owner asked for a bigger desk and bigger pieces so they read clearly: desk about 1.3 times the first sketch, chair 1.25, sideboard 1.15, corner plant 1.3 (nine leaves), pouf 1.15, a larger lamp shade and mug, and the laptop at 0.42 m wide. Positions were tuned from real renders at 1280x720 and 1440x900 so nothing clips, nothing hides the laptop screen and nothing overlaps Nyro or the rug.
- **The laptop screen** is a new material 13 in the box shader, painted per pixel (bezel, flame logo, chat list, two chat bubbles, input bar). No texture, canvas, uniform or instance float was added. The lid stands upright, because a tilt would need another instance float.
- **Lamp.** The shader's lamp light is fixed at (2.0, 0.98, -0.15), so the one floor lamp stands there and the left lamp starts off.
- **Behaviour.** Nyro stays on the rug: on its own it waves, peeks, bounces, stretches or tilts, and sometimes visits the lamp, the window or the laptop and walks back (`LOGIN_SPOTS`). Clicking the lamp toggles it, the laptop makes Nyro look at the screen and cheer, the window makes it look out. There is no fireball, so no chase. No fire, no bed, no sleep: the page has no `data-locked`, `data-level` or storage use.
- **Light.** The same clock-driven daylight as the dashboard (`?tod=` works). The page's light or dark theme does not change the room; whether it should is an open question for the owner.
- **Rejected:** a Three.js scene (a new dependency for one page), new uniforms or textures (cost on software GL), a separate script (duplicates the renderer).

## Files touched
- `assets/js/streak-pet.js`: `lounge()`, `LOGIN_SPOTS`, material 13, the `login` branches, guards for the missing toy, pillow and duvet.
- `templates/layouts/auth.html`: `data-room="login"`, new canvas label and hint text.
- `accounts/tests/test_accounts.py`, `accounts/tests/test_login_room.py`: the page markup, and the room in a real Chromium.

## Verification (commands run + results)
- `node --check assets/js/streak-pet.js`: pass. `uv run ruff check .` and `uv run ruff format --check .`: pass. `makemigrations --check --dry-run`: no changes.
- `DEBUG=true TIKTOK_ADAPTER=fake uv run python manage.py test`: 523 tests OK, none skipped, including the two new browser tests (Chromium with SwiftShader).
- Dashboard unchanged: `/?tod=13:00` and `/?tod=00:00` at 1280x720 with reduced motion, before and after the change: the screenshots are byte-identical (`cmp`); two captures before the change were also identical to each other.
- Frame time, median of 40 `requestAnimationFrame` gaps on software GL at 1280x720, 13:00, three rounds: sign-in room 233.3, 233.3, 216.7 ms; dashboard room 250.0, 250.0, 250.0 ms. The sign-in room is not slower.
- Screenshots of `/login` at 13:00 and 00:00, light and dark page theme, 1280x720, and at 1440x900: all pieces in frame, laptop screen readable at 4x zoom, Nyro's feet on the rug, nothing overlapping Nyro, console clean (apart from the browser's own `/favicon.ico` request).
- Clicks on a real page: the lamp toggles off, the laptop and window make Nyro walk to them and perform the visit, no chase.

## Follow-ups
- Decide whether the room should follow the page theme (light or dark) and not only the clock.
- Mobile widths were not checked (out of scope for this change).
- At the lamp, Nyro stands partly behind the pouf; a small move of the pouf would fix it.
