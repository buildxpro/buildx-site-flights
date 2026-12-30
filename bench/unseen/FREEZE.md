# Frozen before any unseen footage was fetched (2026-12-30)

Nothing below changes after this commit, whatever the unseen test shows.

- **Prompt:** `prompt.txt` in this folder, byte for byte.
- **Pictures, in order:** the flattened cell crop, then the whole flattened wall with that cell
  outlined in red (line width `max(4, width/150)`), at most 1200 pixels on the long side, JPEG 88.
- **Answer:** JSON with `hidden` (`yes`, `no`), `openings` (`empty`, `fitted`, `none`, `unsure`),
  `face` (`bare`, `insulation`, `finished`, `unsure`).
- **Rule, in order:** a missing key or any other value: no answer. `hidden` yes: `cant_see`.
  `openings` empty: `open`. `openings` or `face` unsure: `cant_see`. `face` finished: `clad`,
  insulation: `insulated`, bare: `window_in`. (One change from the experiment: there, a reply
  without a face could still give a state.)
- **Pair:** both answer the same state: that state. Otherwise, or if either gave no answer:
  `check`.
- **Models:** `gpt-6-luna` and `gemini-4-argon` through OpenCode Go, default temperature,
  `max_tokens` 6000.

## Added before any reader ran: the call budget

The model allowance could not cover every run. So: `gpt-6-luna` reads all 136 labelled cells three
times; `gemini-4-argon` reads them once, in the order of `order.txt` (a shuffle with seed 20261230),
and stops at the cap or when 96% of the weekly allowance is used. The pair is scored on the cells both
have read, whatever they are. `labels.csv` is frozen with this commit.
