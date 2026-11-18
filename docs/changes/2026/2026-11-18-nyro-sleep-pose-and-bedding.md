# Nyro's sleep pose, pillows and blanket
- Date: 2026-11-18
- Type: fix
- Related: [nyro-bed-and-bedding](2026-11-14-nyro-bed-and-bedding.md), [PROGRESS.md](../../PROGRESS.md)

## Problem
Asleep, Nyro lay with its pointed tip on the pillow and its round end under the duvet. The painted face turned with the body, so the eyes and mouth stacked sideways. The arms and feet showed as bumps on top. The pillows were flat slabs cutting into the body, and the duvet was a row of tall stiff tubes beside the head.

## Approach
- **Roll the other way.** `BED.lie` is -1.75 and `BED.x` -1.88, so the round end (the face) rests on the top pillow and the tail runs under the duvet. `BED.raise` 0.65 sinks the head a little into the pillow. Nyro is a little rounder asleep (`want.squash` 0.88).
- **Upright face.** A new uniform `u_face` (`roll * tuck`) turns the painted face back against the roll while tucked in. Awake, `tuck` is 0, so the face is unchanged.
- **Limbs and tail.** Arms and feet shrink to nothing while tucked in. A new `u_still` stops the tail sway while tucked in.
- **Pillows.** `PILLOW` is `[0.52, 0.115, 0.095]`; the top pillow is bigger and plumper, the lower one thinner and wider.
- **Blanket.** Tucked lobes are lower and softer (the mound stays well below the head), the cream turned-back edge shows under the chin, and the hanging pleats follow the lobes each frame instead of staying at the flat positions.
- No new instances, draw calls, assets or dependencies.

## Files touched
`assets/js/streak-pet.js`.

## Verification (commands run + results)
Playwright Chromium on software GL, throwaway database, 1280x720 and 2x close-ups.
- Looked at: asleep cold and warm (heat 0.95), the wake-up, the awake hop onto the bed, reduced motion.
- Reduced motion: two captures 3 s apart identical, asleep and awake.
- Console: no errors or shader logs.
- `node --check assets/js/streak-pet.js`: clean. `DEBUG=1 uv run manage.py test streaks`: 75 tests pass. `uv run ruff check .`: clean.

## Follow-ups
- Not checked: a real GPU, a phone, frame time, level 4, the going-to-bed hop (the harness starts already asleep), and the pillow dent in bright light.
- The lobe seams still read as quilting, and the cream edge is slightly pink in the dim room.
