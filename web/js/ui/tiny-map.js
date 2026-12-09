/**
 * A tiny map: a state's counties as a small plain SVG (no map library), drawn from the county
 * outlines the shell already loads (`api.outlines`, the same request and cache) with the
 * projection of the county panel's tract map (ui/county-panel.js `project`). Each county is
 * filled with a class colour of the main map's palette (`MAP_COLOURS`, so the colours mean what
 * they mean on the map) or left light; `marked` counties are filled with the accent and drawn
 * on top. It is a picture with one label (`label`, read by screen readers) and a short caption;
 * the values it shows are always in text next to it. Nothing is computed here.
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
 * `state` the state; `classes` {fips: class id} (the main map's class ids); `marked` the fips
 * to draw in the accent; `label` what the picture shows, in words; `caption` a few words under
 * it; `w` its width in px.
 */
export function TinyMap({ state, classes = null, marked = [], label = "", caption = "", w = 120, testid = "tiny-map" }) {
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
  return html`<figure class="tiny-map" data-testid=${testid} style=${`--tw: ${w}px; --th: ${box}px`}>
    ${shapes?.paths?.length > 0
      ? html`<svg viewBox=${`-2 -2 ${w + 4} ${h + 4}`} width=${w} height=${box} preserveAspectRatio="xMidYMid meet" role="img" aria-label=${label}>
          ${shapes.paths.filter((p) => !on.has(p.geoid)).map((p) => html`<path key=${p.geoid} d=${p.d} fill=${fill(p.geoid)} />`)}
          ${shapes.paths.filter((p) => on.has(p.geoid)).map((p) => html`<path key=${p.geoid} class="is-marked" d=${p.d} fill=${fill(p.geoid)} />`)}
        </svg>`
      : html`<span class="tiny-map-wait" aria-hidden="true"></span>`}
    ${caption && html`<figcaption>${caption}</figcaption>`}
  </figure>`;
}
