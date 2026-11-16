# Nyro 3D world upgrade: plan and progress

Status: Phases 0, 1 and 2 done (all reviewed APPROVE; real-GPU checks still open). Phase 3 next. Open decisions at the end are proceeding on the stated defaults.

## 1. Assessment of the current scene

- One file, `assets/js/streak-pet.js` (about 1,780 lines): plain WebGL2, no library, no dependency.
- Nyro is a flame creature (blob body, feet, arms, flame shells). It has no ears or tail.
- The room is `furnish(level)`: about 50 instanced boxes and ellipsoids in 3 instanced draws. Floor planks, rug, wall panelling, bricks, fire, window, string lights, portrait and aurora are painted in `ROOM_FS`. Soft shadows are faked with discs (material 7). There are no shadow maps.
- The room is always night. Brightness follows only Nyro's `dim` (asleep versus awake).
- The camera is fixed (`HOME`). The window is painted on the back wall at (-0.2, 1.3), half-size 0.46 x 0.44.
- The sleep lock: the server sets `pet_locked = waiting > 0` (`streaks/views.py:44`). The template writes `data-locked`. The client reads it once into a closure constant, and `awake()` (js:1218) is the single gate. This is a UX rule only; nothing server-side depends on it.
- Baseline (software GL, relative only): 16-20 draw calls, about 65 instances, flat 4 MB heap, no console errors. Cost is fill-rate bound. Screenshots: `/tmp/claude-0/-home-user-Streak-Saver/8f095594-deb6-579c-9ded-be1b090acf51/scratchpad/baseline/`.

## 2. Visual weaknesses

Bed: mattress, pillow and blanket are three smooth ellipsoids with no seams, folds or edge definition. The blanket pattern pinches at the poles. The footboard cuts through the blanket mound.
Room: books are thin slabs; vase, cup and plant are plain ellipsoids; walls are flat; there are no curtains, nightstand, clock, skirting or frames. The window shows a static sky only. The scene never changes with time.

## 3. Design decisions (the architect's recommendations)

| Topic | Decision | Reason |
|---|---|---|
| Engine | Stay on the existing WebGL2 renderer. No Three.js. | No new dependency (rule), and the engine already has instancing, tiers and the sleep state machine. A port would risk the streak and lock behaviour. |
| Bedding | Rebuild as layered instances (sheet, duvet lumps, throw, two pillows) plus a world-space quilt material. Breathing is a per-frame CPU update of those instances, in phase with Nyro. | Cloth simulation is not justified; the per-frame instance upload already exists. |
| Time of day | Browser local time by default, with a `?tod=HH:MM` and localStorage override for preview. One fractional hour drives a keyframe table. CPU interpolation, uniforms into `ROOM_FS`. | No backend change. `dim` stays as a multiplier on top, so the wake-up still lights the room. |
| Window light | A sun-direction light plus a window-shaped light patch on the floor, computed in the room shader. No shadow maps. | A few ALU ops, no extra pass. |
| Exterior | Parallax layers painted inside the window opening in the fragment shader: sky, skyline silhouettes, lit windows, streetlight glows, cars as moving light dots, clouds, birds, rain. | Instanced geometry behind the wall would need the wall cut open and more instances re-uploaded each frame. The camera never moves, so painted depth reads correctly. |
| Weather | Clear, cloud, rain, storm as a manual or day-seeded state. No network call. No audio (the app has none). | No weather data source exists. |
| Nyro animation | Breathing, blink, dream twitches, 3D Zzz and dream bubbles, idle looks toward window and fire. Ears and tail are replaced by flame-tip droop and arm or foot twitches. | Nyro has no ears or tail. |
| Interactions | New controls are real buttons in the `.pet-acts` group (keyboard, 44 px, `aria-pressed`), disabled while locked. Every one goes through `awake()`. State mirrored to `data-*` attributes for tests. | Keeps one gate and closes the bypass paths found in the audit. |
| Fable | Reserve for the shader and engine core of Phases 1 to 3 only. Everything else uses Sonnet or Opus. | As instructed. |

## 4. Phases

| # | Phase | Owner | Status |
|---|---|---|---|
| 0 | Inspection, audits, baseline | Sonnet agents | Done |
| 1 | Bed and bedding: layered bedding, quilt material, bed frame, breathing, blanket and footboard clipping fix, shadow disc | Fable for the material and instance work, Sonnet for tuning and checks | Done, reviewed APPROVE (not yet checked on a real GPU) |
| 2 | Time-of-day lighting: tod keyframes, sky, sun and moon, window light patch, smooth transitions | Fable | Done, reviewed APPROVE (+10-13% frame time on software GL, over the 5% target; measure on a real GPU) |
| 3 | Window and exterior: parallax street, cars, birds, clouds, weather, rain on glass, curtains | Fable | Pending |
| 4 | Bedroom details: nightstand, clock, books, plants, frames, skirting, wall and floor materials, with `blocks[]` and `SPOTS` entries | Sonnet | Pending |
| 5 | Nyro animation: dream, bubbles, 3D Zzz, idle looks, wake polish | Sonnet | Pending |
| 6 | Interactions: lamp brightness, fire level, curtains, weather and time preview, all behind the lock | Sonnet | Pending |
| 7 | Polish and performance: tier ladder with step-up, tier-aware room work, final measurements | Sonnet and the performance engineer | Pending |

Each phase ends with: browser check against the baseline screenshots, console clean, lock tests green, `uv run python manage.py test`, an independent code-reviewer verdict (APPROVE or REJECT), then a docs entry.

## 5. Performance budgets (from the performance engineer)

Draw calls at most 30 / 22 / 16 for tiers 0 / 1 / 2. Room instances at most 120 / 80 / 60. JS frame work under 2 ms with no new per-frame allocation. The street scene is at most about 40 ALU ops and freezes to a static sky at tier 2. Rain is 0 / 120 / 300 particles for tiers 2 / 1 / 0. The tier ladder must step back up (down at 24 ms, up at 12 ms for 5 s) and scale room work, not only pixel ratio. Real-GPU numbers are still to be measured.

## 6. Risks to watch

- `dim` must stay a multiplier on time-of-day values or the wake-up choreography pops.
- New `want.*` keys must be in `REST`; new ambient effects must not call `go()`.
- Reduced motion (`still`): static time-of-day, no weather animation, and every draw must receive new shared uniforms or the room renders black.
- Every new solid object needs a `blocks[]` entry; every new clickable needs a `SPOTS` entry.
- The lock can be stale for up to 10 minutes after a tab was hidden (existing behaviour, unchanged).
- No automated tests cover the pet JS yet; Phase 6 adds browser tests using the `data-*` mirrors.

## 7. Open decisions for the owner

1. No reference screenshot or `context.md` was attached or found in the repo. I used the live scene render instead. Say if the attached image shows something different.
2. Confirm staying on the existing WebGL2 engine (no Three.js).
3. Confirm Nyro keeps its flame body, so "ears and tail" become flame and arm movements.
4. Time of day follows the browser's clock. Say if it should follow the account time zone instead.
