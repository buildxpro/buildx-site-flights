# Two readers on unseen footage

Run 2026-12-30, after the prompt, rule and model pair were frozen ([FREEZE.md](FREEZE.md)). Nothing
was tuned afterwards. Labels were made by a separate AI agent that saw only the pictures, before any
reader ran ([labels.csv](labels.csv)). No person has checked them.

## Answer first

- **Where the two readers agreed, they were right on 89 of 94, 90 of 96 and 92 of 101 cells** (three
  Luna runs, each paired with the one Argon run). They agreed on 69% to 74% of the 136 cells; the rest
  said "Check this".
- **The sample is lopsided.** All 36 Rzeszow cells are open openings, the easiest state. Without them
  the pair was right on 57 of 62, 57 of 63 and 58 of 67.
- **Hidden cells are the weak point.** Of 11 labelled "Can't see", the pair said so for 1, 2 and 2 and
  gave 3, 4 and 5 a state they should not have, mostly `clad`. The rest said "Check this". A person has
  to look for hidden parts; this reader does not reliably find them.
- **Insulated is not read.** Of 5 labelled so, the pair got none: it said `clad` or "Check this".

The 136 cells were read in two sittings with the same frozen request: Argon's first 48 cells, then the
other 88 later the same day.

## Each reader

Share right of all cells the reader saw. A reader alone almost always names a state.

| reader | cells | run 1 | run 2 | run 3 |
|---|---|---|---|---|
| GPT-6 Luna | 136 | 94 (69%) | 96 (71%) | 95 (70%) |
| Gemini 4 Argon | 136 | 123 (90%) | not run | not run |
| pair: agreed, right of agreed | 136 | 89/94 (95%) | 90/96 (94%) | 92/101 (91%) |

Always answering `clad` would be right on 55 of the 136 (40%).

## By building (pair, run 1)

| building | answered | right of answered |
|---|---|---|
| Rzeszow, same series, two months not used before (March, May) | 32 of 36 | 32/32 |
| Stainz, different pilot (July, October) | 48 of 82 | 43/48 |
| Graz, different pilot (April only) | 14 of 18 | 14/14 |

Alone over all its cells, Luna (run 1) got 32/36, 48/82 and 14/18; Argon got 36/36, 69/82 and 18/18.

## By state (run 1: right / answered / labelled)

| labelled | pair | Luna alone | Argon alone |
|---|---|---|---|
| open | 40/40/44 | 40/44/44 | 44/44/44 |
| window_in | 11/11/21 | 11/21/21 | 21/21/21 |
| clad | 37/38/55 | 38/55/55 | 53/55/55 |
| insulated | 0/1/5 | 3/5/5 | 0/5/5 |
| cant_see | 1/4/11 | 2/11/11 | 5/11/11 |

Luna's most common error was `clad` read as `open` (16 or 17 of 55 in the runs). It gave the same state
in all three runs for 103 of 136 cells.

## Hard calls

The labeller marked 36 of the 136 labels hard before any reader ran. On the other 100 the pair answered
77, 77 and 79 and was right on all of them; Argon alone got all 100, and Luna 77, 77 and 79. Every cell
the pair got wrong is a hard one, including every hidden cell it named wrongly. Some of those labels are
arguable: the brown block in `st-b`, October, was read as a structure in front of the wall.

## Older numbers, for comparison

On 96 cells of the first building (also AI-labelled): one cheap model asked for the state directly got
60, 60 and 51 right ([../REPORT.md](../REPORT.md)). With the fact questions, one run each, GPT-6 Luna got
80 and Gemini 4 Argon 76, and the two agreed on 76 and were right on 73. The pair was chosen on those
cells, so those figures are not a test.

## Cost and time

List prices on 2026-12-30, per million tokens in/out: GPT-6 Luna $0.10/$0.50, Gemini 4 Argon $4/$20.

| reader | tokens per cell, in / out | list cost per cell | mean seconds per call |
|---|---|---|---|
| GPT-6 Luna | 841 / 270 | $0.00021 | 3.3 |
| Gemini 4 Argon | 2476 / 215 | $0.0142 | 7.6 |

A 48-cell visit read by both: about **$0.69** at list price, almost all of it Argon, and about **2
minutes** with 4 calls at a time per reader (worked out from the mean call time, not timed as one
visit). The engine's own work on a wall of 12 to 18 cells took under 0.2 seconds. Marking the four
corners and checking the grid is extra work by a person and was not timed.

## Limits

- AI labels, 136 cells, one Argon run.
- Only two walls have two dates, and only `rz-a` was matched with care: the July and October `st-a`
  frames were matched by eye and may show twin parts of the building.
- Grid rows were set to floor slabs by hand, but balconies cross rows on `st-a` and `st-d`, and parts
  of `gz-a` and `st-b` cells are not wall (bushes, posts, a block in front). See [SOURCES.md](SOURCES.md).
- Daylight, fairly square-on views. No night, snow, rain or netting-wrapped wall in the set.

## Run it

`run.py PROJECTS MODEL RUN` reads the cells in [order.txt](order.txt); `score.py` prints the tables.
The footage is not in this repository; [SOURCES.md](SOURCES.md) links it.
