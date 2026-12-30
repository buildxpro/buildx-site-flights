#!/usr/bin/env python3
"""Rebuild the labelled walls as siteflights projects.

usage: make_projects.py FRAMEDIR OUTDIR
Writes OUTDIR/<wall>/ and OUTDIR/visits.txt ("wall month" per line).
"""
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def solve(a, b):
    n = len(b)
    m = [row + [v] for row, v in zip(a, b)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(m[r][c]))
        m[c], m[p] = m[p], m[c]
        for r in range(n):
            if r != c:
                f = m[r][c] / m[c][c]
                m[r] = [x - f * y for x, y in zip(m[r], m[c])]
    return [m[i][n] / m[i][i] for i in range(n)]


def homography(src, dst):
    """The plane map taking four points (x,y flat list) to four others."""
    a, b = [], []
    for i in range(4):
        x, y, u, v = src[2 * i], src[2 * i + 1], dst[2 * i], dst[2 * i + 1]
        a.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        a.append([0, 0, 0, x, y, 1, -v * x, -v * y])
        b += [u, v]
    h = solve(a, b)

    def apply(points):
        out = []
        for x, y in zip(points[::2], points[1::2]):
            w = h[6] * x + h[7] * y + 1
            out += [(h[0] * x + h[1] * y + h[2]) / w, (h[3] * x + h[4] * y + h[5]) / w]
        return out

    return apply


def project(out, frames, name, size, grid, visits):
    """visits: (month, frame, wall corners, the same four fixed points or None)."""
    root = os.path.join(out, name)
    ref = visits[0]
    wall = {"name": name, "floors": grid[0], "bays": grid[1],
            "flat_width": size[0], "flat_height": size[1], "credit": "Okiem Gregora",
            "reference": {"visit": ref[0], "frame": ref[1] + ".jpg", "wall": ref[2]}}
    if ref[3]:
        wall["reference"]["points"] = ref[3]
    if grid[2]:
        wall["cols"], wall["rows"] = grid[2], grid[3]
    for month, frame, corners, points in visits:
        folder = os.path.join(root, "visits", month)
        os.makedirs(folder, exist_ok=True)
        shutil.copyfile(os.path.join(frames, frame + ".jpg"), os.path.join(folder, frame + ".jpg"))
        date = f"{frame[:4]}-{frame[4:6]}-{frame[6:8]}"
        spec = {"file": frame + ".jpg"}
        if month != ref[0]:
            spec["points"] = points or corners
        with open(os.path.join(folder, "visit.json"), "w") as f:
            json.dump({"date": date, "frames": [spec]}, f)
    with open(os.path.join(root, "wall.json"), "w") as f:
        json.dump(wall, f)
    with open(os.path.join(out, "visits.txt"), "a") as f:
        for v in visits:
            f.write(f"{name} {v[0]}\n")


def plan(name):
    with open(os.path.join(HERE, name)) as f:
        return json.load(f)


def marked(p):
    """The reference frame of each month with its hand-marked corners."""
    marks = {m["frame"]: m["corners"] for m in p["marks"]}
    return [(m["name"], m["reference"], marks[m["reference"]]) for m in p["months"]]


def main():
    frames, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    open(os.path.join(out, "visits.txt"), "w").close()

    p = plan("../proof/walls-a.json")
    project(out, frames, "end-block", (p["flat_width"], p["flat_height"]),
            (4, 2, p["cols"], p["rows"]), [(m, f, c, None) for m, f, c in marked(p)])

    # The wide wall: the same four windows tapped each month. The plan holds them
    # in each month's flat pixels; take them back into that frame's pixels.
    p = plan("../proof/walls-abc.json")
    w, h = p["flat_width"], p["flat_height"]
    rect = [0, 0, w, 0, w, h, 0, h]
    ties = {t["frame"]: t["points"] for t in p["ties"]}
    project(out, frames, "wide", (w, h), (4, 3, p["cols"], p["rows"]),
            [(m, f, c, homography(rect, c)(ties[f])) for m, f, c in marked(p)])

    p = plan("walls-grid.json")
    for wall in p["walls"]:
        project(out, frames, wall["name"], (p["flat_width"], p["flat_height"]),
                (p["floors"], p["bays"], None, None),
                [(v["month"], v["frame"], v["corners"], None) for v in wall["visits"]])


if __name__ == "__main__":
    main()
