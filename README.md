# BuildX Site Flights

Compare drone flights of one building wall. You mark the wall once; on every later visit
This program cuts it into the same floors and bays, has each cell read, and writes a report where
every number opens the photo it came from. A cell marked **Can't see** is never counted as 0%, but
the readers miss most hidden cells, so a person has to look through the wall before sharing a report.

It is written in [Blood](https://github.com/anomalyco/blood). Blood is early pre-alpha, and so
is this. The engine never opens a network connection. Reading the pictures with a vision model
is a separate small Python script, and you can also do it by hand.

A camera outside sees the outside only. The report says nothing about wiring, plumbing,
insulation behind a finish, or any inside work.

## Read this first

- **Automatic line-up between visits does not work.** Plan to tap four points in each new
  visit. It takes a minute. Where the engine does find the wall by itself, that is only a
  proposal until you confirm it. See [measured limits](#measured-limits).
- Reading the cells with a script uses outside AI models today, and sends them the cropped pictures. You
  can answer the cells by hand instead. A reader that runs inside the engine is planned, not built.
- Measured on small samples with labels made by an AI. Check the results before you rely on them.

## Install

You need Blood (the workspace pins 0.0.26), `ffmpeg`, and Python 3 for the reader script.

```sh
curl -fsSL https://blood-lang.org/install.sh | sh
export PATH="$HOME/.blood/bin:$PATH"
git clone https://github.com/buildxpro/buildx-site-flights siteflights && cd siteflights
(cd engine && blood build --release -o ../siteflights)
./siteflights            # prints the commands
```

## 1. Frames from a flight

```sh
mkdir frames
ffmpeg -i flight.mp4 -vf fps=2,scale=1280:-2 -q:v 2 frames/f_%04d.jpg
./siteflights pick frames picked
```

`pick` drops dark, blurred and near-identical frames. Title cards and pictures of the finished
design can get through, so look at what is left. Use one or two frames per visit that show the
whole wall as square-on as you have.

## 2. The project folder

```text
myproject/
  wall.json
  visits/
    june/    visit.json  frame.jpg
    july/    visit.json  frame.jpg
```

`wall.json`, written once. Coordinates are pixels in the reference frame (read them in any
image viewer that shows the pointer position):

```json
{
  "name": "north wall",
  "floors": 4,
  "bays": 3,
  "flat_width": 600,
  "flat_height": 700,
  "credit": "Footage: your pilot",
  "reference": {
    "visit": "june",
    "frame": "frame.jpg",
    "wall": [278,231, 710,219, 699,484, 303,503],
    "points": [320,260, 660,250, 650,450, 335,465]
  }
}
```

- `wall`: the four corners of the area to grid, in this order: top left, top right, bottom
  right, bottom left.
- `points`: **four fixed things you will tap again on every visit**, such as four window
  corners, far apart, in the same order. Leave it out to use the wall corners themselves.
- Optional `cols` and `rows`: uneven cell edges from 0 to 1, left to right and top to bottom.

Every visit folder needs a `visit.json`, the reference one too. `visits/june/visit.json` (the
reference frame needs no points; they are in `wall.json`):

```json
{ "date": "2026-06-01",
  "frames": [ { "file": "frame.jpg" } ] }
```

`visits/july/visit.json`:

```json
{ "date": "2026-07-28",
  "frames": [ { "file": "frame.jpg", "points": [115,268, 470,262, 468,470, 140,480] } ] }
```

Tap **the same four fixed things** as in the reference, in the same order. "The corners of the
wall" tapped by eye is not good enough: in our test loose corners put cells up to 60 flat
pixels out (most of a window), and fixed window corners under 10 on the wall itself. Things
that stick out, such as balcony fronts, still move.

Check where the wall landed before going on:

```sh
./siteflights look myproject july      # writes visits/july/look/ with outlines and grids
```

A frame with no `points` (other than the reference frame) is lined up automatically, if the
engine can. **That is only a proposal**: `request` and `report` refuse it until a person says
yes. Open the outline and grid pictures in `visits/july/look/`. Check that each floor and bay is
the right one, not the neighbour: windows repeat, and a wall can look right one bay off. Then:

```sh
./siteflights confirm myproject july              # every proposal `look` showed
./siteflights confirm myproject july frame.jpg    # or only the frames you name
```

`confirm` records the corners in `visit.json`. If the picture or the wall changes afterwards,
remove that `confirmed` entry, look again and confirm again. If the outline is wrong, or the
engine cannot place the frame, add `points` instead.

## 3. Read the cells

```sh
./siteflights request myproject july
```

This writes `visits/july/request/`: for each cell a crop (`crops/`) and a context picture
(`context/`: the whole flattened wall of the same frame with that cell outlined in red), plus
`request.json`, `prompt.txt` and `answers.template.json`.

Do the same for every visit you want to compare, the reference one included (`june` here).

A reader is not asked for a state. It reports three facts about the cell:

| fact | values | meaning |
|---|---|---|
| `hidden` | `yes`, `no` | most of the cell is behind netting, sheeting, a crane or scaffold wrap, or too poor to judge |
| `openings` | `empty`, `fitted`, `none`, `unsure` | `empty`: some opening has no window fitted |
| `face` | `bare`, `insulation`, `finished`, `unsure` | the wall surface between openings |

The engine turns the facts into a state ([the rule](#4-the-states)). With **two readers**, both
must say the same state, or the cell is **Check this** and the report shows what each said. One
reader also works; the report then says each cell was read once.

With models (any OpenAI-compatible vision endpoint; your pictures are sent to it). The method
was fixed with `gpt-6-luna` and `gemini-4-argon` ([bench/unseen/FREEZE.md](bench/unseen/FREEZE.md)):

```sh
export SITEFLIGHTS_API_BASE=https://your-endpoint/v1
export SITEFLIGHTS_API_KEY=...
export SITEFLIGHTS_MODEL=first-model,second-model     # or one name
python3 reader/read.py myproject/visits/july/request/request.json
```

It writes `visits/july/answers.json` and one `answers.usage.MODEL.json` per reader (calls,
tokens, time). It runs 4 calls at a time (`--workers`), makes at most 200 calls in a run
(`--max-calls`, both readers together), stops a reader on "too many requests" and continues
where it left off when run again. It exits 1 if a call got no reply or nothing was read, and 2 if
a reader was stopped. It will not replace an answers file made by hand, by another
model or for other crops unless you pass `--fresh`.

By hand: look at `request/crops/`, fill each `state` in a copy of `answers.template.json` and
save it as `visits/july/answers.json`.

## 4. The states

The first line that fits gives the state.

| # | facts | state | meaning |
|---|---|---|---|
| 1 | a fact is missing or has another value | (no answer) | the cell says Check this |
| 2 | `hidden` is `yes` | `cant_see` | hidden or unreadable, or outside the picture |
| 3 | `openings` is `empty` | `open` | a window or door opening has no window fitted |
| 4 | `openings` or `face` is `unsure` | `cant_see` | not enough to judge |
| 5 | `face` is `finished` | `clad` | the outer wall face has its finish (panels, cladding, final render) |
| 6 | `face` is `insulation` | `insulated` | insulation boards, membrane, mesh or base coat |
| 7 | `face` is `bare` | `window_in` | wall still bare structure |

`insulated` was called `covered` before 2026-12-30; old project files that say `covered` still
open. Answers files made by the earlier engine also still open, as long as they give states.

**Can't see** means the picture does not show enough to judge. It is not "nothing done", and it
is not counted in a percentage. A percentage is a count: cells in that state / cells seen. A
cell with less than half of it inside any frame is Can't see without asking a reader. A cell
with no answer, with only one of its two pictures read, with two pictures read differently, or
with two readers who differ, says **Check this**.

## 5. Correct and report

```sh
./siteflights correct myproject july 2 3 insulated "Sam Lee" "seen on site"   # floor 2, bay 3
./siteflights report myproject june july
```

Floor 1 is the **bottom** row and bay 1 the left column. The name is who says so; it is
recorded with today's date and shown in the report. A person's value wins and is kept when you
run the report again. Run `report` (or `request`) first: `correct` takes the grid from it and
refuses if `wall.json` has changed since, because floor and bay numbers may then mean other cells. A cell that goes backwards is flagged for a person. The report is
`myproject/report/report.html` (self-contained), with `report.json` and `report.csv`.

In a browser: [web/WASM.md](web/WASM.md).

## Measured limits

Line-up, from [proof/PROOF.md](proof/PROOF.md). "Right" means all four corners within 20 flat
pixels of the hand mark.

- "**Automatic line-up works within one flight, not between months.** Use the four corners
  between months."
- "Across months it accepted 1 of 64 attempts (June to July, end block), and that one is right
  by eye."
- "An automatic line-up is now only a proposal: a person confirms it before anything is
  counted."

| wall | same flight: accepted / tried | of those, within 20 px | across months: accepted / tried |
|---|---|---|---|
| end block | 26 / 28 | 20 | 1 / 40 (within 20 px: 0) |
| wide wall | 21 / 21 | 20 | 0 / 24 |

A later rule also refuses a line-up when the same map, moved along the wall, matches about as
well. "Old" is before that rule, "new" is commit `692fafe` or later:

| accepted / tried (within 20 px) | old | new |
|---|---|---|
| end block, same flight | 26 / 28 (20) | 26 / 28 (20) |
| end block, across months | 1 / 40 (0) | 1 / 40 (0) |
| wide wall, same flight | 21 / 21 (20) | 21 / 21 (20) |
| wide wall, across months | 0 / 24 | 0 / 24 |
| unrelated frames | 0 / 91 | 0 / 91 |
| netted July | 0 / 8 | 0 / 8 |

- "No attempt changed: all 204 verdicts and corner sets are identical, and the new rule refused
  none of them."
- "On the made-up repeating wall (48 wall layouts, marks the same or changed between visits,
  96 one-bay pans) the new engine gave 0 wrong answers, and accepted none of the 96. On a very
  regular facade expect to tap the corners."

Cell reading with two readers, on footage not seen while the method was built, from
[bench/unseen/REPORT.md](bench/unseen/REPORT.md): 136 cells on three buildings. The two readers agreed
on 69% to 74% of them, and where they agreed they were right on 89 of 94, 90 of 96 and 92 of 101 (three
runs of the first reader, one of the second). 36 of the cells come from walls where every answer is
`open`. Of 11 hidden cells the pair said Can't see for 1 or 2, and of 5 insulated ones it named none.
Labels by an AI, not checked by a person.

Earlier, the **one-reader method** that names a state directly, from
[bench/REPORT.md](bench/REPORT.md):

One model (`mimo-v2.6-flash`), 128 cells, three runs, labelled by a separate AI agent, not a
person. **The reader is not reliable enough to use unchecked.**

| set | n | run 1 | run 2 | run 3 | pixel rule, no AI | always `clad` |
|---|---|---|---|---|---|---|
| development wall | 32 | 14 (43.8%) | 15 (46.9%) | 16 (50.0%) | 31 (96.9%); 0 when the month scored is left out of fitting | 16 (50.0%) |
| held-out walls | 96 | 60 (62.5%) | 60 (62.5%) | 51 (53.1%) | 26 (27.1%) | 24 (25.0%) |

- Cells labelled Can't see (held out, 15): it said so for 14, 14 and 10.
- Visible cells it wrongly called Can't see (held out, 81): 14, 18 and 14.
- Same answer in all three runs: 81 of 128 cells.
- `covered` (now `insulated`) was named correctly 1 or 2 times in 14.

## Footage and licence

The measurements use flights published on YouTube by **Okiem Gregora** and **FATESTONE Graz**
(links in [bench/unseen/SOURCES.md](bench/unseen/SOURCES.md)). Credit the pilot wherever their
footage shows. No footage or pictures from it are in this repository.

Code: [Apache-2.0](LICENSE).
