# Cell-reading benchmark

Run 2026-12-30. One building, one pilot, one model, labels by an AI. Treat it as a first
measurement, not as proof the reader is good.

## Answer first

- **On walls it was not tuned on, the reader named 60, 60 and 51 of 96 cells correctly**
  (62.5%, 62.5%, 53.1%; three runs of the same crops).
- **The development wall was worse: 14, 15 and 16 of 32** (43.8% to 50.0%), no better than
  always saying `clad` (16 of 32). It mostly read `window_in` as `clad`.
- **It is not repeatable.** 81 of 128 cells got the same answer in all three runs.
- **Can't see:** of 15 cells labelled so, it said so for 14, 14 and 10. Of 113 cells that were
  visible, it wrongly said Can't see for 20, 22 and 16.
- Do not use its output without a person checking it.

## Accuracy

| set | n | run 1 | run 2 | run 3 | pixel rule, no AI | always `clad` |
|---|---|---|---|---|---|---|
| development (`end-block`) | 32 | 14 (43.8%) | 15 (46.9%) | 16 (50.0%) | 31 (96.9%), see below | 16 (50.0%) |
| held out | 96 | 60 (62.5%) | 60 (62.5%) | 51 (53.1%) | 26 (27.1%) | 24 (25.0%) |
| all | 128 | 74 (57.8%) | 75 (58.6%) | 67 (52.3%) | 57 (44.5%) | 40 (31.2%) |

Held out, by wall:

| wall (visits) | n | run 1 | run 2 | run 3 | pixel rule | always `clad` | same in all runs |
|---|---|---|---|---|---|---|---|
| wide (Jun, Sep, Nov) | 36 | 32 | 31 | 30 | 23 | 24 | 31 |
| netted (Jul) | 12 | 10 | 9 | 8 | 3 | 0 | 6 |
| tower (Jul, Sep, Nov) | 36 | 15 | 17 | 11 | 0 | 0 | 19 |
| tower side (Sep) | 12 | 3 | 3 | 2 | 0 | 0 | 2 |

One wall (wide, the same building face as the development wall) carries the held-out figure.
Without it the reader got 28, 29 and 21 of 60.

## By class, held out (right / labelled)

| label | n | run 1 | run 2 | run 3 |
|---|---|---|---|---|
| open | 35 | 18 | 18 | 13 |
| window_in | 8 | 3 | 3 | 3 |
| clad | 24 | 24 | 23 | 24 |
| covered | 14 | 1 | 2 | 1 |
| cant_see | 15 | 14 | 14 | 10 |

`covered` (insulated, not finished) is close to unreadable for this model.

Confusion, held out, all three runs added (rows labelled, columns said):

| | open | window_in | clad | covered | cant_see |
|---|---|---|---|---|---|
| open | 49 | 2 | 31 | 3 | 20 |
| window_in | 0 | 9 | 14 | 0 | 1 |
| clad | 0 | 0 | 71 | 1 | 0 |
| covered | 2 | 0 | 11 | 4 | 25 |
| cant_see | 1 | 0 | 3 | 3 | 38 |

Each run's own table, development included, is in [results/scores.txt](results/scores.txt).

## Can't see

| set | labelled cant_see: said so | visible: wrongly said cant_see |
|---|---|---|
| held out, run 1 | 14 of 15 | 14 of 81 |
| held out, run 2 | 14 of 15 | 18 of 81 |
| held out, run 3 | 10 of 15 | 14 of 81 |
| development, runs 1 to 3 | none labelled | 6, 4, 2 of 32 |
| pixel rule and majority | 0 of 15 | 0 |

The labelled Can't see cells are netting (7), tower (6) and tower side (2).

## Agreement between runs

Same answer in all three: development 23 of 32, held out 58 of 96, all 81 of 128. Pairs
(of 128): 99, 93, 94. Temperature was 0.

## The no-AI baseline

A two-level decision tree on five numbers from each crop (brightness, dark share, edges,
colour, green), fitted on the development wall only (`score.py`).

Its 31 of 32 on that wall is **not a real score**: fitted on three months and scored on the
fourth, it gets **0 of 32**. It learns what each month's light looks like. Its held-out 26 of
96 is the fair number, and 23 of those are on the wide wall.

## What was measured

- **Task:** name the state of one flattened wall cell: `open`, `window_in`, `clad`, `covered`
  or `cant_see` (definitions in the README).
- **Data:** 128 cells from four flights of one building (June, July, September, November 2026
  uploads) by the channel "Okiem Gregora". Walls and corners: `proof/walls-a.json`,
  `proof/walls-abc.json`, `bench/walls-grid.json`. All corners were set by hand, so **line-up is
  not part of this score**. One frame, one crop per cell; the two-frame "Check this" rule was
  not exercised.
- **Labels:** a separate AI agent with vision, not a person, blind to any reading
  ([labels/README.md](labels/README.md)). No person has checked them. It marked many tower
  November and tower side September cells as hard calls. Labels were frozen before any reading.
- **Split:** `end-block` for development, all else held out.
- **Model:** `mimo-v2.6-flash` through OpenCode Go (`https://opencode.ai/zen/go/v1`),
  temperature 0, `reader/read.py`. A hosted model can change without notice.
- **Prompt:** the engine's own, unchanged (SHA-256 starts `322c6828382f`). No tuning was done on
  any set, so the development wall is just another sample for the reader.
- **Code:** crops built by the engine at commit `a414e49`; reader at `2668886`.
  A rebuild at `acc6f80` gave the same request ids (same prompt and crop bytes) and pixel numbers;
  the saved `request.json` files are from that rebuild, which adds a `grid` field.
- **Calls:** 398 in total: 384 answers, 12 retries after timeouts, 2 setup calls refused for a
  missing session header. Every cell got an answer. Cost and time per cell were not measured.

## Limits

- One building, one pilot, about monthly flights, 720p frames.
- Cells in one wall and across months are not independent; the 96 held-out cells are far less
  than 96 separate tests. No confidence intervals are given for that reason.
- Class counts are uneven; `window_in` has 8 held-out cells.
- Label errors count against the reader, and an AI labeller may share a model's blind spots.
- Only one model was tried.

## Run it again

With `blood`, `ffmpeg`, Python 3 and the four videos:

```sh
sh bench/build.sh SAMPLEDIR WORKDIR
export SITEFLIGHTS_API_BASE=... SITEFLIGHTS_API_KEY=... SITEFLIGHTS_MODEL=...
sh bench/run_reader.sh WORKDIR/projects    # stops if this build differs from the saved one;
                                           # move bench/results away for a new measurement
python3 bench/score.py                     # scores the saved answers; needs no footage
```
