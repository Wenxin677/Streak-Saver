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

## Second pass: a bed that reads as cloth and wood
The first version read as smooth stacked blobs. This pass keeps the same engine and adds no dependency or asset.
- **Duvet.** Four long lobes across the bed instead of two folds; the first is the cream turned-back edge. Each lobe hangs on down the open side as its own pleat, ending in a rolled hem with a line of piping. Tucked in, the lobes widen and rise into one mound (`QUILT`), shifted a little towards the foot so Nyro's face stays clear. Stitched across, each lobe is a row of puffs.
- **Folds from a height.** The bedding branch builds a height for each pixel (puffs, slow wrinkles, pleats on hanging cloth, ridges that run out from where Nyro lies) and bends the normal by its screen-space slope. The same height darkens the hollows, so the folds still read in the dim room where the light is nearly flat. Seen edge on, the height is faded out, because there it only broke up into blocks.
- **Patterns no longer slide.** `ROOM_VS` now passes each piece's own position (`v_q` in metres, `v_l` from -1 to 1). Every cloth pattern is laid out on that, not in the room, so it stays put while the duvet rises.
- **Pillows.** A pillow is shaped in `ROOM_VS`: fat in the middle, thin at a seam round its edge, corners pulled out to a pinch. The shader adds a piped seam, creases from the corners, a weave, and a dent under Nyro's head while tucked in. The big one no longer touches the headboard.
- **Mattress, sheet, frame.** The mattress has its own material (11): two lines of piping and tufting on its side. The sheet overhangs it with a darker gathered hem, and is shaded under the pillows, along the duvet's edge and around Nyro. Wood is material 12: grain along the piece and lighter worn edges. Posts, caps and the head and foot panels are rounded pieces now, with a knob on each head post. A second, tighter shadow sits under the bed.
- **Removed.** The separate turned-down sheet strip (the tab under Nyro's chin) and the second lump of the old mound.
- **Cost.** `ROOM_FS` is now built three times, once per draw (boxes, balls, shadows), each with only the materials its shape can have. On the software rasteriser every pixel was paying for every material; now a floor pixel does not pay for cloth. The fire's flicker is worked out once per vertex instead of per pixel, and the rug's noise only inside the rug. Still 3 instanced room draws. Programs: 3 before, 5 now.

### Verification of the second pass
Playwright Chromium on software GL (SwiftShader), a throwaway database, 1280x720.
- Looked at: close-ups at 2x asleep and awake, the full stage at 1x asleep and awake, going to bed, the wake-up, reduced motion. Face and eyes clear in every frame; nothing through the footboard.
- Console: no errors or shader logs in any run.
- Reduced motion: two captures 3 s apart are identical, asleep and awake. The sign-in page's Nyro is pixel-identical to the committed script.
- Frame time, same session, committed script against this one, two runs each: asleep 257 and 252 ms before, 233 and 237 ms now; awake 338 and 298 ms before, 265 and 287 ms now. A CPU rasteriser, so only relative. Not measured on a real GPU.
- Room instances at level 2: 64 before, 71 now. One `bufferSubData` per frame: 3,584 bytes before, 3,976 now. Uniform calls per frame: about 124 before, 141 now (three programs). JS heap flat (about 2 MB).
- `DEBUG=1 uv run python manage.py test streaks`: 75 tests pass. `uv run ruff check .`: clean. `node --check assets/js/streak-pet.js`: clean.

### Second pass, fixes: smooth seams and matte cotton
Owner feedback on the committed pass: stepped pillow seams, and a glossy, streaky sheet and pillows.
- **Steps.** They came from the screen-space slope of the fold height, not from the mesh: on the pillows it was noisy at the foreshortened edge, and the creases used `abs()`, which has a kink. The slope is now faded out sooner on cotton (it needs to face the eye), and the creases use a smoothed `abs`. A finer ball mesh was not needed, so no ball costs more and there is still one ball draw.
- **Pillow shape per pixel.** `ROOM_VS` also passes the plain ball position (`v_u`) and the radii (`v_r`). For a pillow only, `ROOM_FS` works out the position on the piece, the piping and the normal from them for every pixel (the seam is a soft crease), so the paint is not tied to the 24x14 mesh.
- **Matte.** The brightening at grazing angles is removed. A pillow has a lower, flatter diffuse term, so it no longer clips to white when the room is lit. The pillow crease shimmer is gone, and the hem piping on the duvet is less bright.
- **Streaks.** The noise of the sheet and mattress was laid out on the floor plane, so on a vertical side it smeared into vertical streaks. It now runs through all three directions. The sine stripes on the sheet side and the mattress side are gone; the mattress has small tuft dimples between its two lines of piping.
- **Pleats.** The pleats on the hanging duvet panels are 1.6 times stronger.
- Checked on software GL: close-ups at 2x and the full stage at 1280x720, asleep and awake, were looked at. Seams are smooth, the sheet and pillows read as matte. Console clean. Reduced motion: two captures 3 s apart are identical, asleep and awake. Frame time, committed script against this one, two runs each in one session: asleep 166 and 168 ms before, 170 and 174 ms now; awake 208 and 194 ms before, 202 and 208 ms now (relative only; about the same). Still 3 instanced room draws and the same instance count. Not measured on a real GPU.
- Not done: the pillow normal does not follow the pinched corners (only the shape does); the creases do the work there.

## Follow-ups
- Measure on a real GPU and on a low-end phone (phase 7).
- The dent in the small pillow only shows while Nyro is tucked in, when the room is dim; it has not been judged in bright light.
- Three room programs compile at start instead of one; the start-up cost has not been measured on a real GPU.
- Material 4 (the old striped blanket) is no longer used by any piece.

## Fix: head on the pillow, bedding clear of Nyro
Owner report: asleep, Nyro's tip stuck up and out over the pillows, and the pillows and duvet cut through its body.
- The two pillows are stacked at the head end (a wide flat one, a smaller one on it, the smaller one still the one that is pressed down). Nyro lies nearly flat (`BED.lie` 1.58, was 1.25), lifted (`BED.raise`, through `want.lift`, so it rises as it settles and drops as it wakes) until its face rests on the top pillow, and a little further towards the head (`BED.x` -1.36). The tip ends over the pillow, not past it.
- The tucked duvet lobes moved about 0.1 towards the head, so the cream edge starts below the chin and covers Nyro's hips; the face, eyes and z stay clear.
- The wake-up slides Nyro to x -1.15 while it sits up, so it stands on the duvet rather than in the pillows. The sheet's shade under the pillows follows their new place.
- Looked at on software GL: 2x close-up and 1280x720 stage asleep and awake, the sleep-in (hop onto the bed, settle), the wake-up, the awake hop onto the bed, reduced motion (two captures 3 s apart identical, asleep and awake). Console clean. Same instance count and draw calls. Not measured on a real GPU.
- Not done: the head's dent in the upper pillow is shallow and dark in the dim room; it has not been judged in bright light.
