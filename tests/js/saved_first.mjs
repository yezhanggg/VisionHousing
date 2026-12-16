/**
 * Runs the local app's saved-reply choice (web/js/lib/api.js: `withoutDrivers`, `savedRun`,
 * `sameEngine`, and `api.map` end to end) in Node, for tests/test_saved_first.py.
 *
 * Input (stdin, JSON): {"pairs": [[run with drivers, the same run without], ...],
 * "index": a saved index, "bodies": [POST /run bodies], "saved": {"<key>": saved run},
 * "hashes": [[a, b], ...],
 * "gates": [{"listed": exported states, "summary": the hashes in the server's summary,
 * "saved": the hashes in the saved summary, "sc": a scenario, "delay": ms the server takes to
 * answer the summary (optional)}]}.
 * Output (stdout, JSON): {"stripped": [withoutDrivers(first of each pair)],
 * "picked": [for each body: null when not saved, else the saved reply it reads],
 * "same": [sameEngine(a, b) for each pair of hashes],
 * "gates": [for each gate: {"reply": what api.map(sc) gave, "summary": what api.summary gave,
 * "asked": every address fetched, "at": ms after the start each was fetched}]}.
 */
import { sameEngine, savedRun, withoutDrivers } from "../../web/js/lib/api.js";

const chunks = [];
for await (const c of process.stdin) chunks.push(c);
const input = JSON.parse(Buffer.concat(chunks).toString("utf8"));

// The saved files, served from memory: /data/ST/runs/<key>.json.
globalThis.fetch = async (url) => {
  const m = /\/runs\/([^/]+)\.json$/.exec(String(url));
  const body = m ? input.saved[m[1]] : undefined;
  return {
    status: body === undefined ? 404 : 200,
    ok: body !== undefined,
    json: async () => structuredClone(body),
  };
};

const stripped = input.pairs.map(([withDrivers]) => withoutDrivers(structuredClone(withDrivers)));
const picked = [];
for (const body of input.bodies) {
  const load = savedRun(body, input.index);
  picked.push(load ? await load() : null);
}
const same = input.hashes.map(([a, b]) => sameEngine(a, b));

// The live client's choice, end to end: a fresh copy of api.js per case (its checks are kept
// per page), a fake server and saved files, and `api.map` of one scenario with the screens'
// own `api.summary` beside it.
const reply = (status, body) => ({
  status,
  ok: status < 400,
  headers: { get: () => null },
  json: async () => structuredClone(body),
});
const gates = [];
for (const [n, g] of (input.gates || []).entries()) {
  const asked = [];
  const at = [];
  const t0 = performance.now();
  const sampling = { seed: 0, draws: 2000 };
  const index = { ...sampling, schema_version: 2, package: ["adu", "fees"], maps: ["baseline", "adu", "fees", "package"] };
  globalThis.fetch = async (url) => {
    const u = String(url);
    asked.push(u);
    at.push(Math.round(performance.now() - t0));
    if (u === "/data/states.json") return reply(200, { states: g.listed.map((code) => ({ code })) });
    if (u === "/data/PA/index.json") return reply(200, index);
    if (u === "/data/PA/summary.json") return reply(200, { ...sampling, hashes: g.saved });
    if (u === "/data/PA/maps/adu.json") return reply(200, { from: "saved" });
    if (u === "/api/v1/states/PA/summary") {
      if (g.delay) await new Promise((ok) => setTimeout(ok, g.delay));
      return reply(200, { ...sampling, hashes: g.summary });
    }
    if (u.startsWith("/api/v1/states/PA/map?")) return reply(200, { from: "server" });
    return reply(404, {});
  };
  const fresh = await import(new URL(`../../web/js/lib/api.js?gate=${n}`, import.meta.url));
  const [got, summary] = await Promise.all([fresh.api.map(g.sc), fresh.api.summary("PA")]);
  gates.push({ reply: got, summary, asked: [...asked], at: [...at] });
}
process.stdout.write(JSON.stringify({ stripped, picked, same, gates }));
