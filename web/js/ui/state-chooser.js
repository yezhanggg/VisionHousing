/**
 * The state chooser, in section "1 State" of the left panel (ui/controls.js).
 *
 *   ┌ the US as squares ───────┐  ┌ wheel ────────────────┐
 *   │ one square per state,    │  │   Maine     thin data │
 *   │ covered states coloured, │  │   Massachusetts       │
 *   │ the others grey; the     │  │ ▌ Michigan  thin data │  ← the band: the state in view
 *   │ state in view dark       │  │   North Carolina      │
 *   └──────────────────────────┘  │   Ohio      thin data │
 *                                 └───────────────────────┘
 *   a "thin data" state in view: its note, one line under them
 *
 * - The covered states are exactly the server's state list (GET /api/v1/states, or
 *   states.json on the static site), so a state added there appears here by itself: coloured on
 *   the tiles and as a wheel row. Testland and the demo state are listed only while one of them
 *   is the state in view (or the build has no real state); then it is a row only, at the end of
 *   the wheel ("Testland (demo)").
 * - The wheel is a short list that scrolls and snaps one row at a time; the row in the band is
 *   the state in view. Scrolling picks the state in the band only once the scrolling has stopped
 *   for a moment (a short pause after the last scroll, a shorter one after `scrollend`), so
 *   turning the wheel past five states starts one run, not five. A press on a row brings it to the band and picks it at once. The keyboard: one Tab
 *   stop (a listbox); Up / Down move one row, Home / End to the ends, each picked after the same
 *   short pause; Enter picks the row in the band at once.
 * - The tiles are a drawing aid for the pointer: each covered square is pressable and named in
 *   its tooltip; the grey ones do nothing. A tile press turns the wheel to that state.
 * - On a phone (or a panel too narrow for both) the tiles are left out; the wheel stays.
 *
 * The tile layout is a plain grid placement (columns and rows, roughly where each state sits),
 * not a map drawn from data: no outline, number or measure is read or shown here.
 */
import "../../css/state-chooser.css";
import { TESTLAND, THIN, stateName } from "../content/states.js";
import { api } from "../lib/api.js";
import { useJson } from "../lib/data.js";
import { html, useEffect, useLayoutEffect, useRef, useState } from "../lib/html.js";
import { engage, updateScenario } from "../state/store.js";
import { reducedMotion } from "./motion.js";

/** Each state's square: [code, column, row] on an 11 x 8 grid (Alaska and Hawaii at the left). */
export const TILES = [
  ["ME", 10, 0],
  ["AK", 0, 1], ["WI", 5, 1], ["VT", 9, 1], ["NH", 10, 1],
  ["WA", 0, 2], ["ID", 1, 2], ["MT", 2, 2], ["ND", 3, 2], ["MN", 4, 2], ["IL", 5, 2], ["MI", 6, 2], ["NY", 8, 2], ["MA", 9, 2],
  ["OR", 0, 3], ["NV", 1, 3], ["WY", 2, 3], ["SD", 3, 3], ["IA", 4, 3], ["IN", 5, 3], ["OH", 6, 3], ["PA", 7, 3], ["NJ", 8, 3], ["CT", 9, 3], ["RI", 10, 3],
  ["CA", 0, 4], ["UT", 1, 4], ["CO", 2, 4], ["NE", 3, 4], ["MO", 4, 4], ["KY", 5, 4], ["WV", 6, 4], ["VA", 7, 4], ["MD", 8, 4], ["DE", 9, 4],
  ["AZ", 1, 5], ["NM", 2, 5], ["KS", 3, 5], ["AR", 4, 5], ["TN", 5, 5], ["NC", 6, 5], ["SC", 7, 5], ["DC", 8, 5],
  ["OK", 3, 6], ["LA", 4, 6], ["MS", 5, 6], ["AL", 6, 6], ["GA", 7, 6],
  ["HI", 0, 7], ["TX", 3, 7], ["FL", 8, 7],
];

/** One wheel row's height in px (css/state-chooser.css `--sc-row`; taller on a phone, so it is
 * read from the drawn row), and the rows in view. */
export const ROW = 28;
const rowH = (el) => el?.querySelector(".sc-row")?.offsetHeight || ROW;

/** How far a row tilts at the wheel's top and bottom edges (degrees), and how dim it gets. */
const TILT_DEG = 42;
const TILT_DIM = 0.45;

/**
 * Tilt and dim each row of the wheel `el` by where it sits: flat and full in the middle (the
 * band), turned back toward the edges, as on a turning wheel. Wide screens without reduced
 * motion only (css/state-chooser.css gives the box its perspective there); elsewhere the rows
 * stay flat. Inline transform and opacity, so no animation keeps running at rest.
 */
function tilt(el) {
  if (!el) return;
  const on = typeof matchMedia === "function" &&
    matchMedia("(min-width: 768px) and (prefers-reduced-motion: no-preference)").matches;
  const box = el.clientHeight;
  for (const row of el.querySelectorAll(".sc-row")) {
    if (!on || !box) {
      row.style.transform = "";
      row.style.opacity = "";
      continue;
    }
    const h = row.offsetHeight;
    // 0 as the row comes in at the bottom, 1/2 in the middle, 1 as it leaves at the top.
    const p = Math.min(1, Math.max(0, (box - (row.offsetTop - el.scrollTop)) / (box + h)));
    row.style.transform = `rotateX(${(TILT_DEG * (1 - 2 * p)).toFixed(2)}deg)`;
    row.style.opacity = (TILT_DIM + (1 - TILT_DIM) * (1 - Math.abs(2 * p - 1))).toFixed(3);
  }
}
export const ROWS_IN_VIEW = 5;
/** The pause after the last scroll or key before the state in the band is picked (ms), and
 * after the scroll's own end (`scrollend`). */
export const SETTLE_MS = 300;
export const SETTLE_END_MS = 180;

/** A covered state's name and tag words, as the rows and tiles show them. */
function entryOf(s) {
  const testland = s.code === TESTLAND[0];
  const full = testland ? TESTLAND[1] : stateName(s.code);
  const name = testland ? "Testland (demo)" : full;
  return { code: s.code, name, full, tag: s.thin ? THIN.tag : "", thin: Boolean(s.thin), demo: Boolean(testland || s.synthetic) };
}

/** The wheel's order: the real states by name, then the demo states. */
function ordered(list) {
  return [...list].sort((a, b) => Number(a.demo) - Number(b.demo) || a.name.localeCompare(b.name));
}

const clampTo = (n, i) => Math.min(n - 1, Math.max(0, i));

/**
 * What "thin data" means, for a row's tooltip: the note, then for the state in view the run's
 * own words for its baseline range (`evidence.baseline.range_words`, e.g. no back-test count yet).
 */
export function thinTip(s, state, words = "") {
  return s.code === state && words ? `${THIN.note} ${words}` : THIN.note;
}

export function StateChooser({ state, words = "" }) {
  const list = useJson("states", () => api.states());
  const got = list.data?.states || [];
  const entries = got.map(entryOf);
  // Testland and the demo state are for tests and offline demos: listed only while one is the
  // state in view, or when the build has no real state at all.
  const covered = entries.some((s) => !s.demo) ? entries.filter((s) => !s.demo || s.code === state) : entries;
  // The state in the address is always offered, even if the list has not come (or lacks it).
  const all = covered.some((s) => s.code === state)
    ? covered
    : [...covered, { code: state, name: stateName(state), full: stateName(state), tag: "", thin: false, demo: false }];
  const rows = ordered(all);
  const byCode = Object.fromEntries(all.map((s) => [s.code, s]));
  const now = byCode[state];
  const at = Math.max(0, rows.findIndex((s) => s.code === state));
  const wheel = useRef(null);
  // The row in the band while the wheel turns (before it is picked).
  const [band, setBand] = useState(at);
  const timer = useRef(0);
  // The row a turn by key, press or link is heading to (null while the reader turns the wheel by
  // hand). Until the wheel is there, that row stays in the band and is the one the pause picks:
  // a scroll still running from an earlier turn, or a turn the browser drops (one pressed before
  // the turn before it has drawn), never moves the band or picks the row the wheel stopped on.
  const aim = useRef(null);
  const settle = useRef(null);
  const live = useRef({ rows, state });
  live.current = { rows, state };
  // A pick of the state already in view still opens its results (the right panel waits for
  // the reader's first pick; state/store.js `engaged`).
  // Only the reader's own turn, key or press counts: the wheel turning itself to the state in
  // view (on load, or after a link) is not a pick.
  const reader = useRef(false);
  const pick = (code) => {
    const mine = reader.current;
    reader.current = false;
    if (!code) return;
    if (code !== live.current.state) updateScenario({ state: code });
    else if (mine) engage();
  };
  const rowAt = (el) => clampTo(live.current.rows.length, Math.round(el.scrollTop / rowH(el)));

  // Turn the wheel to row `i` (smoothly unless `instant` or reduced motion), without picking.
  // A turn back to the row the wheel still shows replaces a turn in flight, never is skipped.
  const turnTo = (i, instant = false) => {
    const el = wheel.current;
    if (!el) return;
    const top = i * rowH(el);
    if (aim.current === null && Math.abs(el.scrollTop - top) < 1) return;
    aim.current = instant ? null : i;
    if (instant || reducedMotion() || !el.scrollTo) el.scrollTop = top;
    else el.scrollTo({ top, behavior: "smooth" });
  };
  // The state in view changed (a tile, a link, Back): the wheel follows, and nothing is picked.
  useLayoutEffect(() => {
    clearTimeout(timer.current);
    setBand(at);
    const el = wheel.current;
    turnTo(at, !el?.dataset.ready);
    tilt(el);
    if (el && rows.length > 1) el.dataset.ready = "1";
  }, [state, rows.length]);
  // Pick the row in the band once the wheel has stopped: the row a turn was heading to (the
  // wheel is brought there if the turn fell short), else the row the wheel shows.
  settle.current = () => {
    clearTimeout(timer.current);
    const el = wheel.current;
    if (!el) return;
    const i = aim.current ?? rowAt(el);
    if (rowAt(el) !== i) el.scrollTop = i * rowH(el);
    setBand(i);
    pick(live.current.rows[i]?.code);
    // The turn is over: the next scroll is the reader's.
    aim.current = null;
  };
  useEffect(() => {
    const el = wheel.current;
    if (!el) return undefined;
    let drawn = 0;
    const onScroll = () => {
      if (!drawn) drawn = requestAnimationFrame(() => ((drawn = 0), tilt(el)));
      if (!el.dataset.ready) return;
      setBand(aim.current ?? rowAt(el));
      clearTimeout(timer.current);
      timer.current = setTimeout(() => settle.current(), SETTLE_MS);
    };
    // A mouse wheel turns in ticks, and each tick's scroll ends on its own: the end of one
    // tick is not the end of the turn, so it only shortens the wait (never picks at once).
    // A turn's own end clears its row only once the wheel is there.
    const onEnd = () => {
      if (aim.current === rowAt(el)) aim.current = null;
      if (!el.dataset.ready) return;
      clearTimeout(timer.current);
      timer.current = setTimeout(() => settle.current(), SETTLE_END_MS);
    };
    // A hand on the wheel (mouse wheel, touch, press) takes over from any turn in flight.
    const byHand = () => {
      aim.current = null;
      reader.current = true;
    };
    // Shown after being hidden (the phone's controls fold behind "Change"): the wheel lost its
    // turn while it had no size, and showing it scrolls it to the top row. Turn it back to the
    // state in view at once, and let that scroll pass unheard (it is not the reader's), so
    // opening the controls never picks another state.
    let shown = el.clientHeight > 0;
    const seen = typeof ResizeObserver === "function" ? new ResizeObserver(() => {
      const now = el.clientHeight > 0;
      if (now && !shown && el.dataset.ready) {
        const { rows: all, state: st } = live.current;
        const i = Math.max(0, all.findIndex((r) => r.code === st));
        clearTimeout(timer.current);
        aim.current = null;
        delete el.dataset.ready;
        el.scrollTop = i * rowH(el);
        setBand(i);
        tilt(el);
        requestAnimationFrame(() => requestAnimationFrame(() => (el.dataset.ready = "1")));
      }
      shown = now;
    }) : null;
    seen?.observe(el);
    tilt(el);
    const hands = ["wheel", "touchstart", "pointerdown"];
    el.addEventListener("scroll", onScroll, { passive: true });
    el.addEventListener("scrollend", onEnd);
    for (const h of hands) el.addEventListener(h, byHand, { passive: true });
    return () => {
      clearTimeout(timer.current);
      seen?.disconnect();
      cancelAnimationFrame(drawn);
      el.removeEventListener("scroll", onScroll);
      el.removeEventListener("scrollend", onEnd);
      for (const h of hands) el.removeEventListener(h, byHand);
    };
  }, []);
  const onKey = (e) => {
    reader.current = true;
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      settle.current();
      return;
    }
    const go = { ArrowDown: band + 1, ArrowUp: band - 1, Home: 0, End: rows.length - 1, PageDown: band + ROWS_IN_VIEW, PageUp: band - ROWS_IN_VIEW }[e.key];
    if (go === undefined) return;
    e.preventDefault();
    const i = clampTo(rows.length, go);
    setBand(i);
    turnTo(i);
    // Picked after the pause even where the turn makes no scroll event (reduced motion, no move).
    clearTimeout(timer.current);
    timer.current = setTimeout(() => settle.current(), SETTLE_MS + 200);
  };
  const press = (i) => {
    reader.current = true;
    clearTimeout(timer.current);
    setBand(i);
    turnTo(i);
    pick(rows[i].code);
  };
  const optId = (code) => `sc-opt-${code}`;
  return html`<div class="state-chooser" data-testid="state-chooser">
    <div class="sc-flow">
      <div class="sc-tiles" aria-hidden="true" data-testid="state-tiles">
        ${TILES.map(([code, col, row]) => {
          const s = byCode[code];
          const style = `grid-column: ${col + 1}; grid-row: ${row + 1}`;
          return s
            ? html`<button type="button" tabindex="-1" class=${`sc-tile is-covered ${code === state ? "is-now" : ""} ${s.thin ? "is-thin" : ""}`}
                style=${style} data-code=${code} title=${s.tag ? `${s.full}. ${thinTip(s, state, words)}` : s.full} onClick=${() => ((reader.current = true), pick(code))}>${code}</button>`
            : html`<span class="sc-tile" style=${style} data-code=${code} title=${`${stateName(code)}: not covered in this edition`}></span>`;
        })}
      </div>
      <div class="sc-wheel-box">
        <div class="sc-band" aria-hidden="true"></div>
        <ul class="sc-wheel" ref=${wheel} role="listbox" tabindex="0" aria-label="Pick a state"
            aria-activedescendant=${rows[band] ? optId(rows[band].code) : undefined} data-testid="state-wheel" onKeyDown=${onKey}>
          ${rows.map((s, i) => html`<li key=${s.code} id=${optId(s.code)} role="option"
              class=${`sc-row ${s.code === state ? "is-now" : ""} ${i === band ? "is-band" : ""}`}
              data-code=${s.code} aria-selected=${s.code === state ? "true" : "false"} title=${s.thin ? thinTip(s, state, words) : s.full}
              onClick=${() => press(i)}>
            <span class="sc-row-name">${s.name}</span>${s.tag && html`<span class="sc-row-tag" title=${thinTip(s, state, words)} data-testid="thin-tag">${s.tag}</span>`}
          </li>`)}
        </ul>
      </div>
    </div>
    <p class="visually-hidden" aria-live="polite" data-testid="state-now">State in view: ${now?.full || stateName(state)}</p>
    ${now?.thin && html`<p class="sc-note field-thin" data-testid="thin-note" title=${thinTip(now, state, words)}>${THIN.note}</p>`}
  </div>`;
}
