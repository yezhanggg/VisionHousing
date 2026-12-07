/**
 * The transit status ladder on screen: what is known about transit service, and when the
 * statewide transit-oriented density (TOD) range may be shown at all.
 *
 * A run reply carries `status_views` (src/visionhousing/api/status_view.py): for each reform
 * with a transit status, whether its statewide range is shown, the completeness label, the
 * measured contribution, the package note and the ladder (state and every county), all as
 * the server's words. This module only lays them out:
 *
 *   statusView(run, key) / hiddenView(run, key)  the view, or the view only when hidden
 *   hiddenOne(run, reforms)  the hidden view when the scenario is that one reform alone
 *   measuredLine(view) / viewText(view)  the measured-part line and the sentence; a view
 *                 older than version 2 (its line was a bare "middle 0 units") gives no
 *                 line, and its sentence without that clause (Q17/Q31: no figure)
 *   notMeasuredMap(map, view)  the map reply with every county's homes added, per 1,000
 *                 and change reading "Not measured" (rows, rankings, table, county page),
 *                 and no top county: a not-measured reform has no county figure either;
 *                 every county's shading class is NOT_MEASURED_CLASS (hatched on the map,
 *                 one "Not measured" row in the legend), never a class of its zeros
 *   mapNotMeasured(map, run, reforms)  the same mask, applied only when the map reply is
 *                 that one reform and the run's status view says it is not shown
 *   HiddenRange   in place of a range: "Not measured", the one measured-part line and the
 *                 completeness label
 *   PartialLabel  next to a range that is shown but partial ("Partial footprint: …")
 *   PackageNotes  under a package total: "counts TOD by its measured contribution only"
 *   WalkNote      the engine's note when the state's pack has no network walkshed table
 *                 (land near stops measured in a straight line; the street-network
 *                 alternatives not in this build), on the status block and the county page
 *   Ladder        one row of the ladder (discovered / legal / coverage / headway /
 *                 feasible); "unknown" (not measured) and "measured: none" look different
 *                 (dashed and hatched vs solid), and each carries its word
 *   StatusTable   the state and every county as a small table (the Reform screen)
 *
 * Nothing here works out a number.
 */
import "../../css/tod-status.css";
import { html } from "../lib/html.js";
import { GapMark } from "./gap.js";

/** The status view of one reform in a run reply, or null. */
export function statusView(run, key) {
  return run?.status_views?.[key] || null;
}

/** The view only when the statewide range is hidden, else null. */
export function hiddenView(run, key) {
  const v = statusView(run, key);
  return v && v.shown === false ? v : null;
}

/** The view only when the range is shown but the footprint is partial, else null. */
export function partialView(run, key) {
  const v = statusView(run, key);
  return v && v.shown !== false && v.partial ? v : null;
}

/** The hidden view when exactly one reform is on and its statewide range is hidden, else null. */
export function hiddenOne(run, reforms) {
  return reforms?.length === 1 ? hiddenView(run, reforms[0]) : null;
}

/** The server's one line on the measured part ("Measured part only (…): no homes added there"). */
export function measuredLine(view) {
  return view?.measured && (view.version || 0) >= 2 ? view.measured.text || "" : "";
}

/** The view's sentence; an older view's "Measured contribution only: middle …" clause left out. */
export function viewText(view) {
  if (!view) return "";
  if ((view.version || 0) >= 2) return view.text;
  return String(view.text || "").replace(/\s*Measured contribution only: middle .*?\.(?=\s|$)/, "");
}

/** A figure of a hidden reform, read as the view's word: no number, no rank. */
function offFigure(x, word) {
  return x ? { ...x, p10: null, p50: null, p90: null, not_measured: true, shown: { p10: word, p50: word, p90: word } } : x;
}

const COUNTY_FIGURES = ["added", "per_1000", "change"];

/** The map class of a county whose reform is not measured (hatched, ui/map.js `GAP_CLASSES`). */
export const NOT_MEASURED_CLASS = "not_measured";
/** The measures whose classes come from the reform's own figures (coverage does not). */
const FIGURE_MEASURES = ["per_1000", "added"];

/** The map reply of a hidden reform alone: every county's figures read "Not measured". */
export function notMeasuredMap(map, view) {
  if (!map || !view || map.not_measured) return map;
  const word = view.not_shown || view.hidden_word;
  const off = (x) => offFigure(x, word);
  // One legend row, the view's own word; no threshold, since no county has a figure.
  const only = [{ id: NOT_MEASURED_CLASS, word, label: "" }];
  return {
    ...map,
    not_measured: { word, title: view.title, label: view.label },
    classes: only,
    measures: (map.measures || []).map((m) => (FIGURE_MEASURES.includes(m.id) ? { ...m, classes: only } : m)),
    counties: (map.counties || []).map((c) => ({
      ...c,
      ...Object.fromEntries(COUNTY_FIGURES.map((k) => [k, off(c[k])])),
      class: NOT_MEASURED_CLASS,
      measure_class: Object.fromEntries(FIGURE_MEASURES.map((k) => [k, NOT_MEASURED_CLASS])),
      no_base: null,
    })),
    rankings: (map.rankings || []).map((l) => (COUNTY_FIGURES.includes(l.id)
      ? { ...l, rows: (l.rows || []).map((r) => ({ ...r, rank: null, rank_text: "", value: off(r.value) })) }
      : l)),
    decision: map.decision && { ...map.decision, top_county: null },
  };
}

/**
 * The map reply as every screen should read it: masked by `notMeasuredMap` when the reply is
 * exactly one reform and the run's status view for it says the statewide range is not shown
 * (`status_views.<key>.shown === false`); else the reply unchanged. Keyed on the export's
 * status only, never on a state.
 */
export function mapNotMeasured(map, run, reforms) {
  const off = hiddenOne(run, reforms);
  const keys = map?.reforms || [];
  if (!off || keys.length !== 1 || keys[0] !== reforms[0]) return map;
  return notMeasuredMap(map, off);
}

const MARK = { yes: "✓", partial: "◐", no: "✕", unknown: "?", measured_zero: "∅", not_reached: "–" };

function Chip({ cell, compact = false }) {
  // Compact (the county table): the mark shows, the word is read out and shown on hover.
  return html`<span class=${`tod-chip is-${cell.kind} ${compact ? "is-compact" : ""}`} data-kind=${cell.kind}
      title=${compact ? cell.word : undefined}>
    <span class="tod-mark" aria-hidden="true">${MARK[cell.kind] || "?"}</span><span class=${compact ? "visually-hidden" : ""}>${cell.word}</span></span>`;
}

/** In place of a range: the hidden word, the one measured-part line and the label. */
export function HiddenRange({ view, testid = "tod-hidden" }) {
  if (!view) return null;
  const line = measuredLine(view);
  return html`<div class="tod-hidden" role="note" data-testid=${testid}>
    <p class="tod-hidden-word" data-gap="unknown"><${GapMark} kind="unknown" /> ${view.hidden_word}</p>
    ${line && html`<p class="tod-measured" data-testid="tod-measured">${line}</p>`}
    <p class="tod-label" data-testid="tod-label">${view.label}</p>
    ${view.measured && html`<p class="card-sub">${view.measured.help} ${view.rule}</p>`}
  </div>`;
}

/** Next to a range that is shown but partial. */
export function PartialLabel({ view, named = false }) {
  if (!view || view.shown === false || !view.partial) return null;
  return html`<p class="tod-partial" data-testid="tod-partial-label" role="note">
    ${named && html`<strong>${view.title}:</strong> `}${view.label}</p>`;
}

/** Under a package total: the server's note for each reform counted by its measured part only. */
export function PackageNotes({ run }) {
  const notes = Object.values(run?.status_views || {}).filter((v) => v.package_note);
  if (!notes.length) return null;
  return html`${notes.map(
    (v) => html`<p class="tod-package-note" role="note" data-testid="tod-package-note">${v.package_note}</p>`,
  )}`;
}

/** The engine's no-walkshed note (`view.walk_note`), or nothing when the pack has walksheds. */
export function WalkNote({ view }) {
  if (!view?.walk_note) return null;
  return html`<p class="card-sub tod-walk-note" role="note" data-testid="tod-walk-note">${view.walk_note}</p>`;
}

function Legend({ view }) {
  return html`<details class="tod-legend">
    <summary>What the answers mean</summary>
    <ul>${view.legend.map((l) => html`<li><${Chip} cell=${l} /> ${l.meaning}</li>`)}</ul>
  </details>`;
}

/**
 * One row of the ladder (the state, or one county), with its completeness label.
 * `walk`: also show the no-walkshed note (the county page; the status table shows it once).
 */
export function Ladder({ view, row, title, walk = false }) {
  if (!view || !row) return null;
  const label = Object.fromEntries(view.stages.map((s) => [s.key, s]));
  return html`<div class="tod-ladder" data-testid="tod-ladder" data-geoid=${row.geoid}>
    <p class="field-label">${title}</p>
    <p class="card-sub tod-completeness">${row.completeness}</p>
    ${walk && html`<${WalkNote} view=${view} />`}
    <ol class="tod-steps">
      ${row.cells.map(
        (c) => html`<li class="tod-step" data-stage=${c.stage} data-kind=${c.kind}>
          <span class="tod-stage" title=${label[c.stage]?.question}>${label[c.stage]?.label || c.stage}</span>
          <${Chip} cell=${c} />
        </li>`,
      )}
    </ol>
    <${Legend} view=${view} />
  </div>`;
}

/**
 * The status on the Reform screen: the state's ladder, then every county as a compact table
 * (marks with their words read out and on hover; the legend says what each means).
 * `names`: county id -> name.
 */
export function StatusTable({ view, names = {} }) {
  if (!view) return null;
  const rows = Object.values(view.counties || {});
  return html`<section class="card tod-status" aria-labelledby="tod-status-title" data-testid="tod-status-table">
    <header class="card-head"><div>
      <h2 class="card-title" id="tod-status-title">Transit status</h2>
      <p class="card-sub">${view.rule}</p>
    </div></header>
    <div class="card-body">
      <${PartialLabel} view=${view} />
      <${WalkNote} view=${view} />
      <${Ladder} view=${view} row=${view.state} title="Statewide" />
      <details class="tod-counties">
        <summary>Every county (${rows.length})</summary>
        <div class="table-wrap">
          <table class="table tod-table">
            <caption class="visually-hidden">Transit status ladder by county</caption>
            <thead><tr><th scope="col">County</th>${view.stages.map(
              (s) => html`<th scope="col" title=${s.question}>${s.label}</th>`,
            )}</tr></thead>
            <tbody>${rows.map(
              (r) => html`<tr data-geoid=${r.geoid}>
                <th scope="row">${names[r.geoid] || r.geoid}<span class="tod-foot">${r.completeness}</span></th>
                ${r.cells.map((c) => html`<td data-stage=${c.stage}><${Chip} cell=${c} compact=${true} /></td>`)}
              </tr>`,
            )}</tbody>
          </table>
        </div>
      </details>
    </div>
  </section>`;
}
