# Vision core: proof on real footage

Footage: **Okiem Gregora** (pilot channel; credit wherever it shows). Frames are 1280 x 720,
named `VIDEODATE_SECONDS`. Every number below comes from `sh proof/run.sh`.

## Answer first

- **Automatic line-up works within one flight, not between months.** Use the four corners between months.
- Across months it accepted 1 of 64 attempts (June to July, end block), and that one is right by eye.
- It accepted none of 91 unrelated frames and none of 8 netted July frames.
- An automatic line-up is now only a proposal: a person confirms it before anything is counted.
- Four corners put the same wall into the same cells. Balconies still move, because they stick out.

## Automatic line-up

"Right" means all four corners within 20 flat pixels of the hand mark. Flat wall: end block
320 x 800, wide wall 800 x 500. Frame lists and hand marks: `proof/walls-a.json` (end block),
`proof/walls-abc.json` (wide wall), fixed before the first engine run and not edited to suit it.

| wall | same flight: accepted / tried | of those, within 20 px | across months: accepted / tried |
|---|---|---|---|
| end block | 26 / 28 | 20 | 1 / 40 (within 20 px: 0) |
| wide wall | 21 / 21 | 20 | 0 / 24 |

**8 accepted answers were more than 20 px from the hand mark** (25.6 to 95.5 px). Looked at side by
side with the reference picture:

- 7 match the reference as well as or better than the hand mark: the mark was the loose one.
  Marks for in-between
  frames were interpolated; one (July 42.0 s, wall half out of frame) is off by about 90 px.
- 1 is a real error: wide wall, `20260601_042.00` (a steep view), the west end sits about 27 px
  (3% of the width) off. It is the right bay and floor. The wall steps in and out, so one flat map
  cannot fit every part of a steep view.
- That judgement is by eye, by the same person who marked. An independent check has not been done.

No wrong-bay or wrong-floor answer was seen on this footage. It can happen: on a made-up wall of
identical windows, a picture panned one bay was accepted one bay off. That is why a person now
confirms every automatic line-up.

### Old and new counts

The engine now also refuses a line-up when the same map, moved along the wall, matches about as
well. Old: the run before that rule. New: `sh proof/run.sh` at commit `692fafe` or later.

| accepted / tried (within 20 px) | old | new |
|---|---|---|
| end block, same flight | 26 / 28 (20) | 26 / 28 (20) |
| end block, across months | 1 / 40 (0) | 1 / 40 (0) |
| wide wall, same flight | 21 / 21 (20) | 21 / 21 (20) |
| wide wall, across months | 0 / 24 | 0 / 24 |
| unrelated frames | 0 / 91 | 0 / 91 |
| netted July | 0 / 8 | 0 / 8 |

No attempt changed: all 204 verdicts and corner sets are identical, and the new rule refused
none of them. The smallest margin among accepted answers was 0.159 (refusal is under 0.05).
So this footage shows the rule costs nothing here, not that it catches anything here. It does
not catch the 27 px error above.

On the made-up repeating wall (48 wall layouts, marks the same or changed between visits,
96 one-bay pans) the new engine gave 0 wrong answers, and accepted none of the 96. On a very
regular facade expect to tap the corners.

Across months the refusals are mostly "too few inliers": windows repeat, cladding replaces bare
concrete between June and September, and September to November (same cladding) still fails in
haze and from another height. Two improvement rounds were tried: a looser match ratio (no gain,
dropped) and more, fainter corners (helped within a flight only, kept). One plain bug was fixed
before those (the inlier spread was always read as zero). The earlier acceptance limits were not
changed; the shifted-map rule was added after review.

The netted check is weak: June to July is refused on this wall with or without netting.

## Four corners: do cells correspond?

Drift is how far the same physical point lands from where the first month has it, in flat pixels.

End block (320 px wide, first month June), hand corners only:

| month | points | median | largest |
|---|---|---|---|
| July | 6 | 9.2 | 15.6 |
| September | 6 | 15.8 | 18.6 |
| November | 6 | 20.6 | 30.0 |

Wide wall (800 px wide, first month June):

| month | what | points | hand corners: median / largest | same four windows tapped: median / largest |
|---|---|---|---|---|
| September | wall | 5 | 32.7 / 59.8 | 5.9 / 8.4 |
| November | wall | 5 | 7.8 / 11.3 | 3.7 / 9.2 |
| September | balcony fronts | 3 | 51.4 / 57.9 | 22.1 / 25.7 |
| November | balcony fronts | 3 | 13.0 / 18.2 | 17.8 / 22.4 |

The product lesson: ask the user to tap **the same four fixed things** each visit (window corners),
not "the corners of the wall". Loose taps cost up to 60 px (most of a window); fixed features cost
under 10 px on the wall itself. Balcony fronts move about 20 px whatever is tapped.

Landmarks and the tapped windows were picked by eye on the flat pictures, good to a few pixels,
and after the loose-corner result had been seen. The check points are not the tapped points.

## Pictures (written to `samples/proof/`, not in the repo)

- `1-end-block-before-*.jpg`, `1-end-block-hand-flat-*.jpg`, `1-end-block-hand-grid-*.jpg`: four months.
- `2-wide-hand-grid-*.jpg`: loose corners. `2-wide-tied-grid-*.jpg`, `2-wide-tied-flat-*.jpg`: same windows tapped.
- `3-wide-tied-before-*.jpg`: the frames with those outlines.
- `4-auto-same-flight-before.jpg`: outlines the engine found itself.
- `end-block/`, `wide/`: every single picture, `attempts.json`, `summary.md`, `drift.md`.

## Run it again

From the repo root, with `blood` and `ffmpeg` on `PATH` and the four videos in `samples/`
(file names start with the upload date, for example `20260601-...`):

```sh
sh proof/run.sh samples work
(cd engine && blood test)
```
