# Design

The program compares drone flights of one building wall, cell by cell. One rule above all:
**every number opens the photo it came from, and what the camera could not see says "Can't see".**

- Nothing a camera outside cannot see is reported (wiring, plumbing, inside work).
- Netting, scaffold wrap, cranes, glare and bad angles give "Can't see", never 0%.
- A percentage is a count: cells in that state out of cells seen. Both numbers are shown.
- No "days behind" unless a person entered a planned date, and then that date is shown.
- A person can correct any cell. The correction wins, is recorded and survives a re-run.

## How it works

1. **Frames.** Pick a sharp, square-on frame per flight.
2. **Wall.** Mark its four corners once, with the number of floors and bays. That is the grid.
3. **Line up.** Later flights: mark the four corners again. Automatic line-up works within one
   flight and is only ever a proposal a person confirms ([proof/PROOF.md](proof/PROOF.md)).
4. **Read.** Each cell is cut out and flattened. Two vision models, independently, are asked for
   facts (is it hidden, are the openings fitted, what is the wall face), with the whole wall as
   context. The engine turns facts into a state by a fixed rule. Agreement stands; anything else
   is "Check this", with both answers kept. A missing or unusable answer is never a state.
5. **Compare.** Per cell, before and after. A step backwards is flagged for a person.
6. **Report.** Per floor and per wall, with pictures. HTML, JSON and CSV.

Everything except step 4 is deterministic: same input, same bytes out.

## Why facts and not states

A model asked to name a state directly did poorly ([bench/REPORT.md](bench/REPORT.md)). Plain
questions about what is visible, a fixed rule, and a second reader that can disagree did better on
unseen footage ([bench/unseen/REPORT.md](bench/unseen/REPORT.md)), within the limits listed there.

## Where it runs

One engine written in Blood, two builds: a command line, and WebAssembly for a browser
([web/WASM.md](web/WASM.md)). The engine never opens a network connection: it writes the crops and
a request file and reads an answers file. A small separate script sends them to any
OpenAI-compatible vision model you choose, or a person fills the answers in by hand.
