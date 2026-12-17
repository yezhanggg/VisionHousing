/**
 * The county panel: one county under the current scenario, opened from the map or the
 * county table on Compare and Why (the Answer opens a county in its own county section,
 * screens/place.js `CountyAnswer`, which reuses the parts below).
 *
 *   - the county's baseline, the homes the switched-on reforms add there and that change as
 *     a share of its baseline (from the map reply, GET /states/{st}/map);
 *   - each switched-on reform alone in this county (from the run's explanation);
 *   - a small map of its census tracts shaded by the homes one reform adds in each tract,
 *     with the same values in a table (GET /states/{st}/counties/{fips}, `tract_results`).
 *
 * The tract map is plain SVG drawn from the county reply's outlines: no map library, so it
 * also prints. Class breaks come with the reply and stay the same while the reform shown
 * changes.
 *
 * Long lists (the tracts, a note's citations; on the Answer the districts, a section's facts
 * and the sources) show their first few rows and a "Show all N" button (`useShowAll`); every
 * block of facts sits under a short heading (`FactBlock`), its rows as aligned label and value
 * pairs with the numbers right-aligned (css/facts.css).
 */
import { stateName } from "../content/states.js";
import { BENCHMARK_IDS, reformById } from "../content/reforms.js";
import { api, IS_STATIC, scenarioQuery } from "../lib/api.js";
import { numberOf, useJson } from "../lib/data.js";
import { html, useEffect, useRef, useState } from "../lib/html.js";
import { hrefFor, scenario } from "../state/store.js";
import { Status } from "./bits.js";
import { Gap } from "./gap.js";
import { Icon } from "./icons.js";
import { MapFunnelSteps } from "./map-funnel.js";
import { ImplementationRows } from "./implementation.js";
import { LeverCard } from "./lever.js";
import { Num } from "./popover.js";
import { Ladder, statusView } from "./tod-status.js";
import "../../css/facts.css";

const TRACT_SWATCHES = ["--seq-2", "--seq-3", "--seq-4", "--seq-5", "--seq-6"];

/** Rows a long tract table shows before "Show all". */
const TRACTS_FIRST = 10;

/**
 * A long list's first `n` items and its "Show all N <noun>" button ("Show fewer" once open).
 * A list only a row or two longer than `n` shows whole: hiding one row saves nothing.
 * Returns [the items to draw, the button or null].
 */
export function useShowAll(items, n, noun = "", testid = "show-all") {
  const [all, setAll] = useState(false);
  const list = items || [];
  const long = list.length > n + 2;
  const rows = long && !all ? list.slice(0, n) : list;
  const button = long
    ? html`<div class="fx-more-row"><button type="button" class="fx-more" data-testid=${testid}
          aria-expanded=${all ? "true" : "false"} onClick=${() => setAll(!all)}>
          <span>${all ? "Show fewer" : `Show all ${list.length}${noun ? ` ${noun}` : ""}`}</span>
          <${Icon} name=${all ? "chevronUp" : "chevronDown"} size=${14} /></button></div>`
    : null;
  return [rows, button];
}

/**
 * One block of facts under a short heading (`title`, an h3 unless `level` says otherwise),
 * with an optional count or few words beside it (`meta`). The look every block of the
 * county's detail shares: one card, one heading style, the same spacing.
 */
export function FactBlock({ title, id, meta = null, level = 3, testid = "", className = "", children }) {
  const H = `h${level}`;
  return html`<section class=${`fx-block ${className}`} aria-labelledby=${id} data-testid=${testid || undefined}>
    <header class="fx-head">
      <${H} class="fx-title" id=${id}>${title}<//>
      ${meta != null && meta !== "" && html`<span class="fx-meta">${meta}</span>`}
    </header>
    ${children}
  </section>`;
}

/** SVG path text for outlines (tracts, or a state's counties), projected to fit a `w` wide box. */
export function project(features, w = 320) {
  const pts = [];
  const walk = (c) => (typeof c[0] === "number" ? pts.push(c) : c.forEach(walk));
  features.forEach((f) => f.geometry && walk(f.geometry.coordinates));
  if (!pts.length) return { paths: [], h: 0 };
  const lat0 = pts.reduce((a, p) => a + p[1], 0) / pts.length;
  const k = Math.cos((lat0 * Math.PI) / 180);
  const xs = pts.map((p) => p[0] * k);
  const ys = pts.map((p) => -p[1]);
  const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  const scale = w / Math.max(x1 - x0, 1e-9);
  const h = Math.max(40, (y1 - y0) * scale);
  const ring = (r) => `M${r.map((p) => `${((p[0] * k - x0) * scale).toFixed(1)},${((-p[1] - y0) * scale).toFixed(1)}`).join("L")}Z`;
  const poly = (g) =>
    g.type === "Polygon" ? g.coordinates.map(ring).join("") : g.coordinates.flatMap((pp) => pp.map(ring)).join("");
  return {
    paths: features.filter((f) => f.geometry).map((f) => ({ geoid: String(f.properties?.geoid), d: poly(f.geometry) })),
    h,
  };
}

function tractClass(p50, breaks) {
  if (!(p50 > 0)) return -1;
  let i = 0;
  while (i < breaks.length && p50 > breaks[i]) i += 1;
  return i;
}

export function TractMap({ county, reformKey }) {
  const tr = county.tract_results;
  const res = tr?.reforms?.[reformKey];
  const shapes = (county.boundaries?.features || []).filter((f) => String(f.properties?.geoid).length === 11);
  const { paths, h } = project(shapes);
  const byId = Object.fromEntries((res?.tracts || []).map((t) => [t.geoid, t]));
  const fill = (geoid) => {
    const t = byId[geoid];
    if (!t) return "var(--no-data)";
    const c = tractClass(t.p50, tr.breaks);
    return c < 0 ? "var(--not-modelled)" : `var(${TRACT_SWATCHES[Math.min(c + 1, TRACT_SWATCHES.length - 1)]})`;
  };
  return html`<figure class="tract-figure">
    ${paths.length > 0 &&
    html`<svg class="tract-map" viewBox=${`-2 -2 324 ${h + 4}`} role="img"
        aria-label=${`Census tracts of ${county.name}, shaded by homes added by ${res?.title || "the reform"}. The tract table below has the same values.`}>
      ${paths.map((p) => html`<path d=${p.d} fill=${fill(p.geoid)}><title>${p.geoid}: ${byId[p.geoid]?.shown?.p50 || "no value"}</title></path>`)}
    </svg>`}
    <figcaption>
      <ol class="key-ramp tract-key" aria-label="Homes added per tract, middle estimate">
        <li class="key-step"><span class="key-swatch" style="background: var(--not-modelled)"></span><span class="key-label">None</span></li>
        ${(tr?.labels || []).map(
          (label, i) => html`<li class="key-step">
            <span class="key-swatch" style=${`background: var(${TRACT_SWATCHES[i + 1]})`}></span>
            <span class="key-label">${label}</span>
          </li>`,
        )}
      </ol>
    </figcaption>
  </figure>`;
}

function TractTable({ res, formula }) {
  const sorted = [...(res?.tracts || [])].sort((a, b) => b.p50 - a.p50);
  const [rows, more] = useShowAll(sorted, TRACTS_FIRST, "tracts", "tract-show-all");
  return html`<div class="tract-details fx-table-wrap" data-testid="tract-table">
    <table class="fx-table">
      <caption class="visually-hidden">Homes added per census tract by ${res?.title}, most first</caption>
      <thead><tr><th scope="col">Tract</th><th scope="col" class="num">Middle, then likely range</th></tr></thead>
      <tbody>
        ${rows.map(
          (t) => html`<tr key=${t.geoid}>
            <th scope="row" class="fx-code">${t.geoid}</th>
            <td class="num fx-stack">
              <span class="fig">${t.shown.p50}</span>
              <span class="fx-sub"><${Num} of=${`Tract ${t.geoid}, homes added`} text=${`${t.shown.p10} to ${t.shown.p90}`}
                n=${{ ...t, name: `Homes added in tract ${t.geoid} by ${res.title}, run alone`, formula, assumption_ids: res.assumption_ids, source_ids: res.source_ids }} /></span>
            </td>
          </tr>`,
        )}
      </tbody>
    </table>
    ${more}
  </div>`;
}

/** The county reply (GET /states/{st}/counties/{fips}, tract results and notes), read once per scenario. */
export function useCountyReply(sc, fips) {
  const query = scenarioQuery(sc);
  return useJson(fips ? `county:${sc.state}:${fips}:${query}` : "", () => api.county(sc.state, fips, query));
}

/**
 * The county's numbers under the scenario (the map reply's own records, each a number button
 * that opens its formula, inputs and sources): its baseline, the homes the reforms add and the
 * change from its baseline; a transit-status ladder for a reform measured by status; and, with
 * two or more reforms on, each reform alone in the county (the run's records). `skipLead`
 * leaves out the row the caller already leads with (homes added, or the baseline with nothing
 * on): the Answer's county section shows it in large type above. `part` draws one half only:
 * "rows" the list of numbers (with `tail`, more rows the caller adds at its end), "more" the
 * transit-status ladders and each reform alone; "" both.
 */
export function CountyNumbers({ sc, fips, row, ids, run, name, skipLead = false, part = "", tail = null }) {
  const any = sc.reforms.length > 0;
  const baseRow = !(skipLead && !any) && html`<div><dt>Baseline homes</dt>
    <dd>${row?.no_records
      ? html`<${Gap} kind="unknown" word=${false} testid="county-no-records"><span title=${row.no_records.rule}>${row.no_records.text}</span><//>`
      : html`<${Num} of=${`${name}: baseline homes`} text=${row?.baseline && `${row.baseline.shown.p10} to ${row.baseline.shown.p90}`}
      n=${row?.baseline && { ...row.baseline, ...ids?.baseline }} />`}</dd></div>`;
  const off = any && row?.added?.not_measured;
  const addedRow = any && !skipLead && html`<div><dt>Added by the reforms</dt>
    <dd>${off
      ? html`<${Gap} kind="unknown" word=${false} testid="county-not-measured">${row.added.shown.p50}<//>`
      : html`<${Num} of=${`${name}: homes added`} text=${row?.added && `${row.added.shown.p10} to ${row.added.shown.p90}`}
        n=${row?.added && { ...row.added, ...ids?.added }} />`}</dd></div>`;
  const changeRow = any && html`<div><dt>Change from baseline</dt>
    <dd>${off
      ? html`<${Gap} kind="unknown" word=${false}>${row.added.shown.p50}<//>`
      : row?.no_base
        ? html`<span class="no-base" title=${row.no_base.rule}>${row.no_base.text}</span>`
        : html`<${Num} of=${`${name}: change from baseline`} text=${row?.change && `${row.change.shown.p10} to ${row.change.shown.p90}`}
          n=${row?.change && { ...row.change, ...ids?.change }} />`}</dd></div>`;
  const rows = [baseRow, addedRow, changeRow].filter(Boolean);
  const list = part !== "more" && (rows.length > 0 || tail) && html`<dl class="county-numbers" data-testid="county-numbers">${rows}${tail}</dl>`;
  if (part === "rows") return list || null;
  return html`${list}
    ${sc.reforms.map((k) => {
      const v = statusView(run, k);
      return v?.counties?.[fips] && html`<${Ladder} key=${`ladder-${k}`} view=${v} row=${v.counties[fips]}
        title=${`${v.title}: transit status in ${name}`} walk=${true} />`;
    })}
    ${sc.reforms.length > 1 &&
    html`<div class="county-alone fx-block" data-testid="county-alone">
      <p class="fx-title">Each reform alone in this county</p>
      <ul class="verdict-list fx-list">
        ${sc.reforms.map((k) => {
          const n = numberOf(run, `reform_results.${k}.counties.${fips}`);
          const r = reformById(k);
          return html`<li class="verdict"><span>${r?.name || k}</span>
            <${Num} of=${`${name}: ${r?.name || k}`} n=${n} text=${n && `${n.shown.p10} to ${n.shown.p90}`} /></li>`;
        })}
      </ul>
    </div>`}`;
}

/**
 * The county reply's notes, each a closed fold with a short title: its past accuracy and the
 * local rules read (with the rules' citations, the first few, then "Show all N rules"), when it
 * sends them. With `title`, they sit in a block under that heading.
 */
export function CountyNotes({ data, title = "" }) {
  const back = data?.notes?.backtest;
  const law = data?.notes?.local_law;
  if (!back && !law) return null;
  const folds = html`<div class="county-notes fx-notes" data-testid="county-notes">
    ${back &&
    html`<details class="county-note" data-testid="county-note-backtest">
      <summary>Past accuracy</summary>
      <p class="card-sub">${back}</p>
    </details>`}
    ${law && html`<${LawNote} law=${law} />`}
  </div>`;
  return title ? html`<${FactBlock} title=${title} id="county-notes-title" className="county-notes-block">${folds}<//>` : folds;
}

/** "Local rules read": the note and its citations, the first few with "Show all N". */
function LawNote({ law }) {
  const [cites, more] = useShowAll(law.citations, 5, "rules", "law-show-all");
  return html`<details class="county-note" data-testid="county-note-law">
    <summary>Local rules read <span class="fx-meta">${law.citations.length}</span></summary>
    <p class="card-sub">${law.text}</p>
    <ul class="fx-cites">${cites.map((c) => html`<li>${c}</li>`)}</ul>
    ${more}
  </details>`;
}

/**
 * The homes the reforms add in each census tract (the county reply's `tract_results`): pills
 * to pick the reform shown, the map funnel's stage tabs (`funnel`), the tract map and its
 * table; with only county-wide reforms on, a line that says there are no tract values (none
 * with no reform on).
 */
export function CountyTracts({ sc, fips, name, county, funnel = true }) {
  const data = county.data;
  const withTracts = sc.reforms.filter((k) => data?.tract_results?.reforms?.[k]);
  const [pick, setPick] = useState("");
  const shown = withTracts.includes(pick) ? pick : withTracts[0];
  const res = shown ? data.tract_results.reforms[shown] : null;
  return html`<${Status} state=${county} what="the tract detail" />
    ${data &&
    (withTracts.length
      ? html`<div class="tract-block" data-testid="county-tracts">
          <p class="fx-title">Homes added in each census tract</p>
          ${withTracts.length > 1 &&
          html`<div class="pills" role="group" aria-label="Reform shown on the tract map">
            ${withTracts.map(
              (k) => html`<button type="button" class="pill" aria-pressed=${k === shown ? "true" : "false"}
                title=${reformById(k)?.name || k} onClick=${() => setPick(k)}>${reformById(k)?.short || k}</button>`,
            )}
          </div>`}
          ${funnel && html`<${MapFunnelSteps} state=${sc.state} reform=${shown} overrides=${sc.overrides} fips=${fips} countyName=${name} />`}
          <${TractMap} county=${data} reformKey=${shown} />
          <p class="fx-caption">${res.title}, alone · most homes first</p>
          <${TractTable} res=${res} formula=${res.formula} />
        </div>`
      : html`${funnel && sc.reforms.length > 0 && html`<${MapFunnelSteps} state=${sc.state} reform=${sc.reforms[0]} overrides=${sc.overrides} fips=${fips} countyName=${name} />`}
        ${sc.reforms.length > 0 && html`<p class="card-sub">No tract values: these reforms work county by county.</p>`}`)}`;
}

/**
 * Compare's and Why's county panel. `funnel` shows the map funnel's stage tabs (the Reform
 * screen has its own). With exactly one benchmark reform on, the lever and implementation
 * cards follow (local app only: the static site has no county lever file, and the
 * implementation file comes with the next export). Its last line opens the county on the
 * Answer, where its profile is (people, homes, permits, transit, every fact and its source).
 */
export function CountyPanel({ sc, fips, row, ids, run, onClose, funnel = true }) {
  const county = useCountyReply(sc, fips);
  const data = county.data;
  const name = row?.name || data?.name || fips;
  // Opened from the map or the table: focus moves to the panel, so the next Tab is inside it.
  const card = useRef(null);
  useEffect(() => card.current?.focus({ preventScroll: true }), []);
  // The results show the state until a county is picked; this panel is that county, with the
  // way back to the state's results first in it (Esc does the same).
  const back = `Back to ${stateName(sc.state)}`;
  return html`<section class="card county-panel" aria-labelledby="county-title" tabindex="-1" ref=${card}>
    <nav class="county-crumb" aria-label="Where you are">
      <button type="button" class="btn btn-quiet btn-xs county-back" onClick=${onClose} title="Back to the state's results (Esc)"
          data-testid="county-back">
        <${Icon} name="chevronLeft" size=${15} /><span>${back}</span></button>
      <span class="county-crumb-here" aria-current="location">${name}</span>
    </nav>
    <header class="card-head">
      <div>
        <h2 class="card-title" id="county-title">${name}</h2>
      </div>
    </header>
    <div class="card-body">
      <${CountyNumbers} sc=${sc} fips=${fips} row=${row} ids=${ids} run=${run} name=${name} />
      <${CountyNotes} data=${data} />
      ${!IS_STATIC && sc.reforms.length === 1 && BENCHMARK_IDS.includes(sc.reforms[0]) &&
      html`<${LeverCard} state=${sc.state} county=${fips} reform=${sc.reforms[0]} h=${3} />
        <${ImplementationRows} state=${sc.state} geoid=${fips} reform=${sc.reforms[0]} h=${3} />`}
      <${CountyTracts} sc=${sc} fips=${fips} name=${name} county=${county} funnel=${funnel} />
      <a class="pv-next county-on-answer" href=${hrefFor("state", "", scenario.value, fips)} data-testid="county-on-answer">
        <span>${name} on the Answer: its profile and facts</span><${Icon} name="chevronRight" size=${14} /></a>
    </div>
  </section>`;
}
