/**
 * The county atlas on the home page: one map of every county in the 50 states and DC, shaded
 * by the national county model, a check on the baseline that never feeds an estimate.
 *
 * What it shows (all of it the server's: GET /context/county-model, or US/county_model.json on
 * the static site, through `countyModel()` in lib/api.js). Under the lede: the server's verdict
 * for the model on the map and its coverage sentence (so the reader learns how it did on past
 * years here, not only in Method & data), and a "How this was tested" link that opens the
 * county model card on the Method & data screen. The years come from `edition.target_years`.
 *   Likely permits  the model's middle for the target years, homes authorized per 1,000 residents a
 *                   year, in the server's five classes (`classes.p50`)
 *   Growth type     growing, steady or shrinking (`types.names`)
 *   Past miss       how far the model missed in its past windows (`classes.past_error`);
 *                   left out when the server dropped those columns for size
 *   Held out        pick a Census division or a named group: the map marks its counties and
 *                   the panel prints how the model did when that place was hidden from the fit,
 *                   beside the shipped rule's row, with the band and the band word
 * A county with no result (left out of the model, for example Connecticut's planning regions)
 * is hatched grey and says why. Pointing at or tapping a county shows its name, its middle
 * and likely range, its last five years, the shipped rule's figure, its type and a "thin
 * record" tag. "County table" gives the same values as a sortable table for one state (the
 * keyboard and screen-reader path); a county's button there shows it on the map.
 *
 * Nothing here makes a number: every value is a field of the reply, printed as it came (rates
 * already rounded by the server; shares printed as whole percents). The class a county falls
 * in is read from the server's breaks. When the reply says `status: "not_built"` the map
 * draws plain outlines and says the model is not in this build.
 *
 * Drawing: the outlines (web/js/content/us-counties.json, loaded only when the section comes
 * near the screen) are decoded once into one path per county; two stacked canvases hold the
 * fills (a new view is drawn into the hidden one, then the two cross-fade by opacity) and a
 * third, on top, holds the outline of the county pointed at and the shown state. A grid of
 * boxes finds the county under the pointer, so a move tests a few paths, not 3,144. Colours
 * are CSS custom properties (css/county-atlas.css), read when a view is drawn. No inline
 * style attribute, no web font, no request to another host. Reduced motion: no fades.
 *
 * Keyboard: the view buttons and the table button are in the Tab order from the start (the
 * first focus anywhere on the page starts the load); "Show … on the map" brings the map and the
 * panel into view, moves focus to the panel and offers "Back to the table".
 *
 * `CountyAtlas({ st, known, simple })`: `st` is the state the home page shows (its outline is
 * marked and the table opens on it); nothing is asked for until `known` is true. `simple`
 * (the home page) shows the map, its key, a one-line caption and the county table button
 * (the keyboard and screen-reader path), and puts the other views, the verdict and "How this
 * was tested" in one closed fold under the map.
 */
import "../../css/county-atlas.css";
import { countyModel } from "../lib/api.js";
import { useJson } from "../lib/data.js";
import { html, useEffect, useLayoutEffect, useRef, useState } from "../lib/html.js";
import { hrefFor, scenario, setPanelWide } from "../state/store.js";
import { reducedMotion } from "./motion.js";

/* ------------------------------------------------------------------ copy */

export const ATLAS = {
  title: "Every county: where permits are likely to go",
  lede: "A check on our baseline, not part of any estimate.",
  views: {
    p50: "Likely permits",
    type: "Growth type",
    past_error: "Past miss",
    holdout: "Held out",
  },
  viewsLabel: "Map shows",
  pick: "Point at or tap a county.",
  pickTouch: "Tap a county, or open the county table.",
  noResult: "No result",
  notInModel: "Not in the county model.",
  middle: (years) => (years ? `Likely range, ${years}` : "Likely range"),
  // Read aloud between two numbers that sit side by side on screen.
  sayRange: " middle; likely range ",
  sayFirst: "; ",
  tested: "How this was tested",
  more: "Other views and how this was tested",
  back: "Back to the table",
  last: "Last five years",
  shipped: "Shipped rule",
  type: "Growth type",
  miss: "Past miss",
  caught: (a, b) => `caught ${a} of ${b} past windows`,
  thin: "Thin record",
  heldOut: "Held out",
  others: "Other counties",
  holdCaught: (a, b) => `caught ${count(a)} of ${count(b)}`,
  holdModel: "Model",
  holdRange: "Range caught",
  holdBand: "Band",
  holdMiss: "Typical miss",
  holdIndep: (n) => `about ${n} independent five-year ${n === 1 ? "period" : "periods"}`,
  table: "County table",
  tableHide: "Hide the county table",
  tableState: "State",
  tableEmpty: "No county of this state is in the model.",
  showOnMap: (name) => `Show ${name} on the map`,
  loading: "Loading the county map…",
  notBuilt: "The county model is not in this build yet.",
  failed: "The county map did not load.",
  synthetic: "Synthetic test numbers",
  noData: "No result",
  state: "Shown state",
};

/** Columns of the county table: [key, heading, numeric]. */
const COLUMNS = [
  ["name", "County", false],
  ["p50", "Middle", true],
  ["p10", "Low (P10)", true],
  ["p90", "High (P90)", true],
  ["rate_5y", "Last five years", true],
  ["shipped_rule", "Shipped rule", true],
  ["type", "Growth type", false],
];

/* ------------------------------------------------------------------ outlines */

/** Load and decode the county outlines once (a lazily loaded chunk). */
let shapesOnce = null;
function loadShapes() {
  shapesOnce ||= import("../content/us-counties.json").then((m) => decodeShapes(m.default || m));
  return shapesOnce;
}

const CELL = 48; // hit-test grid cell, in outline units

/**
 * Turn the outline file into drawable paths: one `Path2D` per county (all its rings, filled
 * even-odd), one path of every border drawn once (thin lines between counties) and one path of
 * the state borders. Coordinates stay in the file's grid units; the canvas scales them.
 */
export function decodeShapes(doc) {
  const { points, xy } = doc.arcs;
  const arcs = new Array(points.length);
  let x = 0;
  let y = 0;
  let k = 0;
  for (let i = 0; i < points.length; i += 1) {
    const n = points[i];
    const a = new Float32Array(n * 2);
    for (let j = 0; j < n; j += 1) {
      x += xy[k];
      y += xy[k + 1];
      k += 2;
      a[2 * j] = x;
      a[2 * j + 1] = y;
    }
    arcs[i] = a;
  }
  const ringArcs = (ring) => {
    const out = new Array(ring.length);
    let s = 0;
    for (let i = 0; i < ring.length; i += 1) {
      s = i === 0 ? ring[0] : s + ring[i];
      out[i] = s;
    }
    return out;
  };
  const addRing = (path, ring, box) => {
    let first = true;
    for (const code of ringArcs(ring)) {
      const rev = code < 0;
      const a = arcs[rev ? ~code : code];
      const n = a.length / 2;
      for (let j = first ? 0 : 1; j < n; j += 1) {
        const p = rev ? n - 1 - j : j;
        const px = a[2 * p];
        const py = a[2 * p + 1];
        if (first && j === 0) path.moveTo(px, py);
        else path.lineTo(px, py);
        if (box) {
          if (px < box[0]) box[0] = px;
          if (py < box[1]) box[1] = py;
          if (px > box[2]) box[2] = px;
          if (py > box[3]) box[3] = py;
        }
      }
      first = false;
    }
    path.closePath();
  };
  const c = doc.counties;
  const paths = new Array(c.fips.length);
  const boxes = new Array(c.fips.length);
  for (let i = 0; i < c.fips.length; i += 1) {
    const p = new Path2D();
    const box = [Infinity, Infinity, -Infinity, -Infinity];
    for (const ring of c.rings[i]) addRing(p, ring, box);
    paths[i] = p;
    boxes[i] = box;
  }
  const mesh = new Path2D();
  for (const a of arcs) {
    mesh.moveTo(a[0], a[1]);
    for (let j = 1; j < a.length / 2; j += 1) mesh.lineTo(a[2 * j], a[2 * j + 1]);
  }
  const states = new Map();
  doc.states.fips.forEach((f, i) => {
    const p = new Path2D();
    for (const ring of doc.states.rings[i]) addRing(p, ring, null);
    states.set(doc.states.abbr[i], p);
  });
  const W = doc.frame.width;
  const H = doc.frame.height;
  const cols = Math.ceil(W / CELL);
  const grid = Array.from({ length: cols * Math.ceil(H / CELL) }, () => []);
  boxes.forEach((b, i) => {
    for (let gx = Math.max(0, Math.floor(b[0] / CELL)); gx <= Math.min(cols - 1, Math.floor(b[2] / CELL)); gx += 1) {
      for (let gy = Math.max(0, Math.floor(b[1] / CELL)); gy <= Math.floor(b[3] / CELL); gy += 1) {
        grid[gy * cols + gx]?.push(i);
      }
    }
  });
  const stateOf = new Map(doc.states.fips.map((f, i) => [f, doc.states.abbr[i]]));
  return {
    W,
    H,
    fips: c.fips,
    names: c.name,
    abbr: c.fips.map((f) => stateOf.get(f.slice(0, 2)) || ""),
    paths,
    mesh,
    states,
    grid,
    cols,
    index: new Map(c.fips.map((f, i) => [f, i])),
  };
}

/* ------------------------------------------------------------------ reading the reply */

/** The class (0-based) of value `v` under the server's breaks; -1 when there is no value. */
function classOf(v, breaks) {
  if (v === null || v === undefined || !Number.isFinite(v)) return -1;
  let i = 0;
  while (i < breaks.length && v >= breaks[i]) i += 1;
  return i;
}

const readCache = new WeakMap();

/** The reply's columns, keyed by county code, plus the lookups the views need (built once
 *  per reply, so pointing at counties does not rebuild them). */
function readModel(m) {
  if (!m || m.status !== "ok") return null;
  if (!readCache.has(m)) readCache.set(m, buildModel(m));
  return readCache.get(m);
}

function buildModel(m) {
  const c = m.counties;
  const row = new Map(c.fips.map((f, i) => [f, i]));
  const left = new Map((m.left_out?.fips || []).map((f, i) => [f, i]));
  const st = m.states;
  const divisionOf = (si) => st.division?.[si];
  const named = m.folds?.named || {};
  const hasPast = Array.isArray(c.past_error) && Array.isArray(m.classes?.past_error?.breaks);
  return { m, c, row, left, st, divisionOf, named, hasPast };
}

/** Holdout choices: the nine divisions, then the named groups (as the server lists them). */
function holdoutChoices(r) {
  if (!r) return [];
  const d = r.m.divisions || { id: [], name: [] };
  const divs = d.id.map((id, i) => ({ id: `d${id}`, kind: "division", key: String(id), label: d.name[i] }));
  const groups = (r.m.holdouts || [])
    .filter((h) => r.named[h.id])
    .map((h) => ({ id: h.id, kind: "named", key: h.id, label: r.named[h.id].label || h.label, note: h.note }));
  return [...divs, ...groups];
}

/** Is county row `i` inside the held-out choice? */
function inChoice(r, i, choice) {
  if (!choice) return false;
  const si = r.c.state[i];
  if (choice.kind === "division") return String(r.divisionOf(si)) === choice.key;
  const g = r.named[choice.key];
  if (!g) return false;
  if (Array.isArray(g.states)) return g.states.includes(r.st.code[si]);
  if (g.census_region !== undefined) return r.st.region?.[si] === g.census_region;
  return false;
}

/** The scores of the held-out choice for one model (the named one by default): the server's
 *  row, or null. */
function choiceScores(r, choice, model = r?.m.named_model) {
  if (!r || !choice) return null;
  if (choice.kind === "division") {
    const g = r.m.groups || {};
    const i = (g.kind || []).findIndex(
      (k, j) => k === "census_division" && g.holdout[j] === "space_and_time" && g.model[j] === model && String(g.group[j]) === choice.key,
    );
    return i < 0 ? null : Object.fromEntries(Object.keys(g).map((k) => [k, g[k][i]]));
  }
  const s = r.m.scores?.rows || {};
  const i = (s.holdout || []).findIndex((h, j) => h === choice.key && s.model[j] === model);
  return i < 0 ? null : Object.fromEntries(Object.keys(s).map((k) => [k, s[k][i]]));
}

const pct = (x) => (Number.isFinite(x) ? `${Math.round(x * 100)}%` : "—");
const count = (x) => (Number.isFinite(x) ? x.toLocaleString("en-US") : "—");
/** The reply's target years as "2027–2031" (empty if the reply has none). */
export function yearsOf(m) {
  const t = m?.edition?.target_years;
  return Array.isArray(t) && t.length === 2 ? `${t[0]}–${t[1]}` : "";
}
const rate = (x) =>
  Number.isFinite(x) ? x.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : "—";

/** The legend rows of a view: [{cls, label}] (class -1 is "no result"). */
function legendOf(r, view, choice) {
  if (!r) return [];
  if (view === "p50") return r.m.classes.p50.labels.map((label, i) => ({ cls: `q${i + 1}`, label }));
  if (view === "past_error") return r.m.classes.past_error.labels.map((label, i) => ({ cls: `e${i + 1}`, label }));
  if (view === "type") return (r.m.types?.names || []).map((label, i) => ({ cls: `t${i + 1}`, label }));
  if (view === "holdout" && choice) return [{ cls: "h1", label: ATLAS.heldOut }, { cls: "h0", label: ATLAS.others }];
  return [];
}

/** The fill token (a CSS custom property on the atlas) of outline county `i` in a view. */
function tokenOf(r, shapes, i, view, choice) {
  if (!r) return "--ca-plain";
  const j = r.row.get(shapes.fips[i]);
  if (j === undefined) return "--ca-none";
  if (view === "p50") return `--ca-q${classOf(r.c.p50[j], r.m.classes.p50.breaks) + 1}`;
  if (view === "past_error") {
    const k = classOf(r.c.past_error[j], r.m.classes.past_error.breaks);
    return k < 0 ? "--ca-none" : `--ca-e${k + 1}`;
  }
  if (view === "type") return Number.isInteger(r.c.type[j]) ? `--ca-t${r.c.type[j] + 1}` : "--ca-none";
  if (view === "holdout") return inChoice(r, j, choice) ? "--ca-h1" : "--ca-h0";
  return "--ca-plain";
}

/* ------------------------------------------------------------------ the map */

/** A small hatch for counties with no result (grey, never a colour of the scale). */
function hatch(ctx, ink, bg) {
  const t = document.createElement("canvas");
  t.width = 8;
  t.height = 8;
  const g = t.getContext("2d");
  g.fillStyle = bg;
  g.fillRect(0, 0, 8, 8);
  g.strokeStyle = ink;
  g.lineWidth = 1;
  g.beginPath();
  g.moveTo(-1, 9);
  g.lineTo(9, -1);
  g.stroke();
  return ctx.createPattern(t, "repeat");
}

const DPR_MAX = 2;

/**
 * The canvases and the drawing loop. Sizes are measured by a ResizeObserver (cached); a draw
 * runs in one animation frame, only when something changed, then the loop sleeps.
 */
function useMapCanvas({ box, fills, top, shapes, r, view, choice, hover, picked, st }) {
  const geo = useRef({ w: 0, h: 0, s: 1, ox: 0, oy: 0, dpr: 1 });
  const front = useRef(0); // which fill canvas is showing
  const drawn = useRef(""); // key of what the showing canvas holds
  const raf = useRef(0);
  const want = useRef({ fills: false, top: false });

  const paintFills = (cv, key) => {
    const g = geo.current;
    const ctx = cv.getContext("2d");
    const css = getComputedStyle(box.current);
    const tone = (name) => css.getPropertyValue(name).trim() || "#d0d0d0";
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, cv.width, cv.height);
    ctx.setTransform(g.s * g.dpr, 0, 0, g.s * g.dpr, g.ox * g.dpr, g.oy * g.dpr);
    const groups = new Map();
    for (let i = 0; i < shapes.paths.length; i += 1) {
      const t = tokenOf(r, shapes, i, view, choice);
      if (!groups.has(t)) groups.set(t, []);
      groups.get(t).push(i);
    }
    for (const [t, list] of groups) {
      ctx.fillStyle = t === "--ca-none" ? hatch(ctx, tone("--ca-none-ink"), tone("--ca-none")) : tone(t);
      if (t === "--ca-none") {
        // The pattern is laid in screen pixels, not outline units.
        const m = new DOMMatrix([1 / (g.s * g.dpr), 0, 0, 1 / (g.s * g.dpr), -g.ox / g.s, -g.oy / g.s]);
        ctx.fillStyle.setTransform?.(m);
      }
      for (const i of list) ctx.fill(shapes.paths[i], "evenodd");
    }
    ctx.lineJoin = "round";
    ctx.strokeStyle = tone("--ca-mesh");
    ctx.lineWidth = 0.6 / g.s;
    ctx.stroke(shapes.mesh);
    ctx.strokeStyle = tone("--ca-border");
    ctx.lineWidth = 1.1 / g.s;
    for (const p of shapes.states.values()) ctx.stroke(p);
    drawn.current = key;
  };

  const paintTop = () => {
    const cv = top.current;
    const g = geo.current;
    const ctx = cv.getContext("2d");
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, cv.width, cv.height);
    ctx.setTransform(g.s * g.dpr, 0, 0, g.s * g.dpr, g.ox * g.dpr, g.oy * g.dpr);
    const css = getComputedStyle(box.current);
    ctx.lineJoin = "round";
    const sp = shapes.states.get(st);
    if (sp) {
      ctx.strokeStyle = css.getPropertyValue("--ca-shown").trim() || "#202020";
      ctx.lineWidth = 2 / g.s;
      ctx.stroke(sp);
    }
    for (const [i, w] of [
      [hover, 1.6],
      [picked, 2.4],
    ]) {
      if (i < 0 || i === undefined) continue;
      ctx.strokeStyle = "#ffffff";
      ctx.lineWidth = (w + 2.4) / g.s;
      ctx.stroke(shapes.paths[i]);
      ctx.strokeStyle = css.getPropertyValue("--ca-pick").trim() || "#202020";
      ctx.lineWidth = w / g.s;
      ctx.stroke(shapes.paths[i]);
    }
  };

  const frame = () => {
    raf.current = 0;
    if (!shapes || !geo.current.w) return;
    const key = `${geo.current.w}x${geo.current.h}:${r ? "r" : "plain"}:${view}:${choice?.id || ""}`;
    if (want.current.fills && key !== drawn.current) {
      const still = reducedMotion() || !drawn.current;
      const next = still ? front.current : 1 - front.current;
      paintFills(fills[next].current, key);
      if (next !== front.current) {
        fills[next].current.classList.add("is-shown");
        fills[front.current].current.classList.remove("is-shown");
        front.current = next;
      } else {
        fills[next].current.classList.add("is-shown");
      }
    }
    want.current.fills = false;
    if (want.current.top) paintTop();
    want.current.top = false;
  };

  const wake = (what) => {
    if (what.fills) want.current.fills = true;
    if (what.top) want.current.top = true;
    if (!raf.current) raf.current = requestAnimationFrame(frame);
  };

  // Size: cached on resize only. Every canvas gets the box's pixel size.
  useLayoutEffect(() => {
    const el = box.current;
    if (!el || !shapes) return undefined;
    const fit = () => {
      const w = el.clientWidth;
      const h = el.clientHeight;
      if (!w || !h) return;
      const dpr = Math.min(DPR_MAX, window.devicePixelRatio || 1);
      const s = Math.min(w / shapes.W, h / shapes.H);
      const g = { w, h, s, ox: (w - shapes.W * s) / 2, oy: (h - shapes.H * s) / 2, dpr };
      const same = geo.current.w === w && geo.current.h === h && geo.current.dpr === dpr;
      geo.current = g;
      if (same) return;
      for (const ref of [...fills, top]) {
        ref.current.width = Math.round(w * dpr);
        ref.current.height = Math.round(h * dpr);
      }
      drawn.current = "";
      // A resized canvas is blank: draw the showing one again at once (no fade).
      want.current.fills = true;
      want.current.top = true;
      frame();
    };
    fit();
    const ro = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(() => requestAnimationFrame(fit));
    ro?.observe(el);
    return () => {
      ro?.disconnect();
      cancelAnimationFrame(raf.current);
      raf.current = 0;
    };
  }, [shapes]);

  useEffect(() => {
    if (shapes) wake({ fills: true, top: true });
  }, [shapes, r, view, choice?.id]);
  useEffect(() => {
    if (shapes) wake({ top: true });
  }, [hover, picked, st]);

  /** The outline county under a point of the box (CSS pixels), or -1. */
  const hit = (px, py) => {
    const g = geo.current;
    if (!shapes || !g.w) return -1;
    const x = (px - g.ox) / g.s;
    const y = (py - g.oy) / g.s;
    if (x < 0 || y < 0 || x >= shapes.W || y >= shapes.H) return -1;
    const cell = shapes.grid[Math.floor(y / CELL) * shapes.cols + Math.floor(x / CELL)] || [];
    const ctx = top.current.getContext("2d");
    ctx.save();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    let found = -1;
    for (const i of cell) {
      if (ctx.isPointInPath(shapes.paths[i], x, y, "evenodd")) {
        found = i;
        break;
      }
    }
    ctx.restore();
    return found;
  };
  return { hit };
}

/* ------------------------------------------------------------------ pieces */

/** The view buttons. Before the reply (or without a model) they keep their place, hidden and
 *  inert, so the map below never moves when they appear. */
function Views({ value, onChange, hasPast, off }) {
  const ids = ["p50", "type", ...(hasPast ? ["past_error"] : []), "holdout"];
  return html`<div class=${off ? "ca-views is-off" : "ca-views"} role="group" aria-label=${ATLAS.viewsLabel}
      aria-hidden=${off ? "true" : undefined} inert=${off || undefined}>
    ${ids.map(
      (id) => html`<button type="button" class="ca-view" data-view=${id} aria-pressed=${value === id ? "true" : "false"}
        onClick=${() => onChange(id)}>${ATLAS.views[id]}</button>`,
    )}
  </div>`;
}

function Legend({ rows, plain }) {
  return html`<ul class="ca-legend" data-testid="ca-legend">
    ${rows.map((x) => html`<li><span class=${`ca-sw is-${x.cls}`} aria-hidden="true"></span>${x.label}</li>`)}
    ${!plain && html`<li><span class="ca-sw is-none" aria-hidden="true"></span>${ATLAS.noData}</li>`}
  </ul>`;
}

/** What the panel says about one outline county (`i`), from the reply. */
function CountyFacts({ r, shapes, i, onBack }) {
  const fips = shapes.fips[i];
  const where = `${shapes.names[i]}, ${shapes.abbr[i]}`;
  const j = r?.row.get(fips);
  if (!r || j === undefined) {
    const k = r?.left.get(fips);
    const why = k !== undefined ? r.m.left_out.reasons?.[r.m.left_out.reason[k]] : "";
    return html`<div class="ca-facts" data-fips=${fips} data-testid="ca-county">
      <p class="ca-where">${where}</p>
      ${r && html`<p class="ca-none-line"><span class="ca-tag">${ATLAS.noResult}</span> ${why || ATLAS.notInModel}</p>`}
    </div>`;
  }
  const c = r.c;
  const meta = r.m.counties_meta || {};
  const thin = c.thin[j] === 1;
  return html`<div class="ca-facts" data-fips=${fips} data-testid="ca-county">
    <p class="ca-where">${where}${thin && html` <span class="ca-tag">${ATLAS.thin}</span>`}</p>
    <dl class="ca-dl">
      <div class="ca-big">
        <dt>${ATLAS.middle(yearsOf(r.m))}</dt>
        <dd><span class="ca-num" data-testid="ca-p50">${rate(c.p50[j])}</span><span class="visually-hidden">${ATLAS.sayRange}</span><span
          class="ca-range" data-testid="ca-range">${rate(c.p10[j])} to ${rate(c.p90[j])}</span></dd>
        <dd class="ca-unit">${r.m.unit_short || ""}</dd>
      </div>
      <div><dt>${ATLAS.last}</dt><dd data-testid="ca-rate5">${rate(c.rate_5y[j])}</dd></div>
      <div><dt>${ATLAS.shipped}</dt><dd data-testid="ca-shipped">${rate(c.shipped_rule[j])}</dd></div>
      <div><dt>${ATLAS.type}</dt><dd>${r.m.types?.names?.[c.type[j]] ?? "—"}</dd></div>
      ${r.hasPast &&
      html`<div><dt>${ATLAS.miss}</dt><dd>${pct(c.past_error[j])}${Array.isArray(c.past_covered) && Number.isFinite(meta.past_windows)
        ? html`<span class="ca-quiet">, ${ATLAS.caught(c.past_covered[j], meta.past_windows)}</span>`
        : ""}</dd></div>`}
    </dl>
    ${thin && meta.thin_text && html`<p class="ca-note" data-testid="ca-thin-note">${meta.thin_text}</p>`}
    ${onBack && html`<button type="button" class="intro-pill ca-back" onClick=${onBack}>${ATLAS.back}</button>`}
  </div>`;
}

function HoldoutFacts({ r, choice, choices, onChoice }) {
  const named = r.m.named_model;
  const s = choiceScores(r, choice);
  const base = choiceScores(r, choice, "shipped_rule");
  const first = r.m.first_registered?.label;
  const label = Object.fromEntries((r.m.models || []).map((x) => [x.id, x.label]));
  const line = (row, model, own) => html`<tr data-model=${model}>
    <th scope="row">${label[model] || model}</th>
    <td class="is-num"><span data-testid=${own ? "ca-coverage" : undefined}>${pct(row.coverage)}</span><span class="visually-hidden">, </span><span
      class="ca-quiet ca-block">${ATLAS.holdCaught(row.covered, row.windows)}</span></td>
    <td>${row.band || "—"}</td>
    <td class="is-num" data-testid=${own ? "ca-miss" : undefined}>${pct(row.typical_miss)}</td>
  </tr>`;
  return html`<div class="ca-facts" data-testid="ca-holdout">
    <label class="ca-select">
      <span>${ATLAS.heldOut}</span>
      <select value=${choice?.id || ""} onChange=${(e) => onChoice(e.currentTarget.value)}>
        ${choices.map((c) => html`<option value=${c.id}>${c.label}</option>`)}
      </select>
    </label>
    ${s
      ? html`<table class="ca-hold" data-testid="ca-hold-rows">
            <caption class="visually-hidden">${choice?.label || ""}</caption>
            <thead><tr>
              <th scope="col">${ATLAS.holdModel}</th>
              <th scope="col" class="is-num">${ATLAS.holdRange}</th>
              <th scope="col">${ATLAS.holdBand}</th>
              <th scope="col" class="is-num">${ATLAS.holdMiss}</th>
            </tr></thead>
            <tbody>
              ${line(s, named, true)}
              ${base && line(base, "shipped_rule", false)}
            </tbody>
          </table>
          <p class="ca-note">${[
            Number.isFinite(s.coverage_first) ? `${first}: ${pct(s.coverage_first)}.` : "",
            Number.isFinite(s.independent) ? `${ATLAS.holdIndep(s.independent)}.` : "",
          ]
            .filter(Boolean)
            .map((x) => x.replace(/^./, (c) => c.toUpperCase()))
            .join(" ")}</p>
          ${r.m.scores?.band_text && html`<p class="ca-note" data-testid="ca-band">${r.m.scores.band_text}</p>`}
`
      : html`<p class="ca-quiet">—</p>`}
    <p class="ca-note">${choice?.note || r.m.holdout_note || ""}</p>
  </div>`;
}

function CountyTable({ r, shapes, st, onPick }) {
  const states = r.st.code.map((code, i) => ({ code, name: r.st.name[i], i })).sort((a, b) => a.name.localeCompare(b.name));
  const [state, setState] = useState(r.st.code.includes(st) ? st : states[0]?.code || "");
  const [sort, setSort] = useState({ key: "p50", down: true });
  const si = r.st.code.indexOf(state);
  const rows = [];
  r.c.fips.forEach((f, j) => {
    if (r.c.state[j] === si) rows.push(j);
  });
  const val = (j, key) => (key === "type" ? r.m.types?.names?.[r.c.type[j]] ?? "" : r.c[key][j]);
  rows.sort((a, b) => {
    const x = val(a, sort.key);
    const y = val(b, sort.key);
    const o = typeof x === "string" ? x.localeCompare(y) : (x ?? -Infinity) - (y ?? -Infinity);
    return sort.down ? -o : o;
  });
  const by = (key) => setSort((s) => ({ key, down: s.key === key ? !s.down : key !== "name" && key !== "type" }));
  return html`<div class="ca-table-box" data-testid="ca-table">
    <label class="ca-select">
      <span>${ATLAS.tableState}</span>
      <select value=${state} onChange=${(e) => setState(e.currentTarget.value)}>
        ${states.map((s) => html`<option value=${s.code}>${s.name}</option>`)}
      </select>
    </label>
    ${rows.length === 0
      ? html`<p class="ca-quiet">${ATLAS.tableEmpty}</p>`
      : html`<div class="ca-table-wrap">
          <table class="ca-table">
            <caption class="ca-caption">${`${ATLAS.middle(yearsOf(r.m))}, ${r.m.unit_short || ""}`}</caption>
            <thead><tr>
              ${COLUMNS.map(
                ([key, label, num]) => html`<th scope="col" class=${num ? "is-num" : ""}
                    aria-sort=${sort.key === key ? (sort.down ? "descending" : "ascending") : "none"}>
                  <button type="button" class="ca-sort" onClick=${() => by(key)}>${label}</button></th>`,
              )}
            </tr></thead>
            <tbody>
              ${rows.map((j) => {
                const i = shapes.index.get(r.c.fips[j]);
                return html`<tr key=${r.c.fips[j]} data-fips=${r.c.fips[j]}>
                  <th scope="row">${i === undefined
                    ? r.c.name[j]
                    : html`<button type="button" class="ca-row-pick" aria-label=${ATLAS.showOnMap(r.c.name[j])}
                        onClick=${() => onPick(i)}>${r.c.name[j]}</button>`}${r.c.thin[j] === 1 ? html` <span class="ca-tag">${ATLAS.thin}</span>` : ""}</th>
                  <td class="is-num">${rate(r.c.p50[j])}</td>
                  <td class="is-num">${rate(r.c.p10[j])}</td>
                  <td class="is-num">${rate(r.c.p90[j])}</td>
                  <td class="is-num">${rate(r.c.rate_5y[j])}</td>
                  <td class="is-num">${rate(r.c.shipped_rule[j])}</td>
                  <td>${val(j, "type")}</td>
                </tr>`;
              })}
            </tbody>
          </table>
        </div>`}
    ${rows.some((j) => r.c.thin[j] === 1) && r.m.counties_meta?.thin_text &&
    html`<p class="ca-quiet" data-testid="ca-thin-note">${r.m.counties_meta.thin_text}</p>`}
  </div>`;
}

/* ------------------------------------------------------------------ the section */

/** Start loading when the section comes within about a screen of view, or on the first focus. */
function useNear(ref) {
  const [near, setNear] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el || near) return undefined;
    if (typeof IntersectionObserver === "undefined") {
      setNear(true);
      return undefined;
    }
    const io = new IntersectionObserver((e) => e.some((x) => x.isIntersecting) && setNear(true), { rootMargin: "100% 0px" });
    io.observe(el);
    // A keyboard reader may reach the atlas long before it is near the screen (a narrow
    // window, or a zoomed one): the first focus anywhere on the page starts the load.
    const onFocus = () => setNear(true);
    document.addEventListener("focusin", onFocus);
    return () => {
      io.disconnect();
      document.removeEventListener("focusin", onFocus);
    };
  }, [near]);
  return near;
}

/**
 * After "How this was tested" opens the Method & data screen, bring its county model card into
 * view and put focus on its heading (as the screen's own contents list does). The cards above
 * it load on their own, so the card is brought back into view a few times while they settle.
 */
function focusCardOnArrival() {
  const end = performance.now() + 6000;
  let done = 0;
  const tick = () => {
    const el = document.getElementById("county-model");
    const h = el?.querySelector("h2");
    if (h && el.getBoundingClientRect().height > 0) {
      const b = h.getBoundingClientRect();
      if (done === 0 || (document.activeElement === h && (b.top < 0 || b.bottom > innerHeight))) {
        el.scrollIntoView({ block: "start", behavior: "auto" });
        h.setAttribute("tabindex", "-1");
        h.focus({ preventScroll: true });
      }
      done += 1;
      if (done > 12 || document.activeElement !== h) return;
    }
    if (performance.now() < end) setTimeout(tick, 150);
  };
  setTimeout(tick, 0);
}

export function CountyAtlas({ st = "", known = true, simple = false } = {}) {
  const root = useRef(null);
  const box = useRef(null);
  const fills = [useRef(null), useRef(null)];
  const top = useRef(null);
  const near = useNear(root);
  const reply = useJson(near && known ? "county-model" : "", () => countyModel());
  const [shapes, setShapes] = useState(null);
  const [shapeError, setShapeError] = useState("");
  const [view, setView] = useState("p50");
  const [choiceId, setChoiceId] = useState("");
  const [hover, setHover] = useState(-1);
  const [picked, setPicked] = useState(-1);
  const [table, setTable] = useState(false);
  const [fromTable, setFromTable] = useState("");
  const body = useRef(null);
  const panel = useRef(null);
  const tableBox = useRef(null);
  const coarse = typeof matchMedia === "function" && matchMedia("(pointer: coarse)").matches;

  useEffect(() => {
    if (!near) return;
    loadShapes()
      .then(setShapes)
      .catch((e) => setShapeError(String(e?.message || e)));
  }, [near]);

  const status = reply.data?.status;
  const r = readModel(reply.data);
  const choices = holdoutChoices(r);
  const choice = choices.find((c) => c.id === choiceId) || choices[0] || null;
  const shownView = r ? (view === "past_error" && !r.hasPast ? "p50" : view) : "plain";
  const { hit } = useMapCanvas({ box, fills, top, shapes, r, view: shownView, choice, hover, picked, st });

  const at = (e) => {
    const b = box.current.getBoundingClientRect();
    return hit(e.clientX - b.left, e.clientY - b.top);
  };
  const onMove = (e) => {
    if (e.pointerType === "touch") return;
    const i = at(e);
    if (i !== hover) setHover(i);
  };
  const onClick = (e) => {
    const i = at(e);
    setPicked(i === picked ? -1 : i);
    setFromTable("");
  };
  /** "Show … on the map": the map and the panel come into view, and focus moves to the panel
   *  (which offers a way back to the table row). */
  const pickFromTable = (i) => {
    setPicked(i);
    setHover(-1);
    setFromTable(shapes?.fips[i] || "");
    if (shownView === "holdout") setView("p50");
    setTimeout(() => {
      body.current?.scrollIntoView({ behavior: "auto", block: "start" });
      panel.current?.focus({ preventScroll: true });
    }, 0);
  };
  const backToTable = () => {
    const f = fromTable;
    setFromTable("");
    const b = document.querySelector(`#ca-table tr[data-fips="${f}"] .ca-row-pick`);
    b?.scrollIntoView({ behavior: "auto", block: "center" });
    b?.focus({ preventScroll: true });
  };
  const toggleTable = () => setTable((t) => !t);
  // An opened table is brought into view (it sits under the map, often below the fold).
  useEffect(() => {
    if (!table) return;
    tableBox.current?.scrollIntoView({ behavior: reducedMotion() ? "auto" : "smooth", block: "nearest" });
  }, [table, Boolean(r && shapes)]);

  const shown = hover >= 0 ? hover : picked;
  const busy = !shapes || (known && near && reply.loading);
  const failed = shapeError || (reply.error && !reply.data);
  const ready = Boolean(shapes) && !busy;
  const statusText = failed ? ATLAS.failed : busy ? ATLAS.loading : status === "ok" ? "" : ATLAS.notBuilt;
  const label = r && !busy
    ? `Map of ${r.c.fips.length.toLocaleString("en-US")} counties shaded by ${ATLAS.views[shownView]?.toLowerCase() || ""}. The county table lists the same values.`
    : statusText || ATLAS.notBuilt;
  // The view buttons and the table button are there (and reachable by Tab) from the start;
  // they hide only when the reply says there is no model, keeping their place.
  const off = Boolean(failed) || (Boolean(reply.data) && status !== "ok");
  const named = r?.m.named_model;
  const verdict = [r?.m.scores?.verdicts?.[named]?.text, r?.m.scores?.sentences?.[0]].filter(Boolean);
  const testedHref = hrefFor("method", "", st ? { ...scenario.value, state: st } : scenario.value);
  const openTested = (e) => {
    if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    // The county model card is part of the Methods screen's full detail: open it wide.
    setPanelWide(true);
    focusCardOnArrival();
  };
  const about = html`<div class="ca-verdict" data-testid="ca-verdict">${verdict.map((t) => html`<p>${t}</p>`)}</div>
    <a class="ca-tested" href=${testedHref} onClick=${openTested}>${ATLAS.tested}</a>`;
  const views = html`<${Views} value=${shownView} onChange=${setView} hasPast=${r ? r.hasPast : true} off=${off} />`;
  const tableBtn = !off &&
    html`<button type="button" class="intro-pill ca-table-btn" aria-expanded=${table ? "true" : "false"}
        aria-controls="ca-table" onClick=${toggleTable}>${table ? ATLAS.tableHide : ATLAS.table}</button>`;

  return html`<section class="intro-section ca" aria-labelledby="ca-title" ref=${root} data-testid="county-atlas"
      data-status=${ready ? status || "error" : "loading"} data-view=${shownView}>
    <div class="ca-head intro-reveal">
      <div class="ca-copy">
        <h2 class="intro-h2" id="ca-title">${ATLAS.title}</h2>
        <p class="intro-p">${ATLAS.lede}</p>
        ${!simple && about}
      </div>
      ${!simple && views}
    </div>
    <div class="ca-body intro-reveal" ref=${body}>
      <div class="ca-map-card">
        <div class="ca-map" ref=${box} role="img" aria-label=${label} data-testid="ca-map"
            onPointerMove=${onMove} onPointerLeave=${() => setHover(-1)} onClick=${onClick}>
          <canvas class="ca-canvas" ref=${fills[0]} aria-hidden="true"></canvas>
          <canvas class="ca-canvas" ref=${fills[1]} aria-hidden="true"></canvas>
          <canvas class="ca-canvas ca-top" ref=${top} aria-hidden="true"></canvas>
        </div>
        <div class="ca-foot">
          <${Legend} rows=${legendOf(r, shownView, choice)} plain=${!r} />
        </div>
        <div class="ca-actions">
          ${tableBtn}
          ${r?.m.badge && html`<p class="ca-badge">${r.m.badge}</p>`}
          ${r?.m.edition?.synthetic && html`<p class="ca-tag is-warn" data-testid="ca-synthetic">${ATLAS.synthetic}</p>`}
        </div>
      </div>
      <div class="ca-panel" ref=${panel} tabindex="-1">
        <div class="ca-panel-main" aria-live="polite">
          ${statusText
            ? html`<p class="ca-status" role="status" data-testid="ca-status">${statusText}</p>`
            : shownView === "holdout"
              ? html`<${HoldoutFacts} r=${r} choice=${choice} choices=${choices} onChoice=${setChoiceId} />`
              : shown >= 0 && shapes
                ? html`<${CountyFacts} r=${r} shapes=${shapes} i=${shown}
                    onBack=${fromTable && table && shown === picked && shapes.fips[shown] === fromTable ? backToTable : null} />`
                : html`<p class="ca-status">${coarse ? ATLAS.pickTouch : ATLAS.pick}</p>`}
        </div>
      </div>
    </div>
    ${simple && html`<details class="ca-more intro-reveal" data-testid="ca-more">
      <summary class="ca-more-sum">${ATLAS.more}</summary>
      <div class="ca-more-in">${views}${about}</div>
    </details>`}
    <div id="ca-table" ref=${tableBox} hidden=${!table}>
      ${table &&
      (r && shapes
        ? html`<${CountyTable} r=${r} shapes=${shapes} st=${st} onPick=${pickFromTable} />`
        : html`<p class="ca-status">${statusText || ATLAS.loading}</p>`)}
    </div>
  </section>`;
}
