/**
 * The map's hover card as a circle: the "hover ring".
 *
 * Pointing at a county (or at its row in a list) shows a round card beside the pointer. Inside,
 * kept simple for any reader: the place's name, ONE number in large type (the most important
 * one) and one plain line saying what that number is:
 *
 *   No reform on      the homes expected there under current law over the period
 *                     ("2,030" / "homes expected in 2027–2031 under current law").
 *   Reform(s) on      the homes the reform adds there ("85" / "homes added by this reform in
 *                     2027–2031"), whatever the map shades (% of baseline, per 1,000 homes or
 *                     homes added); the ring keeps the map's colours for the county.
 *   Other views       evidence coverage, a policy dial level, a year of the Projection layer
 *                     and a funnel stage (ui/map-funnel.js) each show their one value the same way.
 *   Special cases     "Not measured" and "No permit records" are the large words, with one
 *                     plain line; a county with a figure that also has no permit records gets
 *                     a small note under the line.
 *
 * The period is read from the record's own name ("... 2027-2031, county ..."). The likely
 * range, the class words and the stage list stay in the county panel, the lists and the
 * keyboard announcement (`ringSentence`); the circle shows the one value only.
 * Around the edge, the ring is a small gauge drawn from the same reply the map uses:
 *
 *   Reform on, "% of baseline" (the default)   the county's added homes as a share of its own
 *       baseline (middle, P50) on the three verdict classes of the Assumption Ledger (the map
 *       reply's `thresholds`: "Little effect" / "Adds some" / "Adds a lot"), one third of the
 *       ring each, with a tick at each break; a thin inner arc spans its P10 to P90. The last
 *       third runs from the top break to the highest P90 of any county in the reply.
 *   Reform on, "per 1,000 homes" or "homes added"   the map's four classes for that measure
 *       (the reply carries only their labels, no breaks): the parts up to the county's class
 *       are filled.
 *   Evidence coverage   one part per check; the checks the county meets are filled.
 *   No reform on   the county's rank by baseline homes (the reply's ranking: "12th of 67"),
 *       filled from the bottom of the list up.
 *   Year by year (2027-2031)   one part per year, each in that year's map colour for the
 *       county; the years up to the one shown are filled. A past year: the place of the year
 *       on the time line. Model A vs Model B: the share of paired draws where A adds more,
 *       with a tick at one half.
 *   A policy dial level   the county's place on the map's own light-to-dark scale for the
 *       dial (square-root spaced, as the map fills it), with a tick at the benchmark setting.
 *   Not measured, or no baseline to compare   no ring: a dashed grey track.
 *
 * Nothing here makes a number: the printed values are the engine's text (`shown`), and the
 * ring's positions are the reply's own values placed on these scales. Colours are the map's
 * class tokens (ui/map.js `CLASS_COLOURS`, `MEASURE_COLOURS`, `MAP_COLOURS`).
 *
 * Motion: the digits of the number rise into place and the ring sweeps from empty to its value
 * when the card opens (about 300 ms, ease-out), and the ring morphs from one county's value to
 * the next while the pointer moves between counties;
 * the card glides after the pointer (transform only, in animation frames). With reduced motion
 * everything lands at once.
 *
 * Placement (wide screens): the circle sits beside the pointer, 14 px off it. It tries the
 * right, then the left, then the diagonals, then above and below, and takes the first place
 * that keeps it on screen, clear of the panels, the legend, the camera row, the time bar, the
 * chat and the top bar, and off the county's middle point (`data-county-points` of the map
 * canvas). The side it last used is tried first, so it does not jump while the pointer moves.
 * A row in a list places it by the county's middle, as before. On a phone (no pointer) it is
 * a slim card docked under the top bar with a small ring at its left and the same three lines
 * beside it, and it hides while the sheet is pulled up.
 *
 * The card is drawing only (`aria-hidden`), as before: screen readers get the county from the
 * list rows and from the map's keyboard steps, which now also say the ring's meaning in words
 * (`ringSentence`, used by ui/shell.js). All the card's words are real text.
 *
 *   HoverRing    the county card (ui/shell.js mounts it over the map)
 *   RingCard     the round card itself, for any face: ui/context-layer.js (sunny yard) and
 *                ui/districts-layer.js (districts) use it too
 *   ColumnRing   the same card on the 3D columns (ui/columns.js), placed at the column's top
 *   ringSentence the ring's meaning in words for a county, for the keyboard announcement
 */
import "../../css/hover-ring.css";
import { effect, useSignal } from "@preact/signals";
import { html, useEffect, useLayoutEffect, useRef, useState } from "../lib/html.js";
import { plain } from "../lib/format.js";
import { funnelFace, funnelHover } from "./map-funnel.js";
import { reducedMotion } from "./motion.js";
import { hoveredCounty, hoverPoint } from "./panel.js";
import { route, storyOpen, tourOpen } from "../state/store.js";
import { CLASS_COLOURS, MAP_COLOURS, mapInsets, MEASURE_COLOURS } from "./map.js";
import { dialView, view3d } from "./map-state.js";
import { cellOf, kindOf, nameOf, pairOf, pairWords, yearOf } from "./projection.js";
import { yearCell } from "./years.js";

/* ------------------------------------------------------------------ geometry */

/** The drawing's box (the card is this many pixels across on a wide screen). */
const SIZE = 210;
const C = SIZE / 2;
/** The ring's middle radius, and the inner arc (the likely range). */
const R_RING = 96;
const R_BAND = 86;
/** The ring starts at the lower left and runs clockwise to the lower right (an open gauge). */
const A0 = -135;
const SWEEP = 270;
/** The gap between two parts of the ring, in degrees. */
const GAP_DEG = 2.4;
/** The sweep on opening and the morph between counties, in ms. */
const OPEN_MS = 300;
const MORPH_MS = 300;

const clamp01 = (v) => Math.min(1, Math.max(0, Number.isFinite(v) ? v : 0));

function polar(r, deg) {
  const a = (deg * Math.PI) / 180;
  return [C + r * Math.sin(a), C - r * Math.cos(a)];
}

/** An SVG arc along the gauge from share `t0` to `t1` of the sweep, at radius `r`. */
function arc(r, t0, t1) {
  const a0 = A0 + t0 * SWEEP;
  const a1 = A0 + Math.max(t1, t0 + 0.0005) * SWEEP;
  const [x0, y0] = polar(r, a0);
  const [x1, y1] = polar(r, a1);
  return `M${x0.toFixed(2)} ${y0.toFixed(2)}A${r} ${r} 0 ${a1 - a0 > 180 ? 1 : 0} 1 ${x1.toFixed(2)} ${y1.toFixed(2)}`;
}

/** A part's drawn span: its share of the sweep less half a gap at each inner edge. */
function span(z, i, n) {
  const g = n > 1 ? GAP_DEG / 2 / SWEEP : 0;
  return [z.t0 + (i > 0 ? g : 0), z.t1 - (i < n - 1 ? g : 0)];
}

/** A colour token ("--seq-4") as a class name ("c-seq-4"): the colour is set in CSS. */
const tone = (token) => `c-${String(token || "--no-data").replace(/^--/, "")}`;

/** `n` equal parts. */
const parts = (n, make) => Array.from({ length: n }, (_, i) => ({ t0: i / n, t1: (i + 1) / n, ...make(i) }));

/** The light fills that get a dark rim (as the map's light fills get a dark edge). */
const LIGHT = new Set(["--seq-1", "--seq-2", "--seq-3", "--div-3"]);

/** A ring with no value: a dashed grey track. */
const EMPTY = { kind: "empty", zones: [{ t0: 0, t1: 1, colour: "--no-data" }] };

/* ------------------------------------------------------------------ text helpers */

/**
 * The engine's text split into its number and the rest ("2,030 units" -> "2,030", "units";
 * "1,240 (562 to 1,500)" -> "1,240", "(562 to 1,500)"). Text that does not start with a number
 * comes back whole as a word. Nothing is rounded or changed.
 */
export function splitNum(text) {
  const s = String(text ?? "").trim();
  const m = s.match(/^([−+-]?[\d][\d,]*(?:\.\d+)?%?)(?:\s+(.*))?$/);
  if (!m) return { num: s || "—", rest: "", word: true };
  return { num: m[1], rest: m[2] || "", word: false };
}

/**
 * The period a record covers, from its own name ("baseline permitted units 2027-2031, county
 * 42001" -> "2027–2031"), or "" when the name gives none.
 */
export function periodOf(rec) {
  const m = String(rec?.name || "").match(/\b(\d{4})\s*[-–]\s*(\d{4})\b/);
  return m ? `${m[1]}–${m[2]}` : "";
}

/** " in 2027–2031", or "" with no period. */
const inPeriod = (period) => (period ? ` in ${period}` : "");

/**
 * The one plain line under the number: what the number is. `n` is the count of reforms on
 * (0: current law), `period` the record's period.
 */
export function plainLine(n, period = "") {
  if (!n) return `homes expected${inPeriod(period)} under current law`;
  return `homes added by ${n === 1 ? "this reform" : "these reforms"}${inPeriod(period)}`;
}

/** The small note a county with no permit records keeps under the line (the reply's own words). */
const recordsNote = (row) => (row?.no_records?.text ? { text: row.no_records.text, testid: "hover-no-records" } : null);

/* ------------------------------------------------------------------ the rings */

/** The highest P90 of the share of baseline in a reply (where the last third ends). */
const tops = new WeakMap();
function topChange(map) {
  if (!map || typeof map !== "object") return 0;
  if (!tops.has(map)) {
    const v = (map.counties || []).map((c) => c.change?.p90).filter(Number.isFinite);
    tops.set(map, v.length ? Math.max(...v) : 0);
  }
  return tops.get(map);
}

/** The verdict breaks of the Assumption Ledger, as the map reply carries them ([some, a lot]). */
function breaksOf(map) {
  const th = map?.thresholds || {};
  const lo = Number(th["explain.verdict_some_pct"]);
  const hi = Number(th["explain.verdict_a_lot_pct"]);
  return lo > 0 && hi > lo ? [lo, hi] : null;
}

const VERDICT = ["little", "some", "a_lot"];

/** A share of baseline (%) placed on the three-class gauge: one third of the ring per class. */
function onVerdict(x, lo, hi, cap) {
  if (!Number.isFinite(x) || x <= 0) return 0;
  if (x < lo) return x / lo / 3;
  if (x < hi) return 1 / 3 + (x - lo) / (hi - lo) / 3;
  return 2 / 3 + (cap > hi ? clamp01((x - hi) / (cap - hi)) : 1) / 3;
}

/** The parts of a class scale, filled up to and with the county's class (`cls`). */
function classSteps(classes, cls, colours) {
  const list = (classes || []).filter((c) => colours[c.id] && c.id !== "no_base");
  const at = list.findIndex((c) => c.id === cls);
  if (!list.length || at < 0) return null;
  return {
    kind: "steps",
    zones: parts(list.length, (i) => ({ colour: colours[list[i].id], fill: i <= at ? 1 : 0 })),
    at,
    of: list.length,
    label: list[at].label || list[at].word || "",
  };
}

/** The share-of-baseline gauge of a county (reform on, the map's default measure). */
function verdictRing(row, map) {
  const br = breaksOf(map);
  const v = row.change;
  if (!br || !v || !Number.isFinite(v.p50)) return null;
  const [lo, hi] = br;
  const cap = Math.max(hi, topChange(map));
  const at = (x) => onVerdict(x, lo, hi, cap);
  return {
    kind: "gauge",
    zones: parts(3, (i) => ({ colour: CLASS_COLOURS[VERDICT[i]] })),
    t: at(v.p50),
    band: Number.isFinite(v.p10) && Number.isFinite(v.p90) ? [at(Math.min(v.p10, v.p90)), at(Math.max(v.p10, v.p90))] : null,
    ticks: [1 / 3, 2 / 3],
  };
}

/* ------------------------------------------------------------------ faces */

/**
 * What a county's card shows: {name, big, word, line, note, ring, said}: the place, one number
 * (or a word), one plain line saying what it is, and (rarely) a small note. `said` is the
 * ring's meaning in words for the keyboard announcement.
 */
export function countyFace(row, map, measure = "change", proj = null, dv = null) {
  if (!row || !map) return null;
  if (dv) return dialFace(row, dv);
  if (proj?.status === "ok") {
    const f = projFace(row, proj);
    if (f) return f;
  }
  const any = map.reforms?.length || 0;
  if (measure === "coverage" && row.coverage) return coverageFace(row);
  const n = any ? row.added : row.baseline;
  const name = row.name;
  const note = recordsNote(row);
  if (any && n?.not_measured) {
    return {
      name,
      big: n.shown?.p50 || "",
      word: true,
      bigId: "hover-not-measured",
      line: `no estimate for ${any === 1 ? "this reform" : "these reforms"} here`,
      note,
      ring: EMPTY,
      said: "No ring: this reform is not measured here.",
    };
  }
  // No permit records and nothing to show: the reply's own words are the large words.
  if (!n?.shown && note) {
    return {
      name,
      big: note.text,
      word: true,
      bigId: note.testid,
      line: "no past permits to estimate from",
      ring: EMPTY,
      said: "No ring: no permit records here.",
    };
  }
  const head = splitNum(n?.shown?.p50);
  const face = {
    name,
    big: n?.shown ? head.num : "—",
    word: n?.shown ? head.word : false,
    line: plainLine(any, periodOf(n)),
    // A county the map reply marks as having no permit records (`no_records`): its own words.
    note,
  };
  if (!any) return { ...face, ...rankRing(row, map) };
  if (measure === "per_1000" || measure === "added") return { ...face, ...measureRing(row, map, measure) };
  // The default: added homes as a share of the county's own baseline, on the verdict classes.
  const word = map.classes?.find((c) => c.id === row.class)?.word || "";
  if (row.no_base) {
    return { ...face, ring: EMPTY, said: "No ring: the county has no baseline to compare with." };
  }
  const ring = verdictRing(row, map);
  const pct = row.change?.shown?.p50;
  const label = map.classes?.find((c) => c.id === row.class)?.label || "";
  if (!ring) {
    const steps = classSteps(map.classes, row.class, CLASS_COLOURS);
    return {
      ...face,
      ring: steps || EMPTY,
      said: steps ? `Ring: the map's class ${word}${label ? ` (${label})` : ""}.` : "",
    };
  }
  return {
    ...face,
    ring,
    said: `Ring: ${pct || "its share"} of its own baseline${word ? `, ${word}${label ? ` (${label})` : ""}` : ""}.`,
  };
}

/** No reform on: the county's rank by baseline homes (the reply's ranking). */
function rankRing(row, map) {
  const list = (map.rankings || []).find((r) => r.id === "baseline");
  const hit = list?.rows?.find((r) => r.fips === row.fips);
  const count = list?.count || list?.rows?.length || 0;
  if (!hit || !Number.isFinite(hit.rank) || !count) return { ring: EMPTY };
  return {
    ring: { kind: "gauge", zones: [{ t0: 0, t1: 1, colour: "--seq-5" }], t: (count - hit.rank + 1) / count, band: null, ticks: [] },
    said: `Ring: ${hit.rank_text || `rank ${hit.rank}`} by baseline homes; the fuller the ring, the higher the rank.`,
  };
}

/** Reform on, per 1,000 homes or homes added: the map's four classes for that measure. */
function measureRing(row, map, measure) {
  const spec = (map.measures || []).find((m) => m.id === measure);
  const cls = row.measure_class?.[measure];
  const steps = spec && classSteps(spec.classes, cls, MEASURE_COLOURS);
  if (!steps) return { ring: EMPTY };
  const unit = measure === "per_1000" ? "per 1,000 homes" : "homes added";
  return {
    ring: steps,
    said: `Ring: the map's class ${steps.label} ${unit}, ${steps.at + 1} of ${steps.of}.`,
  };
}

/** Evidence coverage: one part per check, filled where the check is met. */
function coverageFace(row) {
  const cov = row.coverage;
  const checks = cov.checks || [];
  const met = checks.filter((k) => k.met).length;
  const colour = MEASURE_COLOURS[cov.class] || "--no-data";
  return {
    name: row.name,
    big: cov.word,
    word: true,
    line: checks.length ? `local evidence: ${met} of ${checks.length} checks met` : "local evidence",
    ring: checks.length ? { kind: "steps", zones: parts(checks.length, (i) => ({ colour, fill: checks[i].met ? 1 : 0 })) } : EMPTY,
    said: checks.length ? `Ring: ${met} of ${checks.length} evidence checks met.` : "",
  };
}

/** A policy dial level: the county's place on the map's dial shading, the benchmark ticked. */
function dialFace(row, dv) {
  const v = dv.counties?.[row.fips];
  const ok = v && Number.isFinite(v.p50);
  const k = Number(dv.scale2d) > 0 ? dv.scale2d : 0;
  const at = (x) => (k ? Math.sqrt(clamp01(Math.max(0, x) / k)) : 0);
  const bench = dv.bench?.[row.fips];
  const ticks = bench && Number.isFinite(bench.p50) && k ? [at(bench.p50)] : [];
  return {
    name: row.name,
    big: ok ? plain(v.p50) : "—",
    line: `homes added at ${dv.label} (dial)`,
    lineId: "dial-hover-value",
    ring: ok && k ? { kind: "gauge", zones: [{ t0: 0, t1: 1, colour: "--seq-5" }], t: at(v.p50), band: null, ticks } : EMPTY,
    said: `Ring: where the county sits on the map's light-to-dark scale for this dial level${ticks.length ? "; the tick is the benchmark setting" : ""}.`,
  };
}

/** The Projection layer (Year by year): the year's value, and the years as the ring. */
function projFace(row, p) {
  const fips = row.fips;
  const year = yearOf(p);
  const kind = kindOf(p, year);
  const name = row.name;
  if (kind === "history") {
    const h = (p.history?.counties || []).find((c) => c.fips === fips);
    if (!h) return null;
    const c = yearCell(p.history, h, year);
    const yrs = p.years || [];
    const i = yrs.indexOf(year);
    const first = p.index?.years?.[0];
    // A carried year reads "<range>, middle <p50>": the middle is the number.
    const mid = String(c.units).match(/^(.*), middle (.+)$/);
    const head = splitNum(mid ? mid[2] : c.units);
    const colour = MAP_COLOURS[c.cls] || "--no-data";
    return {
      name,
      big: head.num,
      word: head.word,
      line: `homes permitted in ${year}${mid || c.imputed ? " (estimated)" : ""}`,
      ring: {
        kind: "gauge",
        zones: [{ t0: 0, t1: 1, colour }],
        t: i >= 0 && yrs.length > 1 ? i / (yrs.length - 1) : 0,
        band: null,
        ticks: first && yrs.length > 1 && yrs.indexOf(first) > 0 ? [yrs.indexOf(first) / (yrs.length - 1)] : [],
      },
      said: `Ring: ${year} on the time line from ${yrs[0]} to ${yrs[yrs.length - 1]}${first ? `; the tick is ${first}, where the models start` : ""}.`,
    };
  }
  if (kind === "diff") {
    const pr = pairOf(p);
    const r = pr?.counties?.find((c) => c.fips === fips);
    if (!r) return null;
    const w = pairWords(r);
    const a = nameOf(p, p.set.a);
    const colour = MAP_COLOURS[r.class] || "--div-3";
    if (pr.paired && Number.isFinite(r.share)) {
      return {
        name,
        big: w.share,
        line: `of draws where ${a} adds more here`,
        lineId: "proj-hover-share",
        ring: { kind: "gauge", zones: [{ t0: 0, t1: 1, colour }], t: clamp01(r.share), band: null, ticks: [0.5] },
        said: `Ring: ${a} adds more here in ${w.share} of paired draws; the tick is one half.`,
      };
    }
    const head = splitNum(w.diff_p50);
    return {
      name,
      big: head.num,
      word: head.word,
      line: `difference between the two middles${p.pairs?.span ? `, ${p.pairs.span}` : ""}`,
      ring: EMPTY,
      said: "No ring: this export has no paired draws.",
    };
  }
  const c = cellOf(p, fips, year);
  if (!c) return null;
  const yrs = p.index.years || [];
  const at = yrs.indexOf(year);
  const unit = p.set?.unit;
  const headText = unit === "units" ? c.units : unit === "pct_baseline" ? c.pct : c.rate;
  const head = splitNum(headText);
  // What the number counts: homes (added by the reform, or permitted in all), a share of the
  // baseline, or homes per 1,000 existing homes; for the year, or summed from the first year.
  const what = unit === "units" ? (p.set?.show === "added" ? "homes added" : "homes permitted") : unit === "pct_baseline" ? "of the baseline" : head.rest || "per 1,000 homes";
  const when = p.set?.count === "cum" && yrs[0] && yrs[0] !== year ? `in ${yrs[0]}–${year}` : `in ${year}`;
  return {
    name,
    big: head.num,
    word: head.word,
    line: `${what} ${when}`,
    lineId: "proj-hover-mid",
    note: (p.thin || []).includes(fips) ? { text: "Evidence: Thin" } : null,
    ring: {
      kind: "steps",
      zones: parts(yrs.length, (i) => ({ colour: MAP_COLOURS[cellOf(p, fips, yrs[i])?.cls] || "--no-data", fill: i <= at ? 1 : 0 })),
    },
    said: at >= 0 ? `Ring: ${year}, year ${at + 1} of ${yrs[0]} to ${yrs[yrs.length - 1]}; each part takes that year's map colour.` : "",
  };
}

/* ------------------------------------------------------------------ what the keyboard says */

/** The last map, measure and Projection layer the county card drew with (for the 3D card too). */
const seen = { map: null, measure: "change", proj: null };

/**
 * The ring's meaning in words for a county (ui/shell.js adds it to what the map's keyboard
 * steps say). "" when there is no ring.
 */
export function ringSentence(fips) {
  const row = seen.map?.counties?.find((c) => c.fips === fips);
  const face = row && countyFace(row, seen.map, seen.measure, seen.proj, dialView.peek());
  return face?.said ? `${face.said} ` : "";
}

/* ------------------------------------------------------------------ placement */

/** What the ring keeps clear of: the panels and every floating control over the map. */
const OBSTACLES = [
  '[data-zone="left"]',
  '[data-zone="right"]',
  '[data-zone="legend"]',
  '[data-zone="camera"]',
  '[data-zone="timebar"]',
  '[data-zone="chat"]',
  '[data-zone="nav"]',
  ".hud-top > *",
  ".dial-map-chip",
].join(", ");
/** The gap between the pointer and the ring, and the margin kept from screen edges and panels. */
const NEAR = 14;
const MARGIN = 10;
/** Where to try the ring, as screen angles (0 = right of the pointer, 90 = below). */
const ANGLES = [0, 180, -40, 40, -140, 140, 90, -90, -20, 20, -160, 160, -65, 65, -115, 115];

/** The county middles the map canvas publishes (map pixels, as `hoverPoint`), parsed once per change. */
const middles = { raw: "", pts: {} };
function countyMiddle(fips) {
  const canvas = document.querySelector(".map-area:not(.is-compact) .map-canvas");
  if (!canvas || !fips) return null;
  const raw = canvas.dataset.countyPoints || "";
  if (raw !== middles.raw) {
    middles.raw = raw;
    try {
      middles.pts = raw ? JSON.parse(raw) : {};
    } catch {
      middles.pts = {};
    }
  }
  const p = middles.pts[fips];
  return p ? { x: p[0], y: p[1] } : null;
}

/** The middle of the county pointed at, in map pixels (or null). */
function hoveredMiddle() {
  return countyMiddle(hoveredCounty.peek());
}

function measureFrame(el) {
  const parent = (el.offsetParent || document.documentElement).getBoundingClientRect();
  const area = document.querySelector(".map-area:not(.is-compact)")?.getBoundingClientRect() || { left: 0, top: 0 };
  const rects = [...document.querySelectorAll(OBSTACLES)]
    .filter((n) => !n.closest(".hover-ring"))
    .map((n) => n.getBoundingClientRect())
    .filter((r) => r.width > 1 && r.height > 1);
  const ins = mapInsets.peek();
  return { parent, area, rects, ins, W: window.innerWidth, H: window.innerHeight, at: performance.now(), r: (el.offsetWidth || SIZE) / 2 };
}

/** On a phone, where the docked card's top goes: under the top bar and the notes at the top. */
function phoneTop(el) {
  const parent = (el.offsetParent || document.documentElement).getBoundingClientRect();
  const over = [...document.querySelectorAll('[data-zone="nav"], .hud-top > *')]
    .map((n) => n.getBoundingClientRect())
    .filter((r) => r.width > 1 && r.height > 1 && r.top < window.innerHeight / 2);
  const bottom = over.length ? Math.max(...over.map((r) => r.bottom)) : 62;
  return Math.round(bottom - parent.top + 8);
}

/** How badly a circle at (x, y) fits: pixels off screen plus pixels over a panel (0 = fits). */
function misfit(x, y, R, f) {
  let c = Math.max(0, MARGIN - (x - R)) + Math.max(0, x + R - (f.W - MARGIN)) + Math.max(0, MARGIN - (y - R)) + Math.max(0, y + R - (f.H - MARGIN));
  for (const b of f.rects) {
    const dx = Math.max(b.left - MARGIN - x, 0, x - (b.right + MARGIN));
    const dy = Math.max(b.top - MARGIN - y, 0, y - (b.bottom + MARGIN));
    const d = Math.hypot(dx, dy);
    if (d < R) c += R - d;
  }
  return c;
}

/**
 * The ring's middle for pointer P (viewport pixels), keeping clear of the county's middle M.
 * Returns {x, y, side}.
 */
function choose(P, M, f, last) {
  const R = f.r;
  const d = R + NEAR;
  const order = last === null ? ANGLES : [last, ...ANGLES.filter((a) => a !== last)];
  let best = null;
  for (const a of order) {
    const rad = (a * Math.PI) / 180;
    const x = P.x + d * Math.cos(rad);
    const y = P.y + d * Math.sin(rad);
    let score = misfit(x, y, R, f);
    if (M && Math.hypot(x - M.x, y - M.y) < R + 6) score += 500;
    if (score < 0.5) return { x, y, side: a };
    if (!best || score < best.score) best = { x, y, side: a, score };
  }
  // Nowhere fits (a county off screen, a crowded corner): the least bad place, pulled into the
  // map's free area between the panels (`mapInsets`, measured by the shell), else the screen.
  const ins = f.ins;
  const room = (a, b, size) => size - (a || 0) - (b || 0) >= 2 * (R + MARGIN);
  const x0 = ins && room(ins.left, ins.right, f.W) ? ins.left : 0;
  const x1 = ins && room(ins.left, ins.right, f.W) ? f.W - ins.right : f.W;
  const y0 = ins && room(ins.top, ins.bottom, f.H) ? ins.top : 0;
  const y1 = ins && room(ins.top, ins.bottom, f.H) ? f.H - ins.bottom : f.H;
  best.x = Math.min(Math.max(best.x, x0 + MARGIN + R), Math.max(x0 + MARGIN + R, x1 - MARGIN - R));
  best.y = Math.min(Math.max(best.y, y0 + MARGIN + R), Math.max(y0 + MARGIN + R, y1 - MARGIN - R));
  return best;
}

/**
 * Place the card by its point: `src` is a signal of {x, y} in map-area pixels (`space` "map",
 * the 2D map) or in viewport pixels ("view", the 3D column tops); `on` says the card shows;
 * `middleOf()` gives the point to keep clear, in the same pixels as `src` (or null). Transform only, in animation
 * frames, trailing the pointer by about a tenth of a second. Returns a signal of the placement
 * classes ("is-at", "from-map", "is-docked") for the card's class.
 */
export function useRingPlace(ref, src, on, space = "map", middleOf = null) {
  const place = useSignal("is-docked");
  const api = useRef(null);
  useEffect(() => {
    const el = ref.current;
    if (!el) return undefined;
    const phone = window.matchMedia("(max-width: 767px)");
    let frame = null;
    let raf = 0;
    let x = null;
    let y = null;
    let tx = 0;
    let ty = 0;
    let last = 0;
    let side = null;
    const forget = () => {
      frame = null;
    };
    window.addEventListener("resize", forget);
    const tick = (now) => {
      raf = 0;
      const dt = Math.min(64, Math.max(0, last ? now - last : 16));
      last = now;
      const k = reducedMotion() || x === null ? 1 : 1 - Math.exp(-dt / 30);
      x = x === null ? tx : x + (tx - x) * k;
      y = y === null ? ty : y + (ty - y) * k;
      el.style.transform = `translate3d(${x.toFixed(1)}px, ${y.toFixed(1)}px, 0)`;
      if (Math.abs(tx - x) > 0.3 || Math.abs(ty - y) > 0.3) raf = requestAnimationFrame(tick);
      else last = 0;
    };
    const dock = () => {
      cancelAnimationFrame(raf);
      raf = 0;
      x = null;
      y = null;
      side = null;
      el.classList.remove("is-at", "from-map");
      el.classList.add("is-docked");
      el.style.transform = "";
      el.style.transformOrigin = "";
      // A phone: just under the top bar and the notes under it (the first-visit tour offer).
      el.style.top = phone.matches && el.classList.contains("is-on") ? `${phoneTop(el)}px` : "";
      place.value = "is-docked";
    };
    const run = (fresh) => {
      const at = src.peek();
      const shown = el.classList.contains("is-on");
      if (!at || phone.matches) {
        dock();
        return;
      }
      if (!shown && !fresh) return;
      if (!frame || fresh || performance.now() - frame.at > 400) frame = measureFrame(el);
      const P = space === "view" ? { x: at.x, y: at.y } : { x: frame.area.left + at.x, y: frame.area.top + at.y };
      const m = at.from === "list" || !middleOf ? null : middleOf();
      const M = at.from === "list" ? P : m && (space === "view" ? m : { x: frame.area.left + m.x, y: frame.area.top + m.y });
      const spot = choose(P, M, frame, fresh ? null : side);
      side = spot.side;
      const R = frame.r;
      el.classList.add("is-at");
      el.classList.remove("is-docked");
      el.classList.toggle("from-map", at.from === "map");
      place.value = at.from === "map" ? "is-at from-map" : "is-at";
      el.style.transformOrigin = `${(P.x - (spot.x - R)).toFixed(0)}px ${(P.y - (spot.y - R)).toFixed(0)}px`;
      tx = spot.x - R - frame.parent.left;
      ty = spot.y - R - frame.parent.top;
      // A card that was hidden appears where it belongs; a shown one glides there.
      if (fresh) x = null;
      if (!raf) raf = requestAnimationFrame(tick);
    };
    api.current = run;
    const stop = effect(() => {
      void src.value;
      run(false);
    });
    return () => {
      stop();
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", forget);
      api.current = null;
    };
  }, []);
  // The card just turned on: place it at once, before it paints.
  useLayoutEffect(() => {
    if (on) api.current?.(true);
  }, [on]);
  return place;
}

/* ------------------------------------------------------------------ the ring's motion */

const easeOut = (k) => 1 - (1 - k) ** 3;

/** What the drawing should show for a ring: {t, a, b, fills[]}. */
function targetOf(ring) {
  const zones = ring?.zones || [];
  if (ring?.kind === "gauge") {
    const t = clamp01(ring.t);
    const band = ring.band;
    return { t, a: band ? clamp01(band[0]) : t, b: band ? clamp01(band[1]) : t, fills: zones.map(() => 0) };
  }
  return { t: 0, a: 0, b: 0, fills: zones.map((z) => clamp01(z.fill || 0)) };
}

/** Draw state `s` of `ring` on the SVG's parts. */
function paint(svg, ring, s) {
  const zones = ring?.zones || [];
  const gauge = ring?.kind === "gauge";
  svg.querySelectorAll(".hr-fill, .hr-edge").forEach((el) => {
    const i = Number(el.dataset.i);
    const z = zones[i];
    if (!z) return;
    const f = gauge ? clamp01((s.t - z.t0) / (z.t1 - z.t0 || 1)) : s.fills[i] || 0;
    el.style.strokeDasharray = f > 0.002 ? `${f.toFixed(4)} 1` : "0 1";
  });
  const band = svg.querySelector(".hr-band");
  if (band) {
    const len = Math.max(0, s.b - s.a);
    band.style.strokeDasharray = `${len.toFixed(4)} 2`;
    band.style.strokeDashoffset = (-s.a).toFixed(4);
    band.style.opacity = gauge && ring.band && len > 0.004 ? "1" : "0";
  }
  const knob = svg.querySelector(".hr-knob");
  if (knob) {
    knob.setAttribute("transform", `rotate(${(A0 + s.t * SWEEP).toFixed(2)} ${C} ${C})`);
    knob.style.opacity = gauge ? "1" : "0";
  }
}

/**
 * Sweep the ring in when the card opens and morph it between counties. The drawing's moving
 * parts are set here only (never by the render), so a re-render never resets them.
 */
function useRingMotion(svgRef, ring, on) {
  const st = useRef({ shown: null, layout: "", raf: 0 });
  const layout = ring ? `${ring.kind}|${ring.zones.map((z) => `${z.t0.toFixed(3)}-${z.t1.toFixed(3)}`).join(",")}` : "";
  const target = targetOf(ring);
  const key = `${on}|${layout}|${JSON.stringify(target)}|${(ring?.zones || []).map((z) => z.colour).join(",")}`;
  useLayoutEffect(() => {
    const svg = svgRef.current;
    const s = st.current;
    cancelAnimationFrame(s.raf);
    s.raf = 0;
    if (!svg || !ring || !on) {
      // Hidden: the drawing stays as it is while the card fades; the next opening starts empty.
      if (!on) s.shown = null;
      return undefined;
    }
    const fresh = !s.shown || s.layout !== layout;
    const from = fresh ? { t: 0, a: 0, b: 0, fills: target.fills.map(() => 0) } : s.shown;
    s.layout = layout;
    if (reducedMotion()) {
      s.shown = target;
      paint(svg, ring, target);
      return undefined;
    }
    paint(svg, ring, from);
    const steps = ring.kind === "steps" && fresh;
    const n = target.fills.length || 1;
    const total = steps ? OPEN_MS + 120 : fresh ? OPEN_MS : MORPH_MS;
    const t0 = performance.now();
    const frame = (now) => {
      // (A frame's time can be a little before `t0`: never run backwards.)
      const e = clamp01((now - t0) / total);
      const k = easeOut(e);
      const cur = {
        t: from.t + (target.t - from.t) * k,
        a: from.a + (target.a - from.a) * k,
        b: from.b + (target.b - from.b) * k,
        // Opening a stepped ring: the parts fill one after another, round the ring.
        fills: target.fills.map((v, i) => {
          const was = from.fills[i] || 0;
          // Part i starts at (i / n) of the first half and takes half the time.
          const kk = steps ? easeOut(clamp01((e - (0.5 * i) / n) / 0.5)) : k;
          return was + (v - was) * clamp01(kk);
        }),
      };
      s.shown = cur;
      paint(svg, ring, cur);
      s.raf = e < 1 ? requestAnimationFrame(frame) : 0;
      if (e >= 1) {
        s.shown = target;
        paint(svg, ring, target);
      }
    };
    s.raf = requestAnimationFrame(frame);
    return undefined;
  }, [key]);
  useEffect(() => () => cancelAnimationFrame(st.current.raf), []);
}

/* ------------------------------------------------------------------ the card */

/** The ring drawing: the parts' tracks, their fills, the break ticks, the range arc and the knob. */
function RingDrawing({ ring, svgRef }) {
  const zones = ring?.zones || [];
  const n = zones.length;
  const ticks = ring?.ticks || [];
  return html`<svg class=${`hr-ring ${ring?.kind === "empty" ? "is-empty" : ""}`} viewBox=${`0 0 ${SIZE} ${SIZE}`} aria-hidden="true" focusable="false" ref=${svgRef}>
    <path class="hr-base" d=${arc(R_RING, 0, 1)} />
    ${zones.map((z, i) => {
      const [a, b] = span(z, i, n);
      return html`<path class=${`hr-zone ${tone(z.colour)}`} d=${arc(R_RING, a, b)} key=${`z${i}`} />`;
    })}
    ${zones.map((z, i) => {
      const [a, b] = span(z, i, n);
      const d = arc(R_RING, a, b);
      return html`${LIGHT.has(z.colour) && html`<path class="hr-edge" d=${d} pathLength="1" data-i=${i} key=${`e${i}`} />`}<path class=${`hr-fill ${tone(z.colour)}`} d=${d} pathLength="1" data-i=${i} key=${`f${i}`} />`;
    })}
    ${ticks.map((t) => {
      const deg = A0 + t * SWEEP;
      const [x0, y0] = polar(R_RING - 8, deg);
      const [x1, y1] = polar(R_RING + 8, deg);
      return html`<line class="hr-tick" x1=${x0.toFixed(2)} y1=${y0.toFixed(2)} x2=${x1.toFixed(2)} y2=${y1.toFixed(2)} key=${`t${t}`} />`;
    })}
    <path class="hr-band" d=${arc(R_BAND, 0, 1)} pathLength="1" />
    <g class="hr-knob"><circle cx=${C} cy=${C - R_RING} r="5.5" /></g>
  </svg>`;
}

/**
 * The large number as one span per character, so each digit can rise into place when the card
 * opens on a new place (css/hover-ring.css `hr-rise`: transform and opacity, about 300 ms with a
 * short stagger). The text is the engine's final text from the first frame; nothing counts
 * through other values. The card's inner part is keyed by the place, so a small move of the
 * pointer within the same place never replays it; reduced motion shows it at once.
 */
function rising(text) {
  return Array.from(text).map((ch, i) => html`<span class="hr-ch" aria-hidden="true" style=${`--i: ${i}`} key=${i}>${ch}</span>`);
}

/** A line with each span of years ("2027–2031") kept on one line, so it never breaks at the dash. */
function keepYears(text) {
  return String(text).split(/(\d{4}–\d{4})/).map((part, i) => (i % 2 ? html`<span class="hr-nw" key=${i}>${part}</span>` : part));
}

/**
 * The round card for any face. `face` null hides it (it stays mounted, so it fades out and the
 * next opening sweeps in). `className`, `testid` and `fips` are for the card's own users.
 *
 * A face with a `line` is the simple card (the county card, the funnel, the 3D columns): the
 * name, one number and one plain line (and a small `note` in rare cases). Older faces (the
 * sunny-yard and district layers) still use `unit`, `range`, `cls`, `extra` and `cap`.
 */
export function RingCard({ face, id = "", src = hoverPoint, space = "map", className = "map-hover", testid = undefined, fips = undefined, middleOf = hoveredMiddle, children = null }) {
  const card = useRef(null);
  const svg = useRef(null);
  const on = Boolean(face);
  const place = useRingPlace(card, src, on, space, middleOf);
  // Keep the last face while the card fades out (about 150 ms), so it does not empty before
  // it is gone; then let it go, so a hidden card holds no stale words.
  const kept = useRef(null);
  const [, bump] = useState(0);
  if (face) kept.current = { face, id };
  useEffect(() => {
    if (on || !kept.current) return undefined;
    const t = setTimeout(() => {
      kept.current = null;
      bump((n) => n + 1);
    }, reducedMotion() ? 0 : 200);
    return () => clearTimeout(t);
  }, [on]);
  const shown = face ? { face, id } : kept.current;
  const f = shown?.face;
  useRingMotion(svg, f?.ring || null, on);
  const hatch = f?.ring?.kind === "empty";
  const simple = Boolean(f?.line);
  return html`<div class=${`${className} hover-ring ${place.value} ${on ? "is-on" : ""} ${hatch ? "is-hatch" : ""} ${simple ? "is-simple" : ""}`} aria-hidden="true" ref=${card}
      data-testid=${testid} data-fips=${fips}>
    <${RingDrawing} ring=${f?.ring || EMPTY} svgRef=${svg} />
    ${f &&
    html`<div class="map-hover-in hr-in" key=${shown.id}>
      <strong class="map-hover-name">${f.name}</strong>
      ${f.sub && html`<span class="hr-sub">${f.sub}</span>`}
      ${f.bigNode ||
      (f.big !== undefined && f.big !== "" &&
        html`<span class=${`hr-big ${f.word ? "is-word" : String(f.big).length >= 9 ? "is-long is-xlong" : String(f.big).length >= 7 ? "is-long" : ""}`} data-testid=${f.bigId}
            aria-label=${f.word ? undefined : String(f.big)}>${f.word ? f.big : rising(String(f.big))}</span>`)}
      ${f.line && html`<span class="hr-line" data-testid=${f.lineId}>${keepYears(f.line)}</span>`}
      ${f.note && html`<span class="hr-note" data-testid=${f.note.testid}>${f.note.text}</span>`}
      ${f.unit && html`<span class="hr-unit">${f.unit}</span>`}
      ${f.range && html`<span class="map-hover-value" data-testid=${f.range.testid}>${f.range.text}</span>`}
      ${f.cls &&
      html`<span class="map-hover-class" data-testid=${f.cls.testid}>${f.cls.colour && html`<span class=${`key-swatch ${LIGHT.has(f.cls.colour) ? "is-light" : ""}`} style=${`background: var(${f.cls.colour})`}></span>`}${f.cls.text}</span>`}
      ${(f.extra || []).map((x, i) => html`<span class=${`map-hover-value ${x.className || ""}`} data-testid=${x.testid} key=${`x${i}`}>${x.node || x.text}</span>`)}
      ${children}
    </div>`}
    ${f?.cap && html`<span class="hr-cap">${f.cap}</span>`}
  </div>`;
}

/**
 * The county card: the county pointed at on the 2D map or in a list. ui/shell.js mounts it
 * (`proj` while the Projection layer is on).
 */
export function HoverRing({ map, measure = "change", proj = null }) {
  // A county held by the search box (or a list) lets go when the reader moves on: another
  // screen or tab, or the story opening or closing. The circle never stays pinned over a view
  // it no longer belongs to. The guide keeps its own pointed county while it is open.
  const screen = route.value.name;
  const story = Boolean(storyOpen.value);
  const moved = useRef(false);
  useEffect(() => {
    if (!moved.current) {
      moved.current = true;
      return;
    }
    if (tourOpen.peek()) return;
    if (hoveredCounty.peek()) hoveredCounty.value = "";
    if (hoverPoint.peek()) hoverPoint.value = null;
  }, [screen, story]);
  const hot = view3d.value ? "" : hoveredCounty.value;
  const dv = dialView.value;
  const fh = funnelHover.value;
  seen.map = map;
  seen.measure = measure;
  seen.proj = proj;
  const row = hot && map?.counties?.find((c) => c.fips === hot);
  // One hover element only: while a funnel stage shades the map, this same circle shows the
  // tract (or county) under the pointer at the stage shown; there is no second card.
  let face = null;
  let id = hot;
  if (fh && fh.tract && !view3d.value) {
    face = funnelFace(fh, "tracts", fh.tract, `Tract ${fh.tract}`, row?.name || "");
    id = `t-${fh.tract}`;
  } else if (fh && row) {
    face = funnelFace(fh, "counties", hot, row.name) || countyFace(row, map, measure, proj, dv);
    id = `f-${hot}`;
  } else if (row) face = countyFace(row, map, measure, proj, dv);
  return html`<${RingCard} face=${face} id=${id} />`;
}

/** The tract classes of the 3D columns, low to high (ui/columns.js `COLUMN_COLOURS`). */
const TRACT_STEPS = ["few", "some", "many", "most"];

/**
 * The card on a 3D column (ui/columns.js): a county column shows the same card as the 2D map;
 * a tract column (or a dial level) its own values, with the tract classes as the ring.
 * `wordOf` and `colours` are the columns' class words and colours.
 */
export function ColumnRing({ hot, at, values, wordOf = () => "", colours = {}, src }) {
  let face = null;
  const live = Boolean(view3d.value && hot && at && values);
  if (live) {
    const isTract = hot.level === "tract";
    const county = values.county?.[hot.county];
    const v = isTract ? values.tract?.[hot.id] : county;
    const row = !isTract && !values.dial && seen.map?.counties?.find((c) => c.fips === hot.id);
    if (row) face = countyFace(row, seen.map, seen.measure, null, null);
    else {
      const rec = v?.rec;
      const dv = values.dial ? dialView.peek() : null;
      const dial = dv && !isTract ? dialFace({ fips: hot.id, name: county?.name || hot.id }, dv) : null;
      const steps = isTract ? classSteps(TRACT_STEPS.map((id) => ({ id, label: wordOf(id) })), v?.cls, colours) : null;
      face = {
        name: isTract ? `Tract ${hot.id}` : county?.name || hot.id,
        sub: isTract ? county?.name || hot.county : "",
        big: rec ? (isTract || !rec.shown ? plain(rec.p50) : splitNum(rec.shown.p50).num) : "—",
        // One plain line: what the number is (a dial level names its level).
        line: values.dial ? `homes added at ${values.dial.label} (dial)` : plainLine(values.any ? seen.map?.reforms?.length || 1 : 0, periodOf(rec)),
        ring: dial?.ring || steps || EMPTY,
        said: "",
      };
    }
  }
  const id = live ? `${hot.level}-${hot.id}` : "";
  return html`<${RingCard} face=${face} id=${id} src=${src} space="view" className="col-card" middleOf=${null} />`;
}

