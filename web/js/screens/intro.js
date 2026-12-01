/**
 * The intro page: what the tool is, the engine's three headline figures, how it works, the
 * county atlas, the method and data, and a button that opens the tool. Plain and short.
 *
 * Sections, top to bottom (each is its own small component below, the atlas in its own file):
 *   Hero       words only, one window tall: the title, one plain line and two buttons ("Open
 *              the tool", "Take the tour"). No card, no drawing; the words fade in once.
 *   Figures    the engine's three headline figures for the state (the baseline range, the homes
 *              all five reforms add, the change from the baseline) under short fixed labels;
 *              the engine's full label (with its caveats) is the label's tooltip. Every figure
 *              is the engine's own text (POST /run's explanation and GET /states/{st}/summary,
 *              through lib/api.js), shown when the row comes into view and rolled to the new
 *              value when the state changes (ui/motion.js). A small picker switches the state.
 *   How        three numbered steps (data, model, ranges), a word and one short line each, and
 *              one short trust line.
 *   Atlas      every county (ui/county-atlas.js).
 *   Method     "Method & data" (id "method"; the address "#method" opens the intro scrolled
 *              here): a grid of short tiles, one per part of the Method & data screen
 *              (screens/method.js). Pressing a tile opens that part's own cards in one panel
 *              under the grid; the cards are drawn, and ask for their data, only then.
 *   Closing    one line and the button again.
 *
 * Copy lives in the constants at the top, so wording can change without touching layout.
 * Motion: the hero's words fade in, sections fade and rise as they scroll into view (once,
 * staggered), and the page fades before the tool opens. All of it is off when the reader asks
 * for reduced motion. Styles: css/intro.css (imported here; every rule sits under `.intro`).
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
import { html, useEffect, useRef, useState } from "../lib/html.js";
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
    { title: "Data", text: "Public sources, fetched by script." },
    { title: "Model", text: "Plain rules. Every assumption in one ledger." },
    { title: "Ranges", text: "Many draws give a low, a middle and a high." },
  ],
  trust: "Ranges, not forecasts. Every number traces to its sources. No AI in the estimate.",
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
    <div class="intro-hero-inner">
      <h1 class="intro-title intro-in" id="intro-title" style="--i:0">${HERO.title}</h1>
      <p class="intro-lede intro-in" style="--i:1" data-testid="intro-promise">${HERO.promise}</p>
      <div class="intro-actions intro-in" style="--i:2">
        <${OpenLink} onOpen=${onOpen} onLeave=${onLeave} />
        ${onTour &&
        html`<button type="button" class="intro-pill intro-tour" onClick=${() => onLeave(onTour)}>
          <span>${HERO.tour}</span><${Arrow} />
        </button>`}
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

function How() {
  return html`<section class="intro-section intro-how" aria-labelledby="intro-how-title">
    <h2 class="intro-h2 intro-reveal" id="intro-how-title">${HOW.title}</h2>
    <ol class="intro-steps">
      ${HOW.steps.map(
        (s, i) => html`<li class="intro-step intro-reveal" style=${`--i:${i + 1}`}>
          <span class="intro-step-n" aria-hidden="true">${i + 1}</span>
          <h3 class="intro-h3">${s.title}</h3>
          <p class="intro-step-text">${s.text}</p>
        </li>`,
      )}
    </ol>
    <p class="intro-trust intro-reveal" style="--i:4" data-testid="intro-trust">${HOW.trust}</p>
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
