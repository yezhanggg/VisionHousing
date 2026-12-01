/**
 * "A second opinion on the baseline": the national county model beside the shipped baseline
 * for the state in view, on the Method & data screen (beside the baseline card).
 *
 * What it prints, all from the server's reply (GET /context/county-model, or the static
 * US/county_model.json, through `countyModel()` in lib/api.js):
 *   - the shipped baseline's likely range and the county model's state total side by side
 *     (`beside`, homes over the five years) and the server's two sentences (do the ranges
 *     overlap; is the county model's middle inside the shipped range), or its one "not
 *     compared" sentence;
 *   - directly under them, the named model's verdict and its own coverage sentence; then
 *     which model the map shows and why (`named_model_text`), and the other model's verdict
 *     and coverage sentence;
 *   - the score table: all four models on the hold-out the reader picks, printed whatever they
 *     show (`scores.rows`), with the ranges as first registered beside the amended ones,
 *     the band, and what the shipped rule row tests (`scores.shipped_rule_note`);
 *   - the Poisson model's coefficients (each with its sentence) and the permutation
 *     importance of the model the map shows, largest first;
 *   - the limits, the pre-registration fingerprint, and where the method notes are.
 * When the reply says `status: "not_built"`, the card says the model is not in this build.
 * Nothing here computes a number; shares are printed as whole percents.
 *
 * `CountyModelCard({ state })`.
 */
import "../../css/county-atlas.css";
import { countyModel } from "../lib/api.js";
import { useJson } from "../lib/data.js";
import { html, useState } from "../lib/html.js";
import { Card, Empty, Status } from "./bits.js";
import { yearsOf } from "./county-atlas.js";

const WORDS = {
  title: "A second opinion on the baseline",
  sub: "A national county model, fitted to every county's permit history. A check on the baseline; it never changes an estimate.",
  notBuilt: "The county model is not in this build yet.",
  shipped: "Shipped baseline",
  model: "County model",
  years: (y) => (y ? `Homes authorized, ${y}` : "Homes authorized"),
  noBeside: "There are no saved runs of this state to set beside it.",
  holdout: "Tested by",
  model_col: "Model",
  caught: "Range caught",
  first: "As first registered",
  miss: "Typical miss",
  width: "Width, share of the middle",
  band: "Band",
  coefficients: "What moves the Poisson model",
  importance: "Which inputs matter most",
  limits: "Limits",
  prereg: "Rules fixed before any fit",
  notes: "Method notes: docs/methods/county_model.md in the repository.",
  synthetic: "Synthetic test numbers",
};

const BAND = { inside: "inside", under: "under", over: "over" };
const pct = (x) => (Number.isFinite(x) ? `${Math.round(x * 100)}%` : "—");
const count = (x) => (Number.isFinite(x) ? x.toLocaleString("en-US") : "—");
const homes = (x) => (Number.isFinite(x) ? Math.round(x).toLocaleString("en-US") : "—");

function Range({ label, r, sub, testid }) {
  return html`<div class="cm-side" data-testid=${testid}>
    <p class="cm-side-label">${label}</p>
    <p class="cm-side-mid">${homes(r?.p50)}</p>
    ${Number.isFinite(r?.p10) && Number.isFinite(r?.p90) && html`<p class="cm-side-range">${homes(r.p10)} to ${homes(r.p90)}</p>`}
    ${sub && html`<p class="cm-side-sub">${sub}</p>`}
  </div>`;
}

function Beside({ m, state }) {
  const b = (m.beside || []).find((x) => x.state === state);
  if (!b) return html`<p class="card-sub" data-testid="cm-no-beside">${WORDS.noBeside}</p>`;
  return html`<div class="cm-beside">
    <p class="cm-years">${WORDS.years(yearsOf(m))}</p>
    <div class="cm-sides">
      <${Range} label=${WORDS.shipped} r=${b.shipped} sub=${b.shipped?.text} testid="cm-shipped" />
      <${Range} label=${WORDS.model} r=${b.county_model} testid="cm-model" />
    </div>
    <ul class="cm-sentences" data-testid="cm-sentences">${(b.sentences || []).map((s) => html`<li>${s}</li>`)}</ul>
  </div>`;
}

function Scores({ m }) {
  const holdouts = m.holdouts || [];
  const [h, setH] = useState(holdouts[0]?.id || "out_of_time");
  const rows = m.scores?.rows || {};
  const label = Object.fromEntries((m.models || []).map((x) => [x.id, x.label]));
  const idx = (rows.holdout || []).map((x, i) => (x === h ? i : -1)).filter((i) => i >= 0);
  const note = holdouts.find((x) => x.id === h)?.note;
  return html`<div class="cm-scores">
    <div class="cm-select seg-row" role="group" aria-label=${WORDS.holdout}>
      <span>${WORDS.holdout}</span>
      ${holdouts.map((x) => html`<button type="button" class="seg seg-xs" aria-pressed=${h === x.id ? "true" : "false"}
          onClick=${() => setH(x.id)}>${x.label}</button>`)}
    </div>
    <div class="table-wrap">
      <table class="table cm-table" data-testid="cm-scores">
        <caption class="visually-hidden">${`Past windows by model, ${holdouts.find((x) => x.id === h)?.label || h}`}</caption>
        <thead><tr>
          <th scope="col">${WORDS.model_col}</th>
          <th scope="col" class="num">${WORDS.caught}</th>
          <th scope="col" class="num">${m.first_registered?.label || WORDS.first}</th>
          <th scope="col" class="num">${WORDS.miss}</th>
          <th scope="col" class="num">${WORDS.width}</th>
          <th scope="col">${WORDS.band}</th>
        </tr></thead>
        <tbody>
          ${idx.map(
            (i) => html`<tr data-model=${rows.model[i]}>
              <th scope="row">${label[rows.model[i]] || rows.model[i]}${rows.model[i] === m.named_model ? html` <span class="cm-tag">on the map</span>` : ""}</th>
              <td class="num">${pct(rows.coverage[i])} <span class="cm-quiet">(${count(rows.covered[i])} of ${count(rows.windows[i])})</span></td>
              <td class="num">${pct(rows.coverage_first?.[i])}</td>
              <td class="num">${pct(rows.typical_miss[i])}</td>
              <td class="num">${pct(rows.width[i])}</td>
              <td>${BAND[rows.band[i]] || rows.band[i]}</td>
            </tr>`,
          )}
        </tbody>
      </table>
    </div>
    ${m.scores?.band_text && html`<p class="card-sub">${m.scores.band_text}</p>`}
    ${m.scores?.shipped_rule_note && html`<p class="card-sub">${m.scores.shipped_rule_note}</p>`}
    ${note && html`<p class="card-sub">${note}</p>`}
    ${m.first_registered?.note && html`<p class="card-sub">${m.first_registered.note}</p>`}
  </div>`;
}

function Sentences({ title, cols, n = 6 }) {
  const list = (cols?.sentence || []).slice(0, n);
  if (!list.length) return null;
  return html`<div class="cm-block">
    <h3 class="cm-h3">${title}</h3>
    <ul class="cm-list">${list.map((s) => html`<li>${s}</li>`)}</ul>
  </div>`;
}

/**
 * The verdicts: the named model's first, directly under the two `beside` sentences, each
 * model's verdict followed by its own coverage sentence; then which model the map shows.
 */
function Verdicts({ m }) {
  const v = m.scores?.verdicts || {};
  const named = m.named_model;
  const lines = (x) => [x?.text, x?.coverage].filter(Boolean).map((t) => html`<li>${t}</li>`);
  return html`
    ${v[named] && html`<ul class="cm-sentences" data-testid="cm-named">${lines(v[named])}</ul>`}
    ${m.named_model_text && html`<p class="card-sub">${m.named_model_text}</p>`}
    ${Object.keys(v)
      .filter((k) => k !== named)
      .map((k) => html`<ul class="cm-sentences" data-testid=${`cm-verdict-${k}`}>${lines(v[k])}</ul>`)}`;
}

/** The county model card of a state. */
export function CountyModelCard({ state }) {
  const reply = useJson("county-model", () => countyModel());
  const m = reply.data;
  const ok = m?.status === "ok";
  return html`<${Card} id="county-model" title=${WORDS.title} sub=${WORDS.sub} className="cm-card">
    ${(reply.loading || reply.error) && html`<${Status} state=${reply} what="the county model" lines=${2} />`}
    ${m && !ok && html`<div data-testid="cm-not-built"><${Empty} kind="not_built">${WORDS.notBuilt}<//></div>`}
    ${ok &&
    html`<div class="cm-body" data-testid="cm-body">
      ${m.badge && html`<p class="cm-badge">${m.badge}${m.edition?.synthetic ? html` · <span data-testid="cm-synthetic">${WORDS.synthetic}</span>` : ""}</p>`}
      <${Beside} m=${m} state=${state} />
      <${Verdicts} m=${m} />
      <${Scores} m=${m} />
      <${Sentences} title=${WORDS.coefficients} cols=${m.coefficients} />
      <${Sentences} title=${WORDS.importance} cols=${m.importance?.[m.named_model]} />
      ${(m.limits || []).length > 0 &&
      html`<details class="cm-more">
        <summary>${WORDS.limits}</summary>
        <ul class="cm-list">${m.limits.map((s) => html`<li>${s}</li>`)}</ul>
        ${m.prereg?.sha256 && html`<p class="card-sub">${WORDS.prereg}: <code>${m.prereg.sha256.slice(0, 12)}</code> (${m.prereg.recorded_on})</p>`}
      </details>`}
      <p class="card-sub">${WORDS.notes}</p>
    </div>`}
  <//>`;
}
