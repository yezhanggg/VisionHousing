/**
 * A tiny map: a state's counties as a small plain SVG (no map library), drawn from the county
 * outlines the shell already loads (`api.outlines`, the same request and cache) with the
 * projection of the county panel's tract map (ui/county-panel.js `project`). Each county is
 * filled with a class colour of the main map's palette (`MAP_COLOURS`, so the colours mean what
 * they mean on the map) or left light; `marked` counties are filled with the accent and drawn
 * on top. It is a picture (role "img") named in words: what it shows (`label`) and then, counted
 * from the very classes it is drawn with, how many counties are in each colour ("12 counties
 * newly allowed, 40 already allowed") or how many are marked ("5 of 67 counties marked"), so
 * the words always match the picture. The values it shows are always in text next to it too.
 * Nothing is computed here but those counts.
 */
import { api } from "../lib/api.js";
import { useJson } from "../lib/data.js";
import { html } from "../lib/html.js";
import { useMemo } from "preact/hooks";
import { project } from "./county-panel.js";
import { MAP_COLOURS } from "./map.js";

/** A plain four-step ramp (lighter is less) for a share of the largest value: drawing only. */
const RAMP = { r1: "--seq-2", r2: "--seq-3", r3: "--seq-5", r4: "--seq-6" };

/** A county's step on the ramp: its value as a share of the largest, in quarters ("" for none). */
export function rampClass(v, top) {
  if (!(Number.isFinite(v) && v > 0 && top > 0)) return "";
  const f = v / top;
  return f >= 0.75 ? "r4" : f >= 0.5 ? "r3" : f >= 0.25 ? "r2" : "r1";
}

/**
 * Words for the class ids a tiny map is drawn with (no numbers: a caller with the reply's own
 * words for its classes passes them as `names`). Ramp steps say where they sit on the ramp.
 */
const CLASS_WORDS = {
  r1: "under a quarter of the largest",
  r2: "a quarter to half of the largest",
  r3: "half to three quarters of the largest",
  r4: "three quarters of the largest or more",
  little: "with little effect",
  some: "adding some",
  a_lot: "adding a lot",
  no_base: "with no baseline to compare",
  none: "with no added homes",
  nodata: "with no data",
  not_measured: "not measured",
  law_already_allowed: "already allowed",
  law_changed_condition: "allowed with a changed condition",
  law_newly_allowed: "newly allowed",
  law_unresolved: "unknown",
  law_outside: "outside the bill",
};

const counties = (n) => `${n} ${n === 1 ? "county" : "counties"}`;

/**
 * The picture in words: `label` (what it shows), then the counties counted by the class they
 * are drawn in (most first; words from `names`, else `CLASS_WORDS`), or the marked counties
 * out of all `total`. `classes` null with nothing marked: the figures are still on their way.
 */
export function tinyMapWords({ label = "", classes = null, names = null, marked = [], total = 0 }) {
  const parts = [];
  if (marked.length) {
    parts.push(`${marked.length} of ${counties(total || marked.length)} marked`);
  } else if (classes) {
    const tally = new Map();
    for (const cls of Object.values(classes)) {
      const word = (cls && (names?.[cls] || CLASS_WORDS[cls])) || "with no value";
      tally.set(word, (tally.get(word) || 0) + 1);
    }
    const shown = Object.keys(classes).length;
    if (total > shown) tally.set("with no value", (tally.get("with no value") || 0) + total - shown);
    const rows = [...tally].sort((a, b) => b[1] - a[1]);
    if (rows.length) parts.push(rows.map(([w, n]) => `${counties(n)} ${w}`).join(", "));
  } else {
    parts.push("the county figures are still loading");
  }
  const head = String(label || "Map of the state's counties").replace(/[.\s]+$/, "");
  return `${head}. ${parts.join("; ")}.`;
}

/** Projected outlines, kept per outlines reply and width (a state is projected once). */
const drawn = new WeakMap();
function shapesOf(outlines, w) {
  if (!outlines?.features) return null;
  let byW = drawn.get(outlines);
  if (!byW) drawn.set(outlines, (byW = {}));
  if (!byW[w]) byW[w] = project(outlines.features.filter((f) => f.properties?.level !== "state"), w);
  return byW[w];
}

/**
 * `state` the state; `classes` {fips: class id} (the main map's class ids); `names` optional
 * {class id: words} (the reply's own words for its classes); `marked` the fips to draw in the
 * accent; `label` what the picture shows, in words (the counts are added to it); `caption` a
 * few words under it; `w` its width in px.
 */
export function TinyMap({ state, classes = null, names = null, marked = [], label = "", caption = "", w = 120, testid = "tiny-map" }) {
  const outlines = useJson(`outlines:${state}`, () => api.outlines(state));
  const shapes = useMemo(() => shapesOf(outlines.data, w), [outlines.data, w]);
  const on = new Set(marked);
  const fill = (fips) => {
    if (on.has(fips)) return "var(--accent)";
    const cls = classes?.[fips];
    const token = cls ? MAP_COLOURS[cls] || RAMP[cls] : "";
    return token ? `var(${token})` : "var(--surface-3)";
  };
  // One fixed box (a little under two thirds of the width), whatever the state's shape: the
  // picture is fitted inside it, so nothing moves when the outlines land.
  const box = Math.round(w * 0.62);
  const h = shapes?.h || box;
  const words = tinyMapWords({ label, classes, names, marked, total: shapes?.paths?.length || 0 });
  return html`<figure class="tiny-map" data-testid=${testid} style=${`--tw: ${w}px; --th: ${box}px`}>
    ${shapes?.paths?.length > 0
      ? html`<svg viewBox=${`-2 -2 ${w + 4} ${h + 4}`} width=${w} height=${box} preserveAspectRatio="xMidYMid meet" role="img"
          aria-label=${words} focusable="false">
          ${shapes.paths.filter((p) => !on.has(p.geoid)).map((p) => html`<path key=${p.geoid} d=${p.d} fill=${fill(p.geoid)} />`)}
          ${shapes.paths.filter((p) => on.has(p.geoid)).map((p) => html`<path key=${p.geoid} class="is-marked" d=${p.d} fill=${fill(p.geoid)} />`)}
        </svg>`
      : html`<span class="tiny-map-wait" role="img" aria-label=${`${label || "Map of the state's counties"}: loading.`}></span>`}
    ${caption && html`<figcaption aria-hidden="true">${caption}</figcaption>`}
  </figure>`;
}
