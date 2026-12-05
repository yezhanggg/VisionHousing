/**
 * The "Map" section (what the map colours the counties by) and the camera row.
 *
 * The layers are one section in every screen's left panel, under the screen's own controls
 * (the state and the reforms come first). The section is folded by default: its title line
 * says what the map shows now, and pressing it opens the full list (`mapOpen`, kept for the
 * browser tab). Open, every option is in view:
 *
 *   Colour the counties by  ( ) Homes added  ( ) What the law changes  ( ) Evidence coverage
 *                           ( ) Projection  ( ) Funnel stage  ( ) Districts  ( ) Sunny yard
 *                           [x] Basemap: streets and place names (a background, so a check box)
 *   Show as                 ( ) % of baseline  ( ) Per 1,000 homes  ( ) Number of homes
 *   one plain sentence: what the map shows now
 *
 * "Projection" (ui/projection.js) is the map's one time view: history 2000-2025, then a
 * model's likely range 2027-2031. While it is on, its model chooser (Show, Count, Units) sits
 * under the list, the time bar sits under the map and 3D is off. Its layer id stays "years"
 * (the old "Permits by year" layer it replaces), so saved tests and keyboard paths still hold.
 *
 * The layers are exclusive (one radio group): picking one switches the others off. "Show as"
 * is there only while "Homes added" is on and the map reply has more than one unit. A layer
 * that does not apply here stays in the list, greyed, with its reason written under it.
 * Layers not drawn by this build are listed in `MORE_LATER` only as a note for the next
 * build; none is offered.
 *
 * "Sunny yard" (ui/context-layer.js) is a context layer: background facts, never read by the
 * estimate. It is offered on the Place screen only, and greyed with its reason elsewhere and
 * in a state whose context reply has no sunny-yard records. While it is on, a "Day" row picks
 * one of its four days (the reply's own day words).
 *
 * The state lives where it always did (no new state): `lawView` (ui/law-changes.js),
 * `yearView`, `districtView`, `mapFunnel`, `contextLayer` (ui/map-state.js), `mapMeasure` (ui/panel.js) and
 * the basemap preference (ui/map.js). `layerOf()` reads them in the same order the shell
 * gives them priority, so the control always shows what the map draws.
 *
 * `CameraStack` is the camera, one row directly under the legend at the bottom right of the
 * map: zoom in, zoom out, fit, 2D / 3D (and "Show range" in 3D), and "North up" when the 3D
 * map is turned.
 *
 * No number is made here: these are switches.
 */
import "../../css/map-shows.css";
import { reformById } from "../content/reforms.js";
import { html } from "../lib/html.js";
import { Icon } from "./icons.js";
import { basemapState, basemapWanted, camera, setBasemap } from "./map.js";
import { bearing, contextLayer, contextView, dialView, districtView, mapFunnel, showRange, view3d, yearView } from "./map-state.js";
import { mapMeasure, measurePicked } from "./panel.js";
import { mapOpen, setMapOpen } from "../state/store.js";
import { LAW_REFORMS, lawView } from "./law-changes.js";
import { setDistricts, useDistrictsAvailable } from "./districts-layer.js";
import { stagesOf, useTractFunnel } from "./map-funnel.js";
import { useContextLayer } from "./context-layer.js";
import { ProjectionChooser } from "./projection.js";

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
  years: "Projection",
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

/**
 * The left panel's "Show" rows (ui/controls.js): "Year by year" switches the Projection layer
 * on, as picking it in this section does; every other row switches it off (the rows are one
 * choice).
 */
export function showYears(on) {
  if (on) {
    if (!yearView.peek().on) switchTo("years", { measure: mapMeasure.peek(), opening: mapMeasure.peek() });
  } else if (yearView.peek().on) {
    yearView.value = { ...yearView.peek(), on: false };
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
 * The "Map" section, at the top of every screen's left panel (the shell hands it to the left
 * dock through `MapSectionSlot`, ui/dock.js). `name`/`param` the route; `map` the map reply;
 * `measure` the measure the map shades now; `opening` the measure it opens on; `state`,
 * `overrides` the scenario; `pending` true while a reform is on and its map reply is still on
 * its way: the "Show as" row is then held, greyed, at its size, so nothing under it moves when
 * the reply lands (no layout shift on load).
 *
 *   Colour the counties by   one radio list with every layer in view (none behind a menu); a
 *                            layer that does not apply here is greyed, with its reason under it
 *   Basemap                  a check box (a background, not a layer)
 *   Day                      the sunny-yard day, while that layer is on
 *   Show as                  % of baseline / Per 1,000 homes / Number of homes, while "Homes
 *                            added" is on and the reply has more than one unit
 *   Now                      one plain sentence: what the map shows now
 */
export function MapSection({ name, param, map, measure, opening, state, overrides = {}, pending = false, proj = null }) {
  const layer = layerOf({ name, measure });
  const any = (map?.reforms?.length || 0) > 0;
  const have = new Set((map?.measures || []).map((m) => m.id));
  const held = pending && !any;
  const units = any ? UNITS.filter(([id]) => id === "change" || have.has(id)) : held ? UNITS : [];
  const lawHere = name === "reform" && LAW_REFORMS.includes(param);
  const lawWhy = lawHere ? "" : name === "reform" ? "This reform has no law map" : "Open one reform (Reform screen) to see what its law changes";
  // While the reply is on its way no reason is written (it would vanish when the reply lands
  // and move the list under it).
  const covWhy = have.has("coverage") || held ? "" : any ? "This map reply has no evidence coverage" : "Switch a reform on first";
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
  const layers = [
    ["homes", "", "layer-homes"],
    ["law", lawWhy, "law-mode"],
    ["coverage", covWhy, "layer-coverage"],
    ["years", "", "layer-years"],
    ["funnel", funnelWhy, "layer-funnel"],
    ["districts", districts ? "" : "No district outlines for this state", "layer-districts"],
    ["sun", sunWhy, "layer-sun"],
  ];
  const base = basemapWanted.value && basemapState.value !== "failed";
  const failed = basemapState.value === "failed";
  const unitWord = layer === "homes" && any ? UNITS.find(([id]) => id === measure)?.[1] || "" : "";
  const sunDay = layer === "sun" && ctx?.status === "ok" ? ctx.days.find((d) => d.id === (contextLayer.value.day || ctx.days[0].id)) : null;
  const now = layer === "homes" && !any
    ? held
      ? "The map is loading the homes added."
      : "No reform is on yet: switch one on to colour the counties by the homes it adds."
    : `The map shows ${LAYER_WORDS[layer].toLowerCase()}${unitWord ? `, as ${unitWord.toLowerCase()}` : ""}${sunDay ? `, ${sunDay.label}` : ""}${layer === "districts" ? ", by district" : ", by county"}${view3d.value && layer === "homes" ? ", in 3D columns" : ""}.`;
  const open = mapOpen.value;
  return html`<section class="map-section" aria-labelledby="map-section-title" data-zone="layers" data-layer=${layer}>
    <details class="ms-fold" open=${open} data-testid="map-fold"
        onToggle=${(e) => e.currentTarget.open !== mapOpen.peek() && setMapOpen(e.currentTarget.open)}>
    <summary class="ms-summary">
      <h3 class="map-section-title" id="map-section-title"><${Icon} name="layers" size=${15} />Map</h3>
      <span class="ms-summary-now">${LAYER_WORDS[layer]}${unitWord ? ` · ${unitWord}` : ""}</span>
      <${Icon} name="chevronDown" size=${14} />
    </summary>
    <fieldset class="ms-field">
      <legend class="ms-legend">Colour the counties by</legend>
      <div class="ms-options">
        ${layers.map(([id, why, testid]) => html`<label class=${`ms-option ${why ? "is-off" : ""}`} data-layer=${id} key=${id}>
          <input type="radio" name="map-layer" value=${id} checked=${layer === id} disabled=${Boolean(why)}
            data-testid=${testid} aria-describedby=${why ? `ms-why-${id}` : undefined}
            onChange=${() => !why && layer !== id && switchTo(id, how)} />
          <span class="ms-option-text">
            <span class="ms-option-name">${LAYER_WORDS[id]}</span>
            ${why && html`<span class="ms-why" id=${`ms-why-${id}`}>${why}</span>`}
          </span>
        </label>`)}
      </div>
      <label class="ms-option ms-check" title=${failed ? "The basemap did not load; the map shows the plain look." : "Streets and place names under the counties"}>
        <input type="checkbox" checked=${base} data-testid="basemap-check"
          onChange=${() => {
            // Unavailable: a press switches it off (the plain map); a second press tries again.
            if (failed) {
              basemapState.value = "off";
              setBasemap(false);
            } else setBasemap(!basemapWanted.peek());
          }} />
        <span class="ms-option-text"><span class="ms-option-name">${failed ? "Basemap (unavailable)" : "Basemap: streets and place names"}</span></span>
      </label>
    </fieldset>
    ${layer === "years" && html`<${ProjectionChooser} p=${proj} />`}
    ${layer === "sun" && ctx?.status === "ok" && html`<fieldset class="ms-field ms-days" data-testid="sun-days">
      <legend class="ms-legend">Day of the sunny yard</legend>
      <div class="ms-chips">
        ${ctx.days.map((d) => {
          const on = (contextLayer.value.day || ctx.days[0].id) === d.id;
          return html`<label class="ms-chip" data-day=${d.id} key=${d.id}>
            <input type="radio" name="map-sun-day" value=${d.id} checked=${on}
              onChange=${() => (contextLayer.value = { ...contextLayer.peek(), day: d.id })} />
            <span>${d.label}</span>
          </label>`;
        })}
      </div>
    </fieldset>`}
    ${layer === "homes" && units.length > 1 && (held
      ? html`<fieldset class="ms-field ms-units is-held" disabled aria-hidden="true" data-testid="units-held">
        <legend class="ms-legend">Show as</legend>
        <div class="ms-chips">${units.map(([id, label]) => html`<label class="ms-chip" key=${id}><input type="radio" tabindex="-1" disabled /><span>${label}</span></label>`)}</div>
      </fieldset>`
      : html`<fieldset class="ms-field ms-units" data-testid="map-units">
        <legend class="ms-legend">Show as</legend>
        <div class="ms-chips">
          ${units.map(([id, label]) => html`<label class="ms-chip" key=${id} data-unit=${id}>
            <input type="radio" name="map-unit" value=${id} checked=${measure === id} onChange=${() => pickUnit(id)} />
            <span>${label}</span>
          </label>`)}
        </div>
      </fieldset>`)}
    <p class="ms-now" data-testid="map-now">${now}</p>
    </details>
  </section>`;
}

/**
 * The camera: one row directly under the legend, at the bottom right of the map. `years`
 * disables 3D while the Projection layer is on.
 */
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
        title=${years ? "The 3D view shows the scenario; switch Projection off first" : sun ? "The 3D view shows the scenario; switch Sunny yard off first" : "Columns: homes added per county and tract"}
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
