// Runs every operation through the native binary and through siteflights.wasm on the
// same packed input and compares the bytes. Also measures size, memory and time.
//   node web/check.mjs NATIVE_BINARY [FRAMES_1280 FRAMES_2560]
// Each FRAMES folder holds ref.jpg, target.jpg and corners.json (eight numbers on ref).
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { gzipSync } from "node:zlib";
import { everyOperation, scene } from "./cases.js";
import { loadSiteFlights, pack, unpack, SiteFlightsError, SiteFlightsTrap } from "./siteflights.js";

const [native, ...frameDirs] = process.argv.slice(2);
const wasm = readFileSync(new URL("siteflights.wasm", import.meta.url));
const scratch = mkdtempSync(join(tmpdir(), "siteflights-check-"));
const failures = [];
const check = (ok, what) => { if (!ok) failures.push(what); };

function runNative(input) {
  writeFileSync(join(scratch, "in.bin"), input);
  execFileSync(native, ["run", join(scratch, "in.bin"), join(scratch, "out.bin")]);
  return readFileSync(join(scratch, "out.bin"));
}

const engine = await loadSiteFlights(wasm);
let compared = 0;
await everyOperation(async (name, op, files) => {
  const input = pack(new Map([...Object.entries(files), ["op", op]]));
  const a = runNative(input);
  const b = await engine.runBytes(input);
  const same = Buffer.compare(a, Buffer.from(b)) === 0;
  const out = unpack(b);
  const expectsError = ["unknown operation", "not a picture", "correct another grid"].includes(name);
  check(same, `${name}: native and wasm differ`);
  check(out.has("error") === expectsError, `${name}: ${out.has("error") ? new TextDecoder().decode(out.get("error")) : "no error"}`);
  compared++;
  console.log(`${same ? "same" : "DIFF"} ${name} in=${input.length} out=${b.length}${out.has("error") ? " (error, as asked)" : ""}`);
  return out;
});

// The one-call export still answers with the same bytes.
{
  const input = pack({ op: "pick", "in/a.bmp": scene(1) });
  const exports = engine.exports();
  const inAt = exports.blood_alloc(input.length, 16) >>> 0;
  new Uint8Array(exports.memory.buffer, inAt, input.length).set(input);
  const room = 1 << 20, outAt = exports.blood_alloc(room, 16) >>> 0;
  const length = exports.wd_run(inAt, input.length, outAt, room) >>> 0;
  const old = new Uint8Array(exports.memory.buffer, outAt, length).slice();
  check(Buffer.compare(Buffer.from(old), Buffer.from(await engine.runBytes(input))) === 0, "wd_run and wd_start answers differ");
}
// The engine's own message arrives as an ordinary error.
check(await engine.run("nothing", {}).catch((e) => e) instanceof SiteFlightsError, "engine error type");
// A real trap inside the wrapper: the first call is pointed outside memory.
const instantiate = WebAssembly.instantiate;
let sabotage = true;
WebAssembly.instantiate = async (...args) => {
  const made = await instantiate(...args);
  const real = made.exports;
  let trapped = false;
  return { exports: { ...real, memory: real.memory, wd_start: (...p) => {
    // An instance that trapped must never be called again.
    if (trapped) throw new Error("called after a trap");
    if (!sabotage) return real.wd_start(...p);
    sabotage = false;
    trapped = true;
    return real.wd_start(0xfffffff0, 64);
  } } };
};
const broken = await loadSiteFlights(wasm);
const picture = { "in/a.bmp": scene(1) };
const trapped = await broken.run("pick", picture).catch((e) => e);
check(trapped instanceof SiteFlightsTrap, `expected a trap, got ${trapped}`);
check(broken.restarts() === 1, "no new instance after a trap");
check((await broken.run("pick", picture)).has("pick.json"), "new instance does not work");
// Calls made while another is trapping wait for the new instance.
sabotage = true;
const overlapping = await loadSiteFlights(wasm);
const [first, second] = await Promise.allSettled([overlapping.run("pick", picture), overlapping.run("pick", picture)]);
check(first.reason instanceof SiteFlightsTrap, `overlapping: expected a trap, got ${first.reason}`);
check(second.status === "fulfilled" && second.value.has("pick.json"), `overlapping: the second call failed: ${second.reason}`);
check(overlapping.restarts() === 1, "overlapping: restarted more than once");
WebAssembly.instantiate = instantiate;
// An input too large to hold is an ordinary error.
const failed = await engine.runBytes({ length: 0xfffffff0 }).catch((e) => e);
check(failed instanceof SiteFlightsError || failed instanceof SiteFlightsTrap, `wrapper did not report ${failed}`);
check((await engine.run("pick", picture)).has("pick.json"), "engine does not work after a refused input");

const median = (xs) => xs.sort((a, b) => a - b)[Math.floor(xs.length / 2)];
console.log(`wasm bytes=${wasm.length} gzip -9=${gzipSync(wasm, { level: 9 }).length}`);
for (const dir of frameDirs) {
  const frame = readFileSync(join(dir, "target.jpg"));
  const reference = readFileSync(join(dir, "ref.jpg"));
  const corners = JSON.parse(readFileSync(join(dir, "corners.json"), "utf8"));
  const fresh = await loadSiteFlights(wasm);
  const inputs = [
    ["pick", { "in/a.jpg": frame }],
    ["lineup", { reference, frame, "params.json": JSON.stringify({ corners }) }],
    ["flatten", { frame, "params.json": JSON.stringify({ corners, width: 1200, height: 800 }) }],
  ];
  console.log(`frames ${dir}`);
  for (const [op, files] of inputs) {
    const input = pack(new Map([...Object.entries(files), ["op", op]]));
    const times = { native: [], wasm: [] };
    let a, b;
    for (let k = 0; k < 5; k++) {
      let t = performance.now();
      a = runNative(input);
      times.native.push(performance.now() - t);
      t = performance.now();
      b = await fresh.runBytes(input);
      times.wasm.push(performance.now() - t);
    }
    check(Buffer.compare(a, Buffer.from(b)) === 0, `${dir} ${op}: differ`);
    const out = unpack(b);
    const note = out.has("lineup.json") ? " " + new TextDecoder().decode(out.get("lineup.json")).slice(0, 60) : "";
    check(!out.has("error"), `${dir} ${op}: error`);
    console.log(`  ${op}: native ${median(times.native).toFixed(0)} ms, wasm ${median(times.wasm).toFixed(0)} ms, wasm memory so far ${(fresh.memoryBytes() / 1048576).toFixed(0)} MiB${note}`);
  }
}
rmSync(scratch, { recursive: true, force: true });
console.log(failures.length ? `FAILED\n${failures.join("\n")}` : `OK: ${compared} operations byte-identical, trap recovered`);
process.exit(failures.length ? 1 : 0);
