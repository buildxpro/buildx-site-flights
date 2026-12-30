import { everyOperation } from "./cases.js";
import { loadSiteFlights, pack, unpack } from "./siteflights.js";

const state = document.getElementById("state");
const list = document.getElementById("results");

async function check(bytes) {
  list.replaceChildren();
  state.textContent = "Running...";
  const engine = await loadSiteFlights(bytes);
  const started = performance.now();
  let failed = 0;
  await everyOperation(async (name, op, files) => {
    const t = performance.now();
    const out = unpack(await engine.runBytes(pack(new Map([...Object.entries(files), ["op", op]]))));
    const expected = ["unknown operation", "not a picture", "correct another grid"].includes(name);
    const ok = out.has("error") === expected;
    failed += ok ? 0 : 1;
    const item = document.createElement("li");
    item.textContent = `${ok ? "Works" : "Fails"}: ${name}, ${Math.round(performance.now() - t)} ms`;
    list.append(item);
    if (name === "flatten" && out.has("flat.jpg")) {
      const image = document.getElementById("flat");
      image.src = URL.createObjectURL(new Blob([out.get("flat.jpg")], { type: "image/jpeg" }));
      image.hidden = false;
    }
    return out;
  });
  const result = { failed, operations: list.children.length, memory: engine.memoryBytes(), ms: Math.round(performance.now() - started) };
  state.textContent = `${failed ? `${failed} of ${result.operations} failed` : `All ${result.operations} operations work`}. ${result.ms} ms, ${Math.round(result.memory / 1048576)} MiB of memory.`;
  globalThis.siteFlightsCheck = result;
}

const report = (error) => {
  state.textContent = `Could not run: ${error.message}`;
  globalThis.siteFlightsCheck = { failed: 1, error: error.message };
};

document.getElementById("wasm").addEventListener("change", async (event) => {
  const file = event.target.files[0];
  if (file) check(await file.arrayBuffer()).catch(report);
});

fetch("siteflights.wasm")
  .then((response) => {
    if (!response.ok) throw new Error("siteflights.wasm is missing; run web/build-wasm.sh");
    return response.arrayBuffer();
  })
  .then(check)
  .catch(report);
