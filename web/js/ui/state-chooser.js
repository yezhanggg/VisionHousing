/**
 * The state chooser, at the top of the left panel on State and Compare (ui/dock.js `lead`).
 * It replaces the old drop-down list of states.
 *
 *   STATE
 *   ┌ the US as squares ───────┐ (Massachusetts)            every covered state as a pill,
 *   │ one square per state,    │ (Michigan  thin data)      with its tag; the pills flow
 *   │ covered states coloured, │ (North Carolina  thin data) beside the squares, then under
 *   │ the others grey          │ (Ohio  thin data)          them; the state in view is the
 *   └──────────────────────────┘                            dark pill and the dark square
 *   (Pennsylvania) (Vermont) (Wyoming)
 *   a "thin data" state in view: its note, one line under the pills
 *
 * - The covered states are exactly the server's state list (GET /api/v1/states, or
 *   states.json on the static site), so a state that is added there (Oregon, Washington,
 *   Maine when they are merged) appears here by itself: coloured on the tiles and as a pill.
 *   A state on the list with no tile (Testland, the demo state) is a pill only.
 * - The tiles are a drawing aid for the pointer: each covered square is pressable and named
 *   in its tooltip; the grey ones do nothing. The pills are the control for the keyboard and
 *   for screen readers: one group, one Tab stop (Left / Right / Up / Down / Home / End move
 *   between pills, Enter or Space picks one), each pill says its name, its tag and whether it is
 *   the state in view (aria-pressed).
 * - On a phone the tiles are left out (too small to press); the pills stay.
 *
 * The tile layout is a plain grid placement (columns and rows, roughly where each state
 * sits), not a map drawn from data: no outline, number or measure is read or shown here.
 */
import "../../css/state-chooser.css";
import { TESTLAND, THIN, stateName } from "../content/states.js";
import { api } from "../lib/api.js";
import { useJson } from "../lib/data.js";
import { html, useRef } from "../lib/html.js";
import { updateScenario } from "../state/store.js";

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

/** A covered state's name and tag words, as the pills and tiles show them. */
function entryOf(s) {
  const name = s.code === TESTLAND[0] ? TESTLAND[1] : stateName(s.code);
  const tag = s.thin ? THIN.tag : s.synthetic ? "synthetic" : "";
  return { code: s.code, name: s.code === TESTLAND[0] ? "Testland" : name, full: name, tag, thin: Boolean(s.thin) };
}

export function StateChooser({ state }) {
  const list = useJson("states", () => api.states());
  const got = list.data?.states || [];
  const covered = got.map(entryOf);
  // The state in the address is always offered, even if the list has not come (or lacks it).
  const all = covered.some((s) => s.code === state) ? covered : [...covered, { code: state, name: stateName(state), full: stateName(state), tag: "", thin: false }];
  const sorted = [...all].sort((a, b) => a.name.localeCompare(b.name));
  const byCode = Object.fromEntries(all.map((s) => [s.code, s]));
  const now = byCode[state];
  const pills = useRef(null);
  const pick = (code) => code !== state && updateScenario({ state: code });
  // Roving focus: one Tab stop for the group; arrows move between the pills.
  const at = Math.max(0, sorted.findIndex((s) => s.code === state));
  const onKey = (e) => {
    const items = [...(pills.current?.querySelectorAll(".sc-pill") || [])];
    const i = items.indexOf(document.activeElement);
    if (i < 0) return;
    const go = { ArrowRight: i + 1, ArrowDown: i + 1, ArrowLeft: i - 1, ArrowUp: i - 1, Home: 0, End: items.length - 1 }[e.key];
    if (go === undefined) return;
    e.preventDefault();
    items[(go + items.length) % items.length]?.focus();
  };
  return html`<section class="state-chooser" aria-labelledby="sc-title" data-testid="state-chooser">
    <h3 class="sc-title field-label" id="sc-title">State</h3>
    <div class="sc-flow">
      <div class="sc-tiles" aria-hidden="true" data-testid="state-tiles">
        ${TILES.map(([code, col, row]) => {
          const s = byCode[code];
          const style = `grid-column: ${col + 1}; grid-row: ${row + 1}`;
          return s
            ? html`<button type="button" tabindex="-1" class=${`sc-tile is-covered ${code === state ? "is-now" : ""} ${s.thin ? "is-thin" : ""}`}
                style=${style} data-code=${code} title=${`${s.full}${s.tag ? ` (${s.tag})` : ""}`} onClick=${() => pick(code)}>${code}</button>`
            : html`<span class="sc-tile" style=${style} data-code=${code} title=${`${stateName(code)}: not covered in this edition`}></span>`;
        })}
      </div>
      <div class="sc-pills" role="group" aria-label="Pick a state" ref=${pills} onKeyDown=${onKey}>
        ${sorted.map((s, i) => html`<button type="button" class=${`sc-pill ${s.code === state ? "is-now" : ""}`} data-code=${s.code}
            aria-pressed=${s.code === state ? "true" : "false"} tabindex=${i === at ? "0" : "-1"}
            title=${s.thin ? THIN.note : s.full} onClick=${() => pick(s.code)}>
          <span class="sc-pill-name">${s.name}</span>${s.tag && html`<span class="sc-pill-tag">${s.tag}</span>`}
        </button>`)}
      </div>
    </div>
    <p class="visually-hidden" aria-live="polite" data-testid="state-now">State in view: ${now?.full || stateName(state)}</p>
    ${now?.thin && html`<p class="sc-note field-thin" data-testid="thin-note">${THIN.note}</p>`}
  </section>`;
}
