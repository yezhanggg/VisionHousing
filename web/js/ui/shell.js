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
 * on every screen (ui/controls.js): 1 State with the county search (`FindSlot`), 2 Reforms,
 * 3 Map (what the map colours the counties by, with the Timeline switch: ui/map-shows.js
 * `MapSection`, handed to every left dock through `MapSectionSlot`), the folded More (and, on
 * Why, Advanced), and a foot with the run's frozen-at date and id and the tour.
 * The right column holds the right panel, which holds every result in one column of one
 * width, under one row of tabs while a reform is on (the reforms on, by name · Why:
 * ui/controls.js `ResultTabs`; no row with none on; the Why tab's own controls head that
 * tab); Compare and Why end their short
 * view with "Expand", which opens the full detail under it in the same panel (`lookMore`,
 * ui/preview.js `LookMore`): the panel keeps its size and the reader scrolls. Its header holds the buttons
 * that act on the results: Story (played inside the panel, ui/story.js), "Compare with other
 * reforms" while a reform is on (ui/compare-menu.js: the comparison, from saved results) and
 * Share and export.
 * The right column stacks the results panel, then the legend
 * (`useKeyColumn` sets `--keycol-h`; on a wide screen it starts folded into one line,
 * ui/legend-bar.js, so the results get the column's height), then the camera row (zoom, fit, 2D / 3D, north), flush
 * with the 16 px right gutter. The middle column is the map's free area. On a wide screen the panels start at the top menu bar's own top edge (the
 * bar never moves), in one row with it (`placeBar`). The legend only explains. A panel that is
 * folded into its box makes its column narrower, and the map's free area grows. The shell
 * measures the zones and tells the map (`mapInsets`), so the state, or a picked county, is
 * fitted inside the free area, and the map fits again when a panel folds or is resized.
 *
 * Modes (the routes #/state, #/reform/<id> and #/compare) only change
 * what the two panels hold and what the map shades; the map is never drawn again from
 * scratch. Each mode's screen module renders its two panels (`<Dock side="left">` and
 * `<Dock side="right">`) with the map data the shell gives it:
 *
 *   State    left: the scenario switches     right: results, counties, why and limits; a
 *                                            county picked heads them (its result and profile)
 *   Reform   left: reform picker, Add to scenario, assumptions, policy dial
 *            right: the headline, decision, funnel, why and limits, evidence
 *   Compare  left: the scenario switches     right: which reform does the most, the package, the table
 *
 * The county open on the Answer is in the address (`c=` on #/state, state/store.js
 * `showCounty`), so a reload or a shared link reopens it; the old Place address
 * (#/place/<geoid>) opens the Answer with that county.
 *
 * The "Map" section switches what the counties are shaded by (`mapMeasure`): the homes added as a
 * share of each county's baseline (the default), the number of homes added,
 * or evidence coverage (api/decision.py puts each county in its class; the county table in
 * State and Reform is the twin). One palette holds every class (`MAP_COLOURS`). Until the
 * reader picks one, the map opens on the share of the baseline unless nearly every county is
 * in one of its classes; then it opens on the number of homes and the key says
 * why (`openingMeasure` in ui/map.js).
 *
 * The Timeline (ui/projection.js, off by default) shades the counties year by year, 2000 to
 * 2031, from saved files it loads only once it is on, with its time bar (Play, the year, the
 * year columns, the slider) over the bottom of the map's free area; a picked county stays
 * outlined, and other layers that draw over the counties leave their fill out while it is on.
 *
 * Clicking a county centres it and opens it in the right panel: on the Answer as the county
 * section in place of the state's results (its result, its key facts, then its profile); on
 * Compare and Why as their county panel. Esc closes it. The open county's census tracts are
 * drawn inside it, shaded by the scenario's tract classes, with a small key at the top of the
 * legend column (ui/tract-layer.js); a tract has no panel of its own, and an old link to one
 * opens its county (state/codec.js `parseRoute`).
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
 * the left panel (its line and its foot). The tool guide never starts by itself: a first visit gets a small offer under the top bar (ui/topbar.js, ui/tour.js `TourOffer`); `tour=1` in the address starts it (`useGuide`), and so do the "?" by the map buttons and the left panel's Tour; when it ends the tool goes back as it was.
 */
import { BENCHMARK_IDS, offeredIn, reformById } from "../content/reforms.js";
import { stateName } from "../content/states.js";
import { api } from "../lib/api.js";
import { useJson, useMap, useRun } from "../lib/data.js";
import { html, useEffect, useId, useLayoutEffect, useRef, useState } from "../lib/html.js";
import { useMemo } from "preact/hooks";
import { closeCounty, engage, engaged, hash, legendMin, lookMore, panelSize, prefs, route, scenario, setLookMore, setReforms, showCounty, startTour, storyOpen, tourAsked, tourOpen } from "../state/store.js";
import { useMedia } from "./bits.js";
import { AskBox } from "./ask.js";
import { Icon } from "./icons.js";
import { ColumnPatch, columnScale, DialKey, levelValues, MapColumns, TRACT_LEGEND_ZOOM } from "./columns.js";
import { DistrictFind, DistrictKey, DistrictLayer } from "./districts-layer.js";
import { DistrictPanel } from "./district-panel.js";
import { classesFor, ERROR_COLOURS, knownMeasure, MAP_COLOURS, MapLegend, mapInsets, MapView, openingMeasure, stateFrame } from "./map.js";
import { FunnelKey, MapFunnelLayer, useFunnelShown } from "./map-funnel.js";
import { TractKey, TractLayer } from "./tract-layer.js";
import { dialView, districtView, mapFunnel, mapZoom, timelineView, view3d } from "./map-state.js";
import { keySwatches, LEGEND_PANEL_ID, LegendBar } from "./legend-bar.js";
import { focusClass, hoveredCounty, hoverPoint, mapMeasure, measurePicked } from "./panel.js";
import { HoverRing, ringSentence } from "./hover-ring.js";
import { TimeBar, timelineClasses, timelineFace, timelineKey, useTimeline } from "./projection.js";
import { CameraStack, LAYER_WORDS, layerOf, MapSection, UNITS } from "./map-shows.js";
import { FindSlot, MapSectionSlot, phoneChange } from "./dock.js";
import { StaticNote } from "./static-note.js";
import { mapNotMeasured } from "./tod-status.js";
import { stepsFor, Tour } from "./tour.js";
import { LAW_REFORMS, LawKey, lawClasses, lawView, useLawChanges } from "./law-changes.js";

/**
 * The scenario the map shades in each mode. A state bill opened in a state that does not offer
 * it is never asked for (the engine refuses it there): the map keeps the scenario.
 */
function mapScenario(name, param, sc) {
  const reform = name === "reform" && offeredIn(param, sc.state) ? reformById(param) : null;
  if (reform) return { state: sc.state, reforms: [reform.id], overrides: sc.overrides, preset: sc.preset };
  if (name === "compare") return { state: sc.state, reforms: [...BENCHMARK_IDS], overrides: sc.overrides, preset: sc.preset };
  return sc;
}

/**
 * The top menu bar and the panels' top edge. The bar never moves (it is the same box on every
 * page, centred 16 px from the top). On a wide screen the panels start at the bar's own top
 * edge, in one row with it (`body.bar-in-row`, css/shell.css). Where a panel reaches under the
 * bar (a panel dragged wide can), the bar sits over that panel's header, and the header keeps
 * its words clear of it: `--bar-clear` is the room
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
        // The map's free area ends at the sheet at rest: a sheet pulled up or being dragged
        // covers the map for a while and does not refit it (css/layout.css).
        const sheetEl = box.querySelector(".hud-sheet");
        if (box.classList.contains("sheet-up") || sheetEl?.style.height) {
          if (mapInsets.peek()) return;
        }
        // The free area also ends above the legend, the camera row and the Ask box, which
        // sit on the map over the sheet's top: the state is never fitted under them.
        const tops = [".hud-sheet", ".hud-keycol", ".hud-chat"].map((sel) => laid(sel)?.top).filter((t) => Number.isFinite(t));
        const low = tops.length ? Math.min(...tops) : null;
        const was = mapInsets.peek();
        const next = { top: barBottom ? Math.round(barBottom) : 56, bottom: low !== null ? Math.round(H - low) : Math.round(H * 0.4), left: 0, right: 0, w: W, h: H };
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
      // The timeline's bar (while it is on) sits over the bottom of the free area: the state is
      // fitted above it.
      const tbar = laid('[data-zone="timebar"]');
      const next = {
        left: left.length ? Math.round(Math.max(...left.map((r) => r.right))) : 0,
        right: rbox ? Math.round(W - rbox.left) : 0,
        top: Math.round(barBottom),
        bottom: Math.max(folded && cam ? Math.round(H - cam.top) : 0, tbar ? Math.round(H - tbar.top) : 0),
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
    // While the map reply for a new state or scenario is on its way the legend shows fewer,
    // grey rows; it keeps the height it had (a min-height pin), so the legend's top edge and
    // the right panel's bottom edge above it do not jump up and back down. The pin is lifted
    // when the reply is in.
    let settled = 0;
    const write = () => {
      const key = foot.querySelector(".map-legend");
      // A folded legend (its region hidden) has no height to keep.
      if (key && key.offsetParent !== null) {
        if (key.classList.contains("is-pending")) {
          if (settled && !key.style.minHeight) key.style.minHeight = `${settled}px`;
        } else {
          if (key.style.minHeight) key.style.minHeight = "";
          settled = key.offsetHeight;
        }
      }
      const h = Math.ceil(foot.getBoundingClientRect().height);
      const was = box.style.getPropertyValue("--keycol-h");
      if (was !== `${h}px`) box.style.setProperty("--keycol-h", `${h}px`);
    };
    write();
    const ro = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(write);
    ro?.observe(foot);
    // The pending mark comes and goes without a size change of its own: watch it too.
    const mo = typeof MutationObserver === "undefined" ? null : new MutationObserver(write);
    mo?.observe(foot, { subtree: true, attributes: true, attributeFilter: ["class"], childList: true });
    return () => {
      ro?.disconnect();
      mo?.disconnect();
    };
  }, []);
}

/**
 * The right panel's dragged widths (state/store.js `panelSize`, set by the grip on its left
 * edge, ui/dock.js `PanelGrip`) as custom properties on the grid; css/shell.css turns them into
 * the column's width, capped so the map keeps its free area. Written as properties (not a style
 * string), so `--keycol-h` and the grip's own writes during a drag are left alone.
 */
function usePanelSize(hud) {
  const size = panelSize.value;
  useLayoutEffect(() => {
    const box = hud.current;
    if (!box) return;
    for (const [form, prop, attr] of [["preview", "--rw-user-narrow", "data-rw-narrow"]]) {
      if (size[form]) {
        box.style.setProperty(prop, `${size[form]}px`);
        box.setAttribute(attr, "");
      } else {
        box.style.removeProperty(prop);
        box.removeAttribute(attr);
      }
    }
  }, [size.preview]);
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
 * The search, in the left panel under the screen switch (a control, so it sits with the other
 * controls; handed to the left dock through `FindSlot`): "Find a county" (or "Find my
 * district" while the district layer is on). A county found opens on the Answer.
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

/** The counties whose names match the text: exact first, then starts-with, then contains. */
export function countyMatches(counties, text, max = 8) {
  const want = String(text || "").trim().toLowerCase();
  if (!want) return [];
  const named = counties.map((c) => [c, String(c.name || "").toLowerCase()]);
  const seen = new Set();
  const out = [];
  for (const test of [(n) => n === want, (n) => n.startsWith(want), (n) => n.includes(want)]) {
    for (const [c, n] of named) {
      if (out.length >= max) return out;
      if (!seen.has(c.fips) && test(n)) {
        seen.add(c.fips);
        out.push(c);
      }
    }
  }
  return out;
}

/**
 * The search box: typing shows a short list of matching counties under it (at most eight,
 * inside the panel); Up / Down move, Enter or a click opens one, Esc closes the list.
 */
function MapFind({ counties = [], onFind }) {
  const box = useRef(null);
  const id = useId();
  const [none, setNone] = useState("");
  const [q, setQ] = useState("");
  const [open, setOpen] = useState(false);
  const [at, setAt] = useState(0);
  const closing = useRef(0);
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
  const list = countyMatches(counties, q);
  const pick = (hit) => {
    setNone("");
    setQ("");
    setOpen(false);
    onFind(hit.fips);
  };
  const go = (text) => {
    const want = String(text || "").trim();
    const hit = list[at] || findCounty(counties, want);
    if (hit) pick(hit);
    else if (want) {
      setOpen(false);
      setNone(`No county matches "${want}"`);
    }
  };
  const shown = open && q.trim() && list.length > 0;
  const optId = (i) => `${id}-opt-${i}`;
  return html`<div class="map-find">
    <${Icon} name="search" size=${14} />
    <label class="visually-hidden" for=${id}>Find a county (press / to jump here)</label>
    <input ref=${box} id=${id} type="search" class="map-find-input" placeholder="Find a county  /" autocomplete="off"
      role="combobox" aria-autocomplete="list" aria-expanded=${shown ? "true" : "false"} aria-controls=${`${id}-list`}
      aria-activedescendant=${shown ? optId(at) : undefined}
      aria-describedby=${none ? `${id}-none` : undefined} value=${q}
      onInput=${(e) => {
        setQ(e.currentTarget.value);
        setAt(0);
        setOpen(true);
        if (none) setNone("");
      }}
      onFocus=${() => setOpen(true)}
      onBlur=${() => {
        clearTimeout(closing.current);
        closing.current = setTimeout(() => setOpen(false), 150);
      }}
      onKeyDown=${(e) => {
        if (e.key === "ArrowDown" && list.length) {
          e.preventDefault();
          setOpen(true);
          setAt((i) => Math.min(list.length - 1, i + 1));
        } else if (e.key === "ArrowUp" && list.length) {
          e.preventDefault();
          setAt((i) => Math.max(0, i - 1));
        } else if (e.key === "Enter") {
          e.preventDefault();
          go(e.currentTarget.value);
        } else if (e.key === "Escape") {
          if (shown) setOpen(false);
          else e.currentTarget.blur();
        }
      }} />
    ${shown &&
    html`<ul class="county-find-list" id=${`${id}-list`} role="listbox" aria-label="Matching counties" data-testid="county-find-list">
      ${list.map((c, i) => html`<li id=${optId(i)} role="option" aria-selected=${i === at ? "true" : "false"}
          class=${`county-find-opt ${i === at ? "is-on" : ""}`} onMouseDown=${(e) => {
            e.preventDefault();
            pick(c);
          }} onMouseEnter=${() => setAt(i)}>${c.name}</li>`)}
    </ul>`}
    <span class="map-find-none" id=${`${id}-none`} role="status" data-testid="map-find-none">${none}</span>
  </div>`;
}

/**
 * Step through the counties by rank with Left / Right while the map has focus (the hover ring,
 * ui/hover-ring.js, follows); Enter opens the county; Esc lets go.
 *
 * The county outlines come from a file and can be drawn before the map reply (the counties'
 * numbers, an engine request that may wait its turn: lib/api.js `engineSlot`). A Left / Right
 * pressed in that gap is not lost and does not pan the map: it is kept (with a short spoken
 * "loading" line) and taken as soon as the counties arrive.
 */
function useRankKeys(map, pick, say) {
  const early = useRef(0);
  const ranked = useMemo(() => {
    const rows = map?.counties || [];
    const any = (map?.reforms?.length || 0) > 0;
    return [...rows].sort((a, b) => ((any ? b.added?.p50 : b.baseline?.p50) ?? -1) - ((any ? a.added?.p50 : a.baseline?.p50) ?? -1));
  }, [map]);
  useEffect(() => {
    const any = (map?.reforms?.length || 0) > 0;
    const step = (by) => {
      const at = ranked.findIndex((c) => c.fips === hoveredCounty.peek());
      const n = ranked.length;
      // From no county: Right goes to the first, Left to the last (round the ends).
      const from = at >= 0 ? at : by > 0 ? -1 : 0;
      const next = (((from + by) % n) + n) % n;
      const row = ranked[next];
      hoveredCounty.value = row.fips;
      // Say the county reached (the hover card is drawing only): its name, the engine's
      // likely range and what the card's ring shows (ui/hover-ring.js), once per key press.
      const v = any ? row.added : row.baseline;
      say(`${row.name}, ${next + 1} of ${n}${v?.shown ? `. ${any ? "Homes added" : "Baseline homes"}: ${v.shown.p10} to ${v.shown.p90}` : ""}. ${ringSentence(row.fips)}Enter opens it.`);
    };
    // Keys pressed before the counties arrived: taken now, as one move.
    if (early.current && ranked.length) {
      const by = early.current;
      early.current = 0;
      step(by);
    }
    const onKey = (e) => {
      if (!e.target?.closest?.(".map-canvas") || e.altKey || e.metaKey || e.ctrlKey || e.shiftKey) return;
      if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
        e.preventDefault();
        e.stopPropagation();
        const by = e.key === "ArrowRight" ? 1 : -1;
        if (!ranked.length) {
          if (!early.current) say("The counties are still loading; the map steps to one as soon as they arrive.");
          early.current += by;
          return;
        }
        step(by);
        return;
      }
      if (!ranked.length) return;
      const at = ranked.findIndex((c) => c.fips === hoveredCounty.peek());
      if (e.key === "Enter" && at >= 0) {
        e.preventDefault();
        pick(ranked[at].fips);
      } else if (e.key === "Escape" && hoveredCounty.peek()) {
        hoveredCounty.value = "";
      }
    };
    // Capture: the map's own keys (arrows pan) come after this.
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [ranked, pick, say]);
}

/**
 * The keyboard path through the floating zones, in reading order: the top menu bar, the notes
 * at the top of the map, the left panel (with the search and its "Map" section), the map, the
 * right panel, the legend and the camera row under it, the chat. Tab moves as usual inside a
 * zone; at a zone's last stop it goes to the next zone's first (Shift+Tab: back). The DOM
 * order alone cannot give this, because the map stays mounted outside the panels. Phones
 * keep the DOM order (the panels are one sheet there).
 */
const ZONES = [".site-bar", ".tour-offer", ".hud-top", '[data-zone="left"]', ".map-canvas", ".hud-timebar", '[data-zone="right"]', ".hud-legend", ".hud-camera", ".hud-chat"];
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
      const zones = ZONES.map((sel) => (sel === ".site-bar" || sel === ".tour-offer" ? document : shell).querySelector(sel));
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
  usePanelSize(hud);
  const entered = useEnteredOnce();
  // The bar joins the panels' row before the first paint, and again when a panel folds.
  const folds = `${prefs.value.leftMin}|${prefs.value.rightMin}`;
  useLayoutEffect(() => {
    placeBar(hud.current, !hidden);
  }, [hidden, folds, name]);
  useEffect(() => () => placeBar(null, false), []);
  useZoneTab(!phone && !hidden);
  const sheetDrag = useSheetDrag(hud, sheet, setSheet);

  const mapSc = mapScenario(name, r.param, sc);
  const given = useMap(mapSc);
  // One reform on that its run says is not measured in this state (`status_views.<key>.shown`
  // false): every county is hatched "Not measured" and reads it in the key, the hover card and
  // the lists, never shaded or ranked by its zeros. The run is the one the screen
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
  // The Answer: the county in the address (`c=`) is the one open. Compare and Why keep their
  // own pick (`picked`), not in the address.
  const placeId = name === "state" ? r.county : "";
  const selected = name === "state" ? placeId : picked;
  // The county open in the right panel: the address's on the Answer, the pick elsewhere.
  const open = name === "state" ? placeId : picked;
  const closeOpen = () => (name === "state" ? closeCounty() : setPicked(""));
  // The 3D view's tract columns: the points once per state, the values per scenario.
  const three = view3d.value && !bp;
  const pts3 = useJson(three ? `tract-points:${sc.state}` : "", () => api.tractPoints(sc.state));
  const tractsOn = three && (mapSc.reforms?.length || 0) > 0;
  const tr3 = useJson(tractsOn ? `tracts:${sc.state}:${JSON.stringify(mapSc.reforms)}:${JSON.stringify(mapSc.overrides || {})}` : "",
    () => api.stateTracts(sc.state, mapSc.reforms, mapSc.overrides));

  // The Timeline (ui/projection.js): its files load only while it is on.
  const timeOn = timelineView.value.on && !bp;
  const tl = useTimeline(sc.state, mapSc.reforms || [], timeOn);
  const tlOk = timeOn && tl.status === "ok";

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
    if (!open) return undefined;
    const onKey = (e) => {
      if (e.key !== "Escape" || e.defaultPrevented) return;
      if (e.target?.closest?.("input, select, textarea, [role=menu], .pop-panel")) return;
      closeOpen();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, name]);
  useEffect(() => () => {
    hoveredCounty.value = "";
    hoverPoint.value = null;
  }, []);
  // A county picked on a phone pulls the sheet up so its panel shows (one already in the
  // address when the page opens leaves the sheet as it is: the map shows first).
  const seenOpen = useRef(false);
  useLayoutEffect(() => {
    if (seenOpen.current && open && phone) setSheet(true);
    seenOpen.current = true;
  }, [open]);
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
  // The tool guide (ui/tour.js): its steps act on the tool through `guide`, and the tool goes
  // back exactly as it was when it ends.
  const touring = tourOpen.value && !hidden;
  const guide = useGuide({ touring, hidden, phone, sheet, setSheet, map: map.data });
  const guideSteps = useMemo(() => stepsFor(phone), [phone]);

  const pick = (fips) => {
    // Picking a county on the map or in a list is an action: the results open on it. On the
    // Answer it opens in the address (the Answer's county section); elsewhere in the screen.
    engage();
    if (name === "state") showCounty(fips);
    else setPicked(fips);
    setTable(false);
  };
  // The reader's pick wins; until then the map opens on the share of the baseline unless that
  // map would be one colour (`openingMeasure` in ui/map.js).
  const opening = openingMeasure(map.data);
  const measure = measurePicked.value ? knownMeasure(mapMeasure.value) : opening.measure;
  // "What this law changes" (Reform screen, ui/law-changes.js) shades the four answers.
  // The Reform screen's reform, when this state offers it ("" for a state bill elsewhere).
  const shownReform = name === "reform" && offeredIn(r.param, sc.state) ? r.param : "";
  const lawOn = name === "reform" && lawView.value.on && LAW_REFORMS.includes(shownReform) && !bp && !districtView.value.on && !dialView.value;
  const law = useLawChanges(sc.state, shownReform, lawOn);
  const classes = bp
    ? Object.fromEntries(bp.counties.map((c) => [c.county, c.cls]))
    : tlOk
      ? timelineClasses(tl)
      : lawOn
      ? lawClasses(law.data)
      : classesFor(map.data, measure === "coverage" || any ? measure : "change");
  // The funnel's key only while a funnel stage is on the map; otherwise (fees, parking, or no
  // stage pressed yet) the usual key with its classes shows.
  const funnelShown = useFunnelShown(sc.state, mapSc.overrides);
  const funnelOn = Boolean(mapFunnel.value.reform) && funnelShown && !bp && !lawOn;
  useRankKeys(map.data, (f) => pick(f), say);
  // The county table (State and Reform): its button sits in the right panel's header, since
  // it acts on the results (ui/dock.js `TableButton`).
  const toggleTable = () => {
    setTable(!table);
    closeOpen();
    if (phone) setSheet(true);
  };
  // The key's first line: what the map shows, in what unit, at what level.
  const shows = layerOf({ name, measure });
  const unitWord = shows === "homes" && any ? UNITS.find(([id]) => id === measure)?.[1] || "" : "";
  const level = view3d.value && any ? "county and tract columns" : shows === "districts" ? "by district" : "by county";
  // On Compare the map asks for all five reforms together. The key says so only when the map
  // reply in view covers that package (its own `reforms`); a reply still from the screen before
  // (one reform), kept while the package's map loads, is named as what it is.
  const shownIds = map.data?.reforms || [];
  const package5 = shownIds.length === BENCHMARK_IDS.length && (mapSc.reforms || []).every((k) => shownIds.includes(k));
  const scope = name === "compare" && shows === "homes" && any
    ? package5 ? "all five reforms together" : shownIds.length === 1 ? `${reformById(shownIds[0])?.name || shownIds[0]} only` : `${shownIds.length} reforms together`
    : "";
  const legendLayer = !any && !mapPending && shows === "homes" ? "" : [LAYER_WORDS[shows], scope, unitWord, level].filter(Boolean).join(" · ");
  // Reforms are on but no map came (a mix the static site does not carry): the key says so,
  // not "No reform on".
  const offSite = !any && !mapPending && (mapSc.reforms || []).length > 0;
  const Mode = modes[name];
  const tlKey = tlOk ? timelineKey(tl) : null;
  const legend = bp
    ? html`<${MapLegend} title="Back-test: the baseline's typical error by county" classes=${bp.map_classes}
        palette=${ERROR_COLOURS} grey=${[["is-nodata", "No back-test case"]]} />`
    : tlKey
    ? html`<${MapLegend} title=${tlKey.title} classes=${tlKey.classes} palette=${MAP_COLOURS} layer=${tlKey.layer} />`
    : html`<${MapLegend} map=${map.data} measure=${measure} autoNote=${!measurePicked.value && opening.auto}
        layer=${legendLayer} pending=${mapPending} offSite=${offSite}
        grey=${lawOn ? [] : null}
        body=${lawOn ? html`<${LawKey} state=${sc.state} reform=${shownReform} />` : dialView.value ? html`<${DialKey} dv=${dialView.value} />` : districtView.value.on ? html`<${DistrictKey} sc=${mapSc} />` : funnelOn && !view3d.value ? html`<${FunnelKey} state=${sc.state} overrides=${mapSc.overrides} />` : null}
        title=${view3d.value ? (any ? `Homes added per ${mapZoom.value >= TRACT_LEGEND_ZOOM && tr3.data ? "tract" : "county"} (column height; colour: class)` : "Baseline homes per county (column height)") : ""}>
        ${view3d.value && !districtView.value.on && !dialView.value && html`<${ColumnLegend} map=${map.data} classes=${classes} tracts=${tr3.data} />`}
      <//>`;
  // The folded legend's one line (ui/legend-bar.js): the plain key's colour classes, or, for a
  // key of its own (the law view, the dial, districts, a funnel stage), its line of what the map shades. A wide screen starts folded; a phone shows the
  // legend's compact row until the reader folds it (state/store.js `legendMin`).
  const ownKey = lawOn || Boolean(dialView.value) || districtView.value.on || (funnelOn && !view3d.value);
  const barSwatches = bp
    ? keySwatches({ classes: bp.map_classes, palette: ERROR_COLOURS })
    : tlKey
    ? keySwatches({ classes: tlKey.classes, palette: MAP_COLOURS })
    : ownKey ? [] : keySwatches({ map: map.data, measure });
  const legendFolded = legendMin.value ?? !phone;
  const place = stateName(sc.state);
  // The "Map" section, 3 Map in every left panel (ui/map-shows.js); the Methods & GitHub page
  // shades the back-test error instead, so it has none.
  const mapSection = bp ? null : html`<${MapSection} name=${name} param=${name === "reform" ? shownReform : r.param} map=${map.data} measure=${measure}
    opening=${opening.measure} state=${sc.state} pending=${mapPending} />`;
  // The county search, in the left panel on every screen (a county found opens on the Answer
  // there, and in the screen's own county panel on Compare and Why).
  const find = bp ? null : html`<${PanelFind} sc=${mapSc} counties=${map.data?.counties || []} onFind=${(f) => {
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
    <${MapView} stateName=${place} outlines=${outlines.data} classes=${classes} palette=${MAP_COLOURS}
      selected=${selected} onSelect=${pick} outlinesFailed=${Boolean(outlines.error)}
      label=${bp ? `Back-test error map of ${place}. The county error table in the right panel has the same values.` : lawOn ? `Map of what this law changes in ${place}. The table in the right panel (open it from the legend) has the same values.` : ""} />
    ${!bp && html`<${HoverRing} map=${map.data} measure=${measure} own=${tlOk ? timelineFace(tl) : null} />`}
    ${!bp && html`<${MapColumns} state=${sc.state} outlines=${outlines.data} mapReply=${map.data} classes=${classesFor(map.data, measure === "coverage" || any ? measure : "change")}
      tracts=${tractsOn ? tr3.data : null} points=${pts3.data} onPick=${(f) => !districtView.peek().on && pick(f)} frameState=${() => (selected ? null : stateFrame(outlines.data))} />`}
    ${!bp && html`<${MapFunnelLayer} sc=${mapSc} picked=${selected} outlines=${outlines.data} />`}
    ${!bp && html`<${TractLayer} sc=${mapSc} picked=${selected} map=${map.data} off=${funnelOn || lawOn || timeOn} />`}
    ${!bp && html`<${DistrictLayer} sc=${mapSc} />`}
    <main id=${hidden ? undefined : "main"} tabindex="-1" class=${`hud ${sheet ? "sheet-up" : ""} ${districtOpen ? "has-district" : ""}`} ref=${hud}
        data-entered=${entered ? "" : undefined}>
      <h1 class="visually-hidden" data-testid="tool-h1">${place}</h1>
      <div class="hud-top">
        <${StaticNote} />
      </div>
      <div class="hud-sheet">
        ${phone &&
        html`<button type="button" class="sheet-handle" aria-expanded=${sheet ? "true" : "false"} ...${sheetDrag}>
          <span class="sheet-grip" aria-hidden="true"></span>
          <span>${sheet ? "Back to the map" : "Open the controls and results"}</span>
        </button>`}
        ${districtOpen && html`<${DistrictPanel} sc=${mapSc} />`}
        <${MapSectionSlot.Provider} value=${mapSection}>
          <${FindSlot.Provider} value=${find}>
            <div class="hud-mode" key=${name}>
              <${Mode} map=${map} mapScenario=${mapSc} picked=${open} pick=${pick} close=${closeOpen}
                table=${table} setTable=${setTable} toggleTable=${toggleTable} validation=${val} />
            </div>
          <//>
        <//>
      </div>
      <div class="hud-tools">
        ${timeOn && html`<div class="hud-timebar" data-zone="timebar"><${TimeBar} t=${tl} /></div>`}
        <div class="hud-keycol">
          <${TractKey} />
          <div class="hud-legend">
            ${legendFolded && html`<${LegendBar} swatches=${barSwatches} layer=${bp ? "Back-test: the baseline's typical error by county" : tlKey ? tlKey.layer : legendLayer || (offSite ? "No map for this mix here" : "")} />`}
            <div class="legend-panel" id=${LEGEND_PANEL_ID} hidden=${legendFolded}>${legend}</div>
          </div>
          <div class="hud-camera"><${CameraStack} /></div>
        </div>
      </div>
      <div class="hud-chat"><${AskBox} county=${selected} /></div>
      <p class="visually-hidden" role="status">${said}</p>
      ${touring && html`<${Tour} steps=${guideSteps} ctx=${guide.ctx} onClose=${guide.close} />`}
    </main>
  </div>`;
}

/**
 * The tool guide's host. It starts the guide when the address asked for it (`tour=1`); a first
 * visit only gets the offer under the top bar (ui/topbar.js). When the guide opens it notes how
 * the tool looks (the address, so the screen, state and reforms; whether the results were
 * open; Preview or Expanded; the phone sheet); its steps may switch a reform on, open the
 * results, point at a county or move the sheet (`ctx`); when it closes, everything goes back as
 * it was.
 */
function useGuide({ touring, hidden, phone, sheet, setSheet, map }) {
  const before = useRef(null);
  const live = useRef({});
  live.current = { sheet, setSheet, phone, map };
  // `tour=1`: start once the tool is on screen.
  const asked = useRef(false);
  useEffect(() => {
    if (hidden || asked.current) return undefined;
    asked.current = true;
    if (!tourAsked) return undefined;
    const t = setTimeout(() => startTour(), 700);
    return () => clearTimeout(t);
  }, [hidden]);
  // Note how the tool looks when the guide opens.
  useLayoutEffect(() => {
    if (touring && !before.current) {
      before.current = { hash: location.hash, engaged: engaged.peek(), more: lookMore.peek(), sheet: live.current.sheet, hover: hoveredCounty.peek() };
    }
  }, [touring]);
  const pointed = useRef(false);
  const ctx = {
    sheet: (up) => {
      if (!live.current.phone) return;
      live.current.setSheet(up);
      // The controls fold into the sheet's "Change" line on a phone: the guide opens them.
      if (up) phoneChange.value = true;
    },
    reformOn: () => {
      if (!scenario.peek().reforms.length) setReforms(["adu"]);
    },
    results: () => engage(),
    // The county with the most homes added (the map reply's own ranking), so its circle shows.
    pointAt: () => {
      const m = live.current.map;
      const list = m?.counties || [];
      const best = [...list].sort((a, b) => (b.added?.p50 ?? b.baseline?.p50 ?? 0) - (a.added?.p50 ?? a.baseline?.p50 ?? 0))[0];
      if (best) {
        pointed.current = true;
        hoveredCounty.value = best.fips;
      }
    },
  };
  // Any other step lets go of the county the guide pointed at.
  const wrap = Object.fromEntries(Object.entries(ctx).map(([k, f]) => [k, (...a) => {
    if (k !== "pointAt" && pointed.current) {
      pointed.current = false;
      hoveredCounty.value = "";
    }
    return f(...a);
  }]));
  const close = () => {
    tourOpen.value = false;
    const b = before.current;
    before.current = null;
    if (pointed.current) hoveredCounty.value = b?.hover || "";
    pointed.current = false;
    if (!b) return;
    if (location.hash !== b.hash) {
      history.replaceState(null, "", b.hash);
      hash.value = location.hash;
    }
    if (engaged.peek() !== b.engaged) engaged.value = b.engaged;
    if (lookMore.peek() !== b.more) setLookMore(b.more);
    if (live.current.phone && live.current.sheet !== b.sheet) live.current.setSheet(b.sheet);
  };
  return { ctx: wrap, close };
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
