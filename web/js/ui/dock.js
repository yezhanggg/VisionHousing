/**
 * The two side panels that float over the map ("docks"), the same frame on every screen.
 *
 *   - Each dock has a header (icon, title, one line under it, its buttons) and a body that
 *     scrolls on its own. What it holds depends on the screen (see ui/shell.js).
 *   - "Minimise" folds a dock into a small box: its icon, its title and one key number (the
 *     engine's text). The dock's outline glides from the panel's size to the box's size (and
 *     back when the box is pressed); the content fades. The choice is kept in this browser.
 *   - The left dock holds the controls; the right dock holds the results, always one column of
 *     the same width (`--rw` in css/shell.css; the map's free area follows through
 *     `mapInsets`). The Compare and Why views end their
 *     short view with "Expand" (ui/preview.js `LookMore`): the full detail opens under it in the
 *     same panel, which keeps its size; the reader scrolls down. "Show less" folds it again. A
 *     county open on the results shows its full detail at once (no Expand).
 *   - The left dock is the same panel on every screen of the tool (ui/controls.js `Controls`):
 *     1 State (with the county search, `FindSlot`),
 *     2 Reforms, 3 Map (the shell's "Map" section, ui/map-shows.js `MapSection`; the shell
 *     hands it and the search down), More, Advanced (the Why tab's assumptions,
 *     `advanced`), and a foot with the run's frozen-at date and id and the tour. Its title is
 *     always "Controls" and its line says the state and the scenario.
 *   - The right dock's title is always "Results" (its line says what the results are for).
 *     Until the reader acts on the left (state/store.js `engaged`) it holds no results: one
 *     calm line, "Pick a state on the left to see results", and no numbers, buttons or
 *     loading marks (`ResultsWait`).
 *   - The right dock's left edge is a grip (`PanelGrip`, a focusable separator): drag it, or
 *     use the arrow keys on it, to make the panel wider or narrower (`panelSize` in
 *     state/store.js); a double-click (or Enter) gives the panel its own width back. The map's
 *     free area never gets narrower than `--map-min`.
 *   - "Story" (ui/story.js) plays the story inside the right dock: while `storyOpen` is set
 *     the story takes the place of the dock's results; Esc or x brings them back.
 *   - The right dock holds results, plus the Why tab's own controls at its top (the reform
 *     pills, "Add to scenario", the funnel stages for the map: screens/reform.js); the inputs
 *     stay in the left dock, so the results end with their last card.
 *   - Under the right dock's header, while a reform is on, one row of tabs picks the result to
 *     read: <the reforms on, by name> · Why (ui/controls.js `ResultTabs`, links to the two
 *     views); with no reform on there is no row. A county picked opens at the top of the
 *     results (screens/state.js).
 *   - The header's buttons: Story, "Compare with other reforms" (while a reform is on; a small
 *     menu of the other reforms offered here, ui/compare-menu.js, opens the comparison in this
 *     panel from saved results), then Share and export.
 *   - On a phone the docks are parts of one bottom sheet (ui/shell.js), so they never fold. The
 *     sheet opens on the results, with a compact header so the answer starts high: one row,
 *     "Results   <State> · <reforms>  Change" (`PhoneChange`: the Results title merged with the
 *     controls folded into one line; "Change" opens the state list and the reform switches),
 *     then one row with the tabs (while a reform is on) and, at its end, the results' actions
 *     (Story, Compare, then Share and export: `TabsRow`). That row stays at the top of the sheet while it scrolls. The
 *     Results heading itself stays in the right panel for screen readers (shown again while the
 *     controls are open, where it heads the results below them).
 *   - The answer in one line (`ResultSummary`): state · scenario · likely range · middle, the
 *     same engine text as the screen's headline (the same run, so no second request). In the
 *     right panel it stays at the top while the results scroll (sticky; it takes no room and
 *     only shows once the panel has scrolled, so nothing moves); not while a county is open on
 *     the results (the state's numbers are left out then). On a phone it heads the
 *     sheet as a 72 px results peek above the controls; a press scrolls to the results.
 *   - The county table opens from the results themselves ("All counties (table)", under the
 *     top counties: `TableButton`), not from the header.
 *
 * With reduced motion every change is instant.
 */
import { createContext, html, useContext, useEffect, useLayoutEffect, useRef, useState } from "../lib/html.js";
import { engaged, openCounty, prefs, route, scenario, setPanelSize, setPref, storyOpen } from "../state/store.js";
import { BENCHMARK_IDS, offeredIn } from "../content/reforms.js";
import { useRun } from "../lib/data.js";
import { useMedia } from "./bits.js";
import { Icon } from "./icons.js";
import { MEASURED_ZERO, measuredZero } from "./explain.js";
import { Controls, resultTabId, ResultTabs, reformsOnWords, tabNow, tabsFor } from "./controls.js";
import { CompareButton } from "./compare-menu.js";
import { signal } from "@preact/signals";
import { stateName } from "../content/states.js";
import { StoryButton, Story } from "./story.js";
import { ScenarioActions } from "./actions.js";
import { reducedMotion, SPRING, Ticker } from "./motion.js";
import { scenarioWords } from "./spine.js";

/** The shell's "Map" section, handed to every left dock (ui/shell.js provides it). */
export const MapSectionSlot = createContext(null);

/**
 * The shell's county search ("Find a county", or "Find my district" while the district layer
 * is on), handed to every left dock: it is a control, so it sits in the left panel, under the
 * screen switch. A county found opens at the top of the results (on Compare and Why, in their
 * county panel).
 */
export const FindSlot = createContext(null);

/**
 * The scenario the right panel's headline is for: Reform shows the reform alone, Compare all
 * five together, the other screens the scenario (the same keys the screens load).
 */
function headlineScenario(sc) {
  const r = route.value;
  if (r.name === "reform") return { state: sc.state, reforms: offeredIn(r.param, sc.state) ? [r.param] : [], overrides: sc.overrides, preset: sc.preset };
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
  if (lead?.shown && measuredZero(lead)) return { range: MEASURED_ZERO, middle: "", word: "" };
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
  // Before the reader picks anything the summary carries no numbers either.
  const t = engaged.value ? headlineTexts(run.data, shown.reforms) : null;
  const phone = useMedia("(max-width: 767px)");
  const where = engaged.value ? `${stateName(sc.state)} · ${scenarioWords(shown.reforms)}` : phone ? WAIT_WORDS_PHONE : WAIT_WORDS;
  const body = html`<span class="rs-where">${where}</span>
    ${t
      ? html`<span class="rs-range" data-testid="summary-range"><${Ticker} text=${t.range} /></span>
        ${t.middle && html`<span class="rs-mid">${t.word} <${Ticker} text=${t.middle} /></span>`}`
      : engaged.value && html`<span class="rs-mid">${run.loading ? "Running…" : "No result yet"}</span>`}`;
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

/**
 * The county table's button (State and Reform), in plain words: "All counties (table)". It
 * sits in the results, under the top counties, so it reads as part of them. `open` says
 * whether the table is shown; `onToggle` is the shell's `toggleTable`.
 */
export function TableButton({ open = false, onToggle, ready = true }) {
  if (!onToggle) return null;
  // Drawn from the start (disabled until the map reply is in), so nothing below it moves.
  return html`<button type="button" class="btn btn-quiet btn-xs pv-table-btn" aria-pressed=${open ? "true" : "false"}
      data-testid="county-table-button" disabled=${!ready} onClick=${onToggle}
      title=${open ? "Hide the county table" : "Every county as a table (the map's twin)"}>
    <${Icon} name="rank" size=${15} /><span>${open ? "Hide the table" : "All counties (table)"}</span>
  </button>`;
}

/**
 * The right panel's header buttons, as few as possible and the same on every screen: the one
 * primary action, "Story"; "Compare with other reforms" while a reform is on
 * (ui/compare-menu.js); any button the screen adds (`extra`); then the one "Share & export"
 * menu, which takes a screen's own export items (`more`, Place's "Print / save PDF") at its end.
 * One row, one height. (The county table opens from the results, and a Look closer view's full
 * detail from "Expand" at the end of its short view.)
 */
export function ResultActions({ extra = null, more = [] }) {
  return html`<${StoryButton} />
    <${CompareButton} />
    ${extra && html`<span class="ra-group" role="group" aria-label="Results view">${extra}</span>`}
    <${ScenarioActions} compact=${true} more=${more} />`;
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
 * The words of the empty right panel, before the reader has picked anything. On a phone the
 * controls sit below the results' peek in one sheet, so the peek says "below".
 */
export const WAIT_WORDS = "Pick a state on the left to see results";
export const WAIT_WORDS_PHONE = "Pick a state below to see results";
/** On a phone the results sit under the controls in the sheet: there the line says "above". */
const WAIT_WORDS_UNDER = "Pick a state above to see results";

/** The right panel before the reader acts: one calm line, no numbers, no loading marks. */
function ResultsWait() {
  const phone = useMedia("(max-width: 767px)");
  return html`<div class="results-wait" data-testid="results-wait">
    <svg class="rw-art" viewBox="0 0 120 72" width="120" height="72" aria-hidden="true" focusable="false">
      <rect x="6" y="10" width="40" height="52" rx="10" class="rw-art-panel" />
      <rect x="13" y="20" width="22" height="4" rx="2" class="rw-art-line" />
      <rect x="13" y="30" width="26" height="4" rx="2" class="rw-art-line" />
      <rect x="13" y="40" width="18" height="4" rx="2" class="rw-art-line is-on" />
      <rect x="74" y="10" width="40" height="52" rx="10" class="rw-art-empty" />
      <path d="M68 36 H52 m6 -6 l-6 6 l6 6" class="rw-art-arrow" />
    </svg>
    <p class="rw-line">${phone ? WAIT_WORDS_UNDER : WAIT_WORDS}</p>
  </div>`;
}

/**
 * On a phone, whether the controls are open in the sheet (the "Change" line at its top). Kept
 * across views, since each view mounts its own left dock.
 */
export const phoneChange = signal(false);

/**
 * The phone sheet's top row: the Results title, then the state and the scenario with "Change"
 * to open the controls (one 44 px button). Before the reader has picked anything the controls
 * start open (there is nothing to read yet); once open they stay open until "Done", so a first
 * pick never folds them away. While they are open the row drops the title: the Results panel
 * below the controls shows its own header again. The title here is the visible twin of the
 * right panel's heading (which screen readers read), so it is hidden from them.
 */
function PhoneChange({ id }) {
  const sc = scenario.value;
  useLayoutEffect(() => {
    if (!engaged.peek()) phoneChange.value = true;
  }, []);
  const open = phoneChange.value;
  return html`<div class="phone-head" data-testid="phone-head">
    ${!open && html`<span class="ph-title" aria-hidden="true">Results</span>`}
    <button type="button" class="phone-change" aria-expanded=${open ? "true" : "false"} aria-controls=${`${id}-body`}
        data-testid="phone-change" onClick=${() => (phoneChange.value = !open)}>
      <span class="pc-where">${stateName(sc.state)} · ${scenarioWords(sc.reforms)}</span>
      <span class="pc-act">${open ? "Done" : "Change"}<${Icon} name=${open ? "chevronUp" : "chevronDown"} size=${14} /></span>
    </button>
  </div>`;
}

/**
 * The phone's tabs row: the result tabs while a reform is on (one Tab stop, ui/controls.js
 * `ResultTabs`) and, at the row's end, the results' actions (Story, Compare, then Share and
 * export), each a 44 px target.
 * The row stays at the top of the sheet while it scrolls.
 */
function TabsRow({ panel, actions = null }) {
  return html`<div class="tabs-row" data-testid="tabs-row">
    <${ResultTabs} panel=${panel} />
    ${actions && html`<div class="dock-actions tabs-actions">${actions}</div>`}
  </div>`;
}

/** The grip's limits at this window width: [min, max] in px. */
function gripLimits() {
  const css = getComputedStyle(document.documentElement);
  const px = (name, d) => parseFloat(css.getPropertyValue(name)) || d;
  const hud = document.querySelector(".hud");
  const hs = hud ? getComputedStyle(hud) : css;
  const lw = document.querySelector('.hud [data-zone="left"]')?.offsetWidth ?? px("--lw", 400);
  const room = window.innerWidth - lw - px("--map-min", 360) - 2 * (parseFloat(hs.paddingRight) || 16) - 2 * px("--hud-gap", 12);
  const min = 320;
  const max = Math.max(min, Math.floor(Math.min(640, room)));
  return [min, max];
}

/**
 * The right panel's left edge: drag it (or focus it and use the arrow keys) to resize the panel.
 * A separator in ARIA terms: its value is the panel's width in pixels; a double-click or Enter
 * gives the panel its own width back. While dragging, the width is written straight to the grid
 * (no render per move); it is kept when the drag ends. Desktop only (from 1100 px; css/shell.css
 * hides it below).
 */
function PanelGrip({ panel }) {
  const form = "preview";
  const [now, setNow] = useState(0);
  const drag = useRef(null);
  const read = () => panel.current?.offsetWidth || 0;
  useLayoutEffect(() => setNow(read()));
  // A new window size moves the limits: read them again.
  const [, redraw] = useState(0);
  useEffect(() => {
    const on = () => redraw((n) => n + 1);
    window.addEventListener("resize", on);
    return () => window.removeEventListener("resize", on);
  }, []);
  const apply = (w) => {
    const hud = panel.current?.closest(".hud");
    if (!hud) return w;
    const [lo, hi] = gripLimits();
    const v = Math.round(Math.min(hi, Math.max(lo, w)));
    hud.style.setProperty("--rw-user-narrow", `${v}px`);
    hud.setAttribute("data-rw-narrow", "");
    return v;
  };
  const keep = (w) => {
    setPanelSize(form, w);
    setNow(w);
  };
  const reset = () => {
    setPanelSize(form, null);
    requestAnimationFrame(() => setNow(read()));
  };
  const down = (e) => {
    if (e.button !== 0) return;
    e.preventDefault();
    const el = e.currentTarget;
    el.setPointerCapture?.(e.pointerId);
    drag.current = { x: e.clientX, w: read(), v: read() };
    document.documentElement.classList.add("is-resizing");
  };
  const move = (e) => {
    const d = drag.current;
    if (!d) return;
    d.v = apply(d.w + (d.x - e.clientX));
    setNow(d.v);
  };
  const up = () => {
    const d = drag.current;
    if (!d) return;
    drag.current = null;
    document.documentElement.classList.remove("is-resizing");
    if (Math.abs(d.v - d.w) >= 1) keep(d.v);
  };
  const key = (e) => {
    const step = e.shiftKey ? 64 : 16;
    const [lo, hi] = gripLimits();
    const w = read();
    let to = null;
    // The grip sits on the panel's left edge: Left makes the panel wider, Right narrower.
    if (e.key === "ArrowLeft") to = w + step;
    else if (e.key === "ArrowRight") to = w - step;
    else if (e.key === "Home") to = lo;
    else if (e.key === "End") to = hi;
    else if (e.key === "Enter") {
      e.preventDefault();
      reset();
      return;
    }
    if (to === null) return;
    e.preventDefault();
    keep(apply(to));
  };
  const [lo, hi] = typeof window === "undefined" ? [0, 0] : gripLimits();
  return html`<div class="panel-grip" role="separator" tabindex="0" aria-orientation="vertical"
      aria-label="Resize the results panel" aria-controls="dock-right-body" data-testid="panel-grip"
      aria-valuenow=${now} aria-valuemin=${lo} aria-valuemax=${Math.max(lo, hi)} aria-valuetext=${`${now} pixels wide`}
      title="Drag to resize the results panel. Double-click for its own width."
      onPointerDown=${down} onPointerMove=${move} onPointerUp=${up} onPointerCancel=${up}
      onLostPointerCapture=${up} onDblClick=${reset} onKeyDown=${key}>
    <span class="panel-grip-bar" aria-hidden="true"></span>
  </div>`;
}

/**
 * While the right panel loads, its body keeps the height it had (a phone sheet would otherwise
 * fold up to the placeholder and grow again; a desktop panel scrolls inside, so nothing moves
 * there either way). The pin is lifted when the reply is in.
 */
function useHoldHeight(ref, busy) {
  const last = useRef(0);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (busy) {
      if (last.current) el.style.minHeight = `${last.current}px`;
    } else {
      el.style.minHeight = "";
      last.current = el.offsetHeight;
    }
  }, [busy]);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof ResizeObserver === "undefined") return undefined;
    const ro = new ResizeObserver(() => {
      if (!el.style.minHeight) last.current = el.offsetHeight;
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
}

/**
 * The left panel's scroll position, kept across screens. Each screen mounts its own left dock,
 * so a Show row pressed low in the panel used to bring a fresh panel scrolled to the top: the
 * whole Controls panel jumped up under the reader. The new panel opens where the old one was.
 */
let leftScroll = 0;
function useKeepScroll(ref, on) {
  useLayoutEffect(() => {
    const el = ref.current;
    if (!on || !el) return undefined;
    if (leftScroll) el.scrollTop = leftScroll;
    const save = () => {
      leftScroll = el.scrollTop;
    };
    el.addEventListener("scroll", save, { passive: true });
    return () => el.removeEventListener("scroll", save);
  }, [on]);
}


/**
 * The Results panel's body as the panel of the tab in view (ui/controls.js `ResultTabs`); not a
 * tab panel while no tab row shows (no reform on) or no tab is in view (Compare).
 */
function tabPanel() {
  const now = tabNow();
  const shown = tabsFor(scenario.value).some((t) => t.id === now);
  return shown ? { role: "tabpanel", "aria-labelledby": resultTabId(now) } : {};
}

/**
 * One side panel. `side` is "left" or "right"; `title` and `sub` name it; `chip` is the key
 * number shown in its folded box (the engine's text); `actions` sit in its header. The open
 * panel's title row is words only ("Controls", "Results"); `icon` shows only on the folded box.
 * `mode` is the screen it belongs to, so a new screen's content slides in.
 */
export function Dock({ side, title, sub = "", icon = "panel", chip = "", actions = null, busy = false, mode = "", children, label = "", advanced = null }) {
  const phone = useMedia("(max-width: 767px)");
  // The left dock is one panel on every screen: its title, line and folded key are the scenario's.
  if (side === "left") {
    const sc = scenario.value;
    title = "Controls";
    icon = "sliders";
    sub = `${stateName(sc.state)} · ${scenarioWords(sc.reforms)}`;
    chip = reformsOnWords(sc.reforms.length);
  }
  // Every screen's right panel is "Results"; its line says what the results are for.
  if (side === "right") title = "Results";
  // Nothing picked on the left yet: the right panel waits, empty (state/store.js `engaged`).
  const quiet = side === "right" && !engaged.value;
  if (quiet) {
    sub = "Nothing picked yet";
    chip = "";
    actions = null;
    busy = false;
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
  const body = useRef(null);
  useHoldHeight(body, side === "right" && busy);
  useKeepScroll(body, side === "left" && !min);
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
  // On a phone the Results header merges into the sheet's top row (`PhoneChange`) and its
  // actions move to the end of the tabs row (`TabsRow`); the heading stays for screen readers.
  const merged = side === "right" && phone && !phoneChange.value;
  const headActions = !quiet && actions && !(side === "right" && phone) ? actions : null;
  return html`<section class=${`dock dock-${side} ${busy ? "is-busy" : ""} ${quiet ? "is-quiet" : ""}`} data-zone=${side} ref=${ref}
      aria-labelledby=${`${id}-title`}>
    ${side === "right" && !phone && html`<${PanelGrip} panel=${ref} />`}
    ${side === "left" && phone && html`<${ResultSummary} peek=${true} /><${PhoneChange} id=${id} />`}
    <header class=${`dock-head is-plain ${merged ? "is-merged" : ""}`} hidden=${side === "left" && phone && !phoneChange.value}>
      <div class="dock-titles">
        <h2 class="dock-title" id=${`${id}-title`}>${title}</h2>
        ${sub && html`<p class="dock-sub" title=${sub}>${sub}</p>`}
      </div>
      ${headActions && html`<div class="dock-actions">${headActions}</div>`}
      ${!phone &&
      html`<button type="button" class="btn btn-ghost btn-xs dock-fold" ref=${fold} aria-expanded="true"
          aria-controls=${`${id}-body`} onClick=${() => toggle(true)} title="Fold into a small box">
        <${Icon} name="minimise" size=${16} /><span class="visually-hidden">Minimise ${title}</span>
      </button>`}
      <span class=${`load-bar ${busy ? "is-on" : ""}`} aria-hidden="true"><span></span></span>
    </header>
    ${side === "right" && (phone
      ? html`<${TabsRow} panel=${`${id}-body`} actions=${!quiet ? actions : null} />`
      : html`<${ResultTabs} panel=${`${id}-body`} />`)}
    ${side === "left"
      ? html`<div class="dock-body" id=${`${id}-body`} key="controls" ref=${body} hidden=${phone && !phoneChange.value}>
          <${Controls} advanced=${advanced} find=${find} mapSection=${mapSection} />
        </div>`
      : quiet
        ? html`<div class="dock-body is-wait" id=${`${id}-body`} key="wait" ref=${body} ...${tabPanel()}><${ResultsWait} /></div>`
        : html`<div class=${`dock-body ${storyOpen.value ? "has-story" : ""}`} id=${`${id}-body`} key=${mode} ref=${body} ...${tabPanel()}>
          ${!storyOpen.value && !(mode === "state" && openCounty.value) && html`<${StickySummary} />`}
          ${storyOpen.value ? html`<${Story} />` : children}
        </div>`}
  </section>`;
}
