/**
 * "Map shows": the one control that picks what the map shades, and the camera stack.
 *
 * Before, the layers were switched from five places (the measure buttons in the map key,
 * "What this law changes" in the Reform panel, "Permits by year" in the key, "Districts" and
 * "Basemap" by the search box). They are now one slim bar at the top centre of the map (the
 * screen tabs sit in the left column), its label inline:
 *
 *   Homes added · What the law changes · Evidence coverage · More ▾
 *     More: Permits by year · Funnel stage · Districts · Sunny yard, and the basemap (a
 *     background, so it is a check box, not a layer)
 *
 * The layers are exclusive: picking one switches the others off, and pressing the one that is
 * on goes back to "Homes added" (the default). "Homes added" has a second
 * row for its unit (% of baseline, per 1,000 homes, number of homes) when the reply has more
 * than one. A layer that does not apply here stays in place, greyed, with its reason
 * (`aria-disabled`; still focusable so the reason is read out). Layers not drawn by this build
 * are listed in `MORE_LATER` only as a note for the next build; none is offered.
 *
 * "Sunny yard" (ui/context-layer.js) is a context layer: background facts, never read by the
 * estimate. It is offered on the Place screen only, and greyed with its reason elsewhere and
 * in a state whose context reply has no sunny-yard records. While it is on, a second row picks
 * one of its four days (the reply's own day words), as "Homes added" has its unit row.
 *
 * The state lives where it always did (no new state): `lawView` (ui/law-changes.js),
 * `yearView`, `districtView`, `mapFunnel`, `contextLayer` (ui/map-state.js), `mapMeasure` (ui/panel.js) and
 * the basemap preference (ui/map.js). `layerOf()` reads them in the same order the shell
 * gives them priority, so the control always shows what the map draws.
 *
 * `CameraStack` is the camera, alone on the map's right edge: zoom in, zoom out, fit, 2D / 3D
 * (and "Show range" in 3D), and "North up" when the 3D map is turned.
 *
 * No number is made here: these are switches.
 */
import "../../css/map-shows.css";
import { reformById } from "../content/reforms.js";
import { html, useLayoutEffect, useRef, useState } from "../lib/html.js";
import { Icon } from "./icons.js";
import { basemapState, basemapWanted, camera, setBasemap } from "./map.js";
import { bearing, contextLayer, contextView, dialView, districtView, mapFunnel, showRange, view3d, yearView } from "./map-state.js";
import { mapMeasure, measurePicked } from "./panel.js";
import { LAW_REFORMS, lawView } from "./law-changes.js";
import { setDistricts, useDistrictsAvailable } from "./districts-layer.js";
import { stagesOf, useTractFunnel } from "./map-funnel.js";
import { useContextLayer } from "./context-layer.js";

/** The units of "Homes added" (ids of the map reply's measures) and their words. */
export const UNITS = [
  ["change", "% of baseline"],
  ["per_1000", "Per 1,000 homes"],
  ["added", "Number of homes"],
];

/** Layers a later build may add to More (a general context indicator); none is offered now. */
export const MORE_LATER = ["context indicator"];

/** The layer the map shows now, in the shell's order of priority. */
export function layerOf({ name, measure }) {
  if (name === "place" && contextLayer.value.on) return "sun";
  if (name === "reform" && lawView.value.on) return "law";
  if (districtView.value.on) return "districts";
  if (yearView.value.on) return "years";
  if (name === "reform" && mapFunnel.value.reform && mapFunnel.value.step >= 0) return "funnel";
  if (measure === "coverage") return "coverage";
  return "homes";
}

export const LAYER_WORDS = {
  homes: "Homes added",
  law: "What the law changes",
  coverage: "Evidence coverage",
  years: "Permits by year",
  funnel: "Funnel stage",
  districts: "Districts",
  sun: "Sunny yard",
};

/** Switch every layer off but `keep`; "homes" and "coverage" go back through the measure. */
function switchTo(layer, { measure, opening }) {
  if (layer !== "sun" && contextLayer.peek().on) contextLayer.value = { ...contextLayer.peek(), on: false };
  if (layer !== "law" && lawView.peek().on) lawView.value = { ...lawView.peek(), on: false };
  if (layer !== "years" && yearView.peek().on) yearView.value = { ...yearView.peek(), on: false };
  if (layer !== "districts" && districtView.peek().on) setDistricts({ on: false, picked: "" });
  if (layer !== "funnel" && mapFunnel.peek().reform && mapFunnel.peek().step >= 0) {
    mapFunnel.value = { ...mapFunnel.peek(), step: -1, preview: -1 };
  }
  if (dialView.peek()) dialView.value = null;
  // Leaving evidence coverage: back to the reader's last unit, else the map's opening one.
  if (layer !== "coverage" && measure === "coverage") {
    if (lastUnit.picked) mapMeasure.value = lastUnit.id;
    else {
      mapMeasure.value = opening;
      measurePicked.value = false;
    }
  }
  if (layer === "law") lawView.value = { ...lawView.peek(), on: true };
  if (layer === "years") {
    yearView.value = { on: true, year: yearView.peek().year };
    view3d.value = false;
  }
  if (layer === "districts") setDistricts({ on: true, picked: "" });
  if (layer === "funnel") mapFunnel.value = { ...mapFunnel.peek(), step: 0, preview: -1 };
  if (layer === "sun") {
    // A flat map: the 3D columns show homes, not the context.
    contextLayer.value = { ...contextLayer.peek(), on: true };
    view3d.value = false;
  }
  if (layer === "coverage") {
    mapMeasure.value = "coverage";
    measurePicked.value = true;
  }
}

/** County names by geoid from the map reply (for the context layer's hover card), kept per reply. */
const namesOf = new WeakMap();
function countyNames(map) {
  if (!map?.counties) return {};
  if (!namesOf.has(map)) namesOf.set(map, Object.fromEntries(map.counties.map((c) => [c.fips, c.name])));
  return namesOf.get(map);
}

/** The reader's last unit of "Homes added" (kept while evidence coverage is shown). */
const lastUnit = { id: "change", picked: false };

function pickUnit(id) {
  lastUnit.id = id;
  lastUnit.picked = true;
  mapMeasure.value = id;
  measurePicked.value = true;
}

/**
 * The "Map shows" group. `name`/`param` the route; `map` the map reply; `measure` the measure
 * the map shades now; `opening` the measure it opens on; `state`, `overrides` the scenario;
 * `pending` true while a reform is on and its map reply is still on its way: the unit row is
 * then held, hidden, at its size, so the notes and the map under the bar do not move when the
 * reply lands (no layout shift on load).
 */
export function MapShows({ name, param, map, measure, opening, state, overrides = {}, pending = false }) {
  const layer = layerOf({ name, measure });
  const any = (map?.reforms?.length || 0) > 0;
  const have = new Set((map?.measures || []).map((m) => m.id));
  const held = pending && !any;
  const units = any ? UNITS.filter(([id]) => id === "change" || have.has(id)) : held ? UNITS : [];
  const lawHere = name === "reform" && LAW_REFORMS.includes(param);
  const lawWhy = lawHere ? "" : name === "reform" ? "This reform has no law map" : "Open one reform (Reform screen) to see what its law changes";
  const covWhy = have.has("coverage") ? "" : "This map reply has no evidence coverage";
  const stages = stagesOf(useTractFunnel(state, name === "reform" ? param : "", overrides).data, param).length;
  const funnelWhy = name !== "reform" ? "Open one reform (Reform screen) to step through its funnel" : stages ? "" : `${reformById(param)?.short || "This reform"} works by county: no tract funnel`;
  const districts = useDistrictsAvailable(state);
  useContextLayer(name === "place" ? state : "", countyNames(map));
  const ctx = contextView.value;
  const sunWhy = name !== "place"
    ? "Open Place to see sunny yards by county"
    : !ctx || ctx.state !== state || ctx.status === "loading"
      ? "Loading the state context…"
      : ctx.status !== "ok" ? ctx.why : "";
  const how = { measure, opening };
  const top = [
    ["homes", "Homes added", "Homes", ""],
    ["law", "What the law changes", "Law", lawWhy],
    ["coverage", "Evidence coverage", "Coverage", covWhy],
  ];
  const more = [
    ["years", "Permits by year", ""],
    ["funnel", "Funnel stage", funnelWhy],
    ["districts", "Districts", districts ? "" : "No district outlines for this state"],
    ["sun", "Sunny yard", sunWhy],
  ];
  const inMore = more.some(([id]) => id === layer);
  return html`<div class="map-shows" role="group" aria-labelledby="map-shows-title" data-zone="layers" data-layer=${layer}>
    <div class="map-shows-row">
      <span class="map-shows-title" id="map-shows-title">Map shows</span>
      ${top.map(([id, long, short, why]) => html`<button type="button" class="seg ms-btn" data-layer=${id}
          aria-pressed=${layer === id ? "true" : "false"} aria-disabled=${why ? "true" : undefined}
          aria-label=${long} title=${why || long} data-testid=${id === "law" ? "law-mode" : `layer-${id}`}
          onClick=${why ? undefined : () => switchTo(layer === id ? "homes" : id, how)}>
        <span class="ms-long">${long}</span><span class="ms-short" aria-hidden="true">${short}</span>
      </button>`)}
      <${MoreMenu} layer=${layer} inMore=${inMore} items=${more} onPick=${(id) => switchTo(id, how)} />
    </div>
    ${layer === "homes" && units.length > 1 && (held
      ? html`<div class="map-shows-units is-held" aria-hidden="true" data-testid="units-held">
        ${units.map(([id, label]) => html`<button type="button" class="seg seg-xs ms-unit" key=${id} tabindex="-1" disabled>${label}</button>`)}
      </div>`
      : html`<div class="map-shows-units" role="group" aria-label="Unit of homes added">
        ${units.map(([id, label]) => html`<button type="button" class="seg seg-xs ms-unit" aria-pressed=${measure === id ? "true" : "false"}
            onClick=${() => pickUnit(id)}>${label}</button>`)}
      </div>`)}
    ${layer === "sun" && ctx?.status === "ok" && html`<div class="map-shows-units ms-days" role="group" aria-label="Day of the sunny yard" data-testid="sun-days">
      ${ctx.days.map((d) => {
        const on = (contextLayer.value.day || ctx.days[0].id) === d.id;
        return html`<button type="button" class="seg seg-xs ms-unit" data-day=${d.id} aria-pressed=${on ? "true" : "false"}
            onClick=${() => (contextLayer.value = { ...contextLayer.peek(), day: d.id })}>${d.label}</button>`;
      })}
    </div>`}
  </div>`;
}

/** "More ▾": the other layers (radio items) and the basemap (a check item). */
function MoreMenu({ layer, inMore, items, onPick }) {
  const [open, setOpen] = useState(false);
  const root = useRef(null);
  const button = useRef(null);
  const refs = useRef([]);
  const base = basemapWanted.value && basemapState.value !== "failed";
  const failed = basemapState.value === "failed";
  useLayoutEffect(() => {
    if (!open) return undefined;
    refs.current.filter(Boolean)[0]?.focus();
    const onDown = (e) => {
      if (root.current && !root.current.contains(e.target)) setOpen(false);
    };
    document.addEventListener("pointerdown", onDown);
    return () => document.removeEventListener("pointerdown", onDown);
  }, [open]);
  const close = (refocus) => {
    setOpen(false);
    if (refocus) button.current?.focus();
  };
  const onKey = (e) => {
    const list = refs.current.filter(Boolean);
    const at = list.indexOf(document.activeElement);
    const go = (i) => list[(i + list.length) % list.length]?.focus();
    if (e.key === "ArrowDown") go(at + 1);
    else if (e.key === "ArrowUp") go(at - 1);
    else if (e.key === "Home") go(0);
    else if (e.key === "End") go(list.length - 1);
    else if (e.key === "Escape") close(true);
    else if (e.key === "Tab") close(false);
    else return;
    if (e.key !== "Tab") e.preventDefault();
    e.stopPropagation();
  };
  const word = inMore ? LAYER_WORDS[layer] : "More";
  refs.current = [];
  return html`<div class="menu ms-more" ref=${root}>
    <button type="button" class="seg ms-btn" ref=${button} aria-haspopup="menu" aria-expanded=${open ? "true" : "false"}
        aria-controls="map-shows-more" aria-pressed=${inMore ? "true" : "false"} data-testid="layer-more"
        onClick=${() => setOpen(!open)} onKeyDown=${(e) => {
          if (e.key === "ArrowDown" && !open) {
            e.preventDefault();
            setOpen(true);
          }
        }}>
      <span>${word}</span><${Icon} name="chevronDown" size=${13} />
    </button>
    ${open && html`<div class="menu-panel ms-menu" id="map-shows-more" role="menu" aria-label="More map layers" onKeyDown=${onKey}>
      ${items.map(([id, label, why], i) => html`<button type="button" role="menuitemradio" class="menu-item" tabindex="-1"
          aria-checked=${layer === id ? "true" : "false"} aria-disabled=${why ? "true" : undefined} data-layer=${id}
          ref=${(el) => (refs.current[i] = el)}
          onClick=${why ? undefined : () => {
            close(true);
            onPick(layer === id ? "homes" : id);
          }}>
        <span class="menu-label">${layer === id ? "✓ " : ""}${label}</span>
        ${why && html`<span class="menu-hint">${why}</span>`}
      </button>`)}
      <p class="menu-hint ms-menu-sep" aria-hidden="true">Background</p>
      <button type="button" role="menuitemcheckbox" class="menu-item basemap-btn" tabindex="-1" aria-checked=${base ? "true" : "false"}
          ref=${(el) => (refs.current[items.length] = el)}
          onClick=${() => {
            close(true);
            // Unavailable: the press switches it off (the plain map); a second press tries again.
            if (failed) {
              basemapState.value = "off";
              setBasemap(false);
            } else setBasemap(!basemapWanted.peek());
          }}>
        <span class="menu-label">${failed ? "Basemap unavailable" : base ? "Basemap on" : "Basemap off"}</span>
        <span class="menu-hint">${failed ? "The basemap did not load; the map shows the plain look." : "Streets and place names under the counties"}</span>
      </button>
    </div>`}
  </div>`;
}

/** The camera, alone on the map's right edge. `years` disables 3D while the year slider is on. */
export function CameraStack({ years = false }) {
  const three = view3d.value;
  const sun = contextLayer.value.on;
  const tilted = three && Math.abs(bearing.value) > 3;
  return html`<div class="camera-stack" role="group" aria-label="Map camera" data-zone="camera">
    <button type="button" class="btn btn-quiet btn-icon cam-btn" onClick=${() => camera.zoomIn()} title="Zoom in">
      <${Icon} name="plus" size=${15} /><span class="visually-hidden">Zoom in</span></button>
    <button type="button" class="btn btn-quiet btn-icon cam-btn" onClick=${() => camera.zoomOut()} title="Zoom out">
      <${Icon} name="minimise" size=${15} /><span class="visually-hidden">Zoom out</span></button>
    <button type="button" class="btn btn-quiet btn-icon cam-btn" onClick=${() => camera.home()} title="Fit the view to the open county or the whole state">
      <${Icon} name="target" size=${15} /><span class="visually-hidden">Fit view</span></button>
    <div class="cam-view" role="group" aria-label="2D or 3D">
      <button type="button" class="seg cam-btn" aria-pressed=${three ? "false" : "true"} onClick=${() => (view3d.value = false)}>2D</button>
      <button type="button" class="seg cam-btn" aria-pressed=${three ? "true" : "false"} disabled=${years || sun}
        title=${years ? "The 3D view shows the scenario; switch Permits by year off first" : sun ? "The 3D view shows the scenario; switch Sunny yard off first" : "Columns: homes added per county and tract"}
        onClick=${() => {
          yearView.value = { ...yearView.peek(), on: false };
          view3d.value = true;
        }}>3D</button>
    </div>
    ${three && html`<button type="button" class="btn btn-quiet cam-btn cam-wide" aria-pressed=${showRange.value ? "true" : "false"}
        onClick=${() => (showRange.value = !showRange.peek())} title="Show each column's likely range as a glass cap (P50 to P90)">Show range</button>`}
    ${tilted && html`<button type="button" class="btn btn-quiet btn-icon cam-btn map-north" onClick=${() => camera.north()} title="Turn the map so north is up">
      <${Icon} name="north" size=${15} /><span class="visually-hidden">North up</span></button>`}
  </div>`;
}
