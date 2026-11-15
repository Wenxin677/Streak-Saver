# Nyro's room follows the hour of the day
- Date: 2026-11-14
- Type: feat
- Related: [PROGRESS.md](../../PROGRESS.md) (phase 2), [the bed](2026-11-14-nyro-bed-and-bedding.md), [streaks](../../architecture/components/streaks.md)

## Problem
The room was always night. Its light followed only whether Nyro was asleep or awake.

## Approach (and alternatives rejected)
- **The hour.** One number from 0 to 24, taken from the browser's clock (`clockHour()`). While the room is drawn it is read again about once a minute, and when the tab comes back. It is never counted up from frame times. The hour that is drawn follows the hour that was read smoothly, the shorter way round the clock, so coming back after hours away is a few seconds of sweep and not a jump.
- **Preview.** `?tod=HH:MM` in the address, then a `data-tod` attribute on the pet, then `nyroTime` in localStorage. With any of them the hour stands still. A value that is not an hour is ignored.
- **For tests.** The pet carries `data-tod-phase`: `sunrise`, `morning`, `day`, `afternoon`, `sunset`, `evening` or `night`.
- **The table.** `HOURS` has one row for each hour that has its own look (0, 4:18, 5:30, 9, 13, 17, 19, 21, 22:30). A row holds 29 numbers, named by `TOD`: the sky high and low, the side light (colour, strength, the share left while Nyro sleeps), the light all round asleep and awake, the lamps, the fire, the stars, the string of lights, the clouds, how far it is day, the window patch and its colour, Nyro's glow, and the fireflies. `daylight()` blends the two rows around the hour with a smoothstep. The rows for 0, 4:18 and 22:30 are the same: the room as it was before.
- **Sun and moon.** Each moves on an arc across the window and also gives the direction its light comes into the room. The sun is up from 5:30 to about 19:20. The moon is up from 19:00 to 5:00 and at midnight stands where it was always painted.
- **The window.** The sky is a gradient between two colours of the table. By day there is a sun disc with a glow and a few clouds that drift (one noise tap, two on the best tier). Stars, the moon and the aurora fade out by day.
- **The patch of light.** For each pixel that faces up, the shader goes back along the light to the wall with the window. If it arrives inside the window, the pixel is lit: a rectangle with soft edges and the two bars. The patch moves over the floor and the bed through the day, is orange and long at sunset, and is weak and blue under the moon. Its strength goes to zero as the sun sets, before the moon's comes up. There are no shadow maps; the soft discs under things stay.
- **Mood on top.** How deep Nyro sleeps is still a multiplier. `settle()` multiplies the hour's lamp and fire levels by the old asleep/awake values. `sunlight()` blends the hour's two ambient colours by `mood.gold`, multiplies by `mood.amb`, and scales the side light. So the wake-up lights the room at any hour, and a sleeping room is dimmer than an awake one at the same hour.
- **By day.** Lamps and the string of lights are nearly off, the fire is a low lit hearth, the fireflies are gone, Nyro's aura and its light on the floor are fainter, and its sparks are fewer. An unlit lamp shade shows its cloth (its instance colour is raised on the CPU; the shader is not involved).
- **Packed uniforms.** On the software rasteriser a shader pays far more for reading an input than for arithmetic (measured: one extra `vec3` uniform added to the light cost about 4% of the frame). So the hour's colours travel three to a float, eight bits each (`pack3()` in the script, `three()` in the shader), and positions two to a float, twelve bits each (`pack2()`, `two()`). The light all round and the side light sit in `u_mood.x` and `u_mood.w`, which the shader read before anyway. New uniforms: `u_beam` (both room shaders), `u_sky` and `u_tod` (boxes only). Four more uniform calls per frame.
- **Reduced motion.** The hour is worked out once. There is no timer, no easing, no drift and no twinkle (time does not advance). The single draw gets every uniform.
- **Tiers.** Tier 1 and 2 use the one-tap clouds. On tier 2 the clouds stand still. The stars twinkle on every tier, as they did before.
- **Nyro alone (sign-in page).** None of this runs: there is no `sky` object without a room.
- Rejected: shadow maps (a second pass); a tint on Nyro's body (it sat well in every hour without one, and the sign-in page would have paid for it); a `setInterval` for the clock (the frame loop already knows when it resumes).
- Tried and dropped for cost on the software rasteriser: a side light that swings round with the sun (its direction is fixed, as before; the moving patch shows where the sun is); the patch scaled by the full angle to the sun (it uses how far a surface faces up, so upright faces get none); a roll-off of the brightest light (day levels were lowered instead).

## Files touched
`assets/js/streak-pet.js`.

## Verification (commands run + results)
Playwright Chromium on software GL (SwiftShader), a throwaway database, 1280x720, the hour set with `?tod=`.
- Looked at: 06:00, 09:00, 13:00, 17:00, 19:00, 21:00 and 00:00, asleep and awake; twelve steps from 05:00 to 22:00, asleep and awake; the wake-up at 13:00, 19:00 and 00:00; going to bed at 13:00 and 19:00; reduced motion at 13:00 and 00:00. Day reads bright with a blue sky, sun, clouds and a barred patch of light; sunrise and sunset are warm; no banding or black patches seen.
- Night against the captures of the bed change: mean difference 0.57 of 255 asleep and 0.60 awake (the stars twinkle and the fireflies move between captures; the moon's patch on the floor is new).
- No pops: a node harness stepped `daylight()` through the day in steps of 3.6 s; no value moves more than 0.0011 per step. In the wake-up, the largest change of the wall's mean brightness between captures 0.4 s apart is 11 of 255 at 13:00 and 17 at 00:00, both at the celebration flare, which was there before.
- A sleeping room is dimmer than an awake one at the same hour: wall mean 75 asleep to 94 awake at 13:00, 50 to 102 at 19:00, 45 to 114 at 00:00.
- Console: no errors or shader logs in any run. `data-tod-phase` read back as expected.
- Reduced motion: two captures 3 s apart are identical, asleep and awake, at 13:00 and 00:00. The sign-in page's Nyro is pixel-identical to the committed script.
- Lost context: after `loseContext()` and `restoreContext()` all five programs link again (5 before, 10 after, no failure) and the room draws.
- Per frame, committed script against this one: 3 instanced room draws both; instances and the `bufferSubData` size unchanged; uniform calls about 4 more; JS heap flat (about 2 MB).
- **Frame time: over the target.** Render time per frame (each frame followed by a one-pixel `readPixels`), median of 40 frames, best of four runs, committed script against this one in one session: 00:00 asleep 167.8 to 190.0 ms (+13%), 13:00 asleep 166.3 to 186.4 (+12%), 13:00 awake 198.2 to 219.1 (+11%), 00:00 awake 196.7 to 215.7 (+10%). The target was about +5%. By taking parts out: the patch of light is about 5 points, the new sky in the window about 5 (the clouds about 3 of them), the rest about 1. A first version with plain uniforms was +23 to +27%. This is a CPU rasteriser; not measured on a real GPU.
- `DEBUG=1 uv run python manage.py test streaks`: 75 tests pass. `uv run ruff check .`: clean. `node --check assets/js/streak-pet.js`: clean.

## Follow-ups
- Frame time on the software rasteriser is about 10 to 13% over the committed script, not the 5% aimed for. Measure on a real GPU and on a phone (phase 7) before deciding what to cut; the clouds and the patch are the two parts that can go.
- Things do not block the patch of light: it shows on the floor under the bed's edge and on the far side of furniture. Upright faces get none of it.
- Phase 3 paints the street outside; the sun now sets into a plain sky.
- Phase 6 adds a control for the preview hour. Until then it is the address or localStorage.
- The clock is the browser's. An account time zone is an open decision in PROGRESS.md.
