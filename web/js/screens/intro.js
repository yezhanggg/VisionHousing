/**
 * The intro page: what the tool is, the engine's three headline figures, how it works, the
 * method and data, and a button that opens the tool. Few words on purpose.
 *
 * Sections, top to bottom (each is its own small component below):
 *   Hero       the title (in a soft colour gradient) and a large rounded card holding a field
 *              of columns rising out of the ground, an echo of the 3D county map. A small tab
 *              cut into the card's top centre carries the one-line promise. The columns are
 *              drawing only: their heights are a fixed pattern, not data. Under the card:
 *              "Open the tool" and "Take the tour". On a wide, tall enough window with motion
 *              allowed, scrolling grows the card to fill the window (ui: useHeroGrowth below),
 *              holds it there for a short scroll, then the page goes on.
 *   Figures    the engine's three headline figures for the state (the baseline range, the homes
 *              all five reforms add, the change from the baseline) under short fixed labels;
 *              the engine's full label (with its caveats) is the label's tooltip. Every figure
 *              is the engine's own text (POST /run's explanation and GET /states/{st}/summary,
 *              through lib/api.js), shown when the row comes into view and rolled to the new
 *              value when the state changes (ui/motion.js). A small picker switches the state.
 *   How        three steps (data, model, ranges), each an icon, a word and one short line,
 *              always open; one short trust line; beside them a drawing of a likely range
 *              (low, middle and high marks over a spread of draws; drawing only).
 *   Method     "Method & data" (id "method"; the address "#method" opens the intro scrolled
 *              here): a grid of short tiles, one per part of the Method & data screen
 *              (screens/method.js). Pressing a tile opens that part's own cards in one panel
 *              under the grid; the cards are drawn, and ask for their data, only then.
 *   Closing    one line and the button again.
 *
 * Copy lives in the constants at the top, so wording can change without touching layout.
 * Motion: a short entrance, a slow rise of the columns, the hero growth, items that fade in
 * as they scroll into view (once, staggered), and a short fade before the tool opens. All of
 * it is off when the reader asks for reduced motion. Styles: css/intro.css (imported here;
 * every rule sits under `.intro`).
 *
 * `IntroScreen({ onOpen, onTour })`: `onOpen()` opens the tool. Without it the button follows
 * its own link (the State screen). `onTour()` opens the tool with the guided tour running;
 * without it the "Take the tour" button is not shown.
 */
import "../../css/intro.css";
import { BENCHMARK_IDS } from "../content/reforms.js";
import { stateName, THIN } from "../content/states.js";
import { api, IS_STATIC } from "../lib/api.js";
import { useJson, useRun } from "../lib/data.js";
import { html, useEffect, useLayoutEffect, useRef, useState } from "../lib/html.js";
import { hrefFor, INTRO_METHOD_HASH, scenario } from "../state/store.js";
import { BaselineCard } from "../ui/baseline-card.js";
import { TakeupCard } from "../ui/takeup-card.js";
import { CountyAtlas } from "../ui/county-atlas.js";
import { AblationCard, TakeupCostMatrix } from "../ui/comparisons.js";
import { ConfidencePanel } from "../ui/confidence.js";
import { fallbackState } from "../ui/static-note.js";
import { countUp, reducedMotion, Ticker } from "../ui/motion.js";
import {
  Contest,
  Downloads,
  Glossary,
  Ledger,
  Provenance,
  ReportCard,
  SECTIONS,
  Validation,
} from "./method.js";

/* ------------------------------------------------------------------ copy */

/** The state the figures open on. */
const START_STATE = "PA";

const HERO = {
  title: "See what a housing reform would build",
  promise: "Switch on a reform. See the likely range of homes it adds, county by county.",
  open: "Open the tool",
  tour: "Take the tour",
};

const FIGURES = {
  title: "The state at a glance",
  lede: "Live from the engine: today's rules, then all five reforms.",
  ledeStatic: "From saved runs of the engine: today's rules, then all five reforms.",
  stateLabel: "State",
  /** Short labels for the engine's three headline numbers (by key); the engine's full label,
   *  with its caveats, is the label's tooltip. */
  short: {
    baseline: "Baseline: homes under today's rules",
    added: "Homes the five reforms add",
    pct_change: "Change from the baseline",
  },
  loading: "Loading the engine's figures…",
  failed: "The figures did not load. The tool itself may still open.",
};

const HOW = {
  title: "How it works",
  steps: [
    { icon: "data", title: "Data", text: "Public sources, fetched by script." },
    { icon: "model", title: "Model", text: "Plain rules. Every assumption in one ledger." },
    { icon: "ranges", title: "Ranges", text: "Thousands of draws give a low, middle and high." },
  ],
  trust: "Ranges, not forecasts. Every number traces to its sources. No AI in the estimate. Open source.",
  marks: [
    { label: "Low", tag: "P10" },
    { label: "Middle", tag: "P50" },
    { label: "High", tag: "P90" },
  ],
};

const METHOD = {
  title: "Method & data",
  lede: "Open any part to check it.",
  shownFor: "Shown for",
  close: "Close",
};

const CLOSING = {
  title: "Start with your state.",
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

/** Add `is-in` to `.intro-reveal` elements inside `root` the first time each comes into view.
 *  Elements added later (the figures, once loaded) are picked up by a small DOM watch. */
function useScrollReveal(root) {
  useEffect(() => {
    const el = root.current;
    if (!el) return undefined;
    const all = () => [...el.querySelectorAll(".intro-reveal:not(.is-in)")];
    if (reducedMotion() || typeof IntersectionObserver === "undefined") {
      const show = () => all().forEach((n) => n.classList.add("is-in"));
      show();
      const mo = typeof MutationObserver === "undefined" ? null : new MutationObserver(show);
      mo?.observe(el, { childList: true, subtree: true });
      return () => mo?.disconnect();
    }
    const seen = new WeakSet();
    const io = new IntersectionObserver(
      (entries) => {
        for (const e of entries) {
          if (!e.isIntersecting) continue;
          e.target.classList.add("is-in");
          io.unobserve(e.target);
        }
      },
      { threshold: 0.12, rootMargin: "0px 0px -6% 0px" },
    );
    const watch = () =>
      all().forEach((n) => {
        if (seen.has(n)) return;
        seen.add(n);
        io.observe(n);
      });
    watch();
    const mo = typeof MutationObserver === "undefined" ? null : new MutationObserver(watch);
    mo?.observe(el, { childList: true, subtree: true });
    // A focused control is always shown, even where the browser scrolls it to the very edge
    // of the window (inside the watcher's bottom margin).
    const onFocus = (e) => e.target?.closest?.(".intro-reveal")?.classList.add("is-in");
    el.addEventListener("focusin", onFocus);
    return () => {
      io.disconnect();
      mo?.disconnect();
      el.removeEventListener("focusin", onFocus);
    };
  }, []);
}

/** A small arrow for the pill buttons (it nudges right on hover; css/intro.css). */
function Arrow() {
  return html`<svg class="intro-arrow" width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" focusable="false">
    <path d="M3 8h9M8.5 4.5L12 8l-3.5 3.5" fill="none" stroke="currentColor" stroke-width="1.5"
      stroke-linecap="round" stroke-linejoin="round" />
  </svg>`;
}

/* ------------------------------------------------------------------ hero growth */

/**
 * The media query under which the hero card grows with the scroll. It matches the one in
 * css/intro.css that gives the hero its extra scroll height and its sticky stage.
 */
const GROW_QUERY = "(min-width: 768px) and (min-height: 560px) and (prefers-reduced-motion: no-preference)";
const GROW_SHARE = 0.7; // scroll distance of the growth, as a share of the window height
const SMOOTH_MS = 70; // time constant of the light smoothing of the scroll value
const easeInOut = (t) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2);
const clamp01 = (t) => (t < 0 ? 0 : t > 1 ? 1 : t);

/**
 * Grow the hero card from its rounded place in the page to the full window as the reader
 * scrolls. How: the card element always covers the whole sticky stage; a `clip-path` inset
 * with round corners shows only the slot it sits in at rest and opens to the full window.
 * The drawing inside moves and scales by `transform`. Every size is measured on resize only;
 * the scroll loop reads `scrollY` and writes `clip-path`, `transform` and `opacity` (no
 * layout). The loop sleeps when the smoothed value has caught up. No wheel, touch or key
 * event is touched, so scrolling stays native. Outside GROW_QUERY every inline style is
 * cleared and the card is a plain rounded card.
 */
function useHeroGrowth(refs) {
  useLayoutEffect(() => {
    const { wrap, stage, slot, card, art, notch, title, actions } = refs;
    if (!wrap.current || typeof window.matchMedia !== "function") return undefined;
    const mq = window.matchMedia(GROW_QUERY);
    let geo = null;
    let raf = 0;
    let last = 0;
    let shown = -1;
    let target = 0;

    const clear = () => {
      for (const r of [card, art, notch, title, actions]) {
        const s = r.current?.style;
        if (!s) continue;
        for (const p of ["clipPath", "transform", "opacity", "left", "top", "width", "height", "borderRadius"]) s[p] = "";
      }
    };

    const measure = () => {
      const st = stage.current.getBoundingClientRect();
      const r = slot.current.getBoundingClientRect();
      const vw = st.width;
      const vh = st.height;
      const L = r.left - st.left;
      const T = r.top - st.top;
      const W = r.width;
      const H = r.height;
      const radius = parseFloat(getComputedStyle(slot.current).borderTopLeftRadius) || 40;
      // The drawing keeps its own shape ("meet", bottom-centred) inside the slot.
      const svg = art.current.querySelector("svg");
      const vb = svg?.viewBox?.baseVal;
      const A = vb && vb.height ? vb.width / vb.height : 1;
      const hD = Math.min(H, W / A);
      const hF = Math.min(vh * 0.9, (vw * 0.92) / A);
      const s1 = Math.max(1, hF / hD);
      const a = art.current.style;
      a.left = `${L}px`;
      a.top = `${T}px`;
      a.width = `${W}px`;
      a.height = `${H}px`;
      geo = {
        vw,
        vh,
        L,
        T,
        R: vw - L - W,
        B: vh - T - H,
        radius,
        s1,
        dx: vw / 2 - (L + W / 2),
        dy: vh / 2 + hF / 2 + vh * 0.02 - (T + H),
        top: wrap.current.getBoundingClientRect().top + window.scrollY,
        grow: vh * GROW_SHARE,
        hold: Math.max(1, wrap.current.offsetHeight - vh - vh * GROW_SHARE),
      };
      shown = -1;
    };

    const paint = (y) => {
      const g = geo;
      const rel = y - g.top;
      const e = easeInOut(clamp01(rel / g.grow));
      const h = clamp01((rel - g.grow) / g.hold); // the hold, then the stage scrolls away
      const k = 1 - e;
      card.current.style.clipPath = `inset(${(g.T * k).toFixed(2)}px ${(g.R * k).toFixed(2)}px ${(g.B * k).toFixed(2)}px ${(g.L * k).toFixed(2)}px round ${(g.radius * k).toFixed(2)}px)`;
      const s = 1 + (g.s1 - 1) * e;
      // A gentle parallax: the drawing drifts up a little while the card is held.
      art.current.style.transform = `translate3d(${(g.dx * e).toFixed(2)}px, ${(g.dy * e - h * g.vh * 0.04).toFixed(2)}px, 0) scale(${s.toFixed(4)})`;
      const n = clamp01(e / 0.3);
      notch.current.style.opacity = String(1 - n);
      notch.current.style.transform = `translate3d(0, ${(-24 * n).toFixed(2)}px, 0)`;
      const f = clamp01(e / 0.6);
      title.current.style.opacity = String(1 - f);
      title.current.style.transform = `translate3d(0, ${(-16 * f).toFixed(2)}px, 0)`;
      actions.current.style.opacity = String(1 - f);
    };

    const frame = (now) => {
      raf = 0;
      if (!geo) return;
      const dt = last ? Math.min(64, now - last) : 16;
      last = now;
      const next = shown < 0 ? target : shown + (target - shown) * (1 - Math.exp(-dt / SMOOTH_MS));
      shown = Math.abs(target - next) < 0.5 ? target : next;
      paint(shown);
      if (shown !== target) raf = requestAnimationFrame(frame);
      else last = 0;
    };

    const wake = () => {
      target = window.scrollY;
      if (!raf && geo) raf = requestAnimationFrame(frame);
    };

    const setup = () => {
      cancelAnimationFrame(raf);
      raf = 0;
      last = 0;
      clear();
      geo = null;
      if (!mq.matches) return;
      measure();
      target = window.scrollY;
      shown = target; // the first paint lands where the page is, with no catch-up
      paint(shown);
    };

    // Keyboard focus on the title or the buttons while the card covers them: go back up.
    const onFocus = (e) => {
      if (!geo || !(title.current.contains(e.target) || actions.current.contains(e.target))) return;
      if (window.scrollY - geo.top > geo.grow * 0.15) window.scrollTo({ top: geo.top, behavior: "instant" });
    };

    setup();
    const ro = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(() => setup());
    ro?.observe(stage.current);
    window.addEventListener("scroll", wake, { passive: true });
    window.addEventListener("resize", setup);
    mq.addEventListener?.("change", setup);
    stage.current.addEventListener("focusin", onFocus);
    const st = stage.current;
    return () => {
      cancelAnimationFrame(raf);
      ro?.disconnect();
      window.removeEventListener("scroll", wake);
      window.removeEventListener("resize", setup);
      mq.removeEventListener?.("change", setup);
      st.removeEventListener("focusin", onFocus);
      clear();
    };
  }, []);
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
  const refs = {
    wrap: useRef(null),
    stage: useRef(null),
    slot: useRef(null),
    card: useRef(null),
    art: useRef(null),
    notch: useRef(null),
    title: useRef(null),
    actions: useRef(null),
  };
  useHeroGrowth(refs);
  return html`<section class="intro-hero" aria-labelledby="intro-title" ref=${refs.wrap}>
    <div class="intro-stage" ref=${refs.stage}>
      <div class="intro-hero-inner">
        <h1 class="intro-title intro-in" id="intro-title" style="--i:0" ref=${refs.title}><span>${HERO.title}</span></h1>
        <div class="intro-hero-slot" ref=${refs.slot}>
          <div class="intro-hero-card intro-fade" style="--i:1" ref=${refs.card}>
            <div class="intro-hero-art" ref=${refs.art}><${Field} /></div>
          </div>
          <p class="intro-notch intro-in" style="--i:2" data-testid="intro-promise" ref=${refs.notch}>${HERO.promise}</p>
        </div>
        <div class="intro-actions intro-in" style="--i:3" ref=${refs.actions}>
          <${OpenLink} onOpen=${onOpen} onLeave=${onLeave} />
          ${onTour &&
          html`<button type="button" class="intro-pill intro-tour" onClick=${() => onLeave(onTour)}>
            <span>${HERO.tour}</span><${Arrow} />
          </button>`}
        </div>
      </div>
    </div>
  </section>`;
}

/** One headline figure: a short label (the engine's full label is its tooltip), the engine's
 *  text, and the middle value under it. */
function Figure({ label, full, text, sub, i }) {
  const more = full && full !== label ? full : "";
  return html`<div class="intro-fig intro-reveal" style=${`--i:${i}`}>
    <dt class="intro-fig-label" title=${more || undefined}>${label}</dt>
    <dd class="intro-fig-value"><${Ticker} text=${text} live=${i === 0} /></dd>
    ${sub && html`<dd class="intro-fig-sub">${sub}</dd>`}
    ${more && html`<dd class="visually-hidden">${more}</dd>`}
  </div>`;
}

/**
 * The home page's state switch: one button per built state. Under 900 px the row wraps onto
 * two or three lines, so every state and the pressed one are in view at load, with nothing to
 * scroll. When the shown state is "thin data", one visible line says what that means (the
 * same words as the tag's title), so touch and keyboard users get it too.
 */
function StateSwitch({ value, onChange }) {
  const list = useJson("states", () => api.states());
  const states = (list.data?.states || []).filter((s) => !s.synthetic);
  if (states.length < 2) return null;
  const shown = states.find((s) => s.code === value);
  return html`<div class="intro-states-wrap">
    <div class="intro-states" role="group" aria-label=${FIGURES.stateLabel} data-testid="intro-states">
    ${states.map(
      (s) => html`<button type="button" class="intro-state" aria-pressed=${s.code === value ? "true" : "false"}
        onClick=${() => onChange(s.code)}>${s.name || stateName(s.code)}${s.thin &&
        html`<span class="intro-state-tag" title=${THIN.note}> ${THIN.tag}</span>`}</button>`,
    )}
    </div>
    ${shown?.thin && html`<p class="intro-state-note" data-testid="thin-note">${THIN.note}</p>`}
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
  const s = summary.data;
  const size =
    s && Number.isFinite(s.county_count)
      ? `${s.county_count.toLocaleString("en-US")} counties` +
        (Number.isFinite(s.tracts) ? ` · ${s.tracts.toLocaleString("en-US")} tracts` : "")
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
    <div class="intro-figures-head intro-reveal">
      <div class="intro-figures-copy">
        <h2 class="intro-h2" id="intro-figures-title">${FIGURES.title}</h2>
        <p class="intro-p" data-testid="figures-lede">${IS_STATIC ? FIGURES.ledeStatic : FIGURES.lede}</p>
      </div>
      <${StateSwitch} value=${st} onChange=${setSt} />
    </div>
    <div class="intro-board" ref=${box} aria-busy=${run.loading ? "true" : "false"}>
      <p class="intro-board-head intro-reveal">
        <strong>${where}</strong>${ex?.span && html`<span>${ex.span}</span>`}${size && html`<span>${size}</span>`}
      </p>
      ${ready
        ? html`<dl class="intro-figs">${figs.map((f, i) => html`<${Figure} key=${f.key} ...${f} i=${i} />`)}</dl>`
        : html`<p class="intro-board-note" role="status">${run.error ? FIGURES.failed : FIGURES.loading}</p>`}
      ${ex?.stamp?.disclaimer && html`<p class="intro-stamp">${ex.stamp.disclaimer}</p>`}
    </div>
  </section>`;
}

/** The three step icons: drawing only, in the ink colour. */
function StepIcon({ name }) {
  const p = {
    data: html`<ellipse cx="12" cy="6" rx="7" ry="2.6" /><path d="M5 6v12c0 1.4 3.1 2.6 7 2.6s7-1.2 7-2.6V6" /><path d="M5 12c0 1.4 3.1 2.6 7 2.6s7-1.2 7-2.6" />`,
    model: html`<path d="M5 7h14M5 12h14M5 17h14" /><circle cx="9" cy="7" r="1.8" class="dot" /><circle cx="15" cy="12" r="1.8" class="dot" /><circle cx="11" cy="17" r="1.8" class="dot" />`,
    ranges: html`<path d="M4 19h16" /><path d="M6 19v-3M9 19v-7M12 19V7M15 19v-6M18 19v-3" />`,
  }[name];
  return html`<svg class="intro-step-icon" width="24" height="24" viewBox="0 0 24 24" aria-hidden="true" focusable="false"
    fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">${p}</svg>`;
}

function How() {
  return html`<section class="intro-section intro-how" aria-labelledby="intro-how-title">
    <div class="intro-how-text">
      <h2 class="intro-h2 intro-reveal" id="intro-how-title">${HOW.title}</h2>
      <ol class="intro-steps">
        ${HOW.steps.map(
          (s, i) => html`<li class="intro-step intro-reveal" style=${`--i:${i + 1}`}>
            <span class="intro-step-badge"><${StepIcon} name=${s.icon} /></span>
            <div class="intro-step-copy">
              <h3 class="intro-h3"><span class="intro-step-n">${i + 1}</span> ${s.title}</h3>
              <span class="intro-step-text">${s.text}</span>
            </div>
          </li>`,
        )}
      </ol>
      <p class="intro-trust intro-reveal" style="--i:4" data-testid="intro-trust">${HOW.trust}</p>
    </div>
    <figure class="intro-range-card intro-reveal" style="--i:2">
      <${RangeDrawing} />
      <ol class="intro-range-marks" aria-hidden="true">
        ${HOW.marks.map((m) => html`<li><span>${m.label}</span> <span class="intro-range-tag">${m.tag}</span></li>`)}
      </ol>
    </figure>
  </section>`;
}

/**
 * The "Validation (back-test)" part: its three cards appear together once the validation
 * reply is in (the same reply the first and third card read, so nothing is asked twice), and
 * the confidence card keeps a reserved height while its own reply loads. So the take-up card
 * does not jump down while the cards above it fill.
 */
function HomeValidation({ state }) {
  const val = useJson(`validation:${state}`, () => api.validation(state));
  if (val.loading) return html`<p class="status-line is-loading intro-val-wait" role="status">Loading the validation…</p>`;
  return html`<div class="intro-val">
    <${Validation} state=${state} /><${ConfidencePanel} state=${state} /><${TakeupCard} state=${state} />
  </div>`;
}

/** The Method & data screen's parts, grouped under the screen's own section names. */
function methodParts(state) {
  const label = (id) => SECTIONS.find((x) => x.id === id)?.label || id;
  return [
    {
      id: "validation",
      label: label("validation"),
      body: () => html`<${HomeValidation} state=${state} />`,
    },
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

/** The plus that turns into a minus when its tile is open (css/intro.css). */
function PlusMinus() {
  return html`<span class="intro-pm" aria-hidden="true"></span>`;
}

/**
 * "Method & data": a grid of tiles, one per part. Pressing a tile opens that part's cards in
 * one panel under the grid (pressing it again, or Close, shuts it). The cards are drawn, and
 * ask for their data, only when their part is opened.
 */
function Method({ st }) {
  const [open, setOpen] = useState("");
  const panel = useRef(null);
  const parts = methodParts(st);
  const part = parts.find((p) => p.id === open);
  const toggle = (id) => setOpen((o) => (o === id ? "" : id));
  useEffect(() => {
    if (!open || !panel.current) return;
    panel.current.scrollIntoView({ behavior: reducedMotion() ? "auto" : "smooth", block: "nearest" });
  }, [open]);
  return html`<section class="intro-section intro-method" id="method" tabindex="-1" aria-labelledby="intro-method-title">
    <div class="intro-method-text intro-reveal">
      <h2 class="intro-h2" id="intro-method-title">${METHOD.title}</h2>
      <p class="intro-p">${METHOD.lede} ${METHOD.shownFor} ${stateName(st)}.</p>
    </div>
    <ul class="intro-tiles">
      ${parts.map(
        (p, i) => html`<li class="intro-reveal" style=${`--i:${Math.min(i, 8)}`} key=${p.id}>
          <button type="button" class="intro-tile" data-part=${p.id} aria-expanded=${open === p.id ? "true" : "false"}
            aria-controls="intro-method-panel" onClick=${() => toggle(p.id)}>
            <span class="intro-tile-n" aria-hidden="true">${String(i + 1).padStart(2, "0")}</span>
            <span class="intro-tile-label">${p.label}</span>
            <${PlusMinus} />
          </button>
        </li>`,
      )}
    </ul>
    <div class="intro-method-panel" id="intro-method-panel" ref=${panel} data-part=${open || undefined} hidden=${!part}>
      ${part &&
      html`<div class="intro-method-panel-in" key=${`${st}:${part.id}`}>
        <div class="intro-method-panel-head">
          <h3 class="intro-h3">${part.label}</h3>
          <button type="button" class="intro-pill intro-close" onClick=${() => setOpen("")}>${METHOD.close}</button>
        </div>
        <div class="intro-method-body">${part.body()}</div>
      </div>`}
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

const LEAVE_MS = 280;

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

  /** Fade the page, then open the tool (inside a view transition where the browser has one). */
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
    <${Hero} onOpen=${onOpen} onLeave=${leave} onTour=${onTour} />
    <div class="intro-page">
      <${Figures} st=${st} known=${known} setSt=${setSt} />
      <${How} />
      <${CountyAtlas} st=${st} known=${known} />
      <${Method} st=${st} />
      <${Closing} onOpen=${onOpen} onLeave=${leave} />
    </div>
  </main>`;
}
