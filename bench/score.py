#!/usr/bin/env python3
"""Score reader runs and a no-AI baseline against the frozen labels.

usage: score.py [RESULTSDIR]          (default: bench/results)
Reads RESULTSDIR/requests/*.json, features/*.json and run*/*.json (answers).
Writes RESULTSDIR/scores.json and prints the tables. Standard library only.

The `end-block` wall is the development set; every other wall is held out.
Labels count rows from the top and columns from the left, both from 1.
"""
import collections
import csv
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
STATES = ("open", "window_in", "clad", "insulated", "cant_see")
SAID = STATES + ("no_answer",)
DEV = "end-block"


def current(state):
    """Saved labels and answers say "covered" for what is now "insulated"."""
    return "insulated" if state == "covered" else state


def from_reading(r):
    """The state of one reading, given as a state or as facts (the engine's rule)."""
    if r.get("state"):
        return current(r["state"])
    hidden, openings, face = r.get("hidden"), r.get("openings"), r.get("face")
    if (hidden not in ("yes", "no") or openings not in ("empty", "fitted", "none", "unsure")
            or face not in ("bare", "insulation", "finished", "unsure")):
        return ""
    if hidden == "yes":
        return "cant_see"
    if openings == "empty":
        return "open"
    if openings == "unsure" or face == "unsure":
        return "cant_see"
    return {"finished": "clad", "insulation": "insulated", "bare": "window_in"}[face]


def answered(ans):
    """id -> state. Two readers count only where they say the same."""
    readers = ans["readers"] if "readers" in ans else [ans]
    each = [{r["id"]: from_reading(r) for r in reader["readings"]} for reader in readers]
    return {i: s for i, s in each[0].items() if all(e.get(i) == s for e in each[1:])}


def load(path):
    with open(path) as f:
        return json.load(f)


def labels():
    out = {}
    for name in ("end-block.csv", "held-out.csv"):
        with open(os.path.join(HERE, "labels", name), newline="") as f:
            for r in csv.DictReader(f):
                key = (r["wall"], r["month"], int(r["row"]), int(r["col"]))
                state = current(r["state"])
                assert key not in out and state in STATES, key
                out[key] = state
    return out


def reader_run(results, run, cells):
    said = {}
    visits = sorted({(k[0], k[1]) for k in cells})
    for wall, month in visits:
        req = load(os.path.join(results, "requests", f"{wall}-{month}.json"))
        ans = load(os.path.join(results, run, f"{wall}-{month}.json"))
        assert ans["request"] == req["request"], f"{run}/{wall}-{month}: other crops"
        by_id = answered(ans)
        for c in req["cells"]:
            assert c["id"].endswith("-0"), "the benchmark has one crop per cell"
            said[(wall, month, c["row"] + 1, c["col"] + 1)] = by_id.get(c["id"]) or "no_answer"
    # A cell the engine sent to no reader is "Can't see" by the engine's own rule.
    return {k: said.get(k, "cant_see") for k in cells}


def features(results, cells):
    out = {}
    for wall, month in sorted({(k[0], k[1]) for k in cells}):
        for c in load(os.path.join(results, "features", f"{wall}-{month}.json"))["cells"]:
            out[(wall, month, c["row"] + 1, c["col"] + 1)] = (current(c["state"]), c["features"])
    return out


def majority(states):
    count = collections.Counter(states)
    return max(STATES, key=lambda s: count[s])


def fit(rows, depth):
    """A small decision tree on the engine's five pixel numbers, fitted on `rows`
    of (numbers, state). Returns a state, or (feature, cut, below, above)."""
    leaf = majority(s for _, s in rows)
    wrong = sum(s != leaf for _, s in rows)
    if depth == 0 or wrong == 0:
        return leaf
    best = None
    for i in range(len(rows[0][0])):
        values = sorted({x[i] for x, _ in rows})
        for lo, hi in zip(values, values[1:]):
            cut = (lo + hi) / 2
            sides = [r for r in rows if r[0][i] < cut], [r for r in rows if r[0][i] >= cut]
            trees = [fit(side, depth - 1) for side in sides]
            err = sum(predict(t, x) != s for t, side in zip(trees, sides) for x, s in side)
            if err < wrong and (best is None or err < best[0]):
                best = (err, (i, cut, trees[0], trees[1]))
    return best[1] if best else leaf


def predict(tree, x):
    while not isinstance(tree, str):
        tree = tree[2] if x[tree[0]] < tree[1] else tree[3]
    return tree


def score(truth, said, keys):
    right = sum(said[k] == truth[k] for k in keys)
    confusion = {t: {s: 0 for s in SAID} for t in STATES}
    for k in keys:
        confusion[truth[k]][said[k]] += 1
    cant = sum(truth[k] == "cant_see" for k in keys)
    seen = len(keys) - cant
    return {
        "n": len(keys), "right": right,
        "per_class": {t: [confusion[t][t], sum(confusion[t].values())] for t in STATES},
        "cant_see_recall": [confusion["cant_see"]["cant_see"], cant],
        "false_cant_see": [sum(confusion[t]["cant_see"] for t in STATES if t != "cant_see"), seen],
        "no_answer": sum(said[k] == "no_answer" for k in keys),
        "confusion": confusion,
    }


def share(pair):
    a, b = pair
    return f"{a}/{b} ({100 * a / b:.1f}%)" if b else "none labelled"


def main():
    results = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "results")
    truth = labels()
    cells = sorted(truth)
    runs = sorted(os.path.basename(p) for p in glob.glob(os.path.join(results, "run*")))
    methods = {run: reader_run(results, run, cells) for run in runs}

    numbers = features(results, cells)
    dev = [k for k in cells if k[0] == DEV]
    top = majority(truth[k] for k in dev)

    def rule(tree, k):
        state, x = numbers[k]
        return state or predict(tree, x)  # the engine's own "cant_see" stands

    tree = fit([(numbers[k][1], truth[k]) for k in dev if not numbers[k][0]], 2)
    methods["pixel-rule"] = {k: rule(tree, k) for k in cells}
    methods["majority"] = {k: numbers[k][0] or top for k in cells}

    # Honest development figure for the fitted rule: fit without the month scored.
    left_out = {}
    for month in sorted({k[1] for k in dev}):
        t = fit([(numbers[k][1], truth[k]) for k in dev if k[1] != month and not numbers[k][0]], 2)
        left_out.update({k: rule(t, k) for k in dev if k[1] == month})

    groups = {"dev": dev, "held-out": [k for k in cells if k[0] != DEV]}
    for wall in sorted({k[0] for k in cells}):
        groups[f"wall {wall}"] = [k for k in cells if k[0] == wall]
    for wall, month in sorted({(k[0], k[1]) for k in cells}):
        groups[f"visit {wall} {month}"] = [k for k in cells if k[:2] == (wall, month)]
    groups["all"] = cells

    out = {
        "labelled_cells": len(cells),
        "majority_class": top,
        "pixel_rule": tree,
        "pixel_rule_dev_leave_one_month_out": score(truth, left_out, dev),
        "scores": {m: {g: score(truth, said, keys) for g, keys in groups.items()}
                   for m, said in methods.items()},
    }
    if len(runs) > 1:
        out["agreement"] = {}
        for g, keys in groups.items():
            same = sum(len({methods[r][k] for r in runs}) == 1 for k in keys)
            pairs = {f"{a}={b}": sum(methods[a][k] == methods[b][k] for k in keys)
                     for i, a in enumerate(runs) for b in runs[i + 1:]}
            out["agreement"][g] = {"all_runs_same": [same, len(keys)], "pairs": pairs}
    with open(os.path.join(results, "scores.json"), "w") as f:
        json.dump(out, f, indent=1, sort_keys=True)
        f.write("\n")

    for group in groups:
        print(f"\n== {group} (n={len(groups[group])})")
        for m in methods:
            s = out["scores"][m][group]
            line = f"{m:11} right {share([s['right'], s['n']]):16}"
            line += f" cant_see found {share(s['cant_see_recall'])}; false cant_see {share(s['false_cant_see'])}"
            if s["no_answer"]:
                line += f"; no answer {s['no_answer']}"
            print(line)
        if "agreement" in out:
            print("all runs same:", share(out["agreement"][group]["all_runs_same"]))
    for group in ("dev", "held-out"):
        for m in methods:
            s = out["scores"][m][group]
            print(f"\n{m}, {group}: rows labelled, columns said")
            print(f"{'':10}" + "".join(f"{x:>10}" for x in SAID))
            for t in STATES:
                print(f"{t:10}" + "".join(f"{s['confusion'][t][x]:>10}" for x in SAID))
    print("\npixel rule:", tree, "| majority:", top)
    print("pixel rule on dev, leave one month out:",
          share([out["pixel_rule_dev_leave_one_month_out"]["right"], len(dev)]))


if __name__ == "__main__":
    main()
