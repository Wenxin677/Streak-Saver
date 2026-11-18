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

## Second pass: a red fire blanket that covers Nyro's lower half
Owner report: the blanket did not cover half of Nyro, and should be a red fire blanket.
- **Coverage.** The tucked duvet lobes start at Nyro's middle, just below the chin, and run to about x -0.91 (short of the footboard at -0.80). They are thicker, so the mound tops out near y 0.66, below the head. The whole lower half and the tail are hidden, cold and warm. The flat (awake) values are unchanged.
- **Colour.** The duvet and its hanging pleats are deep red; the turned-back first lobe is ember gold. In the quilt material (8) the red glows orange in wavy flame tongues towards the seams and edges, with sparse ember flecks, orange-gold stitching and orange hem piping. The knitted throw (10) is a dark neutral so it does not clash.
- No new draw calls, instances, assets or dependencies.
- Looked at on software GL: 2x close-ups cold and warm (heat 0.95), the 1x stage, the wake-up, the awake hop onto the bed. Reduced motion: two captures 3 s apart identical, asleep and awake. Console clean. `node --check`, 75 `streaks` tests and `ruff check .` pass.
- Not checked: heat levels between 0 and 0.95, a real GPU or phone, frame time. The orange flame streaks on the mound and the ember edge by the chin were judged from screenshots only.

## Third pass: the blanket drapes over Nyro's back
Owner report: the blanket still did not cover half of Nyro. The pass before covered only the lowest part (Nyro's back and tail showed above it); a first retry overshot into a tall wall that hid the right eye.
- `QUILT.lobes` has a sixth value per lobe, how far it stands up when tucked (`lift`); the tuck loop sets the lobe's height to `QUILT.y + lift * tuck`. The four lobes now slope down from the ember edge near Nyro's middle to the foot, wide enough to overlap, so the top line follows Nyro's back and hides it to the tail tip, cold and warm.
- The ember edge starts clearly right of the mouth and right eye and just right of the lowest "z". Awake (flat) values are unchanged.
- Looked at on software GL: 2x and 1x asleep, cold and warm (heat 0.95), the wake-up frames, awake frames. Reduced motion: captures 3 s apart identical, asleep and awake. Console clean. `node --check`, 75 `streaks` tests and `ruff check .` pass.
- Not checked: heat levels between 0 and 0.95, a real GPU, whether the blanket peak clips the lowest "z" while it bobs, and a clean capture of the awake hop onto the bed (one frame only, at 1.3 fps).
- The ember edge is the tallest, steepest part and reads as a fold.
