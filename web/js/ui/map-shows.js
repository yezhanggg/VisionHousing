/**
 * The "Map" section (what the map colours the counties by) and the camera row.
 *
 * The section is "3 Map" in every screen's left panel, after 1 State and 2 Reforms, always open
 * (the left panel holds the inputs only):
 *
 *   Colour by     [Homes added ▾]  a list box (ColourPicker): Homes added, What the law
 *                 changes, Evidence coverage, Funnel stage, Sunny yard, each a row with its
 *                 legend's swatch, its name and one plain line on what it shows (a layer that
 *                 does not apply here is greyed, with its reason as that line)
 *   Show as       ( ) % of baseline  ( ) Per 1,000 homes  ( ) Number of homes
 *   [switch]      Over time: the map year by year, 2000 to 2031, with its time bar
 *   [switch]      Districts: the state's legislative districts (where they are exported)
 *   [x] Basemap: streets and place names (a background, so a check box)
 *   one plain sentence: what the map shows now
 *
 * "Over time" is the Projection layer (ui/projection.js), the map's one time view: history
 * 2000-2025, then a model's likely range 2027-2031. While it is on, its model chooser (Show,
 * Count, Units) sits under the switches, the time bar sits at the foot of the map and 3D is
 * off. It belongs to the Answer: switched on from another view, it opens the Answer. Its layer
 * id stays "years", so saved tests and keyboard paths still hold.
 *
 * The layers are exclusive: a colour, Over time or Districts; picking one switches the others
 * off (a switch turned off goes back to the colour in the list). "Show as" is there only while
 * "Homes added" is on and the map reply has more than one unit.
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
import { html, useEffect, useId, useLayoutEffect, useRef, useState } from "../lib/html.js";
import { Icon } from "./icons.js";
import { basemapState, basemapWanted, camera, setBasemap } from "./map.js";
import { bearing, contextLayer, contextView, dialView, districtView, mapFunnel, mapTilt, setMapTilt, showRange, view3d, yearView } from "./map-state.js";
import { mapMeasure, measurePicked } from "./panel.js";
import { engage, navigate, route } from "../state/store.js";
import { openTour } from "./topbar.js";
import { LAW_REFORMS, lawView } from "./law-changes.js";
import { setDistricts, useDistrictsCheck } from "./districts-layer.js";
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
  years: "Over time",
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
 * "Over time" on or off (the Projection layer), as the switch in this section does. The tour
 * and the results' tabs use it too.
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

/** The colours the list offers (the two map modes, Over time and Districts, are switches). */
const COLOURS = ["homes", "law", "coverage", "funnel", "sun"];

/** One plain line per colour: what the map shows with it on (the option's second line). */
export const COLOUR_NOTES = {
  homes: "Homes each county adds with the reforms on",
  law: "Where the reform is already or newly allowed",
  coverage: "How much local data backs each county",
  funnel: "Each county at one step, lots to permits",
  sun: "Yard sun on one day; background only",
};

/** Each colour's swatch: the legend's own fill tokens (ui/map.js MEASURE_COLOURS, CLASS_COLOURS). */
const SWATCHES = {
  homes: ["--seq-2", "--seq-4", "--seq-6"],
  law: ["--no-data", "--seq-2", "--seq-5", "--seq-6"],
  coverage: ["--seq-1", "--seq-3", "--seq-5"],
  funnel: ["--seq-1", "--seq-2", "--seq-3", "--seq-4", "--seq-5", "--seq-6"],
  sun: ["--seq-2", "--seq-3", "--seq-4", "--seq-5", "--seq-6"],
};

function Swatch({ id }) {
  const fills = SWATCHES[id];
  return html`<span class="mc-swatch" aria-hidden="true">${fills.map((f) => html`<span key=${f} style=${`background: var(${f})`}></span>`)}</span>`;
}

/**
 * "Colour by": a button that shows the colour on, and a list box under it (over it when the
 * panel has no room below), drawn in the panel's own look. Keys: arrows, Home and End move;
 * Enter or Space picks; Escape closes and gives focus back to the button; a letter jumps to the
 * next colour that starts with it. A greyed colour cannot be picked; its line says why.
 * `value` the colour shown; `why` the reason per colour ("" when it can be picked); `onPick`;
 * `layer` the layer the map shows now. While a switch (Over time, Districts) is on, the button
 * still names the last colour, and picking that colour switches the map back to it.
 */
function ColourPicker({ value, layer = value, why, testids, onPick }) {
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(value);
  const [place, setPlace] = useState({ up: false, max: 0 });
  const wrap = useRef(null);
  const btn = useRef(null);
  const list = useRef(null);
  const uid = useId();
  const ids = { label: `${uid}-label`, list: `${uid}-list`, now: `${uid}-now`, opt: (id) => `${uid}-opt-${id}` };
  const can = COLOURS.filter((id) => !why[id]);
  const close = (refocus) => {
    setOpen(false);
    if (refocus) btn.current?.focus();
  };
  const show = (at) => {
    setActive(at || (can.includes(value) ? value : can[0] || value));
    setOpen(true);
  };
  const pick = (id) => {
    if (why[id]) return;
    close(true);
    if (id !== layer) onPick(id);
  };
  // Placed where it fits: under the button, or over it when the panel (or the screen) has no
  // room below; never past the panel's visible edge (it scrolls inside itself instead).
  useLayoutEffect(() => {
    if (!open || !wrap.current || !list.current) return;
    let top = 0;
    let bottom = window.visualViewport?.height || window.innerHeight;
    let scroller = null;
    for (let el = wrap.current.parentElement; el && el !== document.body; el = el.parentElement) {
      const flow = getComputedStyle(el).overflowY;
      if (/(auto|scroll|hidden|clip)/.test(flow)) {
        const r = el.getBoundingClientRect();
        top = Math.max(top, r.top);
        bottom = Math.min(bottom, r.bottom);
        if (!scroller && /(auto|scroll)/.test(flow)) scroller = el;
      }
    }
    const need = list.current.scrollHeight;
    let b = btn.current.getBoundingClientRect();
    // No room on either side (a short sheet on a phone): the panel scrolls the button up first.
    if (scroller && bottom - b.bottom - 10 < need && b.top - top - 10 < need) {
      scroller.scrollTop += b.top - top - 8;
      b = btn.current.getBoundingClientRect();
    }
    const below = bottom - b.bottom - 10;
    const above = b.top - top - 10;
    const up = below < need && above > below;
    setPlace({ up, max: Math.max(96, Math.floor(up ? above : below)) });
    list.current.focus({ preventScroll: true });
  }, [open]);
  // The active row stays in view as the keys move it.
  useEffect(() => {
    if (open) document.getElementById(ids.opt(active))?.scrollIntoView?.({ block: "nearest" });
  }, [open, active, place]);
  // A press anywhere else closes the list (focus stays where the press put it).
  useEffect(() => {
    if (!open) return undefined;
    const away = (e) => {
      if (!wrap.current?.contains(e.target)) close(false);
    };
    document.addEventListener("pointerdown", away, true);
    return () => document.removeEventListener("pointerdown", away, true);
  }, [open]);
  const step = (by) => {
    if (!can.length) return;
    const k = can.indexOf(active);
    setActive(can[k < 0 ? 0 : Math.min(can.length - 1, Math.max(0, k + by))]);
  };
  const onListKey = (e) => {
    const k = e.key;
    if (k === "ArrowDown" || k === "ArrowUp") step(k === "ArrowDown" ? 1 : -1);
    else if (k === "Home" || k === "PageUp") setActive(can[0] || active);
    else if (k === "End" || k === "PageDown") setActive(can[can.length - 1] || active);
    else if (k === "Enter" || k === " ") pick(active);
    else if (k === "Escape") close(true);
    else if (k === "Tab") {
      // Tab leaves from the button, so focus goes on to what follows it.
      close(true);
      return;
    } else if (k.length === 1 && /\S/.test(k)) {
      const from = can.indexOf(active);
      const order = [...can.slice(from + 1), ...can.slice(0, from + 1)];
      const hit = order.find((id) => LAYER_WORDS[id].toLowerCase().startsWith(k.toLowerCase()));
      if (hit) setActive(hit);
    } else return;
    e.preventDefault();
    e.stopPropagation();
  };
  const onButtonKey = (e) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      show(e.key === "ArrowUp" && !can.includes(value) ? can[can.length - 1] : null);
    }
  };
  return html`<div class="ms-row ms-colour">
    <span class="ms-legend" id=${ids.label}>Colour by</span>
    <div class="mc-wrap" ref=${wrap}
      onFocusOut=${(e) => {
        if (open && e.relatedTarget && !wrap.current?.contains(e.relatedTarget)) close(false);
      }}>
      <button type="button" ref=${btn} class="mc-button" data-testid="map-colour" data-value=${value}
          aria-haspopup="listbox" aria-expanded=${open ? "true" : "false"} aria-controls=${ids.list}
          aria-labelledby=${`${ids.label} ${ids.now}`} aria-describedby="map-now"
          onClick=${() => (open ? close(true) : show())} onKeyDown=${onButtonKey}>
        <${Swatch} id=${value} />
        <span class="mc-button-name" id=${ids.now}>${LAYER_WORDS[value]}</span>
        <${Icon} name="chevronDown" size=${14} />
      </button>
      <div class=${`mc-list ${place.up ? "is-up" : ""}`} role="listbox" id=${ids.list} ref=${list} tabindex="-1"
          data-testid="map-colour-list" aria-labelledby=${ids.label} aria-activedescendant=${open ? ids.opt(active) : undefined}
          hidden=${!open} style=${place.max ? `max-height: ${place.max}px` : ""} onKeyDown=${onListKey}>
        ${COLOURS.map((id) => {
          const off = Boolean(why[id]);
          return html`<div key=${id} id=${ids.opt(id)} role="option" data-value=${id} data-testid=${testids[id]}
              class=${`mc-option ${off ? "is-off" : ""} ${active === id ? "is-active" : ""}`}
              aria-selected=${value === id ? "true" : "false"} aria-disabled=${off ? "true" : undefined}
              onPointerMove=${() => !off && active !== id && setActive(id)}
              onClick=${() => pick(id)}>
            <${Swatch} id=${id} />
            <span class="ms-option-text">
              <span class="ms-option-name">${LAYER_WORDS[id]}</span>
              <span class="ms-why mc-why">${why[id] || COLOUR_NOTES[id]}</span>
            </span>
            <span class="mc-check" aria-hidden="true">${value === id && html`<${Icon} name="check" size=${16} />`}</span>
          </div>`;
        })}
      </div>
    </div>
  </div>`;
}

/** The colour the list shows: the layer in view, or Homes added while a switch is on. */
let lastColour = "homes";

/**
 * "3 Map", in every screen's left panel (the shell hands it to the left dock through
 * `MapSectionSlot`, ui/dock.js). `name`/`param` the route; `map` the map reply; `measure` the
 * measure the map shades now; `opening` the measure it opens on; `state`, `overrides` the
 * scenario; `pending` true while a reform is on and its map reply is still on its way: the
 * "Show as" row is then held, greyed, at its size, so nothing under it moves when the reply
 * lands (no layout shift on load).
 */
export function MapSection({ name, param, map, measure, opening, state, overrides = {}, pending = false, proj = null }) {
  const layer = layerOf({ name, measure });
  const any = (map?.reforms?.length || 0) > 0;
  const have = new Set((map?.measures || []).map((m) => m.id));
  const held = pending && !any;
  const units = any ? UNITS.filter(([id]) => id === "change" || have.has(id)) : held ? UNITS : [];
  const lawHere = name === "reform" && LAW_REFORMS.includes(param);
  const lawWhy = lawHere ? "" : name === "reform" ? "this reform has no law map" : "open Why for one reform";
  // While the reply is on its way no reason is written (it would vanish when the reply lands).
  const covWhy = have.has("coverage") || held ? "" : any ? "not in this map reply" : "switch a reform on first";
  const stages = stagesOf(useTractFunnel(state, name === "reform" ? param : "", overrides).data, param).length;
  const funnelWhy = name !== "reform" ? "open Why for one reform" : stages ? "" : `${reformById(param)?.short || "this reform"} works by county`;
  const districts = useDistrictsCheck(state);
  useContextLayer(name === "place" ? state : "", countyNames(map));
  const ctx = contextView.value;
  const sunWhy = name !== "place"
    ? "open Place"
    : !ctx || ctx.state !== state || ctx.status === "loading"
      ? "loading the state context"
      : ctx.status !== "ok" ? ctx.why : "";
  const how = { measure, opening };
  const why = { homes: "", law: lawWhy, coverage: covWhy, funnel: funnelWhy, sun: sunWhy };
  const testids = { homes: "layer-homes", law: "law-mode", coverage: "layer-coverage", funnel: "layer-funnel", sun: "layer-sun" };
  if (COLOURS.includes(layer)) lastColour = layer;
  const colour = COLOURS.includes(layer) ? layer : why[lastColour] ? "homes" : lastColour;
  const yearsOn = layer === "years";
  const districtsOn = layer === "districts";
  // Until the live app's check answers, the switch waits with a neutral line (never "no").
  const districtsWhy =
    districts === "yes" ? "" : districts === "checking" ? "Checking for district outlines…" : "No district outlines for this state";
  const base = basemapWanted.value && basemapState.value !== "failed";
  const failed = basemapState.value === "failed";
  const unitWord = layer === "homes" && any ? UNITS.find(([id]) => id === measure)?.[1] || "" : "";
  const sunDay = layer === "sun" && ctx?.status === "ok" ? ctx.days.find((d) => d.id === (contextLayer.value.day || ctx.days[0].id)) : null;
  const now = layer === "homes" && !any
    ? held
      ? "The map is loading the homes added."
      : "No reform is on yet: switch one on to colour the counties by the homes it adds."
    : `The map shows ${LAYER_WORDS[layer].toLowerCase()}${unitWord ? `, as ${unitWord.toLowerCase()}` : ""}${sunDay ? `, ${sunDay.label}` : ""}${layer === "districts" ? ", by district" : ", by county"}${view3d.value && layer === "homes" ? ", in 3D columns" : ""}.`;
  // Over time belongs to the Answer: switched on from another view, it opens the Answer.
  const overTime = (on) => {
    if (on) {
      engage();
      switchTo("years", how);
      if (route.peek().name !== "state") navigate("state");
    } else switchTo(lastColour && !why[lastColour] ? lastColour : "homes", how);
  };
  return html`<section class="map-section ctl-sec ctl-card" aria-labelledby="map-section-title" data-zone="layers" data-layer=${layer}
      data-testid="map-fold">
    <div class="ctl-head">
      <h3 class="ctl-title" id="map-section-title"><span class="ctl-n" aria-hidden="true">3</span>Map</h3>
    </div>
    <p class="ctl-note">What the map shows.</p>
    <${ColourPicker} value=${colour} layer=${layer} why=${why} testids=${testids} onPick=${(id) => switchTo(id, how)} />
    ${colour === "homes" && !yearsOn && !districtsOn && units.length > 1 && (held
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
    <div class="ms-switches">
      <label class="ms-switch" data-layer="years">
        <input type="checkbox" role="switch" checked=${yearsOn} data-testid="layer-years" aria-describedby="ms-years-note"
          onChange=${(e) => overTime(e.currentTarget.checked)} />
        <span class="ms-switch-track" aria-hidden="true"><span class="ms-switch-knob"></span></span>
        <span class="ms-option-text"><span class="ms-option-name">Over time</span>
          <span class="ms-why" id="ms-years-note">The map year by year, with a time bar</span></span>
      </label>
      <label class=${`ms-switch ${districtsWhy ? "is-off" : ""}`} data-layer="districts" data-check=${districts}>
        <input type="checkbox" role="switch" checked=${districtsOn} disabled=${Boolean(districtsWhy)} data-testid="layer-districts"
          aria-describedby="ms-districts-note" onChange=${(e) => switchTo(e.currentTarget.checked ? "districts" : lastColour || "homes", how)} />
        <span class="ms-switch-track" aria-hidden="true"><span class="ms-switch-knob"></span></span>
        <span class="ms-option-text"><span class="ms-option-name">Districts</span>
          <span class="ms-why" id="ms-districts-note">${districtsWhy || "State legislative districts instead of counties"}</span></span>
      </label>
    </div>
    ${yearsOn && html`<${ProjectionChooser} p=${proj} />`}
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
    <p class="ms-now" id="map-now" data-testid="map-now">${now}</p>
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
    <div class="cam-view" role="group" aria-label="Tilted, 2D or 3D">
      <button type="button" class="seg cam-btn" aria-pressed=${!three && mapTilt.value ? "true" : "false"} data-testid="cam-tilt"
        title="Lean the map back (Ctrl-drag tilts and turns it by hand)" onClick=${() => {
          view3d.value = false;
          setMapTilt(true);
        }}>Tilted</button>
      <button type="button" class="seg cam-btn" aria-pressed=${!three && !mapTilt.value ? "true" : "false"} title="Lay the map flat"
        onClick=${() => {
          view3d.value = false;
          setMapTilt(false);
        }}>2D</button>
      <button type="button" class="seg cam-btn" aria-pressed=${three ? "true" : "false"} disabled=${years || sun}
        title=${years ? "The 3D view shows the scenario; switch Projection off first" : sun ? "The 3D view shows the scenario; switch Sunny yard off first" : "Each county raised as its own shape by the homes it adds (tracts as columns close in)"}
        onClick=${() => {
          yearView.value = { ...yearView.peek(), on: false };
          view3d.value = true;
        }}>3D</button>
    </div>
    ${three && html`<button type="button" class="btn btn-quiet cam-btn cam-wide" aria-pressed=${showRange.value ? "true" : "false"}
        onClick=${() => (showRange.value = !showRange.peek())} title="Show each column's likely range as a glass cap (P50 to P90)">Show range</button>`}
    ${tilted && html`<button type="button" class="btn btn-quiet btn-icon cam-btn map-north" onClick=${() => camera.north()} title="Turn the map so north is up">
      <${Icon} name="north" size=${15} /><span class="visually-hidden">North up</span></button>`}
    <button type="button" class="btn btn-quiet btn-icon cam-btn cam-guide" data-testid="guide-button" onClick=${openTour}
        title="A short guide to the tool">
      <span aria-hidden="true">?</span><span class="visually-hidden">Tool guide</span></button>
  </div>`;
}
