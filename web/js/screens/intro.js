/**
 * The intro page: what the tool is, a few live figures from the engine, how it works, and a
 * button that opens the tool. Kept short on purpose: four quiet sections on a near-white page.
 *
 * Sections, top to bottom (each is its own small component below):
 *   Hero       a small name mark, the title (in a soft colour gradient), and a large rounded
 *              card holding a field of columns rising out of the ground, an echo of the 3D
 *              county map. A small tab cut into the card's top centre carries the one-line
 *              promise. The columns are drawing only: their heights are a fixed pattern, not
 *              data. Under the card: "Open the tool" and "Take the tour".
 *   Figures    the engine's three headline figures for the state (the baseline range, the homes
 *              all five reforms add, the change from the baseline) in one quiet row under short
 *              fixed labels; the engine's full labels (with their caveats) sit in small muted
 *              notes under the row, and the size of the map in the line above it. Every figure is the engine's own text
 *              (POST /run's explanation and GET /states/{st}/summary, through lib/api.js),
 *              shown when the row comes into view and rolled to the new value when the state
 *              changes (ui/motion.js). A small picker switches the state.
 *   How        two columns: a heading, three folding rows (data, model, ranges) and one line
 *              on why the numbers can be checked; beside it a rounded card with a drawing of a
 *              likely range (low, middle and high marks over a spread of draws; drawing only).
 *   Method     "Method & data" (id "method"; the address "#method" opens the intro scrolled
 *              here): the Method & data screen's own parts (screens/method.js), each in a
 *              folding row that draws and asks for its data only when first opened: the
 *              back-test and confidence signals, the baseline card and rule contest, the
 *              sparse-data test and ADU sensitivity, sources, data report card, Assumption
 *              Ledger, glossary and downloads. Shown for the state picked in Figures.
 *   Closing    one line and the button again.
 *
 * Copy lives in the constants at the top, so wording can change without touching layout.
 * Motion: a short entrance, a slow rise of the columns, sections that fade in as they scroll
 * into view, and a short exit before the tool opens. All of it is off when the reader asks for
 * reduced motion. Styles: css/intro.css (imported here; every rule sits under `.intro`).
 *
 * `IntroScreen({ onOpen, onTour })`: `onOpen()` opens the tool. Without it the button follows
 * its own link (the State screen). `onTour()` opens the tool with the guided tour running;
 * without it the "Take the tour" button is not shown.
 */
import "../../css/intro.css";
import { BENCHMARK_IDS } from "../content/reforms.js";
import { stateName } from "../content/states.js";
import { api, IS_STATIC } from "../lib/api.js";
import { useJson, useRun } from "../lib/data.js";
import { html, useEffect, useRef, useState } from "../lib/html.js";
import { hrefFor, INTRO_METHOD_HASH, scenario } from "../state/store.js";
import { BaselineCard } from "../ui/baseline-card.js";
import { AblationCard, TakeupCostMatrix } from "../ui/comparisons.js";
import { ConfidencePanel } from "../ui/confidence.js";
import { Mark } from "../ui/icons.js";
import { fallbackState } from "../ui/static-note.js";
import { countUp, reducedMotion, Ticker } from "../ui/motion.js";
import {
  Contest,
  Downloads,
  Glossary,
  Ledger,
  METHOD_LEAD,
  Provenance,
  ReportCard,
  SECTIONS,
  Validation,
} from "./method.js";

/* ------------------------------------------------------------------ copy */

/** The state the figures open on. */
const START_STATE = "PA";

const HERO = {
  mark: "VisionHousing",
  title: "See what a housing reform would build",
  promise: "Switch on a reform and see the likely range of homes it adds over five years, county by county.",
  open: "Open the tool",
  tour: "Take the tour",
};

const FIGURES = {
  title: "The state at a glance",
  lede: "Live from the engine: today's rules, then all five benchmark reforms switched on together.",
  ledeStatic:
    "From saved runs of the engine: today's rules, then all five benchmark reforms switched on together. The local app (make app) runs new ones.",
  stateLabel: "State",
  /** Short labels for the engine's three headline numbers (by key); the engine's full label,
   *  with its caveats, is shown in the muted notes under the row. */
  short: {
    baseline: "Baseline: homes under today's rules",
    added: "Homes the five reforms add",
    pct_change: "Change from the baseline",
  },
  sizeLabel: "Modelled on",
  loading: "Loading the engine's figures…",
  failed: "The figures did not load. The tool itself may still open.",
};

const HOW = {
  title: "How it works",
  lede: "Three steps, each written down where you can read it.",
  steps: [
    {
      title: "Data",
      text: "Public sources only: building permits, parcels, transit stops and census tables, fetched by script from where they are published.",
    },
    {
      title: "Model",
      text: "Simple, written-down rules: which lots a reform reaches, which of them would pencil out, and how many would be permitted. Every assumption sits in one ledger.",
    },
    {
      title: "Ranges",
      text: "Thousands of seeded draws across the uncertain inputs give a low, middle and high value, so you see how sure the answer is.",
    },
  ],
  trust:
    "Ranges, not forecasts. Every number traces to its formula, inputs and sources. No AI inside: plain arithmetic on public data. Open source under the Apache-2.0 licence.",
  drawing: "A likely range: the low, middle and high values across the model's draws.",
  marks: [
    { label: "Low", tag: "P10" },
    { label: "Middle", tag: "P50" },
    { label: "High", tag: "P90" },
  ],
};

const METHOD = {
  title: "Method & data",
  more: "Read the method and data",
  shownFor: "Shown for",
};

const CLOSING = {
  title: "Start with your state. The map opens on the baseline.",
};

/* ------------------------------------------------------------------ helpers */

/**
 * "67,000 units" and "180,000 units" -> "67,000–180,000 units": the engine's two texts with
 * the shared unit said once. If the texts do not share a unit, both are kept whole.
 */
function rangeText(shown) {
  if (!shown || shown.p10 === undefined || shown.p90 === undefined) return "";
  const lo = String(shown.p10);
  const hi = String(shown.p90);
  const unit = (s) => s.replace(/^[\d,.\s-]+/, "");
  const u = unit(hi);
  if (u && unit(lo) === u) return `${lo.slice(0, lo.length - u.length).trim()}–${hi}`;
  return `${lo} to ${hi}`;
}

/** Add `is-in` to `.intro-reveal` elements inside `root` the first time each comes into view. */
function useScrollReveal(root) {
  useEffect(() => {
    const el = root.current;
    if (!el) return undefined;
    const items = [...el.querySelectorAll(".intro-reveal")];
    if (reducedMotion() || typeof IntersectionObserver === "undefined") {
      items.forEach((n) => n.classList.add("is-in"));
      return undefined;
    }
    const io = new IntersectionObserver(
      (entries) => {
        for (const e of entries) {
          if (!e.isIntersecting) continue;
          e.target.classList.add("is-in");
          io.unobserve(e.target);
        }
      },
      { threshold: 0.15, rootMargin: "0px 0px -8% 0px" },
    );
    items.forEach((n) => io.observe(n));
    return () => io.disconnect();
  }, []);
}

/** A small arrow for the pill buttons (it nudges right on hover; css/intro.css). */
function Arrow() {
  return html`<svg class="intro-arrow" width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" focusable="false">
    <path d="M3 8h9M8.5 4.5L12 8l-3.5 3.5" fill="none" stroke="currentColor" stroke-width="1.5"
      stroke-linecap="round" stroke-linejoin="round" />
  </svg>`;
}

/* ------------------------------------------------------------------ hero drawing */

const GRID = 11; // columns per side of the field
const TILE_W = 64; // width of one tile's diamond
const TILE_H = 32; // height of one tile's diamond
const MAX_RISE = 190; // tallest column, in drawing units
const TONES = 6; // colour steps across the field, blue on the left to rose on the right
const HEAD_ROOM = 50; // empty sky above the tallest column (room for the card's top tab)

/** A fixed, made-up skyline: two soft peaks plus a little seeded noise. Drawing only. */
function skyline() {
  let seed = 7;
  const rand = () => {
    seed = (seed * 16807) % 2147483647;
    return seed / 2147483647;
  };
  const peak = (i, j, ci, cj, r) => Math.exp(-((i - ci) ** 2 + (j - cj) ** 2) / (2 * r * r));
  const cols = [];
  for (let i = 0; i < GRID; i += 1) {
    for (let j = 0; j < GRID; j += 1) {
      const k = Math.min(1, 0.08 + 0.85 * peak(i, j, 4, 5, 2.2) + 0.5 * peak(i, j, 8, 2, 1.6) + 0.18 * rand());
      if (k < 0.12) continue;
      cols.push({ i, j, k });
    }
  }
  // Painter's order: back to front.
  return cols.sort((a, b) => a.i + a.j - (b.i + b.j) || a.i - b.i);
}

const COLUMNS = skyline();

function Column({ i, j, k, n }) {
  const x = (i - j) * (TILE_W / 2);
  const y = (i + j) * (TILE_H / 2);
  const h = Math.round(MAX_RISE * k);
  const hw = TILE_W / 2 - 3;
  const hh = TILE_H / 2 - 1.5;
  // Corners of the column's footprint on the ground (top, right, bottom, left) and its roof.
  const top = (dy) => `${x},${y - hh - dy} ${x + hw},${y - dy} ${x},${y + hh - dy} ${x - hw},${y - dy}`;
  const left = `${x - hw},${y} ${x},${y + hh} ${x},${y + hh - h} ${x - hw},${y - h}`;
  const right = `${x + hw},${y} ${x},${y + hh} ${x},${y + hh - h} ${x + hw},${y - h}`;
  const silhouette = `${x},${y - hh - h} ${x + hw},${y - h} ${x + hw},${y} ${x},${y + hh} ${x - hw},${y} ${x - hw},${y - h}`;
  // Colour by place across the field (left to right), so the whole field reads as one soft gradient.
  const across = (i - j + GRID) / (2 * GRID);
  const tone = Math.min(TONES, 1 + Math.floor(across * TONES));
  const dist = Math.hypot(i - 4, j - 5);
  return html`<g class=${`intro-col tone-${tone}`} clip-path=${`url(#intro-clip-${n})`}
    style=${`--rise:${h};--delay:${Math.round(200 + dist * 60)}ms`}>
    <clipPath id=${`intro-clip-${n}`}><polygon points=${silhouette} /></clipPath>
    <g class="intro-col-body">
      <polygon class="face-left" points=${left} />
      <polygon class="face-right" points=${right} />
      <polygon class="face-top" points=${top(h)} />
    </g>
  </g>`;
}

/** The field of columns inside the hero card. Decorative: hidden from assistive technology. */
function Field() {
  const w = GRID * TILE_W;
  const h = GRID * TILE_H + MAX_RISE + HEAD_ROOM + 30;
  return html`<svg class="intro-field" viewBox=${`${-w / 2} ${-MAX_RISE - HEAD_ROOM} ${w} ${h}`}
    preserveAspectRatio="xMidYMax meet" aria-hidden="true" focusable="false">
    <g class="intro-ground">
      ${Array.from({ length: GRID + 1 }, (_, a) => {
        const s = a - 0.5;
        const e = GRID - 0.5;
        const p = (i, j) => `${(i - j) * (TILE_W / 2)},${(i + j) * (TILE_H / 2)}`;
        return html`<polyline points=${`${p(s, -0.5)} ${p(s, e)}`} /><polyline points=${`${p(-0.5, s)} ${p(e, s)}`} />`;
      })}
    </g>
    ${COLUMNS.map((c, n) => html`<${Column} key=${n} ...${c} n=${n} />`)}
  </svg>`;
}

/* ------------------------------------------------------------------ range drawing */

const BARS = 41; // bars in the spread of draws

/** A made-up bell of draws, a shaded band from the low to the high mark, and the middle mark. */
function RangeDrawing() {
  const W = 600;
  const base = 200;
  const lo = 0.12 * W;
  const hi = 0.88 * W;
  const step = W / BARS;
  const bars = Array.from({ length: BARS }, (_, b) => {
    const t = (b + 0.5) / BARS;
    const z = (t - 0.47) / 0.17; // a slightly lopsided bell, drawing only
    const hgt = Math.max(4, 150 * Math.exp(-(z * z) / 2) * (t > 0.47 ? 1 : 0.92));
    const x = b * step + 2;
    const inside = x + step / 2 >= lo && x + step / 2 <= hi;
    return html`<rect class=${inside ? "intro-bar" : "intro-bar is-tail"} x=${x} y=${base - hgt}
      width=${step - 4} height=${hgt} rx="3" />`;
  });
  return html`<svg class="intro-range-svg" viewBox=${`0 0 ${W} 250`} aria-hidden="true" focusable="false">
    <defs>
      <linearGradient id="intro-range-fill" x1="0" x2="1" y1="0" y2="0">
        <stop offset="0" class="stop-a" />
        <stop offset="0.5" class="stop-b" />
        <stop offset="1" class="stop-c" />
      </linearGradient>
    </defs>
    ${bars}
    <line class="intro-range-base" x1="0" x2=${W} y1=${base + 0.5} y2=${base + 0.5} />
    <rect class="intro-range-band" x=${lo} y=${base + 18} width=${hi - lo} height="14" rx="7" />
    <line class="intro-range-mid" x1=${W * 0.5} x2=${W * 0.5} y1=${base + 10} y2=${base + 40} />
    <circle class="intro-range-end" cx=${lo} cy=${base + 25} r="5" />
    <circle class="intro-range-end" cx=${hi} cy=${base + 25} r="5" />
  </svg>`;
}

/* ------------------------------------------------------------------ open button */

/**
 * The link that opens the tool. A plain link to the State screen (it works in a new tab and
 * with no script hooks); a normal click plays the exit, then calls `onOpen`.
 */
function OpenLink({ onOpen, onLeave }) {
  // Where the figures fell back to another state (no Pennsylvania here), the tool opens on
  // that same state, not on an empty one.
  const list = useJson("states", () => api.states());
  const to = fallbackState(scenario.value.state, list.data?.states);
  const href = hrefFor("state", "", to ? { ...scenario.value, state: to } : scenario.value);
  const click = (e) => {
    if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    onLeave(() => {
      if (onOpen && !to) onOpen();
      else location.hash = href;
    });
  };
  return html`<a class="intro-pill is-primary intro-open" href=${href} onClick=${click}>
    <span>${HERO.open}</span><${Arrow} />
  </a>`;
}

/* ------------------------------------------------------------------ sections */

function Hero({ onOpen, onLeave, onTour }) {
  return html`<section class="intro-hero" aria-labelledby="intro-title">
    <p class="intro-mark intro-in" style="--i:0"><${Mark} /> <span>${HERO.mark}</span></p>
    <h1 class="intro-title intro-in" id="intro-title" style="--i:1"><span>${HERO.title}</span></h1>
    <div class="intro-hero-card intro-in" style="--i:2">
      <div class="intro-hero-art"><${Field} /></div>
      <p class="intro-notch" data-testid="intro-promise">${HERO.promise}</p>
    </div>
    <div class="intro-actions intro-in" style="--i:3">
      <${OpenLink} onOpen=${onOpen} onLeave=${onLeave} />
      ${onTour &&
      html`<button type="button" class="intro-pill intro-tour" onClick=${() => onLeave(onTour)}>
        <span>${HERO.tour}</span><${Arrow} />
      </button>`}
    </div>
  </section>`;
}

/** One headline figure: the engine's label and its text, with a quiet line under it. */
function Figure({ label, text, sub, i }) {
  return html`<div class="intro-fig" style=${`--i:${i}`}>
    <dt class="intro-fig-label">${label}</dt>
    <dd class="intro-fig-value"><${Ticker} text=${text} live=${i === 0} /></dd>
    ${sub && html`<dd class="intro-fig-sub">${sub}</dd>`}
  </div>`;
}

function StateSwitch({ value, onChange }) {
  const list = useJson("states", () => api.states());
  const states = (list.data?.states || []).filter((s) => !s.synthetic);
  if (states.length < 2) return null;
  return html`<div class="intro-states" role="group" aria-label=${FIGURES.stateLabel}>
    ${states.map(
      (s) => html`<button type="button" class="intro-state" aria-pressed=${s.code === value ? "true" : "false"}
        onClick=${() => onChange(s.code)}>${s.name || stateName(s.code)}</button>`,
    )}
  </div>`;
}

/**
 * The state the page shows: the one picked, or the first built one when it has no pack.
 * `known` is false until the list of built states has answered, so nothing is asked of a
 * state that may have no pack (a fresh checkout, or the Testland test server).
 */
function useShownState(picked) {
  // A fresh checkout has no Pennsylvania pack yet: show the first built state (or Testland).
  const list = useJson("states", () => api.states());
  const known = Boolean(list.data || list.error);
  return { st: fallbackState(picked, list.data?.states) || picked, known };
}

function Figures({ st, known = true, setSt }) {
  const run = useRun({ state: st, reforms: BENCHMARK_IDS, overrides: {} }, { skip: !known });
  const summary = useJson(known ? `summary:${st}` : "", () => api.summary(st));
  const box = useRef(null);
  const counted = useRef(false);
  const ex = run.data?.explanation;
  const numbers = ex?.headline?.numbers || [];
  const ready = numbers.length > 0;

  const figs = numbers.map((n) => ({
    key: n.key,
    label: FIGURES.short[n.key] || n.label?.text || "",
    full: n.label?.text || "",
    text: n.shown?.p10 !== undefined ? rangeText(n.shown) : String(n.shown?.value ?? ""),
    sub: n.shown?.p50 !== undefined ? `middle ${n.shown.p50}` : "",
  }));
  // The engine's full labels where they say more than the short one (range caveats, scope).
  const notes = figs.filter((f) => f.full && f.full !== f.label).map((f) => f.full);
  const s = summary.data;
  const size =
    s && Number.isFinite(s.county_count)
      ? `${FIGURES.sizeLabel} ${s.county_count.toLocaleString("en-US")} counties` +
        (Number.isFinite(s.tracts) ? ` and ${s.tracts.toLocaleString("en-US")} census tracts` : "")
      : "";

  // Show the figures the first time they are on screen with data.
  useEffect(() => {
    const el = box.current;
    if (!el || !ready || counted.current) return undefined;
    const go = () => {
      counted.current = true;
      el.querySelectorAll(".intro-fig-value .tick").forEach((n) => countUp(n));
    };
    if (reducedMotion() || typeof IntersectionObserver === "undefined") {
      counted.current = true;
      return undefined;
    }
    const io = new IntersectionObserver((e) => {
      if (e.some((x) => x.isIntersecting)) {
        io.disconnect();
        go();
      }
    }, { threshold: 0.3 });
    io.observe(el);
    return () => io.disconnect();
  }, [ready]);

  const where = ex?.stamp?.state_name || stateName(st);
  return html`<section class="intro-section intro-figures" aria-labelledby="intro-figures-title">
    <div class="intro-reveal">
      <div class="intro-figures-head">
        <div class="intro-figures-copy">
          <h2 class="intro-h2" id="intro-figures-title">${FIGURES.title}</h2>
          <p class="intro-p" data-testid="figures-lede">${IS_STATIC ? FIGURES.ledeStatic : FIGURES.lede}</p>
        </div>
        <${StateSwitch} value=${st} onChange=${setSt} />
      </div>
      <div class="intro-board" ref=${box} aria-busy=${run.loading ? "true" : "false"}>
        <p class="intro-board-head">
          <strong>${where}</strong>${ex?.span && html`<span>${ex.span}</span>`}${size && html`<span>${size}</span>`}
        </p>
        ${ready
          ? html`<dl class="intro-figs">${figs.map((f, i) => html`<${Figure} key=${f.key} ...${f} i=${i} />`)}</dl>
            ${notes.length > 0 &&
            html`<ul class="intro-fig-notes" data-testid="figure-notes">${notes.map((t) => html`<li>${t}</li>`)}</ul>`}`
          : html`<p class="intro-board-note" role="status">${run.error ? FIGURES.failed : FIGURES.loading}</p>`}
        ${ex?.headline?.sentence?.text && html`<p class="intro-sentence">${ex.headline.sentence.text}</p>`}
        ${ex?.stamp?.disclaimer && html`<p class="intro-stamp">${ex.stamp.disclaimer}</p>`}
      </div>
    </div>
  </section>`;
}

/** The plus that turns into a minus when its row is open (css/intro.css). */
function PlusMinus() {
  return html`<span class="intro-pm" aria-hidden="true"></span>`;
}

function How() {
  return html`<section class="intro-section intro-how" aria-labelledby="intro-how-title">
    <div class="intro-how-text intro-reveal">
      <h2 class="intro-h2" id="intro-how-title">${HOW.title}</h2>
      <p class="intro-p">${HOW.lede}</p>
      <div class="intro-folds">
        ${HOW.steps.map(
          (s, i) => html`<details class="intro-fold" name="intro-how" open=${i === 0}>
            <summary class="intro-fold-head"><h3 class="intro-h3">${s.title}</h3><${PlusMinus} /></summary>
            <p class="intro-fold-body">${s.text}</p>
          </details>`,
        )}
      </div>
      <p class="intro-trust" data-testid="intro-trust">${HOW.trust}</p>
      <a class="intro-textlink" href=${INTRO_METHOD_HASH}>${METHOD.more}<${Arrow} /></a>
    </div>
    <figure class="intro-range-card intro-reveal" style="--i:1">
      <${RangeDrawing} />
      <ol class="intro-range-marks" aria-hidden="true">
        ${HOW.marks.map((m) => html`<li><span>${m.label}</span> <span class="intro-range-tag">${m.tag}</span></li>`)}
      </ol>
      <figcaption class="intro-range-caption">${HOW.drawing}</figcaption>
    </figure>
  </section>`;
}

/**
 * One folding row of the method section. Its body (one or more of the Method & data
 * screen's cards) is drawn, and asks for its data, only once the row is first opened.
 */
function MethodFold({ id, label, children }) {
  const [seen, setSeen] = useState(false);
  return html`<details class="intro-fold intro-method-fold" data-part=${id}
      onToggle=${(e) => e.currentTarget.open && setSeen(true)}>
    <summary class="intro-fold-head"><h3 class="intro-h3">${label}</h3><${PlusMinus} /></summary>
    ${seen && html`<div class="intro-method-body">${children()}</div>`}
  </details>`;
}

/** The Method & data screen's parts, grouped under the screen's own section names. */
function methodParts(state) {
  const label = (id) => SECTIONS.find((x) => x.id === id)?.label || id;
  return [
    { id: "validation", label: label("validation"), body: () => html`<${Validation} state=${state} /><${ConfidencePanel} state=${state} />` },
    { id: "baseline-card", label: label("baseline-card"), body: () => html`<${BaselineCard} state=${state} />` },
    { id: "contest", label: label("contest"), body: () => html`<${Contest} state=${state} />` },
    {
      id: "stress-tests",
      label: label("stress-tests"),
      body: () => html`<${AblationCard} state=${state} h=${3} /><${TakeupCostMatrix} state=${state} h=${3} />`,
    },
    { id: "provenance", label: label("provenance"), body: () => html`<${Provenance} state=${state} />` },
    { id: "report-card", label: label("report-card"), body: () => html`<${ReportCard} state=${state} />` },
    { id: "ledger", label: label("ledger"), body: () => html`<${Ledger} state=${state} />` },
    { id: "glossary", label: label("glossary"), body: () => html`<${Glossary} />` },
    { id: "downloads", label: label("downloads"), body: () => html`<${Downloads} state=${state} />` },
  ];
}

function Method({ st }) {
  return html`<section class="intro-section intro-method" id="method" tabindex="-1" aria-labelledby="intro-method-title">
    <div class="intro-method-text intro-reveal">
      <h2 class="intro-h2" id="intro-method-title">${METHOD.title}</h2>
      <p class="intro-p">${METHOD_LEAD}</p>
      <p class="intro-trust">${METHOD.shownFor} ${stateName(st)}.</p>
    </div>
    <div class="intro-folds intro-method-folds intro-reveal" style="--i:1">
      ${methodParts(st).map((p) => html`<${MethodFold} key=${`${st}:${p.id}`} id=${p.id} label=${p.label}>${p.body}<//>`)}
    </div>
  </section>`;
}

function Closing({ onOpen, onLeave }) {
  return html`<section class="intro-section intro-closing intro-reveal" aria-labelledby="intro-closing-title">
    <h2 class="intro-h2" id="intro-closing-title">${CLOSING.title}</h2>
    <${OpenLink} onOpen=${onOpen} onLeave=${onLeave} />
  </section>`;
}

/* ------------------------------------------------------------------ page */

const LEAVE_MS = 320;

export function IntroScreen({ onOpen, onTour } = {}) {
  const root = useRef(null);
  const leaving = useRef(false);
  const [picked, setSt] = useState(START_STATE);
  const { st, known } = useShownState(picked);
  useScrollReveal(root);

  // "#method" opens the intro at its Method & data section (and so does a link to it later).
  useEffect(() => {
    const go = () => {
      if (location.hash !== INTRO_METHOD_HASH) return;
      const el = document.getElementById("method");
      if (!el) return;
      el.querySelectorAll(".intro-reveal").forEach((n) => n.classList.add("is-in"));
      el.scrollIntoView({ behavior: reducedMotion() ? "auto" : "smooth", block: "start" });
      el.focus({ preventScroll: true });
    };
    // Once at once, and once more after the figures above have loaded and pushed it down.
    const t = setTimeout(go, 0);
    const t2 = setTimeout(go, 900);
    window.addEventListener("hashchange", go);
    return () => {
      clearTimeout(t);
      clearTimeout(t2);
      window.removeEventListener("hashchange", go);
    };
  }, []);

  useEffect(() => {
    document.body.classList.add("is-intro");
    return () => document.body.classList.remove("is-intro");
  }, []);

  /** Play the exit, then open the tool (inside a view transition where the browser has one). */
  const leave = (open) => {
    if (leaving.current) return;
    leaving.current = true;
    if (reducedMotion()) {
      open();
      return;
    }
    root.current?.classList.add("is-leaving");
    setTimeout(() => {
      if (document.startViewTransition) document.startViewTransition(() => open());
      else open();
      leaving.current = false;
    }, LEAVE_MS);
  };

  return html`<main id="main" class="screen intro" tabindex="-1" ref=${root}>
    <div class="intro-page">
      <${Hero} onOpen=${onOpen} onLeave=${leave} onTour=${onTour} />
      <${Figures} st=${st} known=${known} setSt=${setSt} />
      <${How} />
      <${Method} st=${st} />
      <${Closing} onOpen=${onOpen} onLeave=${leave} />
    </div>
  </main>`;
}
