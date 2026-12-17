/**
 * Scenario codec: the full scenario lives in the address, after the route.
 *
 *   #/reform/adu?v=1&s=PA&r=adu,fees&a=adu.takeup~h,fees.cut~0.5
 *
 *   v  codec version (always written; links from a newer version fall back to defaults)
 *   s  state, a two-letter postal code from the known list
 *   r  reforms switched on, comma-separated known ids, written in a fixed order. Old ids
 *      listed in `known.aliases` (for example `middle` for `missing_middle`) are read as
 *      their new id, so earlier share links keep working
 *   a  assumption overrides, `ledger.id~choice`, where choice is l / c / h (low, central,
 *      high) or a plain decimal number (a custom value)
 *   preset  the baseline housing cycle preset: `low` (weak cycle) or `high` (strong cycle);
 *      `central` (typical) is the default and is not written. The back end reads the same
 *      `preset` field (src/visionhousing/api/models.py, PRESET_CYCLE)
 *   c  the county open on the Answer (#/state only): a 5-digit county code. It is not part of
 *      the scenario (nothing is run for it): `parseRoute` reads it as the route's `county`,
 *      and a reload or a shared link reopens that county. An older link's 11-digit tract
 *      code opens that tract's county (its first five digits): tracts have no page
 *
 * Older links may also carry `p`, a "view preset" that no screen ever read. It is no longer
 * written; a link that has it opens the same view without it, and `dropped` says so.
 *
 * Every field is checked against a pattern and a length limit. Anything unknown or out of
 * bounds is dropped and reported in `dropped`, never guessed (the shell shows that list, see
 * js/ui/static-note.js). The module is pure: no browser globals, so it is easy to test.
 */

export const CODEC_VERSION = 1;

export const LIMITS = Object.freeze({
  queryChars: 2000,
  reforms: 8,
  overrides: 40,
  keyChars: 64,
  valueChars: 16,
});

export const DEFAULT_STATE = "PA";

const KEY = /^[a-z][a-z0-9_]*(?:\.[a-z0-9_]+){0,3}$/;
const CHOICE = /^[lch]$/;
const NUMBER = /^-?\d{1,9}(?:\.\d{1,6})?$/;
const STATE = /^[A-Z]{2}$/;

/** The housing-cycle presets a link may carry; `central` is the default. */
export const PRESETS = ["low", "central", "high"];

/** A fresh default scenario. */
export function defaultScenario() {
  return { state: DEFAULT_STATE, reforms: [], overrides: {}, preset: "central" };
}

/** Split `a=1&b=2` into a Map, keeping the first value of each key. */
function parsePairs(query) {
  const out = new Map();
  for (const part of query.split("&")) {
    if (!part) continue;
    const eq = part.indexOf("=");
    const key = eq < 0 ? part : part.slice(0, eq);
    let value = eq < 0 ? "" : part.slice(eq + 1);
    try {
      value = decodeURIComponent(value.replace(/\+/g, " "));
    } catch {
      value = "";
    }
    if (!out.has(key)) out.set(key, value);
  }
  return out;
}

/**
 * Read a scenario from the query part of the address.
 * @param {string} query text after "?" (without it)
 * @param {{states: string[], reforms: string[], aliases?: Object<string, string>}} known
 *   allowed state codes and reform ids, and old reform ids mapped to their new id
 * @returns {{scenario: object, dropped: string[]}}
 */
export function decodeScenario(query, known) {
  const scenario = defaultScenario();
  const dropped = [];
  if (!query) return { scenario, dropped };
  if (query.length > LIMITS.queryChars) {
    return { scenario, dropped: ["the link is too long"] };
  }
  const pairs = parsePairs(query);
  const version = pairs.get("v");
  if (version !== undefined && version !== String(CODEC_VERSION)) {
    return { scenario, dropped: [`unknown link version ${version.slice(0, 8)}`] };
  }

  const state = pairs.get("s");
  if (state !== undefined) {
    if (STATE.test(state) && known.states.includes(state)) scenario.state = state;
    else dropped.push("state");
  }

  const reforms = pairs.get("r");
  if (reforms) {
    const wanted = new Set();
    const aliases = known.aliases || {};
    for (const raw of reforms.split(",").slice(0, LIMITS.reforms * 2)) {
      const id = Object.hasOwn(aliases, raw) ? aliases[raw] : raw;
      if (known.reforms.includes(id)) wanted.add(id);
      else if (id) dropped.push(`reform ${id.slice(0, 16)}`);
    }
    scenario.reforms = known.reforms.filter((id) => wanted.has(id)).slice(0, LIMITS.reforms);
  }

  const overrides = pairs.get("a");
  if (overrides) {
    for (const item of overrides.split(",").slice(0, LIMITS.overrides * 2)) {
      const [key, value, extra] = item.split("~");
      const ok =
        extra === undefined &&
        key &&
        key.length <= LIMITS.keyChars &&
        KEY.test(key) &&
        value &&
        value.length <= LIMITS.valueChars &&
        (CHOICE.test(value) || (NUMBER.test(value) && Number.isFinite(Number(value))));
      if (ok && Object.keys(scenario.overrides).length < LIMITS.overrides) {
        scenario.overrides[key] = CHOICE.test(value) ? value : String(Number(value));
      } else if (item) {
        dropped.push(`assumption ${item.slice(0, 24)}`);
      }
    }
  }

  const preset = pairs.get("preset");
  if (preset !== undefined) {
    if (PRESETS.includes(preset)) scenario.preset = preset;
    else dropped.push(`housing cycle ${preset.slice(0, 12)}`);
  }

  // The retired view preset: never read by any screen, so it is left out and said so.
  if (pairs.has("p")) dropped.push("view preset (no longer used; the view is the same without it)");

  // The county open on the Answer is the route's (`parseRoute`); a code that is not one is dropped.
  const county = pairs.get("c");
  if (county !== undefined && !PLACE.test(county)) dropped.push(`county ${county.slice(0, 12)}`);

  for (const key of pairs.keys()) {
    if (!["v", "s", "r", "a", "p", "preset", "c"].includes(key)) dropped.push(`field ${key.slice(0, 8)}`);
  }
  return { scenario, dropped };
}

/**
 * Write a scenario as a query string (without "?"). Only fields that differ from the
 * defaults are written, except the version and the state, which are always written so a
 * shared link says plainly which state it is about.
 */
export function encodeScenario(scenario, known) {
  const parts = [`v=${CODEC_VERSION}`, `s=${scenario.state || DEFAULT_STATE}`];
  const reforms = known.reforms.filter((id) => (scenario.reforms || []).includes(id));
  if (reforms.length) parts.push(`r=${reforms.join(",")}`);
  const keys = Object.keys(scenario.overrides || {}).sort();
  if (keys.length) parts.push(`a=${keys.map((k) => `${k}~${scenario.overrides[k]}`).join(",")}`);
  if (scenario.preset && scenario.preset !== "central" && PRESETS.includes(scenario.preset)) parts.push(`preset=${scenario.preset}`);
  return parts.join("&");
}

/**
 * The screens plus the slides view. Anything else falls back to the State screen. `place` is
 * the old Place screen's address (`#/place/42003`): it is still read, so old links work, and
 * the router sends it on to the Answer with that county open (`#/state?…&c=42003`).
 */
export const ROUTES = ["state", "reform", "compare", "place", "method", "slides"];

/**
 * A place in the address: a 5-digit county code, e.g. `c=42003`, or an older link's 11-digit
 * tract code, which `parseRoute` reads as its county.
 */
export const PLACE = /^(?:\d{5}|\d{11})$/;

/** The reforms a comparison names in the address: ids joined by commas (`adu,parking`). */
export const COMPARE_IDS = /^[a-z0-9_]{1,48}(?:,[a-z0-9_]{1,48}){0,15}$/;

/**
 * Split an address hash such as `#/reform/adu?v=1&s=PA` into a route. `county` is the county
 * open on the Answer (`c=` on #/state; a tract code gives its county), else "". The old Place
 * address keeps its county the same way (`#/place/42003020100` gives `param` "42003").
 * @returns {{name: string, param: string, county: string, query: string, known: boolean}}
 */
export function parseRoute(hash) {
  const raw = (hash || "").replace(/^#/, "");
  const q = raw.indexOf("?");
  const path = q < 0 ? raw : raw.slice(0, q);
  const query = q < 0 ? "" : raw.slice(q + 1);
  const [name = "", param = ""] = path.replace(/^\/+/, "").split("/");
  const known = ROUTES.includes(name);
  let kept = "";
  if (known && name === "reform") kept = param.slice(0, 32);
  if (known && name === "place" && PLACE.test(param)) kept = param.slice(0, 5);
  // Compare: the reforms compared, by id (`#/compare/adu,parking`); none = every reform offered.
  if (known && name === "compare" && COMPARE_IDS.test(param)) kept = param;
  const c = /(?:^|&)c=([^&]*)/.exec(query)?.[1] || "";
  return {
    name: known ? name : "state",
    param: kept,
    county: (!known || name === "state") && PLACE.test(c) ? c.slice(0, 5) : "",
    query,
    known,
  };
}
