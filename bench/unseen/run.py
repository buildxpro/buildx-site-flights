#!/usr/bin/env python3
"""Read the unseen cells in the frozen order, one model and one run at a time.

    run.py PROJECTS MODEL RUN [--limit N] [--weekly-stop PERCENT]

PROJECTS holds <wall>/visits/<month>/request from `siteflights request`. Sends the
product reader's request (reader/read.py) and appends one JSON line per call to
runs/MODEL-runRUN.jsonl beside this file. Cells already answered or refused by
the model are skipped, so a stopped run continues. A call that got no reply is
not saved: the next run makes it again. Exits 1 while cells remain. Needs
SITEFLIGHTS_API_BASE and SITEFLIGHTS_API_KEY.
"""
import argparse
import http.client
import json
import os
import sys
import threading
import time
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "reader"))
import read  # noqa: E402


def weekly_used(base, key):
    request = urllib.request.Request(base.rstrip("/") + "/usage",
                                     headers={"Authorization": "Bearer " + key, "User-Agent": "siteflights-reader/1"})
    # A redirect would carry the key to another address.
    with read.opener(base).open(request, timeout=20) as reply:
        return float(json.load(reply)["usage"]["weekly"]["percent"])


def main():
    p = argparse.ArgumentParser()
    p.add_argument("projects")
    p.add_argument("model")
    p.add_argument("run", type=int)
    p.add_argument("--limit", type=int, default=10_000, help="first N cells of order.txt")
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--weekly-stop", type=float,
                   help="stop at this weekly use of OpenCode Go (default: 96 for gemini, else no stop)")
    a = p.parse_args()
    base, key = os.environ["SITEFLIGHTS_API_BASE"], os.environ["SITEFLIGHTS_API_KEY"].strip()
    url = read.endpoint(base)  # refused before the key is sent anywhere
    if a.weekly_stop is None:
        a.weekly_stop = 96.0 if "gemini" in a.model else 0
    out = os.path.join(HERE, "runs", f"{a.model}-run{a.run}.jsonl")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    done = set()
    if os.path.exists(out):
        with open(out) as f:
            done = {json.loads(line)["cell"] for line in f}
    with open(os.path.join(HERE, "order.txt")) as f:
        order = f.read().splitlines()[:a.limit]
    todo = [c for c in order if c not in done]
    session = str(uuid.uuid4())
    lock, stop = threading.Lock(), []
    requests = {}

    def one(cell):
        if stop:
            return
        wall, month, row, col = cell.split()
        folder = os.path.join(a.projects, wall, "visits", month, "request")
        with lock:
            if folder not in requests:
                requests[folder] = read.load_request(os.path.join(folder, "request.json"))
        req = requests[folder]
        found = [c for c in req["cells"] if (c["row"] + 1, c["col"] + 1) == (int(row), int(col))]
        assert len(found) == 1, cell
        usage = read.Usage(a.model, req["request"])
        client = read.Client(url, key, a.model, 180, 2, read.Cap(3), 6000, 3.0, usage)
        client.session = session
        crop, context = (read.read_bounded(read.picture_path(folder, found[0][k], pattern), read.MAX_CROP_BYTES)
                         for k, pattern in (("crop", read.CROP), ("context", read.CONTEXT)))
        started = time.time()
        try:
            facts = client.ask(req["prompt"], crop, context)
        except read.Stop as e:
            stop.append(str(e))
            return
        except read.Failed:
            return  # nothing to score: the next run asks again
        line = {"cell": cell, "facts": facts, "started": round(started, 1),
                "seconds": round(time.time() - started, 1), "usage": usage.total}
        with lock, open(out, "a") as f:
            f.write(json.dumps(line) + "\n")

    began = time.time()
    with ThreadPoolExecutor(a.workers) as pool:
        for at in range(0, len(todo), 8):
            if a.weekly_stop:
                try:
                    if weekly_used(base, key) >= a.weekly_stop:
                        stop.append(f"weekly use reached {a.weekly_stop}%")
                except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError) as e:
                    stop.append(f"cannot read the weekly use ({type(e).__name__})")
            if stop:
                break
            list(pool.map(one, todo[at:at + 8]))
    saved = set()
    if os.path.exists(out):
        with open(out) as f:
            saved = {json.loads(line)["cell"] for line in f}
    left = sum(1 for c in order if c not in saved)
    print(f"{a.model} run {a.run}: {len(order) - left}/{len(order)} read, {time.time() - began:.0f}s", stop[:1] or "")
    return 1 if left else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except read.Stop as e:
        sys.exit(str(e))
