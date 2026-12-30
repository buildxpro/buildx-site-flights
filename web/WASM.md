# The browser build

## Changes on 2026-12-30

Nothing was removed. `request.json` is still `version: 1` and the archive format is unchanged.

**Renamed state.** `covered` is now `insulated` (label "Insulated") in every output: state codes, the `insulated`
count in `report.json`, report pages. Old input that says `covered` (answers, corrections, `planned` in
`wall.json`) is still accepted and comes out as `insulated`.

**New operation `correct`.** A person's value for one cell.

- Input: `wall.json`, `visits/V/visit.json`, and `visits/V/corrections.json` if there is one.
- `params.json`: `{visit, floor, bay, state, by, date, note?, grid?}`. `by` (a person's name, up to 80 bytes) and
  `date` (`YYYY-MM-DD`) are required. `grid` is the `grid` of the report or request the person was looking at.
- Output: `visits/V/corrections.json`, the whole file: `{wall, corrections: [{floor, bay, state, note, by, date}]}`.
  A second correction of a cell replaces the first. Save it beside the visit and pass it to `cells` and `report`.
- Refused: no name, bad date, unknown state or cell, `grid` or the existing file from another grid.

**`request`** (changed output)

- Also writes `visits/V/request/context/ID.jpg` for every crop: the flattened wall of the same frame with that
  cell outlined in red, longest side at most 1200. `request.json` `cells[]` has a new `context` field
  (`"context/r0c0-0.jpg"`). Upload both pictures.
- `prompt` and `prompt.txt` are new: the reader is shown the crop, then the context picture, and answers three
  facts. The request id (`request`) now covers the prompt, crops and context pictures, so it differs from before.
- `request.json` shape: `{version: 1, wall, visit, request, grid, prompt, cells: [{id, row, col, floor, bay, frame,
  seen, crop, context}]}`.

**Answers files** (changed input to `cells` and `report`)

```json
{ "version": 1, "request": "0123456789abcdef",
  "readers": [
    { "reader": "model-a", "readings": [ { "id": "r0c0-0", "hidden": "no", "openings": "fitted", "face": "bare" } ] },
    { "reader": "model-b", "readings": [ { "id": "r0c0-0", "hidden": "no", "openings": "fitted", "face": "insulation" } ] }
  ] }
```

- `hidden`: `yes`, `no`. `openings`: `empty`, `fitted`, `none`, `unsure`. `face`: `bare`, `insulation`,
  `finished`, `unsure`. The engine turns them into a state: hidden `yes` -> `cant_see`; openings `empty` ->
  `open`; openings or face `unsure` -> `cant_see`; face `finished` -> `clad`, `insulation` -> `insulated`,
  `bare` -> `window_in`. A missing reading, a missing key or any other value is no answer, and the cell is
  `check`, never a state.
- One or two readers. Two: the same state counts; anything else is `check`. Three readers, or two with one name,
  are refused.
- A reading may give `state` instead of the three facts (filled by hand, or an old file). Not both. An unknown
  `state` is an error.
- The older top-level shape `{version, request, reader, readings}` still works and means one reader. An answers
  file made for an earlier engine's crops still opens if it gives states.

**`report`** (added fields only)

- `report.json` top level: `grid`.
- `visits[]`: `readers` (names), `read_once` (number of cells that rest on one reader). `reader` is the names
  joined with " and ".
- `cells[]`: `set_name`, `set_date`, `read_once`, `readers` (`[{reader, state, pictures}]`; `state` is a state,
  `differs` when its two pictures disagree, or `no_answer`), and `before_set_name`, `before_set_date`,
  `before_read_once`, `before_readers`.
- `report.csv`: new columns after the old ones: `set_by_name, set_date, read_once, reader_1, reader_1_said,
  reader_2, reader_2_said`, then the same seven with `before_` in front. `read_once` is `yes` or empty.
- `report.html`: shows what each reader said, "Read once, by NAME", and "Set by NAME on DATE". Corrections
  without a name (older files) still read "Set by a person".

**Unchanged:** `pick`/`measure`, `lineup`, `flatten`, `cell`, `look`, `confirm`, the crops themselves,
`answers.template.json` (top-level shape with `state`), `cells.json`.

`siteflights.wasm` is the same engine as the command line, with no imports: no files,
no clock, no network. The browser decodes video frames; the engine picks them,
lines them up, cuts the cells and builds the report.

```sh
web/build-wasm.sh                      # BLOOD=/path/to/blood to pick a toolchain
blood build siteflights.cli.main --release -o siteflights
node web/check.mjs ./siteflights          # every operation, native against wasm, byte for byte
```

`index.html` runs the same operations in a browser. Serve this folder over HTTP
(`python3 -m http.server -d web`) and open it; it loads only its own files.

**Tighter limits, from the security review.** Operations and shapes are unchanged; these inputs are now refused or cleaned:

- `correct`: invisible and text-direction characters are removed from `by`; a name with nothing visible left is refused.
- `corrections.json`: a `date` that is not a real `YYYY-MM-DD` date is refused.
- Pictures: only files that start as JPEG, PNG or BMP are decoded.
- `request` and `report`: a visit whose context pictures pass 120 MB together is refused.
- `report.csv`: an apostrophe is also added before `=`, `+`, `-` or `@` that follows `;`, a tab or a line break.

## JavaScript

```js
import { loadSiteFlights } from "./siteflights.js";
const engine = await loadSiteFlights(bytesOfSiteFlightsWasm);
const out = await engine.run("lineup", { reference, frame, "params.json": JSON.stringify({ corners }) });
```

`run(op, files)` takes file name -> `Uint8Array` or string, and resolves to a `Map`
of output files. It rejects with `SiteFlightsError` (the engine's plain message) or
`SiteFlightsTrap`. On WebAssembly a trap throws and leaves the instance unusable, so
the wrapper starts a new one before rejecting. The next call works. Calls block
the thread while they run: use a Web Worker in an app.

## ABI

| Export | Signature | Meaning |
| --- | --- | --- |
| `blood_alloc` | `(size, align) -> ptr` | 0 when there is no memory |
| `blood_free` | `(ptr, size)` | |
| `wd_run` | `(in_ptr, in_len, out_ptr, out_cap) -> u32` | returns the answer's length; writes nothing if it is over `out_cap`, so call again with that much room |
| `memory` | | grows only; make views after the call |

Input and output are one archive: `"WD01"`, u32 count, then for each file a u32
name length, the name (300 bytes at most), a u32 data length and the data. All
integers are little endian. The input holds a file called `op` naming the
operation. A refused input gives an archive holding only `error`. Limits: 8,000
files and 512 MB an archive, 1 MB a JSON file, 40 MB, 20 million pixels and 20,000 pixels a side a
picture. `siteflights run IN.bin OUT.bin` does the same natively.

## Operations

Pictures are JPEG, PNG or BMP. `corners` is eight numbers in picture pixels:
top left, top right, bottom right, bottom left. Parameters go in `params.json`.

| `op` | Input files | `params.json` | Output files |
| --- | --- | --- | --- |
| `pick` (or `measure`) | `in/NAME.jpg` ... | none | `pick.json`: `[{name, verdict: keep/dark/blurred/copy, sharpness, mean}]`; `out/NAME.jpg` for each kept |
| `lineup` | `reference`, `frame` | `{corners}` on the reference | `lineup.json`: `{needs_confirmation, verdict, inliers, matches, corners}`; `corners` (in `frame`) is empty unless `verdict` is `Accepted` |
| `flatten` | `frame` | `{corners, width, height}` | `flat.jpg` |
| `cell` | `frame` | `{corners, width, height, floors, bays, row, col}`; row 0 is the top | `cell.jpg`; `seen.txt`, the share of the cell inside the picture |
| `look` | project files | `{visit}` | under `visits/V/look/`: `look.json` (`[{file, how, corners, of}]`), `FRAME-outline.jpg`, `-grid.jpg` |
| `confirm` | project files and `look`'s `look.json` | `{visit, frames}`; no `frames` means all | `visits/V/visit.json` with the accepted corners |
| `request` | project files | `{visit}` | under `visits/V/request/`: `request.json`, `prompt.txt`, `answers.template.json`, `crops/*.jpg`, `context/*.jpg` |
| `correct` | `wall.json`, `visits/V/visit.json`, `corrections.json` if any | `{visit, floor, bay, state, by, date, note?, grid?}` | `visits/V/corrections.json` |
| `cells` | project files, optionally answers | `{visit, answers}`; `answers` is the name of that input file | `cells.json`: `{wall, visit, cells: [{row, col, state, by, features}]}` |
| `report` | project files for both visits | `{from, to}`, both optional (latest two) | `report/report.html`, `report.json`, `report.csv` |

Project files are named as in the command line's project folder:

- `wall.json`: `{name, floors, bays, flat_width, flat_height, credit?, reference: {visit, frame, wall: corners, points?}, cols?, rows?, planned?: [{floor, state, date}]}`
- `visits/V/visit.json`: `{date: "YYYY-MM-DD", frames: [{file, points?, confirmed?, confirmed_of?}]}`; up to 8 frames, each file beside it
- the reference frame, `visits/{reference.visit}/{reference.frame}`, whichever visit is asked for
- `report` also needs every `visit.json` it should choose from, and for the two compared: frames, `answers.json` and, if any, `corrections.json`

`request.json`, the answers file and the added report fields are described under
[Changes on 2026-12-30](#changes-on-2026-12-30). `corrections.json` is `{wall, corrections: [{floor, bay, state,
note?, by?, date?}]}`, with `wall` copied from `grid` in `request.json`; `correct` writes it. Corrections for
another grid are refused.

An automatic line-up is only a proposal. `request`, `cells` and `report` refuse
it until a person has seen the `look` pictures and `confirm` has recorded the yes.
Tapped points and the reference frame count directly.

A browser flow: `pick` on sampled frames, a person taps the corners once,
`look`, the person checks the outlines, `confirm`,
`request` for the crops and context pictures, upload only those, then `report` with the answers, and `correct`
for the cells a person settles.

## Measured

Commit `83a6cad`, Blood 0.0.26, release builds, x86-64 Linux (20 threads, load
average 2.4 at the start), Node 22, one June frame and the one half a second later.
Median of 5. Native times include starting the process and reading and writing the
archive; wasm times include copying in and out. Phones, Safari and iOS were not
tested.

```sh
node web/check.mjs ./siteflights FRAMES_1280 FRAMES_2560   # each: ref.jpg target.jpg corners.json
/usr/bin/time -f %M ./siteflights lineup ref.jpg CORNERS target.jpg
```

| | 1280 x 720 | 2560 x 1440 |
| --- | --- | --- |
| `pick`, one frame: native / wasm | 8 / 7 ms | 24 / 25 ms |
| `lineup`: native / wasm | 313 / 396 ms | 696 / 933 ms |
| `flatten` to 1200 x 800: native / wasm | 35 / 33 ms | 38 / 44 ms |
| wasm memory after all three | 15 MiB | 51 MiB |
| native peak RSS, `lineup` | 15 MiB | 50 MiB |

`siteflights.wasm` was 1,464,860 bytes (531,628 with `gzip -9`) at that commit; the 2026-12-30 build is 1,543,563
(558,367). Memory figures do not
include the browser's own copies of the frames.
