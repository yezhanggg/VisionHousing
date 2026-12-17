/**
 * The one way the screens ask for data.
 *
 * Two modes, chosen when the site is built (`VITE_DATA_MODE`):
 *
 *   live    (default) ask the FastAPI back end, at `VITE_API_BASE` (default `/api/v1`, the same
 *           site). Every scenario works, including custom assumptions.
 *   static  no server at all: read the precomputed JSON files that
 *           `visionhousing export-static` wrote into web/public/data/ (served at /data/...).
 *           Only what was exported can be shown: the default-assumption runs of each reform
 *           alone (and each state bill alone), the full package and the baseline, with their
 *           county maps and exports. Anything else raises a
 *           `LocalOnlyError` whose message says to use the local app.
 *
 * Each function returns the same JSON in both modes, because the exporter saves the back
 * end's own replies. The file layout is written down in src/visionhousing/export_static.py.
 */

const ENV = import.meta.env || {};

/** "live" or "static". */
export const DATA_MODE = ENV.VITE_DATA_MODE === "static" ? "static" : "live";
export const IS_STATIC = DATA_MODE === "static";
/**
 * The assistant setting (VITE_ASSISTANT, set by vite.config.js from VISIONHOUSING_ASSISTANT or
 * `assistant:` in assumptions/static_site.yaml). True: the page never asks for the assistant
 * and shows no model-backed extra; the Ask box only says the assistant is not available.
 */
export const ASSISTANT_OFF = ENV.VITE_ASSISTANT === "off";
/**
 * The hosted assistant (VITE_ASK_HOSTED, set by vite.config.js for a static build with the
 * assistant on and `hosted_ask: "on"`): the static site's Ask box asks the site's own `/api/ask`
 * function (api/ask.py) instead of a back end. Same address as the page, so the page's
 * `connect-src 'self'` holds. False in every other build.
 */
export const ASK_HOSTED = IS_STATIC && !ASSISTANT_OFF && ENV.VITE_ASK_HOSTED === "on";
/** Whether this build can ask the assistant at all (the live server, or the hosted function). */
export const CAN_ASK = !ASSISTANT_OFF && (!IS_STATIC || ASK_HOSTED);
/** Where the hosted assistant answers (GET: status, POST: one ask). */
const HOSTED_ASK_URL = `${(ENV.BASE_URL || "/").replace(/\/+$/, "")}/api/ask`;
/** Where the live back end answers. */
export const API_BASE = (ENV.VITE_API_BASE || "/api/v1").replace(/\/+$/, "");
/** Where the static files are. */
export const DATA_BASE = `${(ENV.BASE_URL || "/").replace(/\/+$/, "")}/data`;

/**
 * The one line the static site shows for anything it cannot run (PRODUCT_SPINE.md §5: no
 * placeholders). Every part that needs the live back end either hides or shows
 * this same line, disabled; the older names below are kept as aliases so callers and tests
 * keep one import.
 */
export const LOCAL_LINE = "Runs in the local app only (make app); not on this public site.";
/** The plain note shown when a feature needs the live back end. */
export const LOCAL_ONLY = LOCAL_LINE;
/** The note for a mix of reforms the static site did not save. */
export const COMBO_ONLY = LOCAL_LINE;
/** The note for one reform the static site did not save (an extra scenario not exported). */
export const SCENARIO_ONLY = LOCAL_LINE;

/** Why the static site cannot show a scenario: custom assumptions, an unsaved reform, or an unsaved mix. */
function whyNot(sc) {
  if (Object.keys(sc.overrides || {}).length) return LOCAL_ONLY;
  if (sc.preset && sc.preset !== "central") return LOCAL_ONLY;
  return (sc.reforms || []).length === 1 ? SCENARIO_ONLY : COMBO_ONLY;
}

/** The note for a state exported before the tract columns existed. */
const NO_TRACT_COLUMNS = LOCAL_LINE;

/** Raised in static mode for anything that was not exported. */
export class LocalOnlyError extends Error {
  constructor(message = LOCAL_ONLY) {
    super(message);
    this.name = "LocalOnlyError";
  }
}

/** The back end's time limit passed (504); the run continues there. */
class SlowRunError extends Error {}

/** The back end's run queue was full (503 "busy"); `waitMs` is what it asked us to wait. */
class BusyError extends Error {
  constructor(message, waitMs) {
    super(message);
    this.waitMs = waitMs;
  }
}

/** Seconds in a Retry-After header as milliseconds, kept between 1 s and BUSY_WAIT_MAX_MS. */
export function busyWait(header) {
  const seconds = Number.parseFloat(header ?? "");
  if (!Number.isFinite(seconds) || seconds < 0) return BUSY_WAIT_MS;
  return Math.min(Math.max(seconds * 1000, 1000), BUSY_WAIT_MAX_MS);
}

async function getJson(url, init = {}) {
  const reply = await fetch(url, { ...init, headers: { accept: "application/json", ...init.headers } });
  const body = await reply.json().catch(() => null);
  const message = body?.message || `the request failed (${reply.status})`;
  if (reply.status === 504) throw new SlowRunError(message);
  if (reply.status === 503 && body?.error === "busy") {
    throw new BusyError(message, busyWait(reply.headers.get("retry-after")));
  }
  if (!reply.ok) throw new Error(message);
  return body;
}

const RETRY_MS = 15000;
const RETRIES = 6;
/** A full run queue: wait what the back end asks (Retry-After), but at most 5 s, 4 times. */
const BUSY_WAIT_MS = 2000;
const BUSY_WAIT_MAX_MS = 5000;
export const BUSY_RETRIES = 4;

/**
 * At most this many engine requests from one page are open at once; the rest wait their turn
 * here, in the order they were asked. The back end runs 2 jobs and lets 4 more wait
 * (src/visionhousing/api/runner.py); each engine request holds at most one of those places at a
 * time. A screen can ask for many at once (the run, its map, the tract funnel, the checks, the
 * ranking, a picked colour, the tiny maps; and the screens just left keep theirs open), so
 * without this one page could fill the queue and get "busy" (503) replies. Four leaves room for
 * another tab and for jobs a closed page left running.
 */
const ENGINE_AT_ONCE = 4;
let engineOpen = 0;
const engineWaiting = [];

/** Run `ask` (one engine request) when one of the page's ENGINE_AT_ONCE places is free. */
export async function engineSlot(ask) {
  if (engineOpen < ENGINE_AT_ONCE) engineOpen += 1;
  else await new Promise((go) => engineWaiting.push(go));
  try {
    return await ask();
  } finally {
    // Hand the place straight to the next request waiting, else free it.
    const next = engineWaiting.shift();
    if (next) next();
    else engineOpen -= 1;
  }
}

/**
 * Ask for something that runs the engine. A long run on a large state can pass the back
 * end's time limit (504); the run keeps going there and its result is cached, so ask again
 * a few times before giving up. A full run queue (503 "busy") clears as other runs finish,
 * so ask again after a short wait too; if it is still full, the back end's own plain message
 * ("the tool is busy with other runs; try again in about N seconds") is the error shown.
 */
async function retrying(ask, key = "", signal = null) {
  let slow = 0;
  let busy = 0;
  try {
    for (;;) {
      try {
        return await engineSlot(ask);
      } catch (err) {
        // A request the page stopped (a saved reply came first: `savedOr`) is not asked again.
        if (signal?.aborted) throw err;
        if (err instanceof SlowRunError && slow < RETRIES) {
          slow += 1;
          if (key) setSlowTry(key, slow);
          await new Promise((ok) => setTimeout(ok, RETRY_MS));
        } else if (err instanceof BusyError && busy < BUSY_RETRIES) {
          busy += 1;
          await new Promise((ok) => setTimeout(ok, err.waitMs));
        } else {
          throw err;
        }
      }
    }
  } finally {
    if (key && slow) setSlowTry(key, 0);
  }
}

/**
 * Which time-limit retry a request is on: the request's key (`slowKey`) -> n (1 to
 * `SLOW_RETRIES`), set when a reply passes the back end's time limit (504) and the request
 * waits to ask again, cleared when it ends. A screen reads it with `slowTry` and `onSlowTry`
 * to say "Still running — retrying (n of 6)" instead of only "Running…".
 */
export const SLOW_RETRIES = RETRIES;
const slowTries = new Map();
const slowListeners = new Set();

function setSlowTry(key, n) {
  if (n) slowTries.set(key, n);
  else slowTries.delete(key);
  for (const fn of slowListeners) fn(key, n);
}

/** The key of a posted request (the path and its body), as `slowTry` reads it. */
export const slowKey = (path, body) => `${path} ${JSON.stringify(body)}`;

/** The retry a request is on (0: none). */
export const slowTry = (key) => slowTries.get(key) || 0;

/** Call `fn(key, n)` on each change; returns the function that stops it. */
export function onSlowTry(fn) {
  slowListeners.add(fn);
  return () => slowListeners.delete(fn);
}

/** The words for a request on its nth time-limit retry ("" for none). */
export const slowWords = (n) => (n ? `Still running — retrying (${n} of ${RETRIES})` : "");

function post(path, body, signal = null) {
  return retrying(
    () =>
      getJson(`${API_BASE}${path}`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify(body),
        ...(signal ? { signal } : {}),
      }),
    slowKey(path, body),
    signal,
  );
}

const slowGet = (url, signal = null) => retrying(() => getJson(url, signal ? { signal } : {}), "", signal);

/**
 * GET an address the engine answers (a run, or a reply made from one): one of the page's
 * engine places, asked again on a full queue (503 busy) and past the time limit (504), as
 * `retrying` says. For the screens that build their own address.
 */
export const engineGet = slowGet;

/** Read one exported file; a missing file means "not in the static site" (`missing` says so). */
async function file(path, missing = LOCAL_ONLY) {
  const reply = await fetch(`${DATA_BASE}/${path}`, { headers: { accept: "application/json" } });
  if (reply.status === 404) throw new LocalOnlyError(missing);
  if (!reply.ok) throw new Error(`the data file failed to load (${reply.status})`);
  const value = await reply.json();
  // A screen file marked "$shared" refers to its state's shared pool (ST/pool.json).
  if (value && value.$shared) return unpackInSlices(value, await sharedPool(path.split("/")[0]));
  return unpackInSlices(value);
}

const pools = {};
/** A state's shared pool (`ST/pool.json`), read once. */
function sharedPool(st) {
  if (!pools[st]) {
    pools[st] = (async () => {
      const reply = await fetch(`${DATA_BASE}/${st}/pool.json`, { headers: { accept: "application/json" } });
      if (!reply.ok) throw new Error(`the data file failed to load (${reply.status})`);
      return makePool(await reply.json());
    })();
    // A failed read is forgotten, so the next file that needs the pool asks again.
    pools[st].catch(() => delete pools[st]);
  }
  return pools[st];
}

/** The shared pool as `{get(n)}`: entry n is what `{"$s": n}` stands for (exported for tests). */
export function makePool(raw) {
  const packed = raw && raw.$packed === 1;
  const entries = packed ? raw.$data : raw;
  const done = new Map();
  const pool = {
    get(n) {
      if (!done.has(n)) done.set(n, resolver(packed ? raw.$pool : [], pool)(entries[n]));
      return done.get(n);
    },
  };
  return pool;
}

/**
 * A function that puts packed data back together: `{"$p": n}` is block n of the file's own
 * pool, `{"$s": n}` block n of the state's shared pool, and `{"$c": keys, "$v": columns}` a
 * list of objects saved column by column. Every use gets a fresh copy, so a screen that edits
 * one place never changes another.
 */
function resolver(local, shared) {
  const done = new Map();
  const walk = (node) => {
    if (Array.isArray(node)) return node.map(walk);
    if (node && typeof node === "object") {
      const keys = Object.keys(node);
      if (keys.length === 1 && keys[0] === "$p") {
        const n = node.$p;
        if (!done.has(n)) done.set(n, walk(local[n]));
        return structuredClone(done.get(n));
      }
      if (keys.length === 1 && keys[0] === "$s") {
        if (!shared) throw new Error("this data file needs its state's shared pool");
        return structuredClone(shared.get(node.$s));
      }
      if (keys.length === 2 && "$c" in node && "$v" in node) {
        // The key list and the column list may themselves be pooled blocks.
        const names = walk(node.$c);
        const columns = walk(node.$v);
        const rows = columns.length ? columns[0].length : 0;
        const out = [];
        for (let r = 0; r < rows; r += 1) {
          const row = {};
          names.forEach((k, i) => { row[k] = columns[i][r]; });
          out.push(row);
        }
        return out;
      }
      const out = {};
      for (const k of keys) out[k] = walk(node[k]);
      return out;
    }
    return node;
  };
  return walk;
}

/**
 * Undo the exporter's packing (see "Packed files" in src/visionhousing/export_static.py):
 * a block that repeats is saved once in `$pool` and replaced by `{"$p": n}`; a block that
 * other files of the state repeat too is in the shared pool (`shared`, from `makePool`);
 * a list of like objects may be saved as columns. A file that is not packed comes back unchanged.
 */
export function unpack(value, shared = null) {
  if (!value || value.$packed !== 1 || !Array.isArray(value.$pool)) return value;
  return resolver(value.$pool, shared)(value.$data);
}

/** How long one slice of unpacking may hold the page (ms) before it lets the page draw. */
const SLICE_MS = 8;
/** How deep the sliced walk goes before it unpacks a block in one go. */
const SLICE_DEPTH = 4;

/** Let the page draw and handle input, then carry on (a macrotask, not a microtask). */
function breathe() {
  if (globalThis.scheduler?.yield) return globalThis.scheduler.yield();
  return new Promise((done) => setTimeout(done, 0));
}

/**
 * `unpack`, done a slice at a time: the first levels of the file are walked one block after
 * another, and the walk stops every `SLICE_MS` to let the page draw, so a large run file
 * (all five reforms together) never holds a phone's main thread for long while the scenario
 * change is moving on screen. The result is the same as `unpack` (exported for tests).
 */
export async function unpackInSlices(value, shared = null) {
  if (!value || value.$packed !== 1 || !Array.isArray(value.$pool)) return value;
  const walk = resolver(value.$pool, shared);
  let start = performance.now();
  const plain = (node) => {
    if (!node || typeof node !== "object") return false;
    if (Array.isArray(node)) return true;
    const keys = Object.keys(node);
    if (keys.length === 1 && (keys[0] === "$p" || keys[0] === "$s")) return false;
    return !(keys.length === 2 && "$c" in node && "$v" in node);
  };
  const step = async (node, depth) => {
    if (depth >= SLICE_DEPTH || !plain(node)) return walk(node);
    const arr = Array.isArray(node);
    const out = arr ? [] : {};
    for (const k of arr ? node.keys() : Object.keys(node)) {
      if (performance.now() - start > SLICE_MS) {
        await breathe();
        start = performance.now();
      }
      out[k] = await step(node[k], depth + 1);
    }
    return out;
  };
  return step(value.$data, 0);
}

const code = (st) => String(st || "").toUpperCase();

/**
 * A scenario as query fields in the link format the back end reads (`s`, `r`, `a`):
 * `{state, reforms, overrides}` -> "s=PA&r=adu,fees&a=adu.x~h".
 */
export function scenarioQuery({ state, reforms = [], overrides = {}, preset = "central" } = {}) {
  const qs = new URLSearchParams();
  if (state) qs.set("s", code(state));
  qs.set("r", reforms.join(","));
  const keys = Object.keys(overrides || {}).sort();
  if (keys.length) qs.set("a", keys.map((k) => `${k}~${overrides[k]}`).join(","));
  if (preset && preset !== "central") qs.set("preset", preset);
  return qs.toString().replace(/%2C/g, ",").replace(/%7E/gi, "~");
}

/** The body of POST /run and /compare for a scenario (default seed and draws). */
export function runBody({ state, reforms = [], overrides = {}, preset = "central" } = {}, extra = {}) {
  // The link keeps a custom value as text; the run body wants a number (l / c / h stay words).
  const pinned = Object.fromEntries(
    Object.entries(overrides || {}).map(([k, v]) => [k, /^[lch]$/.test(v) ? v : Number(v)]),
  );
  // The housing-cycle preset is sent only when it is not the default, so default runs keep
  // their cache keys and the static site's saved runs.
  const cycle = preset && preset !== "central" ? { preset } : {};
  return { state: code(state), reforms: [...reforms], overrides: pinned, seed: 0, ...cycle, ...extra };
}

/**
 * The name of an exported run: "baseline", one reform id, or "package" for all five
 * benchmark reforms. Returns "" for a scenario the static site does not hold.
 */
export function runKey({ reforms = [], overrides = {}, preset = "central" } = {}, all = []) {
  if (Object.keys(overrides || {}).length) return "";
  if (preset && preset !== "central") return "";
  if (!Array.isArray(reforms)) return "";
  if (reforms.length === 0) return "baseline";
  if (reforms.length === 1) return reforms[0];
  const same = all.length && reforms.length === all.length && all.every((r) => reforms.includes(r));
  return same ? "package" : "";
}

/**
 * The file name a download of a scenario is saved under, so each reform keeps its own file:
 * "visionhousing-PA-fees-seed0.csv", "...-package-...", "...-adu+fees-..." and, with
 * assumption changes or another housing cycle, "...-fees-changed-seed0.csv".
 */
export function downloadName(fmt, { state, reforms = [], overrides = {}, preset = "central" } = {}, all = []) {
  const list = Array.isArray(reforms) ? reforms : [];
  const same = all.length && list.length === all.length && all.every((r) => list.includes(r));
  const what = !list.length ? "baseline" : same ? "package" : list.join("+");
  const changed = Object.keys(overrides || {}).length || (preset && preset !== "central") ? "-changed" : "";
  return `visionhousing-${code(state)}-${what}${changed}-seed0.${fmt}`;
}

/** Every run key a state's export holds (the benchmark runs and any state bills). */
function savedRuns(idx) {
  return [...(idx.runs || []), ...(idx.extra_runs || [])];
}

let indexes = {};
/** The exporter's index for a state: which runs, counties and places it holds. */
function stateIndex(st) {
  indexes[st] ||= file(`${st}/index.json`, `${st} is not in the static site`);
  return indexes[st];
}

/** The note when the static site holds no comparisons for a state. */
export const COMPARISONS_LOCAL_ONLY = LOCAL_LINE;

/**
 * Static site: the comparisons (policy dials, interactions, matrix, ablation, ranking) are read
 * only when the state's index says `comparisons: true`; an older export, or a state the site
 * does not hold, gives the local-app note instead of a failed request.
 */
async function comparisonsSaved(st) {
  const idx = await stateIndex(code(st)).catch(() => ({}));
  if (idx?.comparisons !== true) throw new LocalOnlyError(COMPARISONS_LOCAL_ONLY);
}

/** The note when the static site holds no context file for a state (or no tract values). */
export const CONTEXT_LOCAL_ONLY = LOCAL_LINE;

/**
 * Static site: the state context (ST/context.json) is read only when the state's index says
 * `context: true`; otherwise the local-app note. Tract values are never on this site.
 */
async function contextSaved(st) {
  const idx = await stateIndex(code(st)).catch(() => ({}));
  if (idx?.context !== true) throw new LocalOnlyError(CONTEXT_LOCAL_ONLY);
  return file(`${code(st)}/context.json`, CONTEXT_LOCAL_ONLY);
}

const tractFiles = {};
/** One character per tract picks a value from a short list in a compact county file. */
const LOWER = "abcdefghijklm" + "nopqrstuvwxyz";
const TRACT_DIGITS = "0123456789" + LOWER + LOWER.toUpperCase();
/** One compact profile file, read once (a template, one county's tract values, or the county values). */
function tractFile(path, missing = "No tract profiles for this county on this site") {
  tractFiles[path] ||= file(path, missing);
  return tractFiles[path];
}

/**
 * One county profile from the compact county files (the same format, with every county of
 * the state in one values file): copied as the server wrote it, as for a tract.
 */
async function compactCounty(st, geoid) {
  const missing = `No profile for ${geoid} on this site`;
  const [template, data] = await Promise.all([
    tractFile(`${st}/profiles/county-template.json`, missing),
    tractFile(`${st}/profiles/county-values.json`, missing),
  ]);
  return assembleTract(template, data, geoid);
}

/** Rebuild one tract's profile from a compact template and county file (exported for tests). */
export function assembleTract(template, data, geoid) {
  if (data.raw && Object.hasOwn(data.raw, geoid)) return structuredClone(data.raw[geoid]);
  const t = data.geoids.indexOf(geoid);
  if (t < 0) throw new LocalOnlyError(`No profile for ${geoid} on this site`);
  const col = (k) => {
    const entry = data.cols[k];
    if (Array.isArray(entry)) return entry[t];
    if (entry && typeof entry === "object") {
      if ("=" in entry) return col(entry["="]);
      const i = entry.i[t];
      return entry.v[typeof i === "string" ? TRACT_DIGITS.indexOf(i) : i];
    }
    return entry;
  };
  const has = (p) => p < 0 || Boolean(col(p));
  const build = (node) => {
    switch (node[0]) {
      case "k": return node[1];
      case "c": return col(node[1]);
      case "e": return node[2][col(node[1])];
      case "p": {
        const words = node[3][col(node[1])];
        const numbers = words.length > 1 ? String(col(node[2])).split("|") : [];
        let text = words[0];
        for (let i = 1; i < words.length; i += 1) text += numbers[i - 1] + words[i];
        return text;
      }
      case "x": return build(node[2][col(node[1])]);
      case "o": {
        const order = String(col(node[1]));
        return order ? order.split(",").map((i) => build(node[2][Number(i)])) : [];
      }
      case "d": {
        // A third slot holds this tract's key order when it differs from the template's.
        const order = node.length > 2 ? String(col(node[2]) ?? "") : "";
        const entries = order ? order.split(",").map((i) => node[1][Number(i)]) : node[1];
        const out = {};
        for (const [key, child, p] of entries) if (has(p)) out[key] = build(child);
        return out;
      }
      default: return node[1].filter(([, p]) => has(p)).map(([child]) => build(child));
    }
  };
  return build(template);
}

/**
 * The static file layout this page understands (`schema_version` in each `ST/index.json`,
 * written by src/visionhousing/export_static.py). An index without the field is version 1:
 * before the baseline card file and the hearing briefs.
 */
export const STATIC_SCHEMA = 2;

/** The note when the static files are newer than this page. */
export function schemaNewer(v) {
  return `This site's data use file layout ${v}; this page reads up to ${STATIC_SCHEMA}. Reload the page to get the matching version. Until then, controls that need the newer files are off.`;
}

/**
 * What this build can honour for a state: `{schema, newer, reason}`. On the live app every
 * control works; on the static site the index's `schema_version` is checked, so a control the
 * page does not understand is switched off with its reason, never quietly shown differently.
 */
export async function staticSupport(st) {
  if (!IS_STATIC) return { schema: STATIC_SCHEMA, newer: false, reason: "" };
  try {
    const idx = await stateIndex(code(st));
    const schema = Number.isInteger(idx.schema_version) ? idx.schema_version : 1;
    const newer = schema > STATIC_SCHEMA;
    return { schema, newer, reason: newer ? schemaNewer(schema) : "", index: idx };
  } catch {
    return { schema: 0, newer: false, reason: `${code(st)} is not in the static site`, index: null };
  }
}

/** The note for a state whose export predates the baseline card file. */
export const NO_BASELINE_CARD = LOCAL_LINE;

/**
 * The state's baseline card (years, permit columns, release, cutoff, gap, nowcast, window
 * sensitivity, reconciliation) with its display rows under `view`, as the server wrote them;
 * `null` when the state has none (the synthetic test state). Live: from GET /states/ST/summary.
 * Static: `ST/baseline-card.json` (schema 2), else the saved summary's field, else LocalOnlyError.
 */
export async function baselineCard(st) {
  const s = code(st);
  if (!IS_STATIC) return (await api.summary(s))?.baseline_card ?? null;
  const support = await staticSupport(s);
  if (support.newer) throw new LocalOnlyError(support.reason);
  if (support.index?.baseline_card) return file(`${s}/baseline-card.json`, NO_BASELINE_CARD);
  const summary = await file(`${s}/summary.json`).catch(() => null);
  if (summary?.baseline_card) return summary.baseline_card;
  throw new LocalOnlyError(NO_BASELINE_CARD);
}

/**
 * Where the two-page hearing brief of a scenario is, or `{url: "", reason}` when this build
 * cannot give it: live GET /export/hearing; static `ST/exports/<key>.hearing.html` when the
 * index lists the run under `hearing_briefs`.
 */
export async function hearingBrief(sc) {
  if (!IS_STATIC) return { url: `${API_BASE}/export/hearing?${scenarioQuery(sc)}`, reason: "" };
  const st = code(sc.state);
  const support = await staticSupport(st);
  if (support.newer || !support.index) return { url: "", reason: support.reason };
  const key = runKey(sc, support.index.package || []);
  if (!key) return { url: "", reason: whyNot(sc) };
  if (!(support.index.hearing_briefs || []).includes(key)) {
    return {
      url: "",
      reason: savedRuns(support.index).includes(key)
        ? LOCAL_LINE
        : whyNot(sc),
    };
  }
  return { url: `${DATA_BASE}/${st}/exports/${key}.hearing.html`, reason: "" };
}

/** The note when the static site holds no switch ranges for a reform. */
export const SWITCH_LOCAL_ONLY = LOCAL_LINE;

/**
 * Static site: a benchmark reform's saved switch ranges (`ST/switch-ranges/<reform>.json`, listed
 * under `switch_ranges` in the index): its top three drivers, each fixed at its low, central and
 * high value on the run's own draws, with the state's likely range (`settings.<s>.state`) and,
 * when the export kept them, each county's (`settings.<s>.counties`). The records are the
 * engine's, copied as they are. A reform the index does not list, or a live build (which re-runs
 * the engine instead), gives a `LocalOnlyError`.
 */
export async function switchRanges(st, reform) {
  if (!IS_STATIC) throw new LocalOnlyError(SWITCH_LOCAL_ONLY);
  const s = code(st);
  const idx = await stateIndex(s).catch(() => ({}));
  if (!(idx.switch_ranges || []).includes(reform)) throw new LocalOnlyError(SWITCH_LOCAL_ONLY);
  return file(`${s}/switch-ranges/${encodeURIComponent(reform)}.json`, SWITCH_LOCAL_ONLY);
}

/**
 * The likely range of one switch-range record as text, `{p10, p50, p90}`: the record's own
 * `shown` text when it carries one, otherwise the three values the engine wrote at the end of
 * its formula ("... = 1,245 units, 2,258 units, 3,700 units"). Nothing is rounded or worked out
 * here; a record with neither gives null, and the screen says the range is not in the file.
 */
export function switchRangeText(record) {
  const shown = record?.shown;
  if (shown && typeof shown === "object" && shown.p10 && shown.p50 && shown.p90) {
    return { p10: String(shown.p10), p50: String(shown.p50), p90: String(shown.p90) };
  }
  // The tail after the last "=" lists the three values with their unit. A comma inside a
  // number has no space after it; the comma between two values does.
  const formula = String(record?.formula || "");
  if (!formula.includes("=")) return null;
  const parts = formula.slice(formula.lastIndexOf("=") + 1).trim().split(/,\s+(?=-?\$?\d)/);
  if (parts.length !== 3 || !parts.every((x) => /\d/.test(x))) return null;
  return { p10: parts[0].trim(), p50: parts[1].trim(), p90: parts[2].trim() };
}

/** True when the scenario (state, reforms, overrides) can be shown in this build. */
export async function canShow(scenario) {
  if (!IS_STATIC) return true;
  try {
    const idx = await stateIndex(code(scenario.state));
    const key = runKey(scenario, idx.package || []);
    return Boolean(key && savedRuns(idx).includes(key));
  } catch {
    return false;
  }
}

/**
 * The scenario behind `api.stateTracts(st, reforms, overrides)`: `reforms` is a list of reform
 * ids (or one id); `overrides` are assumption overrides as in the link format.
 */
function tractScenario(st, reforms = [], overrides = {}) {
  const list = Array.isArray(reforms) ? reforms : [reforms].filter(Boolean);
  return { state: code(st), reforms: list, overrides: overrides || {} };
}

/** Search text matching the back end's place search (name or code contains q). */
function matchPlaces(places, q, limit) {
  const needle = String(q || "").trim().toLowerCase();
  const hits = needle
    ? places.filter((p) => p.name.toLowerCase().includes(needle) || p.geoid.includes(needle))
    : places;
  return hits.slice(0, limit);
}

const live = {
  states: () => getJson(`${API_BASE}/states`),
  summary: (st, signal) => slowGet(`${API_BASE}/states/${code(st)}/summary`, signal),
  county: (st, fips, query = "", signal = null) =>
    slowGet(`${API_BASE}/states/${code(st)}/counties/${fips}${query ? `?${query}` : ""}`, signal),
  reforms: () => getJson(`${API_BASE}/reforms`),
  /** Every scenario (benchmarks, bills, extra scenarios) with its description and exclusions. */
  scenarios: () => getJson(`${API_BASE}/scenarios`),
  reform: (key) => getJson(`${API_BASE}/reforms/${encodeURIComponent(key)}`),
  run: (body, signal) => post("/run", body, signal),
  compare: (body) => post("/compare", body),
  ledger: ({ q = "", state = "" } = {}) => {
    const qs = new URLSearchParams();
    if (q) qs.set("q", q);
    if (state) qs.set("state", code(state));
    return getJson(`${API_BASE}/ledger${qs.size ? `?${qs}` : ""}`);
  },
  provenance: (st) => getJson(`${API_BASE}/provenance${st ? `?state=${code(st)}` : ""}`),
  validation: (st = "TL", signal = null) => slowGet(`${API_BASE}/validation?state=${code(st)}`, signal),
  map: (sc, signal) => slowGet(`${API_BASE}/states/${code(sc.state)}/map?${scenarioQuery(sc)}`, signal),
  /** Every tract's id, county and interior point (GET /states/ST/tract-points); load once. */
  tractPoints: (st) => slowGet(`${API_BASE}/states/${code(st)}/tract-points`),
  /**
   * The homes every tract gains under a scenario, column by column and keyed by `geoids`
   * (GET /states/ST/tracts): P10 / P50 / P90, each reform's P50, class, county and state
   * totals; reforms that work by county are in `county_only`.
   */
  stateTracts: (st, reforms = [], overrides = {}, signal = null) =>
    slowGet(`${API_BASE}/states/${code(st)}/tracts?${scenarioQuery(tractScenario(st, reforms, overrides))}`, signal),
  /**
   * One tract-level reform's map funnel (lots in scope, fit, feasible, expected permits), per
   * tract, county and state (GET /states/ST/tract-funnel). The reform runs alone, so a
   * package's `funnels` entry asks for exactly this.
   */
  tractFunnel: (st, reform, overrides = {}, signal = null) =>
    slowGet(`${API_BASE}/states/${code(st)}/tract-funnel?${scenarioQuery(tractScenario(st, [reform], overrides))}`, signal),
  outlines: (st) => getJson(`${API_BASE}/states/${code(st)}/outlines`),
  /**
   * Homes permitted by county and year (GET /states/ST/permit-years): the past years from the
   * pack's permit table with the rate per 1,000 homes and its class worked out by the server,
   * and the baseline's projected years 2027-2031 on the same scale.
   */
  permitYears: (st, signal) => slowGet(`${API_BASE}/states/${code(st)}/permit-years`, signal),
  /**
   * The timeline's files (ui/projection.js): `name` is "index.json" (models, years, classes) or
   * a model's file named by the index ("adu.json"), as the export saves them (ST/projection/).
   */
  projection: (st, name, signal = null) =>
    slowGet(`${API_BASE}/states/${code(st)}/projection/${encodeURIComponent(name)}`, signal),
  /**
   * State legislative district outlines (GET /states/ST/district-outlines), when the state
   * has them; an empty collection or an error means "no district layer".
   */
  districtOutlines: (st, chamber = "lower") =>
    getJson(`${API_BASE}/states/${code(st)}/district-outlines?chamber=${encodeURIComponent(chamber)}`),
  /**
   * Comparisons (GET /states/ST/comparisons?part=): `part` is "interactions", "dials",
   * "matrix", "ablation" or "ranking". State and county results only; slow the first time.
   */
  comparisons: (st, part = "interactions") =>
    slowGet(`${API_BASE}/states/${code(st)}/comparisons?part=${encodeURIComponent(part)}`),
  evidence: (reform = "") => getJson(`${API_BASE}/evidence${reform ? `?reform=${encodeURIComponent(reform)}` : ""}`),
  reportCard: (st) => slowGet(`${API_BASE}/report-card?state=${code(st)}`),
  places: (st, { q = "", level = "county", limit = 25 } = {}) => {
    const qs = new URLSearchParams({ level, limit: String(limit) });
    if (q) qs.set("q", q);
    return getJson(`${API_BASE}/places/${code(st)}?${qs}`);
  },
  profile: (st, geoid) => getJson(`${API_BASE}/profile/${code(st)}/${geoid}`),
  /** Where to download the scenario as `csv` or `html` (the brief); "" if not available. */
  exportUrl: async (fmt, sc) => `${API_BASE}/export/${fmt}?${scenarioQuery(sc)}`,
  /**
   * The state context (GET /states/ST/context): definitions once, state and county values
   * column by column with the server's printed texts, ranks and bins, and the panel's
   * groups and words. `county` adds that county's tracts. Background facts, never read by
   * the estimate.
   */
  context: (st, { county = "" } = {}) =>
    getJson(`${API_BASE}/states/${code(st)}/context${county ? `?level=tract&county=${encodeURIComponent(county)}` : ""}`),
  /** Where to download the county screen as CSV; "" when not available. */
  contextScreenCsv: async (st) => `${API_BASE}/states/${code(st)}/context/screen?format=csv`,
  /**
   * The five largest moves into and out of one county (GET /states/ST/context/flows),
   * tax filers, with the server's printed texts. Local app only.
   */
  contextFlows: (st, county) =>
    getJson(`${API_BASE}/states/${code(st)}/context/flows?county=${encodeURIComponent(county)}`),
};

const fixed = {
  states: () => file("states.json"),
  /**
   * One comparisons part, saved by the exporter as ST/comparisons/<part>.json (default seed and
   * draws). Read only when ST/index.json says `comparisons: true`; otherwise the local-app note.
   */
  comparisons: async (st, part = "interactions") => {
    await comparisonsSaved(st);
    return file(`${code(st)}/comparisons/${encodeURIComponent(part)}.json`, COMPARISONS_LOCAL_ONLY);
  },
  summary: (st) => file(`${code(st)}/summary.json`),
  county: async (st, fips, query = "") => {
    // The county panel holds the baseline, every reform and the package at default
    // assumptions, whatever is switched on; custom assumptions need the back end.
    if (/(^|&)(a|preset|p|seed|draws)=/.test(query)) throw new LocalOnlyError();
    return file(`${code(st)}/counties/${fips}.json`, `No data for county ${fips} on this site`);
  },
  reforms: () => file("reforms.json"),
  /**
   * The exporter does not save GET /scenarios, so it is not asked for (a missing file would be a
   * failed request): the screens use their own short lines, and a mix of reforms is not on the
   * static site anyway, so no overlap rule is needed here.
   */
  scenarios: async () => {
    throw new LocalOnlyError(SCENARIO_ONLY);
  },
  reform: (key) => file(`reforms/${encodeURIComponent(key)}.json`),
  run: async (body) => {
    const st = code(body.state);
    const idx = await stateIndex(st);
    if ((body.seed ?? 0) !== idx.seed || (body.draws ?? idx.draws) !== idx.draws) throw new LocalOnlyError();
    const key = runKey(body, idx.package || []);
    if (!key || !savedRuns(idx).includes(key)) throw new LocalOnlyError(whyNot(body));
    return file(`${st}/runs/${key}.json`);
  },
  compare: async (body) => {
    const st = code(body.state);
    if (body.scenarios || Object.keys(body.overrides || {}).length) throw new LocalOnlyError();
    const idx = await stateIndex(st);
    const key = runKey(body, idx.package || []);
    if (!key || !idx.compare.includes(key)) throw new LocalOnlyError();
    return file(`${st}/compare/${key}.json`);
  },
  map: async (sc) => {
    const st = code(sc.state);
    const idx = await stateIndex(st);
    const key = runKey(sc, idx.package || []);
    if (!key || !(idx.maps || []).includes(key)) throw new LocalOnlyError(whyNot(sc));
    return file(`${st}/maps/${key}.json`);
  },
  tractPoints: async (st) => {
    const s = code(st);
    if (!(await stateIndex(s)).tract_points) throw new LocalOnlyError(NO_TRACT_COLUMNS);
    return file(`${s}/tract-points.json`);
  },
  stateTracts: async (st, reforms = [], overrides = {}) => {
    const sc = tractScenario(st, reforms, overrides);
    const idx = await stateIndex(sc.state);
    if (!idx.tracts) throw new LocalOnlyError(NO_TRACT_COLUMNS);
    const key = runKey(sc, idx.package || []);
    if (!key || !idx.tracts.includes(key)) throw new LocalOnlyError(whyNot(sc));
    return file(`${sc.state}/tracts/${key}.json`);
  },
  tractFunnel: async (st, reform, overrides = {}) => {
    const sc = tractScenario(st, [reform], overrides);
    const idx = await stateIndex(sc.state);
    if (!idx.tract_funnels) throw new LocalOnlyError(NO_TRACT_COLUMNS);
    if (Object.keys(sc.overrides).length) throw new LocalOnlyError();
    if (!idx.tract_funnels.includes(reform)) throw new LocalOnlyError(`${reform} has no tract funnel on this site.`);
    return file(`${sc.state}/tract-funnel/${reform}.json`);
  },
  outlines: (st) => file(`${code(st)}/outlines.json`, `${code(st)} is not in the static site`),
  permitYears: async (st) => {
    const s = code(st);
    if (!(await stateIndex(s)).permit_years) throw new LocalOnlyError(LOCAL_LINE);
    return file(`${s}/permit-years.json`);
  },
  projection: async (st, name) => {
    const s = code(st);
    if (!(await stateIndex(s)).projection) throw new LocalOnlyError(LOCAL_LINE);
    return file(`${s}/projection/${encodeURIComponent(name)}`);
  },
  districtOutlines: async () => {
    throw new LocalOnlyError(LOCAL_LINE);
  },
  evidence: async (reform = "") => {
    const all = await file("evidence.json");
    if (!reform) return all;
    const entries = all.entries.filter((e) => e.reform === reform);
    return { count: entries.length, entries };
  },
  reportCard: (st) => file(`${code(st)}/report-card.json`, `No report card for ${code(st)} on this site`),
  ledger: async ({ q = "", state = "" } = {}) => {
    const all = await file(state ? `${code(state)}/ledger.json` : "ledger.json");
    if (!q) return all;
    const needle = q.toLowerCase();
    const parameters = all.parameters.filter((e) => JSON.stringify(e).toLowerCase().includes(needle));
    return { ...all, count: parameters.length, parameters };
  },
  provenance: (st) => file(st ? `${code(st)}/provenance.json` : "provenance.json"),
  validation: (st = "TL") => file(`${code(st)}/validation.json`),
  places: async (st, { q = "", level = "county", limit = 25 } = {}) => {
    const s = code(st);
    // Only counties are listed (a tract has no page); `level` is the live call's.
    if (level !== "county") throw new LocalOnlyError(LOCAL_LINE);
    const list = await file(`${s}/places/counties.json`, `${s} is not in the static site`);
    return { ...list, places: matchPlaces(list.places, q, limit) };
  },
  profile: async (st, geoid) => {
    const s = code(st);
    // Counties only: a tract has no page, so its saved profile is never asked for here.
    if (String(geoid).length !== 5) throw new LocalOnlyError(LOCAL_LINE);
    const idx = await stateIndex(s);
    if (idx.county_profile_format === "compact") return compactCounty(s, String(geoid));
    return file(`${s}/profiles/${geoid}.json`, `No profile for ${geoid} on this site`);
  },
  exportUrl: async (fmt, sc) => {
    const st = code(sc.state);
    try {
      const idx = await stateIndex(st);
      const key = runKey(sc, idx.package || []);
      return key && (idx.exports || []).includes(key) ? `${DATA_BASE}/${st}/exports/${key}.${fmt}` : "";
    } catch {
      return "";
    }
  },
  /** The saved state context (state and county values only; tracts stay in the local app). */
  context: (st) => contextSaved(st),
  contextScreenCsv: async () => "",
  /** The moves between counties stay in the local app (the panel prints its own words). */
  contextFlows: async () => {
    throw new LocalOnlyError(CONTEXT_LOCAL_ONLY);
  },
};

/*
 * Saved results in the local app.
 *
 * `make app` builds the page with the static site's files beside it (web/public/data, served
 * at /data), so the default scenarios the export saved (the baseline, each reform alone, the
 * package, the state's bills: default seed and draws, no changed assumptions, the typical
 * housing cycle) are already on disk next to the page. When those files were made by the same
 * engine the server runs now (the same code, data and assumptions fingerprints, at the same
 * seed and draws), the screens read them instead of waiting for a fresh run: the numbers are
 * the same by construction. Any other scenario, any difference, or a missing file asks the
 * server, as before.
 *
 * The server's fingerprints come from the state's summary (GET /states/ST/summary, which the
 * screens ask for anyway; it carries the hashes of the default runs). A reply the export does
 * not hold is asked for at once. One it holds waits for that check, at most `SAVED_WAIT_MS`;
 * then the server is asked too, and whichever answers first is shown (a saved reply that comes
 * first stops the page waiting for the server's). After the first visit the server keeps the
 * summary, so the check is quick.
 */

/** How long a saved reply waits for the "same engine?" check before the server is asked too (ms). */
const SAVED_WAIT_MS = 10000;
const FINGERPRINTS = ["code", "data", "assumptions"];

/** True when two `hashes` records name the same engine: code, data and assumptions, all given. */
export function sameEngine(a, b) {
  return Boolean(a && b) && FINGERPRINTS.every((k) => typeof a[k] === "string" && a[k] !== "" && a[k] === b[k]);
}

/** The exported states listed beside the page (`/data/states.json`), read once; [] when none. */
let savedList = null;
function savedStates() {
  savedList ||= file("states.json")
    .then((d) => (d?.states || []).map((x) => x.code))
    .catch(() => []);
  return savedList;
}

const summaries = {};
/**
 * The server's summary of a state, asked once per page and shared by the screens and the
 * check below (a failed ask is forgotten, so a later one asks again).
 */
function liveSummary(st) {
  const s = code(st);
  summaries[s] ||= live.summary(s).catch((err) => {
    delete summaries[s];
    throw err;
  });
  return summaries[s];
}

const savedGates = {};
/**
 * The state's check, made once per page. `index`: the saved index when the export holds the
 * state (else null), known from two small files. `same`: true when the saved runs come from
 * the engine the server runs now (the hashes, seed and draws of the saved summary and the
 * server's own); it waits for the server's summary.
 */
function savedGate(st) {
  if (!savedGates[st]) {
    const listed = savedStates().then((list) => list.includes(st));
    const index = listed.then(async (yes) => {
      if (!yes) return null;
      try {
        const idx = await stateIndex(st);
        const schema = Number.isInteger(idx.schema_version) ? idx.schema_version : 1;
        return schema > STATIC_SCHEMA ? null : idx;
      } catch {
        return null;
      }
    });
    // The two summaries and the state's shared pool are asked beside the index, not after it.
    const same = listed.then(async (yes) => {
      if (!yes) return false;
      try {
        const [idx, saved, now] = await Promise.all([index, file(`${st}/summary.json`), liveSummary(st)]);
        if (!idx || !sameEngine(saved?.hashes, now?.hashes)) return false;
        return idx.seed === now.seed && idx.draws === now.draws && saved.seed === now.seed && saved.draws === now.draws;
      } catch {
        return false;
      }
    });
    index.then((idx) => idx && sharedPool(st)).catch(() => {});
    savedGates[st] = { index, same };
  }
  return savedGates[st];
}

/** The live page asks for the list of exported states as it loads, before any screen asks. */
if (!IS_STATIC && typeof window !== "undefined") savedStates();

/**
 * A saved single-reform run (saved with its top drivers) as the server sends it without them:
 * no drivers, no drivers slide (the other slides numbered again) and no top inputs in the
 * evidence mix. Checked against the server's own two replies in tests/test_saved_first.py.
 */
export function withoutDrivers(run) {
  const e = run?.explanation;
  if (e && typeof e === "object") {
    if (e.drivers && typeof e.drivers === "object") e.drivers = {};
    if (Array.isArray(e.slides)) {
      const kept = e.slides.filter((x) => x?.kind !== "drivers");
      if (e.slides.every((x, i) => x?.n === i + 1)) kept.forEach((x, i) => { x.n = i + 1; });
      e.slides = kept;
    }
  }
  for (const r of Object.values(run?.evidence?.reforms || {})) {
    if (Array.isArray(r?.evidence_mix?.top_inputs)) r.evidence_mix.top_inputs = [];
  }
  return run;
}

const RUN_FIELDS = new Set(["state", "reforms", "overrides", "seed", "draws", "explain", "drivers", "preset"]);

/**
 * The saved run that is exactly the reply to `body`, as a loader, or null. The export saves
 * each run with its explanation (`explanations` in the index) and a reform alone also with its
 * top drivers; a request with drivers off gets that run without them (`withoutDrivers`).
 */
export function savedRun(body, idx) {
  if (!body || Object.keys(body).some((k) => !RUN_FIELDS.has(k))) return null;
  if ((body.seed ?? 0) !== idx.seed || (body.draws ?? idx.draws) !== idx.draws) return null;
  const key = runKey(body, idx.package || []);
  if (!key || !savedRuns(idx).includes(key)) return null;
  const explain = body.explain ?? true;
  if (explain !== (idx.explanations === true)) return null;
  const alone = key !== "baseline" && key !== "package";
  // An index that does not say whether a reform alone was saved with its drivers is not used.
  if (explain && alone && typeof idx.drivers !== "boolean") return null;
  const withDrivers = explain && alone && idx.drivers;
  const drivers = body.drivers ?? false;
  if (drivers && !withDrivers) return null;
  const st = code(body.state);
  return () => file(`${st}/runs/${key}.json`).then((run) => (withDrivers && !drivers ? withoutDrivers(run) : run));
}

/**
 * Live: the saved reply (`pick(index)` gives its loader, or null when the export does not hold
 * it) when the state's saved runs come from the server's own engine; else `ask(signal)`.
 */
async function savedOr(st, pick, ask) {
  const gate = savedGate(code(st));
  const load = await gate.index.then((idx) => (idx && pick(idx)) || null);
  // A reply the export does not hold goes to the server at once.
  if (!load) return ask();
  const early = await Promise.race([gate.same, new Promise((ok) => setTimeout(() => ok(undefined), SAVED_WAIT_MS))]);
  if (early === false) return ask();
  if (early === true) return load().catch(() => ask());
  // Not known yet: ask the server too, and show whichever answers first.
  const stop = new AbortController();
  const fresh = ask(stop.signal);
  fresh.catch(() => {});
  const saved = gate.same.then((ok) => (ok ? load() : Promise.reject(new Error("not the same engine"))));
  try {
    return await Promise.any([saved.then((v) => (stop.abort(), v)), fresh]);
  } catch {
    return fresh;
  }
}

/**
 * A saved map shown means the server has not run that scenario, and a county opened on it
 * needs the run (the export saves county replies for the package only). So once a saved
 * scenario has stayed on the map for `WARM_AFTER_MS`, the server is asked for its map in the
 * background, which starts that run there; the reply is not used. Only the last such scenario
 * is asked for, once per page.
 */
const WARM_AFTER_MS = 3000;
let warmTimer = null;
const warmed = new Set();
function warmLater(sc) {
  const key = `${code(sc.state)}?${scenarioQuery(sc)}`;
  if (warmed.has(key)) return;
  clearTimeout(warmTimer);
  warmTimer = setTimeout(() => {
    warmed.add(key);
    live.map(sc).catch(() => warmed.delete(key));
  }, WARM_AFTER_MS);
}

/** The live client, reading saved replies first where they are the same (see above). */
const quick = {
  ...live,
  // The summary is the check itself (and the baseline run): one ask per page, shared.
  summary: (st) => liveSummary(st),
  run: (body) => savedOr(body.state, (idx) => savedRun(body, idx), (signal) => live.run(body, signal)),
  map: (sc) =>
    savedOr(
      sc.state,
      (idx) => {
        const key = runKey(sc, idx.package || []);
        if (!key || !(idx.maps || []).includes(key)) return null;
        return () =>
          file(`${code(sc.state)}/maps/${key}.json`).then((reply) => {
            if (key !== "package") warmLater(sc);
            return reply;
          });
      },
      (signal) => live.map(sc, signal),
    ),
  stateTracts: (st, reforms = [], overrides = {}) =>
    savedOr(
      st,
      (idx) => {
        const key = runKey(tractScenario(st, reforms, overrides), idx.package || []);
        return key && (idx.tracts || []).includes(key) ? () => file(`${code(st)}/tracts/${key}.json`) : null;
      },
      (signal) => live.stateTracts(st, reforms, overrides, signal),
    ),
  tractFunnel: (st, reform, overrides = {}) =>
    savedOr(
      st,
      (idx) =>
        !Object.keys(overrides || {}).length && (idx.tract_funnels || []).includes(reform)
          ? () => file(`${code(st)}/tract-funnel/${encodeURIComponent(reform)}.json`)
          : null,
      (signal) => live.tractFunnel(st, reform, overrides, signal),
    ),
  validation: (st = "TL") =>
    savedOr(st, () => () => file(`${code(st)}/validation.json`), (signal) => live.validation(st, signal)),
  /** The export saves each county's reply for the package only (the five reforms together). */
  county: (st, fips, query = "") =>
    savedOr(
      st,
      (idx) => {
        const q = new URLSearchParams(query);
        if ([...q.keys()].some((k) => k !== "s" && k !== "r") || (q.has("s") && code(q.get("s")) !== code(st))) return null;
        const reforms = (q.get("r") || "").split(",").filter(Boolean);
        return runKey({ reforms }, idx.package || []) === "package" && (idx.counties || []).includes(fips)
          ? () => file(`${code(st)}/counties/${fips}.json`)
          : null;
      },
      (signal) => live.county(st, fips, query, signal),
    ),
  permitYears: (st) =>
    savedOr(
      st,
      (idx) => (idx.permit_years ? () => file(`${code(st)}/permit-years.json`) : null),
      (signal) => live.permitYears(st, signal),
    ),
  projection: (st, name) =>
    savedOr(
      st,
      (idx) => (idx.projection ? () => file(`${code(st)}/projection/${encodeURIComponent(name)}`) : null),
      (signal) => live.projection(st, name, signal),
    ),
};

/** The client for this build. Every screen imports this, never `fetch` directly. */
export const api = IS_STATIC ? fixed : quick;

/** Forget cached indexes (tests). */
export function resetApiCache() {
  indexes = {};
}

/**
 * Whether the optional Ask assistant is on (GET /ask/status): `{available, model, reason}`.
 * The static site has no server, so it never asks and the answer is always "off", unless the
 * build has the hosted assistant (ASK_HOSTED): then it asks GET /api/ask. Any failure (an
 * older server, no function, no network) also means "off": the Ask box says the assistant is
 * not available.
 */
export async function askStatus() {
  if (ASSISTANT_OFF) return { available: false, model: "", reason: "off" };
  if (IS_STATIC && !ASK_HOSTED) return { available: false, model: "", reason: "static" };
  try {
    const url = ASK_HOSTED ? HOSTED_ASK_URL : `${API_BASE}/ask/status`;
    const reply = await fetch(url, { headers: { accept: "application/json" } });
    const body = reply.ok ? await reply.json() : null;
    return { available: body?.available === true, model: String(body?.model || ""), reason: body?.reason ?? null };
  } catch {
    return { available: false, model: "", reason: "unreachable" };
  }
}

/**
 * One ask to the assistant (POST /ask, or the hosted POST /api/ask; body `{messages, context}`).
 * Resolves to
 * `{ok: true, reply}` or `{ok: false, status, error, message, retryAfter}`; it throws only when
 * `signal` aborts it. A network failure is `{ok: false, status: 0, error: "network"}`. A build
 * that cannot ask (CAN_ASK false) sends nothing: `{ok: false, error: "ask_unavailable"}`.
 */
export async function askChat(body, signal) {
  if (!CAN_ASK) return { ok: false, status: 0, error: "ask_unavailable", message: "", retryAfter: 0 };
  let reply;
  try {
    reply = await fetch(ASK_HOSTED ? HOSTED_ASK_URL : `${API_BASE}/ask`, {
      method: "POST",
      headers: { accept: "application/json", "content-type": "application/json" },
      body: JSON.stringify(body),
      signal,
    });
  } catch (err) {
    if (signal?.aborted) throw err;
    return { ok: false, status: 0, error: "network", message: "", retryAfter: 0 };
  }
  const json = await reply.json().catch(() => null);
  if (reply.ok && json && typeof json.answer === "string") return { ok: true, reply: json };
  const seconds = Number.parseFloat(reply.headers.get("retry-after") ?? "");
  return {
    ok: false,
    status: reply.status,
    error: String(json?.error || (reply.ok ? "bad_reply" : "failed")),
    message: typeof json?.message === "string" ? json.message : "",
    retryAfter: Number.isFinite(seconds) && seconds > 0 ? seconds : 0,
  };
}

/** The note when this build holds no national county model (not fitted, or not exported). */
export const COUNTY_MODEL_NOT_BUILT = "The county model is not in this build yet.";

/**
 * Whether the static site was built with the national county model's file. Vite lists the
 * file when it builds (nothing is loaded or bundled here), so a site built without it never
 * asks for it and never gets a "not found" answer. Outside a Vite build (this file loaded
 * by Node in the tests) there is no file list, so the answer is "not built".
 */
const COUNTY_MODEL_FILE = (() => {
  try {
    return (
      Object.keys(import.meta.glob("/public/data/US/county_model.json", { query: "?url", import: "default" })).length > 0
    );
  } catch {
    return false;
  }
})();

/**
 * The national county model, a check on the baseline that never feeds an estimate: live
 * GET /context/county-model (`county` adds that county's contributions and past windows,
 * local app only), static US/county_model.json. Either way the reply says `status: "ok"` or
 * `status: "not_built"` with a plain message. The static site holds the file only beside real
 * states: a site with the synthetic test state alone is answered "not built" without asking.
 */
export async function countyModel({ county = "" } = {}) {
  const none = { schema: "county_model.v1", status: "not_built", feeds_model: false, message: COUNTY_MODEL_NOT_BUILT };
  if (!IS_STATIC) {
    return getJson(`${API_BASE}/context/county-model${county ? `?county=${encodeURIComponent(county)}` : ""}`);
  }
  if (!COUNTY_MODEL_FILE) return none;
  const list = await file("states.json").catch(() => null);
  if (!(list?.states || []).some((s) => !s.synthetic)) return none;
  try {
    return await file("US/county_model.json", COUNTY_MODEL_NOT_BUILT);
  } catch (err) {
    if (err instanceof LocalOnlyError) return none;
    throw err;
  }
}

/**
 * The states whose census tract outlines (scripts/gen_tract_outlines.py) were in
 * web/public/data/tract-outlines/ when the site was built (`VITE_TRACT_OUTLINES`, set by vite.config.js), so
 * a state without them is never asked for one and never gets a "not found" answer.
 */
const OUTLINE_STATES = new Set(String(ENV.VITE_TRACT_OUTLINES || "").split(",").filter(Boolean));
const outlineLists = {};
const outlineFiles = {};

/**
 * One county's census tract outline file (format "tract-outlines/1"; lib/tract-outlines.js
 * turns it into GeoJSON), read from the saved files in both builds, once per county; null when
 * the site has none for it.
 */
export async function tractOutlines(st, county) {
  const s = code(st);
  if (!OUTLINE_STATES.has(s) || !/^\d{5}$/.test(county || "")) return null;
  outlineLists[s] ||= file(`tract-outlines/${s}/index.json`).catch((err) => {
    delete outlineLists[s];
    throw err;
  });
  if (!((await outlineLists[s]).counties || []).includes(county)) return null;
  const key = `${s}/${county}`;
  outlineFiles[key] ||= file(`tract-outlines/${s}/${county}.json`).catch((err) => {
    delete outlineFiles[key];
    throw err;
  });
  return outlineFiles[key];
}

/**
 * The facts behind the Methods page's "How sure" card that are not one state's own: the
 * baseline studies, the evidence register's counts and the kinds of range (`how-sure.json`,
 * written by scripts/gen_how_sure.py from the saved public files). The same file in both
 * modes: the live app serves the built site's data folder too.
 */
export const HOW_SURE_MISSING = "The summary of the studies and the evidence register is not in this build.";
export function howSure() {
  return file("how-sure.json", HOW_SURE_MISSING);
}

/**
 * Read the baseline rule contest out of a `/validation` reply (`validation.contest`).
 * Every number in it was computed by the engine (src/visionhousing/baseline/contest.py);
 * these helpers only pick fields, so a screen never sums or divides.
 *
 * Returns null when the reply has no contest (an older export).
 */
export function baselineContest(validation) {
  const c = validation?.contest;
  if (!c) return null;
  return {
    choosingRule: c.choosing_rule,
    coverageBand: c.coverage_band,
    rules: c.rules || [],
    columns: c.columns || {},
    winner: c.winner,
    winnerName: c.winner_name,
    winnerReason: c.winner_reason,
    reference: c.reference,
    placeType: c.place_type,
    findings: c.findings || [],
  };
}

/**
 * The baseline rules on the contest's own measure (the typical miss), with plain names and the
 * server's text (`contest_view` of a validation reply, written in api/views.py). An older
 * reply without it gives the same list from the contest's rules, with no text of its own
 * (the caller rounds the raw share for display, as the contest table does).
 */
export function contestView(validation) {
  const v = validation?.contest_view;
  if (v?.rules?.length) {
    return {
      measure: v.measure,
      measureHelp: v.measure_help,
      used: v.used,
      usedName: v.used_name,
      usedText: v.used_text,
      rules: v.rules,
      note: v.note || "",
    };
  }
  const c = validation?.contest;
  const used = validation?.chosen_rule || c?.winner;
  const rules = (c?.rules || [])
    .filter((r) => Number.isFinite(r.abs_pct))
    .map((r) => ({ rule: r.rule, name: r.name || r.rule, value: r.abs_pct, text: "", used: r.rule === used }));
  if (!rules.length) return null;
  const mine = rules.find((r) => r.used);
  return {
    measure: "Typical miss (either way)",
    measureHelp: c.columns?.median_abs_log_ratio || "",
    used,
    usedName: mine?.name || used,
    usedText: "",
    rules,
    note: "",
  };
}

/**
 * The bias-correction and per-place-type range test (out of time), and the error by group
 * before and after: `methods` names each correction, `overall` scores them on all counties,
 * `byGroup` has one row per group with `reference`, `winner` and each method's scores.
 */
export function baselineCalibration(validation) {
  const c = validation?.contest;
  if (!c) return null;
  return { ...(c.calibration || {}), byGroup: c.by_group || [] };
}

/** Surge years in the baseline window and the named counties' error with and without them. */
export function baselineSurges(validation) {
  return validation?.contest?.surge || null;
}

/**
 * The stress settings: the baseline's state range using only "slump" or only "boom"
 * back-test origins' errors. One entry per kind: `{kind, origins, state, sentence}`, where
 * `state` is the engine's record (p10, p50, p90, formula).
 */
export function baselineStress(validation) {
  return validation?.contest?.stress || [];
}

/*
 * Readouts of a run reply (POST /run, live or saved). Pure lookups: the engine wrote every
 * number with its formula and ids; nothing here sums, divides or rounds.
 */

/** The paired and cost readouts of one reform: record name -> engine record ({} if none). */
export function readouts(run, key) {
  return run?.reform_results?.[key]?.readouts || {};
}

/** One readout by county: county id -> record (for example "share_of_baseline", "revenue_given_up"). */
export function readoutCounties(run, key, name) {
  return run?.reform_results?.[key]?.readout_counties?.[name] || {};
}

/** Plain texts that go with the readouts ("cost" framing, "not defined" cost). */
export function readoutTexts(run, key) {
  return run?.reform_results?.[key]?.readout_texts || {};
}

/**
 * The written readouts of one reform (explanation): frequency wording, the paired sentence,
 * chances of adding at least N homes, share of the baseline and what it costs; null if absent.
 */
export function readoutSentences(run, key) {
  return run?.explanation?.readouts?.[key] || null;
}

/** What would narrow one reform's range: variance shares, leftover and research agenda; null if absent. */
export function narrowing(run, key) {
  return run?.explanation?.narrowing?.[key] || null;
}

/** The headline's frequency sentence ("In eight of ten simulated futures ..."); null if absent. */
export function frequencyText(run) {
  return run?.explanation?.headline?.frequency || null;
}

/** One reform's readouts in a county panel reply (GET /states/ST/counties/FIPS): name -> record. */
export function countyReadouts(county, key) {
  return county?.reforms?.[key]?.readouts || {};
}

/*
 * Outcome contract (engine.outcome): every headline is additional units authorized by building
 * permits, 2027-2031. Pure lookups of engine numbers; nothing here sums or divides.
 */

/** The run's as-of date (ISO text), or null. */
export function asOf(run) {
  return run?.as_of || run?.contract?.as_of || null;
}

/** The outcome contract: {as_of, measure, window, vintages, effective_dates, hold_constant, audit, baseline_correction}. */
export function outcomeContract(run) {
  return run?.contract || null;
}

/**
 * One series split into 2027-2031: "baseline", "package", "total" or a reform key.
 * Returns {key, label, years, state: [record per year], counties: {geoids, years, p10, p50, p90, formula}, timing}.
 */
export function annualSeries(run, key) {
  if (key === "baseline" || key === "package" || key === "total") return run?.annual?.[key] || null;
  return run?.reform_results?.[key]?.annual || null;
}

/** Gross and net of one reform: {authorized, net_stock, removed?, baseline_on_sites?} (engine records). */
export function grossNet(run, key) {
  return run?.reform_results?.[key]?.gross_net || {};
}

/** Net added homes by county for a reform that removes homes: county id -> record ({} otherwise). */
export function netStockCounties(run, key) {
  return run?.reform_results?.[key]?.net_stock_counties || {};
}

/** One county's years (county panel reply): key "baseline" | "package" | a reform key. */
export function countyAnnual(county, key) {
  if (key === "baseline" || key === "package") return county?.annual?.[key] || null;
  return county?.reforms?.[key]?.annual || null;
}

/** A tract-level reform's years for every tract of the county (county panel reply), or null. */
export function countyTractsAnnual(county, key) {
  return county?.reforms?.[key]?.tracts_annual || null;
}

/** The baseline's bias-correction decision ({keep, reason, rule, corrected, uncorrected}) from /validation. */
export function baselineBiasCorrection(validation) {
  return validation?.contest?.bias_correction || null;
}

/** The contest table on all years and on fully reported (observed-only) years. */
export function backtestVariants(validation) {
  return validation?.contest?.variants || null;
}

/** Each contest rule back-tested on the state's own totals. */
export function statewideBacktest(validation) {
  return validation?.contest?.statewide || null;
}

/** Rolling origins and the independent five-year periods they hold ({origins, independent_periods, note}). */
export function originOverlap(validation) {
  return validation?.contest?.origins || null;
}

/* ---------------------------------------------------------------- comparisons (engine E3) */

/** Package vs the reforms alone: {state: {solo_sum, package, net_interaction}, counties, check}. */
export function interactionSummary(cmp) {
  const i = cmp?.interactions;
  return i ? { state: i.state, counties: i.counties, check: i.check } : null;
}

/** Each reform's alone, last-in and interaction-share records, by reform key. */
export function lastInEffects(cmp) {
  return cmp?.interactions?.last_in || null;
}

/** The ordered allocation ([{reform, position, record, counties}]) and its stated order. */
export function orderedAllocation(cmp) {
  const i = cmp?.interactions;
  return i ? { ordering: i.ordering, rows: i.allocation } : null;
}

/** Waterfall steps ({id, kind: start|step|end, label, record}) and the note on medians. */
export function interactionWaterfall(cmp) {
  return cmp?.interactions?.waterfall || null;
}

/** Named mechanisms with their rule-written sentences. */
export function interactionMechanisms(cmp) {
  return cmp?.interactions?.mechanisms || [];
}

/** One policy dial's curve (levels, steps, each_step, diminishing, targets), or every dial. */
export function dialCurve(cmp, key) {
  const d = cmp?.dials?.dials;
  if (!d) return null;
  return key ? d[key] || null : d;
}

/** Target-seeker rows of one dial: [{homes, p50: {status, level, x}, p10: {...}}]. */
export function dialTargets(cmp, key) {
  return cmp?.dials?.dials?.[key]?.targets?.rows || [];
}

/** ADU adoption threshold: rows of {homes, p50, p10} with rate and sentence. */
export function adoptionThreshold(cmp) {
  return cmp?.dials?.adoption || null;
}

/** Take-up x construction-cost matrix: {rows, columns, cells[row][col]: {p10, p50, p90}}. */
export function costMatrix(cmp) {
  return cmp?.matrix || null;
}

/** Data-ablation tiers ("2", "1", "0") with the four measures per reform, and the property check. */
export function ablationTiers(cmp) {
  const a = cmp?.ablation;
  return a ? { tiers: a.tiers, property: a.property, formulas: a.formulas } : null;
}

/** "Which missing dataset hurts most": ranked rows and a sentence. */
export function missingDataRanking(cmp) {
  return cmp?.ablation?.single_input || null;
}

/** Ranking stability: benchmark order, cases at each input's low and high, overlapping pairs. */
export function rankingStability(cmp) {
  return cmp?.ranking || null;
}

/* --------------------------------------------- explanation cards (src/visionhousing/api/cards.py) */

/** The note for a card the static site does not hold. */
export const CARD_LOCAL_ONLY = LOCAL_LINE;

/**
 * The two confidence signals for a state, side by side and never merged
 * (GET /confidence/ST; static: ST/confidence.json): `baseline_performance` (grade, sentence,
 * hold-out coverage and cases) and `reform_evidence.by_reform_type` (grade, records, verified,
 * with observed results, in state), plus `type_labels` and `benchmark_types`.
 */
export async function confidenceSignals(st) {
  if (IS_STATIC) {
    await cardSaved(st, "confidence");
    return file(`${code(st)}/confidence.json`, CARD_LOCAL_ONLY);
  }
  return getJson(`${API_BASE}/confidence/${code(st)}`);
}

/**
 * Static site: a card's file is asked for only when the state's index says it was exported
 * (`confidence`, `plausibility`, `lever`, `implementation` keys), so an older export shows the
 * card's local-app note instead of a failed request.
 */
async function cardSaved(st, key) {
  const idx = await stateIndex(code(st));
  if (!idx[key]) throw new LocalOnlyError(CARD_LOCAL_ONLY);
}

/**
 * The plausibility card of one reform (GET /plausibility/ST?r=KEY; static: ST/plausibility.json,
 * all benchmark reforms): our P10–P90 rate per measure beside the observed rates, each with its
 * caveat, and the rule-written sentence. Returns the whole reply; read `reforms[KEY]`.
 */
export async function plausibilityCard(st, reform) {
  if (IS_STATIC) await cardSaved(st, "plausibility");
  return IS_STATIC
    ? file(`${code(st)}/plausibility.json`, CARD_LOCAL_ONLY)
    : slowGet(`${API_BASE}/plausibility/${code(st)}?r=${encodeURIComponent(reform)}`);
}

/**
 * The counterfactual lever card of one reform, for the state or one county
 * (GET /lever/ST?r=KEY&county=FIPS; static: ST/lever/KEY.json, state only): binding factor,
 * who can act, each named variant's paired effect range, the evidence grade and the next check.
 * It runs the named variants, so it is slow the first time.
 */
export async function leverCard(st, reform, county = "") {
  if (IS_STATIC) {
    if (county) throw new LocalOnlyError(CARD_LOCAL_ONLY);
    await cardSaved(st, "lever");
    return file(`${code(st)}/lever/${encodeURIComponent(reform)}.json`, CARD_LOCAL_ONLY);
  }
  const qs = new URLSearchParams({ r: reform });
  if (county) qs.set("county", county);
  return slowGet(`${API_BASE}/lever/${code(st)}?${qs}`);
}

/** True when an implementation row applies to a place (static mode picks rows; no number). */
function rowCovers(row, geoid) {
  const j = String(row.jurisdiction || "");
  if (!geoid || /^[A-Z]{2}$/.test(j)) return true;
  return geoid.startsWith(j) || j.startsWith(geoid);
}

/**
 * Implementation-status rows for a reform in a place (GET /implementation/ST?r=KEY&geoid=G;
 * static: ST/implementation.json, every reform and place, picked here by reform and place).
 * Each row: legal / local / permits steps with their record (dates, sources), `line`, `pending`.
 */
export async function implementationRows(st, reform, geoid = "") {
  if (IS_STATIC) {
    await cardSaved(st, "implementation");
    const all = await file(`${code(st)}/implementation.json`, CARD_LOCAL_ONLY);
    const rows = (all.rows || []).filter((r) => r.reform === reform && rowCovers(r, geoid));
    return { ...all, geoid: geoid || null, reforms: [reform], rows };
  }
  const qs = new URLSearchParams({ r: reform });
  if (geoid) qs.set("geoid", geoid);
  return getJson(`${API_BASE}/implementation/${code(st)}?${qs}`);
}

/* --------------------------------------------- district view (src/visionhousing/api/districts.py) */

/** The note for the district view on a static site whose export holds no district files. */
export const DISTRICTS_LOCAL_ONLY = LOCAL_LINE;

/**
 * Static site: the district files are there only when the state's index says so
 * (`districts: true`). Layout (written by the exporter): ST/districts/outlines-<chamber>.json
 * and ST/districts/<chamber>/<run key>.json, the back end's own replies.
 */
async function districtsSaved(st) {
  const idx = await stateIndex(code(st));
  if (!idx.districts) throw new LocalOnlyError(DISTRICTS_LOCAL_ONLY);
  return idx;
}

/**
 * One chamber's district outlines (GeoJSON, `level, geoid, name`): GET
 * /states/ST/district-outlines?chamber=; static: ST/districts/outlines-<chamber>.json.
 */
export async function districtShapes(st, chamber = "lower") {
  if (IS_STATIC) {
    await districtsSaved(st);
    return file(`${code(st)}/districts/outlines-${encodeURIComponent(chamber)}.json`, DISTRICTS_LOCAL_ONLY);
  }
  return getJson(`${API_BASE}/states/${code(st)}/district-outlines?chamber=${encodeURIComponent(chamber)}`);
}

/**
 * Every district of one chamber under a scenario (GET /states/ST/districts?chamber=&r=):
 * baseline, each reform and the package as P10 / P50 / P90 with the engine's text (`shown`),
 * the headline, the map class, the split caveat, the counties touched, the limits and the
 * brief pointers. Static: ST/districts/<chamber>/<run key>.json (default assumptions only).
 */
export async function districtsReply(sc, chamber = "lower") {
  if (IS_STATIC) {
    const idx = await districtsSaved(sc.state);
    if (Object.keys(sc.overrides || {}).length) throw new LocalOnlyError();
    const key = runKey(sc, idx.package || []);
    if (!key) throw new LocalOnlyError(COMBO_ONLY);
    return file(`${code(sc.state)}/districts/${encodeURIComponent(chamber)}/${key}.json`, COMBO_ONLY);
  }
  const qs = scenarioQuery(sc);
  // The local app reads a saved reply first when it is the server's own ("Saved results in the
  // local app"): the export saves both chambers for every saved run.
  return savedOr(
    sc.state,
    (idx) => {
      const key = runKey(sc, idx.package || []);
      return key && idx.districts && (idx.district_chambers || []).includes(chamber) && savedRuns(idx).includes(key)
        ? () => file(`${code(sc.state)}/districts/${encodeURIComponent(chamber)}/${key}.json`)
        : null;
    },
    (signal) =>
      slowGet(`${API_BASE}/states/${code(sc.state)}/districts?chamber=${encodeURIComponent(chamber)}${qs ? `&${qs}` : ""}`, signal),
  );
}

/** The note when the static site holds no ADU budget-and-target grid for a state. */
export const BUDGET_LOCAL_ONLY = LOCAL_LINE;

/**
 * The ADU budget-and-target grid of a state with its text: `{grid, view}`
 * (GET /states/ST/adu-budget-grid, src/visionhousing/api/budget_grid.py and budget_view.py;
 * static: ST/adu-budget-grid.json when the index says `adu_budget_grid: true`, else the
 * local-app note). The first ask after a restart can take a minute (the grid is worked out
 * once on the same draws and kept on disk). Which options meet a target is picked by
 * `gridLookup` in lib/budget.js; every number shown is the view's text.
 */
export async function budgetGrid(st) {
  if (IS_STATIC) {
    const idx = await stateIndex(code(st));
    if (!idx.adu_budget_grid) throw new LocalOnlyError(BUDGET_LOCAL_ONLY);
    return file(`${code(st)}/adu-budget-grid.json`, BUDGET_LOCAL_ONLY);
  }
  const body = await slowGet(`${API_BASE}/states/${code(st)}/adu-budget-grid`);
  return { grid: body.grid, view: body.view };
}
