# Nyro: a real flame, more moves, a level; dashboard growth panel; Settings as tabs
- Date: 2026-11-11
- Type: feat
- Related: [streaks](../../architecture/components/streaks.md), [the laptop layout](2026-11-10-laptop-redesign-nyro.md)

## Problem
The owner asked for more from Nyro (better animation, a better flame, more to do with it), a richer dashboard, and a different layout for Settings. The flame was two shells shaped by sine waves and showed only when every streak was sent; Nyro had one move (a hop) and one idle sway.

## Approach (and alternatives rejected)
- **Flame.** Three shells instead of two, eaten by rising noise in the fragment shader so tongues break off towards the tip, coloured from red at the edge to white-hot at the base. It burns from chilly upwards (a pilot light) and is full when all is sent. The flame and the tip of the body trail behind a turn. The body has a slow glow from inside and a hot rim. Rejected: a particle-only flame, which costs far more points for a worse silhouette.
- **Moves.** On its own, every few seconds while awake: wave, peek left and right, bounce, stretch. A click still hops with a full turn and now throws a burst of sparks. A fling keeps Nyro turning, then it settles facing front. Stroking it (the pointer rubbing over the body) or a double click makes it close its eyes into arches, blush and give off hearts. Asleep, a touch wakes it for a few seconds. When a tab draws Nyro warmer than the last time (a send went through), it cheers.
- **Buttons.** Wave, Spin and Cheer beside the model (`data-pet-act`), and a line Nyro says for the mood.
- **Level.** `services.pet_level(best_streak)`: Spark (0), Flame (7), Blaze (30), Inferno (100), Legend (365 days). The view passes it; the model gets `data-level` and one ember circles it per level.
- **Dashboard.** A "Nyro's growth" panel: the level, progress to the next, and seven bars for the streak chats sent to on each of the last seven local days (`services.week_sends`, one query). Bar heights are five classes, so no style attribute is needed.
- **Settings.** The sections are tabs across the top; under them the panel sits beside a glance column (setup progress, facts about Nyro, the TikTok terms note, visible on every section). Rejected: keeping the section list at the side, which the owner asked to change.
- The model's geometry and face are the same; no new dependency; CSP unchanged. With `prefers-reduced-motion` it is still one frame.

## Files touched
- `assets/js/streak-pet.js`, `assets/css/app.css`, `assets/css/settings.css`
- `templates/streaks/dashboard.html`, `templates/inbox/connection.html`
- `streaks/services.py` (`pet_level`, `week_sends`), `streaks/views.py`, `streaks/tests/test_views.py` (6 new tests)

## Verification (commands run + results)
- `uv run python manage.py test`: 483 tests pass. `ruff check`, `ruff format --check`: clean.
- Headless Chromium (software WebGL), 1280 x 720 and 1440 x 900, light and dark: asleep, chilly and happy; Wave, Cheer, Spin, stroking (hearts), a fling; every Settings tab. No console or shader errors, GL context alive after all moves. The 30-check pass from the laptop layout still passes.
- Not checked: a real GPU (frame rate with three flame shells), Safari and Firefox, the cheer after a real send, phones.

## Follow-ups
- The seven-day bars count only chats that still have a streak today.
