#!/usr/bin/env python3
"""Score the unseen runs against the frozen blind labels.

    score.py            prints the tables and writes scores.json beside this file

Reads labels.csv and runs/*.jsonl. "Answered" means the method named a state
("Can't see" is a state); anything else is "Check this". The pair is Luna run k
with Argon's single run, on the cells Argon has read.
"""
import collections
import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
from score import STATES, from_reading  # noqa: E402  (the engine's rule)

BUILDINGS = {"rz": "Rzeszow (same series, new months)", "st": "Stainz (new pilot)", "gz": "Graz (new pilot)"}


def labels():
    with open(os.path.join(HERE, "labels.csv"), newline="") as f:
        return {f"{r['wall']} {r['month']} {int(r['row'])} {int(r['col'])}": (r["state"], r["hard"] == "yes")
                for r in csv.DictReader(f)}


def run(model, k):
    path = os.path.join(HERE, "runs", f"{model}-run{k}.jsonl")
    if not os.path.exists(path):
        return {}
    with open(path) as f:
        return {r["cell"]: (from_reading(r["facts"] or {}), r) for r in map(json.loads, f)}


def measure(truth, said, keys):
    answered = [k for k in keys if said[k]]
    cant = [k for k in keys if truth[k][0] == "cant_see"]
    said_cant = [k for k in keys if said[k] == "cant_see"]
    per = {s: {"labelled": 0, "answered": 0, "right": 0} for s in STATES}
    for k in keys:
        p = per[truth[k][0]]
        p["labelled"] += 1
        p["answered"] += bool(said[k])
        p["right"] += said[k] == truth[k][0]
    return {"cells": len(keys), "answered": len(answered),
            "right": sum(said[k] == truth[k][0] for k in keys), "per_state": per,
            "cant_see": {"labelled": len(cant), "hit": sum(said[k] == "cant_see" for k in cant),
                         "said_instead_a_state": sum(said[k] not in ("", "cant_see") for k in cant),
                         "said": len(said_cant), "false": sum(truth[k][0] != "cant_see" for k in said_cant)},
            "wrong": dict(collections.Counter(f"{truth[k][0]} read as {said[k]}" for k in answered
                                              if said[k] != truth[k][0]))}


def line(name, m):
    a, r, n = m["answered"], m["right"], m["cells"]
    pct = lambda x, y: f"{100 * x / y:.0f}%" if y else "-"
    return f"{name:44} n={n:<4} answered {a} ({pct(a, n)})  right of answered {r}/{a} ({pct(r, a)})"


def main():
    truth = labels()
    argon = run("gemini-4-argon", 1)
    methods = {}
    for k in (1, 2, 3):
        luna = run("gpt-6-luna", k)
        methods[f"luna run {k}"] = {c: v[0] for c, v in luna.items()}
        both = [c for c in luna if c in argon]
        methods[f"pair run {k}"] = {c: luna[c][0] if luna[c][0] == argon[c][0] else "" for c in both}
    methods["argon run 1"] = {c: v[0] for c, v in argon.items()}
    out = {"labels": len(truth), "hard_labels": sum(h for _, h in truth.values()), "methods": {}}
    for name, said in methods.items():
        assert set(said) <= set(truth)
        groups = {"all": sorted(said)}
        for prefix, building in BUILDINGS.items():
            groups[building] = [c for c in groups["all"] if c.startswith(prefix)]
        groups["sure labels only"] = [c for c in groups["all"] if not truth[c][1]]
        out["methods"][name] = {g: measure(truth, said, keys) for g, keys in groups.items()}
        print()
        for g in groups:
            print(line(f"{name}, {g}", out["methods"][name][g]))
        m = out["methods"][name]["all"]
        print("  per state (right/answered/labelled):",
              ", ".join(f"{s} {p['right']}/{p['answered']}/{p['labelled']}" for s, p in m["per_state"].items()))
        print("  can't see:", m["cant_see"])
        print("  wrong:", m["wrong"])
    lunas = [methods[f"luna run {k}"] for k in (1, 2, 3)]
    out["luna_same_in_all_runs"] = [sum(len({x[c] for x in lunas}) == 1 for c in lunas[0]), len(lunas[0])]
    usage = {}
    for model, k in (("gpt-6-luna", 1), ("gpt-6-luna", 2), ("gpt-6-luna", 3), ("gemini-4-argon", 1)):
        rows = [v[1] for v in run(model, k).values()]
        total = collections.Counter()
        for r in rows:
            for key in ("input_tokens", "output_tokens"):
                total[key] += r["usage"][key]
            for key in ("list_cost",):
                total[key] += r["usage"]["opencode_totals"][key]
            total["seconds"] += r["seconds"]
        usage[f"{model} run {k}"] = {"calls": len(rows), **{key: v / len(rows) for key, v in total.items()}}
    out["per_call"] = usage
    print("\nluna same in all runs:", out["luna_same_in_all_runs"])
    for name, u in usage.items():
        print(name, {k: round(v, 6) for k, v in u.items()})
    with open(os.path.join(HERE, "scores.json"), "w") as f:
        json.dump(out, f, indent=1, sort_keys=True)
        f.write("\n")


if __name__ == "__main__":
    main()
