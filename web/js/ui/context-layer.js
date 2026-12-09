/**
 * The "Sunny yard" map layer on the Place screen ("Map shows" → More → "Sunny yard").
 *
 * It shades each county by its fifth within the state for one of four days (December 21,
 * March 20, June 21, September 22): the share of single-family lots where at least half the
 * yard gets the day's hours of direct sun. The values are background facts from the state
 * context (GET /states/ST/context, or ST/context.json on the static site); the estimate never
 * reads them, and the key says so with the reply's own banner.
 *
 *   useContextLayer  called by "Map shows" on the Place screen: loads the context reply and
 *                  writes what the layer can draw into `contextView` (ui/map-state.js)
 *   ContextKey     the legend while the layer is on (ui/map.js MapLegend draws it)
 *   ContextHover   the hover card while the layer is on (ui/map.js MapView draws it), as the
 *                  round hover card of ui/hover-ring.js
 *   CONTEXT_COLOURS  the five fifths' colour tokens, the same as the context panel's swatches
 *
 * The day picker is in "Map shows" (ui/map-shows.js) and shows only while the layer is on.
 * A county with no value is drawn with the "Unknown" hatch (class "nodata"), never as a zero
 * and never as the lowest fifth. When fewer counties than the server's `sun.fifths_min` have a
 * value on the day shown, the key draws no fifths: the counties with a value share one colour
 * (class "ctx_value") and the key says why in the server's words (`sun.few_counties`). The
 * basis line is the server's `sun.basis` (it holds the tile count), said once.
 *
 * Nothing here computes a number. The class is the server's `bin` (0 = lowest fifth); the
 * printed value and range are the server's `text` and `range_text`; the day words (`sun.days`),
 * the unit, the fifths' names, the basis and tile count (`sun.basis`) and the housing-mix line
 * (`sun.map_note`, when the reply has it) are the reply's own words.
 */
import { api } from "../lib/api.js";
import { html, useEffect, useRef } from "../lib/html.js";
import { Gap } from "./gap.js";
import { contextLayer, contextView } from "./map-state.js";
import { hoveredCounty } from "./panel.js";
import { RingCard } from "./hover-ring.js";

/** The context group whose indicators this layer shows. */
const GROUP = "sun";
/** The level the layer shades. */
const LEVEL = "county";
/** Value states that carry a number (the rest are gaps: withheld, missing). */
const HAS_VALUE = new Set(["observed", "true_zero", "imputed"]);

/** A county's fifth (the server's `bin`, 0-4) to its colour token: the context panel's ramp. */
export const CONTEXT_COLOURS = {
  ctx_0: "--seq-2",
  ctx_1: "--seq-3",
  ctx_2: "--seq-4",
  ctx_3: "--seq-5",
  ctx_4: "--seq-6",
  // Too few counties with a value to split into fifths: one colour, no ramp.
  ctx_value: "--seq-4",
};

/** Fill a server sentence template ("{n} of {of}") with the server's own values. */
function fill(template, values) {
  return String(template || "").replace(/\{(\w+)\}/g, (m, k) => (k in values ? String(values[k]) : m));
}

/** The day word for a sun indicator: the reply's own label, else its title after "sunny yard, ". */
function dayLabel(ind, given) {
  if (given?.short || given?.label) return given.short || given.label;
  const t = String(ind?.title || ind?.id || "");
  const at = t.toLowerCase().indexOf("sunny yard, ");
  return at >= 0 ? t.slice(at + "sunny yard, ".length) : t;
}

/**
 * What the layer can draw from one context reply: the days in the reply's order, and per day
 * each county's class, printed value and range. `names` maps county geoids to names (for the
 * hover card). Returns {status: "ok" | "none", ...}; "none" carries the reason.
 */
export function sunView(reply, state, names = {}) {
  if (!reply || reply.status !== "ok") {
    return { state, status: "none", why: "No sunny-yard records for this state (state context not built)" };
  }
  const panel = reply.panel || {};
  // The reply's sun block (its days in season order, basis and tile count, words).
  const sun = reply.sun || panel.sun || {};
  const inds = Object.fromEntries((reply.indicators || []).map((i) => [i.id, i]));
  const group = (panel.groups || []).find((g) => g.id === GROUP);
  const given = Array.isArray(sun.days) ? sun.days : [];
  const order = given.length
    ? given.map((d) => d.id)
    : group?.indicators?.length
      ? group.indicators
      : (reply.indicators || []).filter((i) => i.group === GROUP).map((i) => i.id);
  const counties = reply.values?.[LEVEL] || {};
  const days = order
    .filter((id) => inds[id] && counties[id]?.geoid?.length)
    .map((id) => {
      const ind = inds[id];
      const cols = counties[id];
      const at = (k, i) => (Array.isArray(cols[k]) ? cols[k][i] : undefined);
      const rows = {};
      const valued = cols.geoid.filter((g, i) => HAS_VALUE.has(at("value_state", i)) && at("bin", i) != null).length;
      // Fewer counties with a value than the server's minimum: no fifths (one colour).
      const fifths = valued >= (Number(sun.fifths_min) || 5);
      cols.geoid.forEach((g, i) => {
        const has = HAS_VALUE.has(at("value_state", i)) && at("bin", i) != null;
        rows[g] = {
          cls: has ? (fifths ? `ctx_${at("bin", i)}` : "ctx_value") : "nodata",
          text: at("text", i) || "",
          range: at("range_text", i) || "",
          note: at("note_text", i) || "",
          gap: !has,
          // The share and its range as numbers, for the hover ring (ui/hover-ring.js).
          value: has ? at("value", i) : null,
          low: has ? at("low", i) : null,
          high: has ? at("high", i) : null,
          bin: has && fifths ? at("bin", i) : null,
        };
      });
      return {
        id,
        label: dayLabel(ind, given.find((d) => d.id === id)),
        title: ind.title || id,
        unit: ind.unit || "",
        basis: sun.basis || panel.words?.[`basis_${ind.basis}`] || "",
        fifths,
        few: fifths ? "" : fill(sun.few_counties, { n: valued, of: cols.geoid.length }),
        rows,
      };
    });
  if (!days.length) return { state, status: "none", why: "No sunny-yard records for this state" };
  return {
    state,
    status: "ok",
    why: "",
    days,
    banner: reply.banner || "",
    bins: panel.bin_words || [],
    empty: panel.words?.empty_value || "",
    tiles: sun.tiles_text || (typeof sun.tiles === "string" ? sun.tiles : ""),
    note: sun.map_note || "",
    names,
  };
}

/** The day the layer shows: the one picked, else the first. */
export function dayOf(view, picked = contextLayer.value.day) {
  if (!view || view.status !== "ok") return null;
  return view.days.find((d) => d.id === picked) || view.days[0];
}

/** Each county's class for the day shown ("nodata" where the reply has no value). */
export function contextClasses(view, picked) {
  const day = dayOf(view, picked);
  if (!day) return {};
  return Object.fromEntries(Object.entries(day.rows).map(([g, r]) => [g, r.cls]));
}

/** The key's first line: "Sunny yard · <the reply's unit> · county". */
export function keyLine(view) {
  const day = dayOf(view);
  return ["Sunny yard", day?.unit, LEVEL].filter(Boolean).join(" · ");
}

/**
 * Called by "Map shows" (ui/map-shows.js) with the open state on the Place screen and "" on
 * every other screen. Loads the state's context reply once per state (only on Place) and
 * writes what the layer can draw into `contextView`; away from Place it clears it and
 * switches the layer off. `names` maps county geoids to names, for the hover card.
 */
export function useContextLayer(state, names = {}) {
  const reply = useRef({ state: "", data: null });
  const nameKey = Object.keys(names).length;
  useEffect(() => {
    if (!state) {
      contextView.value = null;
      if (contextLayer.peek().on) contextLayer.value = { ...contextLayer.peek(), on: false };
      return undefined;
    }
    let live = true;
    if (reply.current.state === state && reply.current.data) {
      contextView.value = { ...reply.current.data, names };
      return undefined;
    }
    // A new state: its own days, so the day picked goes back to the first.
    contextLayer.value = { ...contextLayer.peek(), day: "" };
    contextView.value = { state, status: "loading", why: "Loading the state context…" };
    api
      .context(state)
      .then((data) => {
        if (!live) return;
        const view = sunView(data, state, names);
        reply.current = { state, data: view };
        contextView.value = view;
      })
      .catch(() => {
        if (!live) return;
        reply.current = { state: "", data: null };
        contextView.value = { state, status: "none", why: "No sunny-yard records here (the state context is not in this build)" };
      });
    return () => {
      live = false;
    };
  }, [state, nameKey]);
}

/** The legend while the layer is on: what it shows, the fifths, the gap row, the limits. */
export function ContextKey({ keyRef = null }) {
  const view = contextView.value;
  const day = dayOf(view);
  if (!day) return null;
  return html`<section class="map-key map-legend card is-shaded ctx-key" ref=${keyRef} aria-labelledby="map-key-title" data-zone="legend"
      data-testid="ctx-key" data-day=${day.id}>
    <p class="key-layer" data-testid="key-layer">${keyLine(view)}</p>
    <p class="ctx-key-badge" data-testid="ctx-key-badge">${view.banner}</p>
    <div class="key-body">
      <h2 class="key-title" id="map-key-title">${day.title}</h2>
      ${day.fifths
        ? html`<ol class="key-ramp key-ramp-5 ctx-key-ramp" style=${`--cols: ${view.bins.length || 5}`} aria-label="Legend: each county's fifth within the state">
        ${view.bins.map((word, i) => html`<li class="key-step" data-class=${`ctx_${i}`}>
          <span class="key-chip is-static"><span class="key-swatch" style=${`background: var(${CONTEXT_COLOURS[`ctx_${i}`]})`}></span>
            <span class="key-label">${word}</span></span>
        </li>`)}
      </ol>`
        : html`<p class="key-hint" data-testid="ctx-key-few"><span class="key-chip is-static"><span class="key-swatch"
            style=${`background: var(${CONTEXT_COLOURS.ctx_value})`}></span><span class="key-label">${day.few}</span></span></p>`}
      ${view.note && html`<p class="key-hint" data-testid="ctx-key-note">${view.note}</p>`}
      <p class="key-hint" data-testid="ctx-key-basis">${day.basis || view.tiles}</p>
    </div>
    <div class="key-foot">
      <ul class="key-grey"><li><${Gap} kind="unknown" testid="key-gap">${view.empty}<//></li></ul>
    </div>
  </section>`;
}

/**
 * The hover card while the layer is on: the county, the day, the server's value and range, as
 * the round hover card (ui/hover-ring.js). Its ring is the value itself (a share of lots, 0 to
 * 1) in the county's fifth colour, with the server's low-to-high range as the thin inner arc;
 * the map's fifth is named under the number.
 */
export function ContextHover() {
  const view = contextView.value;
  const day = dayOf(view);
  const hot = hoveredCounty.value;
  const row = day && hot ? day.rows[hot] : null;
  const name = (hot && view?.names?.[hot]) || hot;
  const face = day && hot ? sunFace(view, day, row, name) : null;
  return html`<${RingCard} face=${face} id=${`${day?.id}-${hot}`} className="map-hover ctx-hover" testid="ctx-hover" fips=${hot || ""} />`;
}

/** What the sunny-yard card shows (no number is made: the ring places the server's share). */
function sunFace(view, day, row, name) {
  const colour = CONTEXT_COLOURS[row?.cls];
  const fifth = row && Number.isInteger(row.bin) ? view.bins?.[row.bin] || "" : "";
  if (!row || row.gap) {
    return {
      name,
      bigNode: html`<span class="map-hover-value"><${Gap} kind="unknown">${row?.text || view.empty}<//></span>`,
      cls: { text: `Sunny yard, ${day.label}` },
      ring: { kind: "empty", zones: [{ t0: 0, t1: 1, colour: "--no-data" }] },
      cap: "No ring: no value",
    };
  }
  const share = Number(row.value);
  const isShare = Number.isFinite(share) && share >= 0 && share <= 1 && /%$/.test(row.text);
  const band = isShare && Number.isFinite(row.low) && Number.isFinite(row.high) ? [Number(row.low), Number(row.high)] : null;
  return {
    name,
    big: row.text,
    bigId: "ctx-hover-text",
    unit: fifth,
    range: row.range ? { text: row.range, testid: "ctx-hover-range" } : null,
    cls: { colour, text: `Sunny yard, ${day.label}` },
    ring: isShare
      ? { kind: "gauge", zones: [{ t0: 0, t1: 1, colour: colour || "--seq-4" }], t: share, band, ticks: [] }
      : { kind: "empty", zones: [{ t0: 0, t1: 1, colour: "--no-data" }] },
    cap: isShare ? "Ring: share of lots" : "",
  };
}
