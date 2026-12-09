/**
 * The shell: one map that fills the screen and stays put, with everything else floating over
 * it in fixed zones, so nothing ever covers anything else.
 *
 *          ┌──── the top menu bar (ui/topbar.js, over everything) ────┐
 *   ┌ left panel  ┬   (top menu bar, in the row)     ┬ right panel ┐
 *   │ (controls:  │                                   │ (results:   │
 *   │  reforms,   │             the map               │  Preview or │
 *   │  state,     │                           legend │  Expanded,  │
 *   │  show, Map, │                        camera row │  or story)  │
 *   │  More)      │                                   │             │
 *   ├ chat ───────┴───────────────────────────────────┴─────────────┘
 *
 * The zones are one CSS grid (`.hud`, css/shell.css): three columns (left, middle, right)
 * under the site's top menu bar (ui/topbar.js, mounted once in main.js: Home, Tool and
 * Methods & GitHub). The left column holds the left panel and,
 * under it, the question box (ui/ask.js). The left panel holds every control, the same panel
 * on every screen (ui/controls.js): 1 Reforms, 2 State with the county search (`FindSlot`),
 * 3 Show (which screen: The answer, Compare reforms, How it works, One place, Year by year),
 * the screen's own controls, the folded "Map" section (what the map colours the counties by,
 * ui/map-shows.js `MapSection`, handed to every left dock through `MapSectionSlot`), the
 * folded More, and a foot with the run's frozen-at date and id and the tour. The right
 * column holds the right panel, which holds every result: Preview (a narrow column of summary
 * cards, the default) or Expanded (wide, the full detail in columns), switched by the
 * "Expand" button in its header (`panelWide`, ui/dock.js). Its header also holds the buttons
 * that act on the results: Present (the story, played inside the panel, ui/story.js), Share and export, and on State
 * and Reform the county table. The right column stacks the results panel, then the legend
 * (`useKeyColumn` sets `--keycol-h`), then the camera row (zoom, fit, 2D / 3D, north), flush
 * with the 16 px right gutter. The middle column is the map's free area. On a wide screen the panels start at the top menu bar's own top edge (the
 * bar never moves), in one row with it, in Preview and Expanded alike (`placeBar`). The legend
 * only explains. A panel that is folded into its box, or a right panel in Preview, makes its
 * column narrower, and the map's free area grows. The shell measures the zones and tells the
 * map (`mapInsets`), so the state, or a picked county, is fitted inside the free area, and
 * the map fits again when the right panel expands or collapses.
 *
 * Modes (the routes #/state, #/reform/<id>, #/compare and #/place/<geoid>) only change
 * what the two panels hold and what the map shades; the map is never drawn again from
 * scratch. Each mode's screen module renders its two panels (`<Dock side="left">` and
 * `<Dock side="right">`) with the map data the shell gives it:
 *
 *   State    left: the scenario switches     right: results, counties, why and limits
 *   Reform   left: reform picker, Add to scenario, assumptions, policy dial
 *            right: the headline, decision, funnel, why and limits, evidence
 *   Compare  left: the scenario switches     right: which reform does the most, the package, the table
 *   Place    left: place search              right: the place's summary and profile
 *
 * The "Map" section switches what the counties are shaded by (`mapMeasure`): the homes added as a
 * share of each county's baseline (the default), per 1,000 existing homes, the homes added,
 * or evidence coverage (api/decision.py puts each county in its class; the county table in
 * State and Reform is the twin). One palette holds every class (`MAP_COLOURS`). Until the
 * reader picks one, the map opens on the share of the baseline unless nearly every county is
 * in one of its classes; then it opens on per 1,000 homes (or homes added) and the key says
 * why (`openingMeasure` in ui/map.js).
 *
 * Clicking a county centres it (and opens it in the right panel; on Place it opens its
 * profile). Esc closes it.
 *
 * With the district layer on (ui/districts-layer.js), the districts answer the pointer
 * instead of the counties, "Find my district" takes the county search's place, the legend
 * shows the district classes, and a picked district takes the right panel
 * (ui/district-panel.js) while the mode's own right panel waits, hidden. On a phone the two
 * panels become one bottom sheet (the "Map" section is in it, with the other controls, in the
 * same order as on a wide screen); the legend with the camera row and the chat box sit in a
 * row above the sheet and hide
 * while it is pulled up; Expand pulls the sheet up to full height; the top menu bar (short
 * labels) stays at the top of the screen.
 *
 * The guided tour (ui/tour.js) is mounted here, once, while `tourOpen` is true; on a phone it
 * pulls the sheet up first. The story (ui/story.js) plays inside the right panel (ui/dock.js)
 * while `storyOpen` is set; on a phone the sheet comes up for it. Nothing sits over the top of
 * the map but the site bar: the state, the scenario, the frozen-at date and the run id are in
 * the left panel (its line and its foot). On the State screen a first-visit note at the top of the map offers the tour (`TourOffer`) until this browser has seen the tour; it never starts by itself.
 */
import { BENCHMARK_IDS, reformById } from "../content/reforms.js";
import { stateName } from "../content/states.js";
import { api } from "../lib/api.js";
import { useJson, useMap, useRun } from "../lib/data.js";
import { html, useEffect, useId, useLayoutEffect, useRef, useState } from "../lib/html.js";
import { useMemo } from "preact/hooks";
import { navigate, panelWide, prefs, route, scenario, setPanelWide, startTour, storyOpen, tourOpen } from "../state/store.js";
import { RangeBar, scaleOf, useMedia } from "./bits.js";
import { AskBox } from "./ask.js";
import { Icon } from "./icons.js";
import { ColumnPatch, columnScale, DialHoverLines, DialKey, levelValues, MapColumns, TRACT_LEGEND_ZOOM } from "./columns.js";
import { DistrictFind, DistrictKey, DistrictLayer } from "./districts-layer.js";
import { DistrictPanel } from "./district-panel.js";
import { CLASS_COLOURS, classesFor, ERROR_COLOURS, MAP_COLOURS, MapLegend, mapInsets, MapView, MEASURE_COLOURS, openingMeasure, stateFrame } from "./map.js";
import { FunnelKey, MapFunnelLayer, useFunnelShown } from "./map-funnel.js";
import { dialView, districtView, mapFunnel, mapZoom, view3d, yearView } from "./map-state.js";
import { focusClass, hoveredCounty, hoverPoint, mapMeasure, measurePicked, useHoverFollow } from "./panel.js";
import { ProjectionHatch, ProjectionHoverLines, ProjectionKey, projectionClasses, TimeBar, useProjection, YearCard, yearOf } from "./projection.js";
import { CameraStack, LAYER_WORDS, layerOf, MapSection, UNITS } from "./map-shows.js";
import { FindSlot, MapSectionSlot, YearCardSlot } from "./dock.js";
import { StaticNote } from "./static-note.js";
import { mapNotMeasured } from "./tod-status.js";
import { markTourSeen, Tour, tourSeen } from "./tour.js";
import { LAW_REFORMS, LawKey, lawClasses, lawView, useLawChanges } from "./law-changes.js";

/** The scenario the map shades in each mode. */
function mapScenario(name, param, sc) {
  const reform = name === "reform" ? reformById(param) : null;
  if (reform) return { state: sc.state, reforms: [reform.id], overrides: sc.overrides, preset: sc.preset };
  if (name === "compare") return { state: sc.state, reforms: [...BENCHMARK_IDS], overrides: sc.overrides, preset: sc.preset };
  return sc;
}

/**
 * The top menu bar and the panels' top edge. The bar never moves (it is the same box on every
 * page, centred 16 px from the top). On a wide screen the panels start at the bar's own top
 * edge, in one row with it (`body.bar-in-row`, css/shell.css), in Preview and in Expanded
 * alike. Where a panel reaches under the bar (the wide Expanded panel does), the bar sits over
 * that panel's header, and the header keeps its words clear of it: `--bar-clear` is the room
 * the bar takes there (padding on the side the bar is on). Only when the bar would cover most
 * of a panel's width do the panels start under the bar instead. Measured from the panels'
 * laid-out boxes (their entrance animation moves them with transforms only).
 */
function placeBar(box, on) {
  const body = document.body;
  const pill = document.querySelector(".site-bar .site-pill");
  const docks = box ? [...box.querySelectorAll('[data-zone="left"], [data-zone="right"]')] : [];
  const clear = () => docks.forEach((el) => el.style.removeProperty("--bar-clear"));
  if (!on || !box || !pill || window.innerWidth < 768) {
    clear();
    body.classList.remove("bar-in-row");
    return;
  }
  const W = window.innerWidth;
  const half = pill.offsetWidth / 2;
  const gap = 12;
  const a = W / 2 - half - gap;
  const b = W / 2 + half + gap;
  const room = [];
  let fits = true;
  for (const el of docks) {
    const x0 = el.offsetLeft;
    const x1 = x0 + el.offsetWidth;
    if (x1 <= a || x0 >= b) continue;
    const need = el.dataset.zone === "left" ? Math.ceil(x1 - a) : Math.ceil(b - x0);
    if (need > el.offsetWidth * 0.6) fits = false;
    else room.push([el, need]);
  }
  clear();
  if (fits) room.forEach(([el, need]) => el.style.setProperty("--bar-clear", `${need}px`));
  body.classList.toggle("bar-in-row", fits);
}

/**
 * Measure the zones and write the map's free area (`mapInsets`): from the left edge to the
 * left column's right side, and so on, with the window's size. Runs when any zone or the
 * window changes size.
 */
function useInsets(hud) {
  useEffect(() => {
    const box = hud.current;
    if (!box) return undefined;
    let raf = 0;
    const measure = () => {
      raf = 0;
      placeBar(box, !box.closest(".shell")?.hidden);
      const W = window.innerWidth;
      const H = window.innerHeight;
      // A zone's laid-out box (offsets, which leave out transforms): the panels slide and
      // scale in on load, and a box read mid-way would move the map's frame (and its
      // placeholder drawing and notes) a second time when they settle.
      const laid = (sel) => laidOf(box.querySelector(sel));
      const laidOf = (el) => {
        if (!el || !el.offsetWidth || !el.offsetHeight) return null;
        let x = 0;
        let y = 0;
        for (let n = el; n; n = n.offsetParent) {
          x += n.offsetLeft;
          y += n.offsetTop;
        }
        return { left: x, top: y, right: x + el.offsetWidth, bottom: y + el.offsetHeight };
      };
      const phone = W < 768;
      // The top menu bar is fixed outside the grid: read its box from the page.
      const bar = document.querySelector('.site-bar [data-zone="nav"]')?.getBoundingClientRect();
      const barBottom = bar && bar.height ? bar.bottom : 0;
      if (phone) {
        const low = laid(".hud-sheet");
        const was = mapInsets.peek();
        const next = { top: barBottom ? Math.round(barBottom) : 56, bottom: low ? Math.round(H - low.top) : Math.round(H * 0.4), left: 0, right: 0, w: W, h: H };
        if (!was || Object.keys(next).some((k) => Math.abs(next[k] - (was[k] ?? -99)) > 2)) mapInsets.value = next;
        return;
      }
      const left = [laid('[data-zone="left"]')].filter(Boolean);
      // The right column: the right panel (or its folded box; a picked district's panel takes
      // its place while the mode's own panel waits, hidden) with the legend and the camera row
      // under it, all flush with the right edge. Open, the panel and the legend fill the column,
      // so the free area ends at the column's left edge and runs to the bottom of the screen.
      // Folded, the column holds only the small box at the top and the legend at the bottom:
      // the free area runs under the box to the right edge and ends above the camera row; the
      // legend floats over the map's lower right corner (its height changes as layers come and
      // go, and the map must not refit, and break a tilt in the middle, each time it does).
      const right = [...box.querySelectorAll('[data-zone="right"]')]
        .map((el) => (el.offsetWidth && el.offsetHeight ? el : null))
        .filter(Boolean)[0];
      const rbox = laidOf(right);
      const folded = Boolean(right?.classList.contains("is-min"));
      const cam = laid('[data-zone="camera"]');
      const next = {
        left: left.length ? Math.round(Math.max(...left.map((r) => r.right))) : 0,
        right: rbox ? Math.round(W - rbox.left) : 0,
        top: Math.round(barBottom),
        bottom: folded && cam ? Math.round(H - cam.top) : 0,
        // The window's own size too: a resize (or a browser zoom) with the panels unchanged
        // still changes the free area, so the map fits the state again (the map's `mapInsets`
        // effect; never after the reader has moved the map by hand).
        w: W,
        h: H,
      };
      const was = mapInsets.peek();
      if (!was || Object.keys(next).some((k) => Math.abs(next[k] - (was[k] ?? -99)) > 2)) mapInsets.value = next;
    };
    const ask = () => {
      if (!raf) raf = requestAnimationFrame(measure);
    };
    const ro = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(ask);
    const watch = () => {
      ro?.disconnect();
      box.querySelectorAll("[data-zone], .hud-sheet").forEach((el) => ro?.observe(el));
    };
    watch();
    // Zones come and go (a panel folds into its box): watch the new ones.
    const mo = typeof MutationObserver === "undefined" ? null : new MutationObserver(() => {
      watch();
      ask();
    });
    mo?.observe(box, { childList: true, subtree: true });
    window.addEventListener("resize", ask);
    ask();
    return () => {
      cancelAnimationFrame(raf);
      ro?.disconnect();
      mo?.disconnect();
      window.removeEventListener("resize", ask);
    };
  }, []);
}

/**
 * The right column's foot: the legend and the camera row sit at the bottom of the right column,
 * under the right panel, flush with the right edge. The panel ends above them (it scrolls inside
 * instead of reaching over them): the column's foot height is written to `--keycol-h` on the
 * grid, and css/shell.css keeps that much room under the panel. A ResizeObserver reports before
 * the frame is painted, so the panel never covers the legend, not even for one frame.
 */
function useKeyColumn(hud) {
  useLayoutEffect(() => {
    const box = hud.current;
    const foot = box?.querySelector(".hud-keycol");
    if (!box || !foot) return undefined;
    const write = () => {
      const h = Math.ceil(foot.getBoundingClientRect().height);
      const was = box.style.getPropertyValue("--keycol-h");
      if (was !== `${h}px`) box.style.setProperty("--keycol-h", `${h}px`);
    };
    write();
    const ro = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(write);
    ro?.observe(foot);
    return () => ro?.disconnect();
  }, []);
}

/**
 * The panels slide in once, when the tool first opens. After that (`data-entered` on the
 * grid) a screen switch, a fold or an unfold never plays that entrance again: a new screen
 * mounts new panels, and replaying it made both panels blink out and slide back in under the
 * pointer (and an unfold slid in on top of the box's own glide to its size).
 */
function useEnteredOnce() {
  const [entered, setEntered] = useState(false);
  useEffect(() => {
    const t = setTimeout(() => setEntered(true), 700);
    return () => clearTimeout(t);
  }, []);
  return entered;
}

/**
 * The hover card: the county pointed at, on the map or in a list, with the engine's likely
 * range for it and a small range bar on the scale of every county. It follows the pointer
 * (or sits on the county's middle when a list row is pointed at) and flips to stay on screen.
 */
function HoverCard({ map, measure = "change", proj = null }) {
  const hot = view3d.value ? "" : hoveredCounty.value;
  const card = useRef(null);
  const place = useHoverFollow(card);
  const row = hot && map?.counties?.find((c) => c.fips === hot);
  const any = map?.reforms?.length > 0;
  const field = any ? "added" : "baseline";
  const n = row?.[field];
  const word = row && map.classes.find((c) => c.id === row.class)?.word;
  const [lo, hi] = row ? scaleOf(map.counties.map((c) => c[field])) : [0, 0];
  // A policy dial level on the map (ui/columns.js): the card shows that level's values.
  const dv = dialView.value;
  return html`<div class=${`map-hover ${place.value} ${row ? "is-on" : ""}`} aria-hidden="true" ref=${card}>
    ${row && dv &&
    html`<div class="map-hover-in" key=${`dial-${hot}`}>
      <strong class="map-hover-name">${row.name}</strong>
      <${DialHoverLines} dv=${dv} fips=${hot} />
      <span class="map-hover-hint">Click to centre the county</span>
    </div>`}
    ${row && !dv &&
    html`<div class="map-hover-in" key=${hot}>
      <strong class="map-hover-name">${row.name}</strong>
      ${measure === "coverage" && row.coverage
        ? html`<span class="map-hover-class"><span class="key-swatch" style=${`background: var(${MEASURE_COLOURS[row.coverage.class]})`}></span>Evidence coverage: ${row.coverage.word}</span>
          <span class="map-hover-value">${row.coverage.checks.map((k) => `${k.met ? "✓" : "–"} ${k.label}`).join(" · ")}</span>`
        : any && word && html`<span class="map-hover-class"><span class="key-swatch" style=${`background: var(${CLASS_COLOURS[row.class]})`}></span>${word}</span>`}
      ${proj && html`<${ProjectionHoverLines} p=${proj} fips=${hot} />`}
      ${measure === "per_1000" && row.per_1000?.shown && html`<span class="map-hover-value">Per 1,000 homes: ${row.per_1000.shown.p50}</span>`}
      ${n?.not_measured
        ? html`<span class="map-hover-value" data-testid="hover-not-measured">Homes added: ${n.shown.p50}</span>`
        : n?.shown && html`<span class="map-hover-value">${any ? "Homes added" : "Baseline homes"}: ${n.shown.p10} to ${n.shown.p90}</span>`}
      ${any && row.no_base && html`<span class="map-hover-value">${row.no_base.text}</span>`}
      ${row.no_records && html`<span class="map-hover-value" data-testid="hover-no-records">${row.no_records.text}</span>`}
      ${n?.shown && !n.not_measured && html`<span class="map-hover-bar"><${RangeBar} label=${row.name} n=${n} lo=${lo} hi=${hi} /></span>`}
      <span class="map-hover-hint">Click to centre the county</span>
    </div>`}
  </div>`;
}

/**
 * The search, in the left panel under the screen switch (a control, so it sits with the other
 * controls; handed to the left dock through `FindSlot`): "Find a county" (or "Find my
 * district" while the district layer is on). The Place screen has its own search there.
 */
function PanelFind({ counties, onFind, sc }) {
  return html`<div class="panel-find" role="search" aria-label="Map search" data-testid="panel-find">
    ${districtView.value.on ? html`<${DistrictFind} sc=${sc} />` : html`<${MapFind} counties=${counties} onFind=${onFind} />`}
  </div>`;
}

/**
 * "Find a county": a search box over the county names (press / to jump to it). Picking a
 * name opens the county, as a click on the map does. Enter opens the first county whose name
 * is the text, else starts with it, else contains it ("Allegheny" opens Allegheny County);
 * with no match a short line says "No county matches" (a polite status).
 */
export function findCounty(counties, text) {
  const want = String(text || "").trim().toLowerCase();
  if (!want) return null;
  const names = counties.map((c) => [c, String(c.name || "").toLowerCase()]);
  return (
    names.find(([c, n]) => n === want || c.fips === want)?.[0] ||
    names.find(([, n]) => n.startsWith(want))?.[0] ||
    names.find(([, n]) => n.includes(want))?.[0] ||
    null
  );
}

function MapFind({ counties = [], onFind }) {
  const box = useRef(null);
  const id = useId();
  const [none, setNone] = useState("");
  useEffect(() => {
    const onKey = (e) => {
      if (e.key !== "/" || e.defaultPrevented || e.metaKey || e.ctrlKey || e.altKey) return;
      if (e.target?.closest?.("input, select, textarea, [contenteditable]")) return;
      e.preventDefault();
      box.current?.focus();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  // `loose`: Enter takes the first partial match; a pick from the list (change) needs the name.
  const go = (text, loose) => {
    const want = String(text || "").trim();
    const exact = counties.find((c) => String(c.name || "").toLowerCase() === want.toLowerCase() || c.fips === want);
    const hit = loose ? findCounty(counties, want) : exact;
    if (hit) {
      setNone("");
      onFind(hit.fips);
      if (box.current) box.current.value = "";
    } else if (loose && want) setNone(`No county matches "${want}"`);
  };
  return html`<div class="map-find">
    <${Icon} name="search" size=${14} />
    <label class="visually-hidden" for=${id}>Find a county (press / to jump here)</label>
    <input ref=${box} id=${id} type="search" class="map-find-input" list="map-find-list" placeholder="Find a county  /"
      aria-describedby=${none ? `${id}-none` : undefined}
      onInput=${() => none && setNone("")}
      onChange=${(e) => go(e.currentTarget.value, false)}
      onKeyDown=${(e) => {
        if (e.key === "Enter") go(e.currentTarget.value, true);
        if (e.key === "Escape") e.currentTarget.blur();
      }} />
    <datalist id="map-find-list">${counties.map((c) => html`<option value=${c.name} />`)}</datalist>
    <span class="map-find-none" id=${`${id}-none`} role="status" data-testid="map-find-none">${none}</span>
  </div>`;
}

/**
 * Step through the counties by rank with Left / Right while the map has focus (the hover card
 * follows); Enter opens the county; Esc lets go.
 */
function useRankKeys(map, pick, say) {
  useEffect(() => {
    const onKey = (e) => {
      if (!e.target?.closest?.(".map-canvas") || e.altKey || e.metaKey || e.ctrlKey || e.shiftKey) return;
      const rows = map?.counties || [];
      if (!rows.length) return;
      const any = (map.reforms?.length || 0) > 0;
      const ranked = [...rows].sort((a, b) => ((any ? b.added?.p50 : b.baseline?.p50) ?? -1) - ((any ? a.added?.p50 : a.baseline?.p50) ?? -1));
      const at = ranked.findIndex((c) => c.fips === hoveredCounty.peek());
      if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
        e.preventDefault();
        e.stopPropagation();
        const next = e.key === "ArrowRight" ? (at + 1) % ranked.length : at <= 0 ? ranked.length - 1 : at - 1;
        const row = ranked[next];
        hoveredCounty.value = row.fips;
        // Say the county reached (the hover card is drawing only): its name and the engine's
        // likely range, once per key press.
        const n = any ? row.added : row.baseline;
        say(`${row.name}, ${next + 1} of ${ranked.length}${n?.shown ? `. ${any ? "Homes added" : "Baseline homes"}: ${n.shown.p10} to ${n.shown.p90}` : ""}. Enter opens it.`);
      } else if (e.key === "Enter" && at >= 0) {
        e.preventDefault();
        pick(ranked[at].fips);
      } else if (e.key === "Escape" && hoveredCounty.peek()) {
        hoveredCounty.value = "";
      }
    };
    // Capture: the map's own keys (arrows pan) come after this.
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [map, pick, say]);
}

/**
 * The keyboard path through the floating zones, in reading order: the top menu bar, the notes
 * at the top of the map, the left panel (with the search and its "Map" section), the map, the
 * Projection's time bar under the map (when it is on), the right panel, the legend and the
 * camera row under it, the chat. Tab moves as usual inside a
 * zone; at a zone's last stop it goes to the next zone's first (Shift+Tab: back). The DOM
 * order alone cannot give this, because the map stays mounted outside the panels. Phones
 * keep the DOM order (the panels are one sheet there).
 */
const ZONES = [".site-bar", ".hud-top", '[data-zone="left"]', ".map-canvas", ".hud-timebar", '[data-zone="right"]', ".hud-legend", ".hud-camera", ".hud-chat"];
const TABBABLE = 'a[href], button:not(:disabled), input:not(:disabled):not([type="hidden"]), select:not(:disabled), textarea:not(:disabled), summary, [tabindex]';

function tabbables(zone) {
  return [...zone.querySelectorAll(TABBABLE)].filter((el) => {
    if (el.tabIndex < 0 || !el.getClientRects().length || getComputedStyle(el).visibility === "hidden") return false;
    if (el.closest("[inert], [aria-hidden='true']")) return false;
    // A radio group is one stop: its checked button.
    if (el.type === "radio" && !el.checked && el.name && zone.querySelector(`input[type="radio"][name="${CSS.escape(el.name)}"]:checked`)) return false;
    return true;
  });
}

function useZoneTab(on) {
  useEffect(() => {
    if (!on) return undefined;
    const onKey = (e) => {
      if (e.key !== "Tab" || e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey) return;
      const shell = document.querySelector(".shell:not([hidden])");
      if (!shell) return;
      // The top menu bar sits outside the shell (main.js mounts it once for every page).
      const zones = ZONES.map((sel) => (sel === ".site-bar" ? document : shell).querySelector(sel));
      const at = document.activeElement;
      const back = e.shiftKey;
      const go = (from) => {
        for (let k = from; k >= 0 && k < zones.length; k += back ? -1 : 1) {
          const list = zones[k] ? tabbables(zones[k]) : [];
          if (list.length) {
            e.preventDefault();
            (back ? list[list.length - 1] : list[0]).focus();
            return true;
          }
        }
        return false;
      };
      // From the skip link (before the map in the page) straight to the first zone.
      if (at?.classList?.contains("skip-link")) {
        if (!back) go(0);
        return;
      }
      const zi = zones.findIndex((z) => z && z.contains(at));
      if (zi < 0) return;
      const step = back ? Node.DOCUMENT_POSITION_PRECEDING : Node.DOCUMENT_POSITION_FOLLOWING;
      if (tabbables(zones[zi]).some((el) => el !== at && !el.contains(at) && at.compareDocumentPosition(el) & step)) return;
      if (go(zi + (back ? -1 : 1))) return;
      if (back) {
        const skip = document.querySelector(".skip-link");
        if (skip) {
          e.preventDefault();
          skip.focus();
        }
      }
      // Forward past the last zone (the chat box, last in the page): the browser leaves the page.
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [on]);
}

/**
 * The phone sheet's handle: a tap opens or closes the sheet; a drag moves it with the finger
 * and, let go, it settles open (dragged up) or closed (dragged down). Returns the handle's
 * pointer and click handlers.
 */
function useSheetDrag(hud, sheet, setSheet) {
  const drag = useRef(null);
  const dragged = useRef(false);
  const el = () => hud.current?.querySelector(".hud-sheet");
  return {
    onPointerDown: (e) => {
      if (e.button !== 0 || !el()) return;
      drag.current = { y: e.clientY, h: el().getBoundingClientRect().height, moved: false };
      e.currentTarget.setPointerCapture?.(e.pointerId);
    },
    onPointerMove: (e) => {
      const d = drag.current;
      const box = el();
      if (!d || !box) return;
      const dy = e.clientY - d.y;
      if (Math.abs(dy) > 6) d.moved = true;
      if (!d.moved) return;
      box.style.transition = "none";
      box.style.height = `${Math.round(Math.max(96, Math.min(window.innerHeight - 64, d.h - dy)))}px`;
    },
    onPointerUp: (e) => {
      const d = drag.current;
      drag.current = null;
      if (!d?.moved) return;
      const box = el();
      if (box) {
        box.style.transition = "";
        box.style.height = "";
      }
      dragged.current = true;
      const dy = e.clientY - d.y;
      if (dy < -40) setSheet(true);
      else if (dy > 40) setSheet(false);
    },
    onPointerCancel: () => {
      drag.current = null;
      const box = el();
      if (box) {
        box.style.transition = "";
        box.style.height = "";
      }
    },
    onClick: () => {
      // The click that ends a drag is not a tap.
      if (dragged.current) {
        dragged.current = false;
        return;
      }
      setSheet(!sheet);
    },
  };
}

/**
 * The shell. `modes` maps a route name to its screen component; each is given
 * {map, picked, pick, table, setTable}. `children` is drawn instead of the panels (the slides
 * view hides the shell, which stays mounted so the map is not drawn again).
 */
export function Shell({ modes, hidden = false }) {
  const r = route.value;
  const name = modes[r.name] ? r.name : "state";
  const sc = scenario.value;
  const phone = useMedia("(max-width: 767px)");
  const [picked, setPicked] = useState("");
  const [table, setTable] = useState(false);
  const [sheet, setSheet] = useState(false);
  const [said, say] = useState("");
  const hud = useRef(null);
  useInsets(hud);
  useKeyColumn(hud);
  const entered = useEnteredOnce();
  // The bar joins the panels' row before the first paint, and again when a panel changes width.
  const wideNow = panelWide.value;
  const folds = `${prefs.value.leftMin}|${prefs.value.rightMin}`;
  useLayoutEffect(() => {
    placeBar(hud.current, !hidden);
  }, [hidden, wideNow, folds, name]);
  useEffect(() => () => placeBar(null, false), []);
  useZoneTab(!phone && !hidden);
  const sheetDrag = useSheetDrag(hud, sheet, setSheet);

  const mapSc = mapScenario(name, r.param, sc);
  const given = useMap(mapSc);
  // One reform on that its run says is not measured in this state (`status_views.<key>.shown`
  // false): every county is hatched "Not measured" and reads it in the key, the hover card and
  // the lists, never shaded or ranked by its zeros (Q17/Q31). The run is the one the screen
  // already asks for (same request, cached); with no reform or several, none is asked here.
  const one = name !== "method" && (mapSc.reforms?.length || 0) === 1;
  const mapRun = useRun(mapSc, { skip: !one });
  const masked = useMemo(() => (one && given.data ? mapNotMeasured(given.data, mapRun.data, mapSc.reforms) : given.data),
    [one, given.data, mapRun.data]);
  const map = useMemo(() => (masked === given.data ? given : { ...given, data: masked }), [given, masked]);
  const outlines = useJson(`outlines:${sc.state}`, () => api.outlines(sc.state));
  // (The back-test error shading below is kept for a mode that asks for it; the Methods &
  // GitHub page is a plain document now, screens/method.js, and does not mount the shell.)
  const val = useJson(name === "method" ? `validation:${sc.state}` : "", () => api.validation(sc.state));
  const bp = name === "method" ? val.data?.by_place : null;
  // Place: the place in the address is the one picked; a tract eases to its own point.
  const placeId = name === "place" ? r.param : "";
  const points = useJson(placeId.length === 11 ? `tract-points:${sc.state}` : "", () => api.tractPoints(sc.state));
  const focusPoint = (() => {
    const p = points.data;
    if (!p || placeId.length !== 11) return null;
    const i = (p.geoids || []).indexOf(placeId);
    if (i < 0) return null;
    const lon = p.lon?.[i] ?? p.points?.[i]?.[0];
    const lat = p.lat?.[i] ?? p.points?.[i]?.[1];
    return Number.isFinite(lon) && Number.isFinite(lat) ? [lon, lat] : null;
  })();
  const selected = name === "place" ? placeId.slice(0, 5) : picked;
  // The 3D view's tract columns: the points once per state, the values per scenario.
  const three = view3d.value && !bp;
  const pts3 = useJson(three ? `tract-points:${sc.state}` : "", () => api.tractPoints(sc.state));
  const tractsOn = three && (mapSc.reforms?.length || 0) > 0;
  const tr3 = useJson(tractsOn ? `tracts:${sc.state}:${JSON.stringify(mapSc.reforms)}:${JSON.stringify(mapSc.overrides || {})}` : "",
    () => api.stateTracts(sc.state, mapSc.reforms, mapSc.overrides));
  const yearsOn = yearView.value.on && !bp;
  // The Projection layer (ui/projection.js): its files load only while it is on.
  const proj = useProjection(sc.state, mapSc.reforms || [], yearsOn, map.data);

  useEffect(() => setPicked(""), [sc.state, name]);
  useEffect(() => setTable(false), [name]);
  const any = (map.data?.reforms?.length || 0) > 0;
  // A reform is on and its map reply is still on its way: "Map shows" holds its unit row and
  // the key holds the shaded key's frame, each at the size it will have, so nothing on the
  // page moves when the reply lands (no layout shift on load).
  const mapPending = !any && map.loading && (mapSc.reforms?.length || 0) > 0;
  useEffect(() => {
    if (!any || name === "method") focusClass.value = "";
  }, [any, name]);
  // Esc closes the open county (a popover or menu that is open takes Esc first).
  useEffect(() => {
    if (!picked) return undefined;
    const onKey = (e) => {
      if (e.key !== "Escape" || e.defaultPrevented) return;
      if (e.target?.closest?.("input, select, textarea, [role=menu], .pop-panel")) return;
      setPicked("");
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [picked]);
  useEffect(() => () => {
    hoveredCounty.value = "";
    hoverPoint.value = null;
  }, []);
  // A picked county on a phone pulls the sheet up so its panel shows.
  useLayoutEffect(() => {
    if (picked && phone) setSheet(true);
  }, [picked]);
  // The story plays in the right panel: on a phone the sheet comes up to show it; a new screen
  // closes it.
  const story = Boolean(storyOpen.value);
  useLayoutEffect(() => {
    if (story && phone) setSheet(true);
  }, [story]);
  useEffect(() => {
    storyOpen.value = null;
  }, [name, r.param]);
  // Keyboard focus that moves into the closed sheet (a phone, or a window zoomed to 200 %)
  // pulls the sheet up, so the control in focus and what it changes are on screen. Only a
  // keyboard focus (:focus-visible) does it; a tap goes through the handle, and the handle
  // itself stays a plain open / close button.
  useEffect(() => {
    const box = hud.current;
    if (!phone || sheet || !box) return undefined;
    const onFocus = (e) => {
      const t = e.target;
      if (!t?.closest?.(".hud-sheet") || t.closest(".sheet-handle")) return;
      if (t.matches?.(":focus-visible")) setSheet(true);
    };
    box.addEventListener("focusin", onFocus);
    return () => box.removeEventListener("focusin", onFocus);
  }, [phone, sheet]);
  // Expand on a phone pulls the sheet up to full height; Collapse lets it back down.
  const wide = panelWide.value;
  const wideSeen = useRef(wide);
  useLayoutEffect(() => {
    if (wideSeen.current === wide) return;
    wideSeen.current = wide;
    if (phone) setSheet(wide);
  }, [wide]);
  // The tour on a phone pulls the sheet up too, so the panels it points at are on screen.
  const touring = tourOpen.value && !hidden;
  useLayoutEffect(() => {
    if (touring && phone) setSheet(true);
    // The tour points at the results' tabs: it opens the right panel's full detail first.
    if (touring && !panelWide.peek()) setPanelWide(true);
  }, [touring]);

  const pick = (fips) => {
    if (name === "place") navigate("place", fips);
    else {
      setPicked(fips);
      setTable(false);
    }
  };
  // The reader's pick wins; until then the map opens on the share of the baseline unless that
  // map would be one colour (`openingMeasure` in ui/map.js).
  const opening = openingMeasure(map.data);
  const measure = measurePicked.value ? mapMeasure.value : opening.measure;
  // "What this law changes" (Reform screen, ui/law-changes.js) shades the four answers.
  const lawOn = name === "reform" && lawView.value.on && LAW_REFORMS.includes(r.param) && !bp && !yearsOn && !districtView.value.on && !dialView.value;
  const law = useLawChanges(sc.state, r.param, lawOn);
  const classes = bp
    ? Object.fromEntries(bp.counties.map((c) => [c.county, c.cls]))
    : lawOn
      ? lawClasses(law.data)
    : yearsOn && proj.status === "ok"
      ? projectionClasses(proj, yearOf(proj))
      : classesFor(map.data, measure === "coverage" || any ? measure : "change");
  // The funnel's key only while a funnel stage is on the map; otherwise (fees, parking, or no
  // stage pressed yet) the usual key with its classes shows.
  const funnelShown = useFunnelShown(sc.state, mapSc.overrides);
  const funnelOn = Boolean(mapFunnel.value.reform) && funnelShown && !bp && !yearsOn && !lawOn;
  useRankKeys(map.data, (f) => pick(f), say);
  // The county table (State and Reform): its button sits in the right panel's header, since
  // it acts on the results (ui/dock.js `TableButton`).
  const toggleTable = () => {
    setTable(!table);
    setPicked("");
    if (phone) setSheet(true);
  };
  // The key's first line: what the map shows, in what unit, at what level.
  const shows = layerOf({ name, measure });
  const unitWord = shows === "homes" && any ? UNITS.find(([id]) => id === measure)?.[1] || "" : "";
  const level = view3d.value && any ? "county and tract columns" : shows === "districts" ? "by district" : "by county";
  const legendLayer = !any && !mapPending && shows === "homes" ? "" : [LAYER_WORDS[shows], unitWord, level].filter(Boolean).join(" · ");
  const Mode = modes[name];
  const legend = bp
    ? html`<${MapLegend} title="Back-test: the baseline's typical error by county" classes=${bp.map_classes}
        palette=${ERROR_COLOURS} grey=${[["is-nodata", "No back-test case"]]} />`
    : html`<${MapLegend} map=${map.data} measure=${measure} autoNote=${!measurePicked.value && opening.auto}
        layer=${legendLayer} pending=${mapPending}
        grey=${lawOn ? [] : null}
        body=${lawOn ? html`<${LawKey} state=${sc.state} reform=${r.param} />` : dialView.value ? html`<${DialKey} dv=${dialView.value} />` : districtView.value.on && !yearsOn ? html`<${DistrictKey} sc=${mapSc} />` : yearsOn ? html`<${ProjectionKey} p=${proj} />` : funnelOn && !view3d.value ? html`<${FunnelKey} state=${sc.state} overrides=${mapSc.overrides} />` : null}
        title=${view3d.value ? (any ? `Homes added per ${mapZoom.value >= TRACT_LEGEND_ZOOM && tr3.data ? "tract" : "county"} (column height; colour: class)` : "Baseline homes per county (column height)") : ""}>
        ${view3d.value && !yearsOn && !districtView.value.on && !dialView.value && html`<${ColumnLegend} map=${map.data} classes=${classes} tracts=${tr3.data} />`}
      <//>`;
  const place = stateName(sc.state);
  // The "Map" section at the top of every left panel (ui/map-shows.js); Method & data shades
  // the back-test error instead, so it has none.
  const mapSection = bp ? null : html`<${MapSection} name=${name} param=${r.param} map=${map.data} measure=${measure}
    opening=${opening.measure} state=${sc.state} overrides=${mapSc.overrides} pending=${mapPending} proj=${yearsOn ? proj : null} />`;
  // The county search, in the left panel (Place has its own there).
  const find = bp || name === "place" ? null : html`<${PanelFind} sc=${mapSc} counties=${map.data?.counties || []} onFind=${(f) => {
    hoveredCounty.value = f;
    pick(f);
  }} />`;
  // A picked district takes the right panel (ui/district-panel.js); the mode's own right panel waits.
  const dv = districtView.value;
  const districtOpen = !bp && dv.on && Boolean(dv.picked);
  useLayoutEffect(() => {
    if (districtOpen && phone) setSheet(true);
  }, [districtOpen]);
  return html`<div class=${`shell mode-${name}`} hidden=${hidden}>
    <h1 class="visually-hidden">${place}</h1>
    <${MapView} stateName=${place} outlines=${outlines.data} classes=${classes} palette=${MAP_COLOURS}
      selected=${selected} onSelect=${pick} focusPoint=${focusPoint}
      label=${bp ? `Back-test error map of ${place}. The county error table in the right panel has the same values.` : lawOn ? `Map of what this law changes in ${place}. The table in the right panel (open it from the legend) has the same values.` : ""} />
    ${!bp && html`<${HoverCard} map=${map.data} measure=${measure} proj=${yearsOn ? proj : null} />`}
    ${!bp && html`<${MapColumns} state=${sc.state} outlines=${outlines.data} mapReply=${map.data} classes=${classesFor(map.data, measure === "coverage" || any ? measure : "change")}
      tracts=${tractsOn ? tr3.data : null} points=${pts3.data} onPick=${(f) => !districtView.peek().on && pick(f)} frameState=${() => (selected ? null : stateFrame(outlines.data))} />`}
    ${!bp && html`<${MapFunnelLayer} sc=${mapSc} picked=${selected} outlines=${outlines.data} />`}
    ${!bp && html`<${DistrictLayer} sc=${mapSc} />`}
    ${yearsOn && html`<${ProjectionHatch} p=${proj} outlines=${outlines.data} />`}
    <main id=${hidden ? undefined : "main"} tabindex="-1" class=${`hud ${sheet ? "sheet-up" : ""} ${districtOpen ? "has-district" : ""}`} ref=${hud}
        data-entered=${entered ? "" : undefined}>
      <div class="hud-top">
        <${StaticNote} />
        ${name === "state" && !hidden && html`<${TourOffer} />`}
      </div>
      <div class="hud-sheet">
        ${phone &&
        html`<button type="button" class="sheet-handle" aria-expanded=${sheet ? "true" : "false"} ...${sheetDrag}>
          <span class="sheet-grip" aria-hidden="true"></span>
          <span>${sheet ? "Back to the map" : "Open the controls and results"}</span>
        </button>`}
        ${districtOpen && html`<${DistrictPanel} sc=${mapSc} />`}
        <${YearCardSlot.Provider} value=${yearsOn ? html`<${YearCard} p=${proj} picked=${selected} />` : null}>
        <${MapSectionSlot.Provider} value=${mapSection}>
          <${FindSlot.Provider} value=${find}>
            <div class="hud-mode" key=${name}>
              <${Mode} map=${map} mapScenario=${mapSc} picked=${picked} pick=${pick} close=${() => setPicked("")}
                table=${table} setTable=${setTable} toggleTable=${toggleTable} validation=${val} />
            </div>
          <//>
        <//>
        <//>
      </div>
      <div class="hud-tools">
        ${yearsOn && html`<div class="hud-timebar" data-zone="timebar"><${TimeBar} p=${proj} /></div>`}
        <div class="hud-keycol">
          <div class="hud-legend">${legend}</div>
          <div class="hud-camera"><${CameraStack} years=${yearsOn} /></div>
        </div>
      </div>
      <div class="hud-chat"><${AskBox} county=${selected} /></div>
      <p class="visually-hidden" role="status">${said}</p>
      ${touring && html`<${Tour} onClose=${() => { tourOpen.value = false; }} />`}
    </main>
  </div>`;
}

/**
 * The first-visit offer: a small note at the top of the map, "New here? Take the tour",
 * shown on the State screen until this browser has seen the tour (the tour's own flag,
 * `tourSeen()`). It never opens the tour by itself. "Not now" sets the same flag, so it
 * shows once. Starting from here puts focus on the left panel's "Take the tour" button
 * first, so focus lands there when the tour closes.
 */
function TourOffer() {
  const [gone, setGone] = useState(tourSeen);
  if (gone || tourOpen.value) return null;
  const take = () => {
    document.querySelector('.hud .tour-btn')?.focus({ preventScroll: true });
    setGone(true);
    startTour();
  };
  const dismiss = () => {
    markTourSeen();
    setGone(true);
  };
  return html`<aside class="tour-offer" aria-label="Guided tour">
    <span class="tour-offer-text">New here? A short tour shows how to read the results.</span>
    <button type="button" class="btn btn-primary btn-xs tour-offer-take" onClick=${take}>Take the tour</button>
    <button type="button" class="btn btn-ghost btn-xs tour-offer-close" onClick=${dismiss}>
      <${Icon} name="close" size=${14} /><span class="visually-hidden">Not now</span>
    </button>
  </aside>`;
}

/**
 * The legend's 3D part: the column patch at the current scale for the level in view (tracts
 * from zoom 8.2 when the scenario has tract values) and a note on what the tract level leaves
 * out.
 */
function ColumnLegend({ map, classes, tracts }) {
  const values = levelValues(map, classes || {}, tracts);
  void columnScale.value;
  const hasTracts = Object.keys(values.tract).length > 0;
  const only = tracts?.county_only && Object.keys(tracts.county_only).length > 0;
  const level = hasTracts && mapZoom.value >= TRACT_LEGEND_ZOOM ? "tract" : "county";
  return html`<div class="col-legend" data-level=${level}>
    <${ColumnPatch} mapReply=${map} values=${values} level=${level} />
    ${hasTracts && level === "county" && html`<p class="key-hint">Zoom in past the county columns to see one column per census tract.</p>`}
    ${level === "tract" && html`<p class="key-hint">One column per census tract (the tract-level reforms). Tract middles do not add up to the county's.</p>`}
    ${only && html`<p class="key-hint">Fees and parking work by county: the tract columns show the other reforms only.</p>`}
  </div>`;
}
