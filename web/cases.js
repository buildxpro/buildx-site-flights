// Inputs shared by the check page and check.mjs: made-up pictures, no footage.

export const CORNERS = [90, 70, 550, 70, 550, 410, 90, 410];

/** A 640 x 480 picture of random blocks, shifted by (dx, dy), as a 24-bit BMP. */
export function scene(seed = 1, dx = 0, dy = 0) {
  let state = seed >>> 0 || 1;
  const below = (n) => {
    state ^= state << 13;
    state ^= state >>> 17;
    state ^= state << 5;
    return (state >>> 0) % n;
  };
  const w = 640, h = 480, stride = w * 3;
  const bmp = new Uint8Array(54 + stride * h).fill(255);
  const view = new DataView(bmp.buffer);
  bmp.fill(0, 0, 54);
  bmp.set([66, 77]);
  for (const [at, value] of [[2, bmp.length], [10, 54], [14, 40], [18, w], [22, h]]) view.setUint32(at, value, true);
  view.setUint16(26, 1, true);
  view.setUint16(28, 24, true);
  for (let k = 0; k < 500; k++) {
    const x = below(630) + dx, y = below(470) + dy, bw = 5 + below(30), bh = 5 + below(30), v = below(256);
    for (let j = Math.max(y, 0); j < Math.min(y + bh, h); j++) {
      const row = 54 + (h - 1 - j) * stride;
      bmp.fill(v, row + Math.max(x, 0) * 3, row + Math.max(Math.min(x + bw, w), 0) * 3);
    }
  }
  return bmp;
}

const json = JSON.stringify;

/** A two-visit project as the engine takes it, without answers. */
export function project() {
  return {
    "wall.json": json({ name: "Test wall", floors: 2, bays: 3, flat_width: 240, flat_height: 160, credit: "Made-up pictures", reference: { visit: "may", frame: "a.bmp", wall: CORNERS } }),
    "visits/may/visit.json": json({ date: "2026-05-01", frames: [{ file: "a.bmp" }] }),
    "visits/may/a.bmp": scene(1),
    "visits/june/visit.json": json({ date: "2026-06-01", frames: [{ file: "b.bmp", points: CORNERS }] }),
    "visits/june/b.bmp": scene(2),
  };
}

/** Every operation once. `run(name, op, files)` returns the output Map. */
export async function everyOperation(run) {
  const params = (p) => ({ "params.json": json(p) });
  const reference = scene(1), moved = scene(1, 12, 7);
  await run("pick", "pick", { "in/a.bmp": reference, "in/b.bmp": moved, "in/c.bmp": scene(3) });
  const found = await run("lineup", "lineup", { reference, frame: moved, ...params({ corners: CORNERS }) });
  const corners = JSON.parse(new TextDecoder().decode(found.get("lineup.json"))).corners;
  await run("flatten", "flatten", { frame: moved, ...params({ corners, width: 240, height: 160 }) });
  await run("cell", "cell", { frame: moved, ...params({ corners, width: 240, height: 160, floors: 2, bays: 3, row: 1, col: 2 }) });
  const files = project();
  await run("look", "look", { ...files, ...params({ visit: "june" }) });
  const july = { ...files, "visits/july/visit.json": json({ date: "2026-07-01", frames: [{ file: "c.bmp" }] }), "visits/july/c.bmp": moved };
  const shown = await run("look july", "look", { ...july, ...params({ visit: "july" }) });
  await run("confirm", "confirm", { ...july, "visits/july/look/look.json": shown.get("visits/july/look/look.json"), ...params({ visit: "july" }) });
  for (const [visit, state] of [["may", "open"], ["june", "window_in"]]) {
    const out = await run(`request ${visit}`, "request", { ...files, ...params({ visit }) });
    const request = JSON.parse(new TextDecoder().decode(out.get(`visits/${visit}/request/request.json`)));
    files[`visits/${visit}/answers.json`] = json({ version: 1, request: request.request, reader: "check", readings: request.cells.map((c) => ({ id: c.id, state })) });
  }
  await run("cells", "cells", { ...files, ...params({ visit: "june", answers: "visits/june/answers.json" }) });
  await run("report", "report", files);
  // Two readers who report facts: cell 2 differs, cell 3 has one reader silent.
  const request = JSON.parse(new TextDecoder().decode((await run("request two readers", "request", { ...files, ...params({ visit: "june" }) })).get("visits/june/request/request.json")));
  const facts = (face) => ({ hidden: "no", openings: "fitted", face });
  const reader = (name, faces) => ({ reader: name, readings: request.cells.flatMap((c, i) => (faces[i] === null ? [] : [{ id: c.id, ...facts(faces[i] ?? "finished") }])) });
  const two = { ...files, "visits/june/answers.json": json({ version: 1, request: request.request, readers: [reader("first", []), reader("second", [undefined, "insulation", null])] }) };
  const fix = { visit: "june", floor: 1, bay: 2, state: "clad", by: "A. Person", date: "2026-12-30", note: "seen on site", grid: request.grid };
  const fixed = await run("correct", "correct", { ...two, ...params(fix) });
  const corrected = { ...two, "visits/june/corrections.json": fixed.get("visits/june/corrections.json") };
  await run("correct again", "correct", { ...corrected, ...params({ ...fix, state: "insulated" }) });
  await run("report two readers", "report", corrected);
  await run("correct another grid", "correct", { ...files, ...params({ ...fix, grid: "0000000000000000" }) });
  await run("unknown operation", "nothing", {});
  await run("not a picture", "flatten", { frame: "no", ...params({ corners: CORNERS, width: 240, height: 160 }) });
}
