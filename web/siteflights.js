// JavaScript side of siteflights.wasm. ES module, no dependencies, no network.
// ABI and operations: web/WASM.md.

const text = new TextEncoder();
const plain = new TextDecoder();

export class SiteFlightsError extends Error {}

/** The engine trapped. The wrapper has already started a new instance. */
export class SiteFlightsTrap extends Error {}

/** Files (object or Map of name -> Uint8Array or string) to one input buffer. */
export function pack(files) {
  const entries = (files instanceof Map ? [...files] : Object.entries(files))
    .map(([name, data]) => [text.encode(name), typeof data === "string" ? text.encode(data) : data]);
  const size = entries.reduce((sum, [n, d]) => sum + 8 + n.length + d.length, 8);
  const out = new Uint8Array(size);
  const view = new DataView(out.buffer);
  out.set(text.encode("WD01"));
  view.setUint32(4, entries.length, true);
  let at = 8;
  for (const [name, data] of entries) {
    for (const part of [name, data]) {
      view.setUint32(at, part.length, true);
      out.set(part, at + 4);
      at += 4 + part.length;
    }
  }
  return out;
}

/** One output buffer to a Map of name -> Uint8Array. */
export function unpack(bytes) {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  let at = 8;
  const next = () => {
    const length = view.getUint32(at, true);
    const part = bytes.slice(at + 4, at + 4 + length);
    at += 4 + length;
    return part;
  };
  const files = new Map();
  for (let i = view.getUint32(4, true); i > 0; i--) {
    const name = plain.decode(next());
    files.set(name, next());
  }
  return files;
}

/**
 * `source` is the bytes of siteflights.wasm or a compiled WebAssembly.Module.
 * Calls are synchronous inside the instance; run it in a Worker to keep the page live.
 */
export async function loadSiteFlights(source) {
  const module = source instanceof WebAssembly.Module ? source : await WebAssembly.compile(source);
  const start = async () => (await WebAssembly.instantiate(module, {})).exports;
  let engine = await start();
  let restarts = 0;
  // Set from a trap until a new instance is ready.
  let broken = false;
  // Calls run one after another, so none can land on an instance that trapped.
  let queue = Promise.resolve();

  function call(wasm, input) {
    const alloc = (size) => {
      const at = wasm.blood_alloc(size, 16) >>> 0;
      if (!at) throw new SiteFlightsError("not enough memory for this input");
      return at;
    };
    const inAt = alloc(input.length);
    new Uint8Array(wasm.memory.buffer, inAt, input.length).set(input);
    // The engine keeps the finished answer until it is copied out, so an
    // operation runs once whatever the size of its result.
    const handle = wasm.wd_start(inAt, input.length);
    wasm.blood_free(inAt, input.length);
    const size = handle ? wasm.wd_size(handle) >>> 0 : 0;
    if (!size) throw new SiteFlightsError("not enough memory for the answer");
    const outAt = alloc(size);
    if (wasm.wd_take(handle, outAt, size) >>> 0 !== size) throw new SiteFlightsError("the engine lost its answer");
    // Memory may have grown during the calls, so the view is made afterwards.
    const out = new Uint8Array(wasm.memory.buffer, outAt, size).slice();
    wasm.blood_free(outAt, size);
    return out;
  }

  const restart = async () => {
    engine = await start();
    broken = false;
  };

  async function next(input) {
    if (broken) await restart();
    try {
      return call(engine, input);
    } catch (error) {
      // After a trap or a failed allocation the instance's memory is not to be trusted.
      broken = true;
      restarts++;
      await restart();
      if (error instanceof SiteFlightsError) throw error;
      throw new SiteFlightsTrap(`the engine stopped: ${error.message}`);
    }
  }

  function runBytes(input) {
    const result = queue.then(() => next(input));
    queue = result.catch(() => {});
    return result;
  }

  return {
    runBytes,
    /** Runs one operation. Resolves to the output files; rejects with the engine's message. */
    async run(op, files) {
      const input = files instanceof Map ? new Map(files) : new Map(Object.entries(files));
      input.set("op", op);
      const out = unpack(await runBytes(pack(input)));
      if (out.has("error")) throw new SiteFlightsError(plain.decode(out.get("error")));
      return out;
    },
    /** Linear memory size now. It only grows, so this is also the peak of this instance. */
    memoryBytes: () => engine.memory.buffer.byteLength,
    restarts: () => restarts,
    /** For the check scripts: the raw exports of the current instance. */
    exports: () => engine,
  };
}
