/**
 * The two side panels that float over the map ("docks"), the same frame on every screen.
 *
 *   - Each dock has a header (icon, title, one line under it, its buttons) and a body that
 *     scrolls on its own. What it holds depends on the screen (see ui/shell.js).
 *   - "Minimise" folds a dock into a small box: its icon, its title and one key number (the
 *     engine's text). The dock's outline glides from the panel's size to the box's size (and
 *     back when the box is pressed); the content fades. The choice is kept in this browser.
 *   - The left dock holds the controls; the right dock holds the results. The right dock has
 *     two forms (`panelWide` in state/store.js): Preview, a narrow column of summary cards
 *     (the default), and Expanded, a wide panel with the full detail in columns. The
 *     "Expand" / "Collapse" button in its header switches; the choice lasts for this browser
 *     tab. Each screen decides what each form holds (screens/*.js). The width itself is CSS
 *     (`--rw` in css/shell.css); the map's free area follows through `mapInsets`.
 *   - The left dock is the same panel on every screen of the tool (ui/controls.js `Controls`):
 *     1 Reforms, 2 State (with the county search, `FindSlot`), 3 Show (what to see: the
 *     screens), then the screen's own controls (the dock's children, "Settings for this
 *     view"), the shell's "Map" section (ui/map-shows.js `MapSection`, folded by default; the
 *     shell hands both down), More, and a foot with the run's frozen-at date and id and the
 *     tour. Its title is always "Scenario" and its line says the state and the scenario.
 *   - "Present" (ui/story.js) plays the story inside the right dock: while `storyOpen` is set
 *     the story takes the place of the dock's results; Esc or x brings them back.
 *   - The right dock ends with "Next question" (ui/spine.js `NextQuestion`): a link to the
 *     screen that owns the next of the five answers.
 *   - On a phone the docks are parts of one bottom sheet (ui/shell.js), so they never fold;
 *     Expand there pulls the sheet up to full height.
 *   - The answer in one line (`ResultSummary`): state · scenario · likely range · middle, the
 *     same engine text as the screen's headline (the same run, so no second request). In the
 *     right panel it stays at the top while the results scroll (sticky; it takes no room and
 *     only shows once the panel has scrolled, so nothing moves). On a phone it heads the
 *     sheet as a 72 px results peek above the controls; a press scrolls to the results.
 *
 * With reduced motion every change is instant.
 */
import { createContext, html, useContext, useEffect, useLayoutEffect, useRef, useState } from "../lib/html.js";
import { panelWide, prefs, route, scenario, setPanelWide, setPref, storyOpen } from "../state/store.js";
import { BENCHMARK_IDS, reformById } from "../content/reforms.js";
import { useRun } from "../lib/data.js";
import { useMedia } from "./bits.js";
import { Icon } from "./icons.js";
import { Controls, reformsOnWords } from "./controls.js";
import { stateName } from "../content/states.js";
import { PresentButton, Story } from "./story.js";
import { ScenarioActions } from "./actions.js";
import { reducedMotion, SPRING, Ticker } from "./motion.js";
import { NextQuestion, scenarioWords } from "./spine.js";

/** The shell's "Map" section, handed to every left dock (ui/shell.js provides it). */
export const MapSectionSlot = createContext(null);

/**
 * The shell's county search ("Find a county", or "Find my district" while the district layer
 * is on), handed to every left dock: it is a control, so it sits in the left panel, under the
 * screen switch. The Place screen has its own search there, so the shell hands none to it.
 */
export const FindSlot = createContext(null);

/**
 * The Projection layer's year card (ui/projection.js `YearCard`), shown at the top of the right
 * panel while that layer is on; null otherwise. The shell provides it.
 */
export const YearCardSlot = createContext(null);

/**
 * The scenario the right panel's headline is for: Reform shows the reform alone, Compare all
 * five together, the other screens the scenario (the same keys the screens load).
 */
function headlineScenario(sc) {
  const r = route.value;
  if (r.name === "reform") return { state: sc.state, reforms: reformById(r.param) ? [r.param] : [], overrides: sc.overrides, preset: sc.preset };
  if (r.name === "compare") return { state: sc.state, reforms: [...BENCHMARK_IDS], overrides: sc.overrides, preset: sc.preset };
  return sc;
}

/** The headline's texts from a run reply: {range, middle}, or null. Engine text only. */
function headlineTexts(data, reforms = []) {
  // One reform whose statewide range is not shown (transit status): its word, never a figure.
  const view = reforms.length === 1 ? data?.status_views?.[reforms[0]] : null;
  if (view && view.shown === false) return { range: view.not_shown || view.hidden_word, middle: "", word: "" };
  const items = data?.explanation?.headline?.numbers || [];
  const lead = items.find((x) => x.key === "added");
  if (lead?.shown) return { range: `${lead.shown.p10} to ${lead.shown.p90}`, middle: lead.shown.p50, word: "middle" };
  const base = items.find((x) => x.key === "baseline");
  if (base?.shown) return { range: base.shown.p50, middle: `${base.shown.p10} to ${base.shown.p90}`, word: "likely" };
  return null;
}

/**
 * The answer in one line. `peek` draws it as the phone sheet's results peek (a button that
 * scrolls to the results); otherwise it is the right panel's sticky summary, shown once the
 * panel has scrolled past its top (`stuck`). Decorative twin of the headline: hidden from
 * screen readers, which read the headline itself.
 */
export function ResultSummary({ peek = false }) {
  const sc = scenario.value;
  const shown = headlineScenario(sc);
  const run = useRun(shown, { skip: route.value.name === "reform" && !shown.reforms.length });
  const t = headlineTexts(run.data, shown.reforms);
  const where = `${stateName(sc.state)} · ${scenarioWords(shown.reforms)}`;
  const body = html`<span class="rs-where">${where}</span>
    ${t
      ? html`<span class="rs-range" data-testid="summary-range"><${Ticker} text=${t.range} /></span>
        ${t.middle && html`<span class="rs-mid">${t.word} <${Ticker} text=${t.middle} /></span>`}`
      : html`<span class="rs-mid">${run.loading ? "Running…" : "No result yet"}</span>`}`;
  if (peek) {
    const toResults = () => document.querySelector('[data-zone="right"]')?.scrollIntoView({ block: "start", behavior: "smooth" });
    return html`<button type="button" class="rs-peek" data-testid="results-peek" onClick=${toResults}
        aria-label=${t ? `Results: ${where}, ${t.range}${t.middle ? `, ${t.word} ${t.middle}` : ""}. Go to the results` : "Go to the results"}>
      <span class="rs-peek-text" aria-hidden="true">${body}</span>
    </button>`;
  }
  return html`<div class="rs-bar" data-testid="results-summary" aria-hidden="true">${body}</div>`;
}

/**
 * The sticky summary's switch: true once the panel's results have scrolled past their top
 * (the panel body's own scroll, or the phone sheet's), false again near their end.
 */
function useStuck(ref) {
  const [stuck, setStuck] = useState(false);
  useEffect(() => {
    const el = ref.current;
    const body = el?.parentElement;
    if (!body) return undefined;
    let raf = 0;
    const scrollerOf = (n) => {
      for (let x = n; x && x !== document.body; x = x.parentElement) {
        const o = getComputedStyle(x).overflowY;
        if ((o === "auto" || o === "scroll") && x.scrollHeight > x.clientHeight) return x;
      }
      return null;
    };
    const check = () => {
      raf = 0;
      const sc = scrollerOf(body);
      if (!sc) return setStuck(false);
      const top = sc === body ? 0 : body.getBoundingClientRect().top - sc.getBoundingClientRect().top + sc.scrollTop;
      const y = sc.scrollTop;
      setStuck(y > top + 24 && y < top + body.scrollHeight - 80);
    };
    const onScroll = (e) => {
      if (!raf && e.target instanceof Element && e.target.contains(el)) raf = requestAnimationFrame(check);
    };
    document.addEventListener("scroll", onScroll, { capture: true, passive: true });
    return () => {
      document.removeEventListener("scroll", onScroll, { capture: true });
      cancelAnimationFrame(raf);
    };
  }, []);
  return stuck;
}

/** The right panel's sticky line: no height of its own, so it never pushes the results. */
function StickySummary() {
  const ref = useRef(null);
  const stuck = useStuck(ref);
  return html`<div class=${`rs-sticky ${stuck ? "is-stuck" : ""}`} ref=${ref}><${ResultSummary} /></div>`;
}

/** The right dock's Expand / Collapse button (Preview <-> Expanded). */
export function WideToggle() {
  const wide = panelWide.value;
  return html`<button type="button" class="btn btn-quiet btn-xs dock-wide ra-btn" aria-pressed=${wide ? "true" : "false"}
      data-testid="panel-expand" title=${wide ? "Back to the narrow preview" : "Open the full detail in a wide panel"}
      onClick=${() => setPanelWide(!wide)}>
    <${Icon} name=${wide ? "collapse" : "expand"} size=${15} /><span class="btn-label">${wide ? "Collapse" : "Expand"}</span>
  </button>`;
}

/**
 * The county table's button (State and Reform): it acts on the results, so it sits in the
 * right panel's header. `open` says whether the table is shown; `onToggle` is the shell's
 * `toggleTable`.
 */
export function TableButton({ open = false, onToggle, ready = true }) {
  if (!onToggle) return null;
  // Drawn from the start (disabled until the map reply is in), so the header never grows.
  return html`<button type="button" class="btn btn-quiet btn-xs ra-btn" aria-pressed=${open ? "true" : "false"}
      data-testid="county-table-button" disabled=${!ready} onClick=${onToggle}
      title=${open ? "Hide the county table" : "Every county as a table (the map's twin)"}>
    <${Icon} name="rank" size=${15} /><span class="btn-label">${open ? "Hide table" : "County table"}</span>
  </button>`;
}

/**
 * The right panel's header buttons, the same on every screen and in this order: the one clear
 * primary action, "Present" (the story); then a compact group of secondary buttons, each an
 * icon with its label: Expand (or Collapse), the county table (State and Reform), any button
 * the screen adds (`extra`, Place's print); then the one "Share & export" menu. One row, one
 * height; where the panel is narrow (the Preview column), the secondary labels drop to icons
 * with tooltips (css/shell.css, a container query) and their names stay for screen readers.
 * `table` is the TableButton's props, or null where the screen has no county table.
 */
export function ResultActions({ table = null, extra = null }) {
  return html`<${PresentButton} />
    <span class="ra-group" role="group" aria-label="Results view">
      <${WideToggle} />
      ${table && html`<${TableButton} ...${table} />`}
      ${extra}
    </span>
    <${ScenarioActions} compact=${true} />`;
}

/**
 * Glide the element's box from the size it had before `key` changed to its size now
 * (width and height, with the panel spring), so the panel morphs into its box and back.
 */
function useMorph(ref, key) {
  const last = useRef(null);
  const morphing = useRef(null);
  // The laid-out size (offsets leave out transforms). A box read with its transform (the panel's
  // entrance scales it to 98%) made a fold start from a smaller box: the panel jumped about
  // 80 px shorter before it began to glide.
  const sizeOf = (el) => ({ width: el.offsetWidth, height: el.offsetHeight });
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const to = sizeOf(el);
    const from = last.current;
    last.current = to;
    if (!from || reducedMotion() || !el.animate) return;
    if (Math.abs(from.width - to.width) < 2 && Math.abs(from.height - to.height) < 2) return;
    const glide = el.animate(
      [
        { width: `${from.width}px`, height: `${from.height}px`, overflow: "hidden" },
        { width: `${to.width}px`, height: `${to.height}px`, overflow: "hidden" },
      ],
      { duration: 420, easing: SPRING.panel },
    );
    morphing.current = glide;
    const done = () => {
      if (morphing.current === glide) morphing.current = null;
      last.current = sizeOf(el);
    };
    glide.onfinish = done;
    glide.oncancel = done;
  }, [key]);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof ResizeObserver === "undefined") return undefined;
    const ro = new ResizeObserver(() => {
      // Not while the box glides (its own animation); the entrance's transform does not count.
      if (!morphing.current) last.current = sizeOf(el);
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
}

/**
 * One side panel. `side` is "left" or "right"; `title`, `sub` and `icon` name it; `chip` is
 * the key number shown in its folded box (the engine's text); `actions` sit in its header.
 * `mode` is the screen it belongs to, so a new screen's content slides in.
 */
export function Dock({ side, title, sub = "", icon = "panel", chip = "", actions = null, busy = false, mode = "", children, label = "", ownTitle = "" }) {
  const phone = useMedia("(max-width: 767px)");
  // The left dock is one panel on every screen: its title, line and folded key are the scenario's.
  if (side === "left") {
    const sc = scenario.value;
    title = "Scenario";
    icon = "sliders";
    sub = `${stateName(sc.state)} · ${scenarioWords(sc.reforms)}`;
    chip = reformsOnWords(sc.reforms.length);
  }
  const key = side === "left" ? "leftMin" : "rightMin";
  const min = !phone && prefs.value[key];
  const ref = useRef(null);
  useMorph(ref, min);
  const id = `dock-${side}`;
  const restore = useRef(null);
  const fold = useRef(null);
  const mapSection = useContext(MapSectionSlot);
  const find = useContext(FindSlot);
  const yearCard = useContext(YearCardSlot);
  const wide = side === "right" && panelWide.value;
  // Keep the keyboard where the reader is: the box after folding, the panel after opening.
  const toggle = (to) => {
    setPref({ [key]: to });
    requestAnimationFrame(() => (to ? restore.current : fold.current)?.focus({ preventScroll: true }));
  };
  if (min) {
    return html`<section class=${`dock dock-${side} is-min`} data-zone=${side} ref=${ref} aria-label=${label || title}>
      <button type="button" class="dock-chip" ref=${restore} aria-expanded="false"
          onClick=${() => toggle(false)} title=${`Show ${title}`}>
        <span class="dock-chip-icon" aria-hidden="true"><${Icon} name=${icon} size=${16} /></span>
        <span class="dock-chip-text">
          <span class="dock-chip-title">${title}</span>
          ${chip && html`<${Ticker} text=${chip} className="dock-chip-key" />`}
        </span>
        <span class="visually-hidden">: show the panel</span>
        <${Icon} name=${side === "left" ? "chevronRight" : "chevronLeft"} size=${14} />
      </button>
    </section>`;
  }
  // "Next question" is left out while the panel loads: the parts above it are short then, so
  // the line would ride up into view and back down (a layout shift); it returns as the last
  // line once the reply is in.
  return html`<section class=${`dock dock-${side} ${busy ? "is-busy" : ""} ${wide ? "is-wide" : ""}`} data-zone=${side} ref=${ref}
      aria-labelledby=${`${id}-title`} data-form=${side === "right" ? (wide ? "expanded" : "preview") : undefined}>
    ${side === "left" && phone && html`<${ResultSummary} peek=${true} />`}
    <header class="dock-head">
      <span class="dock-icon" aria-hidden="true"><${Icon} name=${icon} size=${16} /></span>
      <div class="dock-titles">
        <h2 class="dock-title" id=${`${id}-title`}>${title}</h2>
        ${sub && html`<p class="dock-sub" title=${sub}>${sub}</p>`}
      </div>
      ${(actions || side === "right") && html`<div class="dock-actions">${actions || (side === "right" && html`<${WideToggle} />`)}</div>`}
      ${!phone &&
      html`<button type="button" class="btn btn-ghost btn-xs dock-fold" ref=${fold} aria-expanded="true"
          aria-controls=${`${id}-body`} onClick=${() => toggle(true)} title="Fold into a small box">
        <${Icon} name="minimise" size=${16} /><span class="visually-hidden">Minimise ${title}</span>
      </button>`}
      <span class=${`load-bar ${busy ? "is-on" : ""}`} aria-hidden="true"><span></span></span>
    </header>
    ${side === "left"
      ? html`<div class="dock-body" id=${`${id}-body`} key="controls">
          <${Controls} own=${children} ownTitle=${ownTitle} find=${find} mapSection=${mapSection} mode=${mode} />
        </div>`
      : html`<div class=${`dock-body ${storyOpen.value ? "has-story" : ""}`} id=${`${id}-body`} key=${mode}>
          ${!storyOpen.value && html`<${StickySummary} />`}
          ${!storyOpen.value && yearCard}
          ${storyOpen.value ? html`<${Story} />` : children}
          ${!storyOpen.value && !busy && html`<${NextQuestion} />`}
        </div>`}
  </section>`;
}
