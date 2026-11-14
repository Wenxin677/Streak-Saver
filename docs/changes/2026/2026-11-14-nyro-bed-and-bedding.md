# Nyro's bed: layered bedding, a quilt, and breathing
- Date: 2026-11-14
- Type: feat
- Related: [PROGRESS.md](../../PROGRESS.md) (phase 1), [streaks](../../architecture/components/streaks.md)

## Problem
The bed in Nyro's room was three smooth ellipsoids on a box. The blanket's stripes pinched at its ends, its mound went through the footboard, and nothing on the bed moved while Nyro slept.

## Approach (and alternatives rejected)
- **Rounded boxes from the ball mesh.** The fourth value of an instance's `i_fx` was free. Above 0 it presses the ball towards a box in `ROOM_VS` (a superellipsoid, with its own normal). The mattress, sheet, pillows, duvet and throw use it. At 0 a piece is the plain ball it was, so nothing else in the room changes.
- **The bed.** Four posts, two side rails, a slat base, a headboard and a footboard panel with a cap each (11 boxes, was 3). A mattress with a fitted sheet over it, two pillows of different size and angle, a duvet (a flat layer, two folds and two hanging pieces), a turned-down top sheet, and a throw across the foot (12 balls, was 3).
- **Three new materials in `ROOM_FS`** (8 quilt, 9 cotton, 10 knit; 0 to 7 are untouched). The patterns are laid out in room space (`v_w`): along the bed, and across it and on down the hanging side, so they run on from one piece to the next and do not pinch. The quilt has diamond cells with a shading dip, a lit side, dashed stitches and a small colour change per cell. Cotton has a weave, slow creases, a sheen at grazing angles, and on a pillow a seam and a dent. All three darken where the cloth turns away from above.
- **Clipping.** Every duvet piece ends before the footboard (x = -0.80). Nyro now lies a little further up the bed and flatter (`BED.x` -1.2, `BED.lie` 1.25), with its feet at the height of the duvet top (`BED.y` 0.46), so the mound covers the feet and belly and stops short of the face. Awake, Nyro hops on top of the duvet. The floor shadow and the `blocks[]` entry follow the new footprint.
- **Breathing.** `figure()` gives the one wave that already drives Nyro's squash (`wave`). `drawRoom()` uses it to swell the two duvet folds and press the small pillow, scaled by `pose.tuck`. Under reduced motion time does not advance, so the wave stays 0.
- Rejected: cloth simulation (cost, and the per-frame instance upload already exists); a new mesh for the mattress (the ball mesh with one exponent does it); patterns in each piece's own space (they pinch, and do not join across pieces).

## Files touched
`assets/js/streak-pet.js`.

## Verification (commands run + results)
Playwright Chromium on software GL (SwiftShader), a throwaway database, 1280x720.
- Looked at: asleep, awake, going to bed, the wake-up, hopping on the bed, standing in front of it. No piece goes through the footboard; the face and the "z"s are clear.
- Console: no errors, no shader logs, in every run.
- Reduced motion: two captures 3 s apart are identical, asleep and awake. The sign-in page's Nyro is pixel-identical to the old script under reduced motion.
- Draw calls: 3 instanced room draws per frame, as before. Room instances at level 2: 47 before, 64 now (68 at level 4). One `bufferSubData` per frame: 2,632 bytes before, 3,584 now. JS heap flat (about 2 to 4 MB).
- Frame time on software GL, same session, old script against new, asleep: about 203 to 222 ms before, about 245 to 270 ms now. This is a CPU rasteriser, so it only says the room costs more to shade, by roughly a fifth there. Not measured on a real GPU.
- `DEBUG=1 uv run python manage.py test streaks`: 75 tests pass. `uv run ruff check .`: clean.

## Follow-ups
- Measure on a real GPU and on a low-end phone (phase 7).
- The quilt pattern is fixed in the room, so it slides a little on the mound while the duvet rises during tucking in.
- Material 4 (the old striped blanket) is no longer used by any piece.
